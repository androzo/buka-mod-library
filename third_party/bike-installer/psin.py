"""Reads and extends GTA VI's PSIN data files (item, kit, print and shop lists). Layout: vicerpf's docs/FORMAT.md."""
import struct
U = struct.unpack_from
PRIM = {1: 1, 16: 1, 17: 1, 18: 2, 19: 2, 20: 4, 21: 4, 22: 8, 23: 8, 32: 2, 33: 4, 48: 8, 49: 16, 50: 12, 51: 16, 52: 16,
        53: 48, 54: 64, 74: 4, 75: 4, 96: 4, 97: 2, 98: 1, 8: 8, 79: 8, 12: 4, 64: 1, 99: 1, 77: 4, 7: 8, 66: 8, 90: 8, 68: 16}


class Psin:
    def __init__(self, data):
        self.src = bytes(data)
        self.sections, o = [], 0
        while o < len(data):
            tag, n = data[o:o + 4], U('>I', data, o + 4)[0]
            self.sections.append([tag, bytearray(data[o + 8:o + n])])
            o += n
        s = dict((t, b) for t, b in self.sections)
        r = s[b'LRSC']
        self.root = U('<Q', r, 0x10)[0]
        nst, _, nbl = U('<HHH', r, 0x38)
        self._schemas(s[b'LSCH'], nst)
        body = s[b'PSIN']
        self.blocks, o = [], (8 + nbl * 16 + 15) // 16 * 16
        for i in range(nbl):
            kind, size = U('<II', body, i * 16)
            self.blocks.append([kind, bytearray(body[o - 8:o - 8 + size])])
            o = (o + size + 15) // 16 * 16
        self.pads = None

    def _schemas(self, b, n):
        self.st, o = {}, n * 32
        for i in range(n):
            name, size, cnt = U('<I', b, i * 32)[0], U('<I', b, i * 32 + 0x18)[0], U('<H', b, i * 32 + 0x1E)[0]
            self.st[name] = (size, [U('<IIBBHI', b, o + k * 16) for k in range(cnt)])   # name, offset, type, sub, ref, extra
            o += cnt * 16

    # ---- places: (block index, offset)
    @staticmethod
    def at(ref):
        return (ref & 0xFFFFF) - 1, (ref >> 20) & 0xFFFFFFFFF

    @staticmethod
    def ref(bi, off, like=0):
        return (like & (0xFF << 56)) | (off << 20) | (bi + 1)

    def esize(self, bi):
        k = self.blocks[bi][0]
        return self.st[k][0] if k in self.st else PRIM[k]

    def member(self, kind, name):
        return next(m for m in self.st[kind][1] if m[0] == name)

    def u32(self, p, d=0): return U('<I', self.blocks[p[0]][1], p[1] + d)[0]
    def u64(self, p, d=0): return U('<Q', self.blocks[p[0]][1], p[1] + d)[0]
    def put(self, p, d, fmt, v): struct.pack_into(fmt, self.blocks[p[0]][1], p[1] + d, v)

    def cont(self, p, t):
        """A container's (offset of its reference, offset and form of its counts), by member type."""
        return {82: (0, 8, '<HH'), 113: (8, 16, '<HH'), 92: (8, 0, '<II'), 68: (0, 8, '<HH')}[t]

    def field(self, kind, p, name):
        m = self.member(kind, name)
        return (p[0], p[1] + m[1]), m

    def items(self, c, t):
        r, n, f = self.cont(c, t)
        ref = self.u64(c, r); cnt = U(f, self.blocks[c[0]][1], c[1] + n)[0]
        if not ref & (1 << 56) - 1 or not cnt:
            return []
        bi, off = self.at(ref); s = self.esize(bi)
        return [(bi, off + i * s) for i in range(cnt)]

    def alloc(self, bi, data, align=16):
        """New records go to the end of a block, on a whole-record place."""
        b = self.blocks[bi][1]; s = self.esize(bi)
        if len(b) % s:
            b += bytes(s - len(b) % s)
        off = len(b); b += data
        return off

    def refs_in(self, kind, base=0):
        """Every reference a record holds: (offset, member type, 'one' or container), inner structures too."""
        out = []
        for name, off, t, sub, r, extra in self.st[kind][1]:
            if name == 0x100:
                continue
            if t in (7, 66, 90): out.append((base + off, t))
            elif t in (82, 113, 92, 68): out.append((base + off, t))
            elif t == 5: out += self.refs_in(extra, base + off)
            elif t == 80:   # extra elements in a row, of the kind the member at r tells
                _, _, et, _, _, ex = self.st[kind][1][r]
                if et == 5:
                    for i in range(extra): out += self.refs_in(ex, base + off + i * self.st[ex][0])
                elif et in (7, 66, 90): out += [(base + off + i * 8, et) for i in range(extra)]
                elif et not in PRIM: raise ValueError('fixed array of type %d' % et)
            elif t in (117, 84): out.append((base + off, t))
        return out

    def clone(self, kind, raw):
        """raw (one record's bytes), with its own copy of everything it points at."""
        raw = bytearray(raw)
        if kind not in self.st:
            return raw
        for off, t in self.refs_in(kind):
            if t in (7, 66, 90):
                ref = U('<Q', raw, off)[0]
                if ref & (1 << 56) - 1:
                    struct.pack_into('<Q', raw, off, self._copy(ref, 1))
            elif t in (82, 113, 92, 68):
                r, n, f = self.cont(None, t)
                ref, cnt = U('<Q', raw, off + r)[0], U(f, raw, off + n)[0]
                if ref & (1 << 56) - 1 and cnt:
                    struct.pack_into('<Q', raw, off + r, self._copy(ref, cnt))
                    struct.pack_into(f, raw, off + n, cnt, cnt)
            elif t == 84 and any(raw[off:off + 16]):
                raise ValueError('member type %d not handled in %08X' % (t, kind))
        return raw

    def _copy(self, ref, cnt):
        bi, off = self.at(ref); k, b = self.blocks[bi]; s = self.esize(bi)
        recs = [self.clone(k, b[off + i * s:off + (i + 1) * s]) for i in range(cnt)]
        return self.ref(bi, self.alloc(bi, b''.join(recs)), ref)

    def append(self, c, t, new, at=None):
        """Adds one record (bytes) to the container at c; the array moves to the end of its block."""
        r, n, f = self.cont(c, t); ref = self.u64(c, r); cnt = U(f, self.blocks[c[0]][1], c[1] + n)[0]
        bi, off = self.at(ref); s = self.esize(bi); assert len(new) == s, (len(new), s)
        old = bytes(self.blocks[bi][1][off:off + cnt * s]); i = cnt if at is None else at
        no = self.alloc(bi, old[:i * s] + bytes(new) + old[i * s:])
        self.put(c, r, '<Q', self.ref(bi, no, ref))
        struct.pack_into(f, self.blocks[c[0]][1], c[1] + n, cnt + 1, cnt + 1)
        return bi, no + i * s

    def rec(self, p):
        return bytes(self.blocks[p[0]][1][p[1]:p[1] + self.esize(p[0])])

    def build(self):
        head = bytearray(); body = bytearray()
        start = (8 + len(self.blocks) * 16 + 15) // 16 * 16
        for k, b in self.blocks:
            head += struct.pack('<II', k, len(b)) + b'\xAA' * 8
        body = bytearray(head) + b'\x70' * (start - 8 - len(head))
        for k, b in self.blocks:
            body += b
            body += b'\0' * (-(len(body) + 8) % 16)
        out = bytearray()
        for t, b in self.sections:
            b = body if t == b'PSIN' else b
            out += t + struct.pack('>I', len(b) + 8) + b
        i = out.rfind(b'CHKS')
        struct.pack_into('>II', out, i + 8, 0, 0)
        struct.pack_into('>II', out, i + 8, len(out), checksum(out)) 
        return bytes(out)


def checksum(data):
    h = 0x3FAC7125
    for c in data:
        h = (h + (c - 256 if c > 127 else c)) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF
