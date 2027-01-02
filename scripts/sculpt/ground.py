"""Makes the fine ground and the leaves: tiles that repeat without a seam, drawn blade by blade,
stone by stone and leaf by leaf into a picture of heights. No Blender needed.
  python ground.py <out folder> <a land's painting, such as web/ui/land/01.webp>
Each tile gives `-paint` (how much brighter or darker, and which way the colour leans; grey is as
the painting has it) and `-relief` (slope in red and green, height in blue)."""
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import binary_closing, gaussian_filter, label, median_filter

N = 1024


class Tile:
    def __init__(self, metres, seed, n=(N, N), wrap=True):
        self.m, self.n, self.wrap = metres, n, wrap
        self.high = np.full((n[1], n[0]), -9.0, np.float32)
        self.ink = np.ones((n[1], n[0], 3), np.float32)
        self.name = np.zeros((n[1], n[0]), np.int32)
        self.luck = np.random.default_rng(seed)
        self.count = 0
        self.per = (n[0] / metres[0], n[1] / metres[1])

    def noise(self, size, seed=0):
        """Soft noise that repeats with the tile; `size` is in metres. Runs from about -1 to 1."""
        g = np.random.default_rng(seed + 99).standard_normal((self.n[1], self.n[0]))
        g = gaussian_filter(g, (size * self.per[1], size * self.per[0]), mode="wrap")
        return (g / (g.std() * 2)).astype(np.float32)

    def stamp(self, x, y, reach, draw):
        """`draw(dx, dy)` gives height, colour and where, in metres from (x, y)."""
        px, py = self.per
        cx, cy, rx, ry = x * px, y * py, int(reach * px) + 2, int(reach * py) + 2
        ix, iy = np.arange(int(cx) - rx, int(cx) + rx + 1), np.arange(int(cy) - ry, int(cy) + ry + 1)
        if not self.wrap:
            ix, iy = ix[(ix >= 0) & (ix < self.n[0])], iy[(iy >= 0) & (iy < self.n[1])]
            if not len(ix) or not len(iy):
                return
        dx, dy = np.meshgrid((ix + 0.5 - cx) / px, (iy + 0.5 - cy) / py)
        high, ink, here = draw(dx, dy)
        at = np.ix_(iy % self.n[1], ix % self.n[0])
        here = here & (high > self.high[at])
        self.count += 1
        for have, new in ((self.high, high), (self.ink, ink), (self.name, self.count)):
            part = have[at]
            part[here] = new[here] if isinstance(new, np.ndarray) else new
            have[at] = part

    def leaf(self, x, y, turn, long, wide, high, tilt, ink, fold=0.25, bend=0.0):
        """A pointed leaf with a rib, from its foot at (x, y). Also serves as a blade of grass."""
        c, s = math.cos(turn), math.sin(turn)

        def draw(dx, dy):
            u = (dx * c + dy * s) / long
            v = (-dx * s + dy * c) - bend * long * u * u
            t = np.clip(u, 0, 1)
            half = wide * 0.5 * (4 * t * (1 - t)) ** 0.7 * (1.25 - 0.5 * t)
            k = v / np.maximum(half, 1e-5)
            h = high + tilt * long * t - 0.35 * long * tilt * t * t + fold * wide * np.abs(k) * 0.5
            shade = (0.80 + 0.30 * t) * np.where(np.abs(k) < 0.13, 1.16, 1.0) * np.where(v > 0, 1.07, 0.95)
            return h.astype(np.float32), ink * shade[..., None].astype(np.float32), (u > 0) & (u < 1) & (np.abs(k) < 1)

        self.stamp(x, y, long * (1.05 + abs(bend)), draw)

    def stone(self, x, y, rx, ry, turn, base, high, ink, square=2.4, flat=0.5, near=0.72):
        c, s = math.cos(turn), math.sin(turn)
        cut = [(self.luck.random() * 6.3, near + 0.3 * self.luck.random()) for _ in range(5)]
        lean = self.luck.normal(0, 0.10, 2)

        def draw(dx, dy):
            u, v = (dx * c + dy * s) / rx, (-dx * s + dy * c) / ry
            r = (np.abs(u) ** square + np.abs(v) ** square) ** (1 / square)
            for a, far in cut:
                r = np.maximum(r, (u * math.cos(a) + v * math.sin(a)) / far)
            dome = np.clip(1 - r ** (2 + 6 * flat), 0, 1) ** 0.5
            h = base + high * (dome + lean[0] * u + lean[1] * v)
            shade = 0.72 + 0.34 * dome
            return h.astype(np.float32), ink * shade[..., None].astype(np.float32), r < 1

        self.stamp(x, y, max(rx, ry) * 1.3, draw)

    def save(self, folder, name, steep=1.0, deep=(0.02, 0.06), most=None):
        mode = "wrap" if self.wrap else "nearest"
        px = self.per[0]
        h = self.high
        gy, gx = (np.gradient(np.pad(h, 2, mode="wrap"))[i][2:-2, 2:-2] * p for i, p in ((0, self.per[1]), (1, px)))
        gx, gy = (np.clip(g, -3, 3) * steep for g in (gx, gy))
        long = np.sqrt(gx * gx + gy * gy + 1)
        # Whatever lies lower than what is around it gets less light.
        dark = np.ones_like(h)
        for r in deep:
            around = gaussian_filter(h, r * px, mode=mode)
            dark *= 1 - 0.55 * np.clip((around - h) / (r * 0.9), 0, 1)
        ink = self.ink * dark[..., None]
        ink /= ink.reshape(-1, 3).mean(0)
        low, top = np.quantile(h, 0.01), np.quantile(h, 0.995)
        relief = np.stack([0.5 - 0.5 * gx / long, 0.5 - 0.5 * gy / long, (h - low) / (top - low)], -1)
        put(folder, f"{name}-paint.webp", ink / 2, 88)
        put(folder, f"{name}-relief.webp", relief, 90)
        print(name, "range", round(float(top - low), 3), "ink", np.quantile(ink, (0.02, 0.5, 0.98)).round(2), flush=True)


def put(folder, name, a, quality):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, name), quality=quality, method=5)


def ink(*c):
    return np.array(c, np.float32)


def grass(folder):
    """Dry grass in clumps, a few broad leaves low down, and earth between them."""
    t = Tile((3.2, 3.2), 5)
    L = t.luck
    t.high = 0.012 * t.noise(0.10) + 0.006 * t.noise(0.02, 3) + 0.002 * t.noise(0.004, 4)
    t.ink *= (0.50 + 0.10 * t.noise(0.012, 5))[..., None] * ink(1.06, 0.95, 0.88)
    for _ in range(130):
        r = 0.006 + 0.016 * L.random() ** 2
        t.stone(*(L.random(2) * 3.2), r, r * 0.8, L.random() * 6, 0.004, r, ink(0.9, 0.88, 0.95) * (0.7 + 0.4 * L.random()))
    clumps = [(*(L.random(2) * 3.2), L.random() * 6.3, 0.7 + 0.6 * L.random()) for _ in range(190)]
    for i in range(10500):
        x, y, way, big = clumps[L.integers(len(clumps))]
        a, out = L.random() * 6.3, 0.10 * big * abs(L.normal())
        turn = a + L.normal(0, 0.35) if L.random() < 0.7 else way + L.normal(0, 0.5)
        luck = L.random()
        c = ink(1.0, 1.0, 0.92) if luck < 0.55 else ink(1.16, 1.10, 0.95) if luck < 0.85 else ink(0.74, 0.90, 0.70)
        t.leaf(x + math.cos(a) * out, y + math.sin(a) * out, turn, (0.13 + 0.15 * L.random()) * big, 0.013 + 0.011 * L.random(),
               0.006 + 0.05 * L.random(), 0.30 + 0.45 * L.random(), c * (0.78 + 0.50 * L.random()), fold=0.5, bend=L.normal(0, 0.28))
    for _ in range(70):  # Little plants with round leaves.
        x, y = L.random(2) * 3.2
        for k in range(L.integers(4, 8)):
            t.leaf(x, y, k * 2.4 + L.random(), 0.045 + 0.03 * L.random(), 0.030, 0.035, 0.4, ink(0.72, 0.98, 0.66) * (0.85 + 0.3 * L.random()))
    t.save(folder, "grass", 0.75, (0.012, 0.05))


def road(folder):
    """Trodden earth with pebbles pressed into it."""
    t = Tile((2.6, 2.6), 6)
    L = t.luck
    t.high = 0.022 * t.noise(0.16) + 0.006 * t.noise(0.035, 2) + 0.0022 * t.noise(0.007, 3) + 0.0012 * t.noise(0.003, 4)
    t.ink *= (0.95 + 0.07 * t.noise(0.05, 5) + 0.07 * t.noise(0.004, 6))[..., None]
    heart = t.high.copy()
    for i in range(2300):
        r = 0.005 + 0.020 * L.random() ** 3 + (0.022 * L.random() if i < 90 else 0)
        x, y = L.random(2) * 2.6
        base = heart[int(y / 2.6 * N) % N, int(x / 2.6 * N) % N]
        c = (ink(1.02, 0.98, 0.94), ink(0.84, 0.86, 0.94), ink(1.12, 1.06, 0.96), ink(0.92, 0.82, 0.76))[L.integers(4)]
        t.stone(x, y, r, r * (0.6 + 0.35 * L.random()), L.random() * 6, base - r * 0.35, r * 0.95, c * (0.85 + 0.35 * L.random()), 2.1, 0.15)
    for _ in range(160):  # Straw and a dead leaf or two.
        t.leaf(*(L.random(2) * 2.6), L.random() * 6.3, 0.04 + 0.08 * L.random(), 0.006, 0.02, 0.05, ink(1.15, 1.02, 0.72) * (0.8 + 0.4 * L.random()), bend=L.normal(0, 0.2))
    t.save(folder, "road", 1.0, (0.008, 0.04))


def cobble(folder):
    """Hewn stones laid in rows, worn round, with sand and moss in the joints."""
    t = Tile((2.8, 2.8), 7)
    L = t.luck
    t.high = -0.012 + 0.004 * t.noise(0.02) + 0.002 * t.noise(0.005, 2)
    moss = np.clip(t.noise(0.22, 5) * 1.5, 0, 1)[..., None]
    t.ink *= 0.50 * (1 - moss) * ink(1.0, 0.95, 0.90) + 0.55 * moss * ink(0.72, 1.12, 0.62)
    t.ink *= (1 + 0.2 * t.noise(0.006, 7))[..., None]
    rows, rough = 14, 0.0
    deep = 2.8 / rows
    for j in range(rows):
        cut = np.cumsum(0.75 + 0.6 * L.random(11))
        cut = cut / cut[-1] * 2.8
        off = L.random()
        for i in range(11):
            a, b = (cut[i - 1] if i else 0), cut[i]
            luck = L.random()
            c = (ink(1.0, 0.98, 1.0), ink(0.88, 0.92, 1.04), ink(1.10, 1.03, 0.97), ink(0.94, 0.88, 0.90))[L.integers(4)]
            t.stone((a + b) / 2 + off, (j + 0.5) * deep + 0.010 * L.normal(), (b - a) / 2 - 0.004, deep / 2 - 0.003, 0.05 * L.normal(),
                    -0.02, 0.045 + 0.016 * luck, c * (0.86 + 0.30 * luck), 5.0, 0.55, 0.93)
    # Every stone is worn and pitted in its own way.
    worn = 0.0045 * t.noise(0.035, 11) + 0.0020 * t.noise(0.010, 12) + 0.0012 * t.noise(0.003, 13)
    pits = np.clip(t.noise(0.007, 14) - 1.0, 0, 1)
    top = t.count and t.name > 0
    t.high += np.where(top, worn - 0.005 * pits, 0)
    t.ink *= np.where(top, 1 + 0.10 * t.noise(0.03, 15) + 0.09 * t.noise(0.004, 16) - 0.35 * pits, 1)[..., None]
    for _ in range(240):
        r = 0.004 + 0.007 * L.random()
        t.stone(*(L.random(2) * 2.8), r, r * 0.8, L.random() * 6, 0.0 if L.random() < 0.8 else 0.025, r, ink(1, 0.97, 0.9) * (0.7 + 0.5 * L.random()))
    t.save(folder, "cobble", 1.0, (0.010, 0.035))


def soil(folder):
    """Dug earth in clods."""
    t = Tile((2.6, 2.6), 8)
    L = t.luck
    t.high = 0.030 * t.noise(0.12) + 0.010 * t.noise(0.03, 2) + 0.004 * t.noise(0.008, 3) + 0.002 * t.noise(0.003, 4)
    t.ink *= (0.72 + 0.10 * t.noise(0.02, 5))[..., None]
    for i in range(3000):
        r = 0.010 + 0.034 * L.random() ** 2.5
        c = ink(1.05, 1.0, 0.96) if L.random() < 0.93 else ink(1.25, 1.25, 1.3)
        x, y = L.random(2) * 2.6
        t.stone(x, y, r, r * (0.7 + 0.3 * L.random()), L.random() * 6, 0.01 * L.normal() - 0.2 * r, r * 1.1, c * (0.80 + 0.45 * L.random()), 2.2, 0.0)
    t.high += 0.0035 * t.noise(0.010, 9) + 0.0016 * t.noise(0.003, 10)
    t.ink *= (1 + 0.14 * t.noise(0.004, 11))[..., None]
    for _ in range(260):
        t.leaf(*(L.random(2) * 2.6), L.random() * 6.3, 0.03 + 0.07 * L.random(), 0.005, 0.04, 0.1, ink(1.5, 1.4, 1.0) * (0.7 + 0.4 * L.random()), bend=L.normal(0, 0.3))
    t.save(folder, "soil", 1.0, (0.012, 0.05))


def foliage(folder):
    """The inside of a crown: leaves over leaves, dark between them."""
    t = Tile((2.0, 2.0), 9)
    L = t.luck
    t.high[:] = 0
    t.ink *= 0.22
    for i in range(1500):
        f = i / 1500
        t.leaf(*(L.random(2) * 2.0), 1.57 + L.normal(0, 0.9), 0.13 + 0.07 * L.random(), 0.065 + 0.02 * L.random(), 0.01 + 0.11 * f, 0.10 + 0.3 * L.random(),
               ink(1.0, 1.0, 1.0) * (0.42 + 0.55 * f + 0.30 * L.random()) * (ink(1.12, 1.04, 0.8) if L.random() < 0.25 else 1), fold=0.3, bend=L.normal(0, 0.12))
    t.save(folder, "foliage", 1.0, (0.02, 0.07))


def leaves(folder):
    """Sixteen sprays of leaves, in the places the sixteen brush strokes have on their sheet:
    red says where there is a leaf, green how bright it is, blue how high up it lies."""
    sheet = np.zeros((2048, 2048, 3), np.float32)
    for n in range(16):
        # A card is about 1.75 times as long as it is wide.
        t = Tile((1.75, 1.0), 20 + n, (1024, 256), wrap=False)
        L = t.luck
        twig = L.normal(0, 0.05)
        for i in range(210):
            f = i / 210
            u = 0.03 + 0.82 * L.random()
            wide = 0.36 * math.sin(math.pi * min(1, 0.16 + u * 0.95)) ** 0.6
            v = 0.5 + twig * math.sin(u * 4) + np.clip(L.normal(0, 0.55), -1, 1) * wide
            turn = (0.35 + 0.5 * L.random()) * (1 if v > 0.5 else -1) + L.normal(0, 0.25)
            t.leaf(u * 1.75, v, turn, 0.15 + 0.08 * L.random(), 0.075 + 0.025 * L.random(), 0.01 + 0.10 * f, 0.10 + 0.25 * L.random(),
                   ink(1, 1, 1) * (0.42 + 0.42 * L.random() + 0.12 * f), fold=0.3, bend=L.normal(0, 0.15))
        here = (t.high > -1).astype(np.float32)
        h = np.where(here > 0, t.high, 0)
        gy = np.gradient(h)[0] * t.per[1]
        tone = np.clip(t.ink[..., 0] - 0.10 * np.clip(gy, -1, 1), 0, 1)
        high = np.clip(h / 0.13, 0, 1)
        around = gaussian_filter(h, (256 * 0.05, 1024 / 1.75 * 0.05))
        high = np.clip(0.75 * high + 0.35 - np.clip((around - h) / 0.05, 0, 1) * 0.5, 0, 1)
        # Empty dots take the tone of the nearest leaf, or the edges of leaves would turn dark.
        from scipy.ndimage import distance_transform_edt
        i, j = distance_transform_edt(here < 0.5, return_distances=False, return_indices=True)
        y, x = (n // 2) * 256, (n % 2) * 1024
        sheet[y : y + 256, x : x + 1024] = np.stack([here * 0.95, tone[i, j], high[i, j]], -1)
    put(folder, "leaves-paint.webp", sheet, 90)
    print("leaves", sheet[..., 0].mean().round(2), flush=True)


def where(folder, painting):
    """Which tile lies where, read from the land's own painting: red the road, green paving,
    blue dug earth. The rest is grass."""
    a = np.asarray(Image.open(painting).convert("RGB").resize((N, N), Image.LANCZOS), np.float32) / 255
    a = np.stack([median_filter(a[..., k], 5) for k in range(3)], -1)
    a = np.stack([gaussian_filter(a[..., k], 1.5) for k in range(3)], -1)
    r, g, b = (a[..., k] for k in range(3))
    top = a.max(-1)
    wide = np.stack([gaussian_filter(a[..., k], 9) for k in range(3)], -1)
    paved = gaussian_filter((b > g * 0.97).astype(np.float32), 9) > 0.42
    paved = binary_closing(np.pad(paved, 50), iterations=40)[50:-50, 50:-50]
    lean = wide[..., 2] / wide[..., 0]
    dug = (wide[..., 0] < 0.60) & ((lean > 0.27) | (wide[..., 1] / wide[..., 0] < 0.69)) & ~paved
    # A field is large. Anything smaller is a dark spot somewhere.
    parts, _ = label(dug)
    dug &= np.bincount(parts.ravel())[parts] > 9000
    dug[:] = gaussian_filter(dug.astype(np.float32), 6) > 0.4
    way = (b / np.maximum(r, 0.01) > 0.47) & (top > 0.55) & ~paved & ~dug
    out = []
    for m, close in ((way, 3.0), (paved, 2), (dug, 3)):
        m = np.clip((gaussian_filter(m.astype(np.float32), close) - (0.30 if m is way else 0.42)) / 0.16, 0, 1)
        out.append(gaussian_filter(m, 1.0))
    put(folder, "where-paint.webp", np.stack(out, -1), 92)


if __name__ == "__main__":
    folder, painting = sys.argv[1:3]
    from multiprocessing import Process

    jobs = [Process(target=f, args=(folder,)) for f in (grass, road, cobble, soil, foliage, leaves)]
    for j in jobs:
        j.start()
    where(folder, painting)
    for j in jobs:
        j.join()
