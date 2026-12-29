"""Grava malhas e texturas novas dentro de um modelo de veículo do GTA VI (.zft).

O arquivo que serve de molde dá o esqueleto, os materiais e o resto; os vértices, os triângulos e as texturas dele são refeitos.
O número de geometrias não muda: as que sobram ficam com um triângulo sem área.
"""
import struct

import numpy as np

V0, G0 = 0x50000000, 0x60000000
POS, NORMAL, TANGENTE, OSSO, UV = 0, 4, 9, 20, 28
BC1, BC3, BGRA_COR, BGRA = 0x48, 0x4e, 0x5b, 0x57      # os números são os do DXGI


def unir(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- empacotar

def normais(n):
    """Projeção octaédrica, 10 bits por eixo, e 2 nos dois bits de cima."""
    n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-12)
    x, y, z = n.T
    s = lambda v: np.where(v >= 0, 1., -1.)
    x, y = np.where(z < 0, (1 - abs(y)) * s(x), x), np.where(z < 0, (1 - abs(x)) * s(y), y)
    q = lambda v: np.rint((v * .5 + .5) * 1023).clip(0, 1023).astype(np.int64)
    return (q(x) | q(y) << 10 | 2 << 30).astype('<u4')


def ler_normais(w):
    w = w.astype(np.int64)
    x, y = (w & 1023) / 1023 * 2 - 1, (w >> 10 & 1023) / 1023 * 2 - 1
    z = 1 - abs(x) - abs(y)
    t = np.clip(-z, 0, 1)
    return unir(np.stack([x - np.where(x >= 0, t, -t), y - np.where(y >= 0, t, -t), z], 1))


def tangentes(p, n, uv, t):
    e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    u1, u2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    det = u1[:, 0] * u2[:, 1] - u2[:, 0] * u1[:, 1]
    f = np.where(abs(det) > 1e-12, 1 / np.where(abs(det) > 1e-12, det, 1), 0)[:, None]
    a, b = np.zeros_like(p), np.zeros_like(p)
    for k in range(3):
        np.add.at(a, t[:, k], unir((e1 * u2[:, 1:] - e2 * u1[:, 1:]) * f))
        np.add.at(b, t[:, k], unir((e2 * u1[:, :1] - e1 * u2[:, :1]) * f))
    a -= n * (a * n).sum(1, keepdims=True)
    fraca = np.linalg.norm(a, axis=1) < 1e-6
    lado = np.where(abs(n[:, 2:]) < .9, [[0., 0, 1]], [[1., 0, 0]])
    a[fraca] = np.cross(lado, n)[fraca]
    a = unir(a)
    q = np.rint((a * .5 + .5) * 1023).clip(0, 1023).astype(np.int64)
    menos = (np.cross(n, a) * b).sum(1) < 0
    return (q[:, 0] | q[:, 1] << 10 | q[:, 2] << 20 | np.where(menos, 3, 0) << 30).astype('<u4')


def grupos(p, t):
    """Triângulos vizinhos em grupos de até 128 triângulos e 128 vértices, como o jogo pede."""
    c = p[t].mean(1)
    lo = c.min(0)
    q = ((c - lo) / max((c.max(0) - lo).max(), 1e-9) * 1023).astype(np.int64)
    m = np.zeros(len(t), np.int64)
    for b in range(10):
        for k in range(3):
            m |= (q[:, k] >> b & 1) << (3 * b + k)
    ordem = np.argsort(m, kind='stable')
    fora, atual, onde = [], [], {}
    for i, tri in zip(ordem.tolist(), t[ordem].tolist()):
        novos = len({v for v in tri if v not in onde})
        if len(atual) == 128 or len(onde) + novos > 128:
            fora.append((atual, onde))
            atual, onde = [], {}
        for v in tri:
            onde.setdefault(v, len(onde))
        atual.append([onde[v] for v in tri])
    fora.append((atual, onde))
    return fora


def indices(p, t):
    """O bloco de índices de uma geometria: cabeçalho, grupos com centro e raio, triângulos e vértices de cada grupo."""
    g = grupos(p, t)
    cab, tri, ref = [], [], []
    nt = 0
    for k, (a, onde) in enumerate(g):
        q = p[list(onde)]
        meio = (q.min(0) + q.max(0)) / 2
        x, y, z = (int(v) for v in np.rint(meio * 16) + 2048)       # 12 bits por eixo, de 1/16 em 1/16 m
        raio = np.linalg.norm(q - (np.array([x, y, z]) - 2048) / 16, axis=1).max() * 1.02 + .002
        xy = x | y << 12
        cab.append(struct.pack('<HeHHIHH', (len(a) - 1) << 7 | (len(onde) - 1), raio, len(ref), nt, xy, z, 0))
        tri += [i | j << 7 | l << 14 | k << 21 for i, j, l in a]
        ref += list(onde)
        nt += len(a)
    if len(ref) > 65535 or nt > 65535 or len(g) > 2047:
        raise ValueError('geometria grande demais: %d referências, %d triângulos, %d grupos' % (len(ref), nt, len(g)))
    return struct.pack('<HHII', len(g), 0x8000, nt, len(ref)) + b''.join(cab) + np.array(tri, '<u4').tobytes() + np.array(ref, '<u2').tobytes()


def _blocos(im):
    h, w = im.shape[:2]
    return im.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)


def _cor(b):
    """BC1 de quatro cores: os extremos no eixo em que o bloco mais varia."""
    rgb = b[:, :, :3]
    m = rgb.mean(1, keepdims=True)
    d = rgb - m
    eixo = np.ones((len(b), 3))
    cov = np.einsum('nij,nik->njk', d, d)
    for _ in range(6):
        eixo = unir(np.einsum('njk,nk->nj', cov, eixo) + 1e-9)
    s = np.einsum('nij,nj->ni', d, eixo)
    q = lambda c: ((np.rint(c[:, 0] * 31 / 255).astype(int) << 11) | (np.rint(c[:, 1] * 63 / 255).astype(int) << 5) | np.rint(c[:, 2] * 31 / 255).astype(int))
    c0, c1 = (q((m[:, 0] + eixo * s_[:, None]).clip(0, 255)) for s_ in (s.max(1), s.min(1)))
    c0, c1 = np.maximum(c0, c1), np.minimum(c0, c1)
    volta = lambda c: np.stack([(c >> 11) * 255 / 31, (c >> 5 & 63) * 255 / 63, (c & 31) * 255 / 31], 1)
    p, r = volta(c0), volta(c1)
    pal = np.stack([p, r, (2 * p + r) / 3, (p + 2 * r) / 3], 1)
    i = ((rgb[:, :, None] - pal[:, None]) ** 2).sum(3).argmin(2)
    i[c0 == c1] = 0
    fora = np.zeros((len(b), 8), 'u1')
    fora[:, :4] = np.stack([c0, c1], 1).astype('<u2').view('u1').reshape(-1, 4)
    fora[:, 4:] = (i << 2 * np.arange(16)).sum(1).astype('<u4').view('u1').reshape(-1, 4)
    return fora


def _alfa(b):
    a = b[:, :, 3]
    a0, a1 = np.rint(a.max(1)), np.rint(a.min(1))
    pal = np.stack([a0, a1] + [((7 - k) * a0 + k * a1) / 7 for k in range(1, 7)], 1)
    i = abs(a[:, :, None] - pal[:, None]).argmin(2)
    i[a0 == a1] = 0
    w = (i.astype(np.uint64) << (3 * np.arange(16)).astype(np.uint64)).sum(1)
    fora = np.zeros((len(b), 8), 'u1')
    fora[:, 0], fora[:, 1] = a0, a1
    fora[:, 2:] = w.astype('<u8').view('u1').reshape(-1, 8)[:, :6]
    return fora


def reduzir(im, w, h):
    while im.shape[1] > w:
        im = (im[:, ::2] + im[:, 1::2]) / 2
    while im.shape[0] > h:
        im = (im[::2] + im[1::2]) / 2
    return im


_ORDEM = {8: 'xyyxxyxyx', 16: 'yyxxyxyx'}       # quem dá cada bit do lugar de um bloco num ladrilho de 4 KB, do menor para o maior


def _no_ladrilho(w, h, passo):
    """O lugar de cada bloco de um nível de w por h blocos, guardado em ladrilhos de 4 KB."""
    x, y = np.meshgrid(np.arange(w), np.arange(h))
    o, i, j = np.zeros_like(x), 0, 0
    for k, c in enumerate(_ORDEM[passo]):
        if c == 'x':
            o |= (x >> i & 1) << k
            i += 1
        else:
            o |= (y >> j & 1) << k
            j += 1
    return o + ((y >> j) * -(-w >> i) + (x >> i)) * (4096 // passo), 1 << i, 1 << j


def lugares(w, h, n, passo):
    """O lugar de cada bloco nos n níveis de uma textura de w por h pontos, e o tamanho dela.

    Os níveis pequenos dividem o primeiro ladrilho; depois vêm os outros, do menor para o maior.
    """
    d = [(max(w >> k, 4) // 4, max(h >> k, 4) // 4) for k in range(n)]
    _, lw, lh = _no_ladrilho(1, 1, passo)
    cw, ch = (lw // 2, lh) if lw > lh else (lw, lh // 2)
    cauda = next((k for k, (a, b) in enumerate(d) if a <= cw and b <= ch), n)
    fim, fora = 4096 if cauda < n else 0, [None] * n
    for k in range(cauda, n):
        m = 7 - (k - cauda)
        fora[k] = _no_ladrilho(*d[k], passo)[0] + (16 << m if m > 6 else m << 8) // passo
    for k in range(cauda - 1, -1, -1):
        fora[k] = _no_ladrilho(*d[k], passo)[0] + fim // passo
        fim += -(-d[k][0] // lw) * -(-d[k][1] // lh) * 4096
    return fora, fim


def comprimir(im, formato):
    """A imagem com as miniaturas até 4 por 4, na ordem do jogo, e quantas são."""
    h, w = im.shape[:2]
    n, passo = int(np.log2(min(w, h))) - 1, 16 if formato == BC3 else 8
    onde, tamanho = lugares(w, h, n, passo)
    fora = np.zeros((tamanho // passo, passo), 'u1')
    for o in onde:
        b = _blocos(im)
        fora[o.ravel()] = np.concatenate([_alfa(b), _cor(b)], 1) if formato == BC3 else _cor(b)
        im = reduzir(im, im.shape[1] // 2, im.shape[0] // 2)
    return fora.tobytes(), n


# ---------------------------------------------------------------- o arquivo

class Molde:
    """Um .zft do jogo ou de um pacote, pronto para receber malhas novas. Shell é o leitor do Bike Installer."""

    def __init__(self, dados):
        from gta6 import Shell
        self.cab = dados[:16]
        self.m = Shell(dados)
        self.v = bytearray(self.m.D)
        self.g = bytearray()
        self.secoes = [s for nivel in self.m.levels for s in nivel]
        self.niveis = self.m.levels
        self.feitas = set()
        self._texturas()

    def _u(self, t, o):
        return struct.unpack_from('<' + t, self.m.raw, o)[0]

    def _blob(self, dados, alinhar):
        self.g += bytes(-len(self.g) % alinhar)
        o = len(self.g)
        self.g += dados
        return o

    def _aponta(self, o, lugar, tamanho, passo):
        """Preenche a ficha de um bloco: quantos itens de 'passo' bytes e onde ele está."""
        struct.pack_into('<I', self.v, o + 8, -(-tamanho // passo))
        struct.pack_into('<Q', self.v, o + 24, G0 + lugar)

    def _descritor(self, material, espaco):
        """Onde está a ficha da textura embutida de um material, ou None se ela é do jogo."""
        m = self.m
        o = m.p(m.p(m.record(material) + 16) + 8 * espaco)
        if o is None or o + 192 > m.nv:
            return None
        g = self._u('Q', o + 136)
        n, w = self._u('I', o + 120), self._u('H', o + 168)
        return o + 112 if G0 <= g < G0 + len(m.G) and n and w and self._u('I', o + 116) == 0 else None

    def _texturas(self):
        """Copia para o arquivo novo as texturas que o molde traz; as que forem trocadas são gravadas de novo depois."""
        self.fichas = {}
        for i in range(self.m.nmat):
            for e in range(8):
                try:
                    o = self._descritor(i, e)
                except (struct.error, TypeError):
                    o = None
                if o is not None:
                    self.fichas[i, e] = o

    def livres(self, familia=0x5a693bbe, balde=0, espacos=(0, 3)):
        """Os materiais com texturas próprias nos espaços pedidos: cor (0) e metal/aspereza (3)."""
        m = self.m
        return [i for i in range(m.nmat) if m.u32(m.record(i)) == familia and m.raw[m.record(i) + 57] == balde
                and all((i, e) in self.fichas for e in espacos)]

    def codigo(self, material, espaco):
        """O código de nome da textura. No molde, o mesmo código traz sempre a mesma imagem, nos três arquivos da moto."""
        return self._u('Q', self.fichas[material, espaco] - 8)

    def textura(self, material, espaco, im):
        """im: imagem RGBA de 0 a 255, ou uma cor só (r, g, b[, a])."""
        o = self.fichas[material, espaco]
        formato = self.m.raw[o + 63]
        im = np.asarray(im, float)
        if im.ndim == 1:
            c = np.append(im, 255.)[:4]
            w, h = self._u('H', o + 56), self._u('H', o + 58)
            w, h = (4, 4) if formato in (BGRA, BGRA_COR) else (min(w, 16), min(h, 16))
            im = np.tile(c, (h, w, 1))
        if formato in (BGRA, BGRA_COR):
            dados, n = np.rint(im[:, :, [2, 1, 0, 3]]).astype('u1').tobytes(), 1
        elif formato in (BC1, BC3):
            dados, n = comprimir(im, formato)
        else:
            raise ValueError('formato de textura %02x não é gravado' % formato)
        struct.pack_into('<2H', self.v, o + 56, im.shape[1], im.shape[0])
        struct.pack_into('<I', self.v, o + 66, n)
        dados += bytes(-len(dados) % 4096)
        self._aponta(o, self._blob(dados, 4096), len(dados), self._u('H', o + 12))
        self.feitas.add((material, espaco))

    def imagem(self, material, espaco, nivel=0):
        """A textura embutida de um material, como imagem RGBA de 0 a 255."""
        from gtav import _bc3
        o = self.fichas[material, espaco]
        w, h, formato, n = self._u('H', o + 56), self._u('H', o + 58), self.m.raw[o + 63], self.m.raw[o + 66]
        a, t = self._u('Q', o + 24) - G0, self._u('I', o + 8) * self._u('H', o + 12)
        g = np.frombuffer(self.m.G, 'u1', t, a)
        if formato in (BGRA, BGRA_COR):
            return g[:w * h * 4].reshape(h, w, 4)[:, :, [2, 1, 0, 3]].astype(float)
        passo = 16 if formato == BC3 else 8
        b = g.reshape(-1, passo)[lugares(w, h, n, passo)[0][nivel].ravel()]
        if passo == 8:
            b = np.concatenate([np.tile(np.array([255, 255, 0, 0, 0, 0, 0, 0], 'u1'), (len(b), 1)), b], 1)
        return _bc3(b.tobytes(), max(w >> nivel, 4), max(h >> nivel, 4))

    def comum(self, s, osso=None):
        """O valor mais usado de cada canal de uma geometria do molde, só nos vértices de um osso se ele for dado."""
        q = slice(None)
        if osso is not None and osso in self.m.id and (self.m.bones_of(s) == self.m.id[osso]).any():
            q = self.m.bones_of(s) == self.m.id[osso]
        fora = {}
        for c in range(52):
            if s.w[c]:
                u, n = np.unique(self.m.raw_channel(s, c)[q], axis=0, return_counts=True)
                fora[c] = u[n.argmax()]
        return fora

    def malha(self, s, material, p, n, uv, osso, t, canais=None):
        """Grava uma malha no lugar de uma geometria. canais: {canal: um valor por vértice} além dos que saem da malha."""
        from gta6 import AXES
        N = len(p)
        if N > 65535 or t.max() >= N or s.w[POS] != 8 or s.w[OSSO] != 1:
            raise ValueError('esta geometria não aceita a malha')
        fixo = self.comum(s)
        c = {k: np.tile(v, (N, 1)) for k, v in fixo.items()}
        c.update(canais or {})
        lo, hi = p.min(0) - 1e-4, p.max(0) + 1e-4
        cab = bytearray(self.m.G[s.at:s.at + 128])
        eixo = AXES[struct.unpack_from('<I', cab, 108)[0]]
        maior = (1 << 24) - 1, (1 << 24) - 1, (1 << 16) - 1
        origem, passo = [lo[eixo[k]] for k in range(3)], [(hi - lo)[eixo[k]] / maior[k] for k in range(3)]
        struct.pack_into('<3f', cab, 96, *origem)
        struct.pack_into('<3f', cab, 112, *passo)
        a, b, d = (np.rint((p[:, eixo[k]] - np.float32(origem[k])) / np.float32(passo[k])).clip(0, maior[k]).astype(np.int64) for k in range(3))
        c[POS] = np.stack([a << 8 | b & 255, b >> 8 | d << 16], 1).astype('<u4').view('u1').reshape(N, 8)
        c[NORMAL] = normais(n).view('u1').reshape(N, 4)
        if TANGENTE in c:
            c[TANGENTE] = tangentes(p, n, uv if uv is not None else np.zeros((N, 2)), t).view('u1').reshape(N, 4)
        c[OSSO] = osso.astype('u1').reshape(N, 1)
        if uv is not None:
            c[UV] = uv.astype('<f4' if s.w[UV] == 8 else '<f2').view('u1').reshape(N, s.w[UV])
        corpo = bytearray(128)
        for k in range(52):
            if not s.w[k]:
                continue
            corpo += bytes(-len(corpo) % 4)       # fora de múltiplo de 4 o jogo lê o canal deslocado e a textura sai esticada
            o = len(corpo)
            corpo += c[k].tobytes()
            struct.pack_into('<I', self.v, s.decl + 4 * k, o)
            if s.chan[k] >= 0:
                struct.pack_into('<I', cab, 4 * s.chan[k], (o // 2) << 8 | s.head[s.chan[k]] & 255)
            else:
                raise ValueError('canal %d sem lugar no cabeçalho' % k)
        corpo[:128] = cab
        baixo = self._u('Q', s.decl + 312) & 1023
        struct.pack_into('<Q', self.v, s.decl + 312, N << 10 | baixo)
        corpo += bytes(-len(corpo) % 16)
        self._aponta(s.vb, self._blob(corpo, 16), len(corpo), self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        i = indices(p, t)
        self._aponta(ib, self._blob(i, 16), len(i), self._u('H', ib + 12))
        # a geometria repete o tamanho da malha, e é por esta cópia que o jogo sabe até onde desenhar
        ng, _, nt, nr = struct.unpack_from('<2H2I', i)
        struct.pack_into('<2HI', self.v, self.m.p(s.geo + 64) + 8, ng, nt, nr << 8 | self.m.raw[self.m.p(s.geo + 64) + 12])
        s.novo = material, lo, hi
        self.feitas.add(id(s))

    def vazia(self, s):
        """Uma geometria que não aparece: um triângulo sem área."""
        z = np.zeros((3, 3))
        b = int(np.bincount(self.m.bones_of(s)).argmax())
        self.malha(s, s.mat, z, z + [0, 0, 1], None, np.full(3, b), np.array([[0, 1, 2]]))

    def copiar(self, s):
        """Mantém uma geometria do molde como ela é."""
        n = self._u('I', s.vb + 8) * self._u('H', s.vb + 12)
        self._aponta(s.vb, self._blob(self.m.G[s.at:s.at + n], 16), n, self._u('H', s.vb + 12))
        ib = self.m.p(self.m.p(s.geo + 64))
        a, n = self._u('Q', ib + 24) - G0, self._u('I', ib + 8) * self._u('H', ib + 12)
        self._aponta(ib, self._blob(self.m.G[a:a + n], 16), n, self._u('H', ib + 12))
        p = self.m.points_of(s)
        s.novo = s.mat, p.min(0), p.max(0)
        self.feitas.add(id(s))

    def mover_osso(self, nome, para):
        """Leva um osso, com tudo que está preso nele, para outro lugar. Devolve (de, para)."""
        m = self.m
        i = m.id[nome]
        de = self.lugar(nome)
        d = np.asarray(para, float) - de
        o = m.p(m.sk + 40) + 80 * i + 16
        pai = m.parent[i]
        R = self._inv(pai)[:3, :3] if pai >= 0 else np.eye(3)
        t = np.array(struct.unpack_from('<3f', self.v, o)) + d @ R
        struct.pack_into('<3f', self.v, o, *t)
        struct.pack_into('<3f', self.v, m.p(m.sk + 56) + 64 * i + 48, *t)      # a mesma posição, na tabela de matrizes
        for k in range(len(m.bone)):
            if m.under(k, i):
                a = m.p(m.sk + 48) + 64 * k
                M = self._inv(k)
                struct.pack_into('<3f', self.v, a + 48, *(M[3, :3] - d @ M[:3, :3]))
        return de.tolist(), (de + d).tolist()

    def _inv(self, i):
        return np.array(struct.unpack_from('<16f', self.v, self.m.p(self.m.sk + 48) + 64 * i)).reshape(4, 4)

    def lugar(self, nome):
        M = self._inv(self.m.id[nome])
        return -M[3, :3] @ np.linalg.inv(M[:3, :3])

    def fechar(self):
        """O arquivo inteiro. Tudo que não foi mexido fica: texturas do molde copiadas, geometrias que sobraram vazias."""
        m = self.m
        for s in self.secoes:
            if id(s) not in self.feitas:
                self.vazia(s)
        for k, o in self.fichas.items():
            if k not in self.feitas:
                a, n = self._u('Q', o + 24) - G0, self._u('I', o + 8) * self._u('H', o + 12)
                self._aponta(o, self._blob(m.G[a:a + n], 4096), n, self._u('H', o + 12))
        for l, secoes in enumerate(self.niveis):
            if not secoes:
                continue
            lv, k = m.p(m.dr + 80 + 8 * l), 0
            for j in range(m.u16(lv + 8)):
                mo = m.p(m.p(lv) + 8 * j)
                n, caixas, mapa = m.u16(mo + 16), m.p(mo + 24), m.p(mo + 32)
                meus = secoes[k:k + n]
                k += n
                vivos = [s.novo for s in meus if (s.novo[2] - s.novo[1]).max() > .001]
                tudo = (np.min([x[1] for x in vivos], 0), np.max([x[2] for x in vivos], 0)) if vivos else (np.zeros(3), np.zeros(3))
                caixa = [tudo, *((s.novo[1], s.novo[2]) for s in meus)] if n > 1 else [tudo]
                for i, (lo, hi) in enumerate(caixa):
                    struct.pack_into('<4f4f', self.v, caixas + 32 * i, *lo, 0, *hi, 0)
                for i, s in enumerate(meus):
                    struct.pack_into('<H', self.v, mapa + 2 * i, s.novo[0])
        vivos = [s.novo for s in self.niveis[0] if (s.novo[2] - s.novo[1]).max() > .001]
        lo, hi = np.min([x[1] for x in vivos], 0), np.max([x[2] for x in vivos], 0)
        meio = (lo + hi) / 2
        struct.pack_into('<4f', self.v, m.dr + 32, *meio, float(np.linalg.norm(hi - meio)))
        struct.pack_into('<3f', self.v, m.dr + 48, *lo)
        struct.pack_into('<3f', self.v, m.dr + 64, *hi)
        self.caixa = [*map(float, lo), *map(float, hi)]
        g = bytes(self.g) + bytes(-len(self.g) % 0x10000)
        tipo, v, gg = struct.unpack_from('<3I', self.cab, 4)
        return self.cab[:4] + struct.pack('<3I', tipo, v, len(g) | gg & 15) + bytes(self.v) + g
