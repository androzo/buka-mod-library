"""Rounds the painted bodywork and the front parts, which in GTA V are made of facets about 6 cm wide: with a low sun the game showed each triangle shining differently.

  python mods/street-glide/smooth.py

Reads local/bikes/stglide/levels.npz and writes smooth.npz. Only the two near levels change.
Curved edges are split in half and the new point comes from the curve that the normals at both ends ask for.
Hard edges and borders are split in a straight line, so that no gaps open.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import gta  # noqa: E402
import numpy as np  # noqa: E402
import zft  # noqa: E402

FRONT = ('handlebars', 'forks_u')       # handlebar, mirrors and the inner side of the fairing, which are right in your face in first person
# level: (finishes, bones, split edges that turn more than this in degrees, and longer than this in meters, in up to this many laps)
LEVELS = {'0': [(('paint',), None, 4, .010, 3), (('black', 'plastic'), FRONT, 8, .012, 2)],
          '1': [(('paint',), None, 6, .015, 3), (('black', 'plastic'), FRONT, 10, .015, 2)]}


def split_pieces(p, n, uv, t, angle, smallest):
    """One lap: returns the mesh with the curved edges split, and how many there were."""
    _, place = np.unique(np.round(p * 1e5).astype(np.int64), axis=0, return_inverse=True)
    place = place.ravel()
    a, b = t[:, [0, 1, 2]].ravel(), t[:, [1, 2, 0]].ravel()        # edge k of triangle i is at 3 * i + k
    turns = place[a] > place[b]
    a, b = np.where(turns, b, a), np.where(turns, a, b)
    M = place.max() + 1
    _, prim, chosen, times = np.unique(place[a].astype(np.int64) * M + place[b], return_index=True, return_inverse=True, return_counts=True)
    chosen = chosen.ravel()
    smoothed = times == 2
    for v in (a, b):        # both sides must agree on the normal, otherwise it is a hard edge
        smoothed &= np.bincount(chosen, (n[v] * n[v[prim]][chosen]).sum(1) < .9998) == 0
    pa, pb, na, nb = p[a[prim]], p[b[prim]], n[a[prim]], n[b[prim]]
    d = pb - pa
    length = np.linalg.norm(d, axis=1)
    turn = np.zeros(len(prim))
    np.maximum.at(turn, chosen, np.degrees(np.arccos((n[a] * n[b]).sum(1).clip(-1, 1))))
    cuts = (turn > angle) & (length > smallest)
    if not cuts.any():
        return p, n, uv, t, 0
    h = ((d * nb).sum(1) - (d * na).sum(1)) / 8        # the height of the arc that the two normals ask for, with a limit
    # a very thin triangle would flip over: the limit is the height of the lowest triangle sharing the edge
    sides = p[t[:, [1, 2, 0]]] - p[t]
    high = np.linalg.norm(np.cross(sides[:, 0], sides[:, 1]), axis=1) / np.maximum(np.linalg.norm(sides, axis=2).max(1), 1e-12)
    ceiling = np.full(len(prim), np.inf)
    np.minimum.at(ceiling, chosen, np.repeat(high, 3))
    h = np.clip(h, -.09 * ceiling, .09 * ceiling)
    lift = h[:, None] * zft.unite(na + nb)
    middle = (pa + pb) / 2 + np.where(smoothed[:, None], lift, 0)
    # one new vertex per edge and per vertex pair, so that the texture seams go on
    where_ = np.flatnonzero(cuts[chosen])
    pair, pr, inv = np.unique(np.stack([a[where_], b[where_]], 1), axis=0, return_index=True, return_inverse=True)
    new_name = np.full(len(a), -1)
    new_name[where_] = len(p) + inv.ravel()
    p2 = np.concatenate([p, middle[chosen[where_[pr]]]])
    n2 = np.concatenate([n, zft.unite(n[pair[:, 0]] + n[pair[:, 1]])])
    uv2 = np.concatenate([uv, (uv[pair[:, 0]] + uv[pair[:, 1]]) / 2])
    m = new_name.reshape(-1, 3)
    out_dir = []
    for i, (x, e) in enumerate(zip(t.tolist(), m.tolist())):
        k = [q for q in range(3) if e[q] >= 0]
        if not k:
            out_dir.append(x)
        elif len(k) == 3:
            out_dir += [[x[0], e[0], e[2]], [e[0], x[1], e[1]], [e[2], e[1], x[2]], e]
        else:
            g = k[0] if len(k) == 1 else (3 - sum(k) + 1) % 3      # rotates so that the split edge comes first, or the whole one last
            x, e = x[g:] + x[:g], e[g:] + e[:g]
            if len(k) == 1:
                out_dir += [[x[0], e[0], x[2]], [e[0], x[1], x[2]]]
            else:
                out_dir.append([e[0], x[1], e[1]])
                if ((p2[x[0]] - p2[e[1]]) ** 2).sum() < ((p2[e[0]] - p2[x[2]]) ** 2).sum():
                    out_dir += [[x[0], e[0], e[1]], [x[0], e[1], x[2]]]
                else:
                    out_dir += [[x[0], e[0], x[2]], [e[0], e[1], x[2]]]
    return p2, n2, uv2, np.array(out_dir), int(cuts.sum())


def main():
    sys.stdout.reconfigure(encoding='utf8')
    folder = gta.LOCAL / 'bikes' / 'stglide'
    d = np.load(folder / 'levels.npz')
    out_dir = {k: d[k] for k in d.files}
    for level, rules in LEVELS.items():
        for which, bones, angle, smallest, laps in rules:
            before = after = 0
            for name in [k[:-2] for k in d.files if k.endswith('|p')]:
                n, finish, bone = name.split('|')
                if n != level or finish not in which or bones and bone not in bones:
                    continue
                q = tuple(d[name + '|' + c] for c in ('p', 'n', 'uv', 't'))
                types = [v.dtype for v in q]
                q = (q[0].astype(float), zft.unite(q[1].astype(float)), q[2].astype(float), q[3])
                before += len(q[3])
                for _ in range(laps):
                    *q, k = split_pieces(*q, angle, smallest)
                    if not k:
                        break
                after += len(q[3])
                out_dir.update({name + '|' + c: v.astype(z) for c, v, z in zip(('p', 'n', 'uv', 't'), q, types)})
            print('level %s, %s: from %d to %d triangles' % (level, ' and '.join(which), before, after))
    np.savez(folder / 'smooth.npz', **out_dir)


if __name__ == '__main__':
    main()