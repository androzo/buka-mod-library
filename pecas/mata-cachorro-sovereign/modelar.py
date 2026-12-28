"""Mata-cachorro estilo touring para a Sovereign: mais largo, com cantos de raio grande e pernas levemente abertas.

Ele faz parte do modelo principal da moto. Só o tubo dele muda; a barra de cima e as pontas presas no quadro ficam no lugar.
"""
import numpy as np

from malha import varrer

# linha central do lado direito, do meio da barra de cima até a ponta de baixo
TUBO = [(0, .494, .1475), (.254, .494, .1475), (.275, .495, .1455), (.2935, .4965, .1345), (.309, .500, .120), (.3185, .504, .101), (.322, .5065, .0785),
        (.322, .527, -.022), (.322, .5525, -.1235), (.3175, .555, -.147), (.309, .551, -.168), (.296, .541, -.187),
        (.276, .516, -.206), (.233, .468, -.218), (.187, .4295, -.225), (.095, .395, -.2255)]
TUBO_NOVO = [(0, .494, .1475), (.262, .494, .1475), (.298, .495, .1425), (.329, .4965, .128), (.353, .500, .105), (.368, .504, .076), (.374, .5065, .042),
             (.378, .527, -.040), (.369, .5525, -.119), (.359, .556, -.149), (.342, .552, -.176), (.319, .540, -.197),
             (.288, .516, -.211), (.236, .468, -.2195), (.187, .4295, -.225), (.095, .395, -.2255)]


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


def dobrar(p):
    lado = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    return varrer(p * lado, TUBO, TUBO_NOVO) * lado


def modelar(modelo, nivel):
    parte, k = tubo(modelo)
    parte.deformar(dobrar, k)
