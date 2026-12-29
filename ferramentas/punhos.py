"""Leva os lugares das mãos, e os ossos das manetes e do acelerador, junto com um guidão que mudou de altura.

O vicerpf só regrava a malha. As formas em que o piloto segura ficam em outra parte do .zft, e sem isto as mãos dele
continuam onde o guidão de fábrica estava.
"""
import struct

import numpy as np
import zft

OSSOS = 'brake_f_mover', 'clutch_mover', 'throttle_mover'


class Guidao(zft.Molde):
    def __init__(self, dados):
        from gta6 import Shell
        self.cab, self.m = dados[:16], Shell(dados)
        self.v = bytearray(self.m.D)


def quais():
    from gta6 import GRIPS
    return {q for g in GRIPS.values() for q in g}


def lugares(dados):
    """{código da forma: posição na moto} dos quatro lugares em que as mãos vão."""
    from gta6 import Shell
    from hashes import joaat
    m = Shell(dados)
    osso, r = {joaat(n): i for i, n in enumerate(m.bone)}, {}
    for o, b, q in m.shapes():
        if q in quais():
            i = osso[b]
            r[q] = np.array(struct.unpack_from('<3f', m.raw, o + 16)) @ np.linalg.inv(m.inv(i)[:3, :3]) + m.world(i)
    return r


def subir(dados, d):
    """O .zft com os lugares das mãos e os ossos do guidão deslocados em d (metros)."""
    from hashes import joaat
    f, d = Guidao(dados), np.asarray(d, float)
    m, achou = f.m, 0
    for o, b, q in m.shapes():
        if q in quais():
            achou += 1
            if b == joaat(m.bone[0]):           # as outras estão presas nos ossos que sobem abaixo
                p = np.array(struct.unpack_from('<3f', f.v, o + 16)) + d @ m.inv(0)[:3, :3]
                struct.pack_into('<3f', f.v, o + 16, *p)
    if achou != 4:
        raise ValueError('não achei os quatro lugares das mãos')
    for n in OSSOS:
        f.mover_osso(n, f.lugar(n) + d)
    return dados[:16] + bytes(f.v) + dados[16 + len(f.v):]
