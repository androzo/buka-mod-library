"""Turns the GTA V Street Glide into pieces by finish and by bone of the GTA VI bike, and writes them to local/bikes/<name>/pieces.npz."""
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOCAL = ROOT / 'local'
sys.path[:0] = [str(LOCAL / 'pylib'), str(ROOT / 'tools')]
import gtav  # noqa: E402
import numpy as np  # noqa: E402

# Street Glide material -> finish; what is not here is left out: GTA V plate and dial, repeated glass
FINISH = {1: 'aluminum', 13: 'aluminum', 28: 'aluminum', 2: 'plastic', 20: 'plastic', 22: 'plastic',
              3: 'black', 4: 'engine', 8: 'screen', 24: 'engine', 38: 'black', 39: 'black',
              14: 'rubber', 17: 'rubber', 19: 'leather', 18: 'disc', 6: 'white', 10: 'white', 12: 'dash', 26: 'dash',
              7: 'gauges', 11: 'speakers', 9: 'mirror', 31: 'amber', 32: 'red', 30: 'headlight', 36: 'lens', 34: 'glass', 37: 'paint',
              5: 'decal', 23: 'decal'}
TEXTURE = {'leather': 19, 'disc': 18, 'dash': 26, 'gauges': 7, 'screen': 8, 'speakers': 11, 'headlight': 30, 'decal': 5}
BONE = {'swingarm': 'swingarm_mesh', 'handlebars': 'handlebars', 'forks_u': 'forks_u', 'misc_d': 'forks_u', 'misc_f': 'forks_u', 'dials': 'forks_u',
        'forks_l': 'forks_l_mesh', 'bikedisc_f': 'bikedisc_f', 'bikedisc_r': 'bikedisc_r', 'wheel_lf': 'bikedisc_f', 'wheel_lr': 'bikedisc_r',
        'headlight_l': 'forks_u', 'headlight_r': 'forks_u', 'indicator_lf': 'forks_u', 'indicator_rf': 'forks_u'}
LENS = {'headlight_l': 'headlight_l_glass', 'headlight_r': 'headlight_l_glass', 'indicator_lf': 'indicator_lf_glass', 'indicator_rf': 'indicator_rf_glass',
         'indicator_lr': 'indicator_lr_glass', 'indicator_rr': 'indicator_rr_glass'}


def fitting(bike, src, target_pos):
    """Same scale on all three axes, and the offset, that put both wheel axles in the place of those of the VI bike."""
    s = (target_pos['front'][1] - target_pos['rear'][1]) / (src['wheel_lf'][1] - src['wheel_lr'][1])
    middle = (src['wheel_lf'] + src['wheel_lr']) / 2
    d = (np.array(target_pos['front']) + target_pos['rear']) / 2 - s * middle
    d[0] = 0
    return s, d


# the rear antenna, in meters and already at the VI scale: rod, tip and the three pieces of the mount, which only exist on that side
ANTENNA = np.array([[-.15, -1.26, .03], [-.12, -.97, .80]])


def without_antenna(p, t):
    """The triangles without the loose pieces that fit whole in the antenna's place, and how many pieces were removed."""
    _, w = np.unique(p.round(4), axis=0, return_inverse=True)
    f = w.ravel()[t]
    c = np.arange(f.max() + 1)
    while True:
        n, m = c.copy(), c[f].min(1)
        for j in range(3):
            np.minimum.at(n, f[:, j], m)
        n = n[n]
        if (n == c).all():
            break
        c = n
    part = c[f[:, 0]]
    inside = ((p >= ANTENNA[0]) & (p <= ANTENNA[1])).all(1)[t].all(1)
    comes_out = np.setdiff1d(part[inside], part[~inside])
    return t[~np.isin(part, comes_out)], len(comes_out)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    bike = json.loads((HERE / 'bike.json').read_text('utf8'))
    m = gtav.Bike(next((LOCAL / 'sources' / 'street-glide').glob('*_hi.yft')))
    names, places = m.bones()
    src = dict(zip(names, places))
    s, d = fitting(bike, src, bike['wheels'])
    joined = {}
    used = set()
    for x in m.pieces():
        a = FINISH.get(x['material'])
        if a is None:
            continue
        used.add(x['material'])
        no = np.array(names)[x['bone']]
        vi = np.array([(LENS.get(n, 'taillight_l_glass') if a == 'lens' else BONE.get(n, 'bodyshell')) for n in no])
        owner = vi[x['t'][:, 0]]
        for o in np.unique(owner):
            t = x['t'][owner == o]
            u, k = np.unique(t, return_inverse=True)
            joined.setdefault((a, str(o)), []).append((x['p'][u] * s + d, x['n'][u], x['uv'][u], k.reshape(-1, 3)))
        if a == 'headlight':        # the rear turn signals have no glass of their own: uses the same shape, 2 mm further out
            for n in ('indicator_lr', 'indicator_rr'):
                t = x['t'][np.isin(no[x['t'][:, 0]], ('indicator_lr', 'indicator_rr'))]
                t = t[(x['p'][t].mean(1)[:, 0] < 0) == (n == 'indicator_lr')]      # on the GTA V bike the sides are swapped
                if len(t):
                    u, k = np.unique(t, return_inverse=True)
                    joined.setdefault(('lens', n + '_glass'), []).append((x['p'][u] * s + d + .002 * x['n'][u], x['n'][u], x['uv'][u], k.reshape(-1, 3)))
    lacking = set(FINISH) - used
    removed = 0
    for k in (('plastic', 'bodyshell'), ('black', 'bodyshell')):
        summed = np.cumsum([0] + [len(q[0]) for q in joined[k]])
        p, n, uv = (np.concatenate([q[i] for q in joined[k]]) for i in range(3))
        t, how_many_of = without_antenna(p, np.concatenate([q[3] + z for q, z in zip(joined[k], summed)]))
        removed += how_many_of
        u, i = np.unique(t, return_inverse=True)
        joined[k] = [(p[u], n[u], uv[u], i.reshape(-1, 3))]
    if removed != 5:
        raise SystemExit('the antenna should have 5 pieces; found %d' % removed)
    out_dir = {}
    for (a, o), l in joined.items():
        summed = np.cumsum([0] + [len(q[0]) for q in l])
        n = np.concatenate([q[1] for q in l])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        for c, v in dict(p=np.concatenate([q[0] for q in l]), n=n, uv=np.concatenate([q[2] for q in l]), t=np.concatenate([q[3] + z for q, z in zip(l, summed)])).items():
            out_dir['%s|%s|%s' % (a, o, c)] = v
    folder = LOCAL / 'bikes' / bike['name']
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(folder / 'pieces.npz', **out_dir)
    grip = {}
    for side, sign_ in (('l', -1), ('r', 1)):
        q = np.concatenate([v[0] for v in joined['rubber', 'handlebars']])
        q = q[q[:, 0] * sign_ > .25]
        grip[side] = ((q.min(0) + q.max(0)) / 2).round(4).tolist()
    place = {n: (src[n] * s + d).round(4).tolist() for n in ('seat_f', 'seat_r', 'headlight_l', 'taillight_l', 'taillight_m', 'indicator_lf', 'indicator_rf', 'indicator_lr', 'indicator_rr')}
    if place['indicator_lr'][0] > 0:
        place['indicator_lr'], place['indicator_rr'] = place['indicator_rr'], place['indicator_lr']
    place['taillight_l'][0] = 0
    (folder / 'places.json').write_text(json.dumps(dict(scale=s, offset=d.tolist(), grips=grip, bones=place), indent=1))
    print('scale %.4f, offset %s; unused: %s' % (s, d.round(4).tolist(), sorted(lacking) or 'nothing'))
    print('grips', grip, place)
    for a in sorted({k[0] for k in joined}):
        print('  %-9s %6d triangles' % (a, sum(len(q[3]) for k, l in joined.items() if k[0] == a for q in l)), sorted(k[1] for k in joined if k[0] == a))


if __name__ == '__main__':
    main()
