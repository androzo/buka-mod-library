"""Remodels parts that already exist in GTA VI.

  python tools/gta.py search "sovereign*"        finds parts in the game
  python tools/gta.py extract <entry> <part>     takes the part out of the game and creates parts/<part>/
  python tools/gta.py measure <part>             dimensions, materials and bones
  python tools/gta.py remodel <part>             applies parts/<part>/remodel.py
  python tools/gta.py preview <part>             3D page with before and after
  python tools/gta.py check <part>               checks that the part can go back into the game

Nothing here writes to the game folder or to the mods folder.
"""
import argparse
import base64
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / 'local'
sys.path.insert(0, str(Path(__file__).resolve().parent))
if importlib.util.find_spec('numpy') is None:
    sys.path.append(str(LOCAL / 'pylib'))
try:
    import numpy as np
except ImportError:
    sys.exit('numpy is missing: python -m pip install -r requirements.txt')
from mesh import Model  # noqa: E402
from zones import zones  # noqa: E402

LEVELS = {'_hi': 'near', '_mid': 'mid', '': 'far'}


def config():
    f = LOCAL / 'config.json'
    if not f.is_file():
        sys.exit('Copy config.example.json to local/config.json and fill in the paths of this PC.')
    c = json.loads(f.read_text('utf8'))
    c['game'] = Path(c['game'])
    c['names'] = ROOT / c.get('names', 'local/names.txt')
    c['installer'] = str(ROOT / c.get('installer', 'third_party/bike-installer'))
    for k in ('game', 'vicerpf'):
        if not Path(c[k]).exists():
            sys.exit('local/config.json: %s not found' % c[k])
    return c


def vicerpf(c, *args):
    names = ['--names', str(c['names'])] if c['names'].is_file() else []
    r = subprocess.run([str(c['vicerpf']), *names, *map(str, args)], capture_output=True)
    return r.returncode, r.stdout.decode('utf8', 'replace').strip(), r.stderr.decode('utf8', 'replace').strip()


def folder(part):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', part):
        sys.exit('A part name uses only lowercase letters, digits and hyphens.')
    return ROOT / 'parts' / part


def sheet(part):
    f = folder(part) / 'part.json'
    if not f.is_file():
        sys.exit('Part %s does not exist yet. Use "extract" first.' % part)
    return json.loads(f.read_text('utf8'))


def original(part, entry):
    return LOCAL / 'extracted' / part / (entry + '.glb')


def remodeled(part, entry):
    return LOCAL / 'mods' / part / (entry + '.glb')


def zone_swaps(part):
    """{game code: new code}: the zones the part moves to another finish."""
    return {int(a): b for a, b in sheet(part).get('zones', {}).items()}


def load_all(part, where_):
    r = {}
    for level, entry in sheet(part)['levels'].items():
        f = where_(part, entry)
        if not f.is_file():
            sys.exit('%s is missing. Use "%s" first.' % (f, 'extract' if where_ is original else 'remodel'))
        r[level] = Model.load(f)
    return r


def cmd_search(a):
    c = config()
    status, out, err = vicerpf(c, 'find', c['game'], a.pattern)
    if status:
        sys.exit(err or out)
    print(out or 'Nothing found. Without the name list (local/names.txt), parts only show up by their code.')


def pull(c, part, entry):
    destination = original(part, entry)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # without the name in the list, vicerpf names the file after the entry's code; so the result is looked up and renamed
    with tempfile.TemporaryDirectory(dir=LOCAL) as t:
        status, out, err = vicerpf(c, 'convert', (c['game'] / entry).as_posix(), '-o', t)
        glb = list(Path(t).rglob('*.glb'))
        if len(glb) != 1:
            return False, err or out
        glb[0].replace(destination)
    r = subprocess.run([str(c['vicerpf']), 'cat', (c['game'] / entry).as_posix()], capture_output=True)
    if r.returncode or not r.stdout:
        return False, r.stderr.decode('utf8', 'replace')
    destination.with_suffix('').write_bytes(r.stdout)
    return True, out


def cmd_extract(a):
    c = config()
    entry = a.entry.replace('\\', '/')
    m = re.fullmatch(r'(.+?)(_hi|_mid)?(\.z[a-z]+)', entry)
    if not m:
        sys.exit('The entry must be a model, such as levels.rpf/.../name_hi.zft')
    base, _, ext = m.groups()
    f = folder(a.part) / 'part.json'
    levels = {}
    for suffix, level in LEVELS.items():
        e = base + suffix + ext
        ok, msg = pull(c, a.part, e)
        if ok:
            levels[level] = e
            print('%-6s %s' % (level, e))
        elif e == entry:
            sys.exit('Could not extract %s: %s' % (e, msg))
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.is_file():
        print('part.json already existed and was left as it was.')
    else:
        f.write_text(json.dumps({'name': a.part, 'description': '', 'levels': levels}, ensure_ascii=False, indent=2) + '\n', 'utf8')
    py = f.parent / 'remodel.py'
    if not py.is_file():
        py.write_text('"""What this part changes in the game model."""\nfrom mesh import smooth\n\n\n'
                      'def remodel(model, level):\n    model.deform(lambda p: p)\n', 'utf8')
    print('Part created in parts/%s. Edit its remodel.py.' % a.part)


def cmd_measure(a):
    for level, m in load_all(a.part, original).items():
        lo, hi = m.bounds
        print('%s: %d vertices, %d triangles, bounds %s to %s' % (
            level, sum(len(p.points) for p in m.pieces), sum(len(p.triangles) for p in m.pieces), lo.round(3).tolist(), hi.round(3).tolist()))
        for p in m.pieces:
            q = p.points
            print('   material %-2d %6d vertices  %s to %s' % (p.material, len(q), q.min(0).round(3).tolist(), q.max(0).round(3).tolist()))
        if level == 'near' or len(sheet(a.part)['levels']) == 1:
            for n, w in m.bones().items():
                print('   bone %-28s %s' % (n, w.round(3).tolist()))


def load_recipe(part, attribute='remodel'):
    f = folder(part) / 'remodel.py'
    s = importlib.util.spec_from_file_location('remodel_' + part.replace('-', '_'), f)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return getattr(mod, attribute)


def cmd_remodel(a):
    change = load_recipe(a.part)
    levels = sheet(a.part)['levels']
    for level, m in load_all(a.part, original).items():
        before = [p.points for p in m.pieces]
        change(m, level)
        d = np.concatenate([np.linalg.norm(p.points - q, axis=1) for p, q in zip(m.pieces, before)])
        f = remodeled(a.part, levels[level])
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(m.bytes())
        print('%-6s %d of %d vertices moved, by at most %.1f cm' % (level, int((d > 1e-6).sum()), len(d), d.max() * 100))


def codes(part, entry, pieces):
    """The finish codes of each piece, read from the original file. None where they cannot be read, as on the wheels."""
    f = original(part, entry).with_suffix('')
    if not f.is_file():
        return [None] * len(pieces)
    z = zones(f.read_bytes())
    r = [z[p.geometry] for p in pieces]
    return [k if k is not None and len(k) == len(p.points) else None for k, p in zip(r, pieces)]


def cmd_preview(a):
    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    fi = sheet(a.part)
    finishes = {int(z): name for name, l in fi.get('finishes', {}).items() for z in l}
    grps = [('before', load_all(a.part, original))]
    if all(remodeled(a.part, e).is_file() for e in fi['levels'].values()):
        grps.append(('after', load_all(a.part, remodeled)))
    out, images = [], {}
    for when, levels in grps:
        for level, m in levels.items():
            for p, z in zip(m.pieces, codes(a.part, fi['levels'][level], m.pieces)):
                T, P, N, UV = p.triangles, p.points, p.normals, p.uv
                name, img = m.image(p.material)
                if name:
                    images[name] = base64.b64encode(img).decode()
                names = np.full(len(T), 'Material %d' % p.material, object)
                if z is not None:
                    if when == 'after':
                        z = np.array([zone_swaps(a.part).get(int(k), k) for k in z])
                    names = np.array([finishes.get(int(k), 'Zone %d' % k) for k in z[T[:, 0]]], object)
                for g in sorted(set(names)):
                    used, t = np.unique(T[names == g], return_inverse=True)
                    out.append(dict(q=when, l=level, m=g, t=name, p=b64(P[used].astype('<f4')), i=b64(t.astype('<u4')),
                                    n=b64((np.zeros_like(P) if N is None else N)[used].astype('<f4')),
                                    u=b64((np.zeros((len(P), 2)) if UV is None else UV)[used].astype('<f4'))))
    html = (Path(__file__).parent / 'viewer.html').read_text('utf8')
    html = html.replace('/*DATA*/[]', json.dumps(out)).replace('/*IMAGES*/{}', json.dumps(images)).replace('{{NAME}}', a.part)
    f = LOCAL / 'preview' / (a.part + '.html')
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(html, 'utf8')
    print('%s (%.1f MB)' % (f, len(html) / 1e6))

def cmd_check(a):
    """Compares with the original model, then asks vicerpf to check the way back."""
    c = config()
    failures = []
    done_models = load_all(a.part, remodeled)
    for level, m in load_all(a.part, original).items():
        n = done_models[level]
        if [len(p.points) for p in m.pieces] != [len(p.points) for p in n.pieces]:
            failures.append('%s: the number of vertices changed' % level)
            continue
        for p, q in zip(m.pieces, n.pieces):
            T = p.triangles
            if not np.array_equal(T, q.triangles):
                failures.append('%s, material %d: the triangles changed' % (level, p.material))
                continue
            area = lambda P: np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
            vanished = int(((area(p.points) > 1e-9) & (area(q.points) < 1e-12)).sum())
            if vanished:
                print('warning: %s, material %d: %d triangles ended up with no area' % (level, p.material, vanished))
    if failures:
        sys.exit('\n'.join(failures))
    print('Mesh: ok')
    status, out, err = vicerpf(c, 'mod', 'check', c['game'], LOCAL / 'mods' / a.part)
    print('\n'.join(x for x in (out, err) if x))
    if status:
        sys.exit('vicerpf: the part did NOT pass')
    print('vicerpf: the part can go back into the game')


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, args in dict(search=['pattern'], extract=['entry', 'part'], measure=['part'], remodel=['part'], preview=['part'], check=['part']).items():
        p = sub.add_parser(name)
        for x in args:
            p.add_argument(x)
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](a)


if __name__ == '__main__':
    main()
