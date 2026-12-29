"""Tests that need neither the game nor any downloaded model: python -m unittest discover tests"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'mods' / 'street-glide')]
import gta  # noqa: E402
import install  # noqa: E402
import mesh  # noqa: E402
import numpy as np  # noqa: E402
import package  # noqa: E402
import setup  # noqa: E402

GAME_FILES = '.rpf', '.zft', '.zdd', '.zdr', '.ztd', '.ttpf', '.zmt', '.awc', '.glb', '.yft', '.ytd', '.bikepack', '.dll', '.exe', '.npz'


class FakeShelf:
    """Stands in for the Bike Installer: writes the bike's folder and the shared tables."""
    fail = False

    def add(self, pack, mods, _):
        new = Path(mods) / 'carloader' / 'new'
        with zipfile.ZipFile(pack) as z:
            name = json.loads(z.read('pack.json'))['name']
            (new / name).mkdir(parents=True, exist_ok=True)
            for f in z.namelist():
                if f.startswith('bike/'):
                    (new / name / f[5:]).write_bytes(z.read(f))
        (new / 'merged.zmt').write_bytes(b'with ' + name.encode())
        if self.fail:
            raise OSError('disk full')
        return dict(all=[d.name for d in new.iterdir() if d.is_dir()])

    def remove(self, name, mods):
        new = Path(mods) / 'carloader' / 'new'
        for f in (new / name).iterdir():
            f.unlink()
        (new / name).rmdir()
        (new / 'merged.zmt').write_bytes(b'original')
        return [d.name for d in new.iterdir() if d.is_dir()]


class InstallTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.top = Path(t.name)
        self.mods = self.top / 'vodka' / 'mods'
        other = self.mods / 'carloader' / 'new' / 'otherbike'
        other.mkdir(parents=True)
        (other / 'a.zft').write_bytes(b'other')
        (self.mods / 'carloader' / 'new' / 'merged.zmt').write_bytes(b'original')
        (self.mods / 'carloader.dll').write_bytes(b'loader')
        (self.mods / 'carloader' / 'two.zft').write_bytes(b'from another mod')
        built = self.top / 'local' / 'bikes' / 'heritage'
        (built / 'swap').mkdir(parents=True)
        for n in ('one', 'two'):
            (built / 'swap' / (n + '.zft')).write_bytes(b'ours ' + n.encode())
        with zipfile.ZipFile(built / 'heritage.bikepack', 'w') as z:
            z.writestr('pack.json', '{"name": "heritage"}')
            z.writestr('bike/heritage.zft', b'model')
        for p in (mock.patch.object(gta, 'LOCAL', self.top / 'local'), mock.patch.object(install, 'running', lambda: self.running), mock.patch('builtins.print')):
            p.start()
            self.addCleanup(p.stop)
        self.running, self.shelf, self.n = [], FakeShelf(), 0

    def job(self):
        return install.Install('harley-davidson-heritage', self.mods, self.shelf)

    def backup(self):
        self.n += 1
        return self.top / ('backup%d' % self.n)

    def test_install_and_uninstall_leave_everything_as_it_was(self):
        before = install.digest(self.mods)
        self.job().install(self.backup())
        now = install.digest(self.mods)
        self.assertIn('scripts/harley-davidson-heritage/main.lua', now)
        self.assertEqual((self.mods / 'carloader' / 'two.zft').read_bytes(), b'ours two')
        self.job().install(self.backup())           # a second time over the first
        self.assertEqual(install.digest(self.mods), now)
        self.job().uninstall(self.backup())
        after = install.digest(self.mods)
        self.assertEqual(after.pop('carloader/menu.txt'), install.hashlib.sha256(b'off').hexdigest())
        self.assertEqual(after, before)

    def test_failure_puts_everything_back(self):
        before, self.shelf.fail = install.digest(self.mods), True
        with self.assertRaises(OSError):
            self.job().install(self.backup())
        self.assertEqual(install.digest(self.mods), before)

    def test_uninstall_keeps_a_file_changed_by_another_mod(self):
        self.job().install(self.backup())
        (self.mods / 'carloader' / 'one.zft').write_bytes(b'someone else')
        self.job().uninstall(self.backup())
        self.assertEqual((self.mods / 'carloader' / 'one.zft').read_bytes(), b'someone else')

    def test_refuses_with_the_game_open_or_without_the_loader(self):
        before, self.running = install.digest(self.mods), ['vodka.exe']
        with self.assertRaises(install.Problem):
            self.job().install(self.backup())
        self.running = []
        self.assertEqual(install.digest(self.mods), before)
        (self.mods / 'carloader.dll').unlink()
        with self.assertRaises(install.Problem):
            self.job().install(self.backup())


class SetupTest(unittest.TestCase):
    def test_finds_the_game_and_the_mods_folder(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(setup, 'drives', lambda: [Path(t)]), mock.patch.dict('os.environ', LOCALAPPDATA=t + '/none'):
            self.assertEqual((setup.look_for('game'), setup.look_for('mods')), ([], []))
            game, vodka = Path(t, 'Games', 'GTA VI', 'game'), Path(t, 'Vodka')
            game.mkdir(parents=True)
            (vodka / 'mods').mkdir(parents=True)
            for f in (game / 'data.rpf', vodka / 'vodka.exe'):
                f.write_bytes(b'')
            self.assertEqual(setup.look_for('game'), [])       # another game's data.rpf
            for n in ('packs.rpf', 'levels.rpf'):
                (game / n).write_bytes(b'')
            self.assertEqual(setup.look_for('game'), [game.as_posix()])
            self.assertEqual(setup.look_for('mods'), [(vodka / 'mods').as_posix()])

    def test_download_does_not_depend_on_other_peoples_bikes(self):
        self.assertNotIn('street-glide', package.BIKES)


class MeshTest(unittest.TestCase):
    def test_smooth_goes_from_0_to_1(self):
        x = mesh.smooth(np.linspace(-1, 2, 50), 0, 1)
        self.assertEqual((x[0], x[-1]), (0, 1))
        self.assertTrue((np.diff(x) >= 0).all())

    def test_sweep_along_the_same_line_changes_nothing(self):
        line = np.array([[0, 0, z] for z in np.linspace(0, 1, 6)])
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        tube = np.array([[.02 * np.cos(t), .02 * np.sin(t), z] for z in np.linspace(0, 1, 9) for t in a])
        self.assertLess(np.abs(mesh.sweep(tube, line, line) - tube).max(), 1e-9)


class RepositoryTest(unittest.TestCase):
    def test_json_files_and_references(self):
        for f in ROOT.glob('parts/*/part.json'):
            p = json.loads(f.read_text('utf8'))
            self.assertEqual(p['name'], f.parent.name)
            self.assertEqual(set(p['levels']), {'near', 'mid', 'far'})
            self.assertTrue((f.parent / 'remodel.py').is_file())
        bike = json.loads((ROOT / 'mods/harley-davidson-heritage/bike.json').read_text('utf8'))
        for part in [bike['body'], *bike['swap']]:
            self.assertTrue((ROOT / 'parts' / part / 'part.json').is_file(), part)

    def test_every_recipe_loads(self):
        for f in ROOT.glob('parts/*/remodel.py'):
            self.assertTrue(callable(gta.load_recipe(f.parent.name)), f)

    def test_links_in_the_documents(self):
        for f in [ROOT / 'README.md', *ROOT.glob('docs/*.md'), *ROOT.glob('mods/*/MOD.md')]:
            for link in re.findall(r'\]\(([^)#]+)\)|src="([^"]+)"', f.read_text('utf8')):
                link = link[0] or link[1]
                if not re.match(r'\w+:|.*/releases$', link):
                    self.assertTrue((f.parent / link).exists(), '%s -> %s' % (f.name, link))

    def test_no_game_file_or_private_path_is_tracked(self):
        r = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            self.skipTest('not a git checkout')
        for n in r.stdout.splitlines():
            f = ROOT / n
            self.assertFalse(n.lower().endswith(GAME_FILES), n)
            if f.is_file() and f.suffix != '.webp':
                self.assertIsNone(re.search(r'[A-Za-z]:[/\\]Users[/\\]\w', f.read_text('utf8')), n)


if __name__ == '__main__':
    unittest.main()
