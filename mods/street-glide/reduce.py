"""Runs inside Blender: reduces the pieces for the far versions and rebuilds the normals of the discs.

  blender --background --factory-startup --python reduce.py -- pieces.npz output.npz 75000 22000 9000
"""
import sys

import bpy
import numpy as np

THIN = {'paint': 2.2, 'glass': 2., 'lens': 2., 'headlight': 1.4, 'disc': .35, 'decal': 3., 'mirror': 3.}     # how much each finish keeps in excess (or less)


def obj(p, n, uv, t):
    q, where_ = np.unique(np.round(p, 5), axis=0, return_inverse=True)
    where_ = where_.ravel()
    f = where_[t]
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    _, one = np.unique(np.sort(f, 1), axis=0, return_index=True)
    double = np.zeros(len(f), bool)
    double[one] = True
    ok &= double
    f, t = f[ok], t[ok]
    me = bpy.data.meshes.new('m')
    me.from_pydata(q.tolist(), [], f.tolist())
    if len(me.polygons) != len(f):
        raise SystemExit('Blender changed the number of faces')
    for name, v in (('uv', uv), ('nxy', n[:, :2]), ('nz', np.stack([n[:, 2], n[:, 2] * 0], 1))):
        c = me.uv_layers.new(name=name)
        c.data.foreach_set('uv', v[t.ravel()].astype('f').ravel())
    o = bpy.data.objects.new('m', me)
    bpy.context.collection.objects.link(o)
    return o


def parse(me, plane=False):
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    a = np.empty(3 * nt, 'i')
    me.loop_triangles.foreach_get('vertices', a)
    l = np.empty(3 * nt, 'i')
    me.loop_triangles.foreach_get('loops', l)
    co = np.empty(3 * len(me.vertices), 'f')
    me.vertices.foreach_get('co', co)
    p = co.reshape(-1, 3)[a].astype(float)
    cam = {}
    for name in ('uv', 'nxy', 'nz'):
        v = np.empty(2 * len(me.loops), 'f')
        me.uv_layers[name].data.foreach_get('uv', v)
        cam[name] = v.reshape(-1, 2)[l].astype(float)
    n = np.concatenate([cam['nxy'], cam['nz'][:, :1]], 1)
    face = np.cross(p[1::3] - p[::3], p[2::3] - p[::3])
    area = np.linalg.norm(face, axis=1)
    face = np.repeat(face / np.maximum(area, 1e-15)[:, None], 3, 0)
    length = np.linalg.norm(n, axis=1)
    bad = (length < .2) | ((n * face).sum(1) < .05 * length)
    n = np.where((bad | plane)[:, None], face, n / np.maximum(length, 1e-9)[:, None])
    sharp = np.repeat(area > 1e-10, 3)
    p, n, uv = p[sharp], n[sharp], cam['uv'][sharp]
    key_ = np.concatenate([np.round(p, 5), np.round(n, 2), np.round(uv, 3)], 1)
    _, one, k = np.unique(key_, axis=0, return_index=True, return_inverse=True)
    return p[one], n[one], uv[one], k.reshape(-1, 3)


def main():
    enters, comes_out, *goals = sys.argv[sys.argv.index('--') + 1:]
    d = np.load(enters)
    names = sorted({k.rsplit('|', 1)[0] for k in d.files})
    outside = {}
    total = sum(len(d[k + '|t']) for k in names)
    for level, goal in enumerate([0] + [int(a) for a in goals]):
        summed = 0
        for k in names:
            if goal and goal < 15000 and k.startswith('decal'):
                continue
            a = k.split('|')[0]
            p, n, uv, t = (d[k + '|' + c] for c in ('p', 'n', 'uv', 't'))
            if not goal and a != 'disc':
                r = p, n, uv, t
            else:
                o = obj(p, n, uv, t)
                piece = .3 if not goal else min(1., goal / total * THIN.get(a, .85))
                if piece < 1 and len(o.data.polygons) > 24:
                    mod = o.modifiers.new('r', 'DECIMATE')
                    mod.ratio = max(piece, 12 / len(o.data.polygons))
                me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
                r = parse(me, a == 'disc')
                bpy.data.objects.remove(o)
            if len(r[3]):
                summed += len(r[3])
                for c, v in zip(('p', 'n', 'uv', 't'), r):
                    outside['%d|%s|%s' % (level, k, c)] = v
        print('level', level, 'goal', goal or 'whole', 'triangles', summed)
    np.savez(comes_out, **outside)


main()
