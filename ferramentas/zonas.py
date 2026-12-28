"""Zonas de acabamento de um modelo do jogo (.zft).

Nos materiais de lataria, cada vértice traz um código que diz qual acabamento vai ali (cromo, borracha, plástico...).
O .glb do vicerpf não leva esse código, então ele é lido aqui, do arquivo original. Onde o jogo guarda a tabela que liga
o código ao acabamento ainda não se sabe: em peca.json, "acabamentos" faz essa ligação à mão.
"""
import struct

import numpy as np

LATARIA = 0x4aa38282
DADOS, VERTICES = 0x50000000, 0x60000000
CANAIS, COR = 52, 24


def zonas(raw):
    """Um item por geometria, na ordem do vicerpf: os códigos dos vértices, ou None se o material não usa zonas."""
    if raw[:4] == b'RSC8':
        raw = raw[16:]
    u = lambda f, o: struct.unpack_from('<' + f, raw, o)[0]
    ponteiro = lambda o: u('Q', o) - DADOS if DADOS <= u('Q', o) < DADOS + len(raw) else None

    desenho = ponteiro(24)
    materiais = ponteiro(ponteiro(desenho + 16) + 16)
    geos = []
    for nivel in range(4):
        lista = ponteiro(desenho + 80 + 8 * nivel)
        if lista is None:
            continue
        for m in range(u('H', lista + 8)):
            modelo = ponteiro(ponteiro(lista) + 8 * m)
            for i in range(u('H', modelo + 16)):
                geo = ponteiro(ponteiro(modelo + 8) + 8 * i)
                vertices = ponteiro(geo + 8)
                forma = ponteiro(vertices + 64)
                largura = raw[forma + 208:forma + 208 + CANAIS]
                lugar = struct.unpack_from('<%dI' % CANAIS, raw, forma)
                familia = u('I', ponteiro(materiais + 8 * u('H', ponteiro(modelo + 32) + 2 * i)))
                geos.append((u('Q', vertices + 24) - VERTICES, u('Q', forma + 312) >> 10, lugar, largura, familia, forma))

    # O arquivo não diz onde começa a metade dos vértices: é onde todo cabeçalho lista os canais que a forma promete.
    a = np.frombuffer(raw, '<u4', len(raw) // 4)
    quer = [{l for l, w in zip(lugar, largura) if w} for _, _, lugar, largura, _, _ in geos]
    for x in range((max(g[5] for g in geos) + 335) & ~15, len(raw) - max(g[0] for g in geos) - 80, 16):
        if all(q <= {int(v >> 8) * 2 for v in a[(x + g[0]) // 4:(x + g[0]) // 4 + 20]} for g, q in zip(geos, quer)):
            break
    else:
        raise ValueError('modelo com uma organização que esta ferramenta não conhece')

    out = []
    for comeco, n, lugar, largura, familia, _ in geos:
        if familia == LATARIA and largura[COR] == 4:
            out.append(np.frombuffer(raw, 'u1', 4 * n, x + comeco + lugar[COR]).reshape(n, 4)[:, 3].copy())
        else:
            out.append(None)
    return out
