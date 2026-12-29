"""Packs a bike for download: unzip, double-click install.bat, and nothing else has to be installed.

  python tools/package.py heritage 0.2.0 X:/path/vicerpf

Writes local/dist/<bike>-<version>.zip with the bike's part of this repository, vicerpf (from its folder in the ViceHook zip) and the
Python that is running this, cut down to what is used, with numpy. No game file goes in: the bike is built on each person's PC.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / 'local' / 'dist'
# only bikes made of nothing but the game's own parts and ours
BIKES = {'heritage': 'harley-davidson-heritage'}
VICERPF = 'vicerpf.exe', 'vicerpf_mods.dll', 'LICENSE', 'README.md', 'THIRD_PARTY_NOTICES.md'
LEFT_OUT = {'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'venv', 'pydoc_data', 'lib2to3', 'site-packages', '__pycache__'}
FORBIDDEN = '.rpf', '.zft', '.zmt', '.glb', '.yft', '.ytd', '.bikepack', '.npz', '.wav', '.asi'
README = """%(title)s for GTA VI, story mode only, version %(version)s

1. Close the game.
2. Double-click install.bat and choose 1.
3. When it asks, type y.
4. In the game, spawn the vehicle "%(name)s" from your mod menu.

You need the game running in VODKA and carloader.dll 0.3.0 in its mods folder (it comes with Czft: https://github.com/Lqpv/Czft).
Nothing else has to be installed.

The bike is built on your PC from your own copy of the game, which takes about a minute.
To uninstall, run install.bat again and choose 2. Keep this folder for that.

Help: https://github.com/androzo/buka-mod-library/blob/main/docs/INSTALL.md
Source code: https://github.com/androzo/buka-mod-library (GNU GPL v3, in LICENSE)
"""


def tree(source, target, skip=LEFT_OUT):
    shutil.copytree(source, target, ignore=lambda d, names: [n for n in names if n in skip or n.endswith('.pyc')])


def runtime(target):
    """The Python that is running, without what the installer does not use."""
    base = Path(sys.base_prefix)
    target.mkdir()
    for f in [base / 'python.exe', *base.glob('python3*.dll'), *base.glob('vcruntime*.dll')]:
        shutil.copy2(f, target / f.name)
    shutil.copy2(next(f for f in (base / 'LICENSE.txt', base / 'LICENSE') if f.is_file()), target / 'LICENSE.txt')
    tree(base / 'Lib', target / 'Lib')
    (target / 'DLLs').mkdir()
    for f in (base / 'DLLs').iterdir():
        if f.suffix in ('.pyd', '.dll') and not f.name.startswith(('_test', '_ctypes_test', '_tkinter', 'tcl', 'tk')):
            shutil.copy2(f, target / 'DLLs' / f.name)
    sys.path.append(str(ROOT / 'local' / 'pylib'))
    import numpy
    folder, packages = Path(numpy.__file__).parent, target / 'Lib' / 'site-packages'
    packages.mkdir()
    # numpy imports some of its own "tests" helpers only when testing
    tree(folder, packages / 'numpy', {'tests', '__pycache__'})
    for f in folder.parent.glob('numpy*'):
        if f.name.endswith(('.libs', '.dist-info')):
            tree(f, packages / f.name, {'__pycache__'})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bike', choices=list(BIKES))
    ap.add_argument('version')
    ap.add_argument('vicerpf', type=Path, help='the vicerpf folder of the ViceHook zip')
    a = ap.parse_args()
    mod = BIKES[a.bike]
    bike = json.loads((ROOT / 'mods' / mod / 'bike.json').read_text('utf8'))
    name = '%s-%s' % (mod, a.version)
    top = DIST / name
    shutil.rmtree(top, ignore_errors=True)
    top.mkdir(parents=True)
    # only what Git knows: nothing from local/ can slip in
    wanted = ['install.bat', 'LICENSE', 'tools', 'third_party', 'mods/' + mod, *('parts/' + p for p in [bike['body'], *bike['swap']])]
    files = subprocess.run(['git', 'ls-files', '--', *wanted], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    for f in files:
        (top / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, top / f)
    (top / 'README.txt').write_text(README % dict(title=bike['title'], name=bike['name'], version=a.version), 'utf8', newline='\r\n')
    (top / 'vicerpf').mkdir()
    for f in VICERPF:
        shutil.copy2(a.vicerpf / f, top / 'vicerpf' / f)
    runtime(top / 'runtime')
    if bad := [f for f in top.rglob('*') if f.name.lower().endswith(FORBIDDEN)]:
        sys.exit('these must not be in a download: %s' % ', '.join(map(str, bad)))
    out = DIST / (name + '.zip')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(top.rglob('*')):
            if f.is_file():
                z.write(f, Path(name) / f.relative_to(top))
    print('%s  %s (%.0f MB)' % (hashlib.sha256(out.read_bytes()).hexdigest(), out, out.stat().st_size / 1e6))


if __name__ == '__main__':
    main()
