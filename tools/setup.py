"""Builds a bike from your own copy of the game and installs it. This is what install.bat runs.

  install.bat                          asks everything
  install.bat heritage                 builds and installs the Harley Davidson Heritage
  install.bat street-glide             builds and installs the Harley Street Glide
  install.bat heritage --build-only    builds it and leaves the mods folder alone
  install.bat heritage --uninstall     takes it out again

The answers are kept in local/config.json, so they are only asked once.
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gta  # noqa: E402
import install  # noqa: E402

# the download of a bike has only that bike
BIKES = {k: v for k, v in {'heritage': 'harley-davidson-heritage', 'street-glide': 'street-glide'}.items() if (gta.ROOT / 'mods' / v).is_dir()}
CONFIG = gta.LOCAL / 'config.json'
BUNDLED = gta.ROOT / 'vicerpf' / 'vicerpf.exe'      # comes with the download (tools/package.py)
# setting: (question, what must exist inside it, or None for a file)
QUESTIONS = {
    'game': ('Game folder (the one with data.rpf in it)', 'data.rpf'),
    'vicerpf': ('vicerpf.exe', None),
    'mods': ('Mods folder (the "mods" folder beside vodka.exe)', ''),
    'vcpd_template': ('vcpdbike.bikepack, from the VCPD Cruiser download', None),
}


def valid(key, value):
    inside, p = QUESTIONS[key][1], Path(value)
    if inside is None:
        return p.is_file()
    return p.is_dir() and (p / inside).exists() and (key != 'mods' or p.name.lower() == 'mods')


def drives():
    kernel = ctypes.windll.kernel32
    return [Path('%s:/' % x) for i, x in enumerate(string.ascii_uppercase) if kernel.GetLogicalDrives() >> i & 1 and kernel.GetDriveTypeW('%s:\\' % x) in (2, 3)]


def look_for(key):
    """The places where the game or the mods folder usually is. Looks at two levels of folders, not at the whole disk."""
    found = []
    try:
        if key == 'game':
            # the three together are only in a GTA VI folder
            found = [f.parent for d in drives() for p in ('*/data.rpf', '*/*/data.rpf', '*/*/*/data.rpf') for f in d.glob(p)
                     if (f.parent / 'packs.rpf').is_file() and (f.parent / 'levels.rpf').is_file()]
        elif key == 'mods':
            home = os.environ.get('LOCALAPPDATA')
            found = [f.parent / 'mods' for d in drives() for p in ('vodka.exe', '*/vodka.exe', '*/*/vodka.exe') for f in d.glob(p)]
            found += [Path(home) / 'VODKA' / 'mods'] if home else []
            found = [f for f in found if (f / 'carloader.dll').is_file()] or found
    except OSError:
        pass
    return [p for p in dict.fromkeys(f.as_posix() for f in found) if valid(key, p)]


def settings(keys):
    """The paths of this PC: from local/config.json, found by itself, or asked. Saved for the next time."""
    c = json.loads(CONFIG.read_text('utf8')) if CONFIG.is_file() else {}
    if BUNDLED.is_file():
        c['vicerpf'] = BUNDLED.as_posix()
    for k in keys:
        if not valid(k, c.get(k) or '?') and len(found := look_for(k)) == 1:
            c[k] = found[0]
        if valid(k, c.get(k) or '?') and k != 'vicerpf':
            print('%s: %s' % (QUESTIONS[k][0], c[k]))
        while not valid(k, c.get(k) or '?'):
            if c.get(k):
                print('Not found: %s' % c[k])
            c[k] = Path(input('%s\n> ' % QUESTIONS[k][0]).strip().strip('"')).as_posix()
    c.setdefault('names', 'local/names.txt')
    CONFIG.parent.mkdir(exist_ok=True)
    CONFIG.write_text(json.dumps(c, indent=2, ensure_ascii=False) + '\n', 'utf8')
    return c


def step(title, *command):
    print('\n== %s' % title, flush=True)
    t = time.time()
    if subprocess.run([str(x) for x in command], cwd=gta.ROOT, stdin=subprocess.DEVNULL).returncode:
        sys.exit('\nThis step failed: %s. Nothing was installed.' % title)
    print('   done in %.0f s' % (time.time() - t))


def script(title, *command):
    step(title, sys.executable, *command)


def names(c):
    """The names of the files the bikes use, for vicerpf to find them. The full list, for searching the game, is only for remodeling."""
    f = gta.ROOT / c['names']
    if f.is_file():
        return
    entries = {e for p in gta.ROOT.glob('parts/*/part.json') for e in json.loads(p.read_text('utf8'))['levels'].values()}
    for p in gta.ROOT.glob('parts/*/part.json'):
        r = gta.load_recipe(p.parent.name, '__dict__')
        if 'make_mesh' in r:
            entries |= {'%s/%s%s.zft' % (e.rsplit('/', 1)[0], r['MODELS'], end) for e in gta.sheet(p.parent.name)['levels'].values() for end in r['FILES']}
    words = set()
    for e in entries:
        for x in e.split('/'):
            words |= {x, x.rsplit('.', 1)[0]}
        words |= {e, e.rsplit('.', 1)[0], *re.split(r'(?<=\.rpf)/', e)}
    f.write_text('\n'.join(sorted(words)) + '\n', 'utf8')


def heritage():
    mod = gta.ROOT / 'mods' / BIKES['heritage']
    bike, c = json.loads((mod / 'bike.json').read_text('utf8')), gta.config()
    print('\n== Taking the original parts out of your game', flush=True)
    for part in [bike['body'], *bike['swap']]:
        for entry in gta.sheet(part)['levels'].values():
            f = gta.original(part, entry)
            if not f.is_file() or not f.with_suffix('').is_file():
                ok, message = gta.pull(c, part, entry)
                if not ok:
                    sys.exit('Could not extract %s: %s' % (entry, message))
        print('   ' + part, flush=True)
    for part in [bike['body'], *bike['swap']]:
        script('Remodeling ' + part, 'tools/gta.py', 'remodel', part)
    script('Building the bike', mod / 'build.py')
    script('Checking the bike', mod / 'check.py')


def blender():
    found = shutil.which('blender') or next(iter(sorted(Path(os.environ.get('ProgramFiles', 'C:/Program Files')).glob('Blender Foundation/*/blender.exe'), reverse=True)), None)
    return found or sys.exit('Blender was not found. Install it from https://www.blender.org/download/ and run this again.')


def street_glide():
    mod, out, source = gta.ROOT / 'mods' / 'street-glide', gta.LOCAL / 'bikes' / 'stglide', gta.LOCAL / 'sources' / 'street-glide'
    if not list(source.glob('*_hi.yft')) or not list(source.glob('*.ytd')):
        source.mkdir(parents=True, exist_ok=True)
        sys.exit('Copy the _hi.yft and .ytd files of the GTA V "Street Glide Special 2018" mod to\n  %s\nand run this again. mods/street-glide/MOD.md says where they come from.' % source)
    b = blender()
    script('Reading the GTA V model', mod / 'prepare.py')
    step('Making the far versions in Blender', b, '--background', '--factory-startup', '--python-exit-code', '1', '--python', mod / 'reduce.py', '--', out / 'pieces.npz', out / 'levels.npz', '75000', '22000', '9000')
    script('Smoothing the bodywork', mod / 'smooth.py')
    script('Building the bike', mod / 'build.py')
    script('Checking the bike', mod / 'check.py')


def choose():
    titles = {'heritage': 'the Harley Davidson Heritage', 'street-glide': 'the Harley Street Glide'}
    options = [(k, u) for u in (False, True) for k in BIKES]
    for i, (k, u) in enumerate(options, 1):
        print('%d  %s %s' % (i, 'Uninstall' if u else 'Install', titles[k]))
    numbers = [str(i) for i in range(1, len(options) + 1)]
    while (x := input('> ').strip()) not in numbers:
        print('Type a number from 1 to %d.' % len(options))
    return options[int(x) - 1]


def main():
    sys.stdout.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser(prog='install.bat', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bike', nargs='?', choices=list(BIKES))
    ap.add_argument('--build-only', action='store_true')
    ap.add_argument('--uninstall', action='store_true')
    a = ap.parse_args()
    if not a.bike:
        a.bike, a.uninstall = choose()
    keys = ['game', 'vicerpf'] + ['mods'] * (not a.build_only) + ['vcpd_template'] * (a.bike == 'street-glide' and not a.uninstall)
    c = settings(keys)
    job = None if a.build_only else install.Install(BIKES[a.bike], c['mods'], None)
    try:
        if job:
            job.ready()                 # before the long part, so that a missing file is noticed right away
        if not a.uninstall:
            names(c)
            heritage() if a.bike == 'heritage' else street_glide()
        if not job:
            return print('\nThe bike is in %s' % (gta.LOCAL / 'bikes'))
        if a.bike == 'heritage' and not a.uninstall:
            print("\nNote: the new handlebar, backrest and saddlebags replace game parts, so the game's own Sovereign gets them too.")
        if input('\n%s %s in %s? (y/n) ' % ('Uninstall' if a.uninstall else 'Install', job.title, c['mods'])).strip().lower() not in ('y', 'yes'):
            return print('Nothing was changed in the mods folder.')
        job = install.Install(BIKES[a.bike], c['mods'], install.open_shelf(gta.config()))
        (job.uninstall if a.uninstall else job.install)(install.default_backup(c['mods'], BIKES[a.bike]))
    except install.Problem as x:
        sys.exit('%s\nNothing was changed.' % x)
    if not a.uninstall:
        print('\nStart VODKA, load story mode and spawn the vehicle "%s" from your mod menu.' % job.name)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit('\nStopped.')
