"""The blacksmith's corner of Noonstead: what stands there, piece by piece.

Every thing keeps the place, the size and the colours of the simple one it stands in for, so
doors, windows and paths still fit. Blender's -y is the front, which is south in the town."""
import math

from clay import Thing

TAU = 2 * math.pi
WOOD, OLD, IRON, STONE = "7c5334", "54372a", "6e7284", "a39a90"
TONES = ("a39a90", "948b86", "b0a594", "8d8890", "a5958a")


def anvil():
    t = Thing("anvil", 1024, 3)
    # The stump: bark around it, rings on top, an iron hoop.
    t.lathe((0, 0, 0), [(0.37, 0), (0.335, 0.08), (0.315, 0.28), (0.31, 0.50), (0.30, 0.535)], "bark", "5f4434", rough=0.02, around=32, lid=False)
    t.lathe((0, 0, 0.50), [(0.30, 0), (0.298, 0.03), (0.27, 0.042), (0.0001, 0.040)], "wood", "b08458", around=28, rough=0.01, lid=False)
    t.lathe((0, 0, 0.36), [(0.318, 0), (0.332, 0.004), (0.330, 0.050), (0.315, 0.055)], "iron", IRON, around=28, lid=False)
    for x in (-0.24, 0.24):
        t.rod([(x, -0.10, 0.50), (x, -0.10, 0.57), (x * 0.72, -0.10, 0.575)], 0.014, "iron", "4c4a58", around=6)
        t.rod([(x, 0.10, 0.50), (x, 0.10, 0.57), (x * 0.72, 0.10, 0.575)], 0.014, "iron", "4c4a58", around=6)
    # Foot, waist, body and face are one casting.
    t.box((0, 0, 0.575), (0.48, 0.30, 0.075), "iron", IRON, bevel=0.02, rough=0.006, cuts=2, taper=(0.78, 0.82))
    t.box((0, 0, 0.655), (0.30, 0.19, 0.12), "iron", IRON, bevel=0.03, cuts=1, taper=(0.9, 0.92))
    t.box((0.04, 0, 0.755), (0.48, 0.20, 0.12), "iron", IRON, bevel=0.022, rough=0.004, cuts=2, taper=(1.12, 1.16))
    t.box((0.05, 0, 0.823), (0.56, 0.245, 0.036), "iron", "868b9c", bevel=0.008, cuts=3, rough=0.003)
    t.box((0.345, 0, 0.795), (0.13, 0.17, 0.06), "iron", IRON, bevel=0.015, taper=(1.0, 1.25))
    # The horn, drawn out to a point and a little up.
    t.rod([(-0.20, 0, 0.765), (-0.28, 0, 0.768), (-0.38, 0, 0.778), (-0.47, 0, 0.792), (-0.54, 0, 0.808), (-0.565, 0, 0.814)], [0.098, 0.09, 0.07, 0.045, 0.018, 0.006], "iron", "7c8192", around=16)
    t.box((0.29, -0.055, 0.842), (0.035, 0.035, 0.004), "plain", "14121c", bevel=0.002)
    # The iron in work, and the hammer lying next to it.
    t.rod([(-0.12, -0.03, 0.853), (0.05, 0.015, 0.855), (0.16, 0.045, 0.856)], [0.019, 0.02, 0.017], "plain", "ff7a1c", glow=1.0, around=8)
    t.rod([(0.16, 0.045, 0.856), (0.34, 0.10, 0.86), (0.50, 0.15, 0.868)], [0.017, 0.016, 0.014], "iron", "5a3a38", around=8)
    return t


def hammer(t, at, turn, long=0.36, big=1.0):
    from mathutils import Euler, Vector

    q = Euler(turn).to_matrix()
    put = lambda x, y, z: tuple(Vector(at) + q @ Vector((x, y, z)))
    t.rod([put(0, 0, 0), put(0, 0, long * 0.5), put(0, 0, long)], [0.019 * big, 0.016 * big, 0.018 * big], "wood", "a87a4c", around=10)
    t.box(put(0.01, 0, long), (0.13 * big, 0.058 * big, 0.06 * big), "iron", "767b8c", turn=turn, bevel=0.009, rough=0.003, cuts=1)
    t.box(put(0.075 * big, 0, long), (0.03 * big, 0.066 * big, 0.068 * big), "iron", "9298a8", turn=turn, bevel=0.01)


def forge():
    """A hearth of laid stones with coals in it, a hood on two pillars, and bellows."""
    t = Thing("forge", 2048, 7)
    tones = ("a39a90", "948b86", "b0a594", "8d8890", "a5958a")

    def course(x0, x1, y, z, high, along, out):
        """One row of stones along a side; `out` is where that side faces."""
        at = x0
        while at < x1 - 0.02:
            long = min(0.22 + 0.24 * t.luck.random(), x1 - at)
            if x1 - at - long < 0.12:
                long = x1 - at
            mid, deep = at + long / 2, 0.20 + 0.03 * t.luck.random()
            jut = 0.012 * t.luck.random()
            where = (mid, y + out * jut, z) if along == "x" else (y + out * jut, mid, z)
            size = (long - 0.014, deep, high - 0.014) if along == "x" else (deep, long - 0.014, high - 0.014)
            turn = tuple((t.luck.random() - 0.5) * 0.035 for _ in range(3))
            t.box(where, size, "stone", tones[int(t.luck.random() * 5)], turn=turn, bevel=0.026, rough=0.022, cuts=3)
            at += long

    t.box((0, 0, 0.43), (1.72, 1.12, 0.84), "stone", "4a4048", bevel=0.01)
    for row, (z, high) in enumerate(((0.12, 0.25), (0.35, 0.21), (0.555, 0.20), (0.745, 0.18))):
        s = 0.0 if row % 2 else 0.10
        # The front has an arch for the wood, so its stones leave the middle free.
        for a, b in ((-0.95 + s * 0, -0.34), (0.34, 0.95)) if row < 2 else ((-0.95, 0.95),):
            course(a, b, -0.56, z, high, "x", -1)
        course(-0.95, 0.95, 0.56, z, high, "x", 1)
        for x, o in ((-0.86, -1), (0.86, 1)):
            course(-0.47, 0.47, x, z, high, "y", o)
    for i in range(7):
        a = math.pi * (i + 0.5) / 7
        t.box((math.cos(a) * 0.37, -0.60, 0.13 + math.sin(a) * 0.33), (0.15, 0.22, 0.125), "stone", "b7a78f" if i == 3 else tones[i % 5], turn=(0, math.pi / 2 - a + math.pi / 2, 0), bevel=0.02, rough=0.012, cuts=1)
    t.box((0, -0.50, 0.17), (0.62, 0.08, 0.34), "plain", "120d14", bevel=0.005)
    for i, (x, r) in enumerate(((-0.17, 0.065), (0.0, 0.075), (0.17, 0.06), (-0.08, 0.06), (0.09, 0.065))):
        z = 0.07 if i < 3 else 0.185
        t.rod([(x, -0.70 + 0.02 * i, z), (x + 0.01, -0.52, z + 0.005)], r, "bark", "6b4a36", around=10)
        t.lathe((x, -0.70 + 0.02 * i - 0.004, z), [(r * 0.96, 0), (0.0001, 0.004)], "wood", "c89a68", turn=(math.pi / 2, 0, 0), around=10, lid=False)
    # A rim of flat slabs around the coals.
    for x, y, w, d in ((-0.62, -0.53, 0.72, 0.27), (0.10, -0.54, 0.70, 0.29), (0.70, -0.53, 0.52, 0.26), (-0.84, 0.05, 0.27, 0.88), (0.84, 0.05, 0.28, 0.88), (-0.45, 0.55, 1.0, 0.25), (0.5, 0.55, 0.9, 0.26)):
        t.box((x, y, 0.875), (w - 0.012, d, 0.10), "stone", tones[int(t.luck.random() * 5)], bevel=0.022, rough=0.014, cuts=4, turn=(0, 0, 0.02 * (t.luck.random() - 0.5)))
    t.box((0, 0.03, 0.84), (1.40, 0.84, 0.06), "plain", "1a1218", bevel=0.005)
    for i in range(70):
        x, y = (t.luck.random() - 0.5) * 1.26, 0.03 + (t.luck.random() - 0.5) * 0.72
        near = math.hypot(x / 0.5, (y - 0.03) / 0.3)
        r = 0.042 + 0.035 * t.luck.random()
        hot = near < 1.0
        z = 0.885 + 0.07 * max(0, 1 - near * 0.8) + 0.02 * t.luck.random()
        t.rock((x, y, z), (r, r * 0.85, r * 0.75), "plain", ("ff6a14", "ff9a2a", "e8430c")[i % 3] if hot else ("2a2028", "3a2a2c")[i % 2], detail=1, planes=6, glow=1.0 if hot else 0.0)
    # Pillars, a beam over them, and the hood: a frame of iron with plates.
    for x in (-0.80, 0.80):
        for k in range(5):
            t.box((x + 0.012 * (k % 2), 0.47, 1.03 + 0.215 * k), (0.27 - 0.02 * (k % 2), 0.25, 0.205), "stone", tones[(k + int(x > 0) * 2) % 5], bevel=0.024, rough=0.014, cuts=2, turn=(0, 0, 0.05 * (t.luck.random() - 0.5)))
    t.box((0, 0.44, 2.08), (1.98, 0.34, 0.15), "wood", OLD, bevel=0.025, rough=0.016, cuts=6)
    for x in (-0.84, 0.84):
        t.rod([(x, -0.50, 2.04), (x, -0.08, 2.03), (x, 0.40, 2.02)], 0.022, "iron", "4c4a58")
        t.rod([(x, 0.34, 1.52), (x, 0.0, 1.78), (x, -0.36, 2.02)], 0.020, "iron", "4c4a58")
    t.rod([(-0.90, -0.50, 2.04), (0, -0.52, 2.04), (0.90, -0.50, 2.04)], 0.026, "iron", "4c4a58")
    # The hood narrows upwards in courses of small stones, each a little further in.
    rings = 8
    for k in range(rings):
        f = k / rings
        w, d = 1.94 * (1 - f) + 0.62 * f, 1.10 * (1 - f) + 0.58 * f
        cy, z, high = 0.02 * (1 - f) + 0.26 * f, 2.20 + 0.155 * k, 0.16
        t.box((0, cy, z), (w - 0.18, d - 0.18, high), "stone", "4a4048", bevel=0.01)
        for side in range(4):
            long = w if side % 2 == 0 else d - 0.16
            count = max(2, round(long / 0.27))
            for i in range(count):
                a = -long / 2 + long * (i + 0.5 + (0.0 if k % 2 else 0.0)) / count
                half = (d if side % 2 == 0 else w) / 2 - 0.07
                x, y = {0: (a, -half), 2: (a, half), 1: (half, a), 3: (-half, a)}[side]
                s = (long / count - 0.012, 0.16, high - 0.01)
                s = s if side % 2 == 0 else (s[1], s[0], s[2])
                lean = 0.16
                turn = {0: (-lean, 0, 0), 2: (lean, 0, 0), 1: (0, -lean, 0), 3: (0, lean, 0)}[side]
                t.box((x, y + cy, z), s, "stone", tones[int(t.luck.random() * 5)], turn=turn, bevel=0.02, rough=0.012, cuts=1)
    for k in range(4):
        z = 3.43 + 0.165 * k
        for i, (x, y) in enumerate(((-0.14, -0.14), (0.14, -0.14), (0.14, 0.14), (-0.14, 0.14))):
            t.box((x * (1 if (k + i) % 2 else 0.96), y + 0.27, z), (0.28, 0.28, 0.16), "stone", tones[(i + k) % 5], bevel=0.02, rough=0.013, cuts=1, turn=(0, 0, 0.06 * (t.luck.random() - 0.5)))
    t.box((0, 0.27, 4.045), (0.74, 0.74, 0.09), "stone", "b0a594", bevel=0.022, rough=0.012, cuts=3)
    # Bellows: two boards, folded leather between them, a nozzle into the fire.
    x, z = -1.42, 0.62
    for s, lean in ((1, 0.20), (-1, 0.0)):
        t.box((x, 0.02, z + s * 0.16), (0.74, 0.50, 0.045), "wood", WOOD, bevel=0.02, turn=(0, lean, 0), cuts=2, rough=0.006)
    for k in range(4):
        f = (k + 0.5) / 4 - 0.5
        t.box((x + 0.02, 0.02, z + f * 0.28), (0.64 + 0.05 * (k % 2), 0.43 + 0.05 * (k % 2), 0.075), "leather", "8a4f35", bevel=0.03, turn=(0, 0.1 + 0.18 * f, 0), cuts=3, rough=0.01)
    t.rod([(x + 0.34, 0.02, z), (x + 0.50, 0.02, z + 0.08), (x + 0.66, 0.02, z + 0.20)], [0.07, 0.05, 0.036], "iron", IRON, around=12)
    t.rod([(x - 0.33, 0.02, z + 0.24), (x - 0.50, 0.02, z + 0.32), (x - 0.64, 0.02, z + 0.40)], 0.022, "wood", "a87a4c")
    for dx, dy in ((-0.28, -0.18), (-0.28, 0.20), (0.24, -0.18), (0.24, 0.20)):
        t.box((x + dx, dy, 0.22), (0.07, 0.07, 0.46), "wood", OLD, bevel=0.012)
    return t


def rack():
    """The frame with horseshoes, tongs, hammers and a blade, and the bucket below."""
    t = Thing("rack", 1024, 11)
    for x in (-0.85, 0.85):
        t.box((x, 0, 0.98), (0.12, 0.12, 1.96), "wood", WOOD, bevel=0.018, rough=0.014, cuts=7)
        t.box((x, 0, 0.05), (0.15, 0.62, 0.10), "wood", OLD, bevel=0.02, rough=0.008, cuts=3)
        for s in (-1, 1):
            t.box((x, s * 0.15, 0.24), (0.07, 0.07, 0.42), "wood", OLD, turn=(s * 0.62, 0, 0), bevel=0.012)
        t.lathe((x, 0, 1.96), [(0.07, 0), (0.075, 0.03), (0.0001, 0.075)], "iron", IRON, around=10, lid=False)
    for z in (1.02, 1.74):
        t.box((0, 0, z), (1.98, 0.075, 0.125), "wood", WOOD, bevel=0.018, rough=0.012, cuts=8)
    for z in (1.02, 1.74):
        for x in (-0.85, 0.85):
            t.lathe((x, -0.065, z), [(0.02, 0), (0.016, 0.012), (0.0001, 0.018)], "iron", IRON, turn=(math.pi / 2, 0, 0), around=8, lid=False)
    for i, x in enumerate((-0.62, -0.36, -0.10)):
        t.rod([(x, -0.03, 1.72), (x, -0.10, 1.705), (x, -0.115, 1.735)], 0.009, "iron", "4c4a58", around=6)
        r, pts = 0.088 + 0.006 * i, []
        for k in range(13):
            a = -0.72 + (math.pi + 1.44) * k / 12
            pts.append((x + math.cos(a) * r, -0.085 - 0.012 * (i % 2), 1.63 + math.sin(a) * r * 1.16))
        t.rod(pts, [0.013 + 0.006 * math.sin(math.pi * k / 12) for k in range(13)], "iron", ("7c8192", "6e7284", "858a9a")[i], around=6)
    hammer(t, (0.16, -0.085, 1.30), (0, 0.03, 0), 0.40, 1.1)
    hammer(t, (0.36, -0.085, 1.36), (0, -0.05, 0), 0.33, 0.8)
    for s in (-1, 1):  # Tongs.
        t.rod([(0.53 + s * 0.045, -0.08, 1.06), (0.53 + s * 0.035, -0.08, 1.34), (0.53, -0.08 - s * 0.008, 1.55), (0.53 - s * 0.035, -0.08, 1.62), (0.53 - s * 0.008, -0.08, 1.69)], 0.0105, "iron", IRON, around=6)
    # The blade is hung up by its guard.
    t.box((0.70, -0.085, 1.27), (0.072, 0.014, 0.74), "steel", "aeb6c8", bevel=0.006, cuts=1)
    t.box((0.70, -0.085, 0.87), (0.05, 0.012, 0.10), "steel", "aeb6c8", bevel=0.005, turn=(0, 0.785, 0))
    t.box((0.70, -0.085, 1.65), (0.24, 0.032, 0.036), "steel", "b08a4a", bevel=0.01, cuts=2)
    t.rod([(0.70, -0.085, 1.66), (0.70, -0.085, 1.74), (0.70, -0.085, 1.82)], [0.019, 0.022, 0.017], "leather", "5a3426", around=10)
    t.lathe((0.70, -0.085, 1.82), [(0.012, 0), (0.032, 0.02), (0.032, 0.035), (0.0001, 0.056)], "steel", "b08a4a", around=10, lid=False)
    bucket(t, (-0.45, -0.42, 0), 0.25, 0.44)
    return t


def bucket(t, at, r, high, water="3f6f86"):
    x, y, z = at
    n = 13
    for i in range(n):
        a = TAU * i / n
        wide = TAU * r / n * 1.08
        t.box((x + math.cos(a) * r * 0.95, y + math.sin(a) * r * 0.95, z + high / 2), (0.034, wide, high * (1 + 0.03 * t.luck.random())), "wood", ("7c5334", "8a6040", "6e492f")[i % 3], turn=(0, 0.09, a), bevel=0.008)
    for h in (0.2, 0.78):
        k = r * (0.955 + 0.10 * h)
        t.lathe((x, y, z + high * h), [(k + 0.018, 0), (k + 0.024, 0.006), (k + 0.026, 0.036), (k + 0.02, 0.042)], "iron", IRON, around=26, lid=False)
    t.lathe((x, y, z + high * 0.82), [(r * 0.93, 0), (0.0001, 0.001)], "glass", water, around=20, lid=False)
    t.rod([(x + math.cos(a) * r * 1.02, y - 0.02 - 0.10 * math.sin(a), z + high * 0.94 + math.sin(a) * r * 0.9) for a in (math.pi * k / 8 for k in range(9))], 0.010, "iron", "4c4a58", around=6)


def barrel(t, at, r=0.33, high=0.86):
    x, y, z = at
    n = 15
    for i in range(n):
        a = TAU * i / n
        pts = [(x + math.cos(a) * r * f, y + math.sin(a) * r * f, z + high * h) for h, f in ((0.0, 0.84), (0.25, 0.97), (0.5, 1.02), (0.75, 0.97), (1.0, 0.84))]
        wide = [TAU * r * f / n * 0.55 for f in (0.84, 0.97, 1.02, 0.97, 0.84)]
        t.rod(pts, wide, "wood", ("7c5334", "8a6040", "6e492f", "966a44")[i % 4], around=6)
    for h, f in ((0.08, 0.90), (0.30, 1.0), (0.70, 1.0), (0.90, 0.90)):
        t.lathe((x, y, z + high * h - 0.02), [(r * f + 0.048, 0), (r * f + 0.056, 0.008), (r * f + 0.056, 0.042), (r * f + 0.048, 0.05)], "iron", IRON, around=26, lid=False)
    t.lathe((x, y, z + high - 0.04), [(r * 0.86, 0), (0.0001, 0.002)], "wood", "9a6e46", around=20, lid=False)


def yard():
    """What lies about: paving, boulders, a barrel, a crate of iron, split wood."""
    t = Thing("yard", 2048, 23)
    tones = ("a39a90", "8f8782", "b3a691", "9b8f88", "a8a09c")
    # Flagstones around the anvil, sunk into the ground, fewer towards the edge.
    step, row = 0.50, 0
    for j in range(-5, 6):
        for i in range(-7, 8):
            x = (i + 0.5 * (j % 2)) * step + 0.13 * (t.luck.random() - 0.5)
            y = j * step * 0.82 + 0.13 * (t.luck.random() - 0.5)
            far = math.hypot(x / 3.2, y / 2.0)
            if far > 0.72 + 0.45 * t.luck.random():
                continue
            s = step * (0.86 + 0.16 * t.luck.random())
            t.flag((x, y, 0.035 - 0.03 * far), s * 0.56, tones[int(t.luck.random() * 5)])
    for x, y, r in ((-3.1, 1.15, 0.46), (-2.55, 1.55, 0.30), (-3.45, 0.55, 0.22), (-2.75, 0.75, 0.15), (3.1, -1.6, 0.26), (3.4, -1.25, 0.15)):
        t.rock((x, y, r * 0.42), (r * 1.15, r, r * 0.85), colour=tones[int(r * 50) % 5], detail=4, planes=11)
    barrel(t, (-2.05, 1.35, 0.0))
    # The crate, half full of old iron.
    cx, cy = -1.25, 1.55
    for z in (0.10, 0.27, 0.44):
        for s in (-1, 1):
            t.box((cx, cy + s * 0.29, z), (0.84, 0.035, 0.15), "wood", ("8a6040", "7c5334")[int(z * 10) % 2], bevel=0.010, rough=0.005, cuts=2, turn=(0, 0.02 * (t.luck.random() - 0.5), 0))
            t.box((cx + s * 0.41, cy, z), (0.035, 0.56, 0.15), "wood", "7c5334", bevel=0.010, rough=0.005, cuts=1)
    for a in (-1, 1):
        for b in (-1, 1):
            t.box((cx + a * 0.375, cy + b * 0.325, 0.27), (0.07, 0.035, 0.54), "wood", OLD, bevel=0.008)
    t.box((cx, cy, 0.20), (0.78, 0.54, 0.05), "plain", "1a1218", bevel=0.005)
    for i in range(9):
        a, x = t.luck.random() * 3, cx + 0.5 * (t.luck.random() - 0.5)
        y = cy + 0.25 * (t.luck.random() - 0.5)
        dx, dy = 0.30 * math.cos(a), 0.16 * math.sin(a)
        t.rod([(x - dx, y - dy, 0.28), (x, y, 0.34 + 0.02 * i), (x + dx, y + dy, 0.36 + 0.03 * i)], 0.016, "iron", ("6e7284", "7a4630", "5a5866")[i % 3], around=6)
    return t


def tone(colour, much):
    return "".join(f"{max(0, min(255, round(int(colour[i:i + 2], 16) * much))):02x}" for i in (0, 2, 4))


def tiles(t, mid, wide, long, pitch, rows, turn, colour):
    """Overlapping tiles on a slope. `mid` is the middle of its lower edge."""
    n = max(3, round(wide / 0.30))
    sin, cos = math.sin(pitch), math.cos(pitch)
    ct, st = math.cos(turn), math.sin(turn)
    for j in range(rows):
        up = long * (j + 0.42) / rows
        for i in range(n):
            x = ((i + 0.5 + 0.5 * (j % 2)) / n - 0.5) * wide
            if abs(x) > wide / 2:
                x = wide / 2 - 0.05
            y, z = up * cos, up * sin + 0.045
            k = t.luck.random()
            col = tone(colour, (1.0, 0.89, 1.09, 0.78, 0.94)[int(k * 5)])
            t.box((mid[0] + x * ct - y * st, mid[1] + x * st + y * ct, mid[2] + z), (wide / n - 0.01, long / rows * 1.42, 0.042), "tile", col,
                  turn=(pitch - 0.085 + 0.03 * (k - 0.5), 0.04 * (t.luck.random() - 0.5), turn + 0.03 * (t.luck.random() - 0.5)), bevel=0.014, rough=0.006, cuts=1, grain=1)


def house():
    """Three floors: a footing of field stones, limed walls in a frame of old beams, a roof
    of clay tiles. Doors, windows, shutters and the chimney are where they have always been."""
    t = Thing("house", 2048, 31)
    W, D, H = 5.7, 4.22, 7.64
    lime, blue, roof = "efe2c6", "35607c", "b4382c"
    tones = ("a39a90", "948b86", "b0a594", "8d8890", "a5958a")
    t.box((0, 0, H / 2 - 0.3), (W, D, H + 0.6), "plaster", lime, bevel=0.03, cuts=14, rough=0.018)
    for s in (-1, 1):  # Gables: the triangle under the roof, in boards.
        n = 15
        for i in range(n):
            y = (i + 0.5) / n * D - D / 2
            high = (1 - abs(y) / (D / 2)) * 2.30
            if high > 0.08:
                t.box((s * (W / 2 - 0.02), y, H + high / 2), (0.07, D / n - 0.008, high), "wood", ("8a6040", "7c5334", "96704c")[i % 3], bevel=0.01, grain=2, turn=(0, 0, 0))
    # The footing.
    for side in range(4):
        long, half = (W, D / 2) if side % 2 == 0 else (D, W / 2)
        for row, (z, high) in enumerate(((-0.02, 0.30), (0.25, 0.25), (0.47, 0.20))):
            a = -long / 2 - 0.05
            while a < long / 2:
                l = min(0.24 + 0.30 * t.luck.random(), long / 2 + 0.06 - a)
                mid = a + l / 2
                a += l
                if l < 0.08 or (side == 0 and abs(mid + 0.91) < 0.62):
                    continue
                out = half + 0.015 + 0.025 * t.luck.random()
                x, y = {0: (mid, -out), 2: (mid, out), 1: (out, mid), 3: (-out, mid)}[side]
                s = (l - 0.014, 0.18, high - 0.012) if side % 2 == 0 else (0.18, l - 0.014, high - 0.012)
                t.box((x, y, z), s, "stone", tones[int(t.luck.random() * 5)], bevel=0.035, rough=0.02, cuts=2)

    def beam(side, a, z, long, high, upright=False, lean=0.0, wide=0.17, c=OLD):
        half = D / 2 if side % 2 == 0 else W / 2
        out = half + 0.015
        x, y = {0: (a, -out), 2: (-a, out), 1: (out, a), 3: (-out, -a)}[side]
        turn = {0: 0, 1: math.pi / 2, 2: math.pi, 3: -math.pi / 2}[side]
        size = (wide, 0.10, high) if upright else (long, 0.12, wide)
        t.box((x, y, z), size, "wood", c, turn=(0, lean, turn), bevel=0.022, rough=0.014, cuts=9)

    spots = {0: (-1.88, 1.88), 2: (-1.83, 1.71), 1: (0.0,), 3: (0.0,)}
    for side in range(4):
        long = W if side % 2 == 0 else D
        for z in (2.66, 5.06, 7.50):
            beam(side, 0, z, long + 0.14, 0, wide=0.21)
        for e in (-1, 1):
            beam(side, e * (long / 2 - 0.07), 4.05, 0, 6.9, True, wide=0.22)
        for floor, z in ((1, 3.86), (2, 6.28)):
            for a in spots[side]:
                for s in (-1, 1):
                    beam(side, a + s * (0.93 if side % 2 == 0 else 0.88), z, 0, 2.22, True, wide=0.15)
            if side % 2 == 0:  # Crossed braces between the windows.
                beam(side, 0, z, 0, 2.55, True, lean=0.52, wide=0.14)
                beam(side, 0, z, 0, 2.55, True, lean=-0.52, wide=0.14)
            else:
                for s in (-1, 1):
                    beam(side, s * 1.47, z, 0, 2.28, True, lean=s * 0.33, wide=0.14)

    def window(side, a, z, w=0.98, h=1.14, shutters=True, flowers=True, gable=False):
        half = D / 2 if side % 2 == 0 else W / 2
        turn = {0: 0, 1: math.pi / 2, 2: math.pi, 3: -math.pi / 2}[side]
        c, s = math.cos(turn), math.sin(turn)

        def put(x, y, zz):
            y -= half
            x += a
            return (x * c - y * s, x * s + y * c, z + zz)

        box = lambda x, y, zz, size, kind, col, lean=(0, 0), **m: t.box(put(x, y, zz), size, kind, col, turn=(lean[0], lean[1], turn), **m)
        box(0, 0.02, 0, (w - 0.16, 0.06, h - 0.16), "glass", "26324e", bevel=0.005)
        for s2 in (-1, 1):
            box(s2 * (w / 2 - 0.05), -0.05, 0, (0.11, 0.15, h + 0.02), "wood", "a88a68", bevel=0.014, rough=0.005, cuts=2)
        box(0, -0.06, h / 2 - 0.02, (w + 0.16, 0.18, 0.13), "wood", "96765a", bevel=0.018, rough=0.006, cuts=2)
        box(0, -0.085, -h / 2 + 0.02, (w + 0.18, 0.24, 0.09), "stone", "b0a594", bevel=0.018, rough=0.006, cuts=2)
        box(0, -0.02, 0, (0.055, 0.06, h - 0.14), "wood", "a88a68", bevel=0.008)
        for zz in (-0.16, 0.18):
            box(0, -0.018, zz, (w - 0.16, 0.05, 0.04), "wood", "a88a68", bevel=0.006)
        if shutters:
            for s2 in (-1, 1):
                x = s2 * (w / 2 + 0.20)
                for k in range(3):
                    box(x + (k - 1) * 0.118, -0.075, 0.01 * (k % 2), (0.112, 0.045, h - 0.04 - 0.02 * (k % 2)), "wood", ("35607c", "2e5670", "3f6c88")[k], bevel=0.008, grain=2)
                for zz in (-0.34, 0.36):
                    box(x, -0.105, zz, (0.34, 0.03, 0.09), "wood", "2c5068", bevel=0.008)
                    box(x + s2 * 0.03, -0.125, zz, (0.26, 0.012, 0.035), "iron", "4c4a58", bevel=0.004)
        if flowers:
            box(0, -0.24, -h / 2 - 0.07, (w, 0.22, 0.19), "wood", "7c5334", bevel=0.014, rough=0.006, cuts=3)
            for k in range(15):
                x = (k / 14 - 0.5) * (w - 0.10)
                f = put(x, -0.24 + 0.14 * (t.luck.random() - 0.5), -h / 2 + 0.06 + 0.05 * t.luck.random())
                t.rock(f, (0.075, 0.07, 0.065), "tile", ("55702e", "6a8236", "466026")[k % 3], detail=1, planes=4)
            for k in range(11):
                x = (k / 10 - 0.5) * (w - 0.16)
                f = put(x, -0.29 + 0.10 * (t.luck.random() - 0.5), -h / 2 + 0.12 + 0.06 * t.luck.random())
                t.rock(f, (0.042, 0.04, 0.036), "plain", ("d8402c", "f4ecd8", "f0b838")[k % 3], detail=1, planes=3)

    window(0, 1.88, 1.45)
    for z in (3.85, 6.25):
        for a in (-1.88, 1.88):
            window(0, a, z)
    for z in (1.45, 3.85, 6.25):
        for a in (-1.83, 1.71):
            window(2, a, z, shutters=False, flowers=False)
        window(1, 0, z, 0.9, 1.04, shutters=z > 2, flowers=z > 2)
        window(3, 0, z, 0.9, 1.04, shutters=True, flowers=z < 5)
    for side in (1, 3):
        window(side, 0, 8.35, 0.77, 0.88, shutters=False, flowers=False)
    # The door: planks with iron bands between two posts, under a little roof.
    dx, f = -0.91, -D / 2
    for i in range(5):
        t.box((dx - 0.392 + 0.196 * i, f - 0.03, 0.97), (0.188, 0.07, 1.86), "wood", ("6e492f", "7c5334", "634027")[i % 3], bevel=0.012, rough=0.004, cuts=3)
    for z in (0.42, 1.50):
        t.box((dx + 0.02, f - 0.075, z), (0.86, 0.018, 0.075), "iron", "4c4a58", bevel=0.005, cuts=3, rough=0.003)
        for k in range(5):
            t.lathe((dx - 0.36 + 0.18 * k, f - 0.082, z), [(0.018, 0), (0.014, 0.01), (0.0001, 0.015)], "iron", IRON, turn=(math.pi / 2, 0, 0), around=8, lid=False)
    t.rod([(dx + 0.34 + 0.055 * math.cos(a), f - 0.10, 0.95 + 0.065 * math.sin(a)) for a in (TAU * k / 10 for k in range(11))], 0.011, "steel", "b08a4a", around=6)
    for s in (-1, 1):
        t.box((dx + s * 0.58, f - 0.05, 1.02), (0.17, 0.20, 2.0), "stone", "b0a594", bevel=0.03, rough=0.014, cuts=6)
    t.box((dx, f - 0.06, 2.10), (1.44, 0.24, 0.21), "stone", "b7ab9a", bevel=0.03, rough=0.014, cuts=5)
    t.box((dx, f - 0.34, 0.03), (1.44, 0.66, 0.16), "stone", "a39a90", bevel=0.035, rough=0.016, cuts=5)
    for s in (-1, 1):
        t.box((dx + s * 0.80, f - 1.14, 1.10), (0.13, 0.13, 2.2), "wood", OLD, bevel=0.02, rough=0.01, cuts=6)
        t.box((dx + s * 0.80, f - 0.93, 1.94), (0.085, 0.085, 0.62), "wood", OLD, bevel=0.015, turn=(0.80, 0, 0))
        t.box((dx + s * 0.80, f - 0.56, 2.40), (0.10, 1.30, 0.11), "wood", OLD, bevel=0.018, turn=(0.26, 0, 0), cuts=3, rough=0.006)
    t.box((dx, f - 1.14, 2.24), (1.84, 0.13, 0.13), "wood", OLD, bevel=0.02, rough=0.008, cuts=4)

    tiles(t, (dx, f - 1.36, 2.22), 1.98, 1.42, 0.26, 4, 0, roof)
    pitch = math.atan2(2.62, 2.51)
    slope = math.hypot(2.62, 2.66)
    for s, turn in ((-1, 0.0), (1, math.pi)):
        t.box((0, s * 1.30, 7.35 + 1.28), (6.4, slope, 0.10), "wood", OLD, turn=(-s * pitch, 0, 0), bevel=0.02)
        tiles(t, (0, s * 2.62, 7.32), 6.5, slope + 0.05, pitch, 12, turn, roof)
        for i in range(9):
            t.box((-2.9 + 5.8 * i / 8, s * 2.34, 7.50), (0.11, 0.62, 0.13), "wood", OLD, turn=(-s * pitch, 0, 0), bevel=0.015)
        for e in (-1, 1):  # Boards along the gables.
            t.box((e * 3.24, s * 1.31, 7.35 + 1.33), (0.075, slope + 0.10, 0.24), "wood", "7c5334", turn=(-s * pitch, 0, 0), bevel=0.015, rough=0.006, cuts=7)
    for i in range(16):  # The ridge.
        t.lathe((-3.28 + 0.41 * i, 0, 10.02), [(0.155, 0), (0.150, 0.43)], "tile", ("a2402f", "b4382c", "8f3530")[i % 3], turn=(0, math.pi / 2, 0), around=12)
    for k in range(9):  # The chimney.
        z = 8.55 + 0.235 * k
        for i, (x, y) in enumerate(((-0.14, -0.14), (0.14, -0.14), (0.14, 0.14), (-0.14, 0.14))):
            t.box((1.54 + x, 0.67 + y, z), (0.275, 0.275, 0.225), "stone", tones[(i * 2 + k) % 5], bevel=0.022, rough=0.014, cuts=1, turn=(0, 0, 0.05 * (t.luck.random() - 0.5)))
    t.box((1.54, 0.67, 10.60), (0.78, 0.78, 0.14), "stone", "b0a594", bevel=0.03, rough=0.014, cuts=3)
    for x in (1.42, 1.68):
        t.lathe((x, 0.67, 10.66), [(0.10, 0), (0.085, 0.05), (0.08, 0.28), (0.095, 0.32)], "tile", "a8583c", around=12)
    return t


THINGS = {"anvil": anvil, "forge": forge, "rack": rack, "yard": yard, "house": house}
