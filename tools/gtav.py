"""Reads loose GTA V models (.yft) and textures (.ytd), to bring meshes into GTA VI.

x to the right, y forward, z up, in meters: the same axes as the VI tools.
"""
import struct
import zlib
from pathlib import Path

import numpy as np

WIDTH = {1: 4, 2: 4, 3: 8, 5: 8, 6: 12, 7: 16, 8: 4, 9: 4, 10: 4, 14: 4, 15: 4}


def _size(f):
    summed = ((f >> 27 & 1) + ((f >> 26 & 1) << 1) + ((f >> 25 & 1) << 2) + ((f >> 24 & 1) << 3) + ((f >> 17 & 127) << 4)
            + ((f >> 11 & 63) << 5) + ((f >> 7 & 15) << 6) + ((f >> 5 & 3) << 7) + ((f >> 4 & 1) << 8))
    return summed * (0x200 << (f & 15))


class Resource:
    def __init__(self, file):
        b = Path(file).read_bytes()
        if b[:4] != b'RSC7':
            raise ValueError('%s is not a loose GTA V file' % file)
        self.r = zlib.decompressobj(-15).decompress(b[16:])
        self.middle = _size(struct.unpack_from('<I', b, 8)[0])

    def u(self, t, o):
        return struct.unpack_from('<' + t, self.r, o)[0]

    def p(self, o):
        q = self.u('Q', o)
        return q & 0xfffffff if q >> 28 == 5 else self.middle + (q & 0xfffffff) if q >> 28 == 6 else None

    def text(self, o):
        return '' if o is None else self.r[o:self.r.index(b'\0', o)].decode('latin1')


class Bike(Resource):
    """The main model of a .yft."""

    def __init__(self, file):
        super().__init__(file)
        self.d = self.p(0x30)

    def bones(self):
        """name -> position in the world."""
        k = self.p(self.d + 0x18)
        b = self.p(k + 0x20)
        names, world_pos = [], []
        for i in range(self.u('H', k + 0x5e)):
            o = b + 0x50 * i
            x, y, z, w = struct.unpack_from('<4f', self.r, o)
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            T = np.array(struct.unpack_from('<3f', self.r, o + 0x10))
            parent_id = self.u('h', o + 0x32)
            if 0 <= parent_id < i:
                R, T = world_pos[parent_id][0] @ R, world_pos[parent_id][1] + world_pos[parent_id][0] @ T
            names.append(self.text(self.p(o + 0x38)).lower())
            world_pos.append((R, T))
        return names, [t for _, t in world_pos]

    def material_list(self):
        """The texture names of each material."""
        g = self.p(self.d + 0x10)
        outside = []
        for i in range(self.u('H', g + 0x18)):
            h = self.p(self.p(g + 0x10) + 8 * i)
            ps = self.p(h)
            outside.append([self.text(self.p(q + 0x28)).lower() for k in range(self.r[h + 0x10])
                         if self.r[ps + 16 * k] == 0 and (q := self.p(ps + 16 * k + 8))])
        return outside

    def pieces(self):
        """One piece per geometry of the most detailed level: material, points, normals, UV, bone of each vertex, and triangles."""
        h = self.p(self.d + 0x50)
        for i in range(self.u('H', h + 8)):
            mo = self.p(self.p(h) + 8 * i)
            mapping = self.p(mo + 0x20)
            for j in range(self.u('H', mo + 0x10)):
                g = self.p(self.p(mo + 8) + 8 * j)
                vb, ib = self.p(g + 0x18), self.p(g + 0x38)
                step, n = self.u('H', vb + 8), self.u('I', vb + 0x18)
                info = self.p(vb + 0x30)
                which, types = self.u('I', info), self.u('Q', info + 8)
                v = np.frombuffer(self.r, 'u1', n * step, self.p(vb + 0x10)).reshape(n, step)
                c, o = {}, 0
                for k in range(16):
                    if which >> k & 1:
                        w = WIDTH[types >> 4 * k & 15]
                        c[k] = v[:, o:o + w].copy()
                        o += w
                if o != step or c[3].shape[1] < 12:
                    raise ValueError('geometry with a layout this tool does not know')
                uv = c[6].view('<f4').astype(float) if 6 in c else np.zeros((n, 2))
                uv[~(np.abs(uv) < 200).all(1)] = 0        # exporters mark what has no UV with huge values
                yield dict(material=self.u('H', mapping + 2 * j), p=c[0].view('<f4').astype(float), n=c[3].view('<f4')[:, :3].astype(float), uv=uv,
                           bone=c[2][np.arange(n), c[1].argmax(1)].astype(int),
                           t=np.frombuffer(self.r, '<u2', self.u('I', ib + 8), self.p(ib + 0x10)).reshape(-1, 3).astype(np.int64))


def _bc3(payload, w, h):
    b = np.frombuffer(payload, 'u1', (w // 4) * (h // 4) * 16).reshape(-1, 16)
    c = b[:, 8:12].copy().view('<u2').astype(int)
    position = b[:, 12:16].copy().view('<u4')[:, 0].astype(np.int64)
    color = lambda x: np.stack([(x >> 11) * 255 / 31, (x >> 5 & 63) * 255 / 63, (x & 31) * 255 / 31], 1)
    p, q = color(c[:, 0]), color(c[:, 1])
    palette = np.stack([p, q, (2 * p + q) / 3, (p + 2 * q) / 3], 1)
    rgb = palette[np.arange(len(b))[:, None], position[:, None] >> 2 * np.arange(16) & 3]
    a0, a1 = b[:, 0].astype(float), b[:, 1].astype(float)
    ai = sum(b[:, 2 + k].astype(np.int64) << 8 * k for k in range(6))
    T = np.stack([a0, a1] + [np.where(a0 > a1, ((7 - k) * a0 + k * a1) / 7, ((5 - k) * a0 + k * a1) / 5 if k < 5 else (0 if k == 5 else 255))
                             for k in range(1, 7)], 1)
    alpha = np.take_along_axis(T, ai[:, None] >> 3 * np.arange(16) & 7, 1)
    x = np.concatenate([rgb, alpha[:, :, None]], 2)
    return x.reshape(h // 4, w // 4, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)


def textures(file):
    """name -> function that returns the image (height, width, RGBA from 0 to 255)."""
    r = Resource(file)
    list_of = r.p(0x30)
    outside = {}
    for i in range(r.u('H', 0x38)):
        t = r.p(list_of + 8 * i)
        w, h, step, fmt, o = r.u('H', t + 0x50), r.u('H', t + 0x52), r.u('H', t + 0x56), r.r[t + 0x58:t + 0x5c], r.p(t + 0x70)

        def load(w=w, h=h, step=step, fmt=fmt, o=o):
            if fmt == b'DXT5':
                return _bc3(r.r[o:o + w * h], w, h)
            if fmt == b'DXT1':
                b = np.zeros((w * h // 16, 16), 'u1')
                b[:, :2] = 255
                b[:, 8:] = np.frombuffer(r.r, 'u1', w * h // 2, o).reshape(-1, 8)
                return _bc3(b.tobytes(), w, h)
            if fmt == b'\x15\0\0\0':
                return np.frombuffer(r.r, 'u1', step * h, o).reshape(h, step)[:, :4 * w].reshape(h, w, 4)[:, :, [2, 1, 0, 3]].astype(float)
            raise ValueError('texture format %r cannot be read' % fmt)
        outside[r.text(r.p(t + 0x28)).lower()] = load
    return outside
