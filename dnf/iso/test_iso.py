#!/usr/bin/env python3
"""Comprueba la integración con definiciones reales y recursos sintéticos, sin root."""
import hashlib
import base64
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('prepare', HERE / 'preparar-iso.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
FEDORA = Path(os.environ['FEDORA_KIWI_TEST']).resolve()
DNF = Path(os.environ.get('VESPERA_DNF_TEST', str(HERE.parent))).resolve()


def fingerprint(root):
    return {str(p.relative_to(root)): (os.readlink(p) if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest())
            for p in root.rglob('*') if p.is_symlink() or p.is_file()}


class ISOTests(unittest.TestCase):
    def setUp(self):
        original_module = prepare.module
        def load_module(path):
            result = original_module(path)
            if Path(path).name == 'instalar-apariencia.py':
                result.setup_wallpaper = lambda source: b'\xff\x0a' + b'synthetic-jxl-for-integration-tests'
            return result
        mocked = patch.object(prepare, 'module', side_effect=load_module)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        shutil.copytree(DNF, self.repo / 'dnf', ignore=shutil.ignore_patterns('iso', '__pycache__'))
        appearance = prepare.module(self.repo / 'dnf/instalar-apariencia.py')
        base = self.repo / 'files/system'
        resources = ['usr/share/vespera/fondo.png', 'usr/share/vespera/logo.png',
                     'usr/share/color-schemes/vespera-claro.colors',
                     f'{appearance.PLYMOUTH}/vespera.plymouth', f'{appearance.PLYMOUTH}/vespera.script',
                     f'{appearance.PLYMOUTH}/background.png',
                     f'{appearance.SPLASH}/contents/splash/Splash.qml',
                     f'{appearance.SPLASH}/contents/splash/images/vespera-splash.png',
                     'etc/skel/.config/fastfetch/config.jsonc']
        resources += [f'{appearance.PLYMOUTH}/frame-{n:02}.png' for n in range(1, 12)]
        for relative in resources:
            p = base / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'test-resource\n')
        (base / appearance.SPLASH / 'manifest.json').write_text('{"KPlugin":{"Id":"com.vespera.desktop"}}')
        (base / 'usr/share/vespera/fondo.png').write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
        shutil.copy2(DNF / 'tests/vespera-claro.colors', base / 'usr/share/color-schemes/vespera-claro.colors')
        # Un archivo personal dentro del árbol antiguo NO debe acabar en la ISO.
        leaked = base / 'home/nd2k/.secret'
        leaked.parent.mkdir(parents=True)
        leaked.write_text('not-for-the-iso')
        self.out = self.root / 'result'

    def test_real_fedora_integration_and_originals_unchanged(self):
        before = fingerprint(FEDORA)
        repo_before = fingerprint(self.repo)
        prepare.prepare(FEDORA, self.repo, self.out, 'vespera')
        self.assertEqual(fingerprint(FEDORA), before)
        self.assertEqual(fingerprint(self.repo), repo_before)
        self.assertTrue((self.out / 'repositories/core.xml').is_symlink())
        self.assertEqual((self.out / 'repositories/core.xml').read_bytes(), (FEDORA / 'repositories/core.xml').read_bytes())
        self.assertFalse((self.out / 'root/home').exists())
        self.assertFalse((self.out / 'root/var/lib/vespera/apariencia/respaldo').exists())
        self.assertFalse(list((self.out / 'root').rglob('*.hecho')))
        self.assertTrue((self.out / 'root/etc/skel/.config/vespera/primer-inicio.pendiente').is_file())
        self.assertEqual((self.out / 'root/usr/libexec/vespera-primer-inicio').stat().st_mode & 0o777, 0o755)
        # La paleta v2 incluye los valores reales, no solo su identificador.
        palette = (self.out / 'root/etc/skel/.config/kdeglobals').read_text()
        self.assertIn('ColorScheme=vespera-claro', palette)
        self.assertIn('BackgroundNormal=0,207,207', palette)
        self.assertIn('Image=Vespera', (self.out / 'root/usr/share/plasma/look-and-feel/com.vespera.desktop/contents/defaults').read_text())
        self.assertFalse((self.out / 'root/etc/os-release').exists())
        self.assertTrue((self.out / 'root/usr/share/vespera/fondo-setup.jxl').is_file())
        rules = (self.out / 'root/usr/lib/tmpfiles.d/vespera-plasma-setup.conf').read_text()
        self.assertEqual(rules.count('C /run/plasma-setup/'), 4)
        self.assertEqual(rules.count('d /run/plasma-setup/'), 7)
        self.assertNotIn('/Next/', rules)
        xml = ET.parse(self.out / 'Fedora.kiwi')
        self.assertEqual(xml.findtext('./preferences/release-version'), '45')
        self.assertEqual(xml.findtext('./preferences/bootsplash-theme'), 'vespera')
        self.assertIsNotNone(xml.find("./packages/package[@name='plymouth-theme-spinner']"))
        self.assertIsNone(xml.find("./packages/package[@name='plymouth-theme-bgrt']"))
        kde = ET.parse(self.out / 'components/desktops/kde.xml')
        ignored = {node.get('name') for node in kde.findall('./packages/ignore')}
        self.assertFalse(ignored & {'krusader', 'ktorrent', 'digikam', 'k3b'})
        self.assertIn('initial-setup', ignored)
        for inc in xml.findall('./include'):
            self.assertTrue((self.out / inc.get('from').removeprefix('this://')).is_file())
        live = ET.parse(self.out / 'components/liveinstall.xml')
        self.assertIsNotNone(live.find("./packages/package[@name='anaconda-live']"))
        self.assertEqual(live.find("./preferences[@arch='x86_64']/type").get('flags'), 'dmsquash')
        subprocess.run(['bash', '-n', self.out / 'config.sh'], check=True)
        # Dejar disponible una preparación para validación opcional con KIWI real.
        if os.environ.get('VESPERA_KEEP_TEST'):
            shutil.copytree(self.out, os.environ['VESPERA_KEEP_TEST'], symlinks=True)

    def test_existing_destination_and_wrong_release_are_rejected(self):
        self.out.mkdir()
        sentinel = self.out / 'keep'
        sentinel.write_text('keep')
        with self.assertRaises(ValueError):
            prepare.prepare(FEDORA, self.repo, self.out, 'vespera')
        self.assertEqual(sentinel.read_text(), 'keep')
        wrong = self.root / 'wrong'
        shutil.copytree(FEDORA, wrong, symlinks=True)
        tree = ET.parse(wrong / 'Fedora.kiwi')
        tree.find('./preferences/release-version').text = '46'
        tree.write(wrong / 'Fedora.kiwi')
        with self.assertRaises(ValueError):
            prepare.prepare(wrong, self.repo, self.root / 'new', 'vespera')
        self.assertFalse((self.root / 'new').exists())

    def test_missing_resource_leaves_no_output_and_bgrt_option(self):
        logo = self.repo / 'files/system/usr/share/vespera/logo.png'
        logo.unlink()
        with self.assertRaises(ValueError):
            prepare.prepare(FEDORA, self.repo, self.out, 'bgrt')
        self.assertFalse(self.out.exists())
        logo.write_bytes(b'test-resource')
        prepare.prepare(FEDORA, self.repo, self.out, 'bgrt')
        self.assertIn('Theme=bgrt', (self.out / 'root/etc/plymouth/plymouthd.conf').read_text())
        self.assertEqual(ET.parse(self.out / 'Fedora.kiwi').findtext('./preferences/bootsplash-theme'), 'bgrt')

    def test_repair_old_definition_backs_up_and_is_idempotent(self):
        prepare.prepare(FEDORA, self.repo, self.out, 'vespera')
        main = self.out / 'Fedora.kiwi'
        main.write_text(main.read_text().replace('plymouth-theme-spinner', 'plymouth-theme-bgrt'))
        kde = self.out / 'components/desktops/kde.xml'
        shutil.copy2(FEDORA / 'components/desktops/kde.xml', kde)
        before_main, before_kde = main.read_bytes(), kde.read_bytes()
        root_before = fingerprint(self.out / 'root')
        fix = prepare.module(HERE / 'corregir-paquetes.py')
        backup = fix.repair(self.out)
        self.assertEqual((backup / 'Fedora.kiwi').read_bytes(), before_main)
        self.assertEqual((backup / 'components/desktops/kde.xml').read_bytes(), before_kde)
        self.assertEqual(fingerprint(self.out / 'root'), root_before)
        self.assertIsNone(fix.repair(self.out))
        with self.assertRaises((ValueError, OSError)):
            fix.repair(FEDORA)

if __name__ == '__main__':
    unittest.main(verbosity=2)
