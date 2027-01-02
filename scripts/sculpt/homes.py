"""Sculpts the houses of a town out of the simple ones the game already has, and what stands on
its square. A simple house is a list of blocks in `towns.json.z`; every wall, roof, window, door
and chimney in it gets its detailed counterpart at the same place, in the same colour."""
import json
import math
import os
import random
import zlib

from clay import Thing
from smithy import IRON, OLD, TONES, WOOD, bucket, tiles, tone

TAU = 2 * math.pi
DATA = os.path.join(os.path.dirname(__file__), "../../game/core/data/towns.json.z")
# What stands where in Noonstead, in metres east and south of its middle.
HOMES = {
    "tower": (0.0, 0.71), "well": (-4.0, 8.57),
    "home_w": (-10.0, -22.86), "home_e": (24.0, -14.29), "home_e2": (24.0, -2.86),
    "home_w2": (-24.0, -14.29), "home_w3": (-24.0, -2.86),
}


def blocks(at, town="noonstead"):
    """The simple house: kind, colour, place and size in Blender's directions, and its turns."""
    with open(DATA, "rb") as f:
        t = next(t for t in json.loads(zlib.decompress(f.read())) if t["id"] == town)
    p = next(x["parts"] for x in t["things"] if (x["at"]["x"], x["at"]["y"]) == at and len(x["parts"]) > 11)
    for i in range(0, len(p), 11):
        kind, paint, x, y, z, w, h, d, ry, rx, rz = p[i : i + 11]
        yield kind, "".join(t["paints"][paint][1][2]), (x, -z, y), (w, d, h), ry, rz


def fired(colour):
    """The colour of a roof as burnt clay has it, a little duller than a painted one."""
    both = zip((int(colour[i : i + 2], 16) for i in (0, 2, 4)), (0x8a, 0x5a, 0x48))
    return "".join(f"{round(a * 0.74 + b * 0.26):02x}" for a, b in both)


def window(t, at, turn, w, h):
    """Glass, a cross in front of it, a frame and a sill."""
    c, s = math.cos(turn), math.sin(turn)
    put = lambda x, y, z: (at[0] + x * c - y * s, at[1] + x * s + y * c, at[2] + z)
    box = lambda x, y, z, size, kind, col, **m: t.box(put(x, y, z), size, kind, col, turn=(0, 0, turn), **m)
    box(0, 0.02, 0, (w - 0.16, 0.06, h - 0.16), "glass", "26324e", bevel=0.005)
    for e in (-1, 1):
        box(e * (w / 2 - 0.05), -0.05, 0, (0.11, 0.15, h + 0.02), "wood", "a88a68", bevel=0.014, rough=0.005, cuts=2)
    box(0, -0.06, h / 2 - 0.02, (w + 0.16, 0.18, 0.13), "wood", "96765a", bevel=0.018, rough=0.006, cuts=2)
    box(0, -0.085, -h / 2 + 0.02, (w + 0.18, 0.24, 0.09), "stone", "b0a594", bevel=0.018, rough=0.006, cuts=2)
    box(0, -0.02, 0, (0.055, 0.06, h - 0.14), "wood", "a88a68", bevel=0.008)
    for z in (-0.16, 0.18):
        box(0, -0.018, z * h / 1.14, (w - 0.16, 0.05, 0.04), "wood", "a88a68", bevel=0.006)


def shutter(t, at, turn, w, h, colour):
    c, s = math.cos(turn), math.sin(turn)
    put = lambda x, y, z: (at[0] + x * c - y * s, at[1] + x * s + y * c, at[2] + z)
    for k in range(3):
        t.box(put((k - 1) * w / 2.9, 0, 0.01 * (k % 2)), (w / 3, 0.045, h + 0.04 - 0.02 * (k % 2)), "wood", tone(colour, (1.3, 1.12, 1.45)[k]), turn=(0, 0, turn), bevel=0.008, grain=2)
    for z in (-0.3, 0.31):
        t.box(put(0, -0.03, z * h), (w, 0.03, 0.09), "wood", tone(colour, 1.0), turn=(0, 0, turn), bevel=0.008)
        t.box(put(0, -0.05, z * h), (w * 0.75, 0.012, 0.035), "iron", "4c4a58", turn=(0, 0, turn), bevel=0.004)


def flowers(t, at, turn, w):
    c, s = math.cos(turn), math.sin(turn)
    put = lambda x, y, z: (at[0] + x * c - y * s, at[1] + x * s + y * c, at[2] + z)
    t.box(put(0, -0.03, -0.02), (w, 0.22, 0.19), "wood", WOOD, turn=(0, 0, turn), bevel=0.014, rough=0.006, cuts=3)
    for k in range(13):
        f = put((k / 12 - 0.5) * (w - 0.10), -0.03 + 0.14 * (t.luck.random() - 0.5), 0.11 + 0.05 * t.luck.random())
        t.rock(f, (0.08, 0.075, 0.07), "tile", ("55702e", "6a8236", "466026")[k % 3], detail=1, planes=4)
    for k in range(10):
        f = put((k / 9 - 0.5) * (w - 0.16), -0.08 + 0.10 * (t.luck.random() - 0.5), 0.17 + 0.06 * t.luck.random())
        t.rock(f, (0.042, 0.04, 0.036), "plain", ("d8402c", "f4ecd8", "f0b838")[k % 3], detail=1, planes=3)


def door(t, at, turn, colour, roof):
    """Planks with iron bands between two posts of stone, a step, and a small roof on brackets."""
    c, s = math.cos(turn), math.sin(turn)
    x0, y0, _ = at
    put = lambda x, y, z: (x0 + x * c - y * s, y0 + x * s + y * c, z)
    box = lambda x, y, z, size, kind, col, lean=0.0, **m: t.box(put(x, y, z), size, kind, col, turn=(lean, 0, turn), **m)
    for i in range(5):
        box(-0.392 + 0.196 * i, -0.02, 0.97, (0.188, 0.07, 1.86), "wood", tone(colour, (1.25, 1.5, 1.1)[i % 3]), bevel=0.012, rough=0.004, cuts=3)
    for z in (0.42, 1.50):
        box(0.02, -0.065, z, (0.86, 0.018, 0.075), "iron", "4c4a58", bevel=0.005, cuts=3, rough=0.003)
    t.rod([put(0.34 + 0.055 * math.cos(a), -0.09, 0.95 + 0.065 * math.sin(a)) for a in (TAU * k / 10 for k in range(11))], 0.011, "steel", "b08a4a", around=6)
    for e in (-1, 1):
        box(e * 0.58, -0.04, 1.02, (0.17, 0.20, 2.0), "stone", "b0a594", bevel=0.03, rough=0.014, cuts=6)
    box(0, -0.05, 2.10, (1.44, 0.24, 0.21), "stone", "b7ab9a", bevel=0.03, rough=0.014, cuts=5)
    box(0, -0.33, 0.03, (1.44, 0.66, 0.16), "stone", "a39a90", bevel=0.035, rough=0.016, cuts=5)
    for e in (-1, 1):
        box(e * 0.72, -0.36, 2.36, (0.09, 0.78, 0.10), "wood", OLD, lean=0.28, bevel=0.016, rough=0.006, cuts=3)
        box(e * 0.72, -0.27, 2.06, (0.08, 0.08, 0.62), "wood", OLD, lean=0.80, bevel=0.014)
    tiles(t, put(0, -0.82, 2.20), 1.72, 0.92, 0.28, 3, turn, roof)


def home(name):
    t = Thing(name, 2048, 100 + len(name) + ord(name[-1]))
    parts = list(blocks(HOMES[name]))
    walls = [(at, size) for kind, _, at, size, _, _ in parts if kind == 0]
    parts = [(k, fired(c) if k == 2 or k == 16 and size[1] > 2 else c, at, size, *turns) for k, c, at, size, *turns in parts]
    roof = next(colour for kind, colour, *_ in parts if kind == 2)

    def hidden(p, but):
        return any(i != but and all(abs(p[k] - at[k]) < size[k] / 2 - 0.03 for k in range(3)) for i, (at, size) in enumerate(walls))

    holes = [(at, size, ry) for kind, c, at, size, ry, _ in parts if kind == 17 and size[2] > 0.7 and size[0] > 0.7 and c != "3a1f5a"]
    for n, (kind, colour, at, size, ry, rz) in enumerate(parts):
        if kind == 0:
            turned = abs(abs(ry) - math.pi / 2) < 0.1
            w, d, h = (size[1], size[0], size[2]) if turned else size
            t.box(at, (w, d, h), "plaster", "efe2c6", bevel=0.03, cuts=12 if h > 2 else 3, rough=0.018 if h > 2 else 0.006)
            frame(t, at, (w, d, h), holes, lambda p, me=walls.index((at, size)): hidden(p, me))
        elif kind == 2:
            gable_roof(t, at, size, ry, colour)
        elif kind == 4:
            boards(t, at, size, ry)
        elif kind == 16 and size[1] > 2 and rz:  # The roof of a lean-to.
            turn = math.pi / 2 if rz < 0 else -math.pi / 2
            long = size[0] + 0.10
            out = math.copysign(math.cos(rz) * long / 2, rz)
            t.box(at, (long, size[1], 0.09), "wood", OLD, turn=(0, -rz, 0), bevel=0.02)
            tiles(t, (at[0] - out, at[1], at[2] - math.sin(abs(rz)) * long / 2 + 0.03), size[1] + 0.06, long, abs(rz), 7, turn, colour)
            wall, whole = min(walls, key=lambda m: abs(m[0][0] - at[0]) + abs(m[0][2] - at[2]))
            n = 7
            for i in range(n):  # Boards close the wedge between its walls and the slope.
                x = wall[0] + ((i + 0.5) / n - 0.5) * whole[0]
                foot = wall[2] + whole[2] / 2 - 0.05
                high = at[2] + (x - at[0]) * math.tan(rz) - 0.02 - foot
                for e in (-1, 1):
                    if high > 0.05:
                        t.box((x, wall[1] + e * (whole[1] / 2 - 0.03), foot + high / 2), (whole[0] / n - 0.008, 0.07, high), "wood", ("8a6040", "7c5334", "96704c")[i % 3], bevel=0.01, grain=2)
            for i in range(6):
                t.box((at[0] - out * 0.86, at[1] + (i / 5 - 0.5) * (size[1] - 0.2), at[2] - math.sin(abs(rz)) * long * 0.43 - 0.10), (0.5, 0.10, 0.11), "wood", OLD, turn=(0, -rz, 0), bevel=0.014)
        elif kind == 17 and colour == "b8aa9b" and size[2] > 0.7:
            window(t, (at[0] + math.cos(ry + math.pi / 2) * 0.02, at[1] + math.sin(ry + math.pi / 2) * 0.02, at[2]), ry, size[0], size[2])
        elif kind == 17 and size[2] > 1.7:
            door(t, at, ry, colour, roof)
        elif kind == 17 and 0.25 < size[0] < 0.4 and size[2] > 0.7:
            shutter(t, at, ry, size[0], size[2], colour)
        elif kind == 17 and colour == "55642a":
            flowers(t, at, ry, size[0])
        elif kind == 1:
            chimney(t, at, size)
    return t


def frame(t, at, size, holes, hidden):
    """The footing of field stones and the old beams of one body of walls."""
    w, d, h = size
    low, top = at[2] - h / 2, at[2] + h / 2
    grown = low < 0.2
    for side in range(4):
        long, half = (w, d / 2) if side % 2 == 0 else (d, w / 2)
        turn = side * math.pi / 2
        c, s = math.cos(turn), math.sin(turn)
        put = lambda a, out, z: (at[0] + a * c + out * s, at[1] + a * s - out * c, z)
        # Every hole in this wall, along it: middle, half its width with shutters, height.
        mine = []
        for p, q, ry in holes:
            if abs(math.remainder(ry - turn, TAU)) < 0.1:
                x, y = p[0] - at[0], p[1] - at[1]
                a, out = x * c + y * s, x * s - y * c
                if abs(out - half) < 0.15 and abs(a) < long / 2:
                    mine.append((a, 0.72 if q[2] > 1.7 else 0.93 * q[0] / 0.98, p[2]))
        if not grown:
            for e in (-1, 1):
                t.box(put(e * (long / 2 - 0.05), half + 0.01, at[2]), (0.11, 0.07, h), "wood", OLD, turn=(0, 0, turn), bevel=0.014, rough=0.006, cuts=3)
            continue
        for z, high in ((-0.02, 0.30), (0.25, 0.25), (0.47, 0.20)):
            a = -long / 2 - 0.05
            while a < long / 2:
                l = min(0.26 + 0.30 * t.luck.random(), long / 2 + 0.06 - a)
                mid, out = a + l / 2, half + 0.015 + 0.025 * t.luck.random()
                a += l
                stop = l < 0.08 or any(abs(mid - m) < 0.62 and z2 < 1.2 and wide == 0.72 for m, wide, z2 in mine)
                if not stop and not hidden(put(mid, out, 0.3)):
                    t.box(put(mid, out, z), (l - 0.014, 0.18, high - 0.012), "stone", TONES[int(t.luck.random() * 5)], turn=(0, 0, turn), bevel=0.035, rough=0.02, cuts=2)

        def beam(a, z, wide, high, lean=0.0):
            if abs(a) < long / 2 - 0.02 and not hidden(put(a, half + 0.05, z)):
                flat = wide > high
                t.box(put(a, half + 0.015, z), (wide, 0.12 if flat else 0.10, high), "wood", OLD, turn=(0, lean, turn), bevel=0.022, rough=0.014, cuts=9)

        floors, z = [], 0.6
        for up in [2.66 + 2.4 * k for k in range(4) if 2.66 + 2.4 * k < top - 0.9] + [top - 0.12]:
            beam(0, up, long + 0.14, 0.20)
            floors.append((z, up - 0.1))
            z = up + 0.1
        for e in (-1, 1):
            beam(e * (long / 2 - 0.07), (0.55 + top) / 2, 0.22, top - 0.55)
        for n, (a, b) in enumerate(floors):
            if n == 0 and len(floors) > 1:
                continue  # Below, the plaster is left plain.
            here = sorted((m, wide) for m, wide, z2 in mine if a - 0.7 < z2 < b + 0.1)
            edge = -long / 2 + 0.18
            free = []
            for m, wide in here:
                free.append((edge, m - wide))
                edge = m + wide
            free.append((edge, long / 2 - 0.18))
            mid, high = (a + b) / 2, b - a
            for i, (l, r) in enumerate(free):
                if i:
                    beam(l, mid, 0.14, high)
                if i < len(free) - 1:
                    beam(r, mid, 0.14, high)
                gap = r - l - 0.14
                if gap > 2.3:
                    beam((l + r) / 2, mid, 0.15, high)
                    spans = [(l, (l + r) / 2, 1), ((l + r) / 2, r, -1)]
                else:
                    spans = [(l, r, 1), (l, r, -1)] if gap > 1.0 else [(l, r, 1 if (l + r) > 0 else -1)] if gap > 0.4 else []
                for p, q, way in spans:
                    run = q - p - 0.25
                    beam((p + q) / 2, mid, 0.13, math.hypot(run, high) - 0.08, lean=way * math.atan2(run, high))


def gable_roof(t, at, size, ry, colour):
    """Two slopes of tiles on boards, rafters under them, and a ridge."""
    w, d, h = size
    small = w < 2.5
    pitch, slope = math.atan2(h, d / 2), math.hypot(h, d / 2)
    c, s = math.cos(ry), math.sin(ry)
    put = lambda a, b, z: (at[0] + a * c - b * s, at[1] + a * s + b * c, at[2] + z)
    for e, turn in ((-1, ry), (1, ry + math.pi)):
        t.box(put(0, e * d / 4, h / 2), (w - 0.1, slope, 0.08), "wood", OLD, turn=(-e * pitch, 0, ry), bevel=0.02)
        rows = max(3, round(slope / 0.31))
        tiles(t, put(0, e * d / 2, 0.0), w + 0.08, slope + 0.05, pitch, rows, turn, colour)
        if not small:
            n = round(w / 0.7)
            for i in range(n + 1):
                t.box(put((i / n - 0.5) * (w - 0.5), e * d * 0.45, h * 0.1 - 0.1), (0.11, 0.62, 0.13), "wood", OLD, turn=(-e * pitch, 0, ry), bevel=0.015)
        for g in (-1, 1):
            t.box(put(g * (w / 2 + 0.02), e * d / 4, h / 2 + 0.02), (0.07, slope + 0.06, 0.13 if small else 0.24), "wood", WOOD, turn=(-e * pitch, 0, ry), bevel=0.015, rough=0.006, cuts=7)
    n = max(3, round((w + 0.16) / 0.41))
    r = 0.10 if small else 0.155
    for i in range(n):
        long = (w + 0.16) / n
        t.lathe(put(-(w + 0.16) / 2 + long * i, 0, h + 0.03), [(r, 0), (r * 0.97, long + 0.02)], "tile", tone(colour, (0.9, 1.0, 0.8)[i % 3]), turn=(0, math.pi / 2, ry), around=12)


def boards(t, at, size, ry):
    """The triangle under a roof, in boards, at both ends."""
    w, d, h = size
    c, s = math.cos(ry), math.sin(ry)
    n = max(5, round(d / 0.28))
    for e in (-1, 1):
        for i in range(n):
            b = (i + 0.5) / n * d - d / 2
            high = (1 - abs(b) / (d / 2)) * h * 0.95
            if high > 0.06:
                a = e * (w / 2 - 0.02)
                t.box((at[0] + a * c - b * s, at[1] + a * s + b * c, at[2] + high / 2), (0.07, d / n - 0.008, high), "wood", ("8a6040", "7c5334", "96704c")[i % 3], turn=(0, 0, ry), bevel=0.01, grain=2)


def chimney(t, at, size):
    x, y, mid = at
    w, _, h = size
    low = mid - h / 2
    n = round(h / 0.235)
    q = w / 4
    for k in range(n):
        for i, (a, b) in enumerate(((-q, -q), (q, -q), (q, q), (-q, q))):
            t.box((x + a, y + b, low + h * (k + 0.5) / n), (w / 2, w / 2, h / n - 0.01), "stone", TONES[(i * 2 + k) % 5], bevel=0.022, rough=0.014, cuts=1, turn=(0, 0, 0.05 * (t.luck.random() - 0.5)))
    t.box((x, y, low + h), (w + 0.22, w + 0.22, 0.14), "stone", "b0a594", bevel=0.03, rough=0.014, cuts=3)
    for a in (-0.13, 0.13):
        t.lathe((x + a, y, low + h + 0.06), [(0.10, 0), (0.085, 0.05), (0.08, 0.28), (0.095, 0.32)], "tile", "a8583c", around=12)


def ring(t, r, z, high, deep, count, kind, colours, **more):
    """A course of blocks around a round wall; `r` is where its outside is."""
    step = TAU / count
    off = step * t.luck.random()
    for i in range(count):
        a = off + step * i
        jut = 0.006 * t.luck.random()
        t.box(((r - deep / 2 + jut) * math.cos(a), (r - deep / 2 + jut) * math.sin(a), z), (step * r - 0.016, deep, high - 0.014), kind, colours[int(t.luck.random() * len(colours))], turn=(0, 0, a + math.pi / 2), **more)


def tower():
    """The bell tower: brick between bands of stone, a clock, shutters before the bell, and a
    pointed roof of tiles with a cock on top."""
    t = Thing("tower", 2048, 41)
    R = 2.4
    light = ("b8aa9b", "a89a8d", "c4b6a4", "b0a594")
    t.lathe((0, 0, -0.5), [(R - 0.014 if t.fine else R, 0), (R - 0.014 if t.fine else R, 14.4)], "stone", "8a6a5c", around=72, lid=False)
    for z, high, out in ((0.10, 0.34, 0.20), (0.42, 0.32, 0.17), (0.72, 0.30, 0.13)):
        ring(t, R + out, z, high, 0.34, 24, "stone", light, bevel=0.035, rough=0.016, cuts=2)
    for z in (5.6, 10.0 - 0.62, 13.66):
        ring(t, R + 0.09, z, 0.20, 0.26, 26, "stone", light, bevel=0.022, rough=0.008, cuts=2)
        ring(t, R + 0.15, z + 0.19, 0.17, 0.32, 26, "stone", light, bevel=0.022, rough=0.008, cuts=2)

    def opening(a, z, w, h, louvres=False):
        """A narrow window in a surround of light stone, `a` being where it looks."""
        turn = a + math.pi / 2
        c, s = math.cos(turn), math.sin(turn)
        put = lambda x, out, zz: ((R + out) * math.cos(a) + x * c, (R + out) * math.sin(a) + x * s, z + zz)
        box = lambda x, out, zz, size, kind, col, lean=(0, 0), **m: t.box(put(x, out, zz), size, kind, col, turn=(lean[0], lean[1], turn), **m)
        box(0, -0.02, 0, (w, 0.10, h), "glass" if not louvres else "plain", "26324e" if not louvres else "1a141c", bevel=0.005)
        n = max(3, round(h / 0.34))
        for e in (-1, 1):
            for k in range(n):
                wide = 0.17 + 0.07 * (k % 2)
                box(e * (w / 2 + wide / 2 - 0.02), -0.01, (k + 0.5) / n * h - h / 2, (wide, 0.20, h / n - 0.012), "stone", light[(k + e) % 4], bevel=0.018, rough=0.008, cuts=1)
        for k in range(5):  # A flat arch.
            f = (k - 2) / 2
            box(f * (w / 2 + 0.06), 0.0, h / 2 + 0.12 - 0.03 * abs(f), (w / 4 + 0.04, 0.22, 0.28), "stone", light[k % 4], lean=(0, f * 0.22), bevel=0.018, rough=0.008, cuts=1)
        box(0, 0.04, -h / 2 - 0.05, (w + 0.42, 0.28, 0.12), "stone", "b0a594", bevel=0.02, rough=0.008, cuts=2)
        if louvres:
            for k in range(7):
                box(0, 0.05, (k + 0.5) / 7 * h - h / 2, (w - 0.03, 0.17, 0.035), "wood", ("386555", "427262", "315a4b")[k % 3], lean=(0.7, 0), bevel=0.008, rough=0.003, cuts=3)
            for e in (-1, 1):
                box(e * (w / 2 - 0.03), 0.06, 0, (0.08, 0.12, h), "wood", "315a4b", bevel=0.01)
        else:
            box(0, 0.035, 0, (0.04, 0.03, h), "iron", "4c4a58", bevel=0.005)
            for zz in (-0.2, 0.2):
                box(0, 0.035, zz * h * 1.2, (w, 0.03, 0.035), "iron", "4c4a58", bevel=0.005)

    south = -math.pi / 2
    opening(south + 0.22, 3.5, 0.5, 1.0)
    opening(south - 0.30, 7.35, 0.5, 1.0)
    opening(south + 1.9, 4.3, 0.5, 1.0)
    opening(south - 1.9, 7.9, 0.5, 1.0)
    for k in range(4):
        opening(south + k * math.pi / 2, 12.72 if k else 12.86, 1.0, 1.15 if k else 0.9, louvres=True)
    # The door, in a pointed surround.
    f = -R
    t.box((0, f - 0.02, 1.02), (1.16, 0.10, 2.04), "plain", "1a141c", bevel=0.005)
    for i in range(6):
        t.box((-0.48 + 0.192 * i, f - 0.10, 1.03), (0.184, 0.07, 2.0), "wood", ("6e492f", "7c5334", "634027")[i % 3], bevel=0.012, rough=0.004, cuts=3)
    for z in (0.5, 1.6):
        t.box((0, f - 0.145, z), (1.06, 0.02, 0.08), "iron", "4c4a58", bevel=0.005, cuts=3, rough=0.003)
        for k in range(6):
            t.lathe((-0.45 + 0.18 * k, f - 0.152, z), [(0.02, 0), (0.015, 0.012), (0.0001, 0.017)], "iron", IRON, turn=(math.pi / 2, 0, 0), around=8, lid=False)
    t.rod([(0.38 + 0.06 * math.cos(a), f - 0.17, 1.02 + 0.07 * math.sin(a)) for a in (TAU * k / 10 for k in range(11))], 0.012, "steel", "b08a4a", around=6)
    for e in (-1, 1):
        for k in range(6):
            wide = 0.26 + 0.08 * (k % 2)
            t.box((e * (0.57 + wide / 2), f - 0.02, 0.18 + 0.345 * k), (wide, 0.36, 0.333), "stone", light[(k + e) % 4], bevel=0.025, rough=0.01, cuts=2)
    for k in range(7):
        g = (k - 3) / 3
        t.box((g * 0.72, f - 0.03, 2.27 - 0.07 * abs(g)), (0.25, 0.38, 0.38), "stone", "c4b6a4" if k == 3 else light[k % 4], turn=(0, g * 0.24, 0), bevel=0.025, rough=0.01, cuts=1)
    t.box((0, f - 0.42, 0.04), (1.9, 0.60, 0.18), "stone", "a39a90", bevel=0.035, rough=0.016, cuts=5)
    t.box((0, f - 0.80, -0.02), (2.3, 0.44, 0.14), "stone", "948b86", bevel=0.035, rough=0.016, cuts=5)
    # The clock: a drum of stone that stands out of the round wall.
    z, flat = 11.06, (math.pi / 2, 0, 0)
    t.lathe((0, -1.85, z), [(1.36, 0), (1.36, 0.62), (1.30, 0.70), (1.14, 0.70), (1.10, 0.64)], "stone", "b8aa9b", turn=flat, around=48, rough=0.006, lid=False)
    t.lathe((0, -2.49, z), [(1.12, 0), (0.0001, 0.001)], "plaster", "f4e3a0", turn=flat, around=48, lid=False)
    for r in (1.07, 0.74):
        t.rod([(math.cos(a) * r, -2.50, z + math.sin(a) * r) for a in (TAU * k / 40 for k in range(41))], 0.018, "steel", "a87c34", around=6)
    for k in range(12):
        a = TAU * k / 12
        big = k % 3 == 0
        t.box((math.sin(a) * 0.90, -2.505, z + math.cos(a) * 0.90), (0.085 if big else 0.05, 0.03, 0.24 if big else 0.18), "iron", "3a2c38", turn=(0, a, 0), bevel=0.006)
    for a, long, wide in ((-0.9, 0.56, 0.10), (0.62, 0.86, 0.07)):
        for off, l, w in ((long / 2 - 0.08, long, wide), (long - 0.10, 0.16, wide * 2.0)):
            t.box((math.sin(a) * off, -2.545, z + math.cos(a) * off), (w, 0.025, l), "iron", "2e2433", turn=(0, a, 0), bevel=0.008)
    t.lathe((0, -2.54, z), [(0.09, 0), (0.08, 0.04), (0.0001, 0.06)], "steel", "b08a4a", turn=flat, around=14, lid=False)
    # Brackets under the eaves, the roof, and what is on top.
    for k in range(16):
        a = TAU * (k + 0.5) / 16
        p = lambda r, z: (r * math.cos(a), r * math.sin(a), z)
        t.box(p(R + 0.36, 13.90), (0.13, 0.86, 0.14), "wood", OLD, turn=(0, 0, a + math.pi / 2), bevel=0.018, rough=0.006, cuts=2)
        t.rod([p(R + 0.08, 13.38), p(R + 0.30, 13.62), p(R + 0.66, 13.84)], 0.055, "wood", OLD, around=8)
    low, high, wide = 13.86, 4.9, 3.31
    t.lathe((0, 0, low), [(0.01, 0.0), (wide - 0.06, 0), (wide - 0.06, 0.05), (0.05, high - 0.06)], "wood", OLD, around=36, lid=False)
    rows, pitch = 17, math.atan2(high, wide)
    slope = math.hypot(high, wide) / rows
    for j in range(rows):
        f = (j + 0.45) / rows
        r = wide * (1 - f)
        n = max(6, round(TAU * r / 0.40))
        for i in range(n):
            a = TAU * (i + 0.5 * (j % 2)) / n
            k = t.luck.random()
            t.box((r * math.cos(a), r * math.sin(a), low + high * f + 0.045), (TAU * r / n * 1.03, slope * 1.42, 0.05), "tile", ("a2302a", "8f2428", "b43a30", "7c2026", "98382c")[int(k * 5)],
                  turn=(pitch - 0.07 + 0.03 * (k - 0.5), 0.03 * (t.luck.random() - 0.5), a + math.pi / 2), bevel=0.014, rough=0.006, cuts=1, grain=1)
    t.lathe((0, 0, low + high - 0.32), [(0.20, 0), (0.15, 0.10), (0.07, 0.30), (0.05, 0.62), (0.13, 0.70), (0.16, 0.80), (0.12, 0.92), (0.0001, 0.98)], "steel", "b08a4a", around=18, lid=False)
    t.rod([(0, 0, low + high + 0.5), (0, 0, low + high + 1.5)], 0.022, "iron", "4c4a58")
    for a, b in (((-0.5, 0), (0.5, 0)), ((0, -0.5), (0, 0.5))):
        t.rod([(*a, low + high + 0.9), (*b, low + high + 0.9)], 0.014, "iron", "4c4a58", around=6)
    top = low + high + 1.28  # The cock turns its breast into the west wind.
    t.box((-0.02, 0, top), (0.40, 0.03, 0.20), "steel", "c08f3c", bevel=0.01, taper=(0.8, 1))
    t.box((-0.20, 0, top + 0.18), (0.13, 0.03, 0.26), "steel", "c08f3c", turn=(0, -0.3, 0), bevel=0.01)
    t.box((-0.30, 0, top + 0.27), (0.12, 0.02, 0.05), "steel", "c08f3c", bevel=0.006)
    for k in range(3):
        t.box((0.24 + 0.05 * k, 0, top + 0.14 + 0.03 * k), (0.08, 0.025, 0.36), "steel", "c08f3c", turn=(0, 0.35 + 0.35 * k, 0), bevel=0.01)
    # The bricks are only in the sculpture: the lean wall is smooth and wears their picture.
    if t.fine:
        red = ("a3463c", "93392f", "b0564a", "8a3a3a", "b56a52")
        rows = round(14.0 / 0.215)
        for j in range(rows):
            ring(t, R + 0.004, 0.0 + 0.215 * j, 0.215, 0.16, 32, "stone", red, bevel=0.018, rough=0.005)
    return t


def well():
    """The well on the square: a ring of laid stones, two posts, a windlass and a tiled roof."""
    t = Thing("well", 1024, 43)
    for j, (z, high) in enumerate(((0.10, 0.28), (0.36, 0.25), (0.60, 0.23))):
        ring(t, 1.10 - 0.015 * j, z, high, 0.28, 15, "stone", TONES, bevel=0.035, rough=0.02, cuts=3)
    ring(t, 1.17, 0.80, 0.16, 0.42, 12, "stone", ("b0a594", "b7ab9a", "a39a90"), bevel=0.03, rough=0.014, cuts=3)
    t.lathe((0, 0, 0.0), [(0.86, 0), (0.86, 0.80)], "stone", "5c5258", around=30, lid=False)
    t.lathe((0, 0, 0.42), [(0.85, 0), (0.0001, 0.001)], "glass", "2c4a5c", around=30, lid=False)
    for e in (-1, 1):
        t.box((e * 1.0, 0, 1.25), (0.16, 0.16, 2.1), "wood", WOOD, bevel=0.022, rough=0.014, cuts=8)
        for s in (-1, 1):
            t.box((e * 1.0, s * 0.30, 1.98), (0.09, 0.09, 0.72), "wood", OLD, turn=(s * 0.85, 0, 0), bevel=0.014)
        t.box((e * 1.0, 0, 2.18), (0.13, 1.9, 0.13), "wood", OLD, bevel=0.018, rough=0.008, cuts=6)
    gable_roof(t, (0, 0, 2.12), (2.9, 2.46, 0.92), 0.0, "a2402f")
    t.rod([(-1.22, 0, 1.42), (1.22, 0, 1.42)], 0.045, "iron", "4c4a58", around=10)
    t.lathe((-0.62, 0, 1.42), [(0.13, 0), (0.125, 0.3), (0.125, 0.94), (0.13, 1.24)], "wood", "8a6040", turn=(0, math.pi / 2, 0), around=18, rough=0.01)
    for k in range(9):
        t.lathe((-0.20 + 0.045 * k, 0, 1.42), [(0.142, 0), (0.162, 0.022), (0.142, 0.044)], "plain", "a88c5e", turn=(0, math.pi / 2, 0), around=16, lid=False)
    t.rod([(1.20, 0, 1.42), (1.24, -0.02, 1.42), (1.25, -0.30, 1.30), (1.27, -0.31, 1.30), (1.48, -0.31, 1.30)], 0.022, "iron", "4c4a58")
    t.rod([(0.05, -0.15, 1.42), (0.05, -0.15, 1.1)], 0.016, "plain", "a88c5e", around=6)
    bucket(t, (0.62, -0.98, 0.88), 0.15, 0.28)
    bucket(t, (-1.45, -0.55, 0.0), 0.20, 0.36)
    return t


THINGS = {"tower": tower, "well": well, **{n: (lambda n=n: home(n)) for n in HOMES if n.startswith("home")}}
