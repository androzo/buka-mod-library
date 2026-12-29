"""Lê e altera um modelo do jogo convertido pelo vicerpf (.glb).

O vicerpf devolve ao jogo só as posições, as normais e as coordenadas de textura. Por isso o número de vértices, os
triângulos, os materiais e os ossos nunca mudam aqui.
Eixos: x para a direita, y para a frente, z para cima, em metros, como no jogo. O .glb do vicerpf tem y para cima e z para
trás; a troca é feita aqui, na leitura e na gravação.
"""
import json
import struct

import numpy as np

TIPOS = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
LARGURA = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def do_glb(v):
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype(float)


def para_glb(v):
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)


class Parte:
    """Um pedaço do modelo, com um só material."""

    def __init__(self, modelo, prim):
        self.modelo, self.prim = modelo, prim
        self.material = prim.get('material', 0)
        self.geometria = prim.get('extras', {}).get('vicerpf', {}).get('geometry')

    def _ler(self, nome):
        i = self.prim['attributes'].get(nome)
        return None if i is None else self.modelo.vetor(i)

    @property
    def pontos(self):
        return do_glb(self._ler('POSITION'))

    @pontos.setter
    def pontos(self, p):
        self.modelo.gravar(self.prim['attributes']['POSITION'], para_glb(p), limites=True)

    @property
    def normais(self):
        n = self._ler('NORMAL')
        return None if n is None else do_glb(n)

    @normais.setter
    def normais(self, n):
        self.modelo.gravar(self.prim['attributes']['NORMAL'], para_glb(n))

    @property
    def uv(self):
        return self._ler('TEXCOORD_0')

    @property
    def triangulos(self):
        return self.modelo.vetor(self.prim['indices']).reshape(-1, 3).astype(np.int64)

    @property
    def ossos(self):
        """O nome do osso que mais puxa cada vértice, ou None se a parte não está presa a ossos."""
        j, w = self._ler('JOINTS_0'), self._ler('WEIGHTS_0')
        if j is None:
            return None
        nos, juntas = self.modelo.json['nodes'], self.modelo.json['skins'][0]['joints']
        nomes = np.array([nos[n].get('name', str(n)) for n in juntas])
        return nomes[j[np.arange(len(j)), 0 if w is None else w.argmax(1)]]

    def soltas(self):
        """Peças soltas: uma lista de máscaras de vértices, uma para cada pedaço que não encosta nos outros."""
        _, w = np.unique(np.round(self.pontos * 20000).astype(np.int64), axis=0, return_inverse=True)
        w = w.ravel()
        t = w[self.triangulos]
        r = np.arange(w.max() + 1)
        while True:
            m, n = r[t].min(1), r.copy()
            for k in range(3):
                np.minimum.at(n, t[:, k], m)
            n = n[n]
            if (n == r).all():
                return [r[w] == c for c in np.unique(r[w])]
            r = n

    def deformar(self, f, quais=None):
        """Move os vértices (todos, ou só os da máscara) com f(pontos) -> pontos e gira as normais com a superfície."""
        P, N = self.pontos, self.normais
        k = np.ones(len(P), bool) if quais is None else quais
        a = P[k]
        if not len(a):
            return
        if N is not None:
            n, h = N[k], 1e-4
            J = np.stack([(f(a + h * e) - f(a - h * e)) / (2 * h) for e in np.eye(3)], 2)
            # a normal segue a matriz dos cofatores, que também serve quando a peça é achatada
            C = np.stack([np.cross(J[:, 1], J[:, 2]), np.cross(J[:, 2], J[:, 0]), np.cross(J[:, 0], J[:, 1])], 1)
            novo = np.einsum('nij,nj->ni', C, n)
            t = np.linalg.norm(novo, axis=1, keepdims=True)
            N[k] = np.where(t > 1e-9, novo / np.where(t > 1e-9, t, 1), n)
            self.normais = N
        P[k] = f(a)
        self.pontos = P


class Modelo:
    def __init__(self, dados):
        if dados[:4] != b'glTF':
            raise ValueError('não é um arquivo .glb')
        n = struct.unpack_from('<I', dados, 12)[0]
        self.json = json.loads(dados[20:20 + n])
        tam = struct.unpack_from('<I', dados, 20 + n)[0]
        self.bin = bytearray(dados[28 + n:28 + n + tam])
        self.partes = [Parte(self, p) for m in self.json['meshes'] for p in m['primitives']]

    @classmethod
    def abrir(cls, caminho):
        with open(caminho, 'rb') as f:
            return cls(f.read())

    def _lugar(self, i):
        a = self.json['accessors'][i]
        v = self.json['bufferViews'][a['bufferView']]
        if 'sparse' in a or v.get('byteStride'):
            raise ValueError('modelo com uma organização que esta ferramenta não conhece')
        return a, v.get('byteOffset', 0) + a.get('byteOffset', 0), np.dtype(TIPOS[a['componentType']]), LARGURA[a['type']]

    def vetor(self, i):
        a, o, t, w = self._lugar(i)
        return np.frombuffer(self.bin, t, a['count'] * w, o).reshape(a['count'], w).copy()

    def gravar(self, i, valores, limites=False):
        a, o, t, w = self._lugar(i)
        v = np.asarray(valores, dtype=t)
        if v.shape != (a['count'], w):
            raise ValueError('o número de vértices não pode mudar: eram %d, vieram %s' % (a['count'], v.shape))
        if not np.isfinite(v).all():
            raise ValueError('há posições inválidas (infinito ou NaN)')
        self.bin[o:o + v.nbytes] = v.tobytes()
        if limites:
            a['min'], a['max'] = [float(x) for x in v.min(0)], [float(x) for x in v.max(0)]

    def imagem(self, material):
        """Nome e PNG da textura de cor de um material, ou (None, None)."""
        t = self.json['materials'][material].get('pbrMetallicRoughness', {}).get('baseColorTexture')
        if t is None:
            return None, None
        i = self.json['images'][self.json['textures'][t['index']]['source']]
        v = self.json['bufferViews'][i['bufferView']]
        o = v.get('byteOffset', 0)
        return i['name'], bytes(self.bin[o:o + v['byteLength']])

    @property
    def caixa(self):
        p = np.concatenate([x.pontos for x in self.partes])
        return p.min(0), p.max(0)

    def ossos(self):
        """Nome e posição de cada osso, com o modelo em repouso."""
        r = {}
        for s in self.json.get('skins', []):
            inv = self.vetor(s['inverseBindMatrices']).reshape(-1, 4, 4).astype(float)
            for j, m in zip(s['joints'], inv):
                r[self.json['nodes'][j].get('name', str(j))] = do_glb(np.linalg.inv(m)[3:, :3])[0]
        return r

    def deformar(self, f):
        """Aplica f a todas as partes. Veja Parte.deformar."""
        for p in self.partes:
            p.deformar(f)

    def bytes(self):
        j = json.dumps(self.json, ensure_ascii=False, separators=(',', ':')).encode()
        j += b' ' * (-len(j) % 4)
        b = bytes(self.bin) + b'\0' * (-len(self.bin) % 4)
        return (struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(b)) + struct.pack('<I4s', len(j), b'JSON') + j
                + struct.pack('<I4s', len(b), b'BIN\0') + b)


def suave(x, a, b):
    """0 antes de a, 1 depois de b, com passagem suave."""
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def curva(pontos, n=60):
    """Linha suave que passa pelos pontos (Catmull-Rom), com n passos em cada trecho."""
    c = np.asarray(pontos, float)
    c = np.concatenate([[2 * c[0] - c[1]], c, [2 * c[-1] - c[-2]]])
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    r = [.5 * (2 * b + (d - a) * t + (2 * a - 5 * b + 4 * d - e) * t ** 2 + (3 * b - a - 3 * d + e) * t ** 3)
         for a, b, d, e in zip(c[:-3], c[1:-2], c[2:-1], c[3:])]
    return np.concatenate(r + [c[-2:-1]])


def eixos(t):
    """Dois eixos perpendiculares a cada direção da linha, levados de um ponto ao outro sem girar em volta dela."""
    t = t / np.linalg.norm(t, axis=1, keepdims=True)
    x = np.cross(t[0], np.eye(3)[np.abs(t[0]).argmin()])
    r = [x / np.linalg.norm(x)]
    for d in t[1:]:
        x = r[-1] - d * (r[-1] @ d)
        r.append(x / np.linalg.norm(x))
    return t, np.array(r), np.cross(t, r)


def varrer(pontos, velha, nova, corte=0, anel=0):
    """Leva um tubo da linha central velha para a nova sem mudar a grossura.

    As duas linhas têm o mesmo número de pontos, e cada ponto de uma corresponde ao da outra. Onde as duas têm a mesma
    direção, a peça só anda; fora das pontas, ela anda junto com a ponta.

    corte: para um tubo do lado direito que encontra o seu espelho em x = 0, mesmo em diagonal. O penúltimo ponto das
    linhas fica em x = 0, e a emenda diagonal vai virando reta nos últimos `corte` metros de x.

    anel: junta num anel só os vértices que estão a menos de `anel` metros um do outro ao longo do tubo, e move cada anel
    inteiro, sem torcer em relação ao vizinho. Só serve para tubo redondo que começa na mesma direção nas duas linhas.
    """
    A, B = curva(velha), curva(nova)
    ta, tb = np.gradient(A, axis=0), np.gradient(B, axis=0)
    P = np.asarray(pontos, float)
    d, e = A[:-1], A[1:] - A[:-1]
    u = np.clip(np.einsum('nmk,mk->nm', P[:, None] - d, e) / (e ** 2).sum(1), 0, 1)
    i = np.linalg.norm(P[:, None] - d - u[..., None] * e, axis=2).argmin(1)
    u = u[np.arange(len(P)), i][:, None]
    entre = lambda X: X[i] * (1 - u) + X[i + 1] * u
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(e, axis=1))])
    if anel:
        t = entre(s[:, None])[:, 0]
        o = np.argsort(t)
        g = np.empty(len(t), int)
        g[o] = np.concatenate([[0], np.cumsum(np.diff(t[o]) > anel)])
        t = np.interp((np.bincount(g, t) / np.bincount(g))[g], s, np.arange(len(s)))
        i = np.minimum(t.astype(int), len(A) - 2)
        u = (t - i)[:, None]
    a, v = entre(ta), P - entre(A)
    if corte:
        fim = len(A) - 1 - (len(A) - 1) // (len(velha) - 1)
        inclina = np.maximum(-a[:, 0] / np.linalg.norm(a, axis=1), .2)
        t = np.minimum(entre(s[:, None])[:, 0] - v[:, 0] / inclina * (1 - suave(P[:, 0], 0, corte)), s[fim])
        t = np.interp(t, s, np.arange(len(s)))
        i = np.minimum(t.astype(int), len(A) - 2)
        u = (t - i)[:, None]
    if anel:
        return entre(B) + sum((v * entre(x)).sum(1, keepdims=True) * entre(y) for x, y in zip(eixos(ta), eixos(tb)))
    b = entre(tb)
    a, b = a / np.linalg.norm(a, axis=1, keepdims=True), b / np.linalg.norm(b, axis=1, keepdims=True)
    # menor giro que leva a direção a até a direção b (Rodrigues)
    w = np.cross(a, b)
    c = (a * b).sum(1, keepdims=True)
    v = v * c + np.cross(w, v) + w * (w * v).sum(1, keepdims=True) / (1 + c)
    return entre(B) + v
