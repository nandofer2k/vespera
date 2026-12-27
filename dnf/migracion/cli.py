"""Entrada común para los módulos de migración ya probados."""
import argparse
import importlib
import sys

COMANDOS = {
    "inventario": ("inventario", []),
    "plan-aplicaciones": ("planificador", []),
    "plan-copia": ("transferir", ["plan"]),
    "copiar": ("transferir", ["copiar"]),
    "region-usbhelper": ("usbhelper_region", []),
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="vespera-migrar.py",
        description="Véspera Migración 0.3 — inventario, propuestas de aplicaciones y copia local.",
        epilog="Usa COMANDO --help para ver sus opciones. La interfaz no instala aplicaciones ni migra Windows automáticamente.")
    parser.add_argument("comando", choices=COMANDOS)
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    if argv[0] not in COMANDOS:
        parser.error("Comando desconocido: " + repr(argv[0]))
    modulo, prefijo = COMANDOS[argv[0]]
    return importlib.import_module(modulo).main(prefijo + argv[1:])


if __name__ == "__main__":
    sys.exit(main())
