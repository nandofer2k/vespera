"""Planes de importación explícitos, acotados a una botella elegida por el usuario."""
from dataclasses import dataclass
from pathlib import Path
import os

import usbhelper_region as motor


def ruta_botellas():
    return Path.home() / '.var/app/com.usebottles.bottles/data/bottles/bottles'


def sin_enlaces(path):
    path = Path(os.path.abspath(path))
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Selecciona una ruta real, sin enlaces simbólicos.')
    return path


def candidatos(botella):
    botella = sin_enlaces(botella)
    usuarios = botella / 'drive_c/users'
    if not usuarios.is_dir():
        raise ValueError('La carpeta elegida no contiene drive_c/users.')
    sin_enlaces(usuarios)
    encontrados = []
    for path in usuarios.glob('*/AppData/Local/Hikari06/*/1.0.0.0/user.config'):
        try:
            sin_enlaces(path)
        except ValueError:
            continue
        if path.is_file():
            encontrados.append(path)
            if len(encontrados) > 100:
                raise ValueError('Demasiadas configuraciones; revisa la botella manualmente.')
    return sorted(encontrados)


@dataclass(frozen=True)
class PlanRegion:
    botella: Path
    config: Path
    json: Path
    original: bytes
    exportado: bytes
    antes: str
    despues: str

    @property
    def cambia(self):
        return self.antes != self.despues


def preparar(botella, config, json):
    botella, config, json = map(sin_enlaces, (botella, config, json))
    if config not in candidatos(botella):
        raise ValueError('La configuración no pertenece a la botella seleccionada.')
    exportado = motor.leer(json, 16384)
    prefs = motor.cargar_json(json)
    if motor.leer(json, 16384) != exportado:
        raise ValueError('El JSON cambió durante la lectura; vuelve a revisarlo.')
    original = motor.leer(config, 1048576)
    _, nodos = motor.analizar_xml(original)
    return PlanRegion(botella, config, json, original, exportado,
                      nodos['Region'].text, prefs['Region'])


def aplicar(plan):
    if os.geteuid() == 0:
        raise ValueError('Ejecuta la interfaz como tu usuario normal, sin sudo.')
    if plan.config not in candidatos(plan.botella):
        raise ValueError('El destino ya no pertenece a la botella elegida.')
    if motor.leer(plan.json, 16384) != plan.exportado:
        raise ValueError('El JSON cambió desde la vista previa. Revisa otra vez.')
    prefs = motor.cargar_json(plan.json)
    if motor.leer(plan.json, 16384) != plan.exportado:
        raise ValueError('El JSON cambió durante la lectura. Revisa otra vez.')
    registro = []
    try:
        respaldo = motor.procesar(plan.config, prefs, True,
                                 esperado=plan.original, informar=registro.append)
    except Exception as error:
        raise ValueError(str(error) + '\n' + '\n'.join(registro)) from error
    return {'respaldo': respaldo, 'registro': '\n'.join(registro)}
