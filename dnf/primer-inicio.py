#!/usr/bin/python3
"""Valores iniciales de Véspera, por componente y una sola vez por cuenta."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ICON_SCRIPT = r'''
var found = 0;
var ps = panels();
for (var p = 0; p < ps.length; ++p) {
    var ws = ps[p].widgets();
    for (var w = 0; w < ws.length; ++w) {
        if (ws[w].type === "org.kde.plasma.kickoff") {
            ws[w].currentConfigGroup = ["General"];
            ws[w].writeConfig("icon", "/usr/share/vespera/logo.png");
            ++found;
        }
    }
}
if (found > 0) { print("VESPERA_ICON_OK"); }
'''

def run(args):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=30).stdout

def write_key(file, groups, key, value):
    args = ["kwriteconfig6", "--file", str(file)]
    for group in groups:
        args += ["--group", group]
    run(args + ["--key", key, value])

def apply(config, state, data, explicit=False, retries=15):
    pending = config / "vespera/primer-inicio.pendiente"
    if not explicit and not pending.exists():
        return 0  # No modificar cuentas anteriores o ya inicializadas.
    preconfigured = pending.exists() and pending.read_text().strip() == "v2"
    state.mkdir(parents=True, exist_ok=True)
    lock = (state / "lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return 0
    try:
        if explicit:
            pending.parent.mkdir(parents=True, exist_ok=True)
            pending.touch()
        backup = state / "respaldo"
        backup.mkdir(exist_ok=True)
        for name in ("kdeglobals", "kscreenlockerrc", "ksplashrc", "plasma-org.kde.plasma.desktop-appletsrc", "fastfetch/config.jsonc"):
            src, dst = config / name, backup / name
            if src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

        def splash():
            write_key(config / "ksplashrc", ["KSplash"], "Theme", "com.vespera.desktop")
            write_key(config / "ksplashrc", ["KSplash"], "Engine", "KSplashQML")

        def screenlock():
            write_key(config / "kscreenlockerrc", ["Greeter"], "WallpaperPlugin", "org.kde.image")
            for key in ("Image", "PreviewImage"):
                write_key(config / "kscreenlockerrc", ["Greeter", "Wallpaper", "org.kde.image", "General"], key, "file:///usr/share/vespera/fondo.png")

        def fastfetch():
            dst = config / "fastfetch/config.jsonc"
            # Una configuración propia existente tiene prioridad.
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(data / "fastfetch.jsonc", dst)

        def icon():
            out = run(["gdbus", "call", "--session", "--dest", "org.kde.plasmashell", "--object-path", "/PlasmaShell", "--method", "org.kde.PlasmaShell.evaluateScript", ICON_SCRIPT])
            if "VESPERA_ICON_OK" not in out:
                raise RuntimeError("El lanzador Kickoff todavía no está disponible.")

        tasks = {
            "bienvenida": splash,
            "bloqueo": screenlock,
            "fastfetch": fastfetch,
            "colores": lambda: run(["plasma-apply-colorscheme", "vespera-claro"]),
            "fondo": lambda: run(["plasma-apply-wallpaperimage", "/usr/share/vespera/fondo.png"]),
            "icono": icon,
        }
        if preconfigured:
            # v2 define fondo, paleta y estilo ANTES de arrancar Plasma. Kickoff
            # recibe su icono al crearse. No imponerlos después desde autostart.
            tasks = {"fastfetch": fastfetch}
        errors = {}
        for attempt in range(retries):
            errors = {}
            for name, task in tasks.items():
                marker = state / (name + ".hecho")
                if marker.exists():
                    continue
                try:
                    task()
                    marker.touch()
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    errors[name] = str(exc)
            if not errors:
                pending.unlink(missing_ok=True)
                print("Apariencia inicial aplicada. Se respetarán tus cambios posteriores.")
                return 0
            if attempt + 1 < retries:
                time.sleep(2)
        for name, error in errors.items():
            print(f"Pendiente ({name}): {error}", file=sys.stderr)
        print("Se reintentará únicamente lo pendiente en el próximo inicio de sesión.", file=sys.stderr)
        return 1
    finally:
        lock.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aplicar", action="store_true", help="Incluir esta cuenta existente; no repetir componentes ya terminados.")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Ejecuta este programa dentro de tu sesión KDE, SIN sudo.")
    home = Path.home()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    state = Path(os.environ.get("XDG_STATE_HOME") or home / ".local/state") / "vespera/apariencia"
    return apply(config, state, Path("/usr/share/vespera"), explicit=args.aplicar)

if __name__ == "__main__":
    sys.exit(main())
