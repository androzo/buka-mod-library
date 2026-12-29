"""Rodado dentro do Blender: reduz as partes para as versões de longe e refaz as normais dos discos.

  blender --background --factory-startup --python reduzir.py -- partes.npz saida.npz 75000 22000 9000
"""
import sys

import bpy
import numpy as np

FINAS = {'tinta': 2.2, 'vidro': 2., 'lente': 2., 'farol': 1.4, 'disco': .35, 'decalque': 3., 'espelho': 3.}     # quanto cada acabamento guarda a mais (ou a menos)


def objeto(p, n, uv, t):
    q, onde = np.unique(np.round(p, 5), axis=0, return_inverse=True)
    onde = onde.ravel()
    f = onde[t]
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    _, um = np.unique(np.sort(f, 1), axis=0, return_index=True)
    dupla = np.zeros(len(f), bool)
    dupla[um] = True
    ok &= dupla
    f, t = f[ok], t[ok]
    me = bpy.data.meshes.new('m')
    me.from_pydata(q.tolist(), [], f.tolist())
    if len(me.polygons) != len(f):
        raise SystemExit('o Blender mudou o número de faces')
    for nome, v in (('uv', uv), ('nxy', n[:, :2]), ('nz', np.stack([n[:, 2], n[:, 2] * 0], 1))):
        c = me.uv_layers.new(name=nome)
        c.data.foreach_set('uv', v[t.ravel()].astype('f').ravel())
    o = bpy.data.objects.new('m', me)
    bpy.context.collection.objects.link(o)
    return o


def ler(me, plano=False):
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
    for nome in ('uv', 'nxy', 'nz'):
        v = np.empty(2 * len(me.loops), 'f')
        me.uv_layers[nome].data.foreach_get('uv', v)
        cam[nome] = v.reshape(-1, 2)[l].astype(float)
    n = np.concatenate([cam['nxy'], cam['nz'][:, :1]], 1)
    face = np.cross(p[1::3] - p[::3], p[2::3] - p[::3])
    area = np.linalg.norm(face, axis=1)
    face = np.repeat(face / np.maximum(area, 1e-15)[:, None], 3, 0)
    tam = np.linalg.norm(n, axis=1)
    ruim = (tam < .2) | ((n * face).sum(1) < .05 * tam)
    n = np.where((ruim | plano)[:, None], face, n / np.maximum(tam, 1e-9)[:, None])
    viva = np.repeat(area > 1e-10, 3)
    p, n, uv = p[viva], n[viva], cam['uv'][viva]
    chave = np.concatenate([np.round(p, 5), np.round(n, 2), np.round(uv, 3)], 1)
    _, um, k = np.unique(chave, axis=0, return_index=True, return_inverse=True)
    return p[um], n[um], uv[um], k.reshape(-1, 3)


def main():
    entra, sai, *alvos = sys.argv[sys.argv.index('--') + 1:]
    d = np.load(entra)
    nomes = sorted({k.rsplit('|', 1)[0] for k in d.files})
    fora = {}
    total = sum(len(d[k + '|t']) for k in nomes)
    for nivel, alvo in enumerate([0] + [int(a) for a in alvos]):
        soma = 0
        for k in nomes:
            if alvo and alvo < 15000 and k.startswith('decalque'):
                continue
            a = k.split('|')[0]
            p, n, uv, t = (d[k + '|' + c] for c in ('p', 'n', 'uv', 't'))
            if not alvo and a != 'disco':
                r = p, n, uv, t
            else:
                o = objeto(p, n, uv, t)
                parte = .3 if not alvo else min(1., alvo / total * FINAS.get(a, .85))
                if parte < 1 and len(o.data.polygons) > 24:
                    mod = o.modifiers.new('r', 'DECIMATE')
                    mod.ratio = max(parte, 12 / len(o.data.polygons))
                me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
                r = ler(me, a == 'disco')
                bpy.data.objects.remove(o)
            if len(r[3]):
                soma += len(r[3])
                for c, v in zip(('p', 'n', 'uv', 't'), r):
                    fora['%d|%s|%s' % (nivel, k, c)] = v
        print('nivel', nivel, 'alvo', alvo or 'inteiro', 'triangulos', soma)
    np.savez(sai, **fora)


main()
