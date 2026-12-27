import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import usbhelper_region as m


PREFS = dict(Region='USA', KOR='False', JPN='False', EUR='False', USA='True')


def fixture():
    ajustes = dict(Region='EUR', KOR='False', JPN='False', EUR='True', USA='False',
                   AppId='ficticio', Path='C:\\datos-ficticios', TicketsPath='ruta-ficticia')
    raiz = ET.Element('configuration')
    ET.SubElement(raiz, 'configSections')
    seccion = ET.SubElement(ET.SubElement(raiz, 'userSettings'), m.SECCION)
    seccion.append(ET.Comment('conservar comentario'))
    for k, v in ajustes.items():
        ET.SubElement(ET.SubElement(seccion, 'setting', name=k, serializeAs='String'), 'value').text = v
    return ET.tostring(raiz, encoding='utf-8', xml_declaration=True)


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.config = self.base / 'user.config'
        self.original = fixture()
        self.config.write_bytes(self.original)
        self.json = self.base / 'preferencias.json'
        self.json.write_text(json.dumps({'formato': m.FORMATO, 'preferencias': PREFS}), encoding='utf-8-sig')
        self.out = contextlib.redirect_stdout(io.StringIO())
        self.out.__enter__()
        self.addCleanup(self.out.__exit__, None, None, None)

    def test_json_bom_powershell(self):
        self.assertEqual(m.cargar_json(self.json), PREFS)

    def test_respaldo_y_preservacion(self):
        respaldo = m.procesar(self.config, PREFS, True)
        self.assertEqual(respaldo.read_bytes(), self.original)
        self.assertEqual(respaldo.stat().st_mode & 0o777, 0o600)
        raiz, nodos = m.analizar_xml(self.config.read_bytes())
        self.assertEqual({k: v.text for k, v in nodos.items()}, {'Region': 'USA'})
        for k, v in dict(KOR='False', JPN='False', EUR='True', USA='False').items():
            self.assertEqual(raiz.find(f"userSettings/*/setting[@name='{k}']/value").text, v)
        for k, v in {'AppId': 'ficticio', 'Path': 'C:\\datos-ficticios', 'TicketsPath': 'ruta-ficticia'}.items():
            self.assertEqual(raiz.find(f"userSettings/*/setting[@name='{k}']/value").text, v)
        self.assertIn(b'conservar comentario', self.config.read_bytes())

    def test_revision_no_escribe(self):
        m.procesar(self.config, PREFS)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertEqual(len(list(self.base.iterdir())), 2)

    def test_idempotente(self):
        m.procesar(self.config, PREFS, True)
        despues = self.config.read_bytes()
        self.assertIsNone(m.procesar(self.config, PREFS, True))
        self.assertEqual(len(list(self.base.glob('*.bak'))), 1)
        self.assertEqual(self.config.read_bytes(), despues)

    def test_rechaza_ajustes_adicionales(self):
        obj = {'formato': m.FORMATO, 'preferencias': dict(PREFS, AppId='otro')}
        self.json.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            m.cargar_json(self.json)

    def test_rechaza_json_duplicado(self):
        self.json.write_text('{"formato":"a","formato":"b"}')
        with self.assertRaises(ValueError):
            m.cargar_json(self.json)

    def test_valor_booleano_incorrecto(self):
        obj = {'formato': m.FORMATO, 'preferencias': dict(PREFS, USA=True)}
        self.json.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            m.cargar_json(self.json)

    def test_clave_destino_ausente(self):
        self.config.write_bytes(self.original.replace(b'name="Region"', b'name="otra"'))
        antes = self.config.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Configuración incompleta'):
            m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.base.glob('*.bak')))

    def test_config_recien_instalada(self):
        raiz = ET.fromstring(self.original)
        seccion = raiz.find('userSettings/' + m.SECCION)
        for nodo in list(seccion):
            if nodo.get('name') != 'AppId':
                seccion.remove(nodo)
        antes = ET.tostring(raiz)
        self.config.write_bytes(antes)
        for aplicar in (False, True):
            with self.subTest(aplicar=aplicar):
                with self.assertRaisesRegex(ValueError, 'Configuración incompleta'):
                    m.procesar(self.config, PREFS, aplicar)
                self.assertEqual(self.config.read_bytes(), antes)
                self.assertFalse(list(self.base.glob('*.bak')))

    def test_solo_region_existente_no_crea_otras(self):
        raiz = ET.fromstring(self.original)
        seccion = raiz.find('userSettings/' + m.SECCION)
        for nodo in list(seccion):
            if nodo.get('name') not in ('AppId', 'Region'):
                seccion.remove(nodo)
        antes = ET.tostring(raiz)
        self.config.write_bytes(antes)
        respaldo = m.procesar(self.config, PREFS, True)
        self.assertEqual(respaldo.read_bytes(), antes)
        despues = ET.fromstring(self.config.read_bytes())
        ajustes = despues.findall('userSettings/*/setting')
        self.assertEqual([n.get('name') for n in ajustes], ['Region', 'AppId'])
        self.assertEqual(ajustes[0].findtext('value'), 'USA')
        self.assertEqual(ajustes[1].findtext('value'), 'ficticio')

    def test_region_igual_no_reescribe_aunque_filtros_difieran(self):
        antes = self.original.replace(b'<value>EUR</value>', b'<value>USA</value>')
        self.config.write_bytes(antes)
        self.assertIsNone(m.procesar(self.config, PREFS, True))
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.base.glob('*.bak')))

    def test_region_vacia_o_desconocida_no_escribe(self):
        for valor in (b'', b'otra'):
            antes = self.original.replace(b'<value>EUR</value>', b'<value>' + valor + b'</value>')
            self.config.write_bytes(antes)
            with self.assertRaises(ValueError):
                m.procesar(self.config, PREFS, True)
            self.assertEqual(self.config.read_bytes(), antes)
            self.assertFalse(list(self.base.glob('*.bak')))

    def test_seccion_desconocida_no_escribe(self):
        antes = self.original.replace(m.SECCION.encode(), b'Otra.Properties.Settings')
        self.config.write_bytes(antes)
        with self.assertRaises(ValueError):
            m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.base.glob('*.bak')))

    def test_preferencia_repetida_no_escribe(self):
        raiz = ET.fromstring(self.original)
        seccion = raiz.find('userSettings/' + m.SECCION)
        ET.SubElement(ET.SubElement(seccion, 'setting', name='Region', serializeAs='String'), 'value').text = 'False'
        antes = ET.tostring(raiz)
        self.config.write_bytes(antes)
        with self.assertRaises(ValueError):
            m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.base.glob('*.bak')))

    def test_busqueda_ignora_alias_de_usuario(self):
        with patch.object(m.Path, 'home', return_value=self.base):
            usuarios = self.base / '.var/app/com.usebottles.bottles/data/bottles/bottles' / m.BOTELLA / 'drive_c/users'
            destino = usuarios / 'prueba/AppData/Local/Hikari06/ejemplo/1.0.0.0/user.config'
            destino.parent.mkdir(parents=True)
            destino.write_bytes(self.original)
            (usuarios / 'alias').symlink_to(usuarios / 'prueba', target_is_directory=True)
            self.assertEqual(m.buscar_config(), destino)

    def test_busqueda_dos_archivos_reales_aborta(self):
        with patch.object(m.Path, 'home', return_value=self.base):
            usuarios = self.base / '.var/app/com.usebottles.bottles/data/bottles/bottles' / m.BOTELLA / 'drive_c/users'
            for nombre in ('uno', 'dos'):
                destino = usuarios / f'prueba/AppData/Local/Hikari06/{nombre}/1.0.0.0/user.config'
                destino.parent.mkdir(parents=True)
                destino.write_bytes(self.original)
            with self.assertRaises(ValueError):
                m.buscar_config()

    def test_no_crea_seccion_ausente(self):
        antes = b'<configuration><userSettings /></configuration>'
        self.config.write_bytes(antes)
        with self.assertRaises(ValueError):
            m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.base.glob('*.bak')))

    def test_otras_secciones_se_conservan(self):
        raiz = ET.fromstring(self.original)
        otra = ET.SubElement(raiz.find('userSettings'), 'Otra.Settings')
        ET.SubElement(ET.SubElement(otra, 'setting', name='Language', serializeAs='String'), 'value').text = 'es'
        self.config.write_bytes(ET.tostring(raiz))
        m.procesar(self.config, PREFS, True)
        despues, _ = m.analizar_xml(self.config.read_bytes())
        self.assertEqual(despues.find('userSettings/Otra.Settings/setting/value').text, 'es')

    def test_rechaza_entidades_utf16(self):
        datos = '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE configuration [<!ENTITY a "b">]><configuration/>'.encode('utf-16')
        with self.assertRaises(ValueError):
            m.analizar_xml(datos)

    def test_acepta_xml_utf16(self):
        texto = self.original.decode().replace("encoding='utf-8'", "encoding='utf-16'")
        self.config.write_bytes(texto.encode('utf-16'))
        m.procesar(self.config, PREFS, True)
        self.assertEqual(m.analizar_xml(self.config.read_bytes())[1]['Region'].text, 'USA')

    def test_enlace_rechazado(self):
        enlace = self.base / 'enlace'
        enlace.symlink_to(self.config)
        with self.assertRaises(ValueError):
            m.procesar(enlace, PREFS, True)
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_fallo_replace_conserva_original_y_respaldo(self):
        with patch.object(m.os, 'replace', side_effect=OSError('fallo simulado')):
            with self.assertRaises(OSError):
                m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertEqual(next(self.base.glob('*.bak')).read_bytes(), self.original)
        self.assertFalse(list(self.base.glob('.vespera-*')))

    def test_cambio_concurrente_aborta(self):
        original_copystat = m.shutil.copystat
        def cambio(*args):
            original_copystat(*args)
            self.config.write_bytes(b'cambio externo simulado')
        with patch.object(m.shutil, 'copystat', side_effect=cambio):
            with self.assertRaises(ValueError):
                m.procesar(self.config, PREFS, True)
        self.assertEqual(self.config.read_bytes(), b'cambio externo simulado')
        self.assertEqual(next(self.base.glob('*.bak')).read_bytes(), self.original)


if __name__ == '__main__':
    unittest.main()
