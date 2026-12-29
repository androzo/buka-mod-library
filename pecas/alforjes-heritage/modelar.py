"""Alforjes de couro da Heritage Softail: corpo arredondado, tampa com costura, duas fileiras de tachas, plaquinha e refletor.

Aqui a malha é nova, em vez de ser a do jogo com os vértices mudados: nova() devolve as partes e malha_nova.py grava.
O contorno e o lugar de cada detalhe foram tirados de uma foto de lado, em pixels; Y() e Z() passam para metros.
"""
import numpy as np

COURO, METAL, BRILHO = 9, 31, {1: 108, -1: 107}      # o preto brilhante é a tinta da moto, que tem um código por lado
DENTRO, FORA = .190, .398       # x da parede do lado da roda e da face de fora
TAMANHO = .9          # em relação ao desenho tirado da foto
PRESO = np.array([DENTRO, -.743, .240])       # o ponto que não sai do lugar: a parede de dentro, o meio e o alto
Y = lambda a: -1.055 + (np.asarray(a, float) - 72) * .00208
Z = lambda b: .240 - (np.asarray(b, float) - 370) * .00226

CONTORNO = [(103, 380), (140, 372), (230, 371), (325, 375), (356, 388), (371, 425), (366, 458), (346, 495), (318, 522), (280, 538), (210, 542),
            (140, 541), (104, 530), (84, 500), (74, 462), (79, 420)]
BEIRA = [(60, 431), (100, 433), (126, 439), (148, 462), (168, 473), (232, 473), (256, 460), (290, 433), (325, 423), (385, 416)]      # onde a tampa acaba
NIVEIS = {'perto': (112, 6, 11), 'médio': (64, 4, 7), 'médio 2': (36, 2, 4), 'longe': (24, 1, 3)}      # pontos no contorno, no canto e na face


ARQUIVOS = {'_hi': ['perto'], '_mid': ['médio', 'médio 2'], '': ['longe']}      # os níveis de detalhe de cada arquivo
MODELOS = 'sovereign107_rear_extras_allbk_01'       # peça do jogo de onde vêm a textura e o desgaste do couro


def modelar(modelo, nivel):
    """Nada: a malha do jogo sai inteira, em nova()."""


def curva(pontos, n, fechada=True):
    """n pontos à mesma distância numa curva suave que passa pelos pontos dados."""
    p = np.column_stack([Y([a for a, _ in pontos]), Z([b for _, b in pontos])])
    if fechada:
        q = np.concatenate([p[-1:], p, p[:2]])
    else:
        q = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    t = np.linspace(0, 1, 24, endpoint=False)[:, None]
    fora = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):      # Catmull-Rom com menos tensão, para a curva não passar do ponto
        m, k = (c - a) * .4, (d - b) * .4
        fora.append((2 * t ** 3 - 3 * t ** 2 + 1) * b + (t ** 3 - 2 * t ** 2 + t) * m + (3 * t ** 2 - 2 * t ** 3) * c + (t ** 3 - t ** 2) * k)
    x = np.concatenate(fora + [p[:1] if fechada else p[-1:]])
    s = np.append(0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1)))
    u = np.linspace(0, s[-1], n, endpoint=not fechada)
    return np.column_stack([np.interp(u, s, x[:, k]) for k in (0, 1)])


def face(q):
    """O x da face de fora: cai para dentro no alto, embaixo e atrás, como o couro moldado."""
    y, z = q.T
    fim = lambda v: np.maximum(v, 0) ** 2
    return FORA - 1.7 * fim(z - .10) - 1.3 * fim(-.02 - z) - 1.5 * fim(-.90 - y) - .8 * fim(y + .56)


def casca(contorno, raio, cantos, aneis):
    """Um corpo fechado: parede do lado da roda, lateral, canto arredondado e face de fora."""
    c = (contorno.min(0) + contorno.max(0)) / 2
    d = contorno - c
    longe = np.linalg.norm(d, axis=1, keepdims=True)
    r = raio(contorno)[:, None]
    para = lambda m: c + d * (1 - m / longe)
    L = [(para(np.full_like(r, .012)), np.full(len(d), DENTRO)), (contorno, np.full(len(d), DENTRO + .012))]
    for a in np.linspace(0, np.pi / 2, cantos + 1):
        q = para(r * (1 - np.cos(a)))
        L.append((q, face(q) - r[:, 0] * (1 - np.sin(a))))
    dentro = L[-1][0]
    for k in np.linspace(1, 0, aneis + 1)[1:-1]:
        q = c + (dentro - c) * k
        L.append((q, face(q)))
    n = len(d)
    P = np.concatenate([np.column_stack([x, q]) for q, x in L] + [[[DENTRO, *c]], [[face(c[None])[0], *c]]])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = [np.stack([np.full(n, len(P) - 2), j, i], 1)]
    for k in range(len(L) - 1):
        a, b = k * n, (k + 1) * n
        T += [np.stack([a + i, a + j, b + j], 1), np.stack([a + i, b + j, b + i], 1)]
    a = (len(L) - 1) * n
    T.append(np.stack([np.full(n, len(P) - 1), a + i, a + j], 1))
    T = np.concatenate(T)
    v = P - [(DENTRO + FORA) / 2, *c]
    if (np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * v[T].mean(1)).sum() < 0:
        T = T[:, ::-1]
    return P, T


def lisas(P, T):
    """Normais suaves: a média das faces em volta, com peso pela área."""
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, T[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def quinas(P, T):
    """Cada triângulo com os próprios vértices, para as quinas ficarem vivas."""
    Q = P[T].reshape(-1, 3)
    t = np.arange(len(Q)).reshape(-1, 3)
    n = np.cross(Q[1::3] - Q[::3], Q[2::3] - Q[::3])
    return Q, np.repeat(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12), 3, 0), t


def tampa(P, T, altura):
    """A parte da casca acima de BEIRA, levantada da superfície, e a beirada que fecha o degrau."""
    b = curva(BEIRA, 200, False)
    f = P[:, 2] - np.interp(P[:, 1], b[:, 0], b[:, 1])
    N = lisas(P, T)
    Q, M, V, corte = [], [], [], []
    for tri in T:
        poli = []
        for i, j in zip(tri, np.roll(tri, -1)):
            if f[i] >= 0:
                poli.append((P[i], N[i], False))
            if (f[i] >= 0) != (f[j] >= 0):
                k = f[i] / (f[i] - f[j])
                poli.append((P[i] + (P[j] - P[i]) * k, N[i] + (N[j] - N[i]) * k, True))
        if len(poli) < 3:
            continue
        k = len(Q)
        for p, n, _ in poli:
            n = n / np.linalg.norm(n)
            Q.append(p + n * altura)
            M.append(n)
        V += [(k, k + x, k + x + 1) for x in range(1, len(poli) - 1)]
        for x in range(len(poli)):
            y = (x + 1) % len(poli)
            if poli[x][2] and poli[y][2]:
                corte.append((k + x, k + y))
    Q, M = np.array(Q), np.array(M)
    # os vértices repetidos de triângulos vizinhos voltam a ser um só
    _, um, qual = np.unique(Q.round(6), axis=0, return_index=True, return_inverse=True)
    V = qual.reshape(-1)[np.array(V)]
    V = V[(V[:, 0] != V[:, 1]) & (V[:, 1] != V[:, 2]) & (V[:, 0] != V[:, 2])]
    a, c = (np.array(x) for x in zip(*corte))
    baixo = lambda i: Q[i] - M[i] * (altura + .003)
    quad = np.stack([Q[a], baixo(a), baixo(c), Q[c]], 1).reshape(-1, 3)
    o = 4 * np.arange(len(a))[:, None]
    lado = quinas(quad, np.concatenate([o + [0, 1, 2], o + [0, 2, 3]]))
    return (Q[um], M[um], V), lado


class Superficie:
    """Acha o ponto da casca onde um raio vindo de fora bate: eixo 0 olha de lado, eixo 2 olha de cima."""

    def __init__(self, P, T, eixo=0):
        self.e, self.o = eixo, [k for k in range(3) if k != eixo]
        self.A = P[T]
        n = np.cross(self.A[:, 1] - self.A[:, 0], self.A[:, 2] - self.A[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        fica = n[:, eixo] > .02
        self.A, self.n = self.A[fica], n[fica]

    def em(self, q):
        a, b, c = (self.A[:, k][:, self.o] for k in range(3))
        cr = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        D = cr(b - a, c - a)
        u, v = cr(q - a, c - a) / D, cr(b - a, q - a) / D
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not ok.any():
            raise ValueError('detalhe fora do alforje: %s' % q)
        h = np.where(ok, self.A[:, 0, self.e] + u * (self.A[:, 1, self.e] - self.A[:, 0, self.e]) + v * (self.A[:, 2, self.e] - self.A[:, 0, self.e]), -9)
        i = int(h.argmax())
        p = np.zeros(3)
        p[self.o], p[self.e] = q, h[i]
        return p, self.n[i]


def base_local(n, t):
    t = t - n * (t @ n)
    t /= np.linalg.norm(t)
    return t, np.cross(n, t), n


def bloco(p, eixos, tam, chanfro, afunda=.002):
    """Uma pastilha com as beiradas em rampa, apoiada na superfície."""
    a, b, n = eixos
    q = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) / 2
    baixo = p + (q * tam[:2]) @ np.array([a, b]) - n * afunda
    alto = p + (q * (np.array(tam[:2]) - 2 * chanfro)) @ np.array([a, b]) + n * tam[2]
    P = np.concatenate([baixo, alto])
    T = [[4, 5, 6], [4, 6, 7]] + [x for i in range(4) for x in ([i, (i + 1) % 4, 4 + (i + 1) % 4], [i, 4 + (i + 1) % 4, 4 + i])]
    return quinas(P, np.array(T))


def placa(sup, pontos, tam, altura, borda, n=20):
    """Uma placa alongada de pontas redondas, moldada na superfície."""
    a, b = (np.array([Y(x), Z(z)]) for x, z in pontos)
    t = (b - a) / np.linalg.norm(b - a)
    w = np.array([-t[1], t[0]])
    meio, L, H = (a + b) / 2, np.linalg.norm(b - a) / 2, tam / 2
    g = np.linspace(0, 2 * np.pi, n, endpoint=False) + np.pi / n
    forma = lambda e: np.column_stack([np.sign(np.cos(g)) * abs(np.cos(g)) ** .35 * (L - e), np.sign(np.sin(g)) * abs(np.sin(g)) ** .6 * (H - e)])
    P = []
    for e, h in ((0, -.002), (0, altura * .6), (borda, altura)):
        for u, v in forma(e):
            p, m = sup.em(meio + t * u + w * v)
            P.append(p + [h, 0, 0])
    p, m = sup.em(meio)
    P.append(p + [altura, 0, 0])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = [np.stack([k * n + i, k * n + j, (k + 1) * n + j], 1) for k in (0, 1)] + [np.stack([k * n + i, (k + 1) * n + j, (k + 1) * n + i], 1) for k in (0, 1)]
    T = np.concatenate(T + [np.stack([2 * n + i, 2 * n + j, np.full(n, 3 * n)], 1)])
    P = np.array(P)
    if np.cross(P[T[-1, 1]] - P[T[-1, 0]], P[T[-1, 2]] - P[T[-1, 0]])[0] < 0:
        T = T[:, ::-1]
    return quinas(P, T)


def costura(sup, linha, largura=.0042, altura=.0016):
    """Um filete de couro por cima da superfície."""
    p, m = (np.array(x) for x in zip(*(sup.em(q) for q in linha)))
    d = np.gradient(p, axis=0)
    w = np.cross(m, d)
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    P = np.concatenate([p + w * largura / 2 - m * .0006, p + m * altura, p - w * largura / 2 - m * .0006])
    n = len(p)
    i = np.arange(n - 1)
    T = np.concatenate([np.stack(x, 1) for k in (0, n) for x in ((k + i, k + n + i, k + n + i + 1), (k + i, k + n + i + 1, k + i + 1))])
    if (np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * m[T[:, 0] % n]).sum() < 0:
        T = T[:, ::-1]
    return P, lisas(P, T), T


def tranca(sup, centro, raio, n):
    """O fecho redondo no alto da tampa: um aro e o miolo mais baixo."""
    p, m = sup.em(np.array(centro))
    a, b, m = base_local(m, np.array([0., 1, 0]))
    g = np.linspace(0, 2 * np.pi, n, endpoint=False)
    roda = np.cos(g)[:, None] * a + np.sin(g)[:, None] * b
    P = np.concatenate([p + roda * raio * k + m * h for k, h in ((1, -.004), (.95, .004), (.72, .004), (.66, .001))] + [[p + m * .001]])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = np.concatenate([np.stack(x, 1) for k in range(3) for x in ((k * n + i, k * n + j, (k + 1) * n + j), (k * n + i, (k + 1) * n + j, (k + 1) * n + i))]
                       + [np.stack([3 * n + i, 3 * n + j, np.full(n, 4 * n)], 1)])
    return quinas(P, T)


def nova(nivel):
    """As partes dos dois lados: (vértices, normais, triângulos, código do acabamento)."""
    n, cantos, aneis = NIVEIS[nivel]
    tras, frente = Y(74), Y(371)

    def raio(q):
        s = lambda v, a, b: np.clip((v - a) / (b - a), 0, 1)
        t = s(q[:, 0], tras + .09, tras)
        return .030 + .030 * t * t * (3 - 2 * t) + .014 * s(q[:, 0], frente - .06, frente)

    P, T = casca(curva(CONTORNO, n), raio, cantos, aneis)
    de_cima, beira = tampa(P, T, .008)
    partes = [(P, lisas(P, T), T, COURO), (*de_cima, COURO), (*beira, COURO)]
    if nivel in ('perto', 'médio'):
        P, T = np.concatenate([P, de_cima[0]]), np.concatenate([T, de_cima[2] + len(P)])
        lado, cima = Superficie(P, T), Superficie(P, T, 2)
        k = 3 if nivel == 'perto' else 1
        for linha in ([(97, 392), (125, 386), (230, 385), (330, 388), (350, 396)], [(90, 420), (150, 421), (250, 420), (310, 411), (356, 408)],
                      [(96, 446), (88, 478), (106, 520)], [(330, 432), (322, 470), (288, 524)]):
            partes.append((*costura(lado, curva(linha, 9 * k + 1, False)), COURO))
        partes.append((*costura(lado, curva([(a, b - 5) for a, b in BEIRA[1:-1]], 24 * k + 1, False), .0095, .0036), COURO))
        for altura, de, ate, quantas in ((397, 106, 272, 17), (409, 111, 267, 16)):
            for x in np.linspace(de, ate, quantas):
                p, m = lado.em(np.array([Y(x), Z(altura)]))
                partes.append((*bloco(p, base_local(m, np.array([0., 1, 0])), (.0155, .0078, .0055), .0018), 'brilho'))
        partes.append((*placa(lado, ((160, 455), (232, 455)), .030, .004, .002), 'brilho'))
        partes.append((*placa(lado, ((166, 451), (226, 451)), .0045, .0062, .001, 12), METAL))
        partes.append((*placa(lado, ((170, 459), (222, 459)), .0045, .0062, .001, 12), METAL))
        partes.append((*placa(lado, ((184, 455), (208, 455)), .019, .0070, .002, 12), METAL))
        partes.append((*placa(lado, ((96, 492), (143, 492)), .035, .004, .003), METAL))
        partes.append((*placa(lado, ((100, 492), (139, 492)), .026, .0065, .002), 'brilho'))
        partes.append((*tranca(cima, (.285, Y(232)), .021, 20 if nivel == 'perto' else 10), METAL))
    fora = []
    for lado in (1, -1):
        for P, N, T, z in partes:
            P = PRESO + (P - PRESO) * TAMANHO
            fora.append((P * [lado, 1, 1], N * [lado, 1, 1], T[:, ::lado], BRILHO[lado] if z == 'brilho' else z))
    return fora