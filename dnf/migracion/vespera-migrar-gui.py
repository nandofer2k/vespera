#!/usr/bin/env python3
"""Lanzador opcional: el CLI sigue funcionando sin instalar PySide6."""
import sys

try:
    from gui import main
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("PySide6"):
        print("Falta PySide6. En Fedora: sudo dnf install python3-pyside6", file=sys.stderr)
        sys.exit(1)
    raise

if __name__ == "__main__":
    sys.exit(main())
