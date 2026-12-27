import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).with_name("vespera-migrar.py")


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def ejecutar(self, *args, check=True):
        return subprocess.run([sys.executable, str(CLI), *map(str, args)],
                              cwd=self.base, capture_output=True, text=True, check=check)

    def test_inventario_ficticio_desde_otro_directorio(self):
        result = self.ejecutar("inventario", "--demo", "--json")
        informes = json.loads(result.stdout)
        self.assertEqual(len(informes), 2)
        self.assertTrue(all(i["usuarios"] for i in informes))
        self.assertEqual(list(self.base.iterdir()), [])

    def test_plan_aplicaciones_y_catalogo_desde_otro_directorio(self):
        destino = self.base / "plan"
        self.ejecutar("plan-aplicaciones", "--demo", "--priorizar", "USBHelperLauncher", "--salida", destino)
        plan = json.loads((destino / "plan.json").read_text())
        self.assertEqual(plan["resumen"]["registros_consolidados"], 2)
        self.assertEqual(plan["resumen"]["propuestas_linux"], 1)
        self.assertTrue(plan["aplicaciones"][1]["prioritaria"])

    def test_plan_y_copia_mediante_el_lanzador(self):
        origen = self.base / "origen"
        origen.mkdir()
        (origen / "Árbol.txt").write_text("Ejemplo\n")
        plan = self.base / "plan.json"
        destino = self.base / "destino"
        self.ejecutar("plan-copia", "--origen", origen, "--destino", destino, "--guardar", plan)
        self.assertFalse(destino.exists())
        self.ejecutar("copiar", "--plan", plan)
        self.assertEqual((destino / "archivos/Árbol.txt").read_bytes(), (origen / "Árbol.txt").read_bytes())
        self.assertEqual(json.loads((destino / "resultado.json").read_text())["resultado"], "correcto")

    def test_region_exige_destino_explicito(self):
        result = self.ejecutar("region-usbhelper", "--preferencias", "ficticio.json", check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--config", result.stderr)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_comando_invalido_y_ayuda_no_crean_archivos(self):
        result = self.ejecutar("inventado", check=False)
        self.assertEqual(result.returncode, 2)
        for comando in ("inventario", "plan-aplicaciones", "plan-copia", "copiar", "region-usbhelper"):
            self.assertIn("usage:", self.ejecutar(comando, "--help").stdout)
        self.assertEqual(list(self.base.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
