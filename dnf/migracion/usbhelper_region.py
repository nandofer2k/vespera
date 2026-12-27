#!/usr/bin/env python3
"""Prueba local: importar únicamente Region existente de USB Helper en Bottles.

No instala programas ni transfiere rutas, identificadores o tickets.
Cerrar USB Helper antes de aplicar. Sin --aplicar solo muestra la comparación.
"""
import argparse
import codecs
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET

CLAVES = ('Region', 'KOR', 'JPN', 'EUR', 'USA')
APLICABLES = ('Region',)
FORMATO = 'vespera-usbhelper-preferencias-1'
BOTELLA = 'Vespera-USBHelper-prueba'
SECCION = 'WIIU_Downloader.Properties.Settings'


def leer(path, limite):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('La ruta contiene un enlace simbólico: ' + str(path))
    with path.open('rb') as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Se esperaba un archivo regular.')
        datos = f.read(limite + 1)
    if len(datos) > limite:
        raise ValueError('El archivo supera el tamaño permitido.')
    return datos


def sin_duplicados(pares):
    resultado = {}
    for clave, valor in pares:
        if clave in resultado:
            raise ValueError('Clave JSON repetida: ' + clave)
        resultado[clave] = valor
    return resultado


def cargar_json(path):
    obj = json.loads(leer(path, 16384).decode('utf-8-sig'),
                     object_pairs_hook=sin_duplicados)
    if not isinstance(obj, dict) or set(obj) != {'formato', 'preferencias'}:
        raise ValueError('Estructura de exportación inesperada.')
    if obj['formato'] != FORMATO:
        raise ValueError('Formato de exportación desconocido.')
    prefs = obj['preferencias']
    if not isinstance(prefs, dict) or set(prefs) != set(CLAVES):
        raise ValueError('El JSON debe contener únicamente las cinco preferencias previstas.')
    if not isinstance(prefs['Region'], str) or prefs['Region'] not in CLAVES[1:]:
        raise ValueError('Región no admitida en esta prueba.')
    for clave in CLAVES[1:]:
        if not isinstance(prefs[clave], str) or prefs[clave] not in ('True', 'False'):
            raise ValueError('Valor booleano inesperado en ' + clave)
    return prefs


def buscar_config():
    base = (Path.home() / '.var/app/com.usebottles.bottles/data/bottles/bottles'
            / BOTELLA / 'drive_c/users')
    candidatos = [p for p in base.glob('*/AppData/Local/Hikari06/*/1.0.0.0/user.config')
                  if not any(q.is_symlink() for q in (p, *p.parents)) and p.is_file()]
    if len(candidatos) != 1:
        raise ValueError('Se esperaba un único user.config en la botella de prueba; '
                         f'se encontraron {len(candidatos)}. No se modificó ninguno.')
    return candidatos[0]


def analizar_xml(datos):
    codificacion = ('utf-16' if datos.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
                    else 'utf-8-sig')
    texto = datos.decode(codificacion)
    if '\x00' in texto or '<!DOCTYPE' in texto.upper() or '<!ENTITY' in texto.upper():
        raise ValueError('XML con codificación o declaraciones no admitidas.')
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    raiz = ET.fromstring(texto, parser=parser)
    if raiz.tag != 'configuration':
        raise ValueError('No es un archivo de configuración .NET reconocido.')
    contenedores = raiz.findall('userSettings')
    if len(contenedores) != 1:
        raise ValueError('Se esperaba una única sección userSettings.')
    secciones = contenedores[0].findall(SECCION)
    if len(secciones) != 1:
        raise ValueError('Se esperaba una única sección ' + SECCION + '. No se creó ninguna sección.')
    if any(s is not secciones[0] and any(n.get('name') in CLAVES for n in s.findall('setting'))
           for s in contenedores[0]):
        raise ValueError('Hay preferencias de región en otra sección; se requiere revisión.')
    nodos = {}
    for clave in APLICABLES:
        coincidencias = [n for n in secciones[0].findall('setting') if n.get('name') == clave]
        if not coincidencias:
            raise ValueError('Configuración incompleta para esta prueba: falta ' + clave
                             + '. No se añaden preferencias ni se modifica el archivo.')
        if len(coincidencias) != 1:
            raise ValueError('Preferencia ausente o repetida en destino: ' + clave)
        nodo = coincidencias[0]
        valores = nodo.findall('value')
        if nodo.get('serializeAs') != 'String' or len(valores) != 1 or len(valores[0]):
            raise ValueError('Serialización inesperada en destino: ' + clave)
        if valores[0].text not in CLAVES[1:]:
            raise ValueError('Region existente vacía o desconocida; se requiere revisión.')
        nodos[clave] = valores[0]
    return raiz, nodos


def procesar(config, preferencias, aplicar=False, *, esperado=None, informar=print):
    config = Path(config).absolute()
    original = leer(config, 1048576)
    if esperado is not None and original != esperado:
        raise ValueError("El destino cambió desde la vista previa. Revisa otra vez.")
    raiz, nodos = analizar_xml(original)
    anteriores = {k: nodos[k].text or '' for k in APLICABLES}
    informar('Alcance: solo Region. KOR, JPN, EUR y USA quedan pendientes y no se modifican.')
    cambios = [(k, anteriores[k], preferencias[k]) for k in APLICABLES
               if anteriores[k] != preferencias[k]]
    for clave in APLICABLES:
        antes = anteriores[clave] or '(vacío)'
        informar(f'{clave}: {antes} -> {preferencias[clave]}')
    if not cambios:
        informar('REGION YA COINCIDE. Esto no constituye una prueba de importación con cambios. No se escribió ningún archivo.')
        return None
    if not aplicar:
        informar(f'REVISIÓN: {len(cambios)} preferencias cambiarían. No se escribió ningún archivo.')
        return None
    if config.stat().st_uid != os.getuid():
        raise ValueError('El archivo debe pertenecer al usuario actual. No uses sudo.')
    for clave in APLICABLES:
        nodos[clave].text = preferencias[clave]
    nuevo = ET.tostring(raiz, encoding='utf-8', xml_declaration=True)
    # Validar el documento generado antes de tocar el destino.
    _, comprobacion = analizar_xml(nuevo)
    if any(comprobacion[k].text != preferencias[k] for k in APLICABLES):
        raise ValueError('Falló la validación del XML generado.')
    respaldo = config.with_name('user.config.vespera-respaldo-' + uuid.uuid4().hex + '.bak')
    fd = os.open(respaldo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    if leer(respaldo, 1048576) != original:
        raise ValueError('No se pudo verificar el respaldo.')
    informar('Respaldo: ' + str(respaldo))
    fd, nombre_temporal = tempfile.mkstemp(prefix='.vespera-', dir=config.parent)
    temporal = Path(nombre_temporal)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(nuevo)
            f.flush()
            os.fsync(f.fileno())
        shutil.copystat(config, temporal)
        if leer(config, 1048576) != original:
            raise ValueError('El destino cambió durante la operación. Cierra USB Helper y repite.')
        os.replace(temporal, config)
        dirfd = os.open(config.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
        if leer(config, 1048576) != nuevo:
            raise ValueError('La verificación posterior falló. Conserva el respaldo indicado.')
    finally:
        temporal.unlink(missing_ok=True)
    informar('ARCHIVO ACTUALIZADO Y COMPROBADO. El funcionamiento en USB Helper sigue pendiente de validación.')
    return respaldo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preferencias', required=True, type=Path)
    parser.add_argument('--config', type=Path, required=True, help='user.config de destino explícito.')
    parser.add_argument('--aplicar', action='store_true', help='Guardar con respaldo; exige cerrar USB Helper antes.')
    args = parser.parse_args(argv)
    try:
        if os.geteuid() == 0:
            raise ValueError('Ejecuta como tu usuario normal, sin sudo.')
        preferencias = cargar_json(args.preferencias)
        config = args.config
        print('Destino: ' + str(config))
        procesar(config, preferencias, args.aplicar)
        return 0
    except (OSError, ValueError, ET.ParseError) as error:
        print('ERROR: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
