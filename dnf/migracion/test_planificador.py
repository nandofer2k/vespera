import copy
import json
from pathlib import Path
import tempfile
import unittest
import planificador as p


CATALOGO = p.cargar_json(Path(__file__).with_name("catalogo.json"))


class PlanTests(unittest.TestCase):
    def test_catalogo_ocho_productos_con_fuentes_y_sin_promesas(self):
        self.assertEqual(len(CATALOGO["aplicaciones"]), 8)
        self.assertEqual(len({a["id"] for a in CATALOGO["aplicaciones"]}), 8)
        for entry in CATALOGO["aplicaciones"]:
            with self.subTest(entry["id"]):
                data = p.demo()
                data["aplicaciones"] = [{"nombre": entry["nombre"], "editor": entry["editores"][0]}]
                app = p.crear_plan(data, CATALOGO)["aplicaciones"][0]
                self.assertEqual(app["ruta_propuesta"], "version_linux")
                self.assertTrue(app["fuentes"][0].startswith("https://"))
                self.assertEqual(app["fuente_revisada"], entry["revisado"])
                self.assertEqual(app["estado"], "propuesta_sin_prueba")
                self.assertFalse(app["seleccionada"])
                data["aplicaciones"][0]["editor"] = "Editor distinto"
                self.assertEqual(p.crear_plan(data, CATALOGO)["resumen"]["propuestas_linux"], 0)

    def test_steam_no_reconoce_steamvr_por_prefijo(self):
        data = p.demo()
        data["aplicaciones"] = [{"nombre": "SteamVR", "editor": "Valve Corporation"}]
        self.assertEqual(p.crear_plan(data, CATALOGO)["resumen"]["propuestas_linux"], 0)

    def test_deduplica_solo_datos_iguales_con_procedencia(self):
        plan = p.crear_plan(p.demo(), CATALOGO, ["USBHelperLauncher"])
        self.assertEqual(plan["resumen"]["entradas_repetidas"], 1)
        app = plan["aplicaciones"][1]
        self.assertEqual(app["entradas_origen"], [2, 3])
        self.assertEqual(app["vistas_registro"], ["Registry64", "Registry32"])
        self.assertTrue(app["prioritaria"])
        self.assertEqual(app["ruta_propuesta"], "pendiente_investigacion")

    def test_no_combina_versiones_claves_ambitos_o_metadatos_distintos(self):
        for campo in ("version", "clave_registro", "ambito", "metadatos"):
            with self.subTest(campo=campo):
                datos = p.demo()
                datos["aplicaciones"][2][campo] = "diferente"
                self.assertEqual(len(p.consolidar(datos["aplicaciones"])), 3)

    def test_no_combina_appx_por_nombre(self):
        datos = p.demo()
        for app in datos["aplicaciones"]:
            app["evidencia"] = "appx"
        self.assertEqual(len(p.consolidar(datos["aplicaciones"])), 3)

    def test_mismo_nombre_editor_diferente_no_recibe_propuesta(self):
        datos = p.demo()
        datos["aplicaciones"][0]["editor"] = "Otro fabricante"
        self.assertEqual(p.crear_plan(datos, CATALOGO)["resumen"]["propuestas_linux"], 0)

    def test_coincidencia_no_declara_compatibilidad_probada(self):
        app = p.crear_plan(p.demo(), CATALOGO)["aplicaciones"][0]
        self.assertEqual(app["ruta_propuesta"], "version_linux")
        self.assertEqual(app["estado"], "propuesta_sin_prueba")
        self.assertFalse(app["seleccionada"])
        self.assertFalse(app["ajustes_localizados"])

    def test_solapamiento_por_componentes_no_por_prefijo(self):
        datos = p.demo()
        datos["usuarios"][0]["carpetas"].append({"categoria": "otro", "ruta": "C:\\Users\\demo\\OneDriveBackup"})
        plan = p.crear_plan(datos, CATALOGO)
        self.assertEqual(plan["solapamientos"], [{"tipo": "contiene", "padre": "carpeta-1", "hija": "carpeta-2"}])

    def test_windows_case_insensitive_y_acentos(self):
        carpetas = [{"nombre": "demo", "carpetas": [
            {"categoria": "a", "ruta": "C:\\Users\\demo\\Imágenes"},
            {"categoria": "b", "ruta": "c:\\users\\DEMO\\Imágenes\\Fotos"}]}]
        self.assertEqual(len(p.plan_carpetas(carpetas)[1]), 1)

    def test_rechaza_rutas_ambiguas_sin_visitarlas(self):
        for ruta in ("relativa", "C:\\a\\..\\b", "\\\\?\\C:\\archivo"):
            self.assertIsNone(p.ruta_windows(ruta))

    def test_inventario_no_se_modifica(self):
        datos = p.demo()
        original = copy.deepcopy(datos)
        p.crear_plan(datos, CATALOGO)
        self.assertEqual(datos, original)

    def test_bom_lista_y_salida_sin_sobrescritura(self):
        with tempfile.TemporaryDirectory() as carpeta:
            entrada = Path(carpeta) / "inventario.json"
            entrada.write_text(json.dumps([p.demo()]), encoding="utf-8-sig")
            plan = p.crear_plan(p.cargar_json(entrada), CATALOGO)
            salida = Path(carpeta) / "plan"
            p.guardar(plan, salida)
            antes = (salida / "plan.json").read_bytes()
            with self.assertRaises(FileExistsError):
                p.guardar(plan, salida)
            self.assertEqual((salida / "plan.json").read_bytes(), antes)
            self.assertEqual(json.loads(antes)["modo"], "solo_plan_sin_transferencia")

    def test_entradas_invalidas(self):
        for datos in ([], [{}, {}], {}, {"version": "0.2"}):
            with self.assertRaises(ValueError):
                p.validar(datos)
        datos = p.demo()
        datos["usuarios"][0]["carpetas"][0]["ruta"] = ["no es texto"]
        with self.assertRaises(ValueError):
            p.validar(datos)

    def test_prioridad_inexistente_no_se_asigna_por_parecido(self):
        plan = p.crear_plan(p.demo(), CATALOGO, ["USBHelper"])
        self.assertEqual(plan["prioridades_no_encontradas"], ["usbhelper"])
        self.assertFalse(any(a["prioritaria"] for a in plan["aplicaciones"]))

    def test_texto_no_inyecta_controles_en_terminal(self):
        datos = p.demo()
        datos["usuarios"][0]["carpetas"][0]["categoria"] = "nube\x1b[2J\n"
        self.assertNotIn("\x1b", p.resumen(p.crear_plan(datos, CATALOGO)))


if __name__ == "__main__":
    unittest.main()
