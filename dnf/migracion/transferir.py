#!/usr/bin/env python3
"""Plan y copia verificada de una carpeta local elegida por el usuario (Linux)."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import uuid

VERSION = "vespera-copia-local-0.1"
MAX_ENTRADAS = 10000
MAX_PROFUNDIDAD = 64
BLOQUE = 1024 * 1024
MAX_JSON = 16 * 1024 * 1024


def absoluta(valor):
    ruta = Path(valor).expanduser()
    if ".." in ruta.parts or "\x00" in str(ruta):
        raise ValueError("No se admiten rutas con '..' o caracteres nulos.")
    return Path("/" + str(ruta.absolute()).lstrip("/"))


def dentro(ruta, padre):
    return ruta == padre or padre in ruta.parents


def abrir_dir(ruta):
    ruta = absoluta(ruta)
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for parte in ruta.parts[1:]:
            nuevo = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nuevo
        return fd
    except BaseException:
        os.close(fd)
        raise


def partes_relativas(ruta):
    if not isinstance(ruta, str) or not ruta or "\x00" in ruta:
        raise ValueError("Ruta relativa inválida en el plan.")
    p = PurePosixPath(ruta)
    if p.is_absolute() or ".." in p.parts or str(p) != ruta or not p.parts:
        raise ValueError("Ruta relativa inválida en el plan.")
    return p.parts


def abrir_relativo(base, ruta):
    fd = os.dup(base)
    try:
        for parte in partes_relativas(ruta):
            nuevo = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nuevo
        return fd
    except BaseException:
        os.close(fd)
        raise


def estado(st):
    return {"dev": st.st_dev, "ino": st.st_ino, "bytes": st.st_size,
            "mtime_ns": st.st_mtime_ns, "ctime_ns": st.st_ctime_ns}


def identidad(st):
    return {"dev": st.st_dev, "ino": st.st_ino}


def abrir_archivo(base, nombre):
    fd = os.open(nombre, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=base)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Solo se admiten archivos regulares: " + repr(nombre))
    return fd


def digest_archivo(base, nombre):
    with os.fdopen(abrir_archivo(base, nombre), "rb") as entrada:
        antes = estado(os.fstat(entrada.fileno()))
        digest = hashlib.sha256()
        total = 0
        while bloque := entrada.read(BLOQUE):
            digest.update(bloque)
            total += len(bloque)
        if estado(os.fstat(entrada.fileno())) != antes or total != antes["bytes"]:
            raise ValueError("El archivo cambió mientras se leía: " + repr(nombre))
    return antes, digest.hexdigest()


def inspeccionar(raiz):
    archivos, carpetas = [], []
    dispositivo = os.fstat(raiz).st_dev
    contador = 0

    def recorrer(fd, prefijo, nivel):
        nonlocal contador
        if nivel > MAX_PROFUNDIDAD:
            raise ValueError("La carpeta supera 64 niveles de profundidad.")
        inicial = estado(os.fstat(fd))
        # scandir permite detenerse sin cargar una lista ilimitada en memoria.
        with os.scandir(fd) as entradas:
            for entrada in entradas:
                contador += 1
                if contador > MAX_ENTRADAS:
                    raise ValueError("Esta prueba admite hasta 10000 archivos y carpetas.")
                nombre = entrada.name
                ruta = prefijo + nombre
                st = os.stat(nombre, dir_fd=fd, follow_symlinks=False)
                if st.st_dev != dispositivo:
                    raise ValueError("Se encontró otro sistema de archivos: " + repr(ruta))
                if stat.S_ISDIR(st.st_mode):
                    hijo = os.open(nombre, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        if identidad(os.fstat(hijo)) != identidad(st):
                            raise ValueError("La carpeta cambió durante el análisis.")
                        carpetas.append({"ruta": ruta, "estado": estado(st)})
                        recorrer(hijo, ruta + "/", nivel + 1)
                    finally:
                        os.close(hijo)
                elif stat.S_ISREG(st.st_mode):
                    metadata, digest = digest_archivo(fd, nombre)
                    if metadata != estado(st):
                        raise ValueError("El archivo cambió durante el análisis: " + repr(ruta))
                    archivos.append({"ruta": ruta, "estado": metadata, "sha256": digest})
                else:
                    raise ValueError("Enlace o archivo especial no admitido: " + repr(ruta))
        if inicial != estado(os.fstat(fd)):
            raise ValueError("La carpeta cambió durante el análisis.")

    recorrer(raiz, "", 0)
    return {"raiz": estado(os.fstat(raiz)),
            "archivos": sorted(archivos, key=lambda a: a["ruta"]),
            "carpetas": sorted(carpetas, key=lambda a: a["ruta"])}


def destino_disponible(destino):
    padre = abrir_dir(destino.parent)
    try:
        try:
            os.stat(destino.name, dir_fd=padre, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("El destino ya existe; elige otro nombre.")
        fs = os.fstatvfs(padre)
        return identidad(os.fstat(padre)), fs.f_bavail * fs.f_frsize
    finally:
        os.close(padre)


def crear_plan(origen, destino):
    origen, destino = absoluta(origen), absoluta(destino)
    if dentro(destino, origen) or dentro(origen, destino):
        raise ValueError("Origen y destino deben estar separados, sin contenerse entre sí.")
    padre, libre = destino_disponible(destino)
    fd = abrir_dir(origen)
    try:
        contenido = inspeccionar(fd)
    finally:
        os.close(fd)
    total = sum(a["estado"]["bytes"] for a in contenido["archivos"])
    return {"version": VERSION, "origen": str(origen), "destino": str(destino),
            "creado_utc": datetime.now(timezone.utc).isoformat(), "contenido": contenido,
            "padre_destino": padre, "bytes": total, "libres_al_planificar": libre,
            "margen_bytes": 16 * 1024 * 1024,
            "politica": "Destino nuevo/archivos; conserva contenido y mtime de archivos. Sin ACL, enlaces ni xattrs."}


def escribir_json_nuevo(ruta, objeto):
    ruta = absoluta(ruta)
    padre = abrir_dir(ruta.parent)
    try:
        fd = os.open(ruta.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=padre)
        with os.fdopen(fd, "w", encoding="utf-8") as salida:
            json.dump(objeto, salida, ensure_ascii=False, indent=2)
            salida.write("\n")
            salida.flush()
            os.fsync(salida.fileno())
    finally:
        os.close(padre)


def sin_claves_repetidas(pares):
    objeto = {}
    for clave, valor in pares:
        if clave in objeto:
            raise ValueError("El JSON contiene claves repetidas.")
        objeto[clave] = valor
    return objeto


def leer_plan(ruta):
    ruta = absoluta(ruta)
    padre = abrir_dir(ruta.parent)
    try:
        with os.fdopen(abrir_archivo(padre, ruta.name), "rb") as entrada:
            datos = entrada.read(MAX_JSON + 1)
    finally:
        os.close(padre)
    if len(datos) > MAX_JSON:
        raise ValueError("El plan supera 16 MiB.")
    plan = json.loads(datos.decode("utf-8-sig"), object_pairs_hook=sin_claves_repetidas)
    if not isinstance(plan, dict) or plan.get("version") != VERSION:
        raise ValueError("Formato de plan no admitido.")
    if not isinstance(plan.get("contenido"), dict):
        raise ValueError("Falta el contenido del plan.")
    for clave in ("origen", "destino"):
        if not isinstance(plan.get(clave), str) or not Path(plan[clave]).is_absolute():
            raise ValueError("Ruta absoluta inválida en el plan.")
        absoluta(plan[clave])
    cantidad = 0
    nombres = set()
    for clave in ("archivos", "carpetas"):
        lista = plan["contenido"].get(clave)
        if not isinstance(lista, list):
            raise ValueError("Lista inválida en el plan.")
        cantidad += len(lista)
        for registro in lista:
            partes_relativas(registro["ruta"])
            if registro["ruta"] in nombres:
                raise ValueError("Ruta repetida en el plan.")
            nombres.add(registro["ruta"])
    if cantidad > MAX_ENTRADAS:
        raise ValueError("Demasiadas entradas en el plan.")
    return plan


def copiar_archivo(origen_fd, destino_fd, registro):
    partes = partes_relativas(registro["ruta"])
    padre_rel = "/".join(partes[:-1])
    entrada_dir = abrir_relativo(origen_fd, padre_rel) if padre_rel else os.dup(origen_fd)
    try:
        salida_dir = abrir_relativo(destino_fd, padre_rel) if padre_rel else os.dup(destino_fd)
        try:
            with os.fdopen(abrir_archivo(entrada_dir, partes[-1]), "rb") as entrada:
                if estado(os.fstat(entrada.fileno())) != registro["estado"]:
                    raise ValueError("El origen cambió: " + repr(registro["ruta"]))
                nuevo = os.open(partes[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                0o600, dir_fd=salida_dir)
                digest = hashlib.sha256()
                with os.fdopen(nuevo, "wb") as salida:
                    while bloque := entrada.read(BLOQUE):
                        salida.write(bloque)
                        digest.update(bloque)
                    salida.flush()
                    fecha = registro["estado"]["mtime_ns"]
                    os.utime(salida.fileno(), ns=(fecha, fecha))
                    os.fsync(salida.fileno())
                if digest.hexdigest() != registro["sha256"] or estado(os.fstat(entrada.fileno())) != registro["estado"]:
                    raise ValueError("El origen cambió durante la copia: " + repr(registro["ruta"]))
            metadata, copia_digest = digest_archivo(salida_dir, partes[-1])
            if copia_digest != registro["sha256"] or metadata["bytes"] != registro["estado"]["bytes"]:
                raise ValueError("La copia no coincide: " + repr(registro["ruta"]))
        finally:
            os.close(salida_dir)
    finally:
        os.close(entrada_dir)


def informe_en_directorio(fd, informe):
    temporal = ".resultado-" + uuid.uuid4().hex + ".tmp"
    nuevo = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    with os.fdopen(nuevo, "w", encoding="utf-8") as salida:
        json.dump(informe, salida, ensure_ascii=False, indent=2)
        salida.write("\n")
        salida.flush()
        os.fsync(salida.fileno())
    os.replace(temporal, "resultado.json", src_dir_fd=fd, dst_dir_fd=fd)
    os.fsync(fd)


def copiar(plan):
    origen, destino = absoluta(plan["origen"]), absoluta(plan["destino"])
    # Reanaliza el árbol completo antes de crear el destino. Un plan antiguo no se ejecuta.
    actual = crear_plan(origen, destino)
    for clave in ("contenido", "padre_destino", "bytes", "margen_bytes"):
        if actual[clave] != plan.get(clave):
            raise ValueError("El origen o destino cambió desde el plan; genera un plan nuevo.")
    if actual["libres_al_planificar"] < actual["bytes"] + actual["margen_bytes"]:
        raise ValueError("No hay espacio libre suficiente para la copia y su margen de 16 MiB.")
    raiz = abrir_dir(origen)
    try:
        if estado(os.fstat(raiz)) != plan["contenido"]["raiz"]:
            raise ValueError("El origen cambió antes de copiar.")
        padre = abrir_dir(destino.parent)
        try:
            if identidad(os.fstat(padre)) != plan["padre_destino"]:
                raise ValueError("El directorio padre del destino cambió.")
            os.mkdir(destino.name, mode=0o700, dir_fd=padre)
            trabajo = os.open(destino.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=padre)
            os.fsync(padre)
            try:
                informe = {"version": VERSION, "resultado": "incompleto", "archivos_verificados": 0,
                           "origen": str(origen), "destino": str(destino / "archivos")}
                informe_en_directorio(trabajo, informe)
                try:
                    os.mkdir("archivos", mode=0o700, dir_fd=trabajo)
                    datos = os.open("archivos", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=trabajo)
                    try:
                        for registro in sorted(plan["contenido"]["carpetas"], key=lambda d: len(partes_relativas(d["ruta"]))):
                            partes = partes_relativas(registro["ruta"])
                            rel = "/".join(partes[:-1])
                            nivel = abrir_relativo(datos, rel) if rel else os.dup(datos)
                            try:
                                os.mkdir(partes[-1], mode=0o700, dir_fd=nivel)
                                os.fsync(nivel)
                            finally:
                                os.close(nivel)
                        for registro in plan["contenido"]["archivos"]:
                            copiar_archivo(raiz, datos, registro)
                            informe["archivos_verificados"] += 1
                        if inspeccionar(raiz) != plan["contenido"]:
                            raise ValueError("El origen cambió durante el proceso; la copia queda incompleta.")
                        # Sincroniza los directorios que contienen los archivos nuevos.
                        for registro in plan["contenido"]["carpetas"]:
                            nivel = abrir_relativo(datos, registro["ruta"])
                            try:
                                os.fsync(nivel)
                            finally:
                                os.close(nivel)
                        os.fsync(datos)
                    finally:
                        os.close(datos)
                    informe.update(resultado="correcto", bytes=plan["bytes"],
                                   archivos=[{"ruta": a["ruta"], "sha256": a["sha256"], "bytes": a["estado"]["bytes"]}
                                             for a in plan["contenido"]["archivos"]])
                    informe_en_directorio(trabajo, informe)
                except BaseException as error:
                    informe.update(resultado="incompleto", error=str(error))
                    try:
                        informe_en_directorio(trabajo, informe)
                    except OSError:
                        pass  # El informe inicial ya indica incompleto, por ejemplo si el disco se llena.
                    raise
                return informe
            finally:
                os.close(trabajo)
        finally:
            os.close(padre)
    finally:
        os.close(raiz)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="accion", required=True)
    preparar = sub.add_parser("plan", help="Lee los archivos y guarda un plan sin copiarlos.")
    preparar.add_argument("--origen", required=True)
    preparar.add_argument("--destino", required=True)
    preparar.add_argument("--guardar", required=True)
    ejecutar = sub.add_parser("copiar", help="Ejecuta un plan revisado en un destino nuevo.")
    ejecutar.add_argument("--plan", required=True)
    args = parser.parse_args(argv)
    try:
        if not sys.platform.startswith("linux"):
            raise ValueError("Esta versión está preparada para Linux.")
        if args.accion == "plan":
            origen, destino, guardar = absoluta(args.origen), absoluta(args.destino), absoluta(args.guardar)
            if dentro(guardar, origen) or dentro(guardar, destino):
                raise ValueError("Guarda el plan fuera del origen y del destino.")
            print("Analizando la carpeta y calculando las huellas de sus archivos...", flush=True)
            plan = crear_plan(origen, destino)
            escribir_json_nuevo(guardar, plan)
            print("PLAN PREPARADO — todavía no se ha copiado nada")
            print("Origen: " + repr(str(origen)))
            print("Destino de archivos: " + repr(str(destino / "archivos")))
            print("Archivos: " + str(len(plan["contenido"]["archivos"])))
            print("Subcarpetas: " + str(len(plan["contenido"]["carpetas"])))
            print("Tamaño: " + str(plan["bytes"]) + " bytes (" + str(round(plan["bytes"] / 1048576, 2)) + " MiB)")
            print("Espacio libre en destino: " + str(round(plan["libres_al_planificar"] / 1073741824, 2)) + " GiB")
            print("Plan: " + repr(str(guardar)))
            if plan["libres_al_planificar"] < plan["bytes"] + plan["margen_bytes"]:
                print("AVISO: espacio insuficiente; la copia se bloqueará.")
        else:
            print("Comprobando el plan antes de copiar...", flush=True)
            informe = copiar(leer_plan(args.plan))
            print("COPIA COMPLETADA Y VERIFICADA")
            print("Archivos verificados: " + str(informe["archivos_verificados"]))
            print("Destino: " + repr(informe["destino"]))
            print("Los archivos originales se conservan.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        print("ERROR: " + repr(str(error)), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrumpido. No se declara la copia completa; se conservan los originales.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
