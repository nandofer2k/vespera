#!/usr/bin/env python3
"""Pruebas sobre árboles ficticios; nunca sobre datos personales."""
import errno
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import inventario as inv


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        inv.demo(self.base)
        self.linux = self.base / "linux"
        self.windows = self.base / "windows"

    def test_linux_detection_profiles_and_apps(self):
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["ID"], "fedora")
        self.assertEqual(report["usuarios"][0]["nombre"], "demo")
        folders = report["usuarios"][0]["carpetas"]
        self.assertIn({"categoria": "documentos", "ruta": "home/demo/Documentos"}, folders)
        self.assertEqual(report["aplicaciones"][0]["nombre"], "Krita")
        self.assertNotIn("NO_EJECUTAR", json.dumps(report))

    def test_windows_is_only_structural_detection(self):
        report = inv.scan(self.windows)
        self.assertEqual(report["sistema"]["familia"], "windows")
        self.assertNotIn("VERSION_ID", report["sistema"])
        self.assertEqual(report["aplicaciones"][0]["evidencia"], "carpeta_candidata_no_confirmada")
        self.assertEqual(report["aplicaciones"][0]["compatibilidad"], "no_evaluada")
        self.assertIn("nube_por_comprobar", [x["categoria"] for x in report["usuarios"][0]["carpetas"]])

    def test_source_contents_and_modes_unchanged(self):
        def snapshot():
            return {str(p.relative_to(self.base)): (p.read_bytes(), p.stat().st_mode)
                    for p in self.base.rglob("*") if p.is_file()}
        before = snapshot()
        inv.scan(self.linux)
        inv.scan(self.windows)
        self.assertEqual(before, snapshot())

    def test_personal_files_and_credentials_not_opened(self):
        secret = self.linux / "home/demo/.ssh/id_ed25519"
        secret.parent.mkdir()
        secret.write_text("DO_NOT_READ")
        original = inv.Source.open
        opened = []
        def track(source, path, directory=False):
            if not directory:
                opened.append(path)
            return original(source, path, directory)
        with patch.object(inv.Source, "open", track):
            report = inv.scan(self.linux)
        self.assertFalse(any("Documentos/" in p or ".ssh" in p for p in opened))
        self.assertNotIn("DO_NOT_READ", json.dumps(report))
        self.assertNotIn("Documento ficticio", json.dumps(report))

    def test_symlink_escape_and_symlink_profile_skipped(self):
        outside = self.base / "outside"
        outside.mkdir()
        (self.linux / "home/demo/Downloads").symlink_to(outside, target_is_directory=True)
        (self.linux / "home/other").symlink_to(outside, target_is_directory=True)
        report = inv.scan(self.linux)
        self.assertEqual(len(report["usuarios"]), 1)
        self.assertFalse(any(f["categoria"] == "descargas" for f in report["usuarios"][0]["carpetas"]))
        self.assertTrue(report["avisos"])

    def test_fifo_metadata_not_read_and_os_release_fallback(self):
        (self.linux / "etc/os-release").unlink()
        os.mkfifo(self.linux / "etc/os-release")
        lib = self.linux / "usr/lib"
        lib.mkdir(parents=True)
        (lib / "os-release").write_text('ID=test\nNAME="Fallback"\n')
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["ID"], "test")
        self.assertTrue(report["avisos"])

    def test_xdg_disable_and_traversal_not_followed(self):
        config = self.linux / "home/demo/.config/user-dirs.dirs"
        config.write_text('XDG_DOCUMENTS_DIR="$HOME"\nXDG_PICTURES_DIR="$HOME/../../outside"\n')
        report = inv.scan(self.linux)
        self.assertEqual(report["usuarios"][0]["carpetas"], [])
        self.assertTrue(report["avisos"])

    def test_no_shell_expansion(self):
        (self.linux / "etc/os-release").write_text('ID=test\nPRETTY_NAME="$(touch DO_NOT_CREATE)"\n')
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["PRETTY_NAME"], "$(touch DO_NOT_CREATE)")
        self.assertFalse((self.base / "DO_NOT_CREATE").exists())

    def test_permission_error_is_visible(self):
        original = inv.Source.open
        def deny(source, path, directory=False):
            if path == "home/demo/Documentos":
                raise PermissionError(errno.EACCES, "Permission denied")
            return original(source, path, directory)
        with patch.object(inv.Source, "open", deny):
            report = inv.scan(self.linux)
        self.assertTrue(any("Permission denied" in x for x in report["avisos"]))

    def test_limits_large_metadata_and_paths(self):
        source = inv.Source(self.linux, limit=1)
        try:
            source.entries("home/demo")
            self.assertTrue(any("parcial" in w for w in source.warnings))
            self.assertIsNone(source.text("etc/os-release", max_bytes=2))
            for path in ("/etc/passwd", "../../etc/passwd"):
                with self.assertRaises(ValueError):
                    source.open(path)
        finally:
            source.close()

    def test_unknown_and_ambiguous_roots_rejected(self):
        unknown = self.base / "empty"
        unknown.mkdir()
        with self.assertRaises(ValueError):
            inv.scan(unknown)
        (self.linux / "Windows/System32/config").mkdir(parents=True)
        (self.linux / "Users").mkdir()
        with self.assertRaises(ValueError):
            inv.scan(self.linux)

    def test_terminal_control_characters_escaped(self):
        self.assertEqual(inv.clean("a\x1b[31m\nb"), "a?[31m?b")

    def make_release_alias(self, target):
        (self.linux / "etc/os-release").unlink()
        (self.linux / "etc/os-release").symlink_to(target)
        path = self.linux / "usr/lib/os-release"
        path.parent.mkdir(parents=True)
        path.write_text('ID=fixture\nNAME="Dentro de la fuente"\n')
        return path

    def test_standard_os_release_alias_has_no_false_warning(self):
        self.make_release_alias("../usr/lib/os-release")
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["ID"], "fixture")
        self.assertEqual(report["sistema"]["archivo_identificacion"], "usr/lib/os-release")
        self.assertEqual(report["avisos"], [])

    def test_absolute_known_alias_stays_in_source(self):
        self.make_release_alias("/usr/lib/os-release")
        self.assertEqual(inv.scan(self.linux)["sistema"]["ID"], "fixture")

    def test_arbitrary_release_symlink_not_followed(self):
        secret = self.base / "external-release"
        secret.write_text('ID=outside\n')
        self.make_release_alias(str(secret))
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["ID"], "fixture")
        self.assertTrue(any("Enlace no admitido" in w for w in report["avisos"]))

    def test_known_alias_does_not_allow_second_symlink(self):
        path = self.make_release_alias("../usr/lib/os-release")
        external = self.base / "external-release"
        external.write_text('ID=outside\n')
        path.unlink()
        path.symlink_to(external)
        with self.assertRaises(ValueError):
            inv.scan(self.linux)

    def test_regular_os_release_has_precedence(self):
        path = self.linux / "usr/lib/os-release"
        path.parent.mkdir(parents=True)
        path.write_text('ID=other\n')
        report = inv.scan(self.linux)
        self.assertEqual(report["sistema"]["ID"], "fedora")
        self.assertEqual(report["sistema"]["archivo_identificacion"], "etc/os-release")

    def test_metadata_classification_keeps_launchers_and_not_exec(self):
        examples = {
            "kcm_example.desktop": ("", "ajustes"),
            "settings.desktop": ("Categories=Settings;DesktopSettings;", "ajustes"),
            "handler.desktop": ("NoDisplay=true", "sin_menu"),
            "kde.desktop": ("OnlyShowIn=KDE;", "condicional"),
            "not_gnome.desktop": ("NotShowIn=GNOME;", "condicional"),
            "conditional.desktop": ("TryExec=NO_RUN_OR_EXPORT", "condicional"),
            "invalid.desktop": ("NoDisplay=maybe", "por_revisar"),
        }
        directory = self.linux / "usr/share/applications"
        for filename, (fields, _) in examples.items():
            (directory / filename).write_text(
                '[Desktop Entry]\nType=Application\nName=Ejemplo\nExec=NO_RUN_OR_EXPORT\n' + fields + '\n')
        report = inv.scan(self.linux)
        apps = {Path(a["ruta"]).name: a for a in report["aplicaciones"]}
        self.assertEqual(len(apps), 8)
        for filename, (_, expected) in examples.items():
            self.assertEqual(apps[filename]["clasificacion"]["grupo"], expected)
            self.assertEqual(apps[filename]["compatibilidad"], "no_evaluada")
        self.assertEqual(report["resumen_lanzadores"]["grupos"]["candidata"], 1)
        self.assertEqual(sum(report["resumen_lanzadores"]["grupos"].values()), 8)
        self.assertIsNone(report["resumen_lanzadores"]["programas_unicos"])
        self.assertNotIn("NO_RUN_OR_EXPORT", json.dumps(report))

    def test_same_names_not_merged_and_hidden_omitted(self):
        directory = self.linux / "usr/share/applications"
        content = '[Desktop Entry]\nType=Application\nName=Krita\nExec=NO_RUN\n'
        (directory / "same-name.desktop").write_text(content)
        (directory / "hidden.desktop").write_text(content + 'Hidden=true\n')
        report = inv.scan(self.linux)
        self.assertEqual(len(report["aplicaciones"]), 2)

    def test_display_prioritizes_candidate_and_preserves_json(self):
        import contextlib
        import io
        directory = self.linux / "usr/share/applications"
        (directory / "aaa.desktop").write_text(
            '[Desktop Entry]\nType=Application\nName=AAA interno\nNoDisplay=true\n')
        report = inv.scan(self.linux)
        before = json.dumps(report)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            inv.display(report)
        self.assertLess(output.getvalue().index('Krita [candidata]'),
                        output.getvalue().index('AAA interno [sin_menu]'))
        self.assertEqual(before, json.dumps(report))


if __name__ == "__main__":
    unittest.main(verbosity=2)
