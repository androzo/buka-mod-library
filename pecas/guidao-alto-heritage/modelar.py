"""Guidão alto (ape hanger) para a Sovereign, a partir do guidão de fábrica.

O cano sobe logo depois da mesa e o resto (manoplas, manetes, botões) sobe junto, sem mudar de forma.
"""
import numpy as np

from malha import suave, varrer

ALTURA = .18   # quanto as manoplas sobem, em metros
RECUO = -.02   # quanto elas andam para a frente (negativo: para trás)

# linha central do cano, do lado direito: a de fábrica e a nova
FABRICA = [(.060, -.064, .129), (.095, -.065, .129), (.120, -.070, .134), (.140, -.090, .151), (.155, -.131, .179),
           (.175, -.152, .197), (.210, -.174, .205), (.270, -.197, .206), (.450, -.262, .211)]
NOVA = [(.060, -.064, .129), (.095, -.065, .129), (.128, -.070, .138), (.150, -.085, .175), (.160, -.125, .290)] + [
    (x, y + RECUO, z + ALTURA) for x, y, z in FABRICA[5:]]


def cano(p):
    lado = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    return varrer(p * lado, FABRICA, NOVA) * lado


def sobe(p):
    return p + [0, RECUO, ALTURA]


MAOS = 0, RECUO, ALTURA      # quanto os lugares das mãos do piloto sobem junto


def modelar(modelo, nivel):
    for parte in modelo.partes:
        x = parte.pontos[:, 0]
        for solta in parte.soltas():
            a, b = x[solta].min(), x[solta].max()
            if a < -.2 and b > .2:
                parte.deformar(cano, solta)
            elif a > .15 or b < -.15:
                parte.deformar(sobe, solta)


def acompanhar(modelo, nivel):
    """No modelo principal da moto: os retrovisores sobem com o guidão, e os cabos esticam até as manetes."""
    achou = False
    for parte in modelo.partes:
        ossos = parte.ossos
        if ossos is None:
            continue
        espelhos = np.char.startswith(ossos, 'mirror_')
        cabos = ossos == 'brake_cable_f_top'
        achou |= espelhos.any()
        parte.deformar(sobe, espelhos)

        def estica(p):
            quanto = suave(p[:, 2], .36, .46) * suave(np.abs(p[:, 0]), .11, .16)
            return p + quanto[:, None] * [0, RECUO, ALTURA]
        parte.deformar(estica, cabos)
    if not achou:
        raise ValueError('não achei os retrovisores no modelo')
