"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] (Blender 5.x), after python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the colour plate, 1280 x 628),
anchors.json (where every live control sits on the screen) and tog_hold_0/1.png (the HOLD toggle's two positions).
All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Junkz 0.2.0 and Howlz 0.2.0 (handbook references/pedal-3d-process.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.18, 0.19, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


RED = srgb((34, 98, 104))          # the enamel: the print's ground, exactly
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.30)
black = material("Gloss black phenolic", (0.010, 0.010, 0.011), 0.0, 0.20, 0.5)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
floor = material("Studio floor", (0.016, 0.016, 0.018), 0.0, 0.55)
orange_cap = material("Orange cap", srgb((240, 114, 42)), 0.0, 0.22, 0.6)
lens = material("Lamp lens", (0.02, 0.02, 0.022), 0.0, 0.08, 0.9)

# the enamel: the painted face on the top, plain red everywhere else, one clear coat over both
enamel = material("Teal enamel", RED, 0.0, 0.34, 0.85)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*RED, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def knob(name, x, y, z0, R, h, lobes=10, seg=200, cap=None):
    """The tall scalloped knob: a smooth skirt, fluted sides, a softly domed top."""
    rings = [(0.00, 0.900, 0.0), (0.03, 0.935, 0.0), (0.20, 0.935, 0.0), (0.25, 0.900, 0.0), (0.29, 0.975, 0.6), (0.36, 1.000, 1.0),
             (0.80, 0.985, 1.0), (0.92, 0.960, 1.0), (0.97, 0.915, 0.9), (0.995, 0.840, 0.6), (1.012, 0.700, 0.25), (1.024, 0.450, 0.0),
             (1.030, 0.200, 0.0)]
    bm = bmesh.new()
    loops = []
    for zf, rf, fl in rings:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            flute = 1.0 - 0.105 * fl * (0.5 - 0.5 * math.cos(lobes * a)) ** 0.8
            r = R * rf * flute
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf * h)))
        loops.append(loop)
    for k_, (la, lb) in enumerate(zip(loops, loops[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((la[i], la[j], lb[j], lb[i]))
            f.material_index = 1 if (cap and k_ >= 10) else 0
    top = bm.verts.new((0, 0, 1.032 * h))
    for i in range(seg):
        f = bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
        f.material_index = 1 if cap else 0
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(black)
    if cap:
        me.materials.append(cap)
    return o


H = G.PED_H
box("Studio floor", (0, 0, -0.05), (300, 300, 0.1), floor, 0)
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0.115, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

anchors = {}
KR = G.KNOB_R * G.UNIT
KH = 0.46
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, H + 0.012), KR * 0.80, 0.024, nickel, bevel=0.004, n=6)
    knob("Knob " + name, x, y, H + 0.03, KR, KH, cap=orange_cap if name in G.HAND else None)
    top = H + 0.03 + 1.032 * KH
    anchors[name] = dict(c=(x, y, top), ex=(x + KR, y, top), ey=(x, y + KR, top), ez=(x, y, top - KR))

# footswitches: washer, hex nut, threaded bushing, the plunger
FSX = {}
for name, (u, v) in G.FS.items():
    fx, fy = G.model_xy(u, v)
    FSX[name] = (fx, fy)
    cyl("Switch washer", (fx, fy, H + 0.010), 0.34, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.058), 0.315, 0.076, chrome, bevel=0.013, n=6)
    o.rotation_euler = (0, 0, math.radians(21))
    cyl("Switch bushing", (fx, fy, H + 0.14), 0.235, 0.11, chrome, bevel=0.012)
    cyl("Switch plunger", (fx, fy, H + 0.27), 0.190, 0.20, chrome, bevel=0.040)

# the HOLD toggle's washer, nut and bushing (its bat is rendered per position below)
tx, ty = G.model_xy(*G.TOGGLE)
cyl("Toggle washer", (tx, ty, H + 0.006), 0.135, 0.012, nickel, bevel=0.003)
cyl("Toggle nut", (tx, ty, H + 0.030), 0.118, 0.040, chrome, bevel=0.008, n=6)
cyl("Toggle bushing", (tx, ty, H + 0.078), 0.074, 0.060, chrome, bevel=0.010)
cyl("Toggle well", (tx, ty, H + 0.109), 0.046, 0.006, rubber, bevel=0)

# the two lamps: dark glass lenses in a printed ring (the lit state is drawn by the skin)
LAMP = {}
for name, (u, v) in G.LEDS.items():
    lx, ly = G.model_xy(u, v)
    LAMP[name] = (lx, ly)
    cyl("Lamp bezel", (lx, ly, H + 0.012), (G.LED_R + 1.4) * G.UNIT, 0.024, chrome, bevel=0.007, n=48)
    cyl("Lamp lens", (lx, ly, H + 0.026), G.LED_R * G.UNIT, 0.030, lens, bevel=0.012, n=48)

# jacks on both sides
jx, jy = G.model_xy(0, G.JACK_V)
for side in (-1, 1):
    px = side * G.PED_W / 2
    rot = (0, math.pi / 2, 0)
    cyl("Jack washer", (px + side * 0.008, jy, 0.66), 0.255, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (px + side * 0.045, jy, 0.66), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (px + side * 0.105, jy, 0.66), 0.160, 0.075, nickel, rot, bevel=0.012)
    cyl("Jack bore", (px + side * 0.144, jy, 0.66), 0.105, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-6.5, 2.5, 10), 1500, (1.0, 0.95, 0.88), 7, 5)
area("Front fill", (1.5, -9, 6), 420, (1.0, 0.96, 0.92), 8, 3)
area("Right edge", (8, 1, 5), 520, (0.80, 0.88, 1.0), 4, 6)
area("Back strip", (0, 9, 6), 500, (1.0, 0.86, 0.70), 9, 1.2)

# camera: in front of and above the pedal, the pedal framed on the left of the screen
TILT = math.radians(17)
DIST = 23.4
target = Vector((0, -0.02, H * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.350
cam.data.shift_y = 0.0
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["leds"] = {}
for name, (lx, ly) in LAMP.items():
    layout["leds"][name] = dict(c=pixel((lx, ly, H + 0.04)), ex=pixel((lx + G.LED_R * G.UNIT, ly, H + 0.04)),
                                ey=pixel((lx, ly + G.LED_R * G.UNIT, H + 0.04)))
layout["footswitch"] = {}
for name, (fx, fy) in FSX.items():
    layout["footswitch"][name] = dict(c=pixel((fx, fy, H + 0.23)), top=pixel((fx, fy + 0.34, H + 0.37)), bottom=pixel((fx, fy - 0.35, H)),
                                      left=pixel((fx - 0.38, fy, H + 0.1)), right=pixel((fx + 0.38, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
PATCH = (58, 76)
c_ = pixel((tx, ty, H + 0.16))
gx, gy = round(c_[0]), round(c_[1])
layout["toggles"] = {"Hold": dict(c=c_, patch=[gx - PATCH[0] // 2, gy - PATCH[1] // 2, PATCH[0], PATCH[1]])}
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)


def bat(ang):
    """The toggle's bat, leaning toward the top of the pedal (ang > 0, KEEP) or toward the player (ang < 0, LIVE)."""
    pivot = Vector((tx, ty, H + 0.090))
    d = Vector((0, math.sin(ang), math.cos(ang)))
    rot = (-ang, 0, 0)
    a = cyl("Toggle bat", pivot + 0.14 * d, 0.032, 0.28, chrome, rot, 0.028, 48)
    b = cyl("Toggle bat root", pivot + 0.01 * d, 0.046, 0.05, chrome, rot, 0.018, 48)
    return a, b


if DRAFT:
    bat(0.42)
    scene.render.filepath = str(OUT / "pedal_draft_bats.png")
    bpy.ops.render.render(write_still=True)
else:
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    x0, y0, pw, ph = layout["toggles"]["Hold"]["patch"]
    scene.render.border_min_x = (x0 + 0.01) / SW
    scene.render.border_max_x = (x0 + pw + 0.01) / SW
    scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
    scene.render.border_max_y = (SH - y0 + 0.01) / SH
    for pos, ang in enumerate((-0.42, 0.42)):
        objs = bat(ang)
        scene.render.filepath = str(OUT / ("tog_hold_%d.png" % pos))
        bpy.ops.render.render(write_still=True)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
