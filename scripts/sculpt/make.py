"""Sculpts, paints and bakes the things of smithy.py and homes.py.
  python make.py <out folder> [names...]         all pictures and meshes
  python make.py --look <picture.png> <name>     only a quick picture, to judge the shape"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import clay
import homes
import trees
from people import PEOPLE
from smithy import THINGS

THINGS = {**THINGS, **homes.THINGS, **trees.THINGS}


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.cycles.device = "CPU"
    bpy.context.preferences.edit.undo_steps = 0


def look(path, name, turn=0.5, up=0.35, wide=900, samples=24, zoom=1.0, aim=None):
    fresh()
    obs = []
    for n in name.split("+"):
        ob = {**THINGS, **PEOPLE}[n]().whole()
        clay.sharpen(ob)
        print(n, "faces", sum(len(p.vertices) - 2 for p in ob.data.polygons))
        obs.append(ob)
    shoot(path, obs, turn, up, wide, samples, zoom, aim)


def shoot(path, obs, turn, up, wide, samples, zoom, aim):
    scene = bpy.context.scene
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    low, high = (Vector([f(p[i] for p in pts) for i in range(3)]) for f in (min, max))
    mid = Vector(aim) if aim else (low + high) / 2
    size = (high - low).length / zoom
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    way = Vector((math.sin(turn) * math.cos(up), -math.cos(turn) * math.cos(up), math.sin(up)))
    cam.location = mid + way * size * 1.55
    cam.rotation_euler = (-way).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle = 4.5, 0.05
    sun.data.color = (1.0, 0.92, 0.78)
    sun.rotation_euler = Vector((0.765, -0.57 * -1, -0.55)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.45, 0.55, 0.8, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.7
    for m in bpy.data.materials:
        n = m.node_tree.nodes if m.use_nodes else {}
        if "paint" in n:
            m.node_tree.links.new(n["paint"].outputs[0], n["bsdf"].inputs[0])
    r = scene.render
    r.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", samples, True
    r.resolution_x, r.resolution_y, r.filepath = wide, int(wide * 0.75), path
    scene.view_settings.view_transform = "Standard"
    bpy.ops.render.render(write_still=True)


def strokes(paint, mask, seed, scale):
    """Paints the picture over again with the brush strokes cut from Ondrej's own paintings:
    broad ones first, then finer ones where there is something fine to say."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    sheet = np.asarray(Image.open(os.path.join(os.path.dirname(__file__), "../../game/app/assets/dabs.png")).convert("RGB"), np.float32) / 255
    h, w = sheet.shape[0] // 8, sheet.shape[1] // 2
    dabs = [Image.fromarray((sheet[r * h : (r + 1) * h, c * w : (c + 1) * w] * 255).astype(np.uint8)) for r in range(8) for c in range(2)]
    size = paint.shape[0]
    luck = np.random.default_rng(seed)
    out = paint.copy()
    grey = gaussian_filter(paint @ np.array((0.3, 0.59, 0.11), np.float32), 2.5)
    gy, gx = np.gradient(grey)
    flow = np.arctan2(gaussian_filter(2 * gx * gy, 6), gaussian_filter(gx * gx - gy * gy, 6)) / 2 + math.pi / 2
    busy = gaussian_filter(np.hypot(gx, gy), 4)
    limit = np.quantile(busy[mask], 0.55)
    # Every stroke, already turned and sized, so that laying one down is quick.
    for long, wide, part, much in ((38 * scale, 13 * scale, 1.0, 0.75), (21 * scale, 7 * scale, 0.9, 0.62), (11 * scale, 3.6 * scale, 0.5, 0.5)):
        turned = []
        for d in dabs:
            small = d.resize((max(3, round(long)), max(2, round(wide))), Image.LANCZOS)
            turned.append([np.asarray(small.rotate(-a * 180 / 16, expand=True, resample=Image.BICUBIC), np.float32) / 255 for a in range(16)])
        soft = np.stack([gaussian_filter(paint[..., k] * mask, wide * 0.3) for k in range(3)], -1) / np.maximum(gaussian_filter(mask.astype(np.float32), wide * 0.3), 1e-3)[..., None]
        count = int(mask.sum() * part / (long * wide) * 2.6)
        ys, xs = np.nonzero(mask)
        for i in luck.integers(0, len(xs), count):
            x, y = xs[i], ys[i]
            if long > 30 * scale and busy[y, x] > limit * 2.2:
                continue
            a = int(round((flow[y, x] + luck.normal(0, 0.16)) / math.pi * 16)) % 16
            d = turned[luck.integers(16)][a]
            x0, y0 = x - d.shape[1] // 2, y - d.shape[0] // 2
            if x0 < 0 or y0 < 0 or x0 + d.shape[1] > size or y0 + d.shape[0] > size:
                continue
            at = np.s_[y0 : y0 + d.shape[0], x0 : x0 + d.shape[1]]
            ink = np.clip((d[..., 0] - 0.2) / 0.3, 0, 1) * mask[at] * much
            tone = soft[y, x] * (1 + 0.16 * (luck.random() - 0.5) + 0.34 * (d[..., 1:2] - 0.5))
            # A stroke stops where something of a quite different colour begins.
            apart = np.abs(paint[at] - soft[y, x]).sum(-1)
            ink *= np.clip(1.5 - apart * 2.6, 0, 1)
            out[at] += (tone - out[at]) * ink[..., None]
    return out


def seen(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 0) ** (1 / 2.4) - 0.055)


def floor():
    """Ground under everything, so corners near it get their shade."""
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.005))
    return bpy.context.object


# Where the things stand, in metres east and south of the middle of Noonstead.
SPOTS = {"house": (10.0, -22.86), "forge": (6.1, -27.0), "anvil": (4.9, -25.0), "rack": (8.6, -27.4), "yard": (4.6, -25.3)}
MIDDLE, WIDE, DEEP = (7.0, -24.5), 16.0, 12.0


def around(but, mid):
    """Everything else that stands there, to take the light away from corners."""
    clay.Thing.fine = False
    for name, (x, y) in SPOTS.items():
        if name not in but:
            THINGS[name]().whole().location = (x - mid[0], mid[1] - y, 0)


def write_mesh(path, rows, faces):
    low, high = rows[:, :3].min(0), rows[:, :3].max(0)
    high = np.maximum(high, low + 1e-3)
    with open(path, "wb") as f:
        np.array([len(rows), len(faces)], np.uint32).tofile(f)
        np.concatenate([low, high]).astype(np.float32).tofile(f)
        np.round((rows[:, :3] - low) / (high - low) * 65535).astype(np.uint16).tofile(f)
        np.round(np.clip(rows[:, 10:12], 0, 1) * 65535).astype(np.uint16).tofile(f)
        np.round(np.clip(rows[:, 3:6], -1, 1) * 127).astype(np.int8).tofile(f)
        np.round(np.clip(rows[:, 6:10], -1, 1) * 127).astype(np.int8).tofile(f)
        f.write(b"\0" * (-f.tell() % 4))
        faces.astype(np.uint32).tofile(f)


def shade(folder, name=None):
    """The soft shade around the feet of everything in the smith's corner, or of one thing that
    stands by itself, as a sheet that lies on the ground."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    fresh()
    if name:
        clay.Thing.fine = False
        thing = THINGS[name]().whole()
        reach = [max(abs(v.co[k]) for v in thing.data.vertices if v.co.z < 1.0) * 2 + 2.4 for k in (0, 1)]
    else:
        around((), MIDDLE)
        reach = (WIDE, DEEP)
    size, out = (256, f"{name}_shade") if name else (512, "shade")
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0.012))
    sheet = bpy.context.object
    sheet.scale = (*reach, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    sheet.data.materials.append(clay.material("plain", "808080"))
    ao = clay.bake(sheet, size, "ao", 64)[..., 0]
    y, x = np.mgrid[0:size, 0:size] / (size - 1) * 2 - 1
    fade = np.clip((1 - np.maximum(np.abs(x), np.abs(y))) / 0.18, 0, 1)
    ao = 1 - (1 - np.clip(gaussian_filter(ao, 1.2), 0, 1)) * fade
    save = lambda a, n, **k: Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, n), **k)
    save(np.stack([ao * 0 + 1] * 3, -1), f"{out}-paint.webp")
    save(np.stack([ao * 0 + 0.5, ao * 0 + 0.5, ao], -1), f"{out}-relief.jpg", quality=92)
    save(np.ones((64, 64, 3)), f"{out}-stuff.webp")
    rows, faces = clay.corners(sheet)
    rows[:, 1] += 0.012
    write_mesh(os.path.join(folder, f"{out}.mesh"), rows, faces)


def finish(name, folder):
    """Sculpts one thing twice, fine and lean, and takes the pictures of the fine one."""
    from PIL import Image

    fresh()
    began = time.time()
    clay.Thing.fine = True
    make = {**THINGS, **PEOPLE}[name]
    t = make()
    size = t.size
    if name in PEOPLE:
        lean = []
        for o in t.pieces:
            twin = o.copy()
            twin.data = o.data.copy()
            bpy.context.collection.objects.link(twin)
            have = len(twin.data.polygons)
            if o.get("faces") and have > o["faces"]:
                m = twin.modifiers.new("fewer", "DECIMATE")
                m.ratio = o["faces"] / have
                bpy.context.view_layer.objects.active = twin
                bpy.ops.object.select_all(action="DESELECT")
                twin.select_set(True)
                bpy.ops.object.modifier_apply(modifier="fewer")
            lean.append(twin)
        fine = t.whole()
        t.pieces = lean
        low = t.whole()
    else:
        fine = t.whole()
        clay.Thing.fine = False
        low = make().whole()
    clay.sharpen(fine, 38)
    clay.sharpen(low, 75)
    clay.unwrap(low, size)
    print(name, "fine", sum(len(p.vertices) - 2 for p in fine.data.polygons), "lean", sum(len(p.vertices) - 2 for p in low.data.polygons), round(time.time() - began), flush=True)
    paint = clay.bake(low, size, "paint", 6, fine)
    packed = clay.bake(low, size, "packed", 1, fine)
    relief = clay.bake(low, size, "normal", 6, fine)
    fine.hide_render = True
    if name not in PEOPLE:
        floor()
    if name == "yard":
        around(("yard",), SPOTS["yard"])
    ao = clay.bake(low, size, "ao", 24)
    print("baked", round(time.time() - began), flush=True)
    from scipy.ndimage import distance_transform_edt, gaussian_filter

    mask = paint[..., 3] > 0.5
    colour = np.clip(seen(paint[..., :3]), 0, 1).astype(np.float32)
    worn = strokes(colour, mask, 7, size / 2048 * (0.8 if name in PEOPLE else 1.0)) if name != "smith_head" else colour * 0.55 + 0.45 * strokes(colour, mask, 7, 0.45)
    shade = np.clip(gaussian_filter(ao[..., 0], 1.0), 0, 1)
    save = lambda a, n, **k: Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, n), **k)
    # Between the pieces lies what is nearest, so that nothing dark creeps in from afar.
    near = distance_transform_edt(~mask, return_distances=False, return_indices=True)
    worn, shade, packed, relief = (a[near[0], near[1]] for a in (worn, shade, packed, relief))
    save(worn, f"{name}-paint.webp", quality=88, method=6)
    save(np.stack([relief[..., 0], relief[..., 1], shade], -1), f"{name}-relief.jpg", quality=86, subsampling=0)
    save(packed[::2, ::2, :3], f"{name}-stuff.webp", quality=85, method=6)
    rows, faces = clay.corners(low)
    write_mesh(os.path.join(folder, f"{name}.mesh"), rows, faces)
    print(name, "corners", len(rows), "done", round(time.time() - began), flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    began = time.time()
    if args[0] == "--look":
        look(args[1], args[2], *(float(x) for x in args[3:5]), **({"zoom": float(args[5])} if len(args) > 5 else {}), **({"aim": [float(x) for x in args[6:9]]} if len(args) > 8 else {}))
    else:
        for name in args[1:]:
            if name.endswith("shade"):
                shade(args[0], name[:-6] or None)
            else:
                finish(name, args[0])
    print("took", round(time.time() - began))
