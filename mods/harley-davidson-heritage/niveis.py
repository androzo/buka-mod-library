"""O segundo nível de detalhe que alguns modelos _mid trazem dentro.

O vicerpf só converte o primeiro, então o que muda no .glb não chega ao segundo: a certa distância a peça antiga voltaria.
Aqui a mesma receita da peça é aplicada direto nas posições do arquivo. As normais ficam as antigas, o que só muda a luz de longe.
"""
import struct

import numpy as np
from malha import Parte


class Secao(Parte):
    """Uma seção do arquivo do jogo com a mesma cara de uma parte do .glb."""

    normais = None

    def __init__(self, casca, secao, dados):
        self.casca, self.secao, self.dados = casca, secao, dados
        self.p, self.t = casca.points_of(secao), casca.tris_of(secao)

    triangulos = property(lambda self: self.t)
    ossos = property(lambda self: np.array(self.casca.bone)[self.casca.bones_of(self.secao)])

    @property
    def pontos(self):
        return self.p.copy()

    @pontos.setter
    def pontos(self, novo):
        """Grava só os vértices que mudaram: 24, 24 e 16 bits, com origem e passo de cada seção."""
        from gta6 import AXES
        s, m = self.secao, self.casca
        mudou = np.abs(novo - self.p).max(1) > 1e-7
        q = len(m.raw) - len(m.G) + s.at + 96
        origem, passo = struct.unpack_from('<3f', self.dados, q), struct.unpack_from('<3f', self.dados, q + 16)
        eixo = AXES[struct.unpack_from('<I', self.dados, q + 12)[0]]
        maior = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        contar = lambda: [np.rint((novo[:, eixo[k]] - origem[k]) / passo[k]).astype(np.int64) for k in range(3)]
        cabe = lambda l: all(v.min() >= 0 and v.max() <= x for v, x in zip(l, maior))
        a, b, c = contar()
        if not cabe((a, b, c)):     # a forma cresceu: a seção ganha origem e passo novos, e todos os vértices são regravados
            lo, hi = novo.min(0) - .001, novo.max(0) + .001
            struct.pack_into('<3f', self.dados, q, *(lo[eixo[k]] for k in range(3)))
            struct.pack_into('<3f', self.dados, q + 16, *((hi - lo)[eixo[k]] / maior[k] for k in range(3)))
            origem, passo = struct.unpack_from('<3f', self.dados, q), struct.unpack_from('<3f', self.dados, q + 16)
            a, b, c = contar()
            if not cabe((a, b, c)):
                raise ValueError('a forma nova não cabe na seção')
            mudou[:] = True
        onde = q - 96 + s.off[0]
        w = np.frombuffer(self.dados, '<u4', 2 * s.n, onde).reshape(s.n, 2)
        w[mudou, 0] = (a << 8 | b & 255)[mudou]
        w[mudou, 1] = (b >> 8 | c << 16)[mudou]
        self.p = np.where(mudou[:, None], novo, self.p)


class Nivel:
    def __init__(self, partes):
        self.partes = partes


def segundo(dados, fazer):
    """Aplica fazer(modelo) em cada nível depois do primeiro. dados: o .zft com o cabeçalho de 16 bytes."""
    from gta6 import Shell
    corpo = bytearray(dados[16:])
    m = Shell(bytes(corpo))
    feitos = 0
    for secoes in m.levels[1:]:
        if secoes:
            fazer(Nivel([Secao(m, s, corpo) for s in secoes if s.w[0] == 8]))
            feitos += 1
    return dados[:16] + bytes(corpo), feitos