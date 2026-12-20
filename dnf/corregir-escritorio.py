#!/usr/bin/env python3
"""Actualizar los valores de escritorio en la VM ya instalada, sin dracut."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("apariencia", HERE / "instalar-apariencia.py")
appearance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(appearance)

def correct(root, scripts):
    files = appearance.desktop_payload(root)
    settings = appearance.desktop_settings(root)
    # Los recursos gráficos ya deben proceder de la instalación de Véspera.
    for name in ("logo.png", "fastfetch.jsonc"):
        if not (root / "usr/share/vespera" / name).is_file():
            raise ValueError(f"Falta /usr/share/vespera/{name}; esta prueba requiere Véspera instalada.")
    files["usr/libexec/vespera-primer-inicio"] = ((scripts / "primer-inicio.py").read_bytes(), 0o755)
    files["etc/skel/.config/vespera/primer-inicio.pendiente"] = (b"v2\n", 0o644)
    writer = appearance.Writer(root)
    for path in list(files) + list(settings):
        writer.path(path)
    for path, (data, mode) in files.items():
        writer.write(path, data, mode)
    for path, values in settings.items():
        writer.ini(path, values)
    return writer

def main():
    if os.geteuid() != 0:
        raise ValueError("Ejecuta con sudo dentro de la VM de Véspera instalada.")
    if Path("/run/ostree-booted").exists():
        raise ValueError("Esta corrección es para Véspera con DNF.")
    writer = correct(Path("/"), HERE)
    print(f"Respaldo y lista de cambios: {writer.backup}", flush=True)
    targets = ["/" + item["path"] for item in writer.changes]
    if targets:
        subprocess.run(["restorecon", "-v", *targets], check=True)
    print("Corrección instalada. Crea una cuenta de prueba NUEVA desde Ajustes → Usuarios.")
    print("Las preferencias personales existentes no se han editado.")
    print("El fondo de Plasma Setup queda preparado para el siguiente arranque inicial de una instalación nueva.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
