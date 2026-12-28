"""Mata-cachorro no formato das Harley Heritage para a Sovereign.

O tubo sai alto de trás do garfo, desce reto perto do quadro, dobra em 90 graus num trecho horizontal, onde o piloto
descansa o pé, desce de novo, volta reto por baixo e dobra em 90 graus para trás até o quadro. Visto de lado, ele é reto de cima até embaixo.
Ele faz parte do modelo principal da moto. Só o tubo dele muda; o meio da barra fica no lugar, e as pontas chegam no mesmo ponto do quadro.
"""
import numpy as np

from malha import varrer

# linha central do lado direito, do meio da barra de cima até a ponta de baixo: um ponto em cada anel de vértices do tubo
TUBO = [(0, .494, .1478), (.2523, .494, .1478), (.2744, .4947, .1443), (.2936, .4968, .1346), (.3087, .500, .1198),
        (.3187, .504, .101), (.3222, .5086, .0794), (.3222, .5304, -.0222), (.3222, .5521, -.1237), (.3199, .5541, -.1462),
        (.3134, .551, -.1668), (.3035, .5431, -.1845), (.2908, .5312, -.1978), (.2762, .5157, -.2055), (.2331, .468, -.218),
        (.2143, .4504, -.2221), (.193, .4356, -.2246), (.1698, .4238, -.2256), (.095, .3933, -.2256)]
TUBO_NOVO = [(0, .494, .1478), (.138, .494, .1478), (.163, .4935, .139), (.176, .492, .116), (.179, .489, .085),
             (.183, .4836, .004), (.1915, .482, -.0195), (.2145, .4813, -.028), (.325, .4813, -.028), (.350, .4806, -.038),
             (.360, .4788, -.063), (.361, .4713, -.166), (.350, .4695, -.195), (.323, .469, -.2095), (.140, .468, -.2235),
             (.1185, .460, -.2245), (.110, .440, -.2252), (.110, .3765, -.2256), (.110, .375, -.2256)]


def tubo(modelo):
    """A parte do modelo e os vértices do mata-cachorro: o único tubo que atravessa a moto na frente do motor."""
    achados = []
    for p in modelo.partes:
        for k in p.soltas():
            lo, hi = p.pontos[k].min(0), p.pontos[k].max(0)
            if .29 < hi[0] < .36 and -.36 < lo[0] < -.29 and lo[1] > .36 and hi[1] < .60 and -.26 < lo[2] < -.2 and .1 < hi[2] < .18:
                achados.append((p, k))
    if len(achados) != 1:
        raise ValueError('esperava um mata-cachorro no modelo e achei %d' % len(achados))
    return achados[0]


def dobrar(p, tampa):
    lado = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    p = p * lado
    n = varrer(p, TUBO, TUBO_NOVO, anel=.0045)
    # a ponta agora chega no quadro de frente, encostada na lateral dele: o último anel encolhe e fecha o tubo
    if tampa:
        ponta = (p[:, 0] < .11) & (p[:, 2] < -.2)
        n[ponta] = TUBO_NOVO[-1] + (n[ponta] - TUBO_NOVO[-1]) * .15
    return n * lado


def modelar(modelo, nivel):
    parte, k = tubo(modelo)
    parte.deformar(lambda p: dobrar(p, nivel != 'longe'), k)
