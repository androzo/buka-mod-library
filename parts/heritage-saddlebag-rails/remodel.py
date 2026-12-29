"""Rails around the saddlebags of Rear 2.

With the leather saddlebags they do not show, as on the real Heritage: they shrink until they fit inside each bag, because the
number of vertices cannot change. With WITH_RAILS = True they come back chromed, in the game's shape.
"""
import numpy as np

WITH_RAILS = False


def remodel(model, level):
    if not WITH_RAILS:
        for p in model.pieces:
            q = p.points
            p.points = np.where(q[:, :1] > 0, [[.29, -.73, .03]], [[-.29, -.73, .03]]) + q * .01