import copy
from pathlib import Path
import unittest

import planificador as p
import prioridades


class PrioridadesTests(unittest.TestCase):
    def setUp(self):
        self.catalogo = p.cargar_json(Path(__file__).with_name("catalogo.json"))
        self.actual = p.crear_plan(p.demo(), self.catalogo)
        self.guardado = copy.deepcopy(self.actual)
        self.guardado["aplicaciones"][1]["prioritaria"] = True

    def test_recupera_solo_prioridad_y_no_propuestas_guardadas(self):
        saved_app = self.guardado["aplicaciones"][1]
        saved_app.update(ruta_propuesta="ejecutar_programa", seleccionada=True, fuentes=["file:///tmp/ajeno"],
                         estado="compatible_probada", ajustes_localizados=True)
        before = copy.deepcopy(self.actual)
        result = prioridades.recuperar(self.actual, self.guardado)
        self.assertEqual(result, {"agregadas": 1, "coincidentes": 1, "sin_coincidencia": 0})
        before["aplicaciones"][1]["prioritaria"] = True
        self.assertEqual(self.actual, before)

    def test_nombre_igual_version_editor_o_ruta_distintos_no_coinciden(self):
        for key in ("editor", "version", "InstallLocation", "clave_registro"):
            saved = copy.deepcopy(self.guardado)
            saved["aplicaciones"][1]["original"][key] = "distinto"
            result = prioridades.recuperar(self.actual, saved)
            self.assertEqual(result["sin_coincidencia"], 1)
            self.assertFalse(self.actual["aplicaciones"][1]["prioritaria"])

    def test_conserva_marcas_previas_y_no_duplica_al_repetir(self):
        self.actual["aplicaciones"][0]["prioritaria"] = True
        prioridades.recuperar(self.actual, self.guardado)
        result = prioridades.recuperar(self.actual, self.guardado)
        self.assertEqual(result["agregadas"], 0)
        self.assertTrue(all(a["prioritaria"] for a in self.actual["aplicaciones"]))
        self.assertTrue(all(not a["seleccionada"] for a in self.actual["aplicaciones"]))

    def test_validacion_completa_antes_de_cambiar_marcas(self):
        self.guardado["aplicaciones"].append({"original": {}, "prioritaria": "true"})
        before = copy.deepcopy(self.actual)
        with self.assertRaises(ValueError):
            prioridades.recuperar(self.actual, self.guardado)
        self.assertEqual(self.actual, before)

    def test_rechaza_formatos_distintos(self):
        for value in (None, [], p.demo(), {"version": "0.1-plan"}):
            with self.assertRaises(ValueError):
                prioridades.recuperar(self.actual, value)

    def test_cambio_de_orden_no_cambia_identidad(self):
        self.guardado["aplicaciones"].reverse()
        self.guardado["aplicaciones"][0]["original"] = dict(reversed(list(self.guardado["aplicaciones"][0]["original"].items())))
        result = prioridades.recuperar(self.actual, self.guardado)
        self.assertEqual(result["agregadas"], 1)

    def test_resumen_exportado_incluye_prioritaria_pendiente(self):
        prioridades.recuperar(self.actual, self.guardado)
        summary = p.resumen(self.actual)
        self.assertIn("Registros prioritarios: 1", summary)
        self.assertIn("USBHelperLauncher: pendiente_investigacion [PRIORITARIA]", summary)


if __name__ == "__main__":
    unittest.main()
