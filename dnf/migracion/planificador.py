#!/usr/bin/env python3
"""Planificador offline: lee inventarios, escribe propuestas, nunca las ejecuta."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PureWindowsPath
import stat
import sys
import unicodedata
import uuid

MAX_BYTES = 8 * 1024 * 1024


def cargar_json(ruta):
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(ruta, flags)
    with os.fdopen(fd, "rb") as entrada:
        if not stat.S_ISREG(os.fstat(entrada.fileno()).st_mode):
            raise ValueError("La entrada debe ser un archivo regular.")
        datos = entrada.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ValueError("El JSON supera el límite de 8 MiB.")
    return json.loads(datos.decode("utf-8-sig"))


def texto(valor, campo):
    if not isinstance(valor, str) or len(valor) > 32768:
        raise ValueError("Campo de texto inválido: " + campo)
    return valor


def validar(datos):
    if isinstance(datos, list):
        if len(datos) != 1:
            raise ValueError("Se requiere un único informe de Windows.")
        datos = datos[0]
    if not isinstance(datos, dict) or datos.get("version") != "0.1-windows":
        raise ValueError("Esta versión admite inventarios 0.1-windows exclusivamente.")
    for campo, limite in (("aplicaciones", 10000), ("usuarios", 100)):
        if not isinstance(datos.get(campo), list) or len(datos[campo]) > limite:
            raise ValueError("Lista inválida: " + campo)
    for app in datos["aplicaciones"]:
        if not isinstance(app, dict):
            raise ValueError("Entrada de aplicación inválida.")
        texto(app.get("nombre"), "nombre")
        for campo in ("editor", "version", "evidencia", "ambito", "vista_registro", "clave_registro"):
            texto(app.get(campo, ""), campo)
        if not isinstance(app.get("clasificacion", {}), dict):
            raise ValueError("Clasificación inválida.")
        texto(app.get("clasificacion", {}).get("grupo", "por_revisar"), "grupo")
    total_carpetas = 0
    for usuario in datos["usuarios"]:
        if not isinstance(usuario, dict) or not isinstance(usuario.get("carpetas"), list):
            raise ValueError("Perfil inválido.")
        texto(usuario.get("nombre"), "usuario")
        total_carpetas += len(usuario["carpetas"])
        if total_carpetas > 1000:
            raise ValueError("Demasiadas carpetas declaradas.")
        for carpeta in usuario["carpetas"]:
            if not isinstance(carpeta, dict):
                raise ValueError("Carpeta inválida.")
            texto(carpeta.get("ruta"), "ruta")
            texto(carpeta.get("categoria"), "categoria")
    return datos


def consolidar(apps):
    """Solo consolida entradas de registro idénticas salvo su vista."""
    grupos = []
    indice = {}
    for numero, app in enumerate(apps, 1):
        elegible = (app.get("evidencia") == "registro_uninstall"
                    and app.get("clave_registro")
                    and app.get("ambito") in ("CurrentUser", "LocalMachine")
                    and app.get("vista_registro") in ("Registry32", "Registry64"))
        clave = json.dumps({k: v for k, v in app.items() if k != "vista_registro"},
                           sort_keys=True, ensure_ascii=False) if elegible else None
        if clave is not None and clave in indice:
            grupo = grupos[indice[clave]]
            grupo["entradas_origen"].append(numero)
            grupo["vistas_registro"].append(app["vista_registro"])
        else:
            if clave is not None:
                indice[clave] = len(grupos)
            grupos.append({"original": app, "entradas_origen": [numero],
                           "vistas_registro": [app["vista_registro"]] if elegible else []})
    return grupos


def ruta_windows(ruta):
    p = PureWindowsPath(ruta)
    if not p.is_absolute() or ".." in p.parts or "\x00" in ruta:
        return None
    if str(p).startswith(("\\\\?\\", "\\\\.\\")):
        return None
    return p


def plan_carpetas(usuarios):
    carpetas = []
    for usuario in usuarios:
        for carpeta in usuario["carpetas"]:
            carpetas.append({"id": "carpeta-" + str(len(carpetas) + 1),
                             "usuario": usuario["nombre"], "categoria": carpeta["categoria"],
                             "ruta_declarada": carpeta["ruta"], "seleccionada": False,
                             "disponibilidad": "no_comprobada", "bytes": None,
                             "ruta_analizable": ruta_windows(carpeta["ruta"]) is not None})
    relaciones = []
    for i, a in enumerate(carpetas):
        pa = ruta_windows(a["ruta_declarada"])
        if pa is None:
            continue
        for b in carpetas[i + 1:]:
            pb = ruta_windows(b["ruta_declarada"])
            if pb is None:
                continue
            if pa == pb:
                relaciones.append({"tipo": "misma_ruta", "a": a["id"], "b": b["id"]})
            elif pa in pb.parents:
                relaciones.append({"tipo": "contiene", "padre": a["id"], "hija": b["id"]})
            elif pb in pa.parents:
                relaciones.append({"tipo": "contiene", "padre": b["id"], "hija": a["id"]})
    return carpetas, relaciones


def crear_plan(datos, catalogo, prioridades=()):
    datos = validar(datos)
    prioridades = {p.casefold() for p in prioridades}
    apps = []
    for grupo in consolidar(datos["aplicaciones"]):
        original = grupo["original"]
        nombre = original["nombre"]
        coincidencias = [r for r in catalogo["aplicaciones"]
                        if nombre.casefold() == r["nombre"].casefold()
                        and original.get("editor", "").casefold() in
                        [e.casefold() for e in r["editores"]]]
        ruta = coincidencias[0] if len(coincidencias) == 1 else None
        apps.append({**grupo, "prioritaria": nombre.casefold() in prioridades,
                     "ruta_propuesta": ruta["ruta_propuesta"] if ruta else "pendiente_investigacion",
                     "coincidencia_catalogo": ruta["id"] if ruta else None,
                     "fuentes": [ruta["fuente"]] if ruta else [],
                     "fuente_revisada": ruta.get("revisado", catalogo["revisado"]) if ruta else None,
                     "pendiente": ruta["pendiente"] if ruta else
                     "Identificar el producto y comprobar opciones Linux/Bottles; no se declara incompatibilidad.",
                     "estado": "propuesta_sin_prueba", "seleccionada": False,
                     "ajustes_localizados": False, "credenciales_transferibles": False})
    carpetas, relaciones = plan_carpetas(datos["usuarios"])
    nombres = {a["original"]["nombre"].casefold() for a in apps}
    return {"version": "0.1-plan", "modo": "solo_plan_sin_transferencia",
            "simulacion": bool(datos.get("simulacion", False)),
            "creado_utc": datetime.now(timezone.utc).isoformat(),
            "catalogo_version": catalogo["version"],
            "catalogo_revisado": catalogo["revisado"],
            "resumen": {"entradas_originales": len(datos["aplicaciones"]),
                        "registros_consolidados": len(apps),
                        "entradas_repetidas": len(datos["aplicaciones"]) - len(apps),
                        "propuestas_linux": sum(a["ruta_propuesta"] == "version_linux" for a in apps),
                        "pendientes_investigacion": sum(a["ruta_propuesta"] == "pendiente_investigacion" for a in apps),
                        "carpetas": len(carpetas), "solapamientos": len(relaciones)},
            "prioridades_no_encontradas": sorted(prioridades - nombres),
            "aplicaciones": apps, "carpetas": carpetas, "solapamientos": relaciones,
            "limites": ["No instala ni ejecuta programas; no accede a Internet.",
                        "Solo lee el JSON y el catálogo: no inspecciona las rutas declaradas.",
                        "Relaciones de rutas textuales; no resuelve enlaces, uniones ni archivos de nube.",
                        "No estima espacio ni confirma disponibilidad local.",
                        f"Catálogo de {len(catalogo['aplicaciones'])} productos; ninguna receta de Bottles probada.",
                        "No transfiere configuraciones, contraseñas ni sesiones.",
                        "Las coincidencias de catálogo no verifican la autenticidad del programa instalado."]}


def visible(s):
    # No interpretar secuencias de control provenientes del inventario en terminal.
    return "".join(c if not unicodedata.category(c).startswith("C") else "?" for c in str(s))


def resumen(plan):
    r = plan["resumen"]
    lineas = ["Véspera Planificador — SOLO PLAN",
              "Entradas originales: " + str(r["entradas_originales"]),
              "Registros tras consolidar: " + str(r["registros_consolidados"]),
              "Entradas repetidas consolidadas: " + str(r["entradas_repetidas"]),
              "Propuestas de versión Linux: " + str(r["propuestas_linux"]),
              "Pendientes de investigación: " + str(r["pendientes_investigacion"]),
              "Carpetas declaradas: " + str(r["carpetas"]),
              "Relaciones de solapamiento: " + str(r["solapamientos"]),
              "Registros prioritarios: " + str(sum(a["prioritaria"] for a in plan["aplicaciones"])),
              "\nAplicaciones prioritarias o con propuesta:"]
    for a in plan["aplicaciones"]:
        if a["prioritaria"] or a["coincidencia_catalogo"]:
            lineas.append(" - " + visible(a["original"]["nombre"]) + ": " + a["ruta_propuesta"]
                          + (" [PRIORITARIA]" if a["prioritaria"] else ""))
            lineas.append("   " + a["pendiente"])
    if plan["prioridades_no_encontradas"]:
        lineas.append("Prioridades sin coincidencia exacta: " + visible(", ".join(plan["prioridades_no_encontradas"])))
    lineas.append("\nCarpetas: disponibilidad y tamaño todavía desconocidos.")
    por_id = {c["id"]: c for c in plan["carpetas"]}
    for relacion in plan["solapamientos"]:
        if relacion["tipo"] == "contiene":
            a, b = relacion["padre"], relacion["hija"]
            verbo = " contiene "
        else:
            a, b = relacion["a"], relacion["b"]
            verbo = " coincide con "
        lineas.append(" - " + visible(por_id[a]["categoria"]) + verbo + visible(por_id[b]["categoria"]))
    lineas.extend(["\nNo se copió ni instaló nada. Ninguna aplicación está seleccionada.",
                   "El resto de las entradas se conserva en plan.json. No son un recuento de programas únicos."])
    return "\n".join(lineas) + "\n"


def guardar(plan, directorio):
    directorio = Path(directorio)
    # Rechaza todo destino existente, incluso enlaces: nunca sobrescribe resultados.
    directorio.mkdir(mode=0o700)
    for nombre, contenido in (("plan.json", json.dumps(plan, ensure_ascii=False, indent=2) + "\n"),
                              ("resumen.txt", resumen(plan))):
        with (directorio / nombre).open("x", encoding="utf-8") as salida:
            salida.write(contenido)


def demo():
    def app(nombre, editor, vista="Registry64"):
        return {"nombre": nombre, "editor": editor, "version": "ejemplo",
                "evidencia": "registro_uninstall", "ambito": "CurrentUser",
                "clave_registro": "Software\\Demo\\" + nombre, "vista_registro": vista}
    return {"version": "0.1-windows", "simulacion": True,
            "aplicaciones": [app("Blender", "Blender Foundation"),
                             app("USBHelperLauncher", "FailedShack"),
                             app("USBHelperLauncher", "FailedShack", "Registry32")],
            "usuarios": [{"nombre": "demo", "carpetas": [
                {"categoria": "nube_por_comprobar", "ruta": "C:\\Users\\demo\\OneDrive"},
                {"categoria": "documentos", "ruta": "C:\\Users\\demo\\OneDrive\\Documentos"}]}]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modo = parser.add_mutually_exclusive_group(required=True)
    modo.add_argument("--inventario", type=Path)
    modo.add_argument("--demo", action="store_true")
    parser.add_argument("--priorizar", action="append", default=[], metavar="NOMBRE_EXACTO")
    parser.add_argument("--salida", type=Path, help="Carpeta nueva; su padre debe existir.")
    args = parser.parse_args(argv)
    try:
        catalogo = cargar_json(Path(__file__).with_name("catalogo.json"))
        plan = crear_plan(demo() if args.demo else cargar_json(args.inventario), catalogo, args.priorizar)
        salida = args.salida or Path.cwd() / ("vespera-plan-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        guardar(plan, salida)
        print(resumen(plan), end="")
        print("Resultados: " + visible(salida.absolute()))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        print("ERROR: " + visible(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
