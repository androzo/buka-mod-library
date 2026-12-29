"""Ferros em volta dos baús da Traseira 2.

Com os alforjes de couro eles não aparecem, como na Heritage de verdade: encolhem até caber dentro de cada alforje,
porque o número de vértices não pode mudar. Com COM_FERROS = True voltam cromados, na forma do jogo.
"""
import numpy as np

COM_FERROS = False


def modelar(modelo, nivel):
    if not COM_FERROS:
        for p in modelo.partes:
            q = p.pontos
            p.pontos = np.where(q[:, :1] > 0, [[.29, -.73, .03]], [[-.29, -.73, .03]]) + q * .01