"""The second level of detail that some _mid models carry inside.

vicerpf only converts the first one, so what changes in the .glb does not reach the second: at some distance the old part would
come back. Here the same recipe is applied directly to the positions in the file. The normals stay the old ones, which only
changes the light from far away.
"""
import struct

import numpy as np
from mesh import Piece


class Section(Piece):
    """A section of the game file that looks like a piece of the .glb."""

    normals = None

    def __init__(self, hull, section, payload):
        self.hull, self.section, self.payload = hull, section, payload
        self.p, self.t = hull.points_of(section), hull.tris_of(section)

    triangles = property(lambda self: self.t)
    bones = property(lambda self: np.array(self.hull.bone)[self.hull.bones_of(self.section)])

    @property
    def points(self):
        return self.p.copy()

    @points.setter
    def points(self, new_name):
        """Writes only the vertices that changed: 24, 24 and 16 bits, with the origin and step of each section."""
        from gta6 import AXES
        s, m = self.section, self.hull
        changed = np.abs(new_name - self.p).max(1) > 1e-7
        q = len(m.raw) - len(m.G) + s.at + 96
        origin, step = struct.unpack_from('<3f', self.payload, q), struct.unpack_from('<3f', self.payload, q + 16)
        axis_dir = AXES[struct.unpack_from('<I', self.payload, q + 12)[0]]
        largest = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        count_items = lambda: [np.rint((new_name[:, axis_dir[k]] - origin[k]) / step[k]).astype(np.int64) for k in range(3)]
        fits = lambda l: all(v.min() >= 0 and v.max() <= x for v, x in zip(l, largest))
        a, b, c = count_items()
        if not fits((a, b, c)):     # the shape grew: the section gets a new origin and step, and all its vertices are written again
            lo, hi = new_name.min(0) - .001, new_name.max(0) + .001
            struct.pack_into('<3f', self.payload, q, *(lo[axis_dir[k]] for k in range(3)))
            struct.pack_into('<3f', self.payload, q + 16, *((hi - lo)[axis_dir[k]] / largest[k] for k in range(3)))
            origin, step = struct.unpack_from('<3f', self.payload, q), struct.unpack_from('<3f', self.payload, q + 16)
            a, b, c = count_items()
            if not fits((a, b, c)):
                raise ValueError('the new shape does not fit in the section')
            changed[:] = True
        where_ = q - 96 + s.off[0]
        w = np.frombuffer(self.payload, '<u4', 2 * s.n, where_).reshape(s.n, 2)
        w[changed, 0] = (a << 8 | b & 255)[changed]
        w[changed, 1] = (b >> 8 | c << 16)[changed]
        self.p = np.where(changed[:, None], new_name, self.p)


class Level:
    def __init__(self, pieces):
        self.pieces = pieces


def second(payload, change):
    """Applies change(model) to each level after the first. payload: the .zft with its 16-byte header."""
    from gta6 import Shell
    body = bytearray(payload[16:])
    m = Shell(bytes(body))
    done_models = 0
    for sections in m.levels[1:]:
        if sections:
            change(Level([Section(m, s, body) for s in sections if s.w[0] == 8]))
            done_models += 1
    return payload[:16] + bytes(body), done_models