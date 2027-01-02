"""The old blacksmith, modelled as clay is: round lumps that melt into each other, then folds,
strands and wrinkles pressed into them. Each material is its own lump, so a shirt really lies
on the skin and an apron on the shirt. They stand with their feet at 0 and look towards -y."""
import numpy as np
from mathutils import Matrix, Vector
from skimage.measure import marching_cubes

from clay import Thing, material, srgb


def cap(p, a, b, ra, rb):
    """A limb: round at both ends, as thick as `ra` at a and `rb` at b."""
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - t[..., None] * ab, axis=-1) - (ra + (rb - ra) * t)


def egg(p, c, r):
    q = (p - np.array(c, np.float32)) / np.array(r, np.float32)
    k = np.linalg.norm(q, axis=-1)
    g = np.linalg.norm(q / np.array(r, np.float32), axis=-1)
    return k * (k - 1.0) / np.maximum(g, 1e-4)


def slab(p, c, half, round_, turn=None):
    q = p - np.array(c, np.float32)
    if turn is not None:
        q = q @ np.array(turn, np.float32).T
    d = np.abs(q) - (np.array(half, np.float32) - round_)
    return np.linalg.norm(np.maximum(d, 0), axis=-1) + np.minimum(d.max(-1), 0) - round_


def melt(a, b, k=0.03):
    """The nearer of two, and where they meet they run together over `k` metres."""
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def cut(a, b, k=0.01):
    return -melt(-a, b, k)


def all_of(k, *lumps):
    out = lumps[0]
    for l in lumps[1:]:
        out = melt(out, l, k)
    return out


_grid = np.random.default_rng(5).random((32, 32, 32)).astype(np.float32)


def soft(p):
    """Soft noise from 0 to 1, one wave to a unit."""
    i = np.floor(p).astype(int)
    f = p - i
    f = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
                out = out + w * _grid[(i[..., 0] + dx) % 32, (i[..., 1] + dy) % 32, (i[..., 2] + dz) % 32]
    return out


def folds(p, size, deep, stretch=(1, 1, 1)):
    """Creases: narrow valleys between soft swellings."""
    q = p * np.array(stretch, np.float32) / size
    q = q + 0.6 * np.stack([soft(q * 0.7 + k) for k in (3.1, 9.7, 17.3)], -1)
    return deep * (np.abs(soft(q) - 0.5) * 2 - 0.5)


def bump(p, c, r):
    return np.exp(-np.sum(((p - np.array(c, np.float32)) / np.array(r, np.float32)) ** 2, -1))


class Figure(Thing):
    grown = 1.0

    def lump(self, name, low, high, step, far, paint, kind, faces):
        """Turns a distance into a surface. `paint` gives the colour at each corner."""
        import bpy

        axes = [np.arange(a, b, step, dtype=np.float32) for a, b in zip(low, high)]
        p = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
        v, f, _, _ = marching_cubes(far(p), 0.0, spacing=(step,) * 3)
        v = v.astype(np.float32) + np.array(low, np.float32)
        place = NECK + (v - NECK) * self.grown
        me = bpy.data.meshes.new(name)
        me.from_pydata(place.tolist(), [], f[:, ::-1].tolist())
        me.polygons.foreach_set("use_smooth", [True] * len(f))
        tint = me.color_attributes.new("tint", "FLOAT_COLOR", "POINT")
        c = np.ones((len(v), 4), np.float32)
        c[:, :3] = paint(v)
        tint.data.foreach_set("color", c.reshape(-1))
        own = me.attributes.new("own", "FLOAT_VECTOR", "POINT")
        # Strands and threads run up and down.
        own.data.foreach_set("vector", v[:, [2, 0, 1]].reshape(-1) + 7.0)
        luck = me.attributes.new("luck", "FLOAT", "POINT")
        luck.data.foreach_set("value", np.full(len(v), 0.5, np.float32))
        me.materials.append(material(kind, "808080"))
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        ob["faces"] = faces
        self.pieces.append(ob)
        return ob


def flat(c):
    c = np.array(srgb(c), np.float32)
    return lambda v: np.repeat(c[None], len(v), 0)


def blend(c, other, share):
    return c + (np.array(srgb(other), np.float32) - c) * np.clip(share, 0, 1)[:, None]


SKIN, SHIRT, APRON, TROUSERS, BOOTS, HAIR = "c98a68", "5f7146", "6e4230", "4a4254", "3c2a28", "b9b4b4"
NECK = np.array([0.0, 0.0, 1.50], np.float32)
HEAD = np.array([0.0, -0.035, 1.66], np.float32)


def fist(p, at, along, palm, big=1.0):
    """A hand closed around a handle. `along` is the way the handle runs, from the little
    finger to the thumb, `palm` the way from the wrist to the fingers' knuckles."""
    at, up, out = (np.array(x, np.float32) for x in (at, along, palm))
    up /= np.linalg.norm(up)
    out -= up * (out @ up)
    out /= np.linalg.norm(out)
    side = np.cross(up, out)
    w = lambda a, b, c: at + (up * a + out * b + side * c) * big
    body = slab(p, w(0.0, -0.030, 0.012), np.array((0.045, 0.040, 0.020)) * big, 0.018 * big, np.stack([up, out, side]))
    for i, a in enumerate((-0.036, -0.012, 0.012, 0.036)):
        r = (0.0105, 0.0120, 0.0125, 0.0120)[i] * big
        knuckle, bend, tip = w(a, 0.014, 0.020), w(a, 0.026, -0.010), w(a * 0.95, -0.002, -0.026)
        body = melt(body, melt(cap(p, knuckle, bend, r * 1.1, r), cap(p, bend, tip, r, r * 0.92), 0.006), 0.007)
    thumb = melt(cap(p, w(0.030, -0.045, -0.004), w(0.052, -0.008, -0.026), 0.016 * big, 0.0135 * big), cap(p, w(0.052, -0.008, -0.026), w(0.034, 0.020, -0.030), 0.0135 * big, 0.0115 * big), 0.008)
    return melt(body, thumb, 0.010)


def skin(v, warm=()):
    c = flat(SKIN)(v)
    for at, r, much in warm:
        c = blend(c, "b9523e", much * bump(v, at, r))
    return blend(c, "8a5a48", 0.5 * (soft(v * 30) > 0.62) * soft(v * 9))


def arm(f, side, shoulder, elbow, wrist, grip, along, palm, name):
    """A bare forearm below a rolled sleeve."""
    s, e, w, g = (np.array(x, np.float32) for x in (shoulder, elbow, wrist, grip))
    mid = e + (w - e) * 0.30

    def bare(p):
        limb = all_of(0.03, cap(p, s + (e - s) * 0.5, e, 0.056, 0.047), cap(p, e, mid, 0.049, 0.056), cap(p, mid, w, 0.056, 0.032))
        # Veins and sinews of somebody who has hit iron for forty years.
        limb = limb - 0.003 * bump(p, mid + (0.02, -0.03, 0), (0.03, 0.03, 0.10))
        hand = fist(p, g, along, palm, 1.06)
        return melt(melt(limb, cap(p, w, g - (g - w) * 0.25, 0.031, 0.030), 0.02), hand, 0.022)

    low = np.minimum.reduce([s, e, w, g]) - 0.13
    high = np.maximum.reduce([s, e, w, g]) + 0.13
    f.lump(name + " skin", low, high, 0.0042, bare, lambda v: blend(skin(v, [(g, (0.06,) * 3, 0.5), (e, (0.05,) * 3, 0.45)]), "4a3a3c", 0.45 * bump(v, g, (0.07,) * 3) * soft(v * 40)), "skin", 3200)

    def sleeve(p):
        end = s + (e - s) * 0.86
        d = cap(p, s + (0, 0, -0.012), end, 0.090, 0.072) + folds(p, 0.07, 0.028, (1, 1, 1.5))
        way = (e - s) / np.linalg.norm(e - s)
        past = (p - end) @ way
        d = np.maximum(d, past)
        # Rolled up twice: two soft rings at the end.
        for back, r in ((-0.012, 0.072), (-0.038, 0.076)):
            q = p - (end + way * back)
            a = q @ way
            ring = np.hypot(np.linalg.norm(q - a[..., None] * way, axis=-1) - r, a) - 0.017
            d = melt(d, ring + folds(p, 0.05, 0.006), 0.006)
        return d

    f.lump(name + " sleeve", np.minimum(s, e) - 0.14, np.maximum(s, e) + 0.14, 0.006, sleeve, lambda v: blend(flat(SHIRT)(v), "8d9a62", 0.5 * soft(v * 6)), "cloth", 2200)


def head(f):
    o = HEAD

    def face(p):
        q = p - o
        m = np.stack([np.abs(q[..., 0]), q[..., 1], q[..., 2]], -1)
        skull = egg(q, (0, 0.018, 0.055), (0.083, 0.103, 0.098))
        d = melt(skull, egg(q, (0, -0.020, -0.030), (0.064, 0.070, 0.078)), 0.05)
        d = melt(d, egg(m, (0.050, -0.052, -0.008), (0.030, 0.030, 0.026)), 0.035)  # Cheekbones.
        d = melt(d, cap(m, (0.012, -0.090, 0.052), (0.060, -0.062, 0.050), 0.0155, 0.012), 0.022)  # Brow.
        d = melt(d, egg(q, (0, -0.052, -0.088), (0.036, 0.032, 0.026)), 0.03)  # Chin.
        # The sockets, then lids over the eyes.
        d = cut(d, egg(m, (0.0345, -0.098, 0.022), (0.0235, 0.022, 0.0155)), 0.018)
        lid = np.maximum(egg(m, (0.0340, -0.0665, 0.0205), (0.0205, 0.0205, 0.0185)), -cap(m, (0.020, -0.092, 0.0178), (0.049, -0.080, 0.0165), 0.0072, 0.0052))
        d = melt(d, lid, 0.006)
        d = melt(d, cap(m, (0.022, -0.090, 0.0035), (0.046, -0.076, 0.0035), 0.0050, 0.0040), 0.010)  # Bags under them.
        # A nose that has been broken once.
        nose = all_of(0.014, cap(q, (0.0, -0.088, 0.040), (0.003, -0.112, 0.004), 0.0105, 0.0125), egg(q, (0.002, -0.118, -0.009), (0.0175, 0.0165, 0.0145)), egg(m, (0.0145, -0.103, -0.011), (0.0115, 0.0135, 0.0105)))
        nose = cut(nose, egg(m, (0.0085, -0.112, -0.0215), (0.0050, 0.0075, 0.0060)), 0.004)
        d = melt(d, nose, 0.014)
        # Mouth: two lips and the line between.
        d = melt(d, egg(q, (0, -0.076, -0.046), (0.030, 0.022, 0.018)), 0.02)
        d = melt(d, cap(m, (0.0, -0.0975, -0.0405), (0.018, -0.090, -0.0425), 0.0050, 0.0030), 0.006)
        d = melt(d, cap(m, (0.0, -0.0965, -0.0510), (0.016, -0.090, -0.0495), 0.0062, 0.0035), 0.006)
        d = cut(d, cap(m, (0.0, -0.1035, -0.0455), (0.022, -0.090, -0.0458), 0.0022, 0.0015), 0.004)
        # Ears.
        ear = egg(m, (0.0845, 0.012, 0.010), (0.0115, 0.0230, 0.0330))
        ear = cut(ear, egg(m, (0.0950, 0.005, 0.012), (0.0085, 0.0130, 0.0200)), 0.006)
        d = melt(d, melt(ear, egg(m, (0.0830, 0.004, -0.022), (0.0080, 0.0100, 0.0110)), 0.008), 0.008)
        d = melt(d, cap(q, (0, 0.030, -0.03), (0, 0.045, -0.20), 0.060, 0.068), 0.03)  # Neck.
        # Wrinkles: the forehead, beside the eyes, and from the nose to the mouth.
        for z, w in ((0.083, 0.045), (0.097, 0.040), (0.110, 0.030)):
            d = d + 0.0022 * np.exp(-(((q[..., 2] - z - 0.10 * q[..., 0] ** 2 / 0.05) / 0.0028) ** 2)) * np.exp(-((q[..., 0] / w) ** 4)) * (q[..., 1] < -0.02)
        d = d + 0.0030 * np.exp(-((cap(m, (0.022, -0.100, -0.008), (0.040, -0.074, -0.052), 0, 0) / 0.0040) ** 2))
        for a, b in (((0.060, -0.066, 0.026), (0.073, -0.045, 0.036)), ((0.061, -0.064, 0.019), (0.076, -0.040, 0.019)), ((0.060, -0.064, 0.012), (0.073, -0.044, 0.003))):
            d = d + 0.0022 * np.exp(-((cap(m, a, b, 0, 0) / 0.0026) ** 2))
        d = d + 0.0025 * np.exp(-((cap(m, (0.0055, -0.108, 0.046), (0.0075, -0.104, 0.064), 0, 0) / 0.0030) ** 2))
        return d

    def face_paint(v):
        q = v - o
        m = np.stack([np.abs(q[:, 0]), q[:, 1], q[:, 2]], -1)
        c = flat(SKIN)(v)
        c = blend(c, "c2513c", 0.62 * bump(q, (0, -0.118, -0.006), (0.022, 0.03, 0.02)))
        c = blend(c, "c05a44", 0.50 * bump(m, (0.050, -0.075, -0.010), (0.024, 0.04, 0.020)))
        c = blend(c, "b9523e", 0.55 * bump(m, (0.088, 0.01, 0.01), (0.014, 0.04, 0.05)))
        c = blend(c, "7c4a46", 0.55 * bump(m, (0.034, -0.085, 0.024), (0.022, 0.03, 0.017)))
        c = blend(c, "9a4a42", 0.80 * bump(m, (0.008, -0.098, -0.046), (0.016, 0.012, 0.0085)))
        c = blend(c, "ecb890", 0.45 * bump(q, (0, -0.09, 0.085), (0.05, 0.05, 0.03)))
        # Soot.
        return blend(c, "4a3a40", 0.55 * bump(q, (0.045, -0.07, -0.005), (0.02, 0.04, 0.012)) * soft(v * 70) + 0.4 * bump(q, (-0.03, -0.08, 0.10), (0.025, 0.05, 0.012)) * soft(v * 60))

    f.lump("face", o + (-0.11, -0.15, -0.19), o + (0.11, 0.14, 0.17), 0.0022, face, face_paint, "skin", 5200)

    def eyes(p):
        m = np.stack([np.abs(p[..., 0] - o[0]), p[..., 1] - o[1], p[..., 2] - o[2]], -1)
        return np.linalg.norm(m - np.array((0.0340, -0.0655, 0.0180), np.float32), axis=-1) - 0.0182

    def eye_paint(v):
        q = v - o
        m = np.stack([np.abs(q[:, 0]), q[:, 1], q[:, 2]], -1)
        r = np.hypot(m[:, 0] - 0.0330, m[:, 2] - 0.0172)
        c = flat("efe6da")(v)
        front = q[:, 1] < -0.07
        c = np.where((front & (r < 0.0088))[:, None], flat("3a5a72")(v), c)
        c = np.where((front & (r < 0.0066))[:, None], flat("6f9ab4")(v), c)
        c = np.where((front & (r < 0.0038))[:, None], flat("140f16")(v), c)
        shine = np.hypot(m[:, 0] - 0.0300, q[:, 2] - 0.0212) < 0.0020
        return np.where((front & shine)[:, None], flat("ffffff")(v), c)

    f.lump("eyes", o + (-0.06, -0.10, -0.01), o + (0.06, -0.03, 0.05), 0.0011, eyes, eye_paint, "eye", 700)

    def strands(q, k, deep):
        """Locks side by side, running with the coordinate that `k` leaves out."""
        u = k + 0.5 * soft(q * 11)
        return deep * (np.abs(((u % 1.0) - 0.5)) * 2 - 0.5)

    def beard(p):
        q = p - o
        m = np.stack([np.abs(q[..., 0]), q[..., 1], q[..., 2]], -1)
        d = all_of(0.03, egg(q, (0, -0.048, -0.080), (0.072, 0.062, 0.046)), egg(q, (0, -0.066, -0.130), (0.056, 0.046, 0.070)), egg(q, (0, -0.074, -0.190), (0.030, 0.030, 0.060)),
                   cap(m, (0.070, -0.010, 0.020), (0.062, -0.030, -0.070), 0.017, 0.030))
        d = cut(d, egg(q, (0, -0.108, -0.048), (0.024, 0.026, 0.010)), 0.012)
        # A moustache, combed apart.
        mo = all_of(0.012, cap(m, (0.006, -0.112, -0.030), (0.030, -0.100, -0.043), 0.0105, 0.0120), cap(m, (0.030, -0.100, -0.043), (0.054, -0.080, -0.082), 0.0120, 0.0045))
        d = melt(d, mo, 0.006)
        return d + strands(q, np.arctan2(q[..., 0], -q[..., 1] + 0.02) * 9.0 + q[..., 2] * 9, 0.0062) + strands(q, np.arctan2(q[..., 0], -q[..., 1] + 0.02) * 23 + q[..., 2] * 16, 0.0026)

    def hair(p):
        q = p - o
        m = np.stack([np.abs(q[..., 0]), q[..., 1], q[..., 2]], -1)
        cap_ = egg(q, (0, 0.030, 0.058), (0.094, 0.108, 0.108))
        # It begins behind the forehead, goes around the ears and down the neck.
        line = -(q[..., 1] + 0.052 + 0.35 * np.maximum(m[..., 0] - 0.045, 0) - 0.55 * np.maximum(q[..., 2] - 0.10, 0))
        side = np.where(q[..., 2] < 0.035, 0.035 - q[..., 1] + 0.2 * (0.035 - q[..., 2]), -1)
        d = np.maximum(cap_, np.maximum(line, side * 0.8))
        d = melt(d, all_of(0.03, egg(q, (0, 0.085, 0.00), (0.070, 0.045, 0.075)), egg(q, (0, 0.082, -0.065), (0.052, 0.034, 0.055))), 0.03)
        brow = cap(m, (0.014, -0.106, 0.0455), (0.054, -0.080, 0.0530), 0.0085, 0.0050)
        d = d + strands(q, np.arctan2(q[..., 0], q[..., 2] + 0.10) * 9 + 2.2 * soft(q * 7), 0.0065) + strands(q, np.arctan2(q[..., 0], q[..., 2] + 0.10) * 24 + 2 * soft(q * 9), 0.0028)
        return np.minimum(d, brow + strands(q, q[..., 2] * 190 + m[..., 0] * 70, 0.0028) + 0.003 * (soft(q * 60) - 0.5))

    grey = lambda v: blend(blend(flat(HAIR)(v), "ece8e2", 0.8 * (soft(v * 22) - 0.3)), "6a6068", 0.9 * (soft(v * 15 + 5) - 0.45))
    f.lump("beard", o + (-0.10, -0.15, -0.27), o + (0.10, 0.05, 0.05), 0.0024, beard, grey, "hair", 3200)
    f.lump("hair", o + (-0.12, -0.14, -0.14), o + (0.12, 0.16, 0.19), 0.0026, hair, grey, "hair", 3400)


def torso(p):
    """The body below the clothes."""
    d = all_of(0.10, egg(p, (0, 0.01, 1.32), (0.235, 0.150, 0.220)), egg(p, (0, -0.030, 1.08), (0.205, 0.170, 0.200)), egg(p, (0, 0.0, 0.95), (0.190, 0.145, 0.120)))
    m = np.stack([np.abs(p[..., 0]), p[..., 1], p[..., 2]], -1)
    d = melt(d, cap(m, (0.05, 0.03, 1.50), (0.215, 0.01, 1.455), 0.070, 0.085), 0.06)
    return melt(d, cap(p, (0, 0.015, 1.44), (0, 0.005, 1.56), 0.085, 0.066), 0.05)


LEGS = [(s, (s * 0.100, 0.0, 0.92), (s * 0.150, -0.030 - 0.05 * (s > 0), 0.52), (s * 0.180, 0.020 - 0.09 * (s > 0), 0.13)) for s in (-1, 1)]


def legs(p):
    out = None
    for _, hip, knee, foot in LEGS:
        d = all_of(0.05, cap(p, hip, knee, 0.108, 0.076), cap(p, knee, foot, 0.078, 0.060))
        out = d if out is None else melt(out, d, 0.02)
    return out


def body(f):
    shirt = lambda p: np.maximum(torso(p) - 0.012 + folds(p, 0.12, 0.034, (1, 1, 0.6)) + folds(p, 0.055, 0.009), np.maximum(0.86 - p[..., 2], p[..., 2] - 1.545))
    f.lump("shirt", (-0.36, -0.27, 0.84), (0.36, 0.25, 1.60), 0.0068, shirt, lambda v: blend(flat(SHIRT)(v), "8d9a62", 0.5 * soft(v * 6)), "cloth", 3600)

    def collar(p):
        q = p - np.array((0, 0.0, 1.535), np.float32)
        r = np.hypot(q[..., 0], q[..., 1] * 1.05 - 0.01) - (0.082 + 0.25 * np.maximum(-q[..., 2], 0))
        d = np.maximum(np.abs(r) - 0.008, np.abs(q[..., 2] + 0.06 * (q[..., 1] < -0.05) * 0) - 0.030)
        return np.maximum(d, -(np.hypot(q[..., 0] * 1.0, (q[..., 1] + 0.10)) - 0.030 - 0.5 * np.maximum(q[..., 2], 0))) + folds(p, 0.05, 0.004)

    f.lump("collar", (-0.14, -0.14, 1.46), (0.14, 0.14, 1.60), 0.0042, collar, flat("768556"), "cloth", 900)
    trousers = lambda p: np.maximum(melt(legs(p) - 0.010, egg(p, (0, 0, 0.94), (0.195, 0.150, 0.11)), 0.05) + folds(p, 0.095, 0.030, (1, 1, 1.7)) + folds(p, 0.05, 0.008), np.maximum(p[..., 2] - 0.98, 0.24 - p[..., 2]))
    f.lump("trousers", (-0.34, -0.25, 0.22), (0.34, 0.24, 1.0), 0.0068, trousers, lambda v: blend(flat(TROUSERS)(v), "7a6a70", 0.5 * soft(v * 5)), "cloth", 3000)

    def boots(p):
        out = None
        for s, _, knee, foot in LEGS:
            x, y = foot[0], foot[1]
            k = np.array(knee) * 0.42 + np.array(foot) * 0.58
            d = cap(p, foot, k, 0.066, 0.084)
            d = all_of(0.04, d, cap(p, (x, y + 0.03, 0.062), (x + s * 0.035, y - 0.135, 0.050), 0.060, 0.056), cap(p, (x + s * 0.035, y - 0.135, 0.050), (x + s * 0.045, y - 0.175, 0.046), 0.056, 0.046))
            d = d + folds(p, 0.07, 0.008) * (p[..., 2] > 0.07)
            sole = np.maximum(all_of(0.03, cap(p, (x, y + 0.03, 0.02), (x + s * 0.035, y - 0.14, 0.02), 0.068, 0.064), cap(p, (x + s * 0.035, y - 0.14, 0.02), (x + s * 0.045, y - 0.175, 0.02), 0.064, 0.054)), p[..., 2] - 0.030)
            d = np.minimum(np.maximum(d, 0.026 - p[..., 2]), sole)
            cuff = np.hypot(np.hypot(p[..., 0] - k[0], p[..., 1] - k[1]) - 0.084, p[..., 2] - k[2] + 0.005) - 0.017
            d = melt(d, cuff + folds(p, 0.05, 0.006), 0.008)
            d = np.maximum(np.maximum(d, -p[..., 2]), p[..., 2] - k[2] - 0.016)
            out = d if out is None else np.minimum(out, d)
        return out

    f.lump("boots", (-0.34, -0.34, -0.01), (0.34, 0.16, 0.40), 0.0058, boots, lambda v: blend(blend(flat(BOOTS)(v), "7a5040", 0.7 * soft(v * 9)), "9a7a50", 0.7 * (v[:, 2] < 0.07) * soft(v * 20)), "hide", 3600)

    def under(p):
        """What the apron hangs over: a sheet over the belly, then straight down the legs."""
        d = melt(torso(p) - 0.026, legs(p) - 0.030, 0.10)
        hang = slab(p, (0, 0.0, 0.66), (0.200, 0.155, 0.36), 0.10)
        return melt(d, hang, 0.06)

    def apron(p):
        d = np.abs(under(p) + folds(p, 0.16, 0.022, (1.6, 1, 0.35)) * (p[..., 2] < 0.95)) - 0.0065
        ax, z = np.abs(p[..., 0]), p[..., 2]
        # Narrow at the chest, wide from the belt down, its lower edge uneven.
        wide = np.where(z > 1.02, 0.125 + 0.075 * np.clip((1.24 - z) / 0.22, 0, 1), 0.205)
        d = np.maximum(d, ax - wide)
        d = np.maximum(d, z - 1.395)
        d = np.maximum(d, 0.44 + 0.02 * np.sin(p[..., 0] * 23) - z)
        return np.maximum(d, p[..., 1] - 0.02)

    hem = lambda v: blend(blend(flat(APRON)(v), "a06a48", 0.55 * soft(v * 7)), "2a1a1c", 0.75 * soft(v * 11) * (v[:, 2] < 0.80) + 0.35 * bump(v, (0, -0.2, 1.1), (0.14, 0.2, 0.16)))
    f.lump("apron", (-0.25, -0.30, 0.40), (0.25, 0.06, 1.42), 0.0052, apron, hem, "hide", 3400)

    def straps(p):
        t = torso(p) - 0.024
        ax = np.abs(p[..., 0])
        # Over the shoulders, and a broad belt with a pocket of tools.
        over = np.maximum(np.abs(t) - 0.007, np.maximum(np.abs(ax - 0.108) - 0.021, 1.34 - p[..., 2]))
        belt = np.maximum(np.abs(melt(t, under(p), 0.02) - 0.010) - 0.008, np.abs(p[..., 2] - 1.005) - 0.028)
        return np.minimum(over, belt)

    f.lump("straps", (-0.30, -0.30, 0.94), (0.30, 0.24, 1.62), 0.0056, straps, flat("3e2622"), "hide", 2400)
    buckle = lambda p: np.minimum(np.maximum(slab(p, (0.0, -0.222, 1.005), (0.040, 0.012, 0.036), 0.008), -slab(p, (0.0, -0.222, 1.005), (0.026, 0.03, 0.022), 0.005)), cap(p, (-0.028, -0.226, 1.005), (0.022, -0.232, 1.005), 0.005, 0.004))
    f.lump("buckle", (-0.06, -0.26, 0.95), (0.06, -0.19, 1.06), 0.0024, buckle, flat("c09a52"), "hide", 400)


SHOULDER = (-0.262, 0.005, 1.455)


def smith_body():
    """All of the blacksmith but the head and the arm with the hammer."""
    f = Figure("smith_body", 2048, 41)
    body(f)
    arm(f, 1, (0.262, 0.005, 1.455), (0.395, -0.055, 1.175), (0.395, -0.330, 0.985), (0.395, -0.435, 0.925), (0.95, 0.30, 0.10), (0.1, -0.9, -0.3), "left")
    return f


def smith_head():
    f = Figure("smith_head", 1024, 43)
    f.grown = 1.13
    head(f)
    return f


def smith_arm():
    """The arm that swings, as it is when the hammer lies on the iron."""
    f = Figure("smith_arm", 1024, 47)
    grip = (-0.290, -0.390, 1.005)
    arm(f, -1, SHOULDER, (-0.385, -0.030, 1.190), (-0.318, -0.290, 1.050), grip, (0.60, -0.75, -0.20), (0.2, -0.6, -0.5), "right")
    g, a = np.array(grip), np.array((0.60, -0.75, -0.20))
    a = a / np.linalg.norm(a)
    f.rod([tuple(g - a * 0.11), tuple(g + a * 0.05), tuple(g + a * 0.27)], [0.018, 0.0155, 0.0170], "wood", "a87a4c", around=10)
    # The head of the hammer lies across the handle and looks down.
    at, down = Vector(g + a * 0.25), Vector((0, 0, -1))
    down = (down - Vector(a) * down.dot(Vector(a))).normalized()
    side = Vector(a).cross(down)
    turn = tuple(Matrix((down, side, a)).transposed().to_euler())
    f.box(tuple(at - down * 0.008), (0.125, 0.056, 0.058), "iron", "767b8c", turn=turn, bevel=0.009, rough=0.003, cuts=1)
    f.box(tuple(at + down * 0.060), (0.030, 0.064, 0.066), "steel", "9298a8", turn=turn, bevel=0.010)
    return f


PEOPLE = {"smith_body": smith_body, "smith_head": smith_head, "smith_arm": smith_arm}
