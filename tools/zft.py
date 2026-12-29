"""Writes new meshes and textures into a GTA VI vehicle model (.zft).

The template file provides the skeleton, the materials and the rest; its vertices, triangles and textures are rebuilt.
The number of geometries does not change: the ones left over get a triangle with no area.
"""
import struct

import numpy as np

V0, G0 = 0x50000000, 0x60000000
POS, NORMAL, TANGENT, BONE, UV = 0, 4, 9, 20, 28
BC1, BC3, BGRA_COLOR, BGRA = 0x48, 0x4e, 0x5b, 0x57      # the numbers are the DXGI ones


def unite(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- packing

def normals(n):
    """Octahedral projection, 10 bits per axis, and 2 in the top two bits."""
    n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-12)
    x, y, z = n.T
    s = lambda v: np.where(v >= 0, 1., -1.)
    x, y = np.where(z < 0, (1 - abs(y)) * s(x), x), np.where(z < 0, (1 - abs(x)) * s(y), y)
    q = lambda v: np.rint((v * .5 + .5) * 1023).clip(0, 1023).astype(np.int64)
    return (q(x) | q(y) << 10 | 2 << 30).astype('<u4')


def read_normals(w):
    w = w.astype(np.int64)
    x, y = (w & 1023) / 1023 * 2 - 1, (w >> 10 & 1023) / 1023 * 2 - 1
    z = 1 - abs(x) - abs(y)
    t = np.clip(-z, 0, 1)
    return unite(np.stack([x - np.where(x >= 0, t, -t), y - np.where(y >= 0, t, -t), z], 1))


def tangents(p, n, uv, t):
    e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    u1, u2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    det = u1[:, 0] * u2[:, 1] - u2[:, 0] * u1[:, 1]
    f = np.where(abs(det) > 1e-12, 1 / np.where(abs(det) > 1e-12, det, 1), 0)[:, None]
    a, b = np.zeros_like(p), np.zeros_like(p)
    for k in range(3):
        np.add.at(a, t[:, k], unite((e1 * u2[:, 1:] - e2 * u1[:, 1:]) * f))
        np.add.at(b, t[:, k], unite((e2 * u1[:, :1] - e1 * u2[:, :1]) * f))
    a -= n * (a * n).sum(1, keepdims=True)
    weak = np.linalg.norm(a, axis=1) < 1e-6
    side = np.where(abs(n[:, 2:]) < .9, [[0., 0, 1]], [[1., 0, 0]])
    a[weak] = np.cross(side, n)[weak]
    a = unite(a)
    q = np.rint((a * .5 + .5) * 1023).clip(0, 1023).astype(np.int64)
    minus = (np.cross(n, a) * b).sum(1) < 0
    return (q[:, 0] | q[:, 1] << 10 | q[:, 2] << 20 | np.where(minus, 3, 0) << 30).astype('<u4')


def grps(p, t):
    """Neighboring triangles in groups of up to 128 triangles and 128 vertices, as the game asks."""
    c = p[t].mean(1)
    lo = c.min(0)
    q = ((c - lo) / max((c.max(0) - lo).max(), 1e-9) * 1023).astype(np.int64)
    m = np.zeros(len(t), np.int64)
    for b in range(10):
        for k in range(3):
            m |= (q[:, k] >> b & 1) << (3 * b + k)
    ordering = np.argsort(m, kind='stable')
    outside, current, where_ = [], [], {}
    for i, tri in zip(ordering.tolist(), t[ordering].tolist()):
        new_ones = len({v for v in tri if v not in where_})
        if len(current) == 128 or len(where_) + new_ones > 128:
            outside.append((current, where_))
            current, where_ = [], {}
        for v in tri:
            where_.setdefault(v, len(where_))
        current.append([where_[v] for v in tri])
    outside.append((current, where_))
    return outside


def indices(p, t):
    """The index block of a geometry: header, groups with center and radius, triangles and vertices of each group."""
    g = grps(p, t)
    header, tri, ref = [], [], []
    nt = 0
    for k, (a, where_) in enumerate(g):
        q = p[list(where_)]
        middle = (q.min(0) + q.max(0)) / 2
        x, y, z = (int(v) for v in np.rint(middle * 16) + 2048)       # 12 bits per axis, in steps of 1/16 m
        radius = np.linalg.norm(q - (np.array([x, y, z]) - 2048) / 16, axis=1).max() * 1.02 + .002
        xy = x | y << 12
        header.append(struct.pack('<HeHHIHH', (len(a) - 1) << 7 | (len(where_) - 1), radius, len(ref), nt, xy, z, 0))
        tri += [i | j << 7 | l << 14 | k << 21 for i, j, l in a]
        ref += list(where_)
        nt += len(a)
    if len(ref) > 65535 or nt > 65535 or len(g) > 2047:
        raise ValueError('geometry too large: %d references, %d triangles, %d groups' % (len(ref), nt, len(g)))
    return struct.pack('<HHII', len(g), 0x8000, nt, len(ref)) + b''.join(header) + np.array(tri, '<u4').tobytes() + np.array(ref, '<u2').tobytes()


def _blocks(im):
    h, w = im.shape[:2]
    return im.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)


def _color(b):
    """Four-color BC1: the endpoints on the axis along which the block varies the most."""
    rgb = b[:, :, :3]
    m = rgb.mean(1, keepdims=True)
    d = rgb - m
    axis_dir = np.ones((len(b), 3))
    cov = np.einsum('nij,nik->njk', d, d)
    for _ in range(6):
        axis_dir = unite(np.einsum('njk,nk->nj', cov, axis_dir) + 1e-9)
    s = np.einsum('nij,nj->ni', d, axis_dir)
    q = lambda c: ((np.rint(c[:, 0] * 31 / 255).astype(int) << 11) | (np.rint(c[:, 1] * 63 / 255).astype(int) << 5) | np.rint(c[:, 2] * 31 / 255).astype(int))
    c0, c1 = (q((m[:, 0] + axis_dir * s_[:, None]).clip(0, 255)) for s_ in (s.max(1), s.min(1)))
    c0, c1 = np.maximum(c0, c1), np.minimum(c0, c1)
    lap = lambda c: np.stack([(c >> 11) * 255 / 31, (c >> 5 & 63) * 255 / 63, (c & 31) * 255 / 31], 1)
    p, r = lap(c0), lap(c1)
    pal = np.stack([p, r, (2 * p + r) / 3, (p + 2 * r) / 3], 1)
    i = ((rgb[:, :, None] - pal[:, None]) ** 2).sum(3).argmin(2)
    i[c0 == c1] = 0
    outside = np.zeros((len(b), 8), 'u1')
    outside[:, :4] = np.stack([c0, c1], 1).astype('<u2').view('u1').reshape(-1, 4)
    outside[:, 4:] = (i << 2 * np.arange(16)).sum(1).astype('<u4').view('u1').reshape(-1, 4)
    return outside


def _alpha(b):
    a = b[:, :, 3]
    a0, a1 = np.rint(a.max(1)), np.rint(a.min(1))
    pal = np.stack([a0, a1] + [((7 - k) * a0 + k * a1) / 7 for k in range(1, 7)], 1)
    i = abs(a[:, :, None] - pal[:, None]).argmin(2)
    i[a0 == a1] = 0
    w = (i.astype(np.uint64) << (3 * np.arange(16)).astype(np.uint64)).sum(1)
    outside = np.zeros((len(b), 8), 'u1')
    outside[:, 0], outside[:, 1] = a0, a1
    outside[:, 2:] = w.astype('<u8').view('u1').reshape(-1, 8)[:, :6]
    return outside


def reduce(im, w, h):
    while im.shape[1] > w:
        im = (im[:, ::2] + im[:, 1::2]) / 2
    while im.shape[0] > h:
        im = (im[::2] + im[1::2]) / 2
    return im


_ORDER = {8: 'xyyxxyxyx', 16: 'yyxxyxyx'}       # what gives each bit of a block's place in a 4 KB tile, from lowest to highest


def _in_tile(w, h, step):
    """The place of each block of a w by h block level, stored in 4 KB tiles."""
    x, y = np.meshgrid(np.arange(w), np.arange(h))
    o, i, j = np.zeros_like(x), 0, 0
    for k, c in enumerate(_ORDER[step]):
        if c == 'x':
            o |= (x >> i & 1) << k
            i += 1
        else:
            o |= (y >> j & 1) << k
            j += 1
    return o + ((y >> j) * -(-w >> i) + (x >> i)) * (4096 // step), 1 << i, 1 << j


def places(w, h, n, step):
    """The place of each block in the n levels of a w by h texture, and its size.

    The small levels share the first tile; then come the others, from smallest to largest.
    """
    d = [(max(w >> k, 4) // 4, max(h >> k, 4) // 4) for k in range(n)]
    _, lw, lh = _in_tile(1, 1, step)
    cw, ch = (lw // 2, lh) if lw > lh else (lw, lh // 2)
    tail = next((k for k, (a, b) in enumerate(d) if a <= cw and b <= ch), n)
    end, outside = 4096 if tail < n else 0, [None] * n
    for k in range(tail, n):
        m = 7 - (k - tail)
        outside[k] = _in_tile(*d[k], step)[0] + (16 << m if m > 6 else m << 8) // step
    for k in range(tail - 1, -1, -1):
        outside[k] = _in_tile(*d[k], step)[0] + end // step
        end += -(-d[k][0] // lw) * -(-d[k][1] // lh) * 4096
    return outside, end


def compress_blocks(im, fmt):
    """The image with its mipmaps down to 4 by 4, in the game's order, and how many there are."""
    h, w = im.shape[:2]
    n, step = int(np.log2(min(w, h))) - 1, 16 if fmt == BC3 else 8
    where_, size = places(w, h, n, step)
    outside = np.zeros((size // step, step), 'u1')
    for o in where_:
        b = _blocks(im)
        outside[o.ravel()] = np.concatenate([_alpha(b), _color(b)], 1) if fmt == BC3 else _color(b)
        im = reduce(im, im.shape[1] // 2, im.shape[0] // 2)
    return outside.tobytes(), n


# ---------------------------------------------------------------- the file

class Template:
    """A .zft from the game or from a pack, ready to receive new meshes. Shell is the Bike Installer reader."""

    def __init__(self, payload):
        from gta6 import Shell
        self.header = payload[:16]
        self.m = Shell(payload)
        self.v = bytearray(self.m.D)
        self.g = bytearray()
        self.sections = [s for level in self.m.levels for s in level]
        self.levels = self.m.levels
        self.done = set()
        self._textures()

    def _u(self, t, o):
        return struct.unpack_from('<' + t, self.m.raw, o)[0]

    def _blob(self, payload, align):
        self.g += bytes(-len(self.g) % align)
        o = len(self.g)
        self.g += payload
        return o

    def _point_to(self, o, place, size, step):
        """Fills in a block's record: how many items of 'step' bytes and where it is."""
        struct.pack_into('<I', self.v, o + 8, -(-size // step))
        struct.pack_into('<Q', self.v, o + 24, G0 + place)

    def _descriptor(self, material, slot):
        """Where the record of a material's embedded texture is, or None if it belongs to the game."""
        m = self.m
        o = m.p(m.p(m.record(material) + 16) + 8 * slot)
        if o is None or o + 192 > m.nv:
            return None
        g = self._u('Q', o + 136)
        n, w = self._u('I', o + 120), self._u('H', o + 168)
        return o + 112 if G0 <= g < G0 + len(m.G) and n and w and self._u('I', o + 116) == 0 else None

    def _textures(self):
        """Copies the template's textures into the new file; the ones that get replaced are written again later."""
        self.sheets = {}
        for i in range(self.m.nmat):
            for e in range(8):
                try:
                    o = self._descriptor(i, e)
                except (struct.error, TypeError):
                    o = None
                if o is not None:
                    self.sheets[i, e] = o

    def free(self, family_id=0x5a693bbe, buckets=0, slots=(0, 3)):
        """The materials with their own textures in the requested slots: color (0) and metal/roughness (3)."""
        m = self.m
        return [i for i in range(m.nmat) if m.u32(m.record(i)) == family_id and m.raw[m.record(i) + 57] == buckets
                and all((i, e) in self.sheets for e in slots)]

    def code(self, material, slot):
        """The name code of the texture. In the template, the same code always has the same image, in all three files of the bike."""
        return self._u('Q', self.sheets[material, slot] - 8)

    def texture(self, material, slot, im):
        """im: RGBA image from 0 to 255, or a single color (r, g, b[, a])."""
        o = self.sheets[material, slot]
        fmt = self.m.raw[o + 63]
        im = np.asarray(im, float)
        if im.ndim == 1:
            c = np.append(im, 255.)[:4]
            w, h = self._u('H', o + 56), self._u('H', o + 58)
            w, h = (4, 4) if fmt in (BGRA, BGRA_COLOR) else (min(w, 16), min(h, 16))
            im = np.tile(c, (h, w, 1))
        if fmt in (BGRA, BGRA_COLOR):
            payload, n = np.rint(im[:, :, [2, 1, 0, 3]]).astype('u1').tobytes(), 1
        elif fmt in (BC1, BC3):
            payload, n = compress_blocks(im, fmt)
        else:
            raise ValueError('texture format %02x cannot be written' % fmt)
        struct.pack_into('<2H', self.v, o + 56, im.shape[1], im.shape[0])
        struct.pack_into('<I', self.v, o + 66, n)
        payload += bytes(-len(payload) % 4096)
        self._point_to(o, self._blob(payload, 4096), len(payload), self._u('H', o + 12))
        self.done.add((material, slot))

    def image(self, material, slot, level=0):
        """The embedded texture of a material, as an RGBA image from 0 to 255."""
        from gtav import _bc3
        o = self.sheets[material, slot]
        w, h, fmt, n = self._u('H', o + 56), self._u('H', o + 58), self.m.raw[o + 63], self.m.raw[o + 66]
        a, t = self._u('Q', o + 24) - G0, self._u('I', o + 8) * self._u('H', o + 12)
        g = np.frombuffer(self.m.G, 'u1', t, a)
        if fmt in (BGRA, BGRA_COLOR):
            return g[:w * h * 4].reshape(h, w, 4)[:, :, [2, 1, 0, 3]].astype(float)
        step = 16 if fmt == BC3 else 8
        b = g.reshape(-1, step)[places(w, h, n, step)[0][level].ravel()]
        if step == 8:
            b = np.concatenate([np.tile(np.array([255, 255, 0, 0, 0, 0, 0, 0], 'u1'), (len(b), 1)), b], 1)
        return _bc3(b.tobytes(), max(w >> level, 4), max(h >> level, 4))

    def common(self, s, bone=None):
        """The most common value of each channel of a template geometry, only on the vertices of one bone if given."""
        q = slice(None)
        if bone is not None and bone in self.m.id and (self.m.bones_of(s) == self.m.id[bone]).any():
            q = self.m.bones_of(s) == self.m.id[bone]
        outside = {}
        for c in range(52):
            if s.w[c]:
                u, n = np.unique(self.m.raw_channel(s, c)[q], axis=0, return_counts=True)
                outside[c] = u[n.argmax()]
        return outside

    def mesh(self, s, material, p, n, uv, bone, t, channels=None):
        """Writes a mesh in place of a geometry. channels: {channel: one value per vertex} besides the ones that come from the mesh."""
        from gta6 import AXES
        N = len(p)
        if N > 65535 or t.max() >= N or s.w[POS] != 8 or s.w[BONE] != 1:
            raise ValueError('this geometry does not take the mesh')
        fixed_value = self.common(s)
        c = {k: np.tile(v, (N, 1)) for k, v in fixed_value.items()}
        c.update(channels or {})
        lo, hi = p.min(0) - 1e-4, p.max(0) + 1e-4
        header = bytearray(self.m.G[s.at:s.at + 128])
        axis_dir = AXES[struct.unpack_from('<I', header, 108)[0]]
        largest = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        origin, step = [lo[axis_dir[k]] for k in range(3)], [(hi - lo)[axis_dir[k]] / largest[k] for k in range(3)]
        struct.pack_into('<3f', header, 96, *origin)
        struct.pack_into('<3f', header, 112, *step)
        a, b, d = (np.rint((p[:, axis_dir[k]] - np.float32(origin[k])) / np.float32(step[k])).clip(0, largest[k]).astype(np.int64) for k in range(3))
        c[POS] = np.stack([a << 8 | b & 255, b >> 8 | d << 16], 1).astype('<u4').view('u1').reshape(N, 8)
        c[NORMAL] = normals(n).view('u1').reshape(N, 4)
        if TANGENT in c:
            c[TANGENT] = tangents(p, n, uv if uv is not None else np.zeros((N, 2)), t).view('u1').reshape(N, 4)
        c[BONE] = bone.astype('u1').reshape(N, 1)
        if uv is not None:
            c[UV] = uv.astype('<f4' if s.w[UV] == 8 else '<f2').view('u1').reshape(N, s.w[UV])
        body = bytearray(128)
        for k in range(52):
            if not s.w[k]:
                continue
            body += bytes(-len(body) % 4)       # off a multiple of 4 the game reads the channel shifted and the texture comes out stretched
            o = len(body)
            body += c[k].tobytes()
            struct.pack_into('<I', self.v, s.decl + 4 * k, o)
            if s.chan[k] >= 0:
                struct.pack_into('<I', header, 4 * s.chan[k], (o // 2) << 8 | s.head[s.chan[k]] & 255)
            else:
                raise ValueError('channel %d has no place in the header' % k)
        body[:128] = header
        low = self._u('Q', s.decl + 312) & 1023
        struct.pack_into('<Q', self.v, s.decl + 312, N << 10 | low)
        body += bytes(-len(body) % 16)
        self._point_to(s.vb, self._blob(body, 16), len(body), self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        i = indices(p, t)
        self._point_to(ib, self._blob(i, 16), len(i), self._u('H', ib + 12))
        # the geometry repeats the mesh size, and it is from this copy that the game knows how much to draw
        ng, _, nt, nr = struct.unpack_from('<2H2I', i)
        struct.pack_into('<2HI', self.v, self.m.p(s.geo + 64) + 8, ng, nt, nr << 8 | self.m.raw[self.m.p(s.geo + 64) + 12])
        s.fresh = material, lo, hi
        self.done.add(id(s))

    def vacant(self, s):
        """A geometry that does not show: a triangle with no area."""
        z = np.zeros((3, 3))
        b = int(np.bincount(self.m.bones_of(s)).argmax())
        self.mesh(s, s.mat, z, z + [0, 0, 1], None, np.full(3, b), np.array([[0, 1, 2]]))

    def copy_over(self, s):
        """Keeps a template geometry as it is."""
        n = self._u('I', s.vb + 8) * self._u('H', s.vb + 12)
        self._point_to(s.vb, self._blob(self.m.G[s.at:s.at + n], 16), n, self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        a, n = self._u('Q', ib + 24) - G0, self._u('I', ib + 8) * self._u('H', ib + 12)
        self._point_to(ib, self._blob(self.m.G[a:a + n], 16), n, self._u('H', ib + 12))
        p = self.m.points_of(s)
        s.fresh = s.mat, p.min(0), p.max(0)
        self.done.add(id(s))

    def move_bone(self, name, target_pos):
        """Takes a bone, with everything attached to it, to another place. Returns (from, to)."""
        m = self.m
        i = m.id[name]
        src = self.place(name)
        d = np.asarray(target_pos, float) - src
        o = m.p(m.sk + 40) + 80 * i + 16
        parent_id = m.parent[i]
        R = self._inv(parent_id)[:3, :3] if parent_id >= 0 else np.eye(3)
        t = np.array(struct.unpack_from('<3f', self.v, o)) + d @ R
        struct.pack_into('<3f', self.v, o, *t)
        struct.pack_into('<3f', self.v, m.p(m.sk + 56) + 64 * i + 48, *t)      # the same position, in the matrix table
        for k in range(len(m.bone)):
            if m.under(k, i):
                a = m.p(m.sk + 48) + 64 * k
                M = self._inv(k)
                struct.pack_into('<3f', self.v, a + 48, *(M[3, :3] - d @ M[:3, :3]))
        return src.tolist(), (src + d).tolist()

    def _inv(self, i):
        return np.array(struct.unpack_from('<16f', self.v, self.m.p(self.m.sk + 48) + 64 * i)).reshape(4, 4)

    def place(self, name):
        M = self._inv(self.m.id[name])
        return -M[3, :3] @ np.linalg.inv(M[:3, :3])

    def close_mesh(self):
        """The whole file. Whatever was not touched stays: copied template textures, and empty leftover geometries."""
        m = self.m
        for s in self.sections:
            if id(s) not in self.done:
                self.vacant(s)
        for k, o in self.sheets.items():
            if k not in self.done:
                a, n = self._u('Q', o + 24) - G0, self._u('I', o + 8) * self._u('H', o + 12)
                self._point_to(o, self._blob(m.G[a:a + n], 4096), n, self._u('H', o + 12))
        for l, sections in enumerate(self.levels):
            if not sections:
                continue
            lv, k = m.p(m.dr + 80 + 8 * l), 0
            for j in range(m.u16(lv + 8)):
                mo = m.p(m.p(lv) + 8 * j)
                n, boxes, mapping = m.u16(mo + 16), m.p(mo + 24), m.p(mo + 32)
                mine = sections[k:k + n]
                k += n
                alive = [s.fresh for s in mine if (s.fresh[2] - s.fresh[1]).max() > .001]
                everything = (np.min([x[1] for x in alive], 0), np.max([x[2] for x in alive], 0)) if alive else (np.zeros(3), np.zeros(3))
                bounds = [everything, *((s.fresh[1], s.fresh[2]) for s in mine)] if n > 1 else [everything]
                for i, (lo, hi) in enumerate(bounds):
                    struct.pack_into('<4f4f', self.v, boxes + 32 * i, *lo, 0, *hi, 0)
                for i, s in enumerate(mine):
                    struct.pack_into('<H', self.v, mapping + 2 * i, s.fresh[0])
        alive = [s.fresh for s in self.levels[0] if (s.fresh[2] - s.fresh[1]).max() > .001]
        lo, hi = np.min([x[1] for x in alive], 0), np.max([x[2] for x in alive], 0)
        middle = (lo + hi) / 2
        struct.pack_into('<4f', self.v, m.dr + 32, *middle, float(np.linalg.norm(hi - middle)))
        struct.pack_into('<3f', self.v, m.dr + 48, *lo)
        struct.pack_into('<3f', self.v, m.dr + 64, *hi)
        self.bounds = [*map(float, lo), *map(float, hi)]
        g = bytes(self.g) + bytes(-len(self.g) % 0x10000)
        type_id, v, gg = struct.unpack_from('<3I', self.header, 4)
        return self.header[:4] + struct.pack('<3I', type_id, v, len(g) | gg & 15) + bytes(self.v) + g
