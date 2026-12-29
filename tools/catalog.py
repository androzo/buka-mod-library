"""3D page with the touring parts the game already has for the Sovereign, plus ours, each one fitted on the bike.

  python tools/catalog.py
"""
import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gta
import numpy as np
from mesh import Model

BASE = 'levels.rpf/levels/americas/vehicles/vehicles_motorbikes.rpf/sovereign107'
NAME = 'sovereign-catalog'
HANDLEBAR = 'handlebars_stock'
CRASH_BAR = 'heritage-crash-bar'     # this one is not a file of its own: it is inside the bike's main model
# name on the page: (files, bone of the bike the part attaches to)
PARTS = {
    'New backrest': (['@heritage-touring-backrest'], None),     # @ is a part from parts/, already remodeled
    'Rear 1': (['rear_extras_tourbk_01', 'rear_extras_tourbk_01_frame'], None),
    'Rear 2': (['rear_extras_tourbk_02', 'rear_extras_tourbk_02_frame'], None),
    'Rear 3': (['rear_extras_allbk_01', 'rear_extras_allbk_01_frame'], None),
    'Backrest 1': (['sissybar_allbk_01'], None),
    'Backrest 2': (['sissybar_allbk_02'], None),
    'Backrest 3': (['sissybar_allbk_03'], None),
    'Windshield 1': (['windshield_tourbk_01'], 'windscreen_mount'),
    'Windshield 2': (['windshield_tourbk_02'], 'windscreen_mount'),
    'Crash bar 2': (['sumpguard_allbk_02'], None),
    'Crash bar 3': (['sumpguard_allbk_03'], None),
    'Crash bar 6': (['sumpguard_allbk_06'], None),
    'Handlebar': (['handlebars_tourbk_01'], 'handlebars_mod_attach'),
    'Exhaust 1': (['exhaust_tourbk_01'], None),
    'Exhaust 2': (['exhaust_tourbk_02'], None),
    'Fork 1': (['forks_tourbk_01'], 'forks_mod_attach'),
    'Fork 3': (['forks_tourbk_03'], 'forks_mod_attach'),
}
# for the page only; anything not listed here is shown in copper
FINISHES = {**dict.fromkeys([11, 12, 26, 42, 140, 142, 156, 157, 164], 'Chrome'), **dict.fromkeys([31, 44, 96], 'Polished metal'),
               **dict.fromkeys([9, 38, 45, 46, 49, 121, 194], 'Matte black'), 43: 'Rubber'}


def entry(n):
    return BASE + ('_' + n if n else '') + '_hi.zft'


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c = gta.config()
    file_list = ['', HANDLEBAR] + [a for l, _ in PARTS.values() for a in l if a[0] != '@']
    missing = [a for a in file_list if not gta.original(NAME, entry(a)).is_file()]
    with ThreadPoolExecutor(6) as x:
        for a, (ok, msg) in zip(missing, x.map(lambda a: gta.pull(c, NAME, entry(a)), missing)):
            if not ok:
                sys.exit('%s: %s' % (a, msg))
    models = {a: Model.load(gta.original(NAME, entry(a))) for a in file_list}
    origin = {a: (NAME, entry(a)) for a in file_list}
    for a in [a for l, _ in PARTS.values() for a in l if a[0] == '@']:
        origin[a] = a[1:], gta.sheet(a[1:])['levels']['near']
        models[a] = Model.load(gta.remodeled(*origin[a]))
    bones = models[''].bones()
    lo, hi = models[''].bounds
    center = (lo + hi) / 2
    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    out = []

    def by_slot(q, l, m, P, N, T):
        used, t = np.unique(T, return_inverse=True)
        out.append(dict(q=q, l=l, m=m, t=None, p=b64(P[used].astype('<f4')), n=b64(N[used].astype('<f4')),
                        i=b64(t.astype('<u4')), u=b64(np.zeros((len(used), 2), '<f4'))))

    def paint(name, p, z, T, where_, a0, b0):
        zoom = 1.5 / np.linalg.norm(b0 - a0)
        g = np.full(len(T), 'Other', object) if z is None else np.array([FINISHES.get(int(k), 'Undefined') for k in z[T[:, 0]]], object)
        for k in sorted(set(g)):
            by_slot('before', name, k, p.points + where_, p.normals, T[g == k])
            by_slot('after', name, k, (p.points - (a0 + b0) / 2) * zoom + center, p.normals, T[g == k])

    fresh = Model.load(gta.remodeled(CRASH_BAR, gta.sheet(CRASH_BAR)['levels']['near']))
    prot = {'New crash bar': [], 'Stock crash bar': []}
    for p, n, z in zip(models[''].pieces, fresh.pieces, gta.codes('sovereign-catalog', entry(''), models[''].pieces)):
        its_own = np.zeros(len(p.points), bool)
        if (changed := np.abs(p.points - n.points).max(1) > 1e-6).any():
            for k in p.loose_pieces():
                if changed[k].any():
                    its_own |= k
        t = its_own[p.triangles[:, 0]]
        by_slot('before', '*', 'Bike', p.points, p.normals, p.triangles[~t])
        if t.any():
            by_slot('before', '*m', 'Bike', p.points, p.normals, p.triangles[t])
            prot['New crash bar'].append((n, z, p.triangles[t]))
            prot['Stock crash bar'].append((p, z, p.triangles[t]))
    for name, l in prot.items():
        q = np.concatenate([p.points[np.unique(T)] for p, _, T in l])
        a0, b0 = q.min(0), q.max(0)
        print('%-18s %3.0f x %3.0f x %3.0f cm' % (name, *(b0 - a0) * 100))
        for p, z, T in l:
            paint(name, p, z, T, 0, a0, b0)
    for p in models[HANDLEBAR].pieces:     # the stock handlebar, hidden only when the part is another handlebar
        by_slot('before', '*g', 'Bike', p.points + bones['handlebars_mod_attach'], p.normals, p.triangles)
    for name, (l, bone) in PARTS.items():
        where_ = bones[bone] if bone else np.zeros(3)
        boxes = [models[a].bounds for a in l]
        a0, b0 = np.min([k[0] for k in boxes], 0), np.max([k[1] for k in boxes], 0)
        print('%-13s %3.0f x %3.0f x %3.0f cm' % (name, *(b0 - a0) * 100))
        for a in l:
            m = models[a]
            for p, z in zip(m.pieces, gta.codes(*origin[a], m.pieces)):
                paint(name, p, z, p.triangles, where_, a0, b0)

    h = (Path(__file__).parent / 'viewer.html').read_text('utf8')
    for old_name, new_name in [('/*DATA*/[]', json.dumps(out)), ('{{NAME}}', 'Sovereign parts'),
                        ("[['before','Original'],['after','New'],['both','Both']]", "[['before','On the bike'],['after','Part only']]"),
                        ('<legend>Version</legend>', '<legend>Show</legend>'), ('<legend>Detail</legend>', '<legend>Part</legend>'),
                        ('[...new Set(D.map(d=>d.l))]', "[...new Set(D.map(d=>d.l))].filter(l=>l[0]!='*')"),
                        ('m.l!=level||', "(m.l!=level&&m.l!='*'&&(m.l!='*g'||level=='Handlebar')&&(m.l!='*m'||/^(New|Stock) crash/.test(level)))||"),
                        ('const FINISH={', "const FINISH={'Bike':[[.17,.18,.19],.6,0],'Undefined':[[.42,.10,.03],.28,0],'Other':[[.45,.50,.54],.3,0],"),
                        ('<p id="size"></p>', '<p id="size" hidden></p>'),
                        ("Rider:[-112,30]", "Rider:[-40,20]")]:
        if old_name not in h:
            sys.exit('the viewer changed: %s not found' % old_name)
        h = h.replace(old_name, new_name)
    f = gta.LOCAL / 'preview' / (NAME + '.html')
    f.write_text(h, 'utf8')
    print('%s (%.1f MB)' % (f, len(h) / 1e6))


if __name__ == '__main__':
    main()
