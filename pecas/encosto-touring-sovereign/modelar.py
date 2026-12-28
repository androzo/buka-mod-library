"""Encosto de garupa com almofada grande e bagageiro reto para a Sovereign, a partir do sissybar_allbk_02.

A malha é a mesma do jogo, com outra forma:
- o arco pontudo vira um arco estreito de topo redondo, com as pernas em S;
- a almofada triangular vira uma grande, arredondada em cima;
- o tubo do bagageiro vira a moldura, e as quatro barras viram a travessa da frente, duas ripas e a chapa do arco;
- as quatro braçadeiras das barras viram o medalhão da chapa, e os parafusos delas prendem a chapa.
"""
import numpy as np

from malha import varrer

SOBE = np.array([0, -.19, .98]) / np.hypot(.19, .98)      # inclinação do arco e da almofada
FRENTE = np.array([0, SOBE[2], -SOBE[1]])
X = np.array([1., 0, 0])


def reclinado(x, z):
    """Um ponto do arco novo, na altura z."""
    return x, -.917 - .194 * (z - .362), z


# linha central do lado direito
ARCO = [(.130, -.900, .262), (.123, -.902, .285), (.112, -.906, .305), (.099, -.911, .325), (.090, -.915, .345),
        (.030, -.963, .545), (.022, -.975, .570), (.0145, -.990, .590), (.0075, -1.008, .607), (0, -1.029, .624), (-.012, -1.060, .650)]
ARCO_NOVO = [(.130, -.900, .262), (.126, -.901, .285), (.112, -.906, .312), (.096, -.912, .337), (.086, -.917, .362)] + [
    reclinado(*p) for p in [(.084, .550), (.079, .590), (.063, .621), (.036, .643), (0, .650), (-.036, .643)]]
TUBO = [(0, -1.049, .182), (.060, -1.049, .182), (.090, -1.045, .182), (.112, -1.034, .182), (.126, -1.012, .182),
        (.131, -.985, .182), (.131, -.940, .182), (.130, -.900, .182)]
TUBO_NOVO = [(0, -1.195, .203), (.085, -1.195, .203), (.112, -1.190, .203), (.132, -1.176, .203), (.143, -1.152, .203),
             (.146, -1.120, .203), (.146, -.985, .203), (.136, -.900, .184)]

# perfil de fábrica das barras do bagageiro: posição de trás para a frente, altura de baixo e de cima
PERFIL = np.array([(0, .180, .195), (.04, .1805, .205), (.13, .181, .209), (.30, .182, .217), (.52, .185, .224),
                   (.65, .186, .227), (.73, .202, .228), (.87, .216, .229), (1, .223, .227)])

MEIA_LARGURA, MEIA_ALTURA, GROSSURA = .155, .135, 1.9
ALMOFADA = np.array([0, -.897, .545])
CHAPA = np.array(reclinado(0, .515))
# cantos: direção na almofada triangular -> direção na nova, em graus
GIRO = ([-90, -57, -52, -48, -44, -41, 14, 78, 83, 87, 90], [-90, -62, -52, -43, -34, -25, 6, 32, 48, 67, 90])


def espelhado(velha, nova, corte=0):
    def f(p):
        lado = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
        return varrer(p * lado, velha, nova, corte) * lado
    return f


def barra(q, centro, comprido, largo, alto, medidas):
    """Leva uma barra do bagageiro para uma caixa reta com os três eixos dados. medidas: comprimento, largura, altura."""
    lo, hi = q.min(0), q.max(0)

    def f(p):
        s = (p[:, 1] - lo[1]) / (hi[1] - lo[1])
        b, c = np.interp(s, PERFIL[:, 0], PERFIL[:, 1]), np.interp(s, PERFIL[:, 0], PERFIL[:, 2])
        t = np.clip((p[:, 2] - (b + c) / 2) / (c - b) * 2.5, -.5, .5)     # faces planas em cima e embaixo
        u = (p[:, 0] - (lo[0] + hi[0]) / 2) / (hi[0] - lo[0])
        return centro + np.outer((s - .5) * medidas[0], comprido) + np.outer(u * medidas[1], largo) + np.outer(t * medidas[2], alto)
    return f


def meia_lua(q, raio, giro):
    """Meia braçadeira deitada na chapa: metade do medalhão."""
    lo, hi = q.min(0), q.max(0)

    def f(p):
        y, z = (p[:, 1] - (lo[1] + hi[1]) / 2) / (hi[1] - lo[1]) * 2, (p[:, 2] - lo[2]) / (hi[2] - lo[2])
        n = (p[:, 0] - (lo[0] + hi[0]) / 2) / (hi[0] - lo[0])
        return CHAPA + np.outer(-y * raio * giro, X) + np.outer(z * raio * giro, SOBE) + np.outer(n * .011, FRENTE)
    return f


def parafuso(q, x):
    meio = (q.min(0) + q.max(0)) / 2

    def f(p):
        v = p - meio
        return CHAPA + [x, 0, 0] - FRENTE * .005 + np.outer(v[:, 0], X) + np.outer(v[:, 2], FRENTE) - np.outer(v[:, 1], SOBE)
    return f


def almofada(pontos):
    meio = np.array([0, -.921, .498])

    def plano(p):
        v = p - meio
        return np.abs(v[:, 0]), v @ SOBE, v @ FRENTE

    # contorno de fábrica: até onde a almofada vai em cada direção
    u, v, w0 = plano(pontos)
    centro_w = (w0.min() + w0.max()) / 2
    graus = np.linspace(-90, 90, 181)
    d = np.radians(graus)
    apoio = np.max(np.cos(d)[:, None] * u + np.sin(d)[:, None] * v, 1)
    cos = np.cos(d[:, None] - d[None])
    raio = np.min(np.where(cos > .05, apoio[None] / np.where(cos > .05, cos, 1), np.inf), 1)

    def f(p):
        u, v, w = plano(p)
        dentro = np.hypot(u, v) / np.interp(np.degrees(np.arctan2(v, u)), graus, raio)
        b = np.radians(np.interp(np.degrees(np.arctan2(v, u)), *GIRO))
        n = np.interp(np.sin(b), [-.4, .4], [3.6, 2.6])     # embaixo mais quadrada, em cima mais redonda
        r = dentro * ((np.abs(np.cos(b)) / MEIA_LARGURA) ** n + (np.abs(np.sin(b)) / MEIA_ALTURA) ** n) ** (-1 / n)
        x = r * np.cos(b) * np.where(p[:, 0] < 0, -1., 1.)
        return ALMOFADA + np.outer(x, X) + np.outer(r * np.sin(b), SOBE) + np.outer((w - centro_w) * GROSSURA, FRENTE)
    return f


def modelar(modelo, nivel):
    metal, estofado = modelo.partes
    P = metal.pontos
    barras, bracadeiras, parafusos = [], [], []
    for k in metal.soltas():
        q = P[k]
        t, meio = np.ptp(q, 0), (q.min(0) + q.max(0)) / 2
        if t[2] > .3:
            metal.deformar(espelhado(ARCO, ARCO_NOVO, .035), k)
        elif t[0] > .25:
            metal.deformar(espelhado(TUBO, TUBO_NOVO), k)
        elif t[1] > .2 and abs(meio[0]) < .08:
            barras.append((meio[0], k))
        elif abs(meio[0]) < .08 and t[1] > .03:
            bracadeiras.append((meio[0], k))
        elif abs(meio[0]) < .08:
            parafusos.append((meio[0], k))
    por_x = lambda l: [k for _, k in sorted(l, key=lambda i: i[0])]
    Y, Z = np.array([0, 1., 0]), np.array([0, 0, 1.])
    # (centro, eixos do comprimento, da largura e da altura, medidas); os eixos são sempre um giro, nunca um espelho
    destinos = [((0, -.930, .203), -X, Y, Z, (.284, .022, .018)),
                ((-.050, -1.062, .206), Y, X, Z, (.262, .030, .011)),
                ((.050, -1.062, .206), Y, X, Z, (.262, .030, .011)),
                (CHAPA, -X, FRENTE, SOBE, (.166, .006, .042))]
    for k, (centro, *resto) in zip(por_x(barras), destinos):
        metal.deformar(barra(P[k], np.array(centro), *resto), k)
    for k, (raio, giro) in zip(por_x(bracadeiras), [(.041, 1), (.041, -1), (.026, 1), (.026, -1)]):
        metal.deformar(meia_lua(P[k], raio, giro), k)
    for k, x in zip(por_x(parafusos), [-.058, 0, .012, .058]):
        metal.deformar(parafuso(P[k], x), k)
    estofado.deformar(almofada(estofado.pontos))
