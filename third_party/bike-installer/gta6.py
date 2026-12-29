"""Reads GTA VI vehicle models (.zft as vicerpf unpacks them). Layout knowledge: LCK Car Maker / Vehicle Forge (GPL-3.0), written anew."""
import struct, numpy as np
from hashes import joaat
U = struct.unpack_from
V0, G0 = 0x50000000, 0x60000000
GRIPS = {'hbgrip_l': (0x424a3ef4, 0xe390b5b3), 'hbgrip_r': (0xb922103e, 0x38a83f0f)}      # the grab shapes the rider's hands go to: the grip itself, and the one nearer the middle
AXES = [[2, 1, 0], [2, 0, 1], [0, 1, 2]]


def turn(q):
    x, y, z, w = q; return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)], [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)], [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]])


def quat(R):
    """The other way round; the biggest part first, so half turns work too."""
    K = np.array([[R[0, 0] - R[1, 1] - R[2, 2], 0, 0, 0], [R[0, 1] + R[1, 0], R[1, 1] - R[0, 0] - R[2, 2], 0, 0], [R[0, 2] + R[2, 0], R[1, 2] + R[2, 1], R[2, 2] - R[0, 0] - R[1, 1], 0], [R[1, 2] - R[2, 1], R[2, 0] - R[0, 2], R[0, 1] - R[1, 0], np.trace(R)]])
    return np.linalg.eigh(K)[1][:, -1]


class Sec: pass


class Shell:
    def __init__(self, raw):
        if raw[:4] == b'RSC8': raw = raw[16:]
        self.raw = raw; self.nv = len(raw); self.nv = self._split(); self.D = raw[:self.nv]; self.G = raw[self.nv:]
        self.dr = self.p(24); self.sk = self.p(self.dr + 24); self.group = self.p(self.dr + 16); n = self.u16(self.sk + 108); b = self.p(self.sk + 40)
        self.bone = [self.text(self.p(b + 80 * i + 48)) for i in range(n)]; self.parent = [U('<h', raw, b + 80 * i + 70)[0] for i in range(n)]; self.id = {x: i for i, x in enumerate(self.bone)}
        self.levels = self.read_levels(self.dr)
    def p(self, o):
        if o is None or o < 0 or o + 8 > self.nv: return None
        q = U('<Q', self.raw, o)[0]; return q - V0 if V0 <= q < V0 + self.nv else None
    def u16(self, o): return U('<H', self.raw, o)[0]
    def u32(self, o): return U('<I', self.raw, o)[0]
    def text(self, o): return '?' if o is None else self.raw[o:self.raw.index(b'\0', o)].decode('latin1').lower()
    def geos(self, dr):
        for l in range(4):
            lv = self.p(dr + 80 + 8 * l)
            if lv is None: continue
            for m in range(self.u16(lv + 8)):
                mo = self.p(self.p(lv) + 8 * m)
                for i in range(self.u16(mo + 16)): yield l, self.p(self.p(mo + 8) + 8 * i), self.u16(self.p(mo + 32) + 2 * i)
    def _split(self):
        """Where the vertex half begins is not in the file: it is where every part shows the header its description promises."""
        at, want, far = [], [], 0
        for _, g, _ in self.geos(self.p(24)):
            vb = self.p(g + 8); de = self.p(vb + 64); far = max(far, de + 320); w = {self.u32(de + 4 * c) for c in range(52) if self.raw[de + 208 + c]}; at.append(U('<Q', self.raw, vb + 24)[0] - G0); want.append(w)
        a = np.frombuffer(self.raw, '<u4', len(self.raw) // 4)
        for x in range((far + 15) & ~15, len(self.raw) - max(at) - 127, 16):
            if all(w <= {int(v >> 8) * 2 for v in a[(x + o) // 4:(x + o) // 4 + 20]} for o, w in zip(at, want)): return x
        raise ValueError('this base bike is laid out in a way this tool does not know')
    def read_levels(self, dr):
        out = [[], [], [], []]
        for l, g, mat in self.geos(dr):
            s = Sec(); s.geo, s.mat, s.vb = g, mat, self.p(g + 8); s.decl = self.p(s.vb + 64); s.at = U('<Q', self.raw, s.vb + 24)[0] - G0; s.n = U('<Q', self.raw, s.decl + 312)[0] >> 10
            r = self.record(mat); s.family = self.u32(r); s.bucket = self.raw[r + 57]; s.head = U('<20I', self.G, s.at); s.off = U('<52I', self.raw, s.decl); s.w = list(self.raw[s.decl + 208:s.decl + 260]); s.fmt = list(self.raw[s.decl + 260:s.decl + 312])
            s.chan = [next((k for k in range(20) if s.head[k] and (s.head[k] >> 8) * 2 == s.off[c]), -1) if s.w[c] else -1 for c in range(52)]; out[l].append(s)
        return out
    def record(self, mat): return self.p(self.p(self.group + 16) + 8 * mat)
    @property
    def nmat(self): return self.u16(self.group + 24)
    def raw_channel(self, s, c): return np.frombuffer(self.G, 'u1', s.w[c] * s.n, s.at + s.off[c]).reshape(s.n, s.w[c])
    def bones_of(self, s):
        w = s.w[20]
        if not w: return np.zeros(s.n, int)
        a = self.raw_channel(s, 20)
        if w == 1: return a[:, 0].astype(int)
        if w == 2: return a.copy().view('<u2')[:, 0].astype(int)
        a = a.astype(int) if w == 4 else a.copy().view('<u2').astype(int); k = self.raw_channel(s, 16)[:, :4].argmax(1) if s.w[16] >= 4 else 0
        return a[np.arange(s.n), k]
    def points_of(self, s):
        if s.w[0] == 12: return self.raw_channel(s, 0).copy().view('<f4').astype(float)
        v = self.raw_channel(s, 0).copy().view('<u4').astype(np.int64); x, y = v[:, 0], v[:, 1]; q = s.at + 96; o = U('<3f', self.G, q); ax = AXES[U('<I', self.G, q + 12)[0]]; st = U('<3f', self.G, q + 16); r = np.zeros((s.n, 3))
        for k, c in enumerate([x >> 8, (y & 65535) << 8 | x & 255, y >> 16]): r[:, ax[k]] = o[k] + c * st[k]
        return r
    def tris_of(self, s):
        ib = self.p(self.p(s.geo + 64)); a = U('<Q', self.raw, ib + 24)[0] - G0; n = U('<H', self.G, a)[0]; f = U('<I', self.G, a + 4)[0]; t = a + 12 + 16 * n; h = np.frombuffer(self.G, '<u2', 8 * n, a + 12).reshape(n, 8); x = np.frombuffer(self.G, '<u4', f, t).astype(np.int64); e = h[x >> 21 & 2047, 2].astype(np.int64)
        ref = np.frombuffer(self.G, '<u2', (len(self.G) - t - 4 * f) // 2, t + 4 * f); return np.stack([ref[e + (x >> k & 127)] for k in (0, 7, 14)], 1).astype(np.int64)
    def inv(self, i): return np.array(U('<16f', self.raw, self.p(self.sk + 48) + 64 * i)).reshape(4, 4)
    def world(self, i):
        m = self.inv(i); return -m[3, :3] @ np.linalg.inv(m[:3, :3])
    def shapes(self):
        """Grab shapes: a row of (turn, place, -> shape, flags, bone name). Gives (offset, bone name hash, shape name hash)."""
        a = np.frombuffer(self.raw[:self.nv // 4 * 4], '<u4')
        for o in (np.where(a == 0x3e00000)[0] * 4 - 48).tolist():
            if o < 0 or o % 16 or self.u32(o + 52): continue
            p = self.p(o + 32)
            if p and self.u32(p + 16) in (0x101, 0x102, 0x10d, 0x10e): yield o, self.u32(o + 56), self.u32(p + 24)
    def under(self, i, top):
        while i >= 0:
            if i == top: return True
            i = self.parent[i]
        return False
