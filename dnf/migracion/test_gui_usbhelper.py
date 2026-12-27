import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
QT = importlib.util.find_spec('PySide6') is not None
if QT:
    from PySide6.QtWidgets import QApplication, QMessageBox
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    import gui
    import gui_usbhelper
from test_usbhelper_region import fixture, PREFS


@unittest.skipUnless(QT, 'Requiere PySide6')
class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.botella = self.base / 'Botella de prueba'
        self.config = self.botella / 'drive_c/users/demo/AppData/Local/Hikari06/prueba/1.0.0.0/user.config'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(fixture())
        self.json = self.base / 'preferencias.json'
        self.json.write_text(json.dumps({'formato': 'vespera-usbhelper-preferencias-1', 'preferencias': PREFS}))
        self.w = gui.Ventana()
        self.p = self.w.usbhelper
        self.messages = []
        self.w.informar = lambda title, text: self.messages.append(text)

    def tearDown(self):
        self.esperar()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def esperar(self):
        limit = time.monotonic() + 10
        while self.w.trabajo is not None and time.monotonic() < limit:
            self.app.processEvents()
            QTest.qWait(5)
        self.assertIsNone(self.w.trabajo)
        self.app.processEvents()

    def preparar(self):
        self.p.json.setText(str(self.json))
        self.p.cargar_botella(self.botella)
        self.esperar()
        self.assertIsNone(self.p.configs.currentData())
        self.p.configs.setCurrentIndex(1)
        self.p.analizar()
        self.esperar()

    def test_revision_exige_seleccion_y_cierre(self):
        self.preparar()
        self.assertIn('EUR → USA', self.p.detalle.toPlainText())
        self.assertFalse(self.p.guardar.isEnabled())
        self.p.cerrado.setChecked(True)
        self.assertTrue(self.p.guardar.isEnabled())
        self.assertEqual(self.config.read_bytes(), fixture())

    def test_cancelacion_no_escribe(self):
        self.preparar()
        self.p.cerrado.setChecked(True)
        with patch.object(self.p, 'pedir_confirmacion', return_value=False):
            self.p.confirmar()
        self.assertEqual(self.config.read_bytes(), fixture())
        self.assertFalse(list(self.config.parent.glob('*.bak')))

    def test_aplicar_respalda_y_consume_plan(self):
        self.preparar()
        self.p.cerrado.setChecked(True)
        with patch.object(self.p, 'pedir_confirmacion', return_value=True), \
             patch.object(gui_usbhelper.usbhelper.os, 'geteuid', return_value=1000):
            self.p.confirmar()
            self.esperar()
        self.assertFalse(self.messages)
        self.assertIn('Respaldo:', self.p.detalle.toPlainText())
        self.assertIsNone(self.p.plan)
        self.assertFalse(self.p.guardar.isEnabled())
        self.assertEqual(next(self.config.parent.glob('*.bak')).read_bytes(), fixture())

    def test_noop_deshabilita_aplicar(self):
        self.config.write_bytes(fixture().replace(b'EUR</value>', b'USA</value>'))
        self.preparar()
        self.p.cerrado.setChecked(True)
        self.assertFalse(self.p.guardar.isEnabled())
        self.assertIn('ya coincide', self.p.detalle.toPlainText())

    def test_cambiar_json_o_config_invalida(self):
        self.preparar()
        self.p.cerrado.setChecked(True)
        self.p.json.setText(str(self.base / 'otro.json'))
        self.assertIsNone(self.p.plan)
        self.assertFalse(self.p.cerrado.isChecked())
        self.assertFalse(self.p.guardar.isEnabled())
        self.preparar()
        self.p.configs.setCurrentIndex(0)
        self.assertIsNone(self.p.plan)

    def test_config_cambiada_falla_sin_sobrescribir(self):
        self.preparar()
        self.p.cerrado.setChecked(True)
        antes = fixture().replace(b'EUR</value>', b'JPN</value>')
        self.config.write_bytes(antes)
        with patch.object(self.p, 'pedir_confirmacion', return_value=True), \
             patch.object(gui_usbhelper.usbhelper.os, 'geteuid', return_value=1000):
            self.p.confirmar()
            self.esperar()
        self.assertTrue(self.messages)
        self.assertEqual(self.config.read_bytes(), antes)
        self.assertIsNone(self.p.plan)

    def test_confirmacion_texto_plano_y_volver_por_defecto(self):
        self.preparar()
        seen = []
        def inspect(box):
            seen.append((box.textFormat(), box.defaultButton().text(), box.escapeButton().text()))
            return 0
        with patch.object(QMessageBox, 'exec', inspect):
            self.assertFalse(self.p.pedir_confirmacion(self.p.plan))
        self.assertEqual(seen, [(Qt.TextFormat.PlainText, 'Volver', 'Volver')])

    def test_config_incompleta_informa_sin_escritura(self):
        antes = fixture().replace(b'name="Region"', b'name="otra"')
        self.config.write_bytes(antes)
        self.preparar()
        self.assertTrue(self.messages)
        self.assertIsNone(self.p.plan)
        self.assertEqual(self.config.read_bytes(), antes)


if __name__ == '__main__':
    unittest.main()
