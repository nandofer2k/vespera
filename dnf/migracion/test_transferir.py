import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import transferir as t


class TransferenciaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.origen = self.base / "origen"
        self.destino = self.base / "destino"
        self.origen.mkdir()
        (self.origen / "sub carpeta").mkdir()
        (self.origen / "vacía").mkdir()
        (self.origen / "sub carpeta/ñ.txt").write_bytes("Documento de prueba.\n".encode())
        (self.origen / "vacío.bin").write_bytes(b"")
        (self.origen / "binario.bin").write_bytes(bytes(range(256)) * 8192)

    def plan(self):
        return t.crear_plan(self.origen, self.destino)

    def test_plan_no_crea_destino_y_copia_verifica_contenido_y_mtime(self):
        plan = self.plan()
        self.assertFalse(self.destino.exists())
        self.assertEqual(len(plan["contenido"]["archivos"]), 3)
        guardado = self.base / "plan.json"
        t.escribir_json_nuevo(guardado, plan)
        informe = t.copiar(t.leer_plan(guardado))
        self.assertEqual(informe["resultado"], "correcto")
        self.assertEqual(informe["archivos_verificados"], 3)
        for registro in plan["contenido"]["archivos"]:
            a = self.origen / registro["ruta"]
            b = self.destino / "archivos" / registro["ruta"]
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(a.stat().st_mtime_ns, b.stat().st_mtime_ns)
        self.assertTrue((self.destino / "archivos/vacía").is_dir())
        self.assertEqual(json.loads((self.destino / "resultado.json").read_text())["resultado"], "correcto")

    def test_no_sobrescribe_plan_existente(self):
        archivo = self.base / "plan.json"
        archivo.write_text("conservar")
        with self.assertRaises(FileExistsError):
            t.escribir_json_nuevo(archivo, self.plan())
        self.assertEqual(archivo.read_text(), "conservar")

    def test_no_sobrescribe_destino_ni_repite_copia(self):
        plan = self.plan()
        t.copiar(plan)
        antes = (self.destino / "resultado.json").read_bytes()
        with self.assertRaises(FileExistsError):
            t.copiar(plan)
        self.assertEqual((self.destino / "resultado.json").read_bytes(), antes)

    def test_rechaza_destino_creado_despues_del_plan(self):
        plan = self.plan()
        self.destino.mkdir()
        (self.destino / "conservar.txt").write_text("conservar")
        with self.assertRaises(FileExistsError):
            t.copiar(plan)
        self.assertEqual(list(self.destino.iterdir()), [self.destino / "conservar.txt"])

    def test_origen_modificado_bloquea_antes_de_crear_destino(self):
        plan = self.plan()
        (self.origen / "vacío.bin").write_bytes(b"nuevo")
        with self.assertRaises(ValueError):
            t.copiar(plan)
        self.assertFalse(self.destino.exists())

    def test_archivo_anadido_bloquea_plan_antiguo(self):
        plan = self.plan()
        (self.origen / "nuevo.txt").write_text("nuevo")
        with self.assertRaises(ValueError):
            t.copiar(plan)
        self.assertFalse(self.destino.exists())

    def test_archivo_eliminado_bloquea_plan_antiguo(self):
        plan = self.plan()
        (self.origen / "vacío.bin").unlink()
        with self.assertRaises(ValueError):
            t.copiar(plan)
        self.assertFalse(self.destino.exists())

    def test_no_admite_destino_dentro_del_origen_ni_al_reves(self):
        for origen, destino in ((self.origen, self.origen / "copia"), (self.origen, self.origen),
                                (self.origen, self.base), (Path("/" + str(self.origen)), self.origen / "copia")):
            with self.assertRaises(ValueError):
                t.crear_plan(origen, destino)

    def test_no_sigue_enlaces_en_archivos_o_ancestros(self):
        (self.origen / "enlace").symlink_to(self.base / "no-existe")
        with self.assertRaises(ValueError):
            self.plan()
        (self.origen / "enlace").unlink()
        alias = self.base / "alias"
        alias.symlink_to(self.origen, target_is_directory=True)
        with self.assertRaises(OSError):
            t.crear_plan(alias, self.destino)

    def test_fifo_se_rechaza_sin_leerlo(self):
        os.mkfifo(self.origen / "fifo")
        with self.assertRaises(ValueError):
            self.plan()

    def test_plan_no_admite_escape_de_ruta(self):
        plan = self.plan()
        for ruta in ("../externo", "/etc/passwd", "sub/../externo", "a//b"):
            alterado = copy.deepcopy(plan)
            alterado["contenido"]["archivos"][0]["ruta"] = ruta
            archivo = self.base / "alterado.json"
            archivo.write_text(json.dumps(alterado))
            with self.assertRaises(ValueError):
                t.leer_plan(archivo)

    def test_json_con_claves_repetidas_se_rechaza(self):
        archivo = self.base / "alterado.json"
        archivo.write_text('{"version":"a","version":"b"}')
        with self.assertRaises(ValueError):
            t.leer_plan(archivo)

    def test_limite_de_entradas(self):
        with patch.object(t, "MAX_ENTRADAS", 1):
            with self.assertRaises(ValueError):
                self.plan()

    def test_espacio_insuficiente_no_crea_destino(self):
        plan = self.plan()
        with patch.object(t, "destino_disponible", return_value=(plan["padre_destino"], 0)):
            with self.assertRaisesRegex(ValueError, "espacio"):
                t.copiar(plan)
        self.assertFalse(self.destino.exists())

    def test_error_de_copia_se_registra_incompleto_y_conserva_originales(self):
        plan = self.plan()
        with patch.object(t, "copiar_archivo", side_effect=OSError("fallo de escritura simulado")):
            with self.assertRaises(OSError):
                t.copiar(plan)
        informe = json.loads((self.destino / "resultado.json").read_text())
        self.assertEqual(informe["resultado"], "incompleto")
        self.assertTrue((self.origen / "binario.bin").exists())

    def test_cambio_durante_copia_no_produce_exito(self):
        plan = self.plan()
        original = t.copiar_archivo
        def alterar(origen_fd, destino_fd, registro):
            original(origen_fd, destino_fd, registro)
            (self.origen / "archivo-nuevo").write_text("cambio")
        with patch.object(t, "copiar_archivo", side_effect=alterar):
            with self.assertRaises(ValueError):
                t.copiar(plan)
        self.assertEqual(json.loads((self.destino / "resultado.json").read_text())["resultado"], "incompleto")

    def test_destino_corrupto_se_detecta(self):
        plan = self.plan()
        original = t.digest_archivo
        def corromper(fd, nombre):
            estado, digest = original(fd, nombre)
            if os.readlink('/proc/self/fd/' + str(fd)).startswith(str(self.destino)):
                return estado, "0" * 64
            return estado, digest
        with patch.object(t, "digest_archivo", side_effect=corromper):
            with self.assertRaisesRegex(ValueError, "no coincide"):
                t.copiar(plan)
        self.assertEqual(json.loads((self.destino / "resultado.json").read_text())["resultado"], "incompleto")


if __name__ == "__main__":
    unittest.main()
