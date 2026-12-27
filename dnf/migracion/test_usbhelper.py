import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import usbhelper as m
from test_usbhelper_region import fixture, PREFS


class PlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.botella = self.base / 'Copia'
        self.config = self.botella / 'drive_c/users/demo/AppData/Local/Hikari06/prueba/1.0.0.0/user.config'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(fixture())
        self.json = self.base / 'prefs.json'
        self.json.write_text(json.dumps({'formato': m.motor.FORMATO, 'preferencias': PREFS}))
        self.uid = patch.object(m.os, 'geteuid', return_value=1000)
        self.uid.start()
        self.addCleanup(self.uid.stop)

    def plan(self):
        return m.preparar(self.botella, self.config, self.json)

    def test_revision_sin_escritura(self):
        p = self.plan()
        self.assertEqual((p.antes, p.despues), ('EUR', 'USA'))
        self.assertTrue(p.cambia)
        self.assertEqual(self.config.read_bytes(), fixture())
        self.assertFalse(list(self.config.parent.glob('*.bak')))

    def test_aplica_solo_a_copia_y_respalda(self):
        original = self.base / 'original.config'
        original.write_bytes(fixture())
        result = m.aplicar(self.plan())
        self.assertEqual(result['respaldo'].read_bytes(), fixture())
        self.assertEqual(original.read_bytes(), fixture())
        self.assertEqual(m.motor.analizar_xml(self.config.read_bytes())[1]['Region'].text, 'USA')

    def test_cambio_destino_desde_revision_bloquea(self):
        p = self.plan()
        self.config.write_bytes(fixture().replace(b'EUR</value>', b'JPN</value>'))
        antes = self.config.read_bytes()
        with self.assertRaisesRegex(ValueError, 'vista previa'):
            m.aplicar(p)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertFalse(list(self.config.parent.glob('*.bak')))

    def test_cambio_json_bloquea(self):
        p = self.plan()
        self.json.write_bytes(self.json.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'JSON cambió'):
            m.aplicar(p)
        self.assertEqual(self.config.read_bytes(), fixture())

    def test_no_acepta_config_de_otra_botella(self):
        otra = self.base / 'Otra'
        (otra / 'drive_c/users').mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, 'no pertenece'):
            m.preparar(otra, self.config, self.json)

    def test_alias_y_respaldos_no_son_candidatos(self):
        usuarios = self.botella / 'drive_c/users'
        (usuarios / 'alias').symlink_to(usuarios / 'demo', target_is_directory=True)
        self.config.with_suffix('.config.bak').write_bytes(fixture())
        self.assertEqual(m.candidatos(self.botella), [self.config])

    def test_dos_configs_se_ofrecen_sin_elegir(self):
        otra = self.config.parent.parent.parent / 'otra/1.0.0.0/user.config'
        otra.parent.mkdir(parents=True)
        otra.write_bytes(fixture())
        self.assertEqual(len(m.candidatos(self.botella)), 2)

    def test_symlink_bottle_rechazada(self):
        alias = self.base / 'Alias'
        alias.symlink_to(self.botella, target_is_directory=True)
        with self.assertRaises(ValueError):
            m.candidatos(alias)

    def test_sin_cambios_no_escribe_ni_respalda(self):
        self.config.write_bytes(fixture().replace(b'EUR</value>', b'USA</value>'))
        antes = self.config.read_bytes()
        p = self.plan()
        self.assertFalse(p.cambia)
        self.assertIsNone(m.aplicar(p)['respaldo'])
        self.assertEqual(self.config.read_bytes(), antes)

    def test_fallo_conserva_ruta_respaldo_en_error(self):
        p = self.plan()
        with patch.object(m.motor.os, 'replace', side_effect=OSError('fallo simulado')):
            with self.assertRaisesRegex(ValueError, 'Respaldo:'):
                m.aplicar(p)
        self.assertEqual(self.config.read_bytes(), fixture())

    def test_root_no_aplica(self):
        with patch.object(m.os, 'geteuid', return_value=0):
            with self.assertRaisesRegex(ValueError, 'sin sudo'):
                m.aplicar(self.plan())


if __name__ == '__main__':
    unittest.main()
