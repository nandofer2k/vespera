#!/usr/bin/env python3
"""Prepara una copia de las definiciones Fedora 45 con la apariencia de Véspera."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

PROFILE = 'KDE-Desktop-Live'
HERE = Path(__file__).resolve().parent


def module(path):
    spec = importlib.util.spec_from_file_location('apariencia', path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def write_xml(tree, path):
    ET.indent(tree, space='\t')
    tree.write(path, encoding='utf-8', xml_declaration=True)


def git_head(path):
    result = subprocess.run(['git', '-C', str(path), 'rev-parse', 'HEAD'],
                            text=True, capture_output=True)
    return result.stdout.strip() if result.returncode == 0 else None


def validate_sources(fedora, repo, output):
    if output.exists() or output.is_symlink():
        raise ValueError(f'El destino ya existe: {output}. Usa un nombre nuevo; no se sobrescribe.')
    for source in (fedora, repo):
        if output.is_relative_to(source) or source.is_relative_to(output):
            raise ValueError('El destino debe estar separado de los repositorios de origen.')
    tree = ET.parse(fedora / 'Fedora.kiwi')
    if tree.findtext('./preferences/release-version') != '45':
        raise ValueError('Se necesita la rama f45 de las definiciones de Fedora.')
    kde = ET.parse(fedora / 'teams/kde.xml')
    if kde.find(f"./profiles/profile[@name='{PROFILE}']") is None:
        raise ValueError('No se encontró KDE-Desktop-Live.')
    # git archive representa core.xml como symlink; no aceptar un enlace convertido en texto.
    ET.parse(fedora / 'repositories/core.xml')
    for path in fedora.rglob('*'):
        if '.git' in path.relative_to(fedora).parts:
            continue
        if path.is_symlink() and not path.resolve().is_relative_to(fedora):
            raise ValueError(f'Enlace fuera de las definiciones: {path}')
    if not (fedora / 'config.sh').read_text().rstrip().endswith('exit 0'):
        raise ValueError('Cambió el final de config.sh; revisar la integración antes de continuar.')
    for name in ('instalar-apariencia.py', 'primer-inicio.py'):
        if not (repo / 'dnf' / name).is_file():
            raise ValueError(f'Falta dnf/{name}; usa el repositorio edicion-dnf actualizado.')
    return tree


def prepare(fedora, repo, output, plymouth):
    fedora, repo, output = map(lambda p: Path(p).resolve(), (fedora, repo, output))
    tree = validate_sources(fedora, repo, output)
    appearance = module(repo / 'dnf/instalar-apariencia.py')
    appearance.payload(repo, repo / 'dnf')  # Comprobar recursos antes de copiar.
    output.parent.mkdir(parents=True, exist_ok=True)
    # Crear todo en un directorio nuevo; publicar sólo una preparación completa.
    with tempfile.TemporaryDirectory(prefix='.vespera-preparar-', dir=output.parent) as tmp:
        temp = Path(tmp)
        desc = temp / 'description'
        shutil.copytree(fedora, desc, symlinks=True,
                        ignore=shutil.ignore_patterns('.git', '__pycache__'))
        stage = temp / 'appearance'
        appearance.install(repo, repo / 'dnf', stage)
        for folder in ('etc', 'usr'):
            shutil.copytree(stage / folder, desc / 'root' / folder, dirs_exist_ok=True)
        # Estado global del greeter, sin respaldos de construcción ni estados por usuario.
        marker = desc / 'root/var/lib/vespera/apariencia/plasmalogin-inicializado'
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text('v1\n')
        image = tree.getroot()
        image.set('name', 'Vespera')
        image.set('displayname', 'Vespera KDE 45 - prueba DNF')
        image.find('./description/author').text = 'Vespera; based on Fedora Project definitions'
        image.find('./description/contact').text = 'https://github.com/nandofer2k/vespera'
        image.find('./description/specification').text = 'Vespera KDE, Fedora 45 mutable test image'
        prefs = image.find('preferences')
        ET.SubElement(prefs, 'bootsplash-theme').text = plymouth
        packages = ET.SubElement(image, 'packages', {'type': 'image', 'profiles': PROFILE})
        for name in ('micro', 'fastfetch', 'chafa', 'python3', 'glib2',
                     'plymouth-plugin-script', 'plymouth-theme-spinner', 'plasma-login-manager'):
            ET.SubElement(packages, 'package', {'name': name})
        write_xml(tree, desc / 'Fedora.kiwi')
        live = ET.parse(desc / 'components/liveinstall.xml')
        iso = live.find("./preferences[@arch='x86_64']/type[@image='iso']")
        if iso is None:
            raise ValueError('Falta la definición ISO x86_64.')
        iso.set('publisher', 'Vespera Project')
        iso.set('application_id', 'Vespera-KDE_Desktop-Live-45')
        iso.set('volid', 'Vespera-KDE-Live-45')
        write_xml(live, desc / 'components/liveinstall.xml')
        conf = desc / 'root/etc/plymouth/plymouthd.conf'
        conf.write_text(appearance.merge_ini(conf.read_text(), {'Daemon': {'Theme': plymouth}}))
        # Ejecutado por KIWI dentro del sistema de la imagen, nunca en el anfitrión.
        hook = (HERE / 'comprobar-imagen.sh').read_text()
        config = desc / 'config.sh'
        original = config.read_text()
        end = original.rfind('exit 0')
        config.write_text(original[:end] + '\n' + hook + '\n' + original[end:])
        # Archivo usado únicamente dentro del chroot como guardia de la comprobación.
        guard = desc / 'root/usr/share/vespera/iso-en-construccion'
        guard.write_text('Fedora45-KDE-Desktop-Live\n')
        evidence = {
            'integration_version': 1, 'profile': PROFILE, 'release': '45', 'arch': 'x86_64',
            'fedora_commit': git_head(fedora), 'vespera_commit': git_head(repo),
            'fedora_main_sha256': hashlib.sha256((fedora / 'Fedora.kiwi').read_bytes()).hexdigest(),
            'plymouth': plymouth, 'os_release': 'Fedora original; no se cambia ID ni VERSION_ID',
        }
        (desc / 'vespera-build.json').write_text(json.dumps(evidence, indent=2) + '\n')
        # DNF5 recibe estos paquetes de los grupos KDE; permitirlos evita
        # solicitar y excluir el mismo paquete en la transacción.
        fixes = module(HERE / 'corregir-paquetes.py')
        for path, data in fixes.corrections(desc).items():
            path.write_bytes(data)
        # No ejecutar config.sh aquí: es un script del chroot de KIWI.
        subprocess.run(['bash', '-n', str(config)], check=True)
        if output.exists():
            raise ValueError('El destino apareció durante la preparación; se cancela.')
        desc.rename(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedora', required=True, type=Path)
    parser.add_argument('--vespera', required=True, type=Path)
    parser.add_argument('--salida', required=True, type=Path)
    parser.add_argument('--plymouth', choices=('vespera', 'bgrt'), default='vespera',
                        help='vespera: VM sin cifrado; bgrt: diálogo estándar para probar cifrado')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Ejecuta la preparación SIN sudo; sólo la compilación necesita privilegios.')
    try:
        result = prepare(args.fedora, args.vespera, args.salida, args.plymouth)
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'ERROR: {exc}\n')
    print(f'Definición preparada: {result}')
    print('Siguiente paso: validar con kiwi-ng image info --print-xml y compilar.')
    if args.plymouth == 'vespera':
        print('Prueba inicial: VM con disco sin cifrar; el tema Véspera aún no tiene diálogo de contraseña.')


if __name__ == '__main__':
    main()
