"""Procedural low-poly tram for the Unity replay viewer (Blender 5.1, headless).

Build, export and render:
    blender --background --factory-startup --python build_tram.py
Re-import tram.fbx into an empty scene and print its measurements:
    blender --background --factory-startup --python build_tram.py -- --verify

Generic original design, not a replica of a real vehicle. No external assets.

Axes: the tram runs along Blender Y and its front faces -Y. The FBX export
(-Z forward, Y up) maps Blender -Y to FBX +Z, which is +Z in Unity.
All dimensions are metres.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
FBX = os.path.normpath(os.path.join(HERE, "..", "..", "Assets", "Models", "Tram", "tram.fbx"))

LENGTH, WIDTH, HEIGHT = 33.0, 2.4, 3.2
MAX_TRIS = 5000

# sRGB display colours (what a colour picker shows).
COLOURS = {
    "Tram_Body": (1.00, 0.60, 0.05),
    "Tram_Stripe": (0.90, 0.91, 0.93),
    "Tram_Glass": (0.13, 0.17, 0.23),
    "Tram_Dark": (0.25, 0.26, 0.31),
    "Tram_Headlight": (1.00, 0.98, 0.85),
    "Tram_Taillight": (0.85, 0.08, 0.08),
}
MATS = list(COLOURS)
BODY, STRIPE, GLASS, DARK, HEAD, TAIL = range(6)

# ---------------------------------------------------------------- layout (Y)
GAP = 0.6           # bellows length
CAB, MID, CENTRE = 8.1, 5.2, 4.0
assert abs(2 * CAB + 2 * MID + CENTRE + 4 * GAP - LENGTH) < 1e-9

NOSE = LENGTH / 2 - 0.06    # body nose plane; the lamps fill the last 6 cm
SIDE = 1.165                # body half width; the doors fill the rest to 1.2

# Half cross-section from bottom centre to roof centre: (x, z).
PROFILE = [
    (0.00, 0.30),
    (1.06, 0.30),
    (SIDE, 0.42),
    (SIDE, 0.62),
    (SIDE, 1.00),
    (SIDE, 1.22),
    (SIDE, 1.34),
    (SIDE - 0.035, 1.38),
    (SIDE - 0.045, 2.26),
    (SIDE - 0.015, 2.30),
    (1.08, 2.58),
    (0.88, 2.74),
    (0.00, 2.78),
]
# Material of the strip between profile point i and i + 1.
STRIPS = [DARK, DARK, DARK, BODY, STRIPE, BODY, BODY, GLASS, BODY, BODY,
          BODY, BODY]
ARCH_Z = 0.66       # underside height above the bogies


def nose_depth(z):
    """How far the front surface lies behind NOSE at height z."""
    pts = [(0.30, 0.16), (0.42, 0.0), (1.22, 0.0), (1.38, 0.08),
           (2.26, 0.86), (2.58, 1.22), (2.78, 1.75)]
    for (z0, d0), (z1, d1) in zip(pts, pts[1:]):
        if z <= z1:
            return d0 + (d1 - d0) * max(0.0, z - z0) / (z1 - z0)
    return pts[-1][1]


# --------------------------------------------------------------- mesh helpers
class Builder:
    """Collects closed parts in one bmesh with outward normals."""

    def __init__(self):
        self.bm = bmesh.new()

    def part(self, verts, faces):
        """faces: list of (vertex indices, material index)."""
        vs = [self.bm.verts.new(v) for v in verts]
        new = []
        for idx, mat in faces:
            f = self.bm.faces.new([vs[i] for i in idx])
            f.material_index = mat
            new.append(f)
        bmesh.ops.recalc_face_normals(self.bm, faces=new)

    def loft(self, rings, mats, cap0, cap1):
        """Connect equal-size rings. mats[j] = material of the strip j -> j+1.
        A cap is a material (one n-gon) or a list of (indices, material)."""
        n = len(rings[0])
        verts = [v for r in rings for v in r]
        faces = []
        for i in range(len(rings) - 1):
            for j in range(n):
                k = (j + 1) % n
                faces.append(((i * n + j, i * n + k, (i + 1) * n + k,
                               (i + 1) * n + j), mats[j]))
        for cap, base in ((cap0, 0), (cap1, (len(rings) - 1) * n)):
            if isinstance(cap, int):
                cap = [(tuple(range(n)), cap)]
            faces += [(tuple(base + i for i in idx), m) for idx, m in cap]
        self.part(verts, faces)

    def box(self, x0, x1, y0, y1, z0, z1, mat, bevel=0.0, top=None):
        """Box with optional chamfered top edges."""
        def ring(i, z):
            return [(x0 + i, y0 + i, z), (x1 - i, y0 + i, z),
                    (x1 - i, y1 - i, z), (x0 + i, y1 - i, z)]
        rings = [ring(0, z0), ring(0, z1 - bevel)] if bevel else [ring(0, z0)]
        rings.append(ring(bevel, z1))
        self.loft(rings, [mat] * 4, mat, mat if top is None else top)

    def cylinder_x(self, x0, x1, y, z, r, n, mat, r1=None):
        """Cylinder along X; a vertex points straight down (reaches z - r)."""
        rings = []
        for x, rad in ((x0, r), (x1, r if r1 is None else r1)):
            rings.append([(x, y + rad * math.sin(2 * math.pi * i / n),
                           z - rad * math.cos(2 * math.pi * i / n))
                          for i in range(n)])
        self.loft(rings, [mat] * n, mat, mat)

    def bar(self, a, b, t, mat):
        """Square bar of thickness t between two points (not along Z)."""
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        s = d.cross(Vector((0, 0, 1))).normalized() * (t / 2)
        u = s.cross(d).normalized() * (t / 2)
        self.loft([[p + s + u, p + s - u, p - s - u, p - s + u]
                   for p in (a, b)], [mat] * 4, mat, mat)


# -------------------------------------------------------------------- body
def full_ring(half):
    """Mirror a half profile to a closed ring (right side up, left side down)."""
    return half + [(-x, y, z) for x, y, z in reversed(half[1:-1])]


RING_STRIPS = STRIPS + STRIPS[::-1]


def straight_ring(y, arch=False, inset=0.0):
    half = []
    for x, z in PROFILE:
        if arch:
            z = max(z, ARCH_Z) if z < 0.6 else (z + 0.06 if z == 0.62 else z)
        half.append((max(0.0, x - inset), y, z - (inset if z > 2 else 0.0)))
    return full_ring(half)


def nose_ring(direction, x_scale, back):
    half = [(x * x_scale, direction * (NOSE - nose_depth(z) - back), z)
            for x, z in PROFILE]
    return full_ring(half)


def nose_cap():
    """Front face as horizontal bands, so each band keeps its own colour."""
    n, total = len(PROFILE), len(RING_STRIPS)
    faces = []
    for i in range(n - 1):
        left0, left1 = (total - i) % total, total - i - 1
        idx = []
        for v in (i, i + 1, left1, left0):
            if v not in idx:
                idx.append(v)
        faces.append((tuple(idx), STRIPS[i]))
    return faces


def arch_rings(centre, half_len, d):
    """Ring list that lifts the skirt over a bogie, ordered along d."""
    s = 0.28
    return [straight_ring(centre - d * (half_len + s)),
            straight_ring(centre - d * half_len, arch=True),
            straight_ring(centre + d * half_len, arch=True),
            straight_ring(centre + d * (half_len + s))]


def middle_body(b, y0, y1, bogie=None):
    rings = [straight_ring(y0, inset=0.05), straight_ring(y0 + 0.06)]
    if bogie is not None:
        rings += arch_rings(bogie, BOGIE_HALF, 1)
    rings += [straight_ring(y1 - 0.06), straight_ring(y1, inset=0.05)]
    b.loft(rings, RING_STRIPS, DARK, DARK)


def cab_body(b, d, bogie):
    """d = -1 front cab, d = +1 rear cab."""
    inner = d * (LENGTH / 2 - CAB)
    rings = [straight_ring(inner, inset=0.05), straight_ring(inner + d * 0.06)]
    rings += arch_rings(bogie, BOGIE_HALF, d)
    rings += [straight_ring(d * (NOSE - 2.45)),
              nose_ring(d, 0.975, 0.62),
              nose_ring(d, 0.90, 0.20),
              nose_ring(d, 0.78, 0.0)]
    b.loft(rings, RING_STRIPS, DARK, nose_cap())


def bellows(b, y0, y1):
    folds = 4
    rings = []
    n = folds * 2 + 1
    for i in range(n):
        k = 0.0 if i % 2 else 0.10
        y = y0 - 0.02 + (y1 - y0 + 0.04) * i / (n - 1)
        w, top, bot, c = 1.10 - k, 2.70 - k, 0.40 + k, 0.22
        rings.append([(w - c, y, bot), (w, y, bot + c), (w, y, top - c),
                      (w - c, y, top), (c - w, y, top), (-w, y, top - c),
                      (-w, y, bot + c), (c - w, y, bot)])
    b.loft(rings, [DARK] * 8, DARK, DARK)


# ------------------------------------------------------------------ details
BOGIE_HALF = 1.15
WHEEL_R = 0.33


def bogie(b, y):
    b.box(-0.80, 0.80, y - 1.05, y + 1.05, 0.22, 0.75, DARK)
    for s in (-1, 1):
        # side frame between the wheels
        x0, x1 = sorted((s * 0.80, s * 1.06))
        b.box(x0, x1, y - 0.22, y + 0.22, 0.20, 0.60, DARK, 0.05)
        for dy in (-0.68, 0.68):
            b.cylinder_x(s * 0.80, s * 1.04, y + dy, WHEEL_R, WHEEL_R, 14, DARK)
            b.cylinder_x(s * 1.03, s * 1.08, y + dy, WHEEL_R, 0.18, 8, STRIPE,
                         0.14)


def door(b, y, w=1.5):
    """Double door on both sides: light frame, two dark panes."""
    for s in (-1, 1):
        def bx(a, c, *rest):
            x0, x1 = sorted((s * a, s * c))
            b.box(x0, x1, *rest)
        bx(1.05, 1.185, y - w / 2, y + w / 2, 0.40, 2.42, STRIPE)
        for p in (-1, 1):
            c = y + p * w / 4
            bx(1.10, WIDTH / 2, c - w / 4 + 0.10, c + w / 4 - 0.05, 0.74, 2.30,
               GLASS)


def roof_box(b, y0, y1, half_w, top, grille=True):
    b.box(-half_w, half_w, y0, y1, 2.66, top, STRIPE, 0.07)
    if grille:
        m = 0.20
        b.box(-half_w + m, half_w - m, y0 + m, y1 - m, top - 0.05, top + 0.02,
              DARK)


def pantograph(b, y):
    """Folded: everything stays at or below HEIGHT."""
    b.box(-0.62, 0.62, y - 1.0, y + 1.0, 2.66, 2.90, DARK, 0.05)
    for s in (-1, 1):
        b.bar((s * 0.45, y - 0.85, 2.96), (s * 0.28, y + 0.95, 3.04), 0.08, DARK)
        b.bar((s * 0.28, y + 0.95, 3.04), (s * 0.40, y - 0.35, 3.11), 0.07, DARK)
    for dy in (-0.50, -0.20):
        b.box(-0.80, 0.80, y + dy - 0.06, y + dy + 0.06, 3.10, HEIGHT, STRIPE)
    b.box(-0.55, 0.55, y - 0.93, y - 0.77, 2.88, 3.00, DARK)
    b.box(-0.36, 0.36, y + 0.88, y + 1.00, 2.88, 3.08, DARK)


def cab_details(b, d, lamp):
    def span(a, c):
        return sorted((d * a, d * c))
    end = LENGTH / 2
    y0, y1 = span(end, end - 0.30)
    for s in (-1, 1):
        x0, x1 = sorted((s * 0.46, s * 0.86))
        b.box(x0, x1, y0, y1, 0.70, 0.94, lamp)
        # mirror, inside the overall width because the cab tapers there
        x0, x1 = sorted((s * 1.02, s * 1.19))
        m0, m1 = span(end - 1.02, end - 1.16)
        b.box(x0, x1, m0, m1, 1.62, 2.04, DARK)
    # coupler cover
    y0, y1 = span(end - 0.01, end - 0.4)
    b.box(-0.34, 0.34, y0, y1, 0.40, 0.62, DARK)
    # lamp bar on the roof edge: shows the direction from above
    y0, y1 = span(end - 1.36, end - 1.66)
    b.box(-0.62, 0.62, y0, y1, 2.50, 2.80, lamp, 0.05)


# -------------------------------------------------------------------- build
def build():
    b = Builder()
    h = LENGTH / 2
    cab_in = h - CAB                        # 8.4
    mid_out, mid_in = cab_in - GAP, cab_in - GAP - MID   # 7.8, 2.6
    cab_bogie = h - 4.75
    for d, lamp in ((-1, HEAD), (1, TAIL)):
        cab_body(b, d, d * cab_bogie)
        bogie(b, d * cab_bogie)
        cab_details(b, d, lamp)
        bellows(b, *sorted((d * cab_in, d * mid_out)))
        middle_body(b, *sorted((d * mid_out, d * mid_in)))
        bellows(b, *sorted((d * mid_in, d * CENTRE / 2)))
        door(b, d * (h - 7.15), 1.3)
        door(b, d * (h - 2.72), 1.0)
        door(b, d * (mid_out + mid_in) / 2, 1.7)
        roof_box(b, *sorted((d * (h - 2.9), d * (h - 5.1))), 0.56, 3.02)
        roof_box(b, *sorted((d * (h - 5.5), d * (h - 7.6))), 0.56, 3.02)
        roof_box(b, *sorted((d * (mid_out - 0.5), d * (mid_in + 0.5))), 0.60,
                 3.06)
    middle_body(b, -CENTRE / 2, CENTRE / 2, 0.0)
    bogie(b, 0.0)
    pantograph(b, 0.0)

    mesh = bpy.data.meshes.new("Tram")
    b.bm.to_mesh(mesh)
    b.bm.free()
    for name in MATS:
        mesh.materials.append(make_material(name))
    obj = bpy.data.objects.new("Tram", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def make_material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.3 if name == "Tram_Glass" else 0.7
    set_colour(mat, linear=True)
    return mat


def set_colour(mat, linear):
    rgb = COLOURS[mat.name]
    rgb = [to_linear(c) for c in rgb] if linear else rgb
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    mat.diffuse_color = (*rgb, 1.0)


# ------------------------------------------------------------- measure/export
def measure(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    tris = sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)
    return lo, hi, tris


def check(obj):
    lo, hi, tris = measure([obj])
    want_lo = (-WIDTH / 2, -LENGTH / 2, 0.0)
    want_hi = (WIDTH / 2, LENGTH / 2, HEIGHT)
    print("BOUNDS", [round(v, 4) for v in lo], [round(v, 4) for v in hi])
    print("TRIS", tris)
    for got, want in zip(lo + hi, want_lo + want_hi):
        assert abs(got - want) < 1e-3, (got, want)
    assert tris <= MAX_TRIS


def export(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    # The FBX colour fields get the display (sRGB) values, see README.
    for mat in obj.data.materials:
        set_colour(mat, linear=False)
    bpy.ops.export_scene.fbx(
        filepath=FBX, use_selection=True, object_types={"MESH"},
        axis_forward="-Z", axis_up="Y", bake_space_transform=True,
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
        mesh_smooth_type="FACE", use_triangles=True, bake_anim=False,
        add_leaf_bones=False, path_mode="STRIP")
    for mat in obj.data.materials:
        set_colour(mat, linear=True)


# -------------------------------------------------------------------- render
def render(shots):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.85, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    scene.world = world
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.angle = 2.6, 0.05
    sun.rotation_euler = (math.radians(42), math.radians(14), math.radians(58))
    scene.collection.objects.link(sun)
    ground = bpy.data.meshes.new("Ground")
    ground.from_pydata([(-300, -300, 0), (300, -300, 0), (300, 300, 0),
                        (-300, 300, 0)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new("Ground")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs[0].default_value = (0.2, 0.21, 0.22, 1)
    ground.materials.append(mat)
    scene.collection.objects.link(bpy.data.objects.new("Ground", ground))
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.clip_end = 1000
    scene.collection.objects.link(cam)
    scene.camera = cam
    for name, loc, target, lens, ortho, size in shots:
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat(
            "-Z", "Y").to_euler()
        cam.data.type = "ORTHO" if ortho else "PERSP"
        if ortho:
            cam.data.ortho_scale = ortho
        cam.data.lens = lens
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.filepath = os.path.join(HERE, name)
        bpy.ops.render.render(write_still=True)


SHOTS = [
    ("preview.png", (19, -31, 13), (0, -2.2, 0.8), 50, None, (1600, 900)),
    ("preview_side.png", (60, 0, 1.6), (0, 0, 1.6), 50, 34.5, (2000, 300)),
    ("preview_rear.png", (-13, 29, 8), (0, 6, 1.0), 50, None, (1600, 900)),
    # viewer-like: oblique camera about 90 m away (narrow lens, cropped)
    ("preview_viewer_distance.png", (50, -50, 55), (0, 0, 0), 40, None,
     (1600, 900)),
]


def raw_fbx_report():
    """Read the file itself, so the result does not depend on the importer."""
    from io_scene_fbx import parse_fbx
    root, _ = parse_fbx.parse(FBX)

    def walk(e, path=()):
        yield path, e
        for c in e.elems:
            if c is not None:
                yield from walk(c, path + (e.id.decode(),))
    for path, e in walk(root):
        if e.id == b"P" and e.props[0] in (
                b"UpAxis", b"UpAxisSign", b"FrontAxis", b"FrontAxisSign",
                b"CoordAxis", b"CoordAxisSign", b"UnitScaleFactor",
                b"Lcl Translation", b"Lcl Rotation", b"Lcl Scaling",
                b"DiffuseColor", b"DiffuseFactor"):
            if "Definitions" not in path:
                print("RAW", e.props[0].decode(), e.props[4:])
        if e.id == b"Vertices":
            v = e.props[0]
            for i, axis in enumerate("XYZ"):
                print("RAW verts", axis, round(min(v[i::3]), 4),
                      round(max(v[i::3]), 4))


def verify():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=FBX)
    objs = list(bpy.context.scene.objects)
    for o in objs:
        print("OBJECT", o.name, o.type, "loc", tuple(o.location), "rot",
              tuple(round(r, 4) for r in o.rotation_euler), "scale",
              tuple(round(s, 4) for s in o.scale))
    assert [o.name for o in objs] == ["Tram"]
    tram = objs[0]
    check(tram)
    names = [m.name for m in tram.data.materials]
    print("MATERIALS", names)
    for lamp in ("Tram_Headlight", "Tram_Taillight"):
        i = names.index(lamp)
        ys = [(tram.matrix_world @ tram.data.vertices[v].co).y
              for p in tram.data.polygons if p.material_index == i
              for v in p.vertices]
        print(lamp, "Blender Y", round(min(ys), 3), round(max(ys), 3))
    # Every part is closed, so a positive signed volume means outward normals.
    bm = bmesh.new()
    bm.from_mesh(tram.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    print("OPEN EDGES", sum(1 for e in bm.edges if len(e.link_faces) < 2),
          "VOLUME", round(bm.calc_volume(signed=True), 2))
    bm.free()
    raw_fbx_report()


def main():
    if "--verify" in sys.argv:
        verify()
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = build()
    check(obj)
    export(obj)
    if "--no-render" not in sys.argv:
        render(SHOTS)


main()
