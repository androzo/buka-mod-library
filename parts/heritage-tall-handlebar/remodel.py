"""Tall handlebar (ape hanger) for the Sovereign, from the stock handlebar.

The pipe rises right after the clamp and the rest (grips, levers, switches) goes up with it, without changing shape.
"""
import numpy as np

from mesh import smooth, sweep

HEIGHT = .18   # how much the grips go up, in meters
SETBACK = -.02   # how much they move forward (negative: backward)

# center line of the pipe, right side: the stock one and the new one
FACTORY = [(.060, -.064, .129), (.095, -.065, .129), (.120, -.070, .134), (.140, -.090, .151), (.155, -.131, .179),
           (.175, -.152, .197), (.210, -.174, .205), (.270, -.197, .206), (.450, -.262, .211)]
NEW = [(.060, -.064, .129), (.095, -.065, .129), (.128, -.070, .138), (.150, -.085, .175), (.160, -.125, .290)] + [
    (x, y + SETBACK, z + HEIGHT) for x, y, z in FACTORY[5:]]


def pipe(p):
    side = np.where(p[:, :1] < 0, -1., 1.) * [1, 0, 0] + [0, 1, 1]
    return sweep(p * side, FACTORY, NEW) * side


def lift(p):
    return p + [0, SETBACK, HEIGHT]


HANDS = 0, SETBACK, HEIGHT      # how much the rider's hand positions go up along with it


def remodel(model, level):
    for piece in model.pieces:
        x = piece.points[:, 0]
        for loose_mask in piece.loose_pieces():
            a, b = x[loose_mask].min(), x[loose_mask].max()
            if a < -.2 and b > .2:
                piece.deform(pipe, loose_mask)
            elif a > .15 or b < -.15:
                piece.deform(lift, loose_mask)


def follow(model, level):
    """On the bike's main model: the mirrors go up with the handlebar, and the cables stretch to the levers."""
    found = False
    for piece in model.pieces:
        bones = piece.bones
        if bones is None:
            continue
        mirrors = np.char.startswith(bones, 'mirror_')
        cables = bones == 'brake_cable_f_top'
        found |= mirrors.any()
        piece.deform(lift, mirrors)

        def stretch(p):
            amount = smooth(p[:, 2], .36, .46) * smooth(np.abs(p[:, 0]), .11, .16)
            return p + amount[:, None] * [0, SETBACK, HEIGHT]
        piece.deform(stretch, cables)
    if not found:
        raise ValueError('the mirrors were not found in the model')
