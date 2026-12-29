"""Puts a finished bike in the mods folder, or takes it out, with the game closed and without touching the other bikes.

  python tools/install.py harley-davidson-heritage X:/VODKA/mods
  python tools/install.py street-glide X:/VODKA/mods --uninstall

Everything that changes is backed up first, next to the mods folder. If anything fails, it all goes back to how it was.
"""
import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gta  # noqa: E402

GAMES = 'vodka.exe', 'game_scarlett_master.exe'
SCRIPT = 'main.lua', 'manifest.ini'


class Problem(Exception):
    """Something the person can fix. Nothing was changed."""


def running():
    r = subprocess.run(['tasklist', '/fo', 'csv', '/nh'], capture_output=True, text=True, errors='replace', check=True).stdout.lower()
    return [n for n in GAMES if '"%s"' % n in r]


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def digest(folder, skip=()):
    """{file: hash} of a folder, except what is inside the first-level names in skip."""
    return {f.relative_to(folder).as_posix(): sha(f) for f in sorted(folder.rglob('*')) if f.is_file() and f.relative_to(folder).parts[0] not in skip}


class Install:
    """One bike and one mods folder."""

    def __init__(self, mod, mods, shelf):
        self.source, self.mods, self.shelf = gta.ROOT / 'mods' / mod, Path(mods), shelf
        self.bike = json.loads((self.source / 'bike.json').read_text('utf8'))
        self.name, self.title = self.bike['name'], self.bike['title']
        built = gta.LOCAL / 'bikes' / self.name
        self.pack, self.loose = built / (self.name + '.bikepack'), sorted((built / 'swap').glob('*.zft'))
        self.loader, self.new = self.mods / 'carloader', self.mods / 'carloader' / 'new'
        self.script = self.mods / 'scripts' / mod
        # what this tool wrote last time, and the files of other mods that ours replaced
        self.memory = gta.LOCAL / 'installed' / self.name

    def ready(self):
        if self.mods.name.lower() != 'mods' or not self.mods.is_dir():
            raise Problem('%s is not a mods folder. Pick the "mods" folder beside vodka.exe.' % self.mods)
        if not (self.mods / 'carloader.dll').is_file():
            raise Problem('carloader.dll is not in %s. It comes with Czft (https://github.com/Lqpv/Czft), and its author does not let it be included here. Copy it there.' % self.mods)
        if r := running():
            raise Problem('The game is open (%s). Close it and run this again.' % ', '.join(r))

    def written(self):
        f = self.memory / 'files.json'
        return json.loads(f.read_text('utf8')) if f.is_file() else {}

    def touched(self, loose):
        """Every file or folder that may change, relative to the mods folder."""
        tables = {f.name for f in self.new.glob('*.zmt')} | {'merged.zmt', 'vehiclehandling.zmt', 'vehiclelist.zmt', 'vehicles_motorbikes.zmt'}
        return [*('carloader/new/' + t for t in sorted(tables)), 'carloader/new/' + self.name, 'carloader/menu.txt',
                self.script.relative_to(self.mods).as_posix(), *('carloader/' + n for n in loose)]

    def back_up(self, folder, paths):
        folder.mkdir(parents=True)
        for p in paths:
            a, b = self.mods / p, folder / p
            if a.exists():
                b.parent.mkdir(parents=True, exist_ok=True)
                (shutil.copytree if a.is_dir() else shutil.copy2)(a, b)

    def restore(self, folder, paths):
        for p in paths:
            a, b = self.mods / p, folder / p
            shutil.rmtree(a) if a.is_dir() else a.unlink(missing_ok=True)
            if b.exists():
                a.parent.mkdir(parents=True, exist_ok=True)
                (shutil.copytree if b.is_dir() else shutil.copy2)(b, a)

    def guarded(self, backup, loose, work):
        """Runs work() with a backup, checks that the other bikes stayed the same, and undoes everything if it fails."""
        if backup.exists():
            raise Problem('The backup folder %s already exists. Pick another name.' % backup)
        others = lambda: digest(self.new, {f.name for f in self.new.glob('*.zmt')} | {self.name}) if self.new.is_dir() else {}
        paths, before = self.touched(loose), others()
        self.back_up(backup, paths)
        try:
            work()
            if others() != before:
                raise RuntimeError('another bike changed')
        except BaseException:
            self.restore(backup, paths)
            print('It failed, and everything was put back as it was.')
            raise

    def install(self, backup):
        self.ready()
        if not self.pack.is_file():
            raise Problem('%s has not been built yet.' % self.title)

        def work():
            ours = {**self.written(), **{f.name: sha(f) for f in self.loose}}
            result = self.shelf.add(self.pack, self.mods, None)
            with zipfile.ZipFile(self.pack) as z:
                for f in z.namelist():
                    if f.startswith('bike/') and (self.new / self.name / f[5:]).read_bytes() != z.read(f):
                        raise RuntimeError('%s was written differently from the pack' % f)
            originals = self.memory / 'originals'
            for f in self.loose:
                there = self.loader / f.name
                if there.is_file() and sha(there) != ours[f.name] and sha(there) != self.written().get(f.name):
                    originals.mkdir(parents=True, exist_ok=True)       # a file from another mod: uninstalling brings it back
                    shutil.copy2(there, originals / f.name)
                shutil.copy2(f, there)
            if not (self.loader / 'menu.txt').exists():
                (self.loader / 'menu.txt').write_text('off')            # turns off the loader's own on-screen list
            self.script.mkdir(parents=True, exist_ok=True)
            for f in SCRIPT:
                shutil.copy2(self.source / 'name' / f, self.script / f)
            self.memory.mkdir(parents=True, exist_ok=True)
            (self.memory / 'files.json').write_text(json.dumps({f.name: sha(f) for f in self.loose}, indent=1), 'utf8')
            print('Installed: %s. Spawn name: %s. Bikes in the folder: %s' % (self.title, self.name, ', '.join(result['all'])))
        self.guarded(backup, [f.name for f in self.loose], work)
        print('Backup of what was there before: %s' % backup)

    def uninstall(self, backup):
        self.ready()
        if not (self.new / self.name).is_dir():
            raise Problem('%s is not installed in %s.' % (self.title, self.mods))
        # without a memory of the installation, only files equal to the ones built here count as ours
        ours = {**{f.name: sha(f) for f in self.loose}, **self.written()}

        def work():
            left = self.shelf.remove(self.name, self.mods)
            for n, h in ours.items():
                f, original = self.loader / n, self.memory / 'originals' / n
                if not f.is_file():
                    continue
                if sha(f) != h:
                    print('Kept, because another mod changed it: %s' % f)
                    continue
                f.unlink()
                if original.is_file():
                    shutil.copy2(original, f)
            for f in SCRIPT:
                (self.script / f).unlink(missing_ok=True)
            if self.script.is_dir() and not any(self.script.iterdir()):
                self.script.rmdir()
            print('Removed: %s. Bikes left in the folder: %s' % (self.title, ', '.join(left) or 'none'))
        self.guarded(backup, list(ours), work)
        shutil.rmtree(self.memory, ignore_errors=True)
        print('Backup of what was there before: %s' % backup)


def default_backup(mods, mod):
    return Path(mods).parent / ('_backup_%s_%s' % (mod, datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')))


def open_shelf(c):
    sys.path.insert(0, str(c['installer']))
    from shelf import Shelf
    return Shelf(dict(game=str(c['game']), vicerpf=str(c['vicerpf'])), gta.LOCAL / 'cache')


def main():
    sys.stdout.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mod', choices=['harley-davidson-heritage', 'street-glide'])
    ap.add_argument('mods', type=Path, help='the mods folder beside vodka.exe')
    ap.add_argument('--uninstall', action='store_true')
    ap.add_argument('--backup', type=Path, help='a folder that does not exist yet')
    a = ap.parse_args()
    try:
        job = Install(a.mod, a.mods, open_shelf(gta.config()))
        (job.uninstall if a.uninstall else job.install)(a.backup or default_backup(a.mods, a.mod))
    except Problem as x:
        sys.exit('%s\nNothing was changed.' % x)


if __name__ == '__main__':
    main()
