"""The wood of a tree: a trunk that spreads into roots below and into limbs inside its crown. It
is as large as the simple one is for a tree of size 1, so the game can stretch it alike."""
import math

import bmesh
from clay import Thing
from mathutils import Vector, geometry, noise

TAU = 2 * math.pi


def bough(t, points, radius, colour, around=10, steps=3):
    """A round, grown piece of wood through these points. The sculpture has ridges of bark that
    run along it and part and meet again; the lean one is only bent."""
    steps = steps * 6 if t.fine else steps
    around = around * 7 if t.fine else around
    pts, rad = [], []
    for i in range(len(points) - 1):
        a, b, c, d = (Vector(points[min(max(i + k, 0), len(points) - 1)]) for k in (-1, 0, 1, 2))
        for p in geometry.interpolate_bezier(b, b + (c - a) / 6, c - (d - b) / 6, c, steps + 1)[: steps + (i == len(points) - 2)]:
            pts.append(p)
    for k in range(len(pts)):
        f = k / (len(pts) - 1) * (len(points) - 1)
        i = min(int(f), len(points) - 2)
        rad.append(radius[i] + (radius[i + 1] - radius[i]) * (f - i))
    bm, rows, side, run = bmesh.new(), [], None, t.luck.random() * 50
    for i, p in enumerate(pts):
        way = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = way.orthogonal().normalized() if side is None else (side - way * side.dot(way)).normalized()
        up = way.cross(side)
        run += (p - pts[i - 1]).length if i else 0
        row = []
        for k in range(around):
            a = TAU * k / around
            out = side * math.cos(a) + up * math.sin(a)
            r = rad[i] * (1 + 0.10 * noise.noise(Vector((math.cos(a) * 1.3, math.sin(a) * 1.3, run * 3))))
            if t.fine:
                n = noise.noise(Vector((math.cos(a) * rad[i] * 26, math.sin(a) * rad[i] * 26, run * 4.2)))
                split = noise.noise(Vector((math.cos(a) * 5, math.sin(a) * 5, run * 24)))
                r += min(0.011, rad[i] * 0.16) * (1 - min(abs(n) * 5.0, 1.0)) * -1.0 + 0.0035 * split
            row.append(bm.verts.new(p + out * r))
        rows.append(row)
    for low, high in zip(rows, rows[1:]):
        for k in range(around):
            j = (k + 1) % around
            bm.faces.new((low[k], low[j], high[j], high[k]))
    bm.faces.new(reversed(rows[0]))
    bm.faces.new(rows[-1])
    return t.keep(bm, "bark", colour, long=pts[-1] - pts[0])


def trunk():
    t = Thing("trunk", 1024, 61)
    bark = "8a6446"
    way = [(0.02, 0.01, -0.12), (0.0, 0.0, 0.10), (0.03, -0.02, 0.42), (-0.02, 0.02, 0.80), (0.03, 0.03, 1.18), (0.0, 0.0, 1.50), (-0.02, 0.01, 1.72)]
    bough(t, way, [0.34, 0.27, 0.205, 0.185, 0.19, 0.17, 0.12], bark, around=20)
    for i in range(7):  # Roots: high at the trunk, flat where they go into the ground.
        a = TAU * (i + 0.5 * t.luck.random()) / 7
        far, bow = 0.62 + 0.35 * t.luck.random(), 0.5 * (t.luck.random() - 0.5)
        put = lambda r, z, b=0.0: (math.cos(a + b) * r, math.sin(a + b) * r, z)
        bough(t, [put(0.10, 0.52), put(0.19, 0.26), put(0.33, 0.09, bow * 0.3), put(0.52, 0.02, bow * 0.7), put(far + 0.1, -0.10, bow)],
              [0.10, 0.115, 0.095, 0.065, 0.02], bark, around=10)
    for i in range(6):  # Limbs reach up into the leaves.
        a = TAU * i / 6 + 0.6 * t.luck.random()
        z, out, up = 1.12 + 0.10 * i, 0.62 + 0.25 * t.luck.random(), 0.55 + 0.35 * t.luck.random()
        put = lambda r, zz, b=0.0: (math.cos(a + b) * r, math.sin(a + b) * r, zz)
        bough(t, [put(0.02, z - 0.10), put(0.20, z + 0.12), put(out * 0.62, z + up * 0.55, 0.2), put(out, z + up, 0.1)], [0.10, 0.082, 0.055, 0.02], bark, around=9)
    for a, z, r in ((0.6, 0.72, 0.055), (3.5, 0.95, 0.06), (5.0, 0.55, 0.045)):  # Knots.
        x, y = math.cos(a), math.sin(a)
        t.lathe((x * 0.155, y * 0.155, z), [(r * 1.5, 0), (r * 1.25, 0.05), (r * 0.8, 0.062), (r * 0.5, 0.045), (0.0001, 0.03)], "bark", "6e4c36", turn=(0, math.pi / 2, a), around=12, lid=False)
    return t


THINGS = {"trunk": trunk}
