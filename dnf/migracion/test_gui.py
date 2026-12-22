"""Pruebas Qt con archivos ficticios; se omiten si PySide6 no está instalado."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT = importlib.util.find_spec("PySide6") is not None
if QT:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    import gui


@unittest.skipUnless(QT and os.name == "posix", "Requiere Linux y PySide6")
class InterfazTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.source = self.base / "origen"
        self.source.mkdir()
        (self.source / "vacía").mkdir()
        (self.source / "hola.txt").write_text("Véspera\n", encoding="utf-8")
        (self.source / "sin contenido").touch()
        self.dest = self.base / "copia"
        self.window = gui.Ventana()
        self.messages = []
        self.window.informar = lambda title, text: self.messages.append((title, text))

    def tearDown(self):
        self.esperar()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def esperar(self):
        limit = time.monotonic() + 10
        while self.window.trabajo is not None and time.monotonic() < limit:
            self.app.processEvents()
            QTest.qWait(5)
        self.assertIsNone(self.window.trabajo, "El trabajo no terminó")
        self.app.processEvents()

    def preparar(self):
        self.window.origen.setText(str(self.source))
        self.window.padre.setText(str(self.base))
        self.window.nombre.setText(self.dest.name)
        self.window.analizar_copia()
        self.esperar()

    def test_ejemplo_propuestas_y_filtros_sin_copia(self):
        with patch.object(gui.transferir, "copiar") as copy_files:
            self.window.cargar_ejemplo()
            self.esperar()
            self.assertEqual(self.window.apps.rowCount(), 2)
            self.assertEqual(self.window.plan_apps["resumen"]["entradas_repetidas"], 1)
            self.window.buscar.setText("usbhelper")
            self.assertEqual(self.window.apps.rowCount(), 1)
            self.window.apps.selectRow(0)
            self.assertIn("USBHelperLauncher", self.window.detalles.toPlainText())
            self.assertIn("\nVersión registrada:", self.window.detalles.toPlainText())
            self.window.buscar.clear()
            self.window.filtro.setCurrentIndex(self.window.filtro.findData("linux"))
            self.assertEqual(self.window.apps.rowCount(), 1)
            self.assertEqual(self.window.apps.item(0, 0).text(), "Blender")
            copy_files.assert_not_called()

    def test_inventario_invalido_limpia_propuestas_previas(self):
        self.window.cargar_ejemplo()
        self.esperar()
        invalid = self.base / "invalido.json"
        invalid.write_text('{}')
        self.window.cargar_inventario(invalid)
        self.esperar()
        self.assertIsNone(self.window.plan_apps)
        self.assertEqual(self.window.apps.rowCount(), 0)
        self.assertFalse(self.window.exportar_apps.isEnabled())
        self.assertTrue(self.messages)

    def test_analizar_no_copia_y_revisa_archivos(self):
        self.preparar()
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.window.archivos.rowCount(), 2)
        self.assertTrue(self.window.ejecutar.isEnabled())
        self.assertIn(str(self.dest / "archivos"), self.window.resumen_copia.text())
        self.assertEqual(self.window.resumen_copia.text().count("\n"), 3)
        self.assertEqual(len(self.window.plan_copia["contenido"]["carpetas"]), 1)

    def test_cancelar_no_crea_destino(self):
        self.preparar()
        with patch.object(self.window, "pedir_confirmacion", return_value=False):
            self.window.confirmar_copia()
        self.assertFalse(self.dest.exists())
        self.assertIsNotNone(self.window.plan_copia)

    def test_confirmacion_vuelve_por_defecto_y_es_texto_plano(self):
        self.preparar()
        seen = []

        def inspect(box):
            seen.append((box.defaultButton().text(), box.escapeButton().text(), box.textFormat()))
            return 0

        with patch.object(QMessageBox, "exec", inspect):
            self.assertFalse(self.window.pedir_confirmacion(self.window.plan_copia))
        self.assertEqual(seen, [("Volver", "Volver", Qt.TextFormat.PlainText)])

    def test_copia_confirmada_verifica_y_conserva_origen(self):
        self.preparar()
        with patch.object(self.window, "pedir_confirmacion", return_value=True):
            self.window.confirmar_copia()
        self.esperar()
        self.assertFalse(self.messages)
        self.assertEqual((self.dest / "archivos/hola.txt").read_bytes(), (self.source / "hola.txt").read_bytes())
        self.assertTrue((self.dest / "archivos/vacía").is_dir())
        report = json.loads((self.dest / "resultado.json").read_text())
        self.assertEqual(report["resultado"], "correcto")
        self.assertEqual(report["archivos_verificados"], 2)
        self.assertIsNone(self.window.plan_copia)
        self.assertFalse(self.window.ejecutar.isEnabled())
        self.assertIn("COPIA VERIFICADA", self.window.resumen_copia.text())

    def test_editar_ruta_invalida_plan(self):
        self.preparar()
        self.window.nombre.setText("otra-copia")
        self.assertIsNone(self.window.plan_copia)
        self.assertFalse(self.window.ejecutar.isEnabled())
        self.assertEqual(self.window.archivos.rowCount(), 0)

    def test_cambio_en_origen_bloquea_copia(self):
        self.preparar()
        (self.source / "nuevo.txt").write_text("archivo nuevo")
        with patch.object(self.window, "pedir_confirmacion", return_value=True):
            self.window.confirmar_copia()
        self.esperar()
        self.assertFalse(self.dest.exists())
        self.assertTrue(self.messages)
        self.assertIn("cambió", self.messages[0][1])
        self.assertFalse(self.window.ejecutar.isEnabled())

    def test_espacio_insuficiente_bloquea_boton(self):
        self.preparar()
        self.window.plan_copia["libres_al_planificar"] = 0
        self.window.mostrar_copia(self.window.plan_copia)
        self.window.actualizar_controles()
        self.assertFalse(self.window.ejecutar.isEnabled())
        self.assertIn("insuficiente", self.window.resumen_copia.text())

    def test_enlace_bloquea_analisis(self):
        (self.source / "enlace").symlink_to("hola.txt")
        self.preparar()
        self.assertIsNone(self.window.plan_copia)
        self.assertFalse(self.dest.exists())
        self.assertTrue(self.messages)

    def test_destino_existente_no_se_toca(self):
        self.dest.mkdir()
        sentinel = self.dest / "conservar"
        sentinel.write_text("existente")
        self.preparar()
        self.assertEqual(sentinel.read_text(), "existente")
        self.assertIsNone(self.window.plan_copia)
        self.assertTrue(self.messages)

    def test_ventana_responde_y_no_cierra_durante_trabajo(self):
        release = threading.Event()
        completed, ticks = [], []
        self.window.show()
        self.window.iniciar(lambda: release.wait(5), completed.append, "Prueba")
        try:
            QTimer.singleShot(0, lambda: ticks.append(True))
            QTest.qWait(20)
            self.assertTrue(ticks)
            self.assertFalse(self.window.origen.isEnabled())
            self.window.close()
            self.assertTrue(self.window.isVisible())
        finally:
            release.set()
            self.esperar()
        self.assertEqual(completed, [True])
        self.assertTrue(self.window.origen.isEnabled())

    def test_guardar_plan_fuera_del_origen_y_sin_sobrescritura(self):
        self.preparar()
        bad = self.source / "plan.json"
        with patch.object(gui.QFileDialog, "getSaveFileName", return_value=(str(bad), "JSON")):
            self.window.guardar_copia()
            self.esperar()
        self.assertFalse(bad.exists())
        self.assertTrue(self.messages)
        self.messages.clear()
        good = self.base / "plan.json"
        with patch.object(gui.QFileDialog, "getSaveFileName", return_value=(str(good), "JSON")):
            self.window.guardar_copia()
            self.esperar()
            first = good.read_bytes()
            self.window.guardar_copia()
            self.esperar()
        self.assertEqual(good.read_bytes(), first)
        self.assertEqual(json.loads(first)["destino"], str(self.dest))
        self.assertTrue(self.messages)

    def test_guardar_propuestas_sin_ejecutarlas(self):
        self.window.cargar_ejemplo()
        self.esperar()
        with patch.object(gui.QFileDialog, "getExistingDirectory", return_value=str(self.base)):
            self.window.guardar_apps()
            self.esperar()
        reports = list(self.base.glob("vespera-propuestas-*/plan.json"))
        self.assertEqual(len(reports), 1)
        data = json.loads(reports[0].read_text())
        self.assertTrue(data["simulacion"])
        self.assertTrue(all(not a["seleccionada"] for a in data["aplicaciones"]))


if __name__ == "__main__":
    unittest.main()
