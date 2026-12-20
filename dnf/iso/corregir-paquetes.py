#!/usr/bin/env python3
"""Corrige la selección de paquetes de una definición Véspera ya preparada."""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

APPS = {'krusader', 'ktorrent', 'digikam', 'k3b'}


def corrections(description):
    """Valida todo antes de devolver los archivos que necesitan cambios."""
    description = Path(description).resolve()
    manifest = json.loads((description / 'vespera-build.json').read_text())
    if manifest.get('profile') != 'KDE-Desktop-Live' or manifest.get('release') != '45':
        raise ValueError('Se esperaba la definición Véspera KDE Live de Fedora 45.')
    targets = {}
    main = description / 'Fedora.kiwi'
    kde = description / 'components/desktops/kde.xml'
    for path in (main, kde):
        if path.is_symlink() or not path.resolve().is_relative_to(description):
            raise ValueError(f'Destino inesperado: {path}')
    tree = ET.parse(main)
    if tree.getroot().get('name') != 'Vespera' or tree.findtext('./preferences/release-version') != '45':
        raise ValueError('No se modifican las definiciones originales de Fedora.')
    changed = False
    for node in tree.findall('./packages/package'):
        if node.get('name') == 'plymouth-theme-bgrt':
            node.set('name', 'plymouth-theme-spinner')
            changed = True
    if tree.find("./packages/package[@name='plymouth-theme-spinner']") is None:
        raise ValueError('La selección de Plymouth no coincide con la integración esperada.')
    if changed:
        targets[main] = serialized(tree)
    tree = ET.parse(kde)
    changed = False
    for group in tree.findall('./packages'):
        for node in list(group):
            if node.tag == 'ignore' and node.get('name') in APPS:
                group.remove(node)
                changed = True
    if changed:
        targets[kde] = serialized(tree)
    manifest['integration_version'] = 2
    manifest['package_fix'] = 'Fedora spinner package; permit four KDE group applications'
    path = description / 'vespera-build.json'
    value = (json.dumps(manifest, indent=2) + '\n').encode()
    if path.read_bytes() != value:
        targets[path] = value
    return targets


def serialized(tree):
    ET.indent(tree, space='\t')
    stream = io.BytesIO()
    tree.write(stream, encoding='utf-8', xml_declaration=True)
    return stream.getvalue()


def repair(description):
    changes = corrections(description)
    if not changes:
        return None
    backup = Path(tempfile.mkdtemp(prefix='respaldo-paquetes-', dir=description))
    for path in changes:
        target = backup / path.relative_to(description)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    for path, data in changes.items():
        fd, temp = tempfile.mkstemp(prefix='.vespera-', dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                os.fchmod(stream.fileno(), path.stat().st_mode & 0o777)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('definicion', type=Path)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Ejecuta sin sudo; sólo modifica la definición de tu carpeta de trabajo.')
    try:
        backup = repair(args.definicion.resolve())
    except (OSError, ValueError, ET.ParseError) as exc:
        parser.exit(1, f'ERROR: {exc}\n')
    print('Paquetes corregidos.' if backup else 'La corrección ya estaba aplicada.')
    if backup:
        print(f'Respaldo: {backup}')
    print('Reintenta la compilación en un directorio de resultados NUEVO.')


if __name__ == '__main__':
    main()
