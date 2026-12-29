"""Troca a malha inteira de uma peça do GTA VI (.zft sem esqueleto) por uma malha nova.

O arquivo do jogo serve de molde: ficam o material e as fichas; vértices e triângulos são refeitos em cada nível de detalhe.
Os canais que não saem da forma (textura, desgaste) são copiados de uma peça do jogo com o mesmo acabamento.
"""
import struct

import numpy as np
import zft

COR, DESGASTE, SOMBRA, LUGAR = 24, 25, 26, 33
ESCALA = {29: 2.37, 30: 3.47, 31: 1.83}      # repetições da textura por metro, medidas nas peças do jogo


def abrir(dados):
    """O leitor do Bike Installer, sem pedir esqueleto."""
    from gta6 import Shell

    class Peca(Shell):
        def __init__(self, raw):
            self.raw = raw[16:] if raw[:4] == b'RSC8' else raw
            self.nv = len(self.raw)
            self.nv = self._split()
            self.D, self.G = self.raw[:self.nv], self.raw[self.nv:]
            self.dr = self.p(24)
            self.group = self.p(self.dr + 16)
            self.levels = self.read_levels(self.dr)

    return Peca(dados)


def codigos(m, s):
    return m.raw_channel(s, COR)[:, 3]


def amostras(modelos):
    """{(família do material, código): {canal: valor mais usado}} das peças do jogo dadas."""
    fora = {}
    for m in modelos:
        for s in (s for nivel in m.levels for s in nivel):
            for z in np.unique(codigos(m, s)):
                q = codigos(m, s) == z
                for c in (DESGASTE, SOMBRA, 28, 31):
                    if s.w[c]:
                        u, n = np.unique(m.raw_channel(s, c)[q], axis=0, return_counts=True)
                        fora.setdefault((s.family, int(z)), {}).setdefault(c, u[n.argmax()])
    return fora


def juntar(partes):
    """Uma malha só, com cada vértice projetado no plano para o qual a face dele olha, para a textura não esticar."""
    P, N, T, Z, E, k = [], [], [], [], [], 0
    for p, n, t, z in partes:
        f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        t = t[np.linalg.norm(f, axis=1) > 1e-10]
        f = n[t].sum(1)
        par = np.stack([t, np.tile(np.abs(f).argmax(1)[:, None], 3)], 2).reshape(-1, 2)
        u, i = np.unique(par, axis=0, return_inverse=True)
        P.append(p[u[:, 0]]), N.append(n[u[:, 0]]), E.append(u[:, 1]), Z.append(np.full(len(u), z)), T.append(i.reshape(-1, 3) + k)
        k += len(u)
    return tuple(np.concatenate(x) for x in (P, N, T, Z, E))


class Molde(zft.Molde):
    def __init__(self, dados):
        self.cab, self.m = dados[:16], abrir(dados)
        self.v, self.g = bytearray(self.m.D), bytearray()
        self.niveis = self.m.levels
        self.secoes = [s for nivel in self.niveis for s in nivel]
        self.feitas, self.fichas = set(), {}

    def presa(self, i, velho):
        """Os índices com o osso de cada grupo, copiado do molde. Sem isso o jogo erra o movimento, e a peça aparece borrada.

        Numa malha rígida o osso fica no segundo número do cabeçalho (0x4000: há lista; 0x2000: um osso só; o resto é o dobro
        do número dele) e, depois dos vértices, numa lista com um número por grupo.
        """
        marca = struct.unpack_from('<H', self.m.G, velho + 2)[0]
        if marca >> 13 != 7:
            raise ValueError('o molde não é uma malha rígida: %04x' % marca)
        n = struct.unpack_from('<H', i)[0]
        i = bytearray(i)
        struct.pack_into('<H', i, 2, marca)
        i += struct.pack('<H', (marca & 0x1fff) >> 1) * n
        return bytes(i + bytes(-len(i) % 16))

    def gravar(self, s, partes, valores):
        from gta6 import AXES
        p, n, t, z, eixo = juntar(partes)
        N = len(p)
        if N > 65535 or s.w[zft.POS] != 8 or s.w[zft.OSSO]:
            raise ValueError('esta geometria não aceita a malha')
        plano = np.where((eixo == 0)[:, None], p[:, [1, 2]], np.where((eixo == 1)[:, None], p[:, [0, 2]], p[:, [0, 1]]))
        lo, hi = p.min(0) - 1e-4, p.max(0) + 1e-4
        cab = bytearray(self.m.G[s.at:s.at + 128])
        ordem = AXES[struct.unpack_from('<I', cab, 108)[0]]
        maior = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        origem, passo = [lo[ordem[k]] for k in range(3)], [(hi - lo)[ordem[k]] / maior[k] for k in range(3)]
        struct.pack_into('<3f', cab, 96, *origem)
        struct.pack_into('<3f', cab, 112, *passo)
        a, b, d = (np.rint((p[:, ordem[k]] - np.float32(origem[k])) / np.float32(passo[k])).clip(0, maior[k]).astype(np.int64) for k in range(3))
        c = {zft.POS: np.stack([a << 8 | b & 255, b >> 8 | d << 16], 1).astype('<u4').view('u1').reshape(N, 8),
             zft.NORMAL: zft.normais(n).view('u1').reshape(N, 4), zft.TANGENTE: zft.tangentes(p, n, plano, t).view('u1').reshape(N, 4),
             COR: np.column_stack([np.zeros((N, 3), 'u1'), z.astype('u1')]),
             LUGAR: np.rint((np.column_stack([np.zeros(N), p / 4]) + 1) / 2 * 65535).astype('<u2').view('u1').reshape(N, 8)}
        for canal in range(52):
            if not s.w[canal] or canal in c:
                continue
            if canal in ESCALA:
                c[canal] = np.rint(plano * ESCALA[canal] * 1024).astype('<i2', order='C').view('u1').reshape(N, 4)
                continue
            c[canal] = np.zeros((N, s.w[canal]), 'u1')
            for x in np.unique(z):
                c[canal][z == x] = valores[s.family, int(x)][canal]
        corpo = bytearray(128)
        for k in (k for k in range(52) if s.w[k]):
            if s.chan[k] < 0:
                raise ValueError('canal %d sem lugar no cabeçalho' % k)
            corpo += bytes(-len(corpo) % 4)      # o jogo lê cada canal a partir de um múltiplo de 4
            struct.pack_into('<I', self.v, s.decl + 4 * k, len(corpo))
            struct.pack_into('<I', cab, 4 * s.chan[k], (len(corpo) // 2) << 8 | s.head[s.chan[k]] & 255)
            corpo += c[k].tobytes()
        corpo[:128] = cab
        struct.pack_into('<Q', self.v, s.decl + 312, N << 10 | self._u('Q', s.decl + 312) & 1023)
        corpo += bytes(-len(corpo) % 16)
        self._aponta(s.vb, self._blob(corpo, 16), len(corpo), self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        i = self.presa(zft.indices(p, t), self._u('Q', ib + 24) - zft.G0)
        self._aponta(ib, self._blob(i, 16), len(i), self._u('H', ib + 12))
        # a geometria repete o tamanho da malha, e é por esta cópia que o jogo sabe até onde desenhar
        ng, _, nt, nr = struct.unpack_from('<2H2I', i)
        copia = self.m.p(s.geo + 64) + 8
        struct.pack_into('<2HI', self.v, copia, ng, nt, 1 << 31 | nr << 8 | self.m.raw[copia + 4])
        s.novo = s.mat, lo, hi
        self.feitas.add(id(s))
        return N, len(t)


def trocar(dados, niveis, valores):
    """O .zft com a malha nova. niveis: as partes de cada nível de detalhe do arquivo, na ordem."""
    f = Molde(dados)
    cheios = [x for x in f.niveis if x]
    if len(cheios) != len(niveis) or any(len(x) != 1 for x in cheios):
        raise ValueError('o molde tem %d níveis, e a malha nova %d' % (len(cheios), len(niveis)))
    conta = [f.gravar(x[0], partes, valores) for x, partes in zip(cheios, niveis)]
    return f.fechar(), conta


def tamanhos(dados, nivel=0):
    """Os dois registros do tamanho da malha: o do bloco de índices e a cópia que o jogo usa. Têm de ser iguais."""
    m = abrir(dados)
    s = [x for x in m.levels if x][nivel][0]
    t = m.p(s.geo + 64)
    a = struct.unpack_from('<Q', m.raw, m.p(t) + 24)[0] - zft.G0
    ng, _, nt, nr = struct.unpack_from('<2H2I', m.G, a)
    cg, ct, cr = struct.unpack_from('<2HI', m.raw, t + 8)
    return (ng, nt, nr), (cg, ct, cr >> 8 & 0x7fffff)


def presa(dados, nivel=0):
    """Se a malha diz a que osso cada grupo está preso, nos três lugares em que o jogo olha."""
    m = abrir(dados)
    s = [x for x in m.levels if x][nivel][0]
    t = m.p(s.geo + 64)
    ib = m.p(t)
    a, tam = struct.unpack_from('<Q', m.raw, ib + 24)[0] - zft.G0, struct.unpack_from('<I', m.raw, ib + 8)[0] * struct.unpack_from('<H', m.raw, ib + 12)[0]
    ng, marca, nt, nr = struct.unpack_from('<2H2I', m.G, a)
    o = 12 + 16 * ng + 4 * nt + 2 * nr
    return (marca >> 13 == 7 and struct.unpack_from('<I', m.raw, t + 12)[0] >> 31 == 1 and tam >= o + 2 * ng
            and set(struct.unpack_from('<%dH' % ng, m.G, a + o)) == {(marca & 0x1fff) >> 1})


def ler(dados, nivel=0):
    """(vértices, normais, triângulos, códigos) de um nível de detalhe, lidos do arquivo pronto."""
    m = abrir(dados)
    s = [x for x in m.levels if x][nivel][0]
    return m.points_of(s), zft.ler_normais(m.raw_channel(s, zft.NORMAL).copy().view('<u4')[:, 0]), m.tris_of(s), codigos(m, s)