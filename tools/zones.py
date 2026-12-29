"""Finish zones of a game model (.zft).

In bodywork materials each vertex carries a code that says which finish goes there (chrome, rubber, plastic...).
The .glb from vicerpf does not carry that code, so it is read here, from the original file. Where the game keeps the table that
links the code to the finish is still unknown: in part.json, "finishes" makes that link by hand.
"""
import struct

import numpy as np

BODYWORK, FAR = 0x4aa38282, 0x476ac73a      # FAR is the bodywork of the model seen from far away
DATA, VERTICES = 0x50000000, 0x60000000
CHANNELS, COLOR = 52, 24


def _places(raw):
    """(start of the colors, vertices, material family, whether there is color) of each geometry, in vicerpf's order."""
    u = lambda f, o: struct.unpack_from('<' + f, raw, o)[0]
    pointer = lambda o: u('Q', o) - DATA if DATA <= u('Q', o) < DATA + len(raw) else None

    drawing = pointer(24)
    material_list = pointer(pointer(drawing + 16) + 16)
    geos = []
    for level in range(4):
        list_of = pointer(drawing + 80 + 8 * level)
        if list_of is None:
            continue
        for m in range(u('H', list_of + 8)):
            model = pointer(pointer(list_of) + 8 * m)
            for i in range(u('H', model + 16)):
                geo = pointer(pointer(model + 8) + 8 * i)
                vertices = pointer(geo + 8)
                form = pointer(vertices + 64)
                width = raw[form + 208:form + 208 + CHANNELS]
                place = struct.unpack_from('<%dI' % CHANNELS, raw, form)
                family_id = u('I', pointer(material_list + 8 * u('H', pointer(model + 32) + 2 * i)))
                geos.append((u('Q', vertices + 24) - VERTICES, u('Q', form + 312) >> 10, place, width, family_id, form))

    # The file does not say where the vertex half starts: it is where every header lists the channels the format promises.
    a = np.frombuffer(raw, '<u4', len(raw) // 4)
    wants = [{l for l, w in zip(place, width) if w} for _, _, place, width, _, _ in geos]
    for x in range((max(g[5] for g in geos) + 335) & ~15, len(raw) - max(g[0] for g in geos) - 80, 16):
        if all(q <= {int(v >> 8) * 2 for v in a[(x + g[0]) // 4:(x + g[0]) // 4 + 20]} for g, q in zip(geos, wants)):
            break
    else:
        raise ValueError('model with a layout this tool does not know')

    return [(x + begin + place[COLOR], n, family_id, width[COLOR] == 4) for begin, n, place, width, family_id, _ in geos]


def _body(raw):
    return 16 if raw[:4] == b'RSC8' else 0


def zones(raw):
    """One item per geometry, in vicerpf's order: the vertex codes, or None if the material has no zones."""
    raw = raw[_body(raw):]
    return [np.frombuffer(raw, 'u1', 4 * n, o).reshape(n, 4)[:, 3].copy() if color and family_id == BODYWORK else None
            for o, n, family_id, color in _places(raw)]


def replace_mesh(raw, mapping):
    """The model with the codes replaced by the map {old: new}, near and far, and how many vertices changed."""
    k = _body(raw)
    fresh, how_many = bytearray(raw), 0
    for o, n, family_id, color in _places(raw[k:]):
        if color and family_id in (BODYWORK, FAR):
            z = np.frombuffer(fresh, 'u1', 4 * n, k + o).reshape(n, 4)[:, 3]
            before = z.copy()
            for old_name, target_pos in mapping.items():
                z[before == old_name] = target_pos
            how_many += int((z != before).sum())
    return bytes(fresh), how_many
