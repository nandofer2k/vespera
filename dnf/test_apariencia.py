#!/usr/bin/env python3
"""Pruebas sin KDE, sudo ni modificaciones fuera de directorios temporales."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

installer = load("installer", "instalar-apariencia.py")
first = load("first", "primer-inicio.py")

class AppearanceTests(unittest.TestCase):
    def test_merge_keeps_security_settings_and_nested_groups(self):
        original = "# local\n[Greeter]\nTheme=custom\nWallpaperPluginId=old\n\n[General]\nLockOnResume=true\nTimeout=5\n"
        updates = {"Greeter": {"WallpaperPluginId": "org.kde.image"}, "Greeter][Wallpaper][org.kde.image][General": {"Image": "file:///usr/share/vespera/fondo.png"}}
        result = installer.merge_ini(original, updates)
        self.assertIn("# local\n", result)
        self.assertIn("LockOnResume=true\nTimeout=5", result)
        self.assertIn("Theme=custom", result)
        self.assertIn("[Greeter][Wallpaper][org.kde.image][General]\nImage=", result)
        self.assertEqual(result, installer.merge_ini(result, updates))

    def test_stage_installs_metadata_defaults_and_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, root = Path(tmp) / "repo", Path(tmp) / "target"
            base = repo / "files/system"
            resources = ["usr/share/vespera/fondo.png", "usr/share/vespera/logo.png", "usr/share/color-schemes/vespera-claro.colors", f"{installer.PLYMOUTH}/vespera.plymouth", f"{installer.PLYMOUTH}/vespera.script", f"{installer.PLYMOUTH}/background.png", f"{installer.SPLASH}/contents/splash/Splash.qml", f"{installer.SPLASH}/contents/splash/images/vespera-splash.png", "etc/skel/.config/fastfetch/config.jsonc"]
            resources += [f"{installer.PLYMOUTH}/frame-{n:02}.png" for n in range(1, 12)]
            for resource in resources:
                path = base / resource
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture\n")
            (base / installer.SPLASH / "manifest.json").write_text('{"KPlugin":{"Id":"com.vespera.desktop"},"KPackageStructure":"Plasma/LookAndFeel"}')
            greeter = root / "etc/plasmalogin.conf"
            greeter.parent.mkdir(parents=True)
            old = "[Autologin]\nUser=demo\n[Greeter]\nWallpaperPluginId=old\n"
            greeter.write_text(old)
            writer = installer.install(repo, HERE, root)
            self.assertTrue((root / installer.SPLASH / "metadata.json").is_file())
            self.assertFalse((root / installer.SPLASH / "manifest.json").exists())
            self.assertIn("User=demo", greeter.read_text())
            self.assertEqual((writer.backup / "etc/plasmalogin.conf").read_text(), old)
            self.assertIn("Theme=vespera", (root / "etc/plymouth/plymouthd.conf").read_text())
            self.assertIn("Theme=com.vespera.desktop", (root / "etc/skel/.config/ksplashrc").read_text())
            self.assertTrue((root / "etc/skel/.config/vespera/primer-inicio.pendiente").exists())
            # Reinstalar no vuelve a imponer el greeter a un administrador.
            custom = "[Greeter]\nWallpaperPluginId=custom\n"
            greeter.write_text(custom)
            installer.install(repo, HERE, root)
            self.assertEqual(greeter.read_text(), custom)
            self.assertEqual((root / "usr/libexec/vespera-primer-inicio").stat().st_mode & 0o777, 0o755)

    def test_existing_user_not_enrolled_is_untouched(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(first, "run") as run:
            root = Path(tmp)
            self.assertEqual(first.apply(root / "config", root / "state", root / "data"), 0)
            run.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_once_only_and_retry_failed_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, state, data = root / "config", root / "state", root / "data"
            (config / "vespera").mkdir(parents=True)
            (config / "vespera/primer-inicio.pendiente").touch()
            (config / "fastfetch").mkdir()
            (config / "fastfetch/config.jsonc").write_text("my personal config")
            data.mkdir()
            (data / "fastfetch.jsonc").write_text("default")
            calls = []
            def not_ready(args):
                calls.append(args[0])
                return ""  # D-Bus responde, pero el panel todavía no contiene Kickoff.
            with patch.object(first, "run", side_effect=not_ready):
                self.assertEqual(first.apply(config, state, data, retries=1), 1)
            self.assertTrue((state / "fondo.hecho").exists())
            self.assertFalse((state / "icono.hecho").exists())
            self.assertTrue((config / "vespera/primer-inicio.pendiente").exists())
            self.assertEqual((config / "fastfetch/config.jsonc").read_text(), "my personal config")
            calls.clear()
            def ready(args):
                calls.append(args[0])
                return "('VESPERA_ICON_OK',)"
            with patch.object(first, "run", side_effect=ready):
                self.assertEqual(first.apply(config, state, data, retries=1), 0)
            self.assertEqual(calls, ["gdbus"])
            self.assertFalse((config / "vespera/primer-inicio.pendiente").exists())
            with patch.object(first, "run") as run:
                self.assertEqual(first.apply(config, state, data), 0)
                self.assertEqual(first.apply(config, state, data, explicit=True), 0)
                run.assert_not_called()

    def test_destination_cannot_escape_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            (root / "escape").symlink_to(Path(tmp))
            writer = installer.Writer(root)
            with self.assertRaises(ValueError):
                writer.write("escape/unexpected", b"not allowed")
            self.assertFalse((Path(tmp) / "unexpected").exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
