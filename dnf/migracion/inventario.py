#!/usr/bin/env python3
"""Véspera Migración 0.2: inventario local y acotado, sin transferencia."""
import argparse
import configparser
import errno
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile

VERSION = "0.2"
GROUPS = {
    "candidata": "Lanzadores candidatos a aplicaciones",
    "ajustes": "Ajustes y configuración",
    "sin_menu": "Lanzadores marcados NoDisplay",
    "condicional": "Lanzadores con condiciones de visibilidad",
    "por_revisar": "Entradas por revisar",
}
CATEGORIES = {
    "documentos": ("DOCUMENTS", ("Documents", "Documentos")),
    "imagenes": ("PICTURES", ("Pictures", "Imágenes", "Imagenes")),
    "escritorio": ("DESKTOP", ("Desktop", "Escritorio")),
    "descargas": ("DOWNLOAD", ("Downloads", "Descargas")),
    "musica": ("MUSIC", ("Music", "Música", "Musica")),
    "videos": ("VIDEOS", ("Videos", "Vídeos")),
}


class Source:
    """Descriptores relativos: no seguir symlinks ni abrir dispositivos/FIFO.

    La raíz se elige explícitamente. No es una instantánea ni una barrera
    frente a cambios concurrentes de un sistema hostil. Usar fuentes de confianza.
    """
    def __init__(self, root, limit=5000):
        self.root = Path(root).resolve(strict=True)
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.limit = limit
        self.warnings = []

    def close(self):
        os.close(self.fd)

    def warn(self, message):
        if len(self.warnings) < 100 and message not in self.warnings:
            self.warnings.append(message)

    def open(self, relative, directory=False):
        p = PurePosixPath(relative)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError("Ruta fuera de la raíz seleccionada")
        fd = os.dup(self.fd)
        try:
            for index, part in enumerate(p.parts):
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                if index < len(p.parts) - 1 or directory:
                    flags |= os.O_DIRECTORY
                next_fd = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = next_fd
            mode = os.fstat(fd).st_mode
            if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
                raise OSError(errno.EINVAL, "Tipo de archivo no admitido")
            return fd
        except BaseException:
            os.close(fd)
            raise

    def error(self, path, exc):
        if exc.errno != errno.ENOENT:
            self.warn(f"No se pudo consultar {path}: {exc.strerror}")

    def is_dir(self, path):
        try:
            fd = self.open(path, directory=True)
            os.close(fd)
            return True
        except OSError as exc:
            self.error(path, exc)
            return False

    def text(self, path, max_bytes=262144):
        try:
            with os.fdopen(self.open(path), "rb") as stream:
                data = stream.read(max_bytes + 1)
            if len(data) > max_bytes:
                self.warn(f"Archivo de metadatos demasiado grande; omitido: {path}")
                return None
            return data.decode("utf-8", errors="replace")
        except OSError as exc:
            self.error(path, exc)
            return None

    def entries(self, path):
        result = []
        try:
            fd = self.open(path, directory=True)
            try:
                with os.scandir(fd) as entries:
                    for n, entry in enumerate(entries):
                        if n >= self.limit:
                            self.warn(f"Listado parcial: {path}; límite {self.limit} entradas")
                            break
                        if entry.is_symlink():
                            self.warn(f"Enlace simbólico omitido: {path}/{entry.name}")
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            result.append((entry.name, "directorio"))
                        elif entry.is_file(follow_symlinks=False):
                            result.append((entry.name, "archivo"))
            finally:
                os.close(fd)
        except OSError as exc:
            self.error(path, exc)
        return sorted(result)


def release_values(text):
    # Sólo leer claves conocidas; jamás ejecutar ni importar el archivo.
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r'(ID|ID_LIKE|VERSION_ID|PRETTY_NAME|NAME)=(.*)', line)
        if match:
            value = match[2].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            result[match[1]] = value
    return result


def read_release(source):
    """Reconocer sólo el alias conocido; abrir su destino relativo a la fuente.

    No resolver enlaces arbitrarios ni acceder al /usr del equipo anfitrión.
    Cada apertura sigue usando O_NOFOLLOW, incluso después de readlink.
    """
    target = None
    try:
        fd = source.open("etc", directory=True)
        try:
            try:
                target = os.readlink("os-release", dir_fd=fd)
            except OSError as exc:
                if exc.errno not in (errno.EINVAL, errno.ENOENT):
                    source.error("etc/os-release", exc)
        finally:
            os.close(fd)
    except OSError as exc:
        source.error("etc", exc)
    if target in ("../usr/lib/os-release", "/usr/lib/os-release"):
        release = source.text("usr/lib/os-release")
        if not release:
            source.warn("El alias etc/os-release no tiene un destino legible en usr/lib/os-release")
        return release, "usr/lib/os-release"
    if target is not None:
        source.warn("Enlace no admitido en etc/os-release; se intenta usr/lib/os-release")
    else:
        release = source.text("etc/os-release")
        if release:
            return release, "etc/os-release"
    return source.text("usr/lib/os-release"), "usr/lib/os-release"


def classify_launcher(name, entry):
    """Clasificación orientativa, no demuestra instalación ni compatibilidad."""
    metadata = {
        "NoDisplay": entry.get("NoDisplay", "false"),
        "Categories": entry.get("Categories", ""),
        "OnlyShowIn": entry.get("OnlyShowIn", ""),
        "NotShowIn": entry.get("NotShowIn", ""),
        "tiene_TryExec": bool(entry.get("TryExec", "")),
    }
    categories = set(metadata["Categories"].split(";"))
    if name.startswith("kcm_"):
        group, reason = "ajustes", "Heurística: nombre de archivo con prefijo kcm_"
    elif metadata["NoDisplay"].lower() == "true":
        group, reason = "sin_menu", "El lanzador declara NoDisplay=true; puede pertenecer a una aplicación"
    elif metadata["NoDisplay"].lower() not in ("true", "false"):
        group, reason = "por_revisar", "Valor NoDisplay no reconocido"
    elif "Settings" in categories:
        group, reason = "ajustes", "El lanzador declara la categoría Settings"
    elif metadata["OnlyShowIn"] or metadata["NotShowIn"] or metadata["tiene_TryExec"]:
        group, reason = "condicional", "Visibilidad condicionada; no se evaluó el entorno ni TryExec"
    else:
        group, reason = "candidata", "Sin las marcas anteriores; requiere confirmar el paquete correspondiente"
    return {"grupo": group, "motivo": reason}, metadata


def folders(source, home, linux):
    configured = {}
    if linux:
        text = source.text(f"{home}/.config/user-dirs.dirs") or ""
        for line in text.splitlines():
            match = re.fullmatch(r'XDG_([A-Z]+)_DIR="([^"\n]*)"\s*', line.strip())
            if not match:
                continue
            value = match[2]
            if value == "$HOME" or value == "/" + home:
                configured[match[1]] = None  # Carpeta desactivada por XDG.
                continue
            if value.startswith("$HOME/"):
                value = home + value[5:]
            elif value.startswith("/" + home + "/"):
                value = value[1:]
            else:
                source.warn(f"Carpeta XDG externa o no admitida: {home}, {match[1]}")
                configured[match[1]] = None
                continue
            if "$" in value or ".." in PurePosixPath(value).parts or "\\" in value:
                source.warn(f"Ruta XDG omitida: {home}, {match[1]}")
                configured[match[1]] = None
            else:
                configured[match[1]] = value
    found = []
    for category, (key, names) in CATEGORIES.items():
        paths = [configured[key]] if key in configured else [f"{home}/{name}" for name in names]
        for path in paths:
            if path and source.is_dir(path):
                found.append({"categoria": category, "ruta": path})
    if not linux:
        for name, kind in source.entries(home):
            if kind == "directorio" and (name == "OneDrive" or name.startswith("OneDrive - ")):
                found.append({"categoria": "nube_por_comprobar", "ruta": f"{home}/{name}"})
    return found


def linux_apps(source, directory, owner):
    result = []
    for name, kind in source.entries(directory):
        if kind != "archivo" or not name.endswith(".desktop"):
            continue
        path = f"{directory}/{name}"
        text = source.text(path, 65536)
        if text is None:
            continue
        cfg = configparser.ConfigParser(interpolation=None, strict=False)
        cfg.optionxform = str
        try:
            cfg.read_string(text)
            entry = cfg["Desktop Entry"]
            if entry.get("Type") != "Application" or entry.get("Hidden", "false").lower() == "true":
                continue
            classification, metadata = classify_launcher(name, entry)
            result.append({"nombre": entry.get("Name[es]", entry.get("Name", name)),
                           "evidencia": "lanzador_desktop", "ruta": path,
                           "usuario": owner, "compatibilidad": "no_evaluada",
                           "clasificacion": classification, "metadatos_desktop": metadata})
        except (configparser.Error, KeyError):
            source.warn(f"Lanzador no válido: {path}")
    return result


def scan(root, limit=5000):
    source = Source(root, limit)
    try:
        release, release_path = read_release(source)
        windows = source.is_dir("Windows/System32/config") and source.is_dir("Users")
        if bool(release) == bool(windows):
            raise ValueError("Origen ambiguo o no reconocido. Selecciona la raíz montada de un único sistema.")
        linux = bool(release)
        system = {"familia": "linux", **release_values(release)} if linux else {
            "familia": "windows", "NAME": "Windows (versión no determinada)",
            "evidencia": "estructura Windows/System32/config y Users"}
        if linux:
            system["archivo_identificacion"] = release_path
        users, apps = [], []
        passwd = {}
        if linux:
            for line in (source.text("etc/passwd") or "").splitlines():
                parts = line.split(":")
                if len(parts) == 7 and parts[5].startswith("/home/"):
                    # No conservar el campo de contraseña, GECOS ni shell.
                    passwd[parts[5].lstrip("/")] = parts[0]
        base = "home" if linux else "Users"
        for name, kind in source.entries(base):
            if kind != "directorio":
                continue
            if not linux and name.casefold() in {"public", "default", "default user", "all users"}:
                continue
            home = f"{base}/{name}"
            user = {"nombre": passwd.get(home, name), "ruta": home,
                    "evidencia": "passwd_y_directorio" if home in passwd else "directorio_de_perfil",
                    "carpetas": folders(source, home, linux)}
            users.append(user)
            if linux:
                apps.extend(linux_apps(source, f"{home}/.local/share/applications", user["nombre"]))
        if linux:
            for directory in ("usr/share/applications", "usr/local/share/applications"):
                apps.extend(linux_apps(source, directory, None))
        else:
            for directory in ("Program Files", "Program Files (x86)"):
                for name, kind in source.entries(directory):
                    if kind == "directorio" and name != "Common Files":
                        apps.append({"nombre": name, "evidencia": "carpeta_candidata_no_confirmada",
                                     "ruta": f"{directory}/{name}", "usuario": None,
                                     "compatibilidad": "no_evaluada",
                                     "clasificacion": {"grupo": "por_revisar",
                                                       "motivo": "Directorio; instalación no confirmada"}})
        counts = {group: sum(a["clasificacion"]["grupo"] == group for a in apps)
                  for group in GROUPS}
        return {
            "version": VERSION, "modo": "inventario_sin_transferencia", "sistema": system,
            "usuarios": users, "aplicaciones": apps, "avisos": source.warnings,
            "resumen_lanzadores": {"total_entradas": len(apps), "grupos": counts,
                                    "programas_unicos": None},
            "limites": [
                "Sólo carpetas habituales: no es un inventario completo ni una copia de seguridad.",
                "No se leen documentos, fotos, contraseñas, cookies, tokens ni claves.",
                "No se calculan tamaños ni se recorren archivos personales; no se prueban permisos de copia.",
                "Enlaces simbólicos y archivos especiales se omiten, salvo el alias conocido de os-release. Un montaje de sólo lectura debe prepararse aparte.",
                "Los lanzadores no prueban paquetes instalados; carpetas de programas Windows son sólo candidatos.",
                "Clasificación orientativa: NoDisplay no significa componente interno. No se deduplican programas ni se resuelven prioridades de lanzadores por usuario.",
                "No se lee el Registro, no se detecta BitLocker ni se evalúa Bottles o una alternativa Linux.",
                "Perfiles externos a home/Users, rutas redirigidas, Flatpak y datos sólo en la nube pueden faltar.",
                "No se conserva una instantánea: archivos y montajes pueden cambiar durante la consulta.",
            ]}
    finally:
        source.close()


def demo(base):
    """Dos árboles artificiales; nunca usa documentos reales del usuario."""
    base = Path(base)
    fixtures = {
        "linux/etc/os-release": 'ID=fedora\nPRETTY_NAME="Fedora Linux (simulación)"\n',
        "linux/etc/passwd": 'demo:x:1000:1000:Demo:/home/demo:/bin/bash\n',
        "linux/home/demo/.config/user-dirs.dirs": 'XDG_DOCUMENTS_DIR="$HOME/Documentos"\n',
        "linux/home/demo/Documentos/ejemplo.txt": "Documento ficticio; el inventario no lee su contenido.",
        "linux/home/demo/Imágenes/ejemplo.txt": "Marcador, no es una foto.",
        "linux/usr/share/applications/org.kde.krita.desktop": '[Desktop Entry]\nType=Application\nName=Krita\nExec=NO_EJECUTAR\n',
        "windows/Windows/System32/config/MARCADOR": "No es una instalación real de Windows.",
        "windows/Users/demo/Documents/ejemplo.txt": "Datos ficticios.",
        "windows/Users/demo/Pictures/ejemplo.txt": "Datos ficticios.",
        "windows/Users/demo/OneDrive/ejemplo.txt": "Disponibilidad local no comprobada.",
        "windows/Program Files/Programa de ejemplo/MARCADOR": "No hay ejecutables.",
    }
    for relative, content in fixtures.items():
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return [scan(base / "linux"), scan(base / "windows")]


def clean(value):
    # No interpretar secuencias de terminal procedentes de nombres ajenos.
    return "".join(c if c.isprintable() else "?" for c in str(value))


def display(report):
    system = report["sistema"]
    print("Sistema:", clean(system.get("PRETTY_NAME", system.get("NAME", system["familia"]))))
    print("Perfiles:", len(report["usuarios"]))
    for user in report["usuarios"]:
        print(" -", clean(user["nombre"]), "[" + user["evidencia"] + "]")
        for folder in user["carpetas"]:
            print("    ", folder["categoria"] + ":", clean(folder["ruta"]))
    print("Entradas de lanzadores/candidatos:", len(report["aplicaciones"]))
    for group, label in GROUPS.items():
        print(" -", label + ":", report["resumen_lanzadores"]["grupos"][group])
    print("Muestra (candidatos primero; no es un recuento de programas únicos):")
    ordered = sorted(report["aplicaciones"], key=lambda a: (
        list(GROUPS).index(a["clasificacion"]["grupo"]), a["nombre"].casefold(), a["ruta"]))
    for app in ordered[:20]:
        print(" -", clean(app["nombre"]), "[" + app["clasificacion"]["grupo"] + "]")
    if len(report["aplicaciones"]) > 20:
        print("   Más entradas disponibles con --json.")
    for warning in report["avisos"]:
        print("Aviso:", clean(warning))
    print("Inventario parcial: no se copió nada ni se evaluó compatibilidad.")
    print("No incluye contenido personal, credenciales ni una lista completa de programas.\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Crear y examinar ejemplos temporales ficticios")
    mode.add_argument("--origen", type=Path, help="Raíz del sistema que quieres consultar, por ejemplo / en una VM")
    parser.add_argument("--json", action="store_true", help="Imprimir informe JSON; no enviarlo a Internet")
    args = parser.parse_args(argv)
    try:
        if args.demo:
            with tempfile.TemporaryDirectory(prefix="vespera-migracion-demo-") as directory:
                reports = demo(directory)
        else:
            reports = [scan(args.origen)]
        if args.json:
            print(json.dumps(reports, ensure_ascii=True, indent=2))
        else:
            print("Véspera Migración", VERSION, "—", "SIMULACIÓN" if args.demo else "INVENTARIO LOCAL")
            for report in reports:
                display(report)
    except (OSError, ValueError) as exc:
        print("No se pudo completar el inventario:", clean(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
