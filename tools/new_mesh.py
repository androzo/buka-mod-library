"""Replaces the whole mesh of a GTA VI part (.zft without a skeleton) with a new one.

The game file is the template: its material and records stay; vertices and triangles are rebuilt at each level of detail.
Channels that do not come from the shape (texture, wear) are copied from a game part with the same finish.
"""
import struct

import numpy as np
import zft

COLOR, WEAR, SHADOW, PLACE = 24, 25, 26, 33
SCALE = {29: 2.37, 30: 3.47, 31: 1.83}      # texture repeats per meter, measured on the game's parts


def load(payload):
    """The Bike Installer reader, without asking for a skeleton."""
    from gta6 import Shell

    class Part(Shell):
        def __init__(self, raw):
            self.raw = raw[16:] if raw[:4] == b'RSC8' else raw
            self.nv = len(self.raw)
            self.nv = self._split()
            self.D, self.G = self.raw[:self.nv], self.raw[self.nv:]
            self.dr = self.p(24)
            self.group = self.p(self.dr + 16)
            self.levels = self.read_levels(self.dr)

    return Part(payload)


def codes(m, s):
    return m.raw_channel(s, COLOR)[:, 3]


def samples(models):
    """{(material family, code): {channel: most common value}} of the given game parts."""
    outside = {}
    for m in models:
        for s in (s for level in m.levels for s in level):
            for z in np.unique(codes(m, s)):
                q = codes(m, s) == z
                for c in (WEAR, SHADOW, 28, 31):
                    if s.w[c]:
                        u, n = np.unique(m.raw_channel(s, c)[q], axis=0, return_counts=True)
                        outside.setdefault((s.family, int(z)), {}).setdefault(c, u[n.argmax()])
    return outside


def merge_verts(pieces):
    """A single mesh, with each vertex projected on the plane its face looks at, so that the texture does not stretch."""
    P, N, T, Z, E, k = [], [], [], [], [], 0
    for p, n, t, z in pieces:
        f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        t = t[np.linalg.norm(f, axis=1) > 1e-10]
        f = n[t].sum(1)
        pair = np.stack([t, np.tile(np.abs(f).argmax(1)[:, None], 3)], 2).reshape(-1, 2)
        u, i = np.unique(pair, axis=0, return_inverse=True)
        P.append(p[u[:, 0]]), N.append(n[u[:, 0]]), E.append(u[:, 1]), Z.append(np.full(len(u), z)), T.append(i.reshape(-1, 3) + k)
        k += len(u)
    return tuple(np.concatenate(x) for x in (P, N, T, Z, E))


class Template(zft.Template):
    def __init__(self, payload):
        self.header, self.m = payload[:16], load(payload)
        self.v, self.g = bytearray(self.m.D), bytearray()
        self.levels = self.m.levels
        self.sections = [s for level in self.levels for s in level]
        self.done, self.sheets = set(), {}

    def attached(self, i, old_name):
        """The indices with the bone of each group, copied from the template. Without this the game gets the motion wrong and the part looks blurred.

        On a rigid mesh the bone is in the second number of the header (0x4000: there is a list; 0x2000: a single bone; the rest
        is twice its number) and, after the vertices, in a list with one number per group.
        """
        mark = struct.unpack_from('<H', self.m.G, old_name + 2)[0]
        if mark >> 13 != 7:
            raise ValueError('the template is not a rigid mesh: %04x' % mark)
        n = struct.unpack_from('<H', i)[0]
        i = bytearray(i)
        struct.pack_into('<H', i, 2, mark)
        i += struct.pack('<H', (mark & 0x1fff) >> 1) * n
        return bytes(i + bytes(-len(i) % 16))

    def write_into(self, s, pieces, usual_values):
        from gta6 import AXES
        p, n, t, z, axis_dir = merge_verts(pieces)
        N = len(p)
        if N > 65535 or s.w[zft.POS] != 8 or s.w[zft.BONE]:
            raise ValueError('this geometry does not take the mesh')
        plane = np.where((axis_dir == 0)[:, None], p[:, [1, 2]], np.where((axis_dir == 1)[:, None], p[:, [0, 2]], p[:, [0, 1]]))
        lo, hi = p.min(0) - 1e-4, p.max(0) + 1e-4
        header = bytearray(self.m.G[s.at:s.at + 128])
        ordering = AXES[struct.unpack_from('<I', header, 108)[0]]
        largest = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        origin, step = [lo[ordering[k]] for k in range(3)], [(hi - lo)[ordering[k]] / largest[k] for k in range(3)]
        struct.pack_into('<3f', header, 96, *origin)
        struct.pack_into('<3f', header, 112, *step)
        a, b, d = (np.rint((p[:, ordering[k]] - np.float32(origin[k])) / np.float32(step[k])).clip(0, largest[k]).astype(np.int64) for k in range(3))
        c = {zft.POS: np.stack([a << 8 | b & 255, b >> 8 | d << 16], 1).astype('<u4').view('u1').reshape(N, 8),
             zft.NORMAL: zft.normals(n).view('u1').reshape(N, 4), zft.TANGENT: zft.tangents(p, n, plane, t).view('u1').reshape(N, 4),
             COLOR: np.column_stack([np.zeros((N, 3), 'u1'), z.astype('u1')]),
             PLACE: np.rint((np.column_stack([np.zeros(N), p / 4]) + 1) / 2 * 65535).astype('<u2').view('u1').reshape(N, 8)}
        for channel in range(52):
            if not s.w[channel] or channel in c:
                continue
            if channel in SCALE:
                c[channel] = np.rint(plane * SCALE[channel] * 1024).astype('<i2', order='C').view('u1').reshape(N, 4)
                continue
            c[channel] = np.zeros((N, s.w[channel]), 'u1')
            for x in np.unique(z):
                c[channel][z == x] = usual_values[s.family, int(x)][channel]
        body = bytearray(128)
        for k in (k for k in range(52) if s.w[k]):
            if s.chan[k] < 0:
                raise ValueError('channel %d has no place in the header' % k)
            body += bytes(-len(body) % 4)      # the game reads each channel from a multiple of 4
            struct.pack_into('<I', self.v, s.decl + 4 * k, len(body))
            struct.pack_into('<I', header, 4 * s.chan[k], (len(body) // 2) << 8 | s.head[s.chan[k]] & 255)
            body += c[k].tobytes()
        body[:128] = header
        struct.pack_into('<Q', self.v, s.decl + 312, N << 10 | self._u('Q', s.decl + 312) & 1023)
        body += bytes(-len(body) % 16)
        self._point_to(s.vb, self._blob(body, 16), len(body), self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        i = self.attached(zft.indices(p, t), self._u('Q', ib + 24) - zft.G0)
        self._point_to(ib, self._blob(i, 16), len(i), self._u('H', ib + 12))
        # the geometry repeats the mesh size, and it is from this copy that the game knows how much to draw
        ng, _, nt, nr = struct.unpack_from('<2H2I', i)
        copied = self.m.p(s.geo + 64) + 8
        struct.pack_into('<2HI', self.v, copied, ng, nt, 1 << 31 | nr << 8 | self.m.raw[copied + 4])
        s.fresh = s.mat, lo, hi
        self.done.add(id(s))
        return N, len(t)


def replace_mesh(payload, levels, usual_values):
    """The .zft with the new mesh. levels: the pieces of each level of detail in the file, in order."""
    f = Template(payload)
    filled_all = [x for x in f.levels if x]
    if len(filled_all) != len(levels) or any(len(x) != 1 for x in filled_all):
        raise ValueError('the template has %d levels, and the new mesh %d' % (len(filled_all), len(levels)))
    tally = [f.write_into(x[0], pieces, usual_values) for x, pieces in zip(filled_all, levels)]
    return f.close_mesh(), tally


def sizes(payload, level=0):
    """Both records of the mesh size: the one in the index block and the copy the game uses. They must be equal."""
    m = load(payload)
    s = [x for x in m.levels if x][level][0]
    t = m.p(s.geo + 64)
    a = struct.unpack_from('<Q', m.raw, m.p(t) + 24)[0] - zft.G0
    ng, _, nt, nr = struct.unpack_from('<2H2I', m.G, a)
    cg, ct, cr = struct.unpack_from('<2HI', m.raw, t + 8)
    return (ng, nt, nr), (cg, ct, cr >> 8 & 0x7fffff)


def attached(payload, level=0):
    """Whether the mesh says which bone each group is attached to, in the three places the game looks at."""
    m = load(payload)
    s = [x for x in m.levels if x][level][0]
    t = m.p(s.geo + 64)
    ib = m.p(t)
    a, length = struct.unpack_from('<Q', m.raw, ib + 24)[0] - zft.G0, struct.unpack_from('<I', m.raw, ib + 8)[0] * struct.unpack_from('<H', m.raw, ib + 12)[0]
    ng, mark, nt, nr = struct.unpack_from('<2H2I', m.G, a)
    o = 12 + 16 * ng + 4 * nt + 2 * nr
    return (mark >> 13 == 7 and struct.unpack_from('<I', m.raw, t + 12)[0] >> 31 == 1 and length >= o + 2 * ng
            and set(struct.unpack_from('<%dH' % ng, m.G, a + o)) == {(mark & 0x1fff) >> 1})


def parse(payload, level=0):
    """(vertices, normals, triangles, codes) of a level of detail, read from the finished file."""
    m = load(payload)
    s = [x for x in m.levels if x][level][0]
    return m.points_of(s), zft.read_normals(m.raw_channel(s, zft.NORMAL).copy().view('<u4')[:, 0]), m.tris_of(s), codes(m, s)