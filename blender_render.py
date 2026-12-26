# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Talkies renderer for Blender.

    Blender -b --factory-startup --python blender_render.py -- <job_dir> [--draft]

Reads <job_dir>/plan.json (made by server.build), builds the set and the cast,
and writes one JPEG per frame (f00000.jpg, ...) into <job_dir>. It prints
"FRAME n N" after each frame so talkies.py can show progress.

Everything is modelled in a Y-up frame (like the browser previewer) inside a
"World" empty that is turned +90 degrees about X, so it stands up in Blender.
"""
import json
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
JOB = args[0]
DRAFT = "--draft" in args
ONLY = next((list(map(int, a.split("=")[1].split(","))) for a in args if a.startswith("--frames=")), None)  # for testing
OPT = dict(a[2:].split("=", 1) for a in args if a.startswith("--") and "=" in a)
PLAN = json.load(open(os.path.join(JOB, "plan.json")))
FPS = PLAN["fps"]
TOON = PLAN.get("style") == "toon"
INK_COLOR, INK_WIDTH = "#15151a", float(OPT.get("ink", 0.014))  # outline color and thickness (m)
_sh = float(OPT.get("shade", 1.0))  # brightness of the shadow side: 1 = none, flat color (try 0.58 for two tones)
TOON_SHADOW = (_sh, _sh, min(1.0, _sh + 0.08))
TOON_THRESHOLD = float(OPT.get("cut", 0.55))  # light level where shadow turns to lit

# ------------------------------------------------------------------ helpers
def clamp(x, a, b): return max(a, min(b, x))
def smooth(x): x = clamp(x, 0, 1); return x * x * (3 - 2 * x)
def lerp(a, b, k): return a + (b - a) * k
def v3(x, y, z): return Vector((x, y, z))


def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h, f=1.0):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(srgb_to_lin(int(h[i:i + 2], 16) / 255) * f for i in (0, 2, 4))


_mats = {}
def mat(color, rough=0.75, emit=None, emit_strength=0.0, f=1.0):
    key = (color, rough, emit, emit_strength, f)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(f"m{len(_mats)}")
    m.use_nodes = True
    if TOON:
        toon_nodes(m, hex_lin(color, f), hex_lin(emit) if emit else None, emit_strength)
    else:
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (*hex_lin(color, f), 1)
        b.inputs["Roughness"].default_value = rough
        if emit:
            b.inputs["Emission Color"].default_value = (*hex_lin(emit), 1)
            b.inputs["Emission Strength"].default_value = emit_strength
    _mats[key] = m
    return m


def toon_nodes(m, base, emit, emit_strength):
    """Cartoon shading: the object's flat color, darkened to TOON_SHADOW where light doesn't reach
    (by default TOON_SHADOW is white, so every surface is one flat color)."""
    nt = m.node_tree
    nt.nodes.clear()
    n = nt.nodes.new
    diff = n("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = n("ShaderNodeShaderToRGB")
    bw = n("ShaderNodeRGBToBW")
    ramp = n("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (*TOON_SHADOW, 1)
    e[1].position, e[1].color = TOON_THRESHOLD, (1, 1, 1, 1)
    mix = n("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[7].default_value = (*base, 1)  # B
    em = n("ShaderNodeEmission")
    out = n("ShaderNodeOutputMaterial")
    L = nt.links.new
    L(diff.outputs[0], to_rgb.inputs[0])
    L(to_rgb.outputs["Color"], bw.inputs[0])
    L(bw.outputs[0], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], mix.inputs[6])  # A
    if emit:
        glow = n("ShaderNodeMix")
        glow.data_type, glow.blend_type = "RGBA", "ADD"
        glow.inputs["Factor"].default_value = min(1.0, emit_strength * 0.3)
        glow.inputs[7].default_value = (*emit, 1)
        L(mix.outputs[2], glow.inputs[6])
        L(glow.outputs[2], em.inputs["Color"])
    else:
        L(mix.outputs[2], em.inputs["Color"])
    L(em.outputs[0], out.inputs["Surface"])


_ink = []
def ink_mat():
    """Black material for outline shells; only their inside faces show."""
    if not _ink:
        m = bpy.data.materials.new("ink")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*hex_lin(INK_COLOR), 1)
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        m.use_backface_culling = True
        # The shell must not cast shadows onto the object inside it.
        for attr in ("use_backface_culling_shadow", "use_transparent_shadow"):
            if hasattr(m, attr):
                setattr(m, attr, True)
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        lp = nt.nodes.new("ShaderNodeLightPath")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs[0])
        nt.links.new(em.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        _ink.append(m)
    return _ink[0]


def basic(color, strength=1.0):
    """Unlit flat color (like a window full of sky)."""
    m = bpy.data.materials.new("basic")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*hex_lin(color), 1)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


# ---- mesh generators, all in Y-up coordinates like Three.js
def _mesh(verts, faces, smooth_faces=True, merge=True, flat=None):
    me = bpy.data.meshes.new("g")
    me.from_pydata(verts, [], faces)
    if merge:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bm.to_mesh(me); bm.free()
    me.update()
    for i, p in enumerate(me.polygons):
        p.use_smooth = smooth_faces if flat is None else (i not in flat)
    return me


def sphere(r, ws=24, hs=16, phi0=0.0, phil=2 * math.pi, th0=0.0, thl=math.pi):
    verts, faces = [], []
    for j in range(hs + 1):
        th = th0 + thl * j / hs
        for i in range(ws + 1):
            ph = phi0 + phil * i / ws
            verts.append((-r * math.cos(ph) * math.sin(th), r * math.cos(th), r * math.sin(ph) * math.sin(th)))
    for j in range(hs):
        for i in range(ws):
            a = j * (ws + 1) + i
            faces.append((a, a + ws + 1, a + ws + 2, a + 1))
    return _mesh(verts, faces)


def capsule(r, length, ws=20, hs=12):
    verts, faces = [], []
    rows = [(math.pi * j / hs, length / 2) for j in range(hs // 2 + 1)] + \
           [(math.pi * j / hs, -length / 2) for j in range(hs // 2, hs + 1)]
    for th, dy in rows:
        for i in range(ws + 1):
            ph = 2 * math.pi * i / ws
            verts.append((-r * math.cos(ph) * math.sin(th), r * math.cos(th) + dy, r * math.sin(ph) * math.sin(th)))
    for j in range(len(rows) - 1):
        for i in range(ws):
            a = j * (ws + 1) + i
            faces.append((a, a + ws + 1, a + ws + 2, a + 1))
    return _mesh(verts, faces)


def cylinder(rt, rb, h, n=24, open_ended=False, th0=0.0, thl=2 * math.pi):
    verts, faces, flat = [], [], set()
    full = abs(thl - 2 * math.pi) < 1e-6
    cnt = n if full else n + 1
    for y, r in ((h / 2, rt), (-h / 2, rb)):
        for i in range(cnt):
            t = th0 + thl * i / n
            verts.append((r * math.sin(t), y, r * math.cos(t)))
    for i in range(n):
        a, b = i, (i + 1) % cnt
        faces.append((a, b, cnt + b, cnt + a))
    if not open_ended:
        for y, r, flip in ((h / 2, rt, False), (-h / 2, rb, True)):
            if r <= 0:
                continue
            base = len(verts)
            for i in range(cnt):
                t = th0 + thl * i / n
                verts.append((r * math.sin(t), y, r * math.cos(t)))
            if full:
                ring = list(range(base, base + cnt))
                flat.add(len(faces)); faces.append(tuple(ring if not flip else ring[::-1]))
            else:
                c = len(verts); verts.append((0, y, 0))
                for i in range(n):
                    f = (c, base + i, base + i + 1)
                    flat.add(len(faces)); faces.append(f if not flip else f[::-1])
    return _mesh(verts, faces, merge=False, flat=flat)


def box(w, h, d):
    x, y, z = w / 2, h / 2, d / 2
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]
    return _mesh(verts, faces, smooth_faces=False, merge=False)


def plane(w, h):
    x, y = w / 2, h / 2
    return _mesh([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [(0, 1, 2, 3)], smooth_faces=False, merge=False)


def circle(r, n=48):
    verts = [(0, 0, 0)] + [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 0) for i in range(n)]
    return _mesh(verts, [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)], smooth_faces=False, merge=False)


def ring(ri, ro, n=48):
    verts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        verts += [(ri * math.cos(a), ri * math.sin(a), 0), (ro * math.cos(a), ro * math.sin(a), 0)]
    faces = [(2 * i, 2 * i + 1, 2 * ((i + 1) % n) + 1, 2 * ((i + 1) % n)) for i in range(n)]
    return _mesh(verts, faces, smooth_faces=False, merge=False)


def icosahedron(r):
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    k = r / math.sqrt(1 + t * t)
    v = [(a * k, b * k, c * k) for a, b, c in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    return _mesh(v, f, smooth_faces=False, merge=False)


COL = bpy.context.scene.collection


def grp(parent, pos=(0, 0, 0), rot=(0, 0, 0), name="g"):
    e = bpy.data.objects.new(name, None)
    COL.objects.link(e)
    e.parent = parent
    e.rotation_mode = "ZYX"  # same as Three.js "XYZ"
    e.location = pos
    e.rotation_euler = rot
    return e


def add(parent, me, material, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), shadow=True, outline=None):
    """Add a mesh. In toon style, solid things (those that cast shadows, unless `outline` says
    otherwise) get an ink outline; `outline` can also be a number: the outline thickness."""
    o = bpy.data.objects.new("m", me)
    COL.objects.link(o)
    me.materials.append(material)
    o.parent = parent
    o.rotation_mode = "ZYX"
    o.location, o.rotation_euler, o.scale = pos, rot, scale
    o.visible_shadow = shadow
    width = INK_WIDTH if outline is None or outline is True else outline
    if TOON and width and (outline if outline is not None else shadow):
        me.materials.append(ink_mat())
        mod = o.modifiers.new("ink", "SOLIDIFY")
        mod.thickness = width
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.material_offset = 1
    return o


# ------------------------------------------------------------------ scene setup
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
scene = bpy.context.scene
WORLD = grp(None, rot=(math.pi / 2, 0, 0), name="World")  # Y-up -> Z-up


def to_blender(p):  # Y-up point -> Blender world point
    return Vector((p.x, -p.z, p.y))


def sun_light(name, pos, strength, color, angle_deg, shadow=True):
    d = bpy.data.lights.new(name, "SUN")
    d.energy = strength
    d.color = hex_lin(color)
    d.angle = math.radians(0.3 if TOON else angle_deg)  # hard-edged shadows for cartoons
    d.use_shadow = shadow and not TOON  # the toon style has no cast shadows
    o = bpy.data.objects.new(name, d)
    COL.objects.link(o)
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = (-to_blender(v3(*pos))).normalized().to_track_quat("-Z", "Y")
    return o


def world_color(color, strength):
    w = bpy.data.worlds.new("w")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get("Background")  # the light the sky gives the scene
    bg.inputs["Color"].default_value = (*hex_lin(color), 1)
    bg.inputs["Strength"].default_value = strength
    seen = nt.nodes.new("ShaderNodeBackground")  # what the camera sees: the color at full brightness
    seen.inputs["Color"].default_value = (*hex_lin(color), 1)
    seen.inputs["Strength"].default_value = 1.0
    path, mix = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs["Background"], mix.inputs[1])
    nt.links.new(seen.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], nt.nodes.get("World Output").inputs["Surface"])


def build_set(name):
    g = WORLD
    sun_light("sun", (-4, 8, 6), float(OPT.get("sun", 4.5)), "#f2f6ff" if name == "lab" else "#fff2e0", 4)
    sun_light("fill", (5, 3, 6), 0.9, "#dfe8ff", 10, shadow=False)
    if name == "park":
        world_color("#9fd3f5", float(OPT.get("amb", 0.5)))
        add(g, circle(80, 64), mat("#7cb862"), rot=(-math.pi / 2, 0, 0), shadow=False)
        add(g, plane(2.2, 40), mat("#d8c9a3"), pos=(0, 0.005, -10), rot=(-math.pi / 2, 0, 0), shadow=False)
        trunk, leaf, leaf2 = mat("#7a5534"), mat("#4f9a45"), mat("#3f8a3a")
        for i, (x, z, s) in enumerate([(-5, -5, 1.2), (-2.8, -9, 1.0), (3.6, -6, 1.3), (6.5, -3, 1.0), (-7.5, -1.5, 0.9),
                                       (1.5, -13, 1.4), (8, -10, 1.2), (-9, -9, 1.3)]):
            t = grp(g, (x, 0, z), (0, i, 0)); t.scale = (s, s, s)
            add(t, cylinder(0.15, 0.22, 2.2, 10), trunk, (0, 1.1, 0))
            add(t, icosahedron(1.2), leaf if i % 2 else leaf2, (0, 2.8, 0))
            add(t, icosahedron(0.9), leaf2 if i % 2 else leaf, (0.5, 3.4, 0.2))
        wood, iron = mat("#a0683a"), mat("#333333")
        b = grp(g, (-3.6, 0, -2.2), (0, 0.3, 0))
        add(b, box(2, 0.08, 0.5), wood, (0, 0.48, 0))
        add(b, box(2, 0.4, 0.06), wood, (0, 0.8, -0.24))
        for x in (-0.9, 0.9):
            add(b, box(0.06, 0.48, 0.5), iron, (x, 0.24, 0))
        cloud = mat("#ffffff", rough=1)
        for x, y, z in [(-12, 12, -40), (10, 14, -45), (25, 11, -50)]:
            c = grp(g, (x, y, z))
            for a, bb, d, r in [(0, 0, 0, 3), (2.8, -0.5, 0, 2.2), (-2.8, -0.6, 0, 2.2)]:
                add(c, sphere(r, 20, 12), cloud, (a, bb, d), shadow=False)
    elif name == "beach":
        world_color("#a8dcf7", float(OPT.get("amb", 0.5)))                                   # sky
        add(g, circle(80, 64), mat("#e8d3a0"), rot=(-math.pi / 2, 0, 0), shadow=False)          # sand
        add(g, plane(200, 30), mat("#3f8fc4", rough=0.3), (0, 0.01, -25), (-math.pi / 2, 0, 0), shadow=False)  # sea
        umbrella = grp(g, (-3.5, 0, -1.8))
        add(umbrella, cylinder(0.03, 0.03, 2.2, 10), mat("#dddddd"), (0, 1.1, 0))
        add(umbrella, cylinder(0, 1.2, 0.4, 16), mat("#e0533f"), (0, 2.2, 0))
        add(g, plane(0.9, 1.8), mat("#3f9fd8", rough=0.95), (-3.1, 0.006, -1.2), (-math.pi / 2, 0, 0.4), shadow=False)  # towel
        add(g, sphere(0.2, 20, 14), mat("#f0c93c", rough=0.4), (3.4, 0.2, -1.5))           # ball
    elif name == "lab":
        build_lab(g)
    else:
        world_color("#d8d0c4", float(OPT.get("amb", 0.4)))
        add(g, plane(20, 14), mat("#b98a5e", rough=0.55), (0, 0, 2), (-math.pi / 2, 0, 0), shadow=False)
        line_m = mat("#9c7048")
        x = -10.0
        while x <= 10:
            add(g, plane(0.012, 14), line_m, (x, 0.002, 2), (-math.pi / 2, 0, 0), shadow=False)
            x += 0.6
        add(g, plane(20, 7), mat("#e9dcc4"), (0, 3.5, -2.6), shadow=False)
        side_walls(g, mat("#e9dcc4"), mat("#f5f0e6"))
        add(g, box(20, 0.18, 0.05), mat("#f5f0e6"), (0, 0.09, -2.57))
        win = grp(g, (2.6, 2.3, -2.58))
        add(win, plane(2.2, 1.6), basic("#bfe4ff", 1.0), shadow=False)
        frame_m = mat("#ffffff")
        for x, y, w, h in [(0, 0.82, 2.4, 0.08), (0, -0.82, 2.4, 0.08), (0, 0, 0.06, 1.6), (0, 0, 2.2, 0.05)]:
            add(win, box(w, h, 0.06), frame_m, (x, y, 0.03))
        for x in (-1.17, 1.17):
            add(win, box(0.08, 1.72, 0.06), frame_m, (x, 0, 0.03))
        pic = grp(g, (-2.2, 2.4, -2.56))
        add(pic, box(1.1, 0.8, 0.04), mat("#5a3d2b"))
        add(pic, plane(0.95, 0.65), mat("#6aa7c9"), (0, 0, 0.025), shadow=False)
        add(pic, circle(0.12, 24), mat("#ffd34d"), (0.25, 0.15, 0.03), shadow=False)
        add(pic, plane(0.95, 0.25), mat("#5b9b52"), (0, -0.2, 0.03), shadow=False)
        pl = grp(g, (-4.2, 0, -1.6))
        add(pl, cylinder(0.28, 0.2, 0.5, 20), mat("#c4673f"), (0, 0.25, 0))
        lf = mat("#4c9a4a")
        for x, y, z, r in [(0, 0.85, 0, 0.42), (0.25, 1.15, 0.05, 0.3), (-0.22, 1.1, -0.05, 0.32), (0, 1.4, 0, 0.25)]:
            add(pl, icosahedron(r), lf, (x, y, z))
        lamp = grp(g, (4.3, 0, -1.8))
        add(lamp, cylinder(0.25, 0.25, 0.04, 24), mat("#333333"), (0, 0.02, 0))
        add(lamp, cylinder(0.025, 0.025, 1.6, 10), mat("#333333"), (0, 0.8, 0))
        shade_m = mat("#fff3d6", emit="#ffcf80", emit_strength=1.5)
        shade_m.use_backface_culling = False
        add(lamp, cylinder(0.2, 0.35, 0.4, 24, open_ended=True), shade_m, (0, 1.7, 0))
        bulb = bpy.data.lights.new("bulb", "POINT"); bulb.energy = 40; bulb.color = hex_lin("#ffcf80")
        bulb.use_shadow = not TOON
        bo = bpy.data.objects.new("bulb", bulb); COL.objects.link(bo); bo.parent = lamp; bo.location = (0, 1.65, 0)
        add(g, circle(2.6, 64), mat("#7d4b6b", rough=0.95), (0, 0.004, 0.2), (-math.pi / 2, 0, 0), (1.4, 1, 1), shadow=False)
        add(g, ring(2.3, 2.45, 64), mat("#d8b56a", rough=0.95), (0, 0.006, 0.2), (-math.pi / 2, 0, 0), (1.4, 1, 1), shadow=False)



def side_walls(g, wall_m, base_m, stripe_m=None):
    """Left and right walls, so cameras looking across the room don't see past the set."""
    for sx in (-1, 1):
        x = sx * 7.0
        add(g, plane(11.2, 7), wall_m, (x, 3.5, 3.0), (0, -sx * math.pi / 2, 0), shadow=False)
        add(g, box(0.05, 0.18, 11.2), base_m, (x - sx * 0.025, 0.09, 3.0))
        if stripe_m:
            add(g, box(0.02, 0.1, 11.2), stripe_m, (x - sx * 0.01, 1.05, 3.0))

# ---- computer lab (kept in step with buildLab() in web/movie.js)
_seed = [12345]
def rnd():
    """Repeatable random numbers (same sequence as the browser version)."""
    _seed[0] = _seed[0] * 16807 % 2147483647
    return _seed[0] / 2147483647


def outline(parent, cx, cy, w, h, m, t=0.02, z=0.022):
    add(parent, plane(w, t), m, (cx, cy + h / 2, z), shadow=False)
    add(parent, plane(w, t), m, (cx, cy - h / 2, z), shadow=False)
    add(parent, plane(t, h), m, (cx - w / 2, cy, z), shadow=False)
    add(parent, plane(t, h), m, (cx + w / 2, cy, z), shadow=False)


def build_lab(g):
    _seed[0] = 12345
    world_color("#dfe6ee", float(OPT.get("amb", 0.45)))
    pi = math.pi
    # tiled floor
    add(g, plane(20, 14), mat("#bcc2ca", rough=0.45), (0, 0, 2), (-pi / 2, 0, 0), shadow=False)
    grout = mat("#aeb3ba")
    for i in range(-16, 17):
        add(g, plane(0.015, 14), grout, (i * 0.6, 0.002, 2), (-pi / 2, 0, 0), shadow=False)
    for j in range(20):
        add(g, plane(20, 0.015), grout, (0, 0.002, -2.6 + j * 0.6), (-pi / 2, 0, 0), shadow=False)
    # wall, stripe, baseboard
    add(g, plane(20, 7), mat("#dde4ec"), (0, 3.5, -2.6), shadow=False)
    add(g, box(20, 0.1, 0.02), mat("#4f78a8"), (0, 1.05, -2.59))
    add(g, box(20, 0.18, 0.05), mat("#9aa3ad"), (0, 0.09, -2.57))
    side_walls(g, mat("#dde4ec"), mat("#9aa3ad"), mat("#4f78a8"))
    # desks with computers, and chairs
    top_m, leg_m, dark = mat("#e9e4da", rough=0.4), mat("#5b6068", rough=0.5), mat("#1d2127", rough=0.4)
    key_m, tower_m, chair_m = mat("#d4d7dc"), mat("#23272e", rough=0.5), mat("#2f4a73")
    screen_m = basic("#0d1117", 1.0)
    code_cols = ["#7ee787", "#79c0ff", "#e6edf3", "#ffa657", "#d2a8ff"]
    code_m = {c: basic(c, 1.3) for c in code_cols}
    for dx in (-3.6, 0.0, 3.6):
        desk = grp(g, (dx, 0, -2.0))
        add(desk, box(3.0, 0.05, 0.75), top_m, (0, 0.75, 0))
        for sx in (-1.42, 1.42):
            add(desk, box(0.05, 0.73, 0.7), leg_m, (sx, 0.365, 0))
        add(desk, box(2.9, 0.45, 0.02), leg_m, (0, 0.5, -0.33))
        add(desk, box(0.2, 0.44, 0.45), tower_m, (1.15, 0.22, 0.05))
        for mx in (-0.7, 0.7):
            mon = grp(desk, (mx, 0.775, -0.12))
            add(mon, box(0.22, 0.015, 0.16), dark, (0, 0.008, 0))
            add(mon, box(0.04, 0.22, 0.04), dark, (0, 0.12, -0.03))
            add(mon, box(0.66, 0.42, 0.035), dark, (0, 0.43, 0))
            add(mon, plane(0.6, 0.36), screen_m, (0, 0.43, 0.0185), shadow=False)
            for k in range(7):
                w = 0.08 + rnd() * 0.32
                indent = int(rnd() * 3) * 0.04
                col = code_cols[int(rnd() * len(code_cols))]
                add(mon, plane(w, 0.018), code_m[col], (-0.27 + indent + w / 2, 0.58 - k * 0.045, 0.0195), shadow=False)
            add(desk, box(0.44, 0.02, 0.15), key_m, (mx, 0.785, 0.15))
            add(desk, box(0.06, 0.02, 0.1), key_m, (mx + 0.32, 0.785, 0.15))
            ch = grp(g, (dx + mx, 0, -1.3), (0, (rnd() - 0.5) * 0.8, 0))
            add(ch, cylinder(0.28, 0.28, 0.03, 5), dark, (0, 0.06, 0))
            add(ch, cylinder(0.025, 0.025, 0.4, 10), leg_m, (0, 0.27, 0))
            add(ch, box(0.46, 0.07, 0.44), chair_m, (0, 0.5, 0))
            add(ch, box(0.04, 0.3, 0.03), dark, (0, 0.62, 0.2))
            add(ch, box(0.44, 0.5, 0.06), chair_m, (0, 0.85, 0.22), (-0.1, 0, 0))
    # whiteboard with a little diagram
    wb = grp(g, (0, 2.3, -2.57))
    add(wb, box(2.7, 1.2, 0.04), mat("#b8bec6", rough=0.35))
    add(wb, plane(2.6, 1.1), mat("#fbfbf8", rough=0.25), (0, 0, 0.021), shadow=False)
    blue, black, red = basic("#2f6fd6", 0.9), basic("#2a2a2a", 0.9), basic("#d64545", 0.9)
    for bx in (-0.8, 0.0, 0.8):
        outline(wb, bx, 0.18, 0.45, 0.25, blue)
    for ax in (-0.4, 0.4):
        add(wb, plane(0.3, 0.015), black, (ax, 0.18, 0.022), shadow=False)
    for k in range(3):
        w = 0.4 + rnd() * 0.8
        add(wb, plane(w, 0.02), red if k == 0 else black, (-1.1 + w / 2, -0.18 - k * 0.11, 0.022), shadow=False)
    add(wb, box(1.0, 0.04, 0.08), mat("#9aa3ad"), (0, -0.6, 0.04))
    # wall clock
    clk = grp(g, (-2.7, 2.6, -2.58))
    add(clk, circle(0.25, 40), mat("#ffffff", rough=0.3), (0, 0, 0.01), shadow=False)
    add(clk, ring(0.24, 0.28, 40), mat("#2a2d33"), (0, 0, 0.012), shadow=False)
    for ang, ln in ((0.0, 0.17), (-2.1, 0.12)):
        hand = grp(clk, (0, 0, 0.015), (0, 0, ang))
        add(hand, plane(0.02, ln), mat("#2a2d33"), (0, ln / 2, 0), shadow=False)
    # poster
    pst = grp(g, (2.9, 2.45, -2.58))
    add(pst, plane(0.8, 1.05), mat("#1f3b57"), (0, 0, 0.005), shadow=False)
    add(pst, circle(0.3, 3), mat("#e8eef5"), (0, -0.05, 0.01), (0, 0, pi / 2), shadow=False)
    add(pst, circle(0.08, 24), mat("#ffb347"), (0.22, 0.3, 0.01), shadow=False)
    add(pst, plane(0.6, 0.06), mat("#ffffff"), (0, -0.38, 0.01), shadow=False)
    # server rack with status lights
    rk = grp(g, (5.0, 0, -2.0))
    add(rk, box(0.7, 2.0, 0.75), mat("#1b1e23", rough=0.4), (0, 1.0, 0))
    unit_m = mat("#2b3038", rough=0.4)
    led = {c: basic(c, 2.0) for c in ("#3ddc84", "#ffb000")}
    for k in range(8):
        y = 0.3 + k * 0.2
        add(rk, plane(0.6, 0.15), unit_m, (0, y, 0.38), shadow=False)
        for q in range(3):
            c = "#3ddc84" if rnd() < 0.75 else "#ffb000"
            add(rk, plane(0.025, 0.025), led[c], (-0.25 + q * 0.05, y, 0.381), shadow=False)


# ------------------------------------------------------------------ characters
class Char:
    pass


# The cast stands on an arc, everyone facing its center: (radius in meters, each one's angle in degrees).
ARCS = {1: (0, [0]), 2: (1.12, [-70, 70]), 3: (1.6, [-70, 0, 70]), 4: (2.3, [-52.5, -17.5, 17.5, 52.5])}


def places(n):
    """(x, z, turn) for each of n characters, left to right. The arc is centered on z = 0, front to back."""
    radius, angles = ARCS[n]
    cs = [math.cos(math.radians(a)) for a in angles]
    zc = radius * (max(cs) + min(cs)) / 2
    return [(radius * math.sin(math.radians(a)), zc - radius * k, -math.radians(a)) for a, k in zip(angles, cs)]


def make_character(c, place, index):
    ch = Char()
    ch.c, ch.index = c, index
    x, z, ch.roty = place
    ch.pos = v3(x, 0, z)
    ch.root = grp(WORLD, (x, 0, z), (0, ch.roty, 0), name=c["name"])
    body, skin, dark = mat(c["color"], 0.6), mat(c["skin"], 0.55), mat("#2c2f38")
    female, robes = c.get("sex") == "f", c.get("outfit") == "robes"
    ch.torso = t = grp(ch.root)
    for s in (-1, 1):
        if not robes:
            add(t, capsule(0.095, 0.5, 14, 10), dark, (s * 0.13, 0.36, 0))
        add(t, box(0.17, 0.09, 0.3), mat("#1b1b1f"), (s * 0.13, 0.045, 0.05))
    add(t, capsule(0.3, 0.42, 28, 16), body, (0, 1.0, 0), scale=(0.9 if female else 1, 1, 0.78))
    if robes:  # a long plain robe, flaring a little toward the hem
        add(t, cylinder(0.27, 0.37, 0.92, 32), body, (0, 0.52, 0), scale=(0.9 if female else 1, 1, 0.84))
    add(t, cylinder(0.07, 0.08, 0.14, 14), skin, (0, 1.42, 0))
    ch.arms = {}
    for k, s in (("r", -1), ("l", 1)):
        sh = grp(t, (s * (0.34 if female else 0.37), 1.26, 0))
        add(sh, sphere(0.1, 16, 10), body)
        add(sh, capsule(0.075, 0.2, 14, 10), body, (0, -0.15, 0))
        el = grp(sh, (0, -0.3, 0))
        add(el, capsule(0.065, 0.18, 14, 10), body, (0, -0.13, 0))
        add(el, sphere(0.085, 16, 10), skin, (0, -0.3, 0))
        if k == "r":  # a thumb that only shows during (thumbsup)
            ch.thumb = add(el, capsule(0.032, 0.07, 12, 8), skin, (0, -0.3, 0.09), (math.pi / 2, 0, 0), (0.001,) * 3)
        ch.arms[k] = (sh, el, s)
    ch.head = h = grp(t, (0, 1.46, 0))
    h.rotation_mode = "ZXY"  # Three.js "YXZ"
    add(h, sphere(0.27, 32, 20), skin, (0, 0.24, 0), scale=(1, 1.08, 0.95))
    add(h, sphere(0.045, 12, 8), mat(c["skin"], 0.55, f=0.8), (0, 0.22, 0.26))
    for s in (-1, 1):
        add(h, sphere(0.055, 12, 8), skin, (s * 0.27, 0.23, 0), scale=(0.5, 1, 0.8))
    white, black = mat("#ffffff", 0.25), mat("#111111", 0.15)
    ch.eyes, ch.pupils, ch.brows = [], [], []
    for s in (-1, 1):
        e = grp(h, (s * 0.095, 0.31, 0.225))
        add(e, sphere(0.058, 18, 12), white, shadow=False, outline=0.006)
        ch.pupils.append(add(e, sphere(0.03, 12, 8), black, (0, 0, 0.042), shadow=False))
        ch.eyes.append(e)
        ch.brows.append(add(h, box(0.09, 0.018, 0.02), dark, (s * 0.095, 0.395, 0.245), shadow=False))
    ch.mouth = add(h, sphere(0.065, 20, 12), mat("#4a1c1c", 0.4), (0, 0.12, 0.235), scale=(1, 0.12, 0.35), shadow=False)
    if c.get("hair", "none") != "none":
        hair = mat(c["hair"], 0.8)
        add(h, sphere(0.285, 28, 12, th0=0, thl=math.pi / 3), hair, (0, 0.27, -0.03), scale=(1, 1.05, 0.98))
        if female:  # chin-length bob, open at the face
            add(h, sphere(0.3, 32, 16, phi0=math.pi * 0.86, phil=math.pi * 1.28, thl=math.pi * 0.66), hair,
                (0, 0.25, -0.01), scale=(1.1, 1.12, 1.04))
        else:  # short: covers the back of the head down to the ears
            add(h, sphere(0.292, 28, 12, phi0=math.pi * 0.95, phil=math.pi * 1.1, thl=math.pi * 0.53), hair,
                (0, 0.25, -0.02), scale=(1, 1.08, 0.98))
    hat = c.get("hat", "none")
    if hat == "cap":
        cm = mat(c["cap_color"], 0.7) if c.get("cap_color") else mat(c["color"], 0.7, f=0.5)  # else a shade of the outfit
        cap = grp(h, (0, 0.33, 0), (-CAP_TILT, 0, 0))  # tipped back, so the brim clears the eyebrows
        add(cap, sphere(0.29, 28, 12, thl=math.pi / 2), cm)
        add(cap, cylinder(0.2, 0.2, 0.02, 24, th0=-math.pi / 2, thl=math.pi), cm, (0, 0.01, 0.2), scale=(1, 1, 1.1))
    elif hat == "top":
        hm = mat("#1d1d22", 0.5)
        add(h, cylinder(0.34, 0.34, 0.03, 28), hm, (0, 0.48, 0))
        add(h, cylinder(0.2, 0.21, 0.34, 28), hm, (0, 0.66, 0))
        add(h, cylinder(0.212, 0.212, 0.06, 28), mat(c["color"]), (0, 0.53, 0))
    elif hat == "beanie":  # knit cap: a crown, a turned-up band and a pompom, in shades of the outfit color
        bm = mat(c["color"], 0.9, f=0.6)
        add(h, sphere(0.31, 28, 14, thl=math.pi * 0.36), bm, (0, 0.27, 0), scale=(1, 1.15, 1))  # crown, down to y = 0.42
        add(h, cylinder(0.285, 0.285, 0.07, 28, open_ended=True), bm, (0, 0.45, 0))             # band
        add(h, sphere(0.07, 16, 10), mat(c["color"], 0.95), (0, 0.66, 0))                         # pompom
    elif hat == "bow":  # hair bow in the outfit color
        bm, by = mat(c.get("bow_color") or c["color"], 0.5), 0.55 if c.get("hair") == "none" else 0.6  # sits on the hair, or the bare head
        add(h, cylinder(0, 0.08, 0.16, 14), bm, (0.1, by, -0.03), (0, 0, math.pi / 2))
        add(h, cylinder(0, 0.08, 0.16, 14), bm, (-0.1, by, -0.03), (0, 0, -math.pi / 2))
        add(h, sphere(0.045, 12, 8), bm, (0, by, -0.03))
    return ch


# ------------------------------------------------------------------ gestures
GESTURE_LEN = PLAN["gesture_len"]  # set in server.py
def forehead_z(x, y):
    """How far forward the head's surface is at (x, y): the head is a sphere of radius 0.27 at
    (0, 0.24, 0), scaled (1, 1.08, 0.95). Eyebrows sit on it instead of floating in front."""
    k = 1 - (x / 0.27) ** 2 - ((y - 0.24) / (0.27 * 1.08)) ** 2
    return 0.27 * 0.95 * math.sqrt(max(k, 0.0))


CAP_TILT = 0.42      # how far a baseball cap is tipped back (radians)
CAP_BROW_TOP = 0.425  # under a cap, eyebrows rise no higher than this, just below the brim
ACTIONS = PLAN.get("actions", [])  # {"who", "name", "start"}, in order of start


def gesture_pose(name, t):
    ln = GESTURE_LEN.get(name)
    if not ln or t < 0 or t > ln:
        return None
    env = smooth(t / 0.3) * smooth((ln - t) / 0.35)
    p = {}
    if name == "wave": p = dict(rShz=2.5, rShx=-0.3, rEl=-0.5, rElz=0.35 * math.sin(t * 13))
    elif name == "point": p = dict(rShx=-1.45, rShz=0.15, rEl=-0.1, torsoY=0.12, headX=-0.05)
    elif name == "shrug": p = dict(rShz=0.55, lShz=0.55, rEl=-1.3, lEl=-1.3, rShx=-0.2, lShx=-0.2, headZ=0.18, lift=0.04, browUp=1)
    elif name == "nod": p = dict(headX=0.22 * math.sin(t * 11) + 0.08)
    elif name == "shake": p = dict(headY=0.38 * math.sin(t * 11))
    elif name == "facepalm": p = dict(rShx=-1.75, rShz=-0.45, rEl=-2.15, headX=0.32, torsoX=0.08)
    elif name == "armsup": p = dict(rShz=2.7, lShz=2.7, rEl=-0.2, lEl=-0.2, headX=-0.2, lift=0.03, browUp=1)
    elif name == "think":  # right hand under the chin, left forearm folded across the waist
        p = dict(rShx=-1.13, rShz=-0.6, rEl=-1.19, rElz=-0.58, lShx=-0.73, lShz=-0.14, lEl=-0.16, lElz=-1.13,
                 headZ=-0.15, headX=-0.08)
    elif name == "thumbsup":  # forearm forward, thumb up, a little pump and a nod
        p = dict(rShx=-0.7 - 0.06 * math.sin(t * 8), rShz=0.15, rEl=-0.72, thumb=1.0,
                 headX=0.06 + 0.06 * math.sin(t * 8), browUp=1)
    elif name == "sad":  # head hangs low and shakes slowly, shoulders slump forward
        p = dict(headX=0.38, headY=0.24 * math.sin(t * 6.5), torsoX=0.07, rShx=0.08, lShx=0.08, away=1, eyesDown=1)
    elif name == "bow":  # bend forward at the waist, head down, then back up
        p = dict(torsoX=0.45, headX=0.25, rShx=0.2, lShx=0.2)
    elif name == "laugh":  # head back and bobbing, shoulders shaking, mouth open, eyes squeezed
        b = math.sin(t * 15)
        p = dict(headX=-0.2 + 0.07 * b, torsoX=-0.05 + 0.03 * b, lift=0.02 * (1 + b), rShz=0.2, lShz=0.2,
                 rEl=-0.7, lEl=-0.7, browUp=1, mouthOpen=0.6 + 0.3 * b, squint=1)
    p["weight"] = 1.0  # how far in the gesture is (0 to 1), once eased in and out below
    return {k: v * env for k, v in p.items()}


# ------------------------------------------------------------------ prepare
build_set(PLAN.get("set", "room"))
chars = PLAN["characters"]
cast = {c["name"]: make_character(c, place, i) for i, (c, place) in enumerate(zip(chars, places(len(chars))))}
names = [c["name"] for c in chars]
lines = [e for e in PLAN["timeline"] if e["type"] == "line"]


def fail(msg):
    print("ERROR " + msg, flush=True)
    sys.exit(1)


def other_of(who, idx):
    for j in range(idx, len(lines)):
        if lines[j]["who"] != who: return lines[j]["who"]
    for j in range(idx - 1, -1, -1):
        if lines[j]["who"] != who: return lines[j]["who"]
    return next((x for x in names if x != who), who)


shots = [{"start": 0, "shot": "WIDE", "target": ""}]
auto, auto_count, line_idx = False, 0, 0
for e in PLAN["timeline"]:
    if e["type"] == "camera":
        if e["shot"] == "AUTO":
            auto, auto_count = True, 0
            continue
        auto = False
        if e["target"] and e["target"] not in cast:
            fail(f'Camera shot names "{e["target"]}", who has no lines.')
        if e["shot"] in ("CLOSE", "OVER", "LOW") and not e["target"]:
            fail(f'[{e["shot"]}] needs a character name, e.g. [{e["shot"]} {names[0]}]')
        shots.append({"start": e["start"], "shot": e["shot"], "target": e["target"],
                      "other": e.get("other") or other_of(e["target"], line_idx)})
    elif e["type"] == "line":
        if auto:
            k = auto_count; auto_count += 1
            prev = lines[line_idx - 1]["who"] if line_idx > 0 else None
            if k == 0 or (k % 5 == 4 and len(names) > 1): s = {"shot": "TWO", "target": ""}
            elif prev and prev != e["who"] and k % 2 == 1:  # over whoever they're talking to
                s = {"shot": "OVER", "target": e["to"] if e.get("to") in cast else prev, "other": e["who"]}
            else: s = {"shot": "CLOSE", "target": e["who"]}
            shots.append({"start": e["start"], **s})
        else:
            cur = shots[-1]
            if cur["shot"] == "OVER" and e["who"] != cur["target"] and cur.get("other") != e["who"]:
                shots.append({**cur, "start": e["start"], "other": e["who"]})
        line_idx += 1
# A shot chosen before anything happens (a line, pause or group gesture) is the opening shot:
# it starts on the first frame instead of after the lead-in. With none, the movie opens WIDE.
first = next((e["start"] for e in PLAN["timeline"] if e["type"] != "camera"), None)
for sh in shots[1:]:
    if first is not None and sh["start"] <= first: sh["start"] = 0


def head_pos(ch): return ch.pos + v3(0, 1.72, 0)
def facing(ch): return v3(math.sin(ch.roty), 0, math.cos(ch.roty))


def off_line(p, a, b):
    """How far p is from the line between a and b, seen from above."""
    dx, dz = b.x - a.x, b.z - a.z
    u = clamp(((p.x - a.x) * dx + (p.z - a.z) * dz) / (dx * dx + dz * dz or 1), 0, 1)
    return math.hypot(p.x - a.x - u * dx, p.z - a.z - u * dz)


def shot_camera(s, t):
    allc = list(cast.values())
    mid = sum((c.pos for c in allc), v3(0, 0, 0)) / len(allc)
    xs = [c.pos.x for c in allc]
    width = max(xs) - min(xs)
    ch = cast.get(s["target"])
    shot, dof = s["shot"], False
    if shot == "TWO":
        pos, look, fov = v3(mid.x, 1.55, 2.6 + width * 0.9), v3(mid.x, 1.2, 0), 36
    elif shot == "CLOSE":
        h = head_pos(ch); d = (facing(ch) + v3(0, 0, 1.2)).normalized()
        pos, look, fov, dof = h + d * 2.0 + v3(0, 0.02, 0), h + v3(0, -0.12, 0), 30, True
    elif shot == "OVER":
        other = cast.get(s.get("other")) if s.get("other") != s["target"] else None
        other = other or next((c for c in allc if c is not ch), ch)
        a, b = head_pos(ch), head_pos(other)
        v = (b - a).normalized()
        side = v3(0, 1, 0).cross(v).normalized()
        if side.z < 0: side = -side
        # Camera well out to the side so the listener's head frames the edge without covering the speaker
        back, sidek, aim = float(OPT.get("ovb", 1.0)), float(OPT.get("ovs", 1.0)), float(OPT.get("ovt", 0.2))
        # If someone else stands in the way there, try further out, then close in.
        rest = [c for c in allc if c is not ch and c is not other]
        for bk, sk in ((back, sidek), (1.0, 1.5), (0.6, 0.6)):
            pos = a - v * bk + side * sk + v3(0, 0.1, 0)
            if all(off_line(c.pos, pos, b) >= 0.55 for c in rest): break
        look = (b + v3(0, -0.12, 0)).lerp(a + v3(0, -0.12, 0), aim)
        fov, dof = 34, True
    elif shot == "LOW":
        d = (facing(ch) + v3(0, 0, 0.6)).normalized()
        pos, look, fov = ch.pos + d * 2.8 + v3(0, 0.75, 0), head_pos(ch) + v3(0, -0.2, 0), 36
    elif shot == "HIGH":
        c = ch.pos if ch else mid
        pos, look, fov = v3(c.x * 0.8, 5.2, 5.2), v3(c.x, 0.9, 0), 36
    else:
        pos, look, fov = v3(mid.x, 1.75, 4.6 + width * 1.1), v3(mid.x, 1.05, 0), 38
    k = min(0.08, (t - s["start"]) * 0.008)
    pos = pos.lerp(look, k)
    return pos, look, fov, dof


def sample(arr, idx):
    if not arr: return 0.0
    i = math.floor(idx); f = idx - i
    a = arr[clamp(i, 0, len(arr) - 1)]; b = arr[clamp(i + 1, 0, len(arr) - 1)]
    return lerp(a, b, f)


cam_data = bpy.data.cameras.new("cam")
cam_data.lens_unit = "FOV"
cam_data.sensor_fit = "VERTICAL"
cam = bpy.data.objects.new("cam", cam_data)
COL.objects.link(cam)
cam.rotation_mode = "QUATERNION"
scene.camera = cam


def pose_at(t):
    cur_idx = -1
    for i, L in enumerate(lines):
        if L["start"] <= t: cur_idx = i
    cur = lines[cur_idx] if cur_idx >= 0 else None

    for ch in cast.values():
        name = ch.c["name"]
        speaking = bool(cur and cur["who"] == name and t < cur["end"])

        def look_target(idx):
            if idx < 0 or idx >= len(lines): return None
            L = lines[idx]
            if L["who"] != name: return L["who"]
            if L.get("to") in cast: return L["to"]  # from [LOOK], or an OVER shot
            for j in range(idx - 1, -1, -1):
                if lines[j]["who"] != name: return lines[j]["who"]
            for j in range(idx + 1, len(lines)):
                if lines[j]["who"] != name: return lines[j]["who"]
            return None

        def yaw_to(who):
            if not who or who not in cast: return 0.0
            d = cast[who].pos - ch.pos
            return clamp(math.atan2(d.x, d.z + 0.0001) - ch.roty, -1.2, 1.2) * 0.35

        def looks_in(idx):  # [LOOK]s partway through a line this character speaks
            return lines[idx].get("looks", []) if 0 <= idx < len(lines) and lines[idx]["who"] == name else []

        before = looks_in(cur_idx - 1)
        was, now = before[-1]["to"] if before else look_target(cur_idx - 1), look_target(cur_idx)
        since = cur["start"] if cur else 0
        for k in looks_in(cur_idx):
            if k["start"] <= t: was, now, since = now, k["to"], k["start"]
        y_now, y_prev = yaw_to(now), yaw_to(was)
        turn = smooth((t - since) / 0.45) if cur else 1
        head_y = lerp(y_prev, y_now, turn)
        head_x = head_z = torso_x = lift = brow_up = thumb = away = eyes_down = mouth_open = squint = 0.0
        torso_y = head_y * 0.25

        open_, wide = 0.0, 0.5
        if speaking:
            fi = (t - cur["start"]) * FPS
            open_, wide = sample(cur["mouth"], fi), sample(cur["wide"], fi)
        ch.mouth.scale = (0.85 + (wide - 0.5) * 0.45 - open_ * 0.15, 0.12 + open_ * 0.95, 0.35)

        ph = ch.index * 1.7
        ch.torso.scale = (1, 1 + math.sin(t * 2.1 + ph) * 0.006, 1)
        head_x += math.sin(t * 0.9 + ph) * 0.03
        head_z += math.sin(t * 0.7 + ph * 2) * 0.03
        if speaking:
            head_x += -open_ * 0.07
            head_z += math.sin(t * 3 + ph) * 0.03

        pose = dict(rShx=0.0, rShz=0.0, rEl=-0.15, rElz=0.0, lShx=0.0, lShz=0.0, lEl=-0.15, lElz=0.0)
        gest = None  # the latest gesture this character has started; each one replaces the one before
        for a in ACTIONS:
            if a["start"] > t: break
            if a["who"] == name: gest = (a["name"], a["start"])
        gp = gesture_pose(gest[0], t - gest[1]) if gest else None
        if speaking:  # hands move with the words, but give way to a gesture so the two don't add up
            calm = 1 - (gp or {}).get("weight", 0)
            beat = sample(cur["mouth"], (t - cur["start"]) * FPS - 3)
            pose["rEl"] -= (0.5 + beat * 0.35) * calm
            pose["rShx"] -= (0.15 + beat * 0.1) * calm
            pose["lEl"] -= (0.3 + math.sin(t * 2 + ph) * 0.1) * calm
        for k, v in (gp or {}).items():
            if k in pose: pose[k] += v
            elif k == "headX": head_x += v
            elif k == "headY": head_y += v
            elif k == "headZ": head_z += v
            elif k == "torsoY": torso_y += v
            elif k == "torsoX": torso_x += v
            elif k == "lift": lift += v
            elif k == "browUp": brow_up += v
            elif k == "thumb": thumb += v
            elif k == "away": away += v
            elif k == "eyesDown": eyes_down += v
            elif k == "mouthOpen": mouth_open += v
            elif k == "squint": squint += v
        if mouth_open > open_:  # a laugh opens the mouth, speaking or not
            open_ = mouth_open
            ch.mouth.scale = (0.85 + (wide - 0.5) * 0.45 - open_ * 0.15, 0.12 + open_ * 0.95, 0.35)
        look_y = lerp(y_prev, y_now, turn)  # turn from whoever they're looking at, toward the audience
        away_y = clamp(-ch.roty * 0.6, -0.7, 0.7)
        head_y += (away_y - look_y) * away
        torso_y += (away_y - look_y) * 0.25 * away
        (rsh, rel, rs), (lsh, lel, ls) = ch.arms["r"], ch.arms["l"]
        rsh.rotation_euler = (pose["rShx"], 0, rs * (0.1 + pose["rShz"]))
        rel.rotation_euler = (pose["rEl"], 0, rs * pose["rElz"])
        lsh.rotation_euler = (pose["lShx"], 0, ls * (0.1 + pose["lShz"]))
        lel.rotation_euler = (pose["lEl"], 0, ls * pose["lElz"])
        rsh.location.y = lsh.location.y = 1.26 + lift
        ch.head.rotation_euler = (head_x, head_y - torso_y, head_z)
        ch.torso.rotation_euler = (torso_x, torso_y, 0)

        period = 3.3 + ch.index * 0.9
        blink = 0.1 if (t + ph * 1.3) % period < 0.13 else 1
        ed = clamp(look_y * 2.2, -1, 1) * (1 - away)
        for e in ch.eyes: e.scale = (1, blink * (1 - 0.55 * squint), 1)
        for p in ch.pupils: p.location = (ed * 0.022, -eyes_down * 0.024, 0.042 - abs(ed) * 0.006 - eyes_down * 0.008)
        ts = max(0.001, clamp(thumb * 1.6, 0, 1))
        ch.thumb.scale = (ts, ts, ts)
        if ts > 0.01:  # keep the thumb pointing straight up, whatever the arm is doing
            bpy.context.view_layer.update()
            up = (ch.thumb.parent.matrix_world.to_3x3().inverted() @ v3(0, 0, 1)).normalized()
            ch.thumb.location = v3(0, -0.3, 0) + up * 0.09
            ch.thumb.rotation_euler = v3(0, 1, 0).rotation_difference(up).to_euler("ZYX")
        for i, b in enumerate(ch.brows):
            b.location.y = 0.395 + brow_up * 0.03 + (open_ * 0.012 if speaking else 0)
            if ch.c.get("hat") == "cap": b.location.y = min(b.location.y, CAP_BROW_TOP)
            b.location.z = forehead_z(b.location.x, b.location.y) + 0.012
            x, y = b.location.x, b.location.y  # turned to follow the forehead's curve toward the temple
            curve = -math.atan2(forehead_z(x + 0.01, y) - forehead_z(x - 0.01, y), 0.02)
            b.rotation_euler = (0, curve, (-1 if i else 1) * brow_up * 0.15)

    s = shots[0]
    for sh in shots:
        if sh["start"] <= t: s = sh
    pos, look, fov, dof = shot_camera(s, t)
    bp, bl = to_blender(pos), to_blender(look)
    cam.location = bp
    cam.rotation_quaternion = (bl - bp).to_track_quat("-Z", "Y")
    cam_data.angle = math.radians(fov)
    cam_data.dof.use_dof = dof and not DRAFT and not TOON
    cam_data.dof.focus_distance = (bl - bp).length
    cam_data.dof.aperture_fstop = 2.0


# ------------------------------------------------------------------ render
r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y, r.resolution_percentage = PLAN.get("width", 1280), PLAN.get("height", 720), 100
r.fps = FPS
r.image_settings.file_format = "JPEG"
r.image_settings.quality = 92
scene.eevee.taa_render_samples = int(OPT.get("samples", 8 if DRAFT else 16))
scene.eevee.use_shadows = not TOON  # toon: shading tones only, no cast shadows
scene.eevee.use_raytracing = OPT.get("rt", "0") == "1"
scene.view_settings.view_transform = OPT.get("view", "Standard" if TOON else "Khronos PBR Neutral").replace("_", " ")

N = PLAN["frames"]
t0 = time.time()
for n in (ONLY or range(N)):
    pose_at(n / FPS)
    bpy.context.view_layer.update()
    r.filepath = os.path.join(JOB, f"f{n:05d}.jpg")
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {n + 1} {N}", flush=True)
print(f"DONE {time.time() - t0:.1f}", flush=True)
