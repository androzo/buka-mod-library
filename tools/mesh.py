"""Reads and changes a game model converted by vicerpf (.glb).

vicerpf only returns positions, normals and texture coordinates to the game. So the number of vertices, the triangles, the
materials and the bones never change here.
Axes: x to the right, y forward, z up, in meters, as in the game. The .glb from vicerpf has y up and z backward; the swap is
done here, when reading and writing.
"""
import json
import struct

import numpy as np

TYPES = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def do_glb(v):
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype(float)


def to_glb(v):
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)


class Piece:
    """A piece of the model, with a single material."""

    def __init__(self, model, prim):
        self.model, self.prim = model, prim
        self.material = prim.get('material', 0)
        self.geometry = prim.get('extras', {}).get('vicerpf', {}).get('geometry')

    def _read(self, name):
        i = self.prim['attributes'].get(name)
        return None if i is None else self.model.vector(i)

    @property
    def points(self):
        return do_glb(self._read('POSITION'))

    @points.setter
    def points(self, p):
        self.model.write_into(self.prim['attributes']['POSITION'], to_glb(p), limits=True)

    @property
    def normals(self):
        n = self._read('NORMAL')
        return None if n is None else do_glb(n)

    @normals.setter
    def normals(self, n):
        self.model.write_into(self.prim['attributes']['NORMAL'], to_glb(n))

    @property
    def uv(self):
        return self._read('TEXCOORD_0')

    @property
    def triangles(self):
        return self.model.vector(self.prim['indices']).reshape(-1, 3).astype(np.int64)

    @property
    def bones(self):
        """The name of the bone that pulls each vertex the most, or None if the piece is not attached to bones."""
        j, w = self._read('JOINTS_0'), self._read('WEIGHTS_0')
        if j is None:
            return None
        nodes, joined = self.model.json['nodes'], self.model.json['skins'][0]['joints']
        names = np.array([nodes[n].get('name', str(n)) for n in joined])
        return names[j[np.arange(len(j)), 0 if w is None else w.argmax(1)]]

    def loose_pieces(self):
        """Loose pieces: a list of vertex masks, one for each piece that does not touch the others."""
        _, w = np.unique(np.round(self.points * 20000).astype(np.int64), axis=0, return_inverse=True)
        w = w.ravel()
        t = w[self.triangles]
        r = np.arange(w.max() + 1)
        while True:
            m, n = r[t].min(1), r.copy()
            for k in range(3):
                np.minimum.at(n, t[:, k], m)
            n = n[n]
            if (n == r).all():
                return [r[w] == c for c in np.unique(r[w])]
            r = n

    def deform(self, f, which=None):
        """Moves the vertices (all of them, or only those in the mask) with f(points) -> points and turns the normals with the surface."""
        P, N = self.points, self.normals
        k = np.ones(len(P), bool) if which is None else which
        a = P[k]
        if not len(a):
            return
        if N is not None:
            n, h = N[k], 1e-4
            J = np.stack([(f(a + h * e) - f(a - h * e)) / (2 * h) for e in np.eye(3)], 2)
            # the normal follows the cofactor matrix, which also works when the piece is flattened
            C = np.stack([np.cross(J[:, 1], J[:, 2]), np.cross(J[:, 2], J[:, 0]), np.cross(J[:, 0], J[:, 1])], 1)
            fresh = np.einsum('nij,nj->ni', C, n)
            t = np.linalg.norm(fresh, axis=1, keepdims=True)
            N[k] = np.where(t > 1e-9, fresh / np.where(t > 1e-9, t, 1), n)
            self.normals = N
        P[k] = f(a)
        self.points = P


class Model:
    def __init__(self, payload):
        if payload[:4] != b'glTF':
            raise ValueError('not a .glb file')
        n = struct.unpack_from('<I', payload, 12)[0]
        self.json = json.loads(payload[20:20 + n])
        length = struct.unpack_from('<I', payload, 20 + n)[0]
        self.bin = bytearray(payload[28 + n:28 + n + length])
        self.pieces = [Piece(self, p) for m in self.json['meshes'] for p in m['primitives']]

    @classmethod
    def load(cls, path_to):
        with open(path_to, 'rb') as f:
            return cls(f.read())

    def _place(self, i):
        a = self.json['accessors'][i]
        v = self.json['bufferViews'][a['bufferView']]
        if 'sparse' in a or v.get('byteStride'):
            raise ValueError('model with a layout this tool does not know')
        return a, v.get('byteOffset', 0) + a.get('byteOffset', 0), np.dtype(TYPES[a['componentType']]), WIDTH[a['type']]

    def vector(self, i):
        a, o, t, w = self._place(i)
        return np.frombuffer(self.bin, t, a['count'] * w, o).reshape(a['count'], w).copy()

    def write_into(self, i, usual_values, limits=False):
        a, o, t, w = self._place(i)
        v = np.asarray(usual_values, dtype=t)
        if v.shape != (a['count'], w):
            raise ValueError('the number of vertices cannot change: there were %d, got %s' % (a['count'], v.shape))
        if not np.isfinite(v).all():
            raise ValueError('there are invalid positions (infinity or NaN)')
        self.bin[o:o + v.nbytes] = v.tobytes()
        if limits:
            a['min'], a['max'] = [float(x) for x in v.min(0)], [float(x) for x in v.max(0)]

    def image(self, material):
        """Name and PNG of a material's color texture, or (None, None)."""
        t = self.json['materials'][material].get('pbrMetallicRoughness', {}).get('baseColorTexture')
        if t is None:
            return None, None
        i = self.json['images'][self.json['textures'][t['index']]['source']]
        v = self.json['bufferViews'][i['bufferView']]
        o = v.get('byteOffset', 0)
        return i['name'], bytes(self.bin[o:o + v['byteLength']])

    @property
    def bounds(self):
        p = np.concatenate([x.points for x in self.pieces])
        return p.min(0), p.max(0)

    def bones(self):
        """Name and position of each bone, with the model at rest."""
        r = {}
        for s in self.json.get('skins', []):
            inv = self.vector(s['inverseBindMatrices']).reshape(-1, 4, 4).astype(float)
            for j, m in zip(s['joints'], inv):
                r[self.json['nodes'][j].get('name', str(j))] = do_glb(np.linalg.inv(m)[3:, :3])[0]
        return r

    def deform(self, f):
        """Applies f to every piece. See Piece.deform."""
        for p in self.pieces:
            p.deform(f)

    def bytes(self):
        j = json.dumps(self.json, ensure_ascii=False, separators=(',', ':')).encode()
        j += b' ' * (-len(j) % 4)
        b = bytes(self.bin) + b'\0' * (-len(self.bin) % 4)
        return (struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(b)) + struct.pack('<I4s', len(j), b'JSON') + j
                + struct.pack('<I4s', len(b), b'BIN\0') + b)


def smooth(x, a, b):
    """0 before a, 1 after b, with a smooth passage."""
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def curve(points, n=60):
    """Smooth line through the points (Catmull-Rom), with n steps in each stretch."""
    c = np.asarray(points, float)
    c = np.concatenate([[2 * c[0] - c[1]], c, [2 * c[-1] - c[-2]]])
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    r = [.5 * (2 * b + (d - a) * t + (2 * a - 5 * b + 4 * d - e) * t ** 2 + (3 * b - a - 3 * d + e) * t ** 3)
         for a, b, d, e in zip(c[:-3], c[1:-2], c[2:-1], c[3:])]
    return np.concatenate(r + [c[-2:-1]])


def axes(t):
    """Two axes perpendicular to each direction of the line, carried from one point to the next without turning around it."""
    t = t / np.linalg.norm(t, axis=1, keepdims=True)
    x = np.cross(t[0], np.eye(3)[np.abs(t[0]).argmin()])
    r = [x / np.linalg.norm(x)]
    for d in t[1:]:
        x = r[-1] - d * (r[-1] @ d)
        r.append(x / np.linalg.norm(x))
    return t, np.array(r), np.cross(t, r)


def sweep(points, old_line, make_mesh, cut=0, ring=0):
    """Takes a tube from the old center line to the new one without changing its thickness.

    Both lines have the same number of points, and each point of one matches a point of the other. Where both have the same
    direction the part only shifts; past the ends it moves along with the end.

    cut: for a tube on the right side that meets its mirror at x = 0, even diagonally. The second-to-last point of the lines
    is at x = 0, and the diagonal joint becomes straight over the last `cut` meters of x.

    ring: groups into a ring only vertices less than `ring` meters apart along the tube, and moves each ring as a whole,
    without twisting against its neighbor. Only works for a round tube that starts in the same direction on both lines.
    """
    A, B = curve(old_line), curve(make_mesh)
    ta, tb = np.gradient(A, axis=0), np.gradient(B, axis=0)
    P = np.asarray(points, float)
    d, e = A[:-1], A[1:] - A[:-1]
    u = np.clip(np.einsum('nmk,mk->nm', P[:, None] - d, e) / (e ** 2).sum(1), 0, 1)
    i = np.linalg.norm(P[:, None] - d - u[..., None] * e, axis=2).argmin(1)
    u = u[np.arange(len(P)), i][:, None]
    between = lambda X: X[i] * (1 - u) + X[i + 1] * u
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(e, axis=1))])
    if ring:
        t = between(s[:, None])[:, 0]
        o = np.argsort(t)
        g = np.empty(len(t), int)
        g[o] = np.concatenate([[0], np.cumsum(np.diff(t[o]) > ring)])
        t = np.interp((np.bincount(g, t) / np.bincount(g))[g], s, np.arange(len(s)))
        i = np.minimum(t.astype(int), len(A) - 2)
        u = (t - i)[:, None]
    a, v = between(ta), P - between(A)
    if cut:
        end = len(A) - 1 - (len(A) - 1) // (len(old_line) - 1)
        lean = np.maximum(-a[:, 0] / np.linalg.norm(a, axis=1), .2)
        t = np.minimum(between(s[:, None])[:, 0] - v[:, 0] / lean * (1 - smooth(P[:, 0], 0, cut)), s[end])
        t = np.interp(t, s, np.arange(len(s)))
        i = np.minimum(t.astype(int), len(A) - 2)
        u = (t - i)[:, None]
    if ring:
        return between(B) + sum((v * between(x)).sum(1, keepdims=True) * between(y) for x, y in zip(axes(ta), axes(tb)))
    b = between(tb)
    a, b = a / np.linalg.norm(a, axis=1, keepdims=True), b / np.linalg.norm(b, axis=1, keepdims=True)
    # smallest turn that takes direction a to direction b (Rodrigues)
    w = np.cross(a, b)
    c = (a * b).sum(1, keepdims=True)
    v = v * c + np.cross(w, v) + w * (w * v).sum(1, keepdims=True) / (1 + c)
    return between(B) + v
