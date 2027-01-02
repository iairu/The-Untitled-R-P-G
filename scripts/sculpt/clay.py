"""Shapes pieces in Blender, paints them, and bakes what is fine into pictures.

Every thing is a list of pieces. A piece is a mesh with bevelled, slightly uneven edges and a
kind of material; its fine relief (grain, pores, dents) is only in the material and ends up in
the normal picture. Blender's z is up and its -y is the front; the game gets y up, z front."""
import math
import random

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise

V = Vector


def srgb(h):
    """A colour as written in a paint program, as light."""
    c = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


# ---------------------------------------------------------------- materials


class Nodes:
    """Writes a material down as a sum of nodes instead of as a picture of them."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()

    def add(self, kind, **given):
        n = self.t.nodes.new("ShaderNode" + kind)
        for k, v in given.items():
            if hasattr(n, k) and k not in n.inputs:
                setattr(n, k, v)
            else:
                self.put(n.inputs[k.replace("_", " ")], v)
        return n

    def put(self, to, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, to)
        elif isinstance(v, str):
            to.default_value = (*srgb(v), 1)
        else:
            to.default_value = v

    def math(self, op, a, b=0.0, c=0.0):
        n = self.add("Math", operation=op)
        for i, v in enumerate((a, b, c)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def mix(self, a, b, share, how="MIX"):
        n = self.add("MixRGB", blend_type=how)
        self.put(n.inputs[0], share)
        self.put(n.inputs[1], a)
        self.put(n.inputs[2], b)
        return n.outputs[0]

    def step(self, v, low, high):
        n = self.add("MapRange", clamp=True, interpolation_type="SMOOTHSTEP")
        for k, x in (("Value", v), ("From Min", low), ("From Max", high)):
            self.put(n.inputs[k], x)
        return n.outputs[0]

    def at(self, stretch=(1, 1, 1)):
        """Where on the piece, in metres, each piece a little elsewhere. `stretch` follows the
        piece's own long side, so grain always runs along a plank."""
        own = self.add("Attribute", attribute_name="own").outputs["Vector"]
        m = self.add("Mapping")
        self.put(m.inputs["Vector"], own)
        self.put(m.inputs["Scale"], stretch)
        return m.outputs[0]

    def noise(self, at, size, detail=4.0, rough=0.55, bend=0.0):
        n = self.add("TexNoise", Scale=size, Detail=detail, Roughness=rough, Distortion=bend)
        self.put(n.inputs["Vector"], at)
        return n.outputs[0]

    def cells(self, at, size, feature="F1"):
        n = self.add("TexVoronoi", feature=feature, Scale=size)
        self.put(n.inputs["Vector"], at)
        return n.outputs[0]


def worn(n, wide):
    """1 at edges that stick out, where hands, weather and hammers have been."""
    bevel = n.add("Bevel", samples=8, Radius=wide).outputs[0]
    geo = n.add("NewGeometry").outputs["Normal"]
    dot = n.add("VectorMath", operation="DOT_PRODUCT")
    n.put(dot.inputs[0], bevel)
    n.put(dot.inputs[1], geo)
    return n.step(dot.outputs["Value"], 0.995, 0.86)


def material(kind, colour, glow=0.0):
    """One of the kinds below, in one colour. Returns (material, name)."""
    name = f"{kind} {colour} {glow}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    n = Nodes(name)
    luck = n.add("Attribute", attribute_name="luck").outputs["Fac"]
    light = n.mix(colour, "ffffff", 0.34)
    dark = n.mix(colour, "1c1420", 0.55)
    at = n.at()
    edge = worn(n, 0.03)
    metal, rough = 0.0, 0.85
    cold = n.step(n.noise(at, 1.3, 2), 0.4, 0.65)

    if kind == "wood":
        grain_at = n.at((0.9, 14, 14))
        rings = n.noise(grain_at, 2.2, 6, 0.6, 0.35)
        fine = n.noise(n.at((3, 90, 90)), 1.6, 3, 0.6)
        high = n.math("ADD", n.math("MULTIPLY", rings, 1.0), n.math("MULTIPLY", fine, 0.35))
        crack = n.step(n.noise(n.at((0.7, 22, 22)), 1.7, 2, 0.4, 0.2), 0.36, 0.30)
        high = n.math("SUBTRACT", high, n.math("MULTIPLY", crack, 0.9))
        c = n.mix(dark, colour, n.step(rings, 0.34, 0.56))
        c = n.mix(c, light, n.math("MULTIPLY", n.step(rings, 0.55, 0.75), 0.55))
        c = n.mix(c, "1a1016", n.math("MULTIPLY", crack, 0.75))
        depth, far = 0.9, 0.012
    elif kind == "bark":
        ridges = n.noise(n.at((2.2, 9, 9)), 2.4, 5, 0.6, 0.6)
        high = n.math("ABSOLUTE", n.math("SUBTRACT", ridges, 0.5))
        c = n.mix(dark, n.mix(colour, "b8a894", 0.35), n.step(high, 0.02, 0.17))
        depth, far = 1.0, 0.05
    elif kind == "stone":
        big = n.noise(at, 3.2, 6, 0.62)
        pits = n.step(n.cells(at, 26), 0.10, 0.30)
        chips = n.noise(at, 14, 5, 0.65, 0.3)
        high = n.math("ADD", big, n.math("ADD", n.math("MULTIPLY", pits, 0.10), n.math("MULTIPLY", chips, 0.35)))
        c = n.mix(dark, colour, n.step(big, 0.30, 0.55))
        c = n.mix(c, light, n.math("MULTIPLY", n.step(chips, 0.50, 0.72), 0.55))
        c = n.mix(c, "6f86a8", n.math("MULTIPLY", cold, 0.20))
        depth, far = 0.8, 0.035
    elif kind == "plaster":
        waves = n.noise(at, 2.0, 4, 0.5)
        trowel = n.noise(n.at((3.0, 9, 9)), 1.5, 4, 0.6, 0.8)
        # Cracks wander, so the cells they follow are bent first.
        bend = n.add("TexNoise", Scale=3.0, Detail=4.0)
        n.put(bend.inputs["Vector"], at)
        bent = n.add("VectorMath", operation="ADD")
        n.put(bent.inputs[0], at)
        n.put(bent.inputs[1], bend.outputs["Color"])
        crack = n.step(n.cells(bent.outputs[0], 1.1, "DISTANCE_TO_EDGE"), 0.012, 0.0)
        crack = n.math("MULTIPLY", crack, n.step(waves, 0.52, 0.62))
        high = n.math("SUBTRACT", n.math("ADD", waves, n.math("MULTIPLY", trowel, 0.5)), n.math("MULTIPLY", crack, 0.5))
        c = n.mix(n.mix(colour, "8a6a52", 0.42), colour, n.step(waves, 0.36, 0.56))
        c = n.mix(c, light, n.math("MULTIPLY", n.step(trowel, 0.5, 0.7), 0.6))
        c = n.mix(c, "6a5048", n.math("MULTIPLY", crack, 0.8))
        # Rain and mud have been at it from below, smoke and eaves from above.
        high_up = n.add("SeparateXYZ")
        n.put(high_up.inputs[0], n.add("NewGeometry").outputs["Position"])
        low = n.math("MULTIPLY", n.step(high_up.outputs[2], 1.7, 0.4), n.step(n.noise(at, 2.6, 5), 0.34, 0.62))
        c = n.mix(c, "8a6b4a", n.math("MULTIPLY", low, 0.75))
        depth, far = 0.7, 0.03
    elif kind in ("iron", "steel"):
        blows = n.cells(at, 20, "SMOOTH_F1")
        rust = n.step(n.noise(at, 9, 6, 0.7), 0.50, 0.68)
        fine = n.noise(at, 60, 3)
        high = n.math("ADD", blows, n.math("ADD", n.math("MULTIPLY", fine, 0.12), n.math("MULTIPLY", rust, 0.12)))
        c = n.mix(dark, colour, n.step(blows, 0.05, 0.6))
        c = n.mix(c, "7a4630", n.math("MULTIPLY", rust, 0.45 if kind == "iron" else 0.0))
        light = n.mix(colour, "dfe6f2", 0.65)
        depth, far, metal, rough = (0.55, 0.012, 0.8, 0.42) if kind == "iron" else (0.15, 0.006, 0.9, 0.25)
    elif kind == "tile":
        big = n.noise(at, 5, 5, 0.6)
        high = n.math("ADD", big, n.math("MULTIPLY", n.noise(at, 30, 3), 0.3))
        c = n.mix(dark, colour, n.step(big, 0.28, 0.55))
        c = n.mix(c, light, n.math("MULTIPLY", n.step(big, 0.55, 0.75), 0.5))
        c = n.mix(c, "6c7a3c", n.math("MULTIPLY", n.step(n.noise(at, 2.2, 5), 0.60, 0.70), 0.65))
        depth, far, rough = 0.6, 0.02, 0.7
    elif kind == "leather":
        big = n.noise(at, 7, 5, 0.6)
        high = n.math("ADD", big, n.math("MULTIPLY", n.cells(at, 70, "SMOOTH_F1"), 0.3))
        c = n.mix(dark, colour, n.step(big, 0.3, 0.6))
        depth, far, rough = 0.6, 0.012, 0.55
    elif kind in ("skin", "hair", "cloth", "hide", "eye"):
        # The sculptor has already said which colour is where.
        c = n.add("Attribute", attribute_name="tint").outputs["Color"]
        if kind == "eye":
            high = n.noise(at, 3, 1)
            depth, far, rough = 0.0, 0.001, 0.08
        elif kind == "skin":
            high = n.math("ADD", n.noise(at, 45, 4, 0.6), n.math("MULTIPLY", n.cells(at, 420), 0.15))
            c = n.mix(c, n.mix(c, "b4503c", 0.5), n.math("MULTIPLY", n.step(n.noise(at, 16, 4), 0.50, 0.72), 0.5))
            depth, far, rough = 0.25, 0.003, 0.5
        elif kind == "hair":
            high = n.noise(n.at((6, 70, 70)), 2.2, 4, 0.6)
            c = n.mix(n.mix(c, "2a2430", 0.55), c, n.step(high, 0.36, 0.60))
            depth, far, rough = 0.8, 0.008, 0.6
        elif kind == "cloth":
            weave = n.math("MULTIPLY", n.noise(n.at((260, 40, 40)), 1, 2), n.noise(n.at((40, 260, 40)), 1, 2))
            high = n.math("ADD", n.noise(at, 9, 5, 0.6), n.math("MULTIPLY", weave, 0.9))
            c = n.mix(n.mix(c, "1c1420", 0.35), c, n.step(n.noise(at, 6, 5), 0.30, 0.58))
            depth, far = 0.6, 0.006
        else:
            high = n.math("ADD", n.noise(at, 11, 5, 0.65), n.math("MULTIPLY", n.cells(at, 90, "SMOOTH_F1"), 0.25))
            scratch = n.step(n.noise(n.at((60, 5, 9)), 1.2, 3, 0.6, 0.5), 0.62, 0.70)
            c = n.mix(n.mix(c, "1c1018", 0.5), c, n.step(n.noise(at, 5, 6, 0.65), 0.34, 0.60))
            c = n.mix(c, "c89a6c", n.math("MULTIPLY", scratch, 0.35))
            depth, far, rough = 0.6, 0.008, 0.5
        light = n.mix(c, "ffffff", 0.18)
    elif kind == "glass":
        big = n.noise(at, 2.5, 3)
        high = big
        c = n.mix(colour, "a9c6e6", n.math("MULTIPLY", n.step(big, 0.48, 0.60), 0.5))
        depth, far, rough = 0.25, 0.01, 0.12
    else:  # "plain": glowing iron, flowers
        high = n.noise(at, 12, 4)
        c = n.mix(n.mix(colour, "3a1410", 0.45), colour, n.step(high, 0.3, 0.55))
        depth, far = 0.5, 0.01

    # No two pieces have quite the same tone, and where they are worn they are pale.
    hue = n.add("HueSaturation", Value=n.math("ADD", 0.80, n.math("MULTIPLY", luck, 0.42)))
    n.put(hue.inputs["Hue"], n.math("ADD", 0.485, n.math("MULTIPLY", luck, 0.03)))
    n.put(hue.inputs["Color"], c)
    c = hue.outputs[0]
    ragged = n.math("MULTIPLY", edge, n.step(n.noise(at, 11, 4, 0.7), 0.28, 0.6))
    c = n.mix(c, light, n.math("MULTIPLY", ragged, 0.75 if kind != "glass" else 0.0))
    if glow:
        c = n.mix(colour, "fff0b0", n.step(high, 0.4, 0.7))
    bump = n.add("Bump", Strength=depth, Distance=far)
    n.put(bump.inputs["Height"], high)
    bsdf = n.add("BsdfDiffuse")
    n.put(bsdf.inputs["Normal"], bump.outputs[0])
    emit = n.add("Emission")
    out = n.add("OutputMaterial")
    n.put(out.inputs[0], bsdf.outputs[0])
    # What each picture is baked from.
    packed = n.add("CombineColor")
    for i, v in enumerate((rough, metal, glow)):
        n.put(packed.inputs[i], v)
    emit.name, out.name, bsdf.name = "emit", "out", "bsdf"
    paint = n.add("MixRGB")
    n.put(paint.inputs[0], 0.0)
    n.put(paint.inputs[1], c)
    paint.name = "paint"
    packed.name = "packed"
    return n.mat


# ---------------------------------------------------------------- pieces


class Thing:
    """What ends up as one mesh with one set of pictures."""

    # Whether it is the fine sculpture the pictures are taken from, or the lean one that wears them.
    fine = True

    def __init__(self, name, size, seed=1):
        self.name, self.size, self.pieces = name, size, []
        self.luck = random.Random(seed)

    def keep(self, bm, kind, colour, glow=0.0, long=None, at=None, tone=None):
        """Turns a finished bmesh into a piece. `long` is the direction grain runs."""
        me = bpy.data.meshes.new("piece")
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("piece", me)
        bpy.context.collection.objects.link(ob)
        me.materials.append(material(kind, colour, glow))
        luck = self.luck.random() if tone is None else tone
        off = V((self.luck.random() * 40, self.luck.random() * 40, self.luck.random() * 40))
        turn = Matrix.Identity(3)
        if long is not None:
            turn = V(long).to_track_quat("X", "Z").to_matrix().inverted()
        own = me.attributes.new("own", "FLOAT_VECTOR", "POINT")
        for v in me.vertices:
            own.data[v.index].vector = turn @ v.co + off
        fac = me.attributes.new("luck", "FLOAT", "POINT")
        for v in me.vertices:
            fac.data[v.index].value = luck
        self.pieces.append(ob)
        return ob

    def box(self, at, size, kind, colour, turn=(0, 0, 0), bevel=0.02, rough=0.0, cuts=0, grain=None, taper=None, **more):
        """A beam, a board, a block. `rough` moves its corners and, with `cuts`, its sides."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = V((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        if not self.fine:
            cuts = cuts // 3
        if cuts:
            most = max(size)
            for axis in range(3):
                every = max(1, round(size[axis] / most * (cuts + 1)))
                for i in range(1, every):
                    co = V((0, 0, 0))
                    co[axis] = size[axis] * (i / every - 0.5)
                    no = V((0, 0, 0))
                    no[axis] = 1
                    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
        if taper:
            for v in bm.verts:
                t = v.co.z / size[2] + 0.5
                v.co.x *= 1 + (taper[0] - 1) * t
                v.co.y *= 1 + (taper[1] - 1) * t
        hard = [e for e in bm.edges if e.is_manifold and e.calc_face_angle() > 0.6]
        if rough:
            s = self.luck.random() * 90
            for v in bm.verts:
                v.co += noise.noise_vector(v.co * 2.3 + V((s, s, s))) * rough
        b = min(bevel, min(size) * 0.3)
        if self.fine:
            bmesh.ops.bevel(bm, geom=hard, offset=b, segments=2, profile=0.6, affect="EDGES")
        elif sorted(size)[1] > 0.10 and kind != "tile":
            bmesh.ops.bevel(bm, geom=hard, offset=b * 0.8, segments=1, profile=0.5, affect="EDGES")
        m = Matrix.Translation(at) @ Euler(turn).to_matrix().to_4x4()
        bm.transform(m)
        axis = V((0, 0, 0))
        axis[max(range(3), key=lambda i: size[i]) if grain is None else grain] = 1
        return self.keep(bm, kind, colour, long=m.to_3x3() @ axis, **more)

    def lathe(self, at, rings, kind, colour, turn=(0, 0, 0), around=20, rough=0.0, lid=True, **more):
        """Turned on a wheel: `rings` are (radius, height) from below to above."""
        around = around if self.fine else max(6, around * 2 // 3)
        bm = bmesh.new()
        rows = []
        s = self.luck.random() * 50
        for r, h in rings:
            row = []
            for i in range(around):
                a = 2 * math.pi * i / around
                p = V((math.cos(a) * r, math.sin(a) * r, h))
                row.append(bm.verts.new(p + noise.noise_vector(p * 3 + V((s, 0, s))) * rough))
            rows.append(row)
        for low, high in zip(rows, rows[1:]):
            for i in range(around):
                j = (i + 1) % around
                bm.faces.new((low[i], low[j], high[j], high[i]))
        if lid:
            bm.faces.new(reversed(rows[0]))
            bm.faces.new(rows[-1])
        m = Matrix.Translation(at) @ Euler(turn).to_matrix().to_4x4()
        bm.transform(m)
        return self.keep(bm, kind, colour, long=m.to_3x3() @ V((0, 0, 1)), **more)

    def rod(self, points, radius, kind, colour, around=8, **more):
        """A bent bar through these points. `radius` may be one number or one per point."""
        around = around if self.fine else max(5, around * 3 // 4)
        bm = bmesh.new()
        pts = [V(p) for p in points]
        rows = []
        side = None
        for i, p in enumerate(pts):
            way = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            if side is None:
                side = way.orthogonal().normalized()
            side = (side - way * side.dot(way)).normalized()
            up = way.cross(side)
            r = radius[i] if isinstance(radius, (list, tuple)) else radius
            rows.append([bm.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * r) for a in (2 * math.pi * k / around for k in range(around))])
        for low, high in zip(rows, rows[1:]):
            for i in range(around):
                j = (i + 1) % around
                bm.faces.new((low[i], low[j], high[j], high[i]))
        bm.faces.new(reversed(rows[0]))
        bm.faces.new(rows[-1])
        return self.keep(bm, kind, colour, long=pts[-1] - pts[0], **more)

    def rock(self, at, size, kind="stone", colour="9a938c", detail=3, seed=None, flat=0.0, planes=9, **more):
        """A boulder: a ball cut by a few planes, then weathered."""
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=detail if self.fine else max(1, detail - 1), radius=1.0)
        luck = random.Random(self.luck.random() if seed is None else seed)
        cuts = []
        for _ in range(planes):
            d = V((luck.gauss(0, 1), luck.gauss(0, 1), luck.gauss(0, 0.8))).normalized()
            cuts.append((d, 0.62 + 0.28 * luck.random()))
        s = luck.random() * 90
        for v in bm.verts:
            for d, far in cuts:
                over = v.co.dot(d) - far
                if over > 0:
                    v.co -= d * over * 0.92
            v.co += noise.noise_vector(v.co * 1.7 + V((s, s, 0))) * 0.07 + noise.noise_vector(v.co * 5 + V((s, 0, s))) * 0.02
            v.co = V((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        bm.transform(Matrix.Translation(at) @ Euler((0, 0, luck.random() * 6)).to_matrix().to_4x4())
        return self.keep(bm, kind, colour, **more)

    def flag(self, at, wide, colour):
        """A paving stone: an uneven slab with a flat, trodden top."""
        bm = bmesh.new()
        n, s = 9, self.luck.random() * 90
        rows = []
        corners = [wide * (0.84 + 0.30 * self.luck.random()) * (1.0 if i % 2 else 0.93) for i in range(n)]
        for z, f in ((-0.10, 1.0), (-0.016, 1.0), (-0.003, 0.965), (0.0, 0.90), (0.004, 0.5)):
            rows.append([bm.verts.new(V((math.cos(2 * math.pi * i / n) * corners[i] * f, math.sin(2 * math.pi * i / n) * corners[i] * f * 0.86, z))) for i in range(n)])
        for low, high in zip(rows, rows[1:]):
            for i in range(n):
                bm.faces.new((low[i], low[(i + 1) % n], high[(i + 1) % n], high[i]))
        bm.faces.new(rows[-1])
        for v in bm.verts:
            v.co += noise.noise_vector(v.co * 3 + V((s, s, 0))) * 0.012
        bm.transform(Matrix.Translation(at) @ Euler((0.03 * (self.luck.random() - 0.5), 0.03 * (self.luck.random() - 0.5), self.luck.random() * 6)).to_matrix().to_4x4())
        return self.keep(bm, "stone", colour)

    # ------------------------------------------------------------ baking

    def whole(self):
        """All pieces as one mesh, unwrapped."""
        bpy.ops.object.select_all(action="DESELECT")
        for o in self.pieces:
            o.select_set(True)
        bpy.context.view_layer.objects.active = self.pieces[0]
        if len(self.pieces) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        ob.name = self.name
        return ob


def unwrap(ob, size, gap=3):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=gap / size, area_weight=0.3, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def sharpen(ob, angle=38):
    """Edges steeper than this stay edges."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for e in bm.edges:
        e.smooth = not (e.is_manifold and e.calc_face_angle() > math.radians(angle))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me)
    bm.free()


def bake(ob, size, what, samples=8, fine=None):
    """One picture of `ob`: "paint" (colour), "packed" (rough, metal, glow), "normal" or "ao".
    `fine` is a much finer sculpture of the same, which the picture is then taken from."""
    import numpy as np

    img = bpy.data.images.new(f"{ob.name} {what}", size, size, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 6
    for slot in {m.name: m for o in (ob, fine) if o for m in o.data.materials}.values():
        t = slot.node_tree
        holder = t.nodes.get("holder") or t.nodes.new("ShaderNodeTexImage")
        holder.name = "holder"
        holder.image = img
        t.nodes.active = holder
        out, emit, bsdf = (t.nodes[k] for k in ("out", "emit", "bsdf"))
        if what in ("paint", "packed"):
            t.links.new(t.nodes[what].outputs[0], emit.inputs[0])
            t.links.new(emit.outputs[0], out.inputs[0])
        else:
            t.links.new(bsdf.outputs[0], out.inputs[0])
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    kind = {"paint": "EMIT", "packed": "EMIT", "normal": "NORMAL", "ao": "AO"}[what]
    if fine:
        fine.select_set(True)
    bpy.ops.object.bake(type=kind, use_selected_to_active=bool(fine), cage_extrusion=0.012, max_ray_distance=0.03)
    data = np.empty(size * size * 4, dtype=np.float32)
    img.pixels.foreach_get(data)
    bpy.data.images.remove(img)
    return data.reshape(size, size, 4)[::-1]


def corners(ob):
    """What the game needs: one row per corner (place, normal, tangent, uv) and the faces."""
    import numpy as np

    me = ob.data
    me.calc_loop_triangles()
    me.calc_tangents()
    n = len(me.loops)
    get = lambda src, key, wide: (lambda a: (src.foreach_get(key, a), a.reshape(-1, wide))[1])(np.empty(len(src) * wide, dtype=np.float32))
    place = get(me.vertices, "co", 3)
    vert = np.empty(n, dtype=np.int32)
    me.loops.foreach_get("vertex_index", vert)
    normal, tangent = get(me.loops, "normal", 3), get(me.loops, "tangent", 3)
    sign = get(me.loops, "bitangent_sign", 1)
    uv = get(me.uv_layers.active.data, "uv", 2)
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    flip = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)
    rows = np.concatenate([flip(place[vert]), flip(normal), flip(tangent), sign, uv[:, :1], 1 - uv[:, 1:]], 1)
    _, first, where = np.unique(np.round(rows, 3), axis=0, return_index=True, return_inverse=True)
    return rows[first], where.reshape(-1)[tri]
