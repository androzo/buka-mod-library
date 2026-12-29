"""Leather saddlebags like the Heritage Softail's: rounded body, stitched lid, two rows of studs, small plate and reflector.

The mesh here is new, instead of the game's with its vertices moved: make_mesh() returns the pieces and new_mesh.py writes them.
The outline and the place of each detail were taken from a side photo, in pixels; Y() and Z() convert them to meters.
"""
import numpy as np

LEATHER, METAL, SHINE = 9, 31, {1: 108, -1: 107}      # gloss black is the bike's paint, which has one code per side
INNER, OUTER = .190, .398       # x of the wall on the wheel side and of the outer face
SIZE = .99         # compared with the drawing taken from the photo
ATTACHED = np.array([INNER, -.743, .240])       # the point that does not move: the inner wall, the middle and the top
Y = lambda a: -1.055 + (np.asarray(a, float) - 72) * .00208
Z = lambda b: .240 - (np.asarray(b, float) - 370) * .00226

OUTLINE = [(103, 380), (140, 372), (230, 371), (325, 375), (356, 388), (371, 425), (366, 458), (346, 495), (318, 522), (280, 538), (210, 542),
            (140, 541), (104, 530), (84, 500), (74, 462), (79, 420)]
LID_EDGE = [(60, 431), (100, 433), (126, 439), (148, 462), (168, 473), (232, 473), (256, 460), (290, 433), (325, 423), (385, 416)]      # where the lid ends
LEVELS = {'near': (112, 6, 11), 'mid': (64, 4, 7), 'mid 2': (36, 2, 4), 'far': (24, 1, 3)}      # points on the outline, on the corner and on the face


FILES = {'_hi': ['near'], '_mid': ['mid', 'mid 2'], '': ['far']}      # the levels of detail of each file
MODELS = 'sovereign107_rear_extras_allbk_01'       # game part that provides the texture and the wear of the leather


def remodel(model, level):
    """Nothing: the whole game mesh goes away, in make_mesh()."""


def curve(points, n, closed=True):
    """n equally spaced points on a smooth curve through the given points."""
    p = np.column_stack([Y([a for a, _ in points]), Z([b for _, b in points])])
    if closed:
        q = np.concatenate([p[-1:], p, p[:2]])
    else:
        q = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    t = np.linspace(0, 1, 24, endpoint=False)[:, None]
    outside = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):      # Catmull-Rom with less tension, so that the curve does not overshoot the point
        m, k = (c - a) * .4, (d - b) * .4
        outside.append((2 * t ** 3 - 3 * t ** 2 + 1) * b + (t ** 3 - 2 * t ** 2 + t) * m + (3 * t ** 2 - 2 * t ** 3) * c + (t ** 3 - t ** 2) * k)
    x = np.concatenate(outside + [p[:1] if closed else p[-1:]])
    s = np.append(0, np.cumsum(np.linalg.norm(np.diff(x, axis=0), axis=1)))
    u = np.linspace(0, s[-1], n, endpoint=not closed)
    return np.column_stack([np.interp(u, s, x[:, k]) for k in (0, 1)])


def face(q):
    """The x of the outer face: it falls inward at the top, bottom and rear, like molded leather."""
    y, z = q.T
    end = lambda v: np.maximum(v, 0) ** 2
    return OUTER - 1.7 * end(z - .10) - 1.3 * end(-.02 - z) - 1.5 * end(-.90 - y) - .8 * end(y + .56)


def hull(outline, radius, corners, rings):
    """A closed body: wall on the wheel side, flank, rounded corner and outer face."""
    c = (outline.min(0) + outline.max(0)) / 2
    d = outline - c
    far = np.linalg.norm(d, axis=1, keepdims=True)
    r = radius(outline)[:, None]
    target_pos = lambda m: c + d * (1 - m / far)
    L = [(target_pos(np.full_like(r, .012)), np.full(len(d), INNER)), (outline, np.full(len(d), INNER + .012))]
    for a in np.linspace(0, np.pi / 2, corners + 1):
        q = target_pos(r * (1 - np.cos(a)))
        L.append((q, face(q) - r[:, 0] * (1 - np.sin(a))))
    inside = L[-1][0]
    for k in np.linspace(1, 0, rings + 1)[1:-1]:
        q = c + (inside - c) * k
        L.append((q, face(q)))
    n = len(d)
    P = np.concatenate([np.column_stack([x, q]) for q, x in L] + [[[INNER, *c]], [[face(c[None])[0], *c]]])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = [np.stack([np.full(n, len(P) - 2), j, i], 1)]
    for k in range(len(L) - 1):
        a, b = k * n, (k + 1) * n
        T += [np.stack([a + i, a + j, b + j], 1), np.stack([a + i, b + j, b + i], 1)]
    a = (len(L) - 1) * n
    T.append(np.stack([np.full(n, len(P) - 1), a + i, a + j], 1))
    T = np.concatenate(T)
    v = P - [(INNER + OUTER) / 2, *c]
    if (np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * v[T].mean(1)).sum() < 0:
        T = T[:, ::-1]
    return P, T


def smooth_ones(P, T):
    """Smooth normals: the average of the faces around, weighted by area."""
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, T[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def hard_edges(P, T):
    """Each triangle with its own vertices, so that the edges stay sharp."""
    Q = P[T].reshape(-1, 3)
    t = np.arange(len(Q)).reshape(-1, 3)
    n = np.cross(Q[1::3] - Q[::3], Q[2::3] - Q[::3])
    return Q, np.repeat(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12), 3, 0), t


def lid(P, T, height):
    """The part of the hull above LID_EDGE, raised from the surface, and the rim that closes the step."""
    b = curve(LID_EDGE, 200, False)
    f = P[:, 2] - np.interp(P[:, 1], b[:, 0], b[:, 1])
    N = smooth_ones(P, T)
    Q, M, V, cut = [], [], [], []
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
            Q.append(p + n * height)
            M.append(n)
        V += [(k, k + x, k + x + 1) for x in range(1, len(poli) - 1)]
        for x in range(len(poli)):
            y = (x + 1) % len(poli)
            if poli[x][2] and poli[y][2]:
                cut.append((k + x, k + y))
    Q, M = np.array(Q), np.array(M)
    # the repeated vertices of neighboring triangles become one again
    _, one, chosen = np.unique(Q.round(6), axis=0, return_index=True, return_inverse=True)
    V = chosen.reshape(-1)[np.array(V)]
    V = V[(V[:, 0] != V[:, 1]) & (V[:, 1] != V[:, 2]) & (V[:, 0] != V[:, 2])]
    a, c = (np.array(x) for x in zip(*cut))
    low = lambda i: Q[i] - M[i] * (height + .003)
    quad = np.stack([Q[a], low(a), low(c), Q[c]], 1).reshape(-1, 3)
    o = 4 * np.arange(len(a))[:, None]
    side = hard_edges(quad, np.concatenate([o + [0, 1, 2], o + [0, 2, 3]]))
    return (Q[one], M[one], V), side


class Surface:
    """Finds the point of the hull hit by a ray from outside: axis 0 looks from the side, axis 2 from above."""

    def __init__(self, P, T, axis_dir=0):
        self.e, self.o = axis_dir, [k for k in range(3) if k != axis_dir]
        self.A = P[T]
        n = np.cross(self.A[:, 1] - self.A[:, 0], self.A[:, 2] - self.A[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        stays = n[:, axis_dir] > .02
        self.A, self.n = self.A[stays], n[stays]

    def em(self, q):
        a, b, c = (self.A[:, k][:, self.o] for k in range(3))
        cr = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        D = cr(b - a, c - a)
        u, v = cr(q - a, c - a) / D, cr(b - a, q - a) / D
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not ok.any():
            raise ValueError('detail outside the saddlebag: %s' % q)
        h = np.where(ok, self.A[:, 0, self.e] + u * (self.A[:, 1, self.e] - self.A[:, 0, self.e]) + v * (self.A[:, 2, self.e] - self.A[:, 0, self.e]), -9)
        i = int(h.argmax())
        p = np.zeros(3)
        p[self.o], p[self.e] = q, h[i]
        return p, self.n[i]


def local_base(n, t):
    t = t - n * (t @ n)
    t /= np.linalg.norm(t)
    return t, np.cross(n, t), n


def block(p, axes, length, bevel, sink=.002):
    """A pad with sloped rims, resting on the surface."""
    a, b, n = axes
    q = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) / 2
    low = p + (q * length[:2]) @ np.array([a, b]) - n * sink
    high = p + (q * (np.array(length[:2]) - 2 * bevel)) @ np.array([a, b]) + n * length[2]
    P = np.concatenate([low, high])
    T = [[4, 5, 6], [4, 6, 7]] + [x for i in range(4) for x in ([i, (i + 1) % 4, 4 + (i + 1) % 4], [i, 4 + (i + 1) % 4, 4 + i])]
    return hard_edges(P, np.array(T))


def plate(sup, points, length, height, border, n=20):
    """A long plate with round ends, molded on the surface."""
    a, b = (np.array([Y(x), Z(z)]) for x, z in points)
    t = (b - a) / np.linalg.norm(b - a)
    w = np.array([-t[1], t[0]])
    middle, L, H = (a + b) / 2, np.linalg.norm(b - a) / 2, length / 2
    g = np.linspace(0, 2 * np.pi, n, endpoint=False) + np.pi / n
    form = lambda e: np.column_stack([np.sign(np.cos(g)) * abs(np.cos(g)) ** .35 * (L - e), np.sign(np.sin(g)) * abs(np.sin(g)) ** .6 * (H - e)])
    P = []
    for e, h in ((0, -.002), (0, height * .6), (border, height)):
        for u, v in form(e):
            p, m = sup.em(middle + t * u + w * v)
            P.append(p + [h, 0, 0])
    p, m = sup.em(middle)
    P.append(p + [height, 0, 0])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = [np.stack([k * n + i, k * n + j, (k + 1) * n + j], 1) for k in (0, 1)] + [np.stack([k * n + i, (k + 1) * n + j, (k + 1) * n + i], 1) for k in (0, 1)]
    T = np.concatenate(T + [np.stack([2 * n + i, 2 * n + j, np.full(n, 3 * n)], 1)])
    P = np.array(P)
    if np.cross(P[T[-1, 1]] - P[T[-1, 0]], P[T[-1, 2]] - P[T[-1, 0]])[0] < 0:
        T = T[:, ::-1]
    return hard_edges(P, T)


def seam(sup, row, width=.0042, height=.0016):
    """A leather piping on top of the surface."""
    p, m = (np.array(x) for x in zip(*(sup.em(q) for q in row)))
    d = np.gradient(p, axis=0)
    w = np.cross(m, d)
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    P = np.concatenate([p + w * width / 2 - m * .0006, p + m * height, p - w * width / 2 - m * .0006])
    n = len(p)
    i = np.arange(n - 1)
    T = np.concatenate([np.stack(x, 1) for k in (0, n) for x in ((k + i, k + n + i, k + n + i + 1), (k + i, k + n + i + 1, k + i + 1))])
    if (np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * m[T[:, 0] % n]).sum() < 0:
        T = T[:, ::-1]
    return P, smooth_ones(P, T), T


def latch(sup, center, radius, n):
    """The round latch at the top of the lid: a ring and the lower core."""
    p, m = sup.em(np.array(center))
    a, b, m = local_base(m, np.array([0., 1, 0]))
    g = np.linspace(0, 2 * np.pi, n, endpoint=False)
    wheel = np.cos(g)[:, None] * a + np.sin(g)[:, None] * b
    P = np.concatenate([p + wheel * radius * k + m * h for k, h in ((1, -.004), (.95, .004), (.72, .004), (.66, .001))] + [[p + m * .001]])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    T = np.concatenate([np.stack(x, 1) for k in range(3) for x in ((k * n + i, k * n + j, (k + 1) * n + j), (k * n + i, (k + 1) * n + j, (k + 1) * n + i))]
                       + [np.stack([3 * n + i, 3 * n + j, np.full(n, 4 * n)], 1)])
    return hard_edges(P, T)


def make_mesh(level):
    """The pieces of both sides: (vertices, normals, triangles, finish code)."""
    n, corners, rings = LEVELS[level]
    rear, front = Y(74), Y(371)

    def radius(q):
        s = lambda v, a, b: np.clip((v - a) / (b - a), 0, 1)
        t = s(q[:, 0], rear + .09, rear)
        return .030 + .030 * t * t * (3 - 2 * t) + .014 * s(q[:, 0], front - .06, front)

    P, T = hull(curve(OUTLINE, n), radius, corners, rings)
    from_above, rim_edge = lid(P, T, .008)
    pieces = [(P, smooth_ones(P, T), T, LEATHER), (*from_above, LEATHER), (*rim_edge, LEATHER)]
    if level in ('near', 'mid'):
        P, T = np.concatenate([P, from_above[0]]), np.concatenate([T, from_above[2] + len(P)])
        side, above = Surface(P, T), Surface(P, T, 2)
        k = 3 if level == 'near' else 1
        for row in ([(97, 392), (125, 386), (230, 385), (330, 388), (350, 396)], [(90, 420), (150, 421), (250, 420), (310, 411), (356, 408)],
                      [(96, 446), (88, 478), (106, 520)], [(330, 432), (322, 470), (288, 524)]):
            pieces.append((*seam(side, curve(row, 9 * k + 1, False)), LEATHER))
        pieces.append((*seam(side, curve([(a, b - 5) for a, b in LID_EDGE[1:-1]], 24 * k + 1, False), .0095, .0036), LEATHER))
        for height, src, until, how_many_of in ((397, 106, 272, 17), (409, 111, 267, 16)):
            for x in np.linspace(src, until, how_many_of):
                p, m = side.em(np.array([Y(x), Z(height)]))
                pieces.append((*block(p, local_base(m, np.array([0., 1, 0])), (.0155, .0078, .0055), .0018), 'shine'))
        pieces.append((*plate(side, ((160, 455), (232, 455)), .030, .004, .002), 'shine'))
        pieces.append((*plate(side, ((166, 451), (226, 451)), .0045, .0062, .001, 12), METAL))
        pieces.append((*plate(side, ((170, 459), (222, 459)), .0045, .0062, .001, 12), METAL))
        pieces.append((*plate(side, ((184, 455), (208, 455)), .019, .0070, .002, 12), METAL))
        pieces.append((*plate(side, ((96, 492), (143, 492)), .035, .004, .003), METAL))
        pieces.append((*plate(side, ((100, 492), (139, 492)), .026, .0065, .002), 'shine'))
        pieces.append((*latch(above, (.285, Y(232)), .021, 20 if level == 'near' else 10), METAL))
    outside = []
    for side in (1, -1):
        for P, N, T, z in pieces:
            P = ATTACHED + (P - ATTACHED) * SIZE
            outside.append((P * [side, 1, 1], N * [side, 1, 1], T[:, ::side], SHINE[side] if z == 'shine' else z))
    return outside