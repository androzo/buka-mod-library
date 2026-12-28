"""Guidão alto (ape hanger) para a Sovereign, a partir do guidão de fábrica.

O cano sobe logo depois da mesa e o resto (manoplas, manetes, botões) sobe junto, sem mudar de forma.
"""
import numpy as np

from malha import varrer

ALTURA = .18   # quanto as manoplas sobem, em metros
RECUO = -.02   # quanto elas vêm para trás

# linha central do cano, do lado direito: a de fábrica e a nova
FABRICA = [(.060, .129, .064), (.095, .129, .065), (.120, .134, .070), (.140, .151, .090), (.155, .179, .131),
           (.175, .197, .152), (.210, .205, .174), (.270, .206, .197), (.450, .211, .262)]
NOVA = [(.060, .129, .064), (.095, .129, .065), (.124, .133, .070), (.146, .144, .100), (.158, .160, .200)] + [
    (x, y + RECUO, z + ALTURA) for x, y, z in FABRICA[5:]]


def cano(p):
    lado = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    return varrer(p * lado, FABRICA, NOVA) * lado


def sobe(p):
    return p + [0, RECUO, ALTURA]


def modelar(modelo, nivel):
    for parte in modelo.partes:
        x = parte.pontos[:, 0]
        for solta in parte.soltas():
            a, b = x[solta].min(), x[solta].max()
            if a < -.2 and b > .2:
                parte.deformar(cano, solta)
            elif a > .15 or b < -.15:
                parte.deformar(sobe, solta)
