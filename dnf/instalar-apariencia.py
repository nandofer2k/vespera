#!/usr/bin/python3
"""Instala la apariencia de Véspera sobre Fedora KDE mutable / Plasma Login."""
import argparse
import configparser
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import struct
import tempfile

SPLASH = "usr/share/plasma/look-and-feel/com.vespera.desktop"
PLYMOUTH = "usr/share/plymouth/themes/vespera"
LOCK = {"Greeter": {"WallpaperPlugin": "org.kde.image"}, "Greeter][Wallpaper][org.kde.image][General": {"Image": "file:///usr/share/vespera/fondo.png", "PreviewImage": "file:///usr/share/vespera/fondo.png"}}
SPLASH_DEFAULT = {"KSplash": {"Theme": "com.vespera.desktop", "Engine": "KSplashQML"}}

GLOBAL_DEFAULTS = """[kdeglobals][KDE]
widgetStyle=Breeze

[kdeglobals][General]
ColorScheme=vespera-claro

[plasmarc][Theme]
name=default

[Wallpaper]
Image=Vespera

[ksplashrc][KSplash]
Theme=com.vespera.desktop
Engine=KSplashQML
"""

def desktop_palette(base):
    """Paleta completa: indicar solo ColorScheme no aplica sus colores."""
    palette = configparser.ConfigParser(interpolation=None)
    palette.optionxform = str
    palette.read_string((base / "usr/share/color-schemes/vespera-claro.colors").read_text())
    for section in ("Colors:Window", "Colors:Button", "Colors:View", "Colors:Selection"):
        if not palette.has_option(section, "BackgroundNormal"):
            raise ValueError(f"Esquema incompleto: falta {section}/BackgroundNormal")
    values = {s: dict(palette[s]) for s in palette.sections()
              if s.startswith(("Colors:", "ColorEffects:")) or s == "WM"}
    values["General"] = {"ColorScheme": "vespera-claro", "accentColorFromWallpaper": "false"}
    if palette.has_option("General", "shadeSortColumn"):
        values["General"]["shadeSortColumn"] = palette["General"]["shadeSortColumn"]
    values["KDE"] = {"LookAndFeelPackage": "com.vespera.desktop", "widgetStyle": "Breeze"}
    if palette.has_option("KDE", "contrast"):
        values["KDE"]["contrast"] = palette["KDE"]["contrast"]
    return values

def setup_wallpaper(source):
    """Fedora 45 usa JPEG XL en Plasma Setup; convertir antes de escribir destinos."""
    encoder = shutil.which("cjxl")
    if not encoder:
        raise ValueError("Falta cjxl. Instala libjxl-utils en el equipo donde preparas la ISO: sudo dnf install libjxl-utils")
    with tempfile.TemporaryDirectory(prefix="vespera-setup-") as temporary:
        output = Path(temporary) / "fondo-setup.jxl"
        result = subprocess.run(
            [encoder, str(source), str(output), "-d", "0", "-e", "3", "--num_threads=1"],
            capture_output=True, text=True)
        if result.returncode:
            raise ValueError(f"No se pudo convertir el fondo a JPEG XL: {result.stderr.strip()}")
        data = output.read_bytes()
        if len(data) < 16 or not data.startswith((b"\xff\x0a", b"\x00\x00\x00\x0cJXL \x0d\x0a\x87\x0a")):
            raise ValueError("cjxl no produjo un archivo JPEG XL válido.")
        return data

def desktop_payload(base):
    # Validar todos los recursos antes de escribir en el destino.
    desktop_palette(base)
    wallpaper = (base / "usr/share/vespera/fondo.png").read_bytes()
    if len(wallpaper) < 24 or wallpaper[:8] != b"\x89PNG\r\n\x1a\n" or wallpaper[12:16] != b"IHDR":
        raise ValueError("El fondo de Véspera no tiene una cabecera PNG válida.")
    width, height = struct.unpack(">II", wallpaper[16:24])
    if not width or not height:
        raise ValueError("El fondo tiene dimensiones inválidas.")
    scheme = (base / "usr/share/color-schemes/vespera-claro.colors").read_text()
    scheme = merge_ini(scheme, {"General": {"ColorScheme": "vespera-claro"}})
    metadata_path = base / SPLASH / "metadata.json"
    if not metadata_path.exists():
        metadata_path = base / SPLASH / "manifest.json"
    metadata = json.loads(metadata_path.read_text())
    if metadata.get("KPlugin", {}).get("Id") != "com.vespera.desktop":
        raise ValueError("No se encontró el tema global de Véspera esperado.")
    metadata["KPackageStructure"] = "Plasma/LookAndFeel"
    icon_script = ('applet.currentConfigGroup = ["General"];\n'
                   'applet.writeConfig("icon", "/usr/share/vespera/logo.png");\n'
                   'applet.reloadConfig();\n')
    files = {
        f"{SPLASH}/metadata.json": (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode(),
        f"{SPLASH}/contents/defaults": GLOBAL_DEFAULTS.encode(),
        # Incluir la paleta evita la conversión de nombres que hace KLookAndFeelManager.
        f"{SPLASH}/contents/colors": scheme.encode(),
        f"{SPLASH}/contents/plasmoidsetupscripts/org.kde.plasma.kickoff.js": icon_script.encode(),
        "usr/share/color-schemes/vespera-claro.colors": scheme.encode(),
        f"usr/share/wallpapers/Vespera/contents/images/{width}x{height}.png": wallpaper,
        "usr/share/wallpapers/Vespera/metadata.json": (json.dumps({
            "KPlugin": {"Id": "Vespera", "Name": "Véspera"},
            "KPackageStructure": "Wallpaper/Images"}, ensure_ascii=False, indent=2) + "\n").encode(),
    }
    # El paquete Fedora 45 parchea Next/*.png a Default/*.jxl.
    # Copia exclusiva de la cuenta temporal; no modifica el fondo global de Fedora.
    files["usr/share/vespera/fondo-setup.jxl"] = setup_wallpaper(base / "usr/share/vespera/fondo.png")
    tmpfiles = ["# Fondo exclusivo de la cuenta temporal de Plasma Setup.\n"]
    for directory in (".local", ".local/share", ".local/share/wallpapers",
                      ".local/share/wallpapers/Default",
                      ".local/share/wallpapers/Default/contents",
                      ".local/share/wallpapers/Default/contents/images",
                      ".local/share/wallpapers/Default/contents/images_dark"):
        tmpfiles.append(f"d /run/plasma-setup/{directory} 0755 plasma-setup plasma-setup - -\n")
    for folder in ("images", "images_dark"):
        for name in ("5120x2880.jxl", "1440x2960.jxl"):
            target = f"/run/plasma-setup/.local/share/wallpapers/Default/contents/{folder}/{name}"
            tmpfiles.append(f"C {target} 0644 plasma-setup plasma-setup - /usr/share/vespera/fondo-setup.jxl\n")
    files["usr/lib/tmpfiles.d/vespera-plasma-setup.conf"] = "".join(tmpfiles).encode()
    return {path: (data, 0o644) for path, data in files.items()}

def desktop_settings(base):
    palette = desktop_palette(base)
    return {f"{prefix}/{name}": values
            for prefix in ("etc/xdg", "etc/skel/.config")
            for name, values in (("kdeglobals", palette), ("plasmarc", {"Theme": {"name": "default"}}))}

def merge_ini(text, updates):
    """Actualizar únicamente claves concretas; conservar comentarios y otras secciones."""
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for section, entries in updates.items():
        for key, value in entries.items():
            start, end = None, len(lines)
            for i, line in enumerate(lines):
                stripped = line.strip()
                if stripped == f"[{section}]":
                    start = i + 1
                elif start is not None and stripped.startswith("["):
                    end = i
                    break
            if start is None:
                lines.extend([f"\n[{section}]\n", f"{key}={value}\n"])
                continue
            matches = [i for i in range(start, end) if re.match(r"^\s*" + re.escape(key) + r"\s*=", lines[i])]
            if matches:
                lines[matches[0]] = f"{key}={value}\n"
                for i in reversed(matches[1:]):
                    del lines[i]
            else:
                lines.insert(end, f"{key}={value}\n")
    return "".join(lines)

def payload(repo, scripts):
    base = repo / "files/system"
    copies = ["usr/share/vespera/fondo.png", "usr/share/vespera/logo.png", "usr/share/color-schemes/vespera-claro.colors", f"{PLYMOUTH}/vespera.plymouth", f"{PLYMOUTH}/vespera.script", f"{PLYMOUTH}/background.png", f"{SPLASH}/contents/splash/Splash.qml", f"{SPLASH}/contents/splash/images/vespera-splash.png"]
    copies += [f"{PLYMOUTH}/frame-{n:02}.png" for n in range(1, 12)]
    result = {}
    for relative in copies:
        src = base / relative
        if not src.is_file():
            raise ValueError(f"Falta el recurso {src}")
        result[relative] = (src.read_bytes(), 0o644)
    metadata = base / SPLASH / "metadata.json"
    if not metadata.exists():
        metadata = base / SPLASH / "manifest.json"
    data = json.loads(metadata.read_text())
    if data.get("KPlugin", {}).get("Id") != "com.vespera.desktop":
        raise ValueError("El identificador del tema de bienvenida no coincide.")
    result[f"{SPLASH}/metadata.json"] = ((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode(), 0o644)
    ff = (base / "etc/skel/.config/fastfetch/config.jsonc").read_bytes()
    result["usr/share/vespera/fastfetch.jsonc"] = (ff, 0o644)
    result["etc/skel/.config/fastfetch/config.jsonc"] = (ff, 0o644)
    result["etc/skel/.config/vespera/primer-inicio.pendiente"] = (b"v2\n", 0o644)
    result["usr/libexec/vespera-primer-inicio"] = ((scripts / "primer-inicio.py").read_bytes(), 0o755)
    result["etc/xdg/autostart/vespera-primer-inicio.desktop"] = (b"[Desktop Entry]\nType=Application\nName=Apariencia inicial de Vespera\nExec=/usr/libexec/vespera-primer-inicio\nOnlyShowIn=KDE;\nNoDisplay=true\nTerminal=false\n", 0o644)
    result.update(desktop_payload(base))
    return result

class Writer:
    def __init__(self, root):
        self.root = root.resolve()
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        self.backup = self.root / "var/lib/vespera/apariencia/respaldo" / stamp
        self.changes = []

    def path(self, relative):
        path = self.root / relative
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError(f"Destino inesperado o enlace simbólico: {path}")
        return path

    def write(self, relative, data, mode=0o644):
        dst = self.path(relative)
        if dst.exists() and dst.read_bytes() == data and (dst.stat().st_mode & 0o777) == mode:
            return
        existed = dst.exists()
        if existed:
            saved = self.backup / relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, saved)
        dst.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".vespera-", dir=dst.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                os.fchmod(stream.fileno(), mode)
            os.replace(temporary, dst)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        self.changes.append({"path": relative, "existed": existed})
        self.backup.mkdir(parents=True, exist_ok=True)
        (self.backup / "archivos.json").write_text(json.dumps(self.changes, indent=2) + "\n")

    def ini(self, relative, values):
        dst = self.path(relative)
        old = dst.read_text() if dst.exists() else ""
        self.write(relative, merge_ini(old, values).encode())

def install(repo, scripts, root):
    files = payload(repo, scripts)  # Leer todos los recursos antes de modificar el destino.
    settings = desktop_settings(repo / "files/system")
    writer = Writer(root)
    for relative in settings:
        writer.path(relative)
    for relative, (content, mode) in files.items():
        writer.path(relative)  # Validar destinos antes de empezar.
    for relative, (content, mode) in files.items():
        writer.write(relative, content, mode)
    for relative, values in settings.items():
        writer.ini(relative, values)
    # Valores heredados; las preferencias del usuario tienen prioridad.
    writer.ini("etc/xdg/kscreenlockerrc", LOCK)
    writer.ini("etc/xdg/ksplashrc", SPLASH_DEFAULT)
    writer.ini("etc/skel/.config/kscreenlockerrc", LOCK)
    writer.ini("etc/skel/.config/ksplashrc", SPLASH_DEFAULT)
    # No volver a imponer el fondo del greeter después de una elección del administrador.
    marker = root / "var/lib/vespera/apariencia/plasmalogin-inicializado"
    if not marker.exists():
        writer.ini("etc/plasmalogin.conf", {"Greeter": {"WallpaperPluginId": "org.kde.image"}, "Greeter][Wallpaper][org.kde.image][General": {"Image": "file:///usr/share/vespera/fondo.png"}})
        writer.write("var/lib/vespera/apariencia/plasmalogin-inicializado", b"v1\n")
    writer.ini("etc/plymouth/plymouthd.conf", {"Daemon": {"Theme": "vespera"}})
    old_autostart = root / "etc/xdg/autostart/vespera-primer-fondo.desktop"
    if old_autostart.exists():
        writer.ini("etc/xdg/autostart/vespera-primer-fondo.desktop", {"Desktop Entry": {"Hidden": "true"}})
    return writer

def check_host():
    if os.geteuid() != 0:
        raise ValueError("Para instalar en la VM, ejecuta con sudo.")
    if Path("/run/ostree-booted").exists():
        raise ValueError("Este instalador es para Fedora mutable, no para Atomic.")
    release = Path("/etc/os-release").read_text()
    if not re.search(r'^ID=(?:"fedora"|fedora)$', release, re.M):
        raise ValueError("Esta prueba requiere Fedora KDE sin modificar su ID.")
    manager = Path("/etc/systemd/system/display-manager.service").resolve().name
    if manager != "plasmalogin.service":
        raise ValueError(f"Se esperaba Plasma Login Manager; encontrado {manager}.")
    for command in ("dracut", "restorecon", "kwriteconfig6", "gdbus", "plasma-apply-colorscheme", "plasma-apply-wallpaperimage"):
        if not shutil.which(command):
            raise ValueError(f"Falta {command}; no se ha instalado la apariencia.")
    subprocess.run(["rpm", "-q", "plymouth-plugin-script"], check=True)
    source = subprocess.check_output(["findmnt", "-n", "-o", "SOURCE", "/"], text=True).strip().split("[")[0]
    types = subprocess.check_output(["lsblk", "-s", "-n", "-o", "TYPE", source], text=True).split()
    if "crypt" in types:
        raise ValueError("El Plymouth original no implementa el diálogo de descifrado. Antes de usarlo con este disco hay que añadirlo y probarlo.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--check", action="store_true", help="Comprobar recursos y requisitos, sin instalar.")
    parser.add_argument("--destdir", type=Path, help="Preparar archivos en un directorio vacío para pruebas; no genera una ISO ni initramfs.")
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    payload(args.repo, scripts)
    if args.destdir is not None:
        root = args.destdir.resolve()
        if root == Path("/"):
            parser.error("--destdir no puede ser /.")
        if root.exists() and any(root.iterdir()):
            parser.error("--destdir debe ser un directorio vacío.")
    else:
        check_host()
        root = Path("/")
    if args.check:
        print("Recursos y requisitos correctos. No se ha modificado el sistema.")
        return 0
    writer = install(args.repo, scripts, root)
    if args.destdir is None:
        print(f"Respaldo y registro: {writer.backup}", flush=True)
        targets = sorted({str(Path("/") / entry["path"]) for entry in writer.changes})
        if targets:
            subprocess.run(["restorecon", "-v", *targets], check=True)
        print("Regenerando los initramfs de los kernels instalados. Espera a que termine.", flush=True)
        subprocess.run(["dracut", "--regenerate-all", "--force"], check=True)
        print("Instalación terminada. Ahora ejecuta SIN sudo: /usr/libexec/vespera-primer-inicio --aplicar")
    else:
        print(f"Archivos preparados en {root}; falta integrarlos y regenerar initramfs durante la construcción de la imagen.")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}\nDetente y comparte este error antes de reiniciar.", file=sys.stderr)
        sys.exit(1)
