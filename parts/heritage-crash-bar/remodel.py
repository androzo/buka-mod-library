"""Crash bar in the shape of the Harley Heritage ones, for the Sovereign.

The tube comes out high behind the fork, goes straight down close to the frame, bends 90 degrees into a horizontal stretch where
the rider rests the foot, goes down again, comes back straight along the bottom and bends 90 degrees backward to the frame. Seen
from the side it is straight from top to bottom.
It is part of the bike's main model. Only its tube changes; the middle of the bar stays in place, and the ends reach the same
point of the frame.
"""
import numpy as np

from mesh import sweep

# center line of the right side, from the middle of the top bar to the lower end: one point per ring of tube vertices
TUBE = [(0, .494, .1478), (.2523, .494, .1478), (.2744, .4947, .1443), (.2936, .4968, .1346), (.3087, .500, .1198),
        (.3187, .504, .101), (.3222, .5086, .0794), (.3222, .5304, -.0222), (.3222, .5521, -.1237), (.3199, .5541, -.1462),
        (.3134, .551, -.1668), (.3035, .5431, -.1845), (.2908, .5312, -.1978), (.2762, .5157, -.2055), (.2331, .468, -.218),
        (.2143, .4504, -.2221), (.193, .4356, -.2246), (.1698, .4238, -.2256), (.095, .3933, -.2256)]
NEW_TUBE = [(0, .494, .1478), (.138, .494, .1478), (.163, .4935, .139), (.176, .492, .116), (.179, .489, .085),
             (.183, .4836, .004), (.1915, .482, -.0195), (.2145, .4813, -.028), (.325, .4813, -.028), (.350, .4806, -.038),
             (.360, .4788, -.063), (.361, .4713, -.166), (.350, .4695, -.195), (.323, .469, -.2095), (.140, .468, -.2235),
             (.1185, .460, -.2245), (.110, .440, -.2252), (.110, .3765, -.2256), (.110, .375, -.2256)]


def tube(model):
    """The model piece and the vertices of the crash bar: the only tube that crosses the bike in front of the engine."""
    hits = []
    for p in model.pieces:
        for k in p.loose_pieces():
            lo, hi = p.points[k].min(0), p.points[k].max(0)
            if .29 < hi[0] < .36 and -.36 < lo[0] < -.29 and lo[1] > .36 and hi[1] < .60 and -.26 < lo[2] < -.2 and .1 < hi[2] < .18:
                hits.append((p, k))
    if len(hits) != 1:
        raise ValueError('expected one crash bar in the model and found %d' % len(hits))
    return hits[0]


def bend(p, lid):
    side = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    p = p * side
    n = sweep(p, TUBE, NEW_TUBE, ring=.0045)
    # the end now meets the frame head-on, against its side: the last ring shrinks and closes the tube

    if lid:
        tip = (p[:, 0] < .11) & (p[:, 2] < -.2)
        n[tip] = NEW_TUBE[-1] + (n[tip] - NEW_TUBE[-1]) * .15
    return n * side


def remodel(model, level):
    piece, k = tube(model)
    piece.deform(lambda p: bend(p, level != 'far'), k)
