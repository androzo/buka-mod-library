"""3D page of the finished bike, with its standard parts and the requested colors.

  python mods/harley-davidson-heritage/preview.py

Colors are set by hand, by the place of each part. They are for looking at the bike and do not prove how the game paints it.
"""
import base64
import collections
import json
import sys

import build as mt
import gta
import new_mesh
import numpy as np

sys.path.insert(0, str(mt.HERE.parents[1] / 'tools'))
import catalog as cat  # noqa: E402
from mesh import Model  # noqa: E402

# what the standard parts hide in the main model (from each part's record in the game)
HIDDEN = {'exhaust_01_mtrbk_skinbone', 'exhaust_01_mtrbk_enginerev', 'windscreen_mount', 'windscreen', 'saddlebag_l', 'saddlebag_r', 'saddlestand'}
PAINT_SLOTS = {2, 3, 4, 5}
FRAME = {6}
COLORS = {'seat': 'Matte black', 'fuel_tank': 'Gloss black', 'mudguard_f': 'Gloss black', 'mudguard_r': 'Gloss black',
         'swingarm_mesh': 'Gloss black', 'chassis': 'Gloss black'}
WHEEL = {'front': .13 / .07, 'rear': .18 / .19}     # vicerpf draws the wheel of another Sovereign version, with a thinner front
GROWTH = {'front': 0, 'rear': 0}     # diameter change that bike.json gives each wheel
RIM = .66        # share of the radius that is rim, also from bike.json
SIDEWALL = .2675  # in the game mesh the tire sidewall ends at this radius; White Wall III paints all of it
RUBBER = ('cable', 'brake_cable', 'chain')


def body_color(bone, code):
    if code in PAINT_SLOTS or code in FRAME:
        return 'Gloss black'
    if bone.startswith(RUBBER):
        return 'Rubber'
    if bone.endswith('_glass'):
        return 'Glass'
    return COLORS.get(bone, 'Chrome')


def main():
    sys.stdout.reconfigure(encoding='utf8')
    c = gta.config()
    sys.path.insert(0, c['installer'])
    from gta6 import Shell
    bike = json.loads((mt.HERE / 'bike.json').read_text('utf8'))
    out = collections.defaultdict(list)
    codes = collections.defaultdict(collections.Counter)

    def by_slot(m, P, N, T):
        used, t = np.unique(T, return_inverse=True)
        out[m].append((P[used].astype('<f4'), N[used].astype('<f4'), t.reshape(-1)))

    def pieces(part, file):
        raw_bytes = gta.original(part, file)
        m = Model.load(raw_bytes if part == cat.NAME else gta.remodeled(part, file) if part != bike['body'] else
                         gta.LOCAL / 'bikes' / bike['name'] / 'body' / (file + '.glb'))
        t = {} if part == cat.NAME else gta.zone_swaps(part)
        return m, [None if k is None else np.array([t.get(int(q), q) for q in k]) for k in gta.codes(part, file, m.pieces)]

    body, z = pieces(bike['body'], gta.sheet(bike['body'])['levels']['near'])
    hull = Shell((gta.LOCAL / 'bikes' / bike['name'] / 'loose' / bike['body'] / 'stream' / (bike['base'] + '_hi.zft')).read_bytes())
    leftover = list(hull.levels[0])
    for p, k in zip(body.pieces, z):
        if np.ptp(p.points, axis=0).max() < .001:
            continue        # the stock windshield, which build.py shrank
        s = next((s for s in leftover if s.n == len(p.points) and np.abs(hull.points_of(s) - p.points).max() < .01), None)
        if s is None:
            status = k[p.triangles[:, 0]].astype(int) if k is not None else np.full(len(p.triangles), -1)
            codes['%s wheel' % p.points.mean(0).round(1)].update(status.tolist())
            q = p.points[:, 1:]     # wheels: they have no bone of their own in the model
            radius = np.linalg.norm(q - (q.min(0) + q.max(0)) / 2, axis=1)
            locate = 'front' if p.points[:, 1].mean() > 0 else 'rear'
            r, out_dir, middle = radius[p.triangles], .32 + GROWTH[locate] / 2, (q.min(0) + q.max(0)) / 2
            new_name = radius * RIM * out_dir / .242 if radius.max() < .25 else np.interp(radius, [.238, .32], [.238 / .242 * RIM * out_dir, out_dir])
            axis_dir = np.column_stack([p.points[:, 0] * WHEEL[locate], middle + (q - middle) * (new_name / np.maximum(radius, 1e-6))[:, None]])
            white = r.max(1) < SIDEWALL
            tire = np.full(len(r), radius.max() > .25)
            for m, k in (('Whitewall', tire & white), ('Rubber', tire & ~white), ('Chrome', ~tire)):
                if k.any():
                    by_slot(m, axis_dir, p.normals, p.triangles[k])
            continue
        bones = np.array(hull.bone, object)[hull.bones_of(s)[p.triangles[:, 0]]]
        status = k[p.triangles[:, 0]].astype(int) if k is not None else np.full(len(bones), -1)
        stays = ~np.isin(bones.astype(str), list(HIDDEN))
        for o, q, f in zip(bones, status, stays):
            if f:
                codes[o][int(q)] += 1
        g = np.array([body_color(o, q) if f else '' for o, q, f in zip(bones, status, stays)])
        for m in set(g) - {''}:
            by_slot(m, p.points, p.normals, p.triangles[g == m])
    where_ = body.bones()

    def part(name, file, place, color):
        m, z = pieces(name, file)
        for p, k in zip(m.pieces, z):
            status = k[p.triangles[:, 0]].astype(int) if k is not None else np.full(len(p.triangles), -1)
            codes[file.split('/')[-1]].update(status.tolist())
            g = np.array([color(q) for q in status])
            for x in set(g):
                by_slot(x, p.points + place, p.normals, p.triangles[g == x])

    installed_game = lambda q: cat.FINISHES.get(q, 'Gloss black')
    handlebar = next(x for x in bike['swap'] if x.startswith('heritage-tall-handlebar'))
    part(handlebar, gta.sheet(handlebar)['levels']['near'], where_['handlebars_mod_attach'], lambda q: 'Rubber' if q == 43 else cat.FINISHES.get(q, 'Chrome'))
    added = [x for x in bike['swap'] if 'make_mesh' in gta.load_recipe(x, '__dict__')]
    for x in added:         # new mesh: read from the file that goes into the game
        P, N, T, z = new_mesh.parse(next((gta.LOCAL / 'bikes' / bike['name'] / 'loose' / x / 'stream').glob('*_hi.zft')).read_bytes())
        g = np.array([installed_game(int(q)) for q in z[T[:, 0]]])
        for m in set(g):
            by_slot(m, P, N, T[g == m])
    swapped = {gta.sheet(x)['levels']['near'] for x in bike['swap']}
    for x in bike['swap']:       # the rails replace the frame of Rear 2
        if x == handlebar or x in added:
            continue
        part(x, gta.sheet(x)['levels']['near'], 0, installed_game)
    for x in bike['parts'].values():
        if x in ('sissybar_allbk_02', cat.HANDLEBAR):
            continue
        file_list, bone = next(v for v in cat.PARTS.values() if v[0][0] == x)
        color = (lambda q: 'Chrome') if x.startswith('exhaust') else (lambda q: 'Glass' if q == -1 else 'Chrome') if x.startswith('wind') else installed_game
        for a in file_list:
            if cat.entry(a) in swapped:
                continue
            part(cat.NAME, cat.entry(a), where_[bone] if bone else 0, color)
    for k, v in sorted(codes.items(), key=lambda x: -sum(x[1].values()))[:26]:
        print('%-46s %s' % (k, v.most_common(9)))

    b64 = lambda x: base64.b64encode(x.tobytes()).decode()
    payload = []
    for m, l in sorted(out.items(), key=lambda x: x[0] == 'Glass'):
        n = np.cumsum([0] + [len(p) for p, _, _ in l])
        P = np.concatenate([p for p, _, _ in l])
        payload.append(dict(q='before', l='near', m=m, t=None, p=b64(P), n=b64(np.concatenate([x for _, x, _ in l])),
                          i=b64(np.concatenate([t + a for (_, _, t), a in zip(l, n)]).astype('<u4')), u=b64(np.zeros((len(P), 2), '<f4'))))
    h = (mt.HERE.parents[1] / 'tools' / 'viewer.html').read_text('utf8')
    for old_name, new_name in [('/*DATA*/[]', json.dumps(payload)), ('{{NAME}}', bike['title']), ("const FINISH={", "const FINISH={'Whitewall':[[.80,.79,.76],.6,0],'Glass':[[.5,.55,.58],.05,0],"),
                        ('gl.uniform3fv(u.C,k);', "gl.uniform1f(u.A,m.m=='Glass'?.28:alpha);gl.uniform3fv(u.C,k);"),
                        ('<fieldset><legend>Version</legend>', '<fieldset hidden><legend>Version</legend>'),
                        ('<fieldset><legend>Detail</legend>', '<fieldset hidden><legend>Detail</legend>'), ('Rider:[-112,30]', 'Rider:[-40,18]')]:
        if old_name not in h:
            sys.exit('the viewer changed: %s not found' % old_name)
        h = h.replace(old_name, new_name)
    f = gta.LOCAL / 'preview' / (mt.HERE.name + '.html')
    f.write_text(h, 'utf8')
    print('%s (%.1f MB)' % (f, len(h) / 1e6))


if __name__ == '__main__':
    main()