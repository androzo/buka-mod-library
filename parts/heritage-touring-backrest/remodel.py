"""Passenger backrest with a large cushion and a straight luggage rack for the Sovereign, from sissybar_allbk_02.

The mesh is the game's own, in another shape:
- the pointed hoop becomes a narrow hoop with a round top and S-shaped legs;
- the triangular cushion becomes a large one, rounded at the top;
- the rack tube becomes the frame, and the four bars become the front crossbar, two slats and the hoop plate;
- the four clamps of the bars become the medallion of the plate, and their bolts hold the plate.
"""
import numpy as np

from mesh import sweep

RISE = np.array([0, -.19, .98]) / np.hypot(.19, .98)      # lean of the hoop and the cushion
FRONT = np.array([0, RISE[2], -RISE[1]])
X = np.array([1., 0, 0])


def reclined(x, z):
    """A point of the new hoop, at height z."""
    return x, -.917 - .194 * (z - .362), z


# center line of the right side
HOOP = [(.130, -.900, .262), (.123, -.902, .285), (.112, -.906, .305), (.099, -.911, .325), (.090, -.915, .345),
        (.030, -.963, .545), (.022, -.975, .570), (.0145, -.990, .590), (.0075, -1.008, .607), (0, -1.029, .624), (-.012, -1.060, .650)]
NEW_HOOP = [(.130, -.900, .262), (.126, -.901, .285), (.112, -.906, .312), (.096, -.912, .337), (.086, -.917, .362)] + [
    reclined(*p) for p in [(.084, .550), (.079, .590), (.063, .621), (.036, .643), (0, .650), (-.036, .643)]]
TUBE = [(0, -1.049, .182), (.060, -1.049, .182), (.090, -1.045, .182), (.112, -1.034, .182), (.126, -1.012, .182),
        (.131, -.985, .182), (.131, -.940, .182), (.130, -.900, .182)]
NEW_TUBE = [(0, -1.195, .203), (.085, -1.195, .203), (.112, -1.190, .203), (.132, -1.176, .203), (.143, -1.152, .203),
             (.146, -1.120, .203), (.146, -.985, .203), (.136, -.900, .184)]

# stock profile of the rack bars: position from rear to front, bottom and top height
PROFILE = np.array([(0, .180, .195), (.04, .1805, .205), (.13, .181, .209), (.30, .182, .217), (.52, .185, .224),
                   (.65, .186, .227), (.73, .202, .228), (.87, .216, .229), (1, .223, .227)])

HALF_WIDTH, HALF_HEIGHT, THICKNESS = .155, .135, 1.9
CUSHION = np.array([0, -.897, .545])
PLATE = np.array(reclined(0, .515))
# corners: direction on the triangular cushion -> direction on the new one, in degrees
TURN = ([-90, -57, -52, -48, -44, -41, 14, 78, 83, 87, 90], [-90, -62, -52, -43, -34, -25, 6, 32, 48, 67, 90])


def mirrored(old_line, make_mesh, cut=0):
    def f(p):
        side = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
        return sweep(p * side, old_line, make_mesh, cut) * side
    return f


def bar(q, center, longish, wide, high, dims):
    """Takes a rack bar to a straight box with the three given axes. dims: length, width, height."""
    lo, hi = q.min(0), q.max(0)

    def f(p):
        s = (p[:, 1] - lo[1]) / (hi[1] - lo[1])
        b, c = np.interp(s, PROFILE[:, 0], PROFILE[:, 1]), np.interp(s, PROFILE[:, 0], PROFILE[:, 2])
        t = np.clip((p[:, 2] - (b + c) / 2) / (c - b) * 2.5, -.5, .5)     # flat faces at the bottom and top
        u = (p[:, 0] - (lo[0] + hi[0]) / 2) / (hi[0] - lo[0])
        return center + np.outer((s - .5) * dims[0], longish) + np.outer(u * dims[1], wide) + np.outer(t * dims[2], high)
    return f


def half_moon(q, radius, turn):
    """Half a clamp lying on the plate: half of the medallion."""
    lo, hi = q.min(0), q.max(0)

    def f(p):
        y, z = (p[:, 1] - (lo[1] + hi[1]) / 2) / (hi[1] - lo[1]) * 2, (p[:, 2] - lo[2]) / (hi[2] - lo[2])
        n = (p[:, 0] - (lo[0] + hi[0]) / 2) / (hi[0] - lo[0])
        return PLATE + np.outer(-y * radius * turn, X) + np.outer(z * radius * turn, RISE) + np.outer(n * .011, FRONT)
    return f


def bolt(q, x):
    middle = (q.min(0) + q.max(0)) / 2

    def f(p):
        v = p - middle
        return PLATE + [x, 0, 0] - FRONT * .005 + np.outer(v[:, 0], X) + np.outer(v[:, 2], FRONT) - np.outer(v[:, 1], RISE)
    return f


def cushion(points):
    middle = np.array([0, -.921, .498])

    def plane(p):
        v = p - middle
        return np.abs(v[:, 0]), v @ RISE, v @ FRONT

    # stock outline: how far the cushion goes in each direction
    u, v, w0 = plane(points)
    center_w = (w0.min() + w0.max()) / 2
    angle_deg = np.linspace(-90, 90, 181)
    d = np.radians(angle_deg)
    support = np.max(np.cos(d)[:, None] * u + np.sin(d)[:, None] * v, 1)
    cos = np.cos(d[:, None] - d[None])
    radius = np.min(np.where(cos > .05, support[None] / np.where(cos > .05, cos, 1), np.inf), 1)

    def f(p):
        u, v, w = plane(p)
        inside = np.hypot(u, v) / np.interp(np.degrees(np.arctan2(v, u)), angle_deg, radius)
        b = np.radians(np.interp(np.degrees(np.arctan2(v, u)), *TURN))
        n = np.interp(np.sin(b), [-.4, .4], [3.6, 2.6])     # squarer at the bottom, rounder at the top
        r = inside * ((np.abs(np.cos(b)) / HALF_WIDTH) ** n + (np.abs(np.sin(b)) / HALF_HEIGHT) ** n) ** (-1 / n)
        x = r * np.cos(b) * np.where(p[:, 0] < 0, -1., 1.)
        return CUSHION + np.outer(x, X) + np.outer(r * np.sin(b), RISE) + np.outer((w - center_w) * THICKNESS, FRONT)
    return f


def remodel(model, level):
    metal, padding = model.pieces
    P = metal.points
    bars, clamps, bolts = [], [], []
    for k in metal.loose_pieces():
        q = P[k]
        t, middle = np.ptp(q, 0), (q.min(0) + q.max(0)) / 2
        if t[2] > .3:
            metal.deform(mirrored(HOOP, NEW_HOOP, .035), k)
        elif t[0] > .25:
            metal.deform(mirrored(TUBE, NEW_TUBE), k)
        elif t[1] > .2 and abs(middle[0]) < .08:
            bars.append((middle[0], k))
        elif abs(middle[0]) < .08 and t[1] > .03:
            clamps.append((middle[0], k))
        elif abs(middle[0]) < .08:
            bolts.append((middle[0], k))
    by_x = lambda l: [k for _, k in sorted(l, key=lambda i: i[0])]
    Y, Z = np.array([0, 1., 0]), np.array([0, 0, 1.])
    # (center, axes of length, width and height, dims); the axes are always a rotation, never a mirror
    destinations = [((0, -.930, .203), -X, Y, Z, (.284, .022, .018)),
                ((-.050, -1.062, .206), Y, X, Z, (.262, .030, .011)),
                ((.050, -1.062, .206), Y, X, Z, (.262, .030, .011)),
                (PLATE, -X, FRONT, RISE, (.166, .006, .042))]
    for k, (center, *rest) in zip(by_x(bars), destinations):
        metal.deform(bar(P[k], np.array(center), *rest), k)
    for k, (radius, turn) in zip(by_x(clamps), [(.041, 1), (.041, -1), (.026, 1), (.026, -1)]):
        metal.deform(half_moon(P[k], radius, turn), k)
    for k, x in zip(by_x(bolts), [-.058, 0, .012, .058]):
        metal.deform(bolt(P[k], x), k)
    padding.deform(cushion(padding.points))
