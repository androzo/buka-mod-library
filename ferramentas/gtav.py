"""Lê modelos (.yft) e texturas (.ytd) soltos do GTA V, para trazer malhas para o GTA VI.

x para a direita, y para a frente, z para cima, em metros: os mesmos eixos das ferramentas do VI.
"""
import struct
import zlib
from pathlib import Path

import numpy as np

LARGURA = {1: 4, 2: 4, 3: 8, 5: 8, 6: 12, 7: 16, 8: 4, 9: 4, 10: 4, 14: 4, 15: 4}


def _tamanho(f):
    soma = ((f >> 27 & 1) + ((f >> 26 & 1) << 1) + ((f >> 25 & 1) << 2) + ((f >> 24 & 1) << 3) + ((f >> 17 & 127) << 4)
            + ((f >> 11 & 63) << 5) + ((f >> 7 & 15) << 6) + ((f >> 5 & 3) << 7) + ((f >> 4 & 1) << 8))
    return soma * (0x200 << (f & 15))


class Recurso:
    def __init__(self, arquivo):
        b = Path(arquivo).read_bytes()
        if b[:4] != b'RSC7':
            raise ValueError('%s não é um arquivo solto do GTA V' % arquivo)
        self.r = zlib.decompressobj(-15).decompress(b[16:])
        self.meio = _tamanho(struct.unpack_from('<I', b, 8)[0])

    def u(self, t, o):
        return struct.unpack_from('<' + t, self.r, o)[0]

    def p(self, o):
        q = self.u('Q', o)
        return q & 0xfffffff if q >> 28 == 5 else self.meio + (q & 0xfffffff) if q >> 28 == 6 else None

    def texto(self, o):
        return '' if o is None else self.r[o:self.r.index(b'\0', o)].decode('latin1')


class Moto(Recurso):
    """O modelo principal de um .yft."""

    def __init__(self, arquivo):
        super().__init__(arquivo)
        self.d = self.p(0x30)

    def ossos(self):
        """nome -> posição no mundo."""
        k = self.p(self.d + 0x18)
        b = self.p(k + 0x20)
        nomes, mundo = [], []
        for i in range(self.u('H', k + 0x5e)):
            o = b + 0x50 * i
            x, y, z, w = struct.unpack_from('<4f', self.r, o)
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            T = np.array(struct.unpack_from('<3f', self.r, o + 0x10))
            pai = self.u('h', o + 0x32)
            if 0 <= pai < i:
                R, T = mundo[pai][0] @ R, mundo[pai][1] + mundo[pai][0] @ T
            nomes.append(self.texto(self.p(o + 0x38)).lower())
            mundo.append((R, T))
        return nomes, [t for _, t in mundo]

    def materiais(self):
        """Os nomes das texturas de cada material."""
        g = self.p(self.d + 0x10)
        fora = []
        for i in range(self.u('H', g + 0x18)):
            h = self.p(self.p(g + 0x10) + 8 * i)
            ps = self.p(h)
            fora.append([self.texto(self.p(q + 0x28)).lower() for k in range(self.r[h + 0x10])
                         if self.r[ps + 16 * k] == 0 and (q := self.p(ps + 16 * k + 8))])
        return fora

    def partes(self):
        """Uma parte por geometria do nível mais detalhado: material, pontos, normais, UV, osso de cada vértice e triângulos."""
        h = self.p(self.d + 0x50)
        for i in range(self.u('H', h + 8)):
            mo = self.p(self.p(h) + 8 * i)
            mapa = self.p(mo + 0x20)
            for j in range(self.u('H', mo + 0x10)):
                g = self.p(self.p(mo + 8) + 8 * j)
                vb, ib = self.p(g + 0x18), self.p(g + 0x38)
                passo, n = self.u('H', vb + 8), self.u('I', vb + 0x18)
                info = self.p(vb + 0x30)
                quais, tipos = self.u('I', info), self.u('Q', info + 8)
                v = np.frombuffer(self.r, 'u1', n * passo, self.p(vb + 0x10)).reshape(n, passo)
                c, o = {}, 0
                for k in range(16):
                    if quais >> k & 1:
                        w = LARGURA[tipos >> 4 * k & 15]
                        c[k] = v[:, o:o + w].copy()
                        o += w
                if o != passo or c[3].shape[1] < 12:
                    raise ValueError('geometria com uma organização que esta ferramenta não conhece')
                uv = c[6].view('<f4').astype(float) if 6 in c else np.zeros((n, 2))
                uv[~(np.abs(uv) < 200).all(1)] = 0        # os exportadores marcam com valores enormes o que não tem UV
                yield dict(material=self.u('H', mapa + 2 * j), p=c[0].view('<f4').astype(float), n=c[3].view('<f4')[:, :3].astype(float), uv=uv,
                           osso=c[2][np.arange(n), c[1].argmax(1)].astype(int),
                           t=np.frombuffer(self.r, '<u2', self.u('I', ib + 8), self.p(ib + 0x10)).reshape(-1, 3).astype(np.int64))


def _bc3(dados, w, h):
    b = np.frombuffer(dados, 'u1', (w // 4) * (h // 4) * 16).reshape(-1, 16)
    c = b[:, 8:12].copy().view('<u2').astype(int)
    indice = b[:, 12:16].copy().view('<u4')[:, 0].astype(np.int64)
    cor = lambda x: np.stack([(x >> 11) * 255 / 31, (x >> 5 & 63) * 255 / 63, (x & 31) * 255 / 31], 1)
    p, q = cor(c[:, 0]), cor(c[:, 1])
    paleta = np.stack([p, q, (2 * p + q) / 3, (p + 2 * q) / 3], 1)
    rgb = paleta[np.arange(len(b))[:, None], indice[:, None] >> 2 * np.arange(16) & 3]
    a0, a1 = b[:, 0].astype(float), b[:, 1].astype(float)
    ai = sum(b[:, 2 + k].astype(np.int64) << 8 * k for k in range(6))
    T = np.stack([a0, a1] + [np.where(a0 > a1, ((7 - k) * a0 + k * a1) / 7, ((5 - k) * a0 + k * a1) / 5 if k < 5 else (0 if k == 5 else 255))
                             for k in range(1, 7)], 1)
    alfa = np.take_along_axis(T, ai[:, None] >> 3 * np.arange(16) & 7, 1)
    x = np.concatenate([rgb, alfa[:, :, None]], 2)
    return x.reshape(h // 4, w // 4, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)


def texturas(arquivo):
    """nome -> função que devolve a imagem (altura, largura, RGBA de 0 a 255)."""
    r = Recurso(arquivo)
    lista = r.p(0x30)
    fora = {}
    for i in range(r.u('H', 0x38)):
        t = r.p(lista + 8 * i)
        w, h, passo, formato, o = r.u('H', t + 0x50), r.u('H', t + 0x52), r.u('H', t + 0x56), r.r[t + 0x58:t + 0x5c], r.p(t + 0x70)

        def abrir(w=w, h=h, passo=passo, formato=formato, o=o):
            if formato == b'DXT5':
                return _bc3(r.r[o:o + w * h], w, h)
            if formato == b'DXT1':
                b = np.zeros((w * h // 16, 16), 'u1')
                b[:, :2] = 255
                b[:, 8:] = np.frombuffer(r.r, 'u1', w * h // 2, o).reshape(-1, 8)
                return _bc3(b.tobytes(), w, h)
            if formato == b'\x15\0\0\0':
                return np.frombuffer(r.r, 'u1', passo * h, o).reshape(h, passo)[:, :4 * w].reshape(h, w, 4)[:, :, [2, 1, 0, 3]].astype(float)
            raise ValueError('formato de textura %r não é lido' % formato)
        fora[r.texto(r.p(t + 0x28)).lower()] = abrir
    return fora
