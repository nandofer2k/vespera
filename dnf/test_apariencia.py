#!/usr/bin/env python3
"""Pruebas sin KDE, sudo ni modificaciones fuera de directorios temporales."""
import importlib.util
import base64
from pathlib import Path
import tempfile
import unittest
import subprocess
from unittest.mock import patch

HERE = Path(__file__).resolve().parent

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

installer = load("installer", "instalar-apariencia.py")
first = load("first", "primer-inicio.py")
correction = load("correction", "corregir-escritorio.py")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")

def desktop_fixture(base):
    for name, data in {
        "usr/share/vespera/fondo.png": PNG,
        "usr/share/vespera/logo.png": PNG,
        "usr/share/vespera/fastfetch.jsonc": b"{}",
        "usr/share/color-schemes/vespera-claro.colors": (HERE / "tests/vespera-claro.colors").read_bytes(),
        f"{installer.SPLASH}/metadata.json": b'{"KPlugin":{"Id":"com.vespera.desktop"}}',
    }.items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

class AppearanceTests(unittest.TestCase):
    def setUp(self):
        # Estas pruebas cubren instalación y rutas, no el códec JPEG XL.
        self.jxl = b"\xff\x0a" + b"synthetic-jxl-for-path-tests"
        for module in (installer, correction.appearance):
            mock = patch.object(module, "setup_wallpaper", return_value=self.jxl)
            mock.start()
            self.addCleanup(mock.stop)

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
            desktop_fixture(base)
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

    def test_complete_palette_and_wallpaper_before_first_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desktop_fixture(root)
            writer = correction.correct(root, HERE)
            config = root / "etc/skel/.config"
            text = (config / "kdeglobals").read_text()
            self.assertIn("LookAndFeelPackage=com.vespera.desktop", text)
            self.assertIn("BackgroundNormal=0,207,207", text)
            self.assertIn("ColorScheme=vespera-claro", text)
            self.assertIn("[Colors:Header][Inactive]", text)
            self.assertIn("name=default", (config / "plasmarc").read_text())
            theme = root / installer.SPLASH / "contents"
            self.assertIn("ColorScheme=vespera-claro", (theme / "defaults").read_text())
            self.assertIn("BackgroundNormal=0,207,207", (theme / "colors").read_text())
            self.assertIn("Image=Vespera", (theme / "defaults").read_text())
            self.assertEqual((root / "usr/share/wallpapers/Vespera/contents/images/1x1.png").read_bytes(), PNG)
            self.assertTrue((theme / "plasmoidsetupscripts/org.kde.plasma.kickoff.js").is_file())
            self.assertTrue(writer.changes)
            self.assertEqual(correction.correct(root, HERE).changes, [])

    def test_correction_preserves_users_and_login_and_reports_missing_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desktop_fixture(root)
            existing = {
                "home/user/.config/kdeglobals": "[General]\nColorScheme=MyColors\n",
                "home/user/.config/plasma-org.kde.plasma.desktop-appletsrc": "personal wallpaper and panels",
                "etc/plasmalogin.conf": "[Autologin]\nUser=someone\n",
                "etc/plasma-setup-done": "",
                "usr/share/wallpapers/Next/contents/images/5120x2880.png": "Fedora original",
            }
            for name, data in existing.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
            correction.correct(root, HERE)
            for name, data in existing.items():
                self.assertEqual((root / name).read_text(), data)
            tmpfiles = (root / "usr/lib/tmpfiles.d/vespera-plasma-setup.conf").read_text()
            self.assertEqual(tmpfiles.count("C /run/plasma-setup/.local/share/wallpapers/Default/"), 4)
            self.assertNotIn("/Next/", tmpfiles)
            self.assertEqual(tmpfiles.count("d /run/plasma-setup/"), 7)
            rules = [line.split() for line in tmpfiles.splitlines() if not line.startswith("#")]
            dirs = {line[1] for line in rules if line[0] == "d"}
            for line in rules:
                self.assertEqual(line[3:5], ["plasma-setup", "plasma-setup"])
                if line[0] == "C":
                    self.assertTrue(line[1].endswith(".jxl"))
                    self.assertEqual(line[-1], "/usr/share/vespera/fondo-setup.jxl")
                    parent = Path(line[1]).parent
                    while str(parent) != "/run/plasma-setup":
                        self.assertIn(str(parent), dirs)
                        parent = parent.parent
            self.assertEqual((root / "usr/share/vespera/fondo-setup.jxl").read_bytes(), self.jxl)
            (root / "usr/share/vespera/logo.png").unlink()
            with patch.object(installer.Writer, "write") as write:
                with self.assertRaises(ValueError):
                    correction.correct(root, HERE)
                write.assert_not_called()

    def test_v2_does_not_reapply_desktop_after_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            (config / "vespera").mkdir(parents=True)
            (config / "vespera/primer-inicio.pendiente").write_text("v2\n")
            data = root / "data"
            data.mkdir()
            (data / "fastfetch.jsonc").write_text("{}")
            with patch.object(first, "run") as run:
                self.assertEqual(first.apply(config, root / "state", data), 0)
                run.assert_not_called()
                (config / "kdeglobals").write_text("personal colors")
                self.assertEqual(first.apply(config, root / "state", data), 0)
                self.assertEqual((config / "kdeglobals").read_text(), "personal colors")
                run.assert_not_called()

class EncoderTests(unittest.TestCase):
    def test_missing_encoder_has_actionable_message(self):
        with patch.object(installer.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "libjxl-utils"):
                installer.setup_wallpaper(Path("image.png"))

    def test_encoder_arguments_and_failure(self):
        data = b"\xff\x0a" + b"synthetic-encoder-output"
        def encode(args, **kwargs):
            self.assertEqual(args[3:], ["-d", "0", "-e", "3", "--num_threads=1"])
            Path(args[2]).write_bytes(data)
            return subprocess.CompletedProcess(args, 0, "", "")
        with patch.object(installer.shutil, "which", return_value="/usr/bin/cjxl"), \
             patch.object(installer.subprocess, "run", side_effect=encode):
            self.assertEqual(installer.setup_wallpaper(Path("image.png")), data)
        with patch.object(installer.shutil, "which", return_value="/usr/bin/cjxl"), \
             patch.object(installer.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "bad PNG")):
            with self.assertRaisesRegex(ValueError, "bad PNG"):
                installer.setup_wallpaper(Path("image.png"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
