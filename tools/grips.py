"""Takes the hand positions, and the lever and throttle bones, along with a handlebar whose height changed.

vicerpf only rewrites the mesh. The shapes the rider holds on to live in another part of the .zft, and without this the hands
stay where the stock handlebar was.
"""
import struct

import numpy as np
import zft

BONES = 'brake_f_mover', 'clutch_mover', 'throttle_mover'


class Handlebar(zft.Template):
    def __init__(self, payload):
        from gta6 import Shell
        self.header, self.m = payload[:16], Shell(payload)
        self.v = bytearray(self.m.D)


def which():
    from gta6 import GRIPS
    return {q for g in GRIPS.values() for q in g}


def places(payload):
    """{shape code: position on the bike} of the four places the hands go to."""
    from gta6 import Shell
    from hashes import joaat
    m = Shell(payload)
    bone, r = {joaat(n): i for i, n in enumerate(m.bone)}, {}
    for o, b, q in m.shapes():
        if q in which():
            i = bone[b]
            r[q] = np.array(struct.unpack_from('<3f', m.raw, o + 16)) @ np.linalg.inv(m.inv(i)[:3, :3]) + m.world(i)
    return r


def raise_grips(payload, d):
    """The .zft with the hand positions and the handlebar bones shifted by d (meters)."""
    from hashes import joaat
    f, d = Handlebar(payload), np.asarray(d, float)
    m, found = f.m, 0
    for o, b, q in m.shapes():
        if q in which():
            found += 1
            if b == joaat(m.bone[0]):           # the others are attached to the bones raised below
                p = np.array(struct.unpack_from('<3f', f.v, o + 16)) + d @ m.inv(0)[:3, :3]
                struct.pack_into('<3f', f.v, o + 16, *p)
    if found != 4:
        raise ValueError('the four hand positions were not found')
    for n in BONES:
        f.move_bone(n, f.place(n) + d)
    return payload[:16] + bytes(f.v) + payload[16 + len(f.v):]
