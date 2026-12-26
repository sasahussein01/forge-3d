# Forge 3D v28 — one-tap scenes, rooms, games, products, logos
# SPDX-License-Identifier: GPL-3.0-or-later
"""مكتبة مشاهد وموديلات وقوالب جاهزة موسّعة لتطبيق Forge 3D على الهاتف.

419 مشهدًا/موديلًا/قالبًا مبنيًا برمجيًا بالكامل (هندسة من الكود، بلا
ملفات خارجية): غرف ومشاهد وألعاب ومنتجات وشعارات وموديلات وطبيعة.
كل قالب له أرضية وخامات هادئة وإضاءة وكاميرا مضبوطة، وبعض القوالب
فيها حركة جاهزة (دوران/طفو/نبض)، ويُضاف في مجموعة باسمه العربي دون
مسح عمل المستخدم الحالي.

Defensive by design: every step is isolated in try/except, so a failure
here can never block startup. Geometry is built through the data API
(bpy.data.meshes.from_pydata), not operator primitives, so no operator
poll/context can fail on the phone. Object counts stay small and
subdivision is capped at level 1 for the phone budget.
"""

import math

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator, Panel

bl_info = {
    "name": "Forge 3D — مكتبة المشاهد والقوالب v28",
    "author": "Forge 3D",
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "419 قالبًا بنقرة واحدة: غرف ومشاهد وألعاب ومنتجات "
                   "وشعارات وموديلات وطبيعة، بخامات وإضاءة وكاميرا "
                   "وحركة جاهزة وتسميات عربية كاملة.",
}

GOLD = (0.79, 0.66, 0.42)          # champagne gold, Forge accent
CHARCOAL = (0.07, 0.07, 0.08)
WARM_WHITE = (0.92, 0.89, 0.84)
SAGE = (0.45, 0.58, 0.47)
DUSTY_BLUE = (0.32, 0.45, 0.60)
TERRACOTTA = (0.72, 0.42, 0.32)
WOOD = (0.48, 0.33, 0.20)
WOOD_DARK = (0.32, 0.21, 0.13)

_COLL = None        # collection the current scene is built into
_PREFIX = "F28"      # material name prefix of the current scene
_CREATED = []       # objects created by the current build


# --- Arabic shaping: the phone UI font has no bidi/shaping, so pre-shape ---
# Same technique as forge3d_studio.py (Studio v5): map each letter to its
# presentation form by neighbours, then reverse each word / token order.
_FORMS = {
 "ء":("\ufe80",None,None,None),"آ":("\ufe81","\ufe82",None,None),
 "أ":("\ufe83","\ufe84",None,None),"ؤ":("\ufe85","\ufe86",None,None),
 "إ":("\ufe87","\ufe88",None,None),"ئ":("\ufe89","\ufe8a","\ufe8b","\ufe8c"),
 "ا":("\ufe8d","\ufe8e",None,None),"ب":("\ufe8f","\ufe90","\ufe91","\ufe92"),
 "ة":("\ufe93","\ufe94",None,None),"ت":("\ufe95","\ufe96","\ufe97","\ufe98"),
 "ث":("\ufe99","\ufe9a","\ufe9b","\ufe9c"),"ج":("\ufe9d","\ufe9e","\ufe9f","\ufea0"),
 "ح":("\ufea1","\ufea2","\ufea3","\ufea4"),"خ":("\ufea5","\ufea6","\ufea7","\ufea8"),
 "د":("\ufea9","\ufeaa",None,None),"ذ":("\ufeab","\ufeac",None,None),
 "ر":("\ufead","\ufeae",None,None),"ز":("\ufeaf","\ufeb0",None,None),
 "س":("\ufeb1","\ufeb2","\ufeb3","\ufeb4"),"ش":("\ufeb5","\ufeb6","\ufeb7","\ufeb8"),
 "ص":("\ufeb9","\ufeba","\ufebb","\ufebc"),"ض":("\ufebd","\ufebe","\ufebf","\ufec0"),
 "ط":("\ufec1","\ufec2","\ufec3","\ufec4"),"ظ":("\ufec5","\ufec6","\ufec7","\ufec8"),
 "ع":("\ufec9","\ufeca","\ufecb","\ufecc"),"غ":("\ufecd","\ufece","\ufecf","\ufed0"),
 "ف":("\ufed1","\ufed2","\ufed3","\ufed4"),"ق":("\ufed5","\ufed6","\ufed7","\ufed8"),
 "ك":("\ufed9","\ufeda","\ufedb","\ufedc"),"ل":("\ufedd","\ufede","\ufedf","\ufee0"),
 "م":("\ufee1","\ufee2","\ufee3","\ufee4"),"ن":("\ufee5","\ufee6","\ufee7","\ufee8"),
 "ه":("\ufee9","\ufeea","\ufeeb","\ufeec"),"و":("\ufeed","\ufeee",None,None),
 "ى":("\ufeef","\ufef0",None,None),"ي":("\ufef1","\ufef2","\ufef3","\ufef4"),
}
_RIGHT_JOIN = set("اأإآدذرزوؤةى")

def _shape_word(word):
    out = []
    n = len(word)
    for i, ch in enumerate(word):
        forms = _FORMS.get(ch)
        if forms is None:
            out.append(ch)
            continue
        prev = word[i - 1] if i > 0 else ""
        nxt = word[i + 1] if i + 1 < n else ""
        join_prev = prev in _FORMS and prev not in _RIGHT_JOIN
        join_next = nxt in _FORMS and forms[2] is not None
        if join_prev and join_next:
            out.append(forms[3] or forms[1] or forms[0])
        elif join_prev:
            out.append(forms[1] or forms[0])
        elif join_next:
            out.append(forms[2] or forms[0])
        else:
            out.append(forms[0])
    return "".join(reversed(out))

def A(text):
    """Shape+reverse Arabic runs for the non-bidi phone UI font."""
    if not any("\u0600" <= c <= "\u06ff" for c in text):
        return text
    parts = []
    for token in text.split(" "):
        if any("\u0600" <= c <= "\u06ff" for c in token):
            parts.append(_shape_word(token))
        else:
            parts.append(token)
    return " ".join(reversed(parts))


# ---------------------------------------------------------------- materials
def mat(name, color, metallic=0.0, roughness=0.55, emission=None,
        emission_strength=0.0, alpha=1.0):
    """Calm Principled material, cached per scene (re-runs reuse it)."""
    full = "%s %s" % (_PREFIX, name)
    m = bpy.data.materials.get(full)
    if m is None:
        m = bpy.data.materials.new(full)
    m.use_nodes = True
    try:
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*color, 1.0)
            bsdf.inputs["Metallic"].default_value = metallic
            bsdf.inputs["Roughness"].default_value = roughness
            if "Alpha" in bsdf.inputs:
                bsdf.inputs["Alpha"].default_value = alpha
            if emission is not None:
                key = ("Emission Color" if "Emission Color" in bsdf.inputs
                       else "Emission")
                if key in bsdf.inputs:
                    bsdf.inputs[key].default_value = (*emission, 1.0)
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = \
                        emission_strength
    except Exception as exc:
        print("Forge Scenes: material %s skipped: %s" % (full, exc))
    if alpha < 1.0:
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    return m


def _link(obj):
    coll = _COLL
    if coll is None:
        coll = bpy.context.scene.collection
    coll.objects.link(obj)
    _CREATED.append(obj)
    return obj


def _finish(obj, material, bevel=0.0, subdiv=0):
    try:
        if material is not None and hasattr(obj.data, "materials"):
            obj.data.materials.append(material)
    except Exception:
        pass
    if bevel > 0:
        try:
            mod = obj.modifiers.new("ForgeBevel", "BEVEL")
            mod.width = bevel
            mod.segments = 2
        except Exception:
            pass
    if subdiv > 0:
        try:
            mod = obj.modifiers.new("ForgeSoft", "SUBSURF")
            mod.levels = min(subdiv, 1)          # phone budget: level 1
            mod.render_levels = min(subdiv, 1)
        except Exception:
            pass
    return obj


def _mesh_obj(name, verts, faces, loc, rot, material, smooth=False,
              bevel=0.0, subdiv=0):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    _link(obj)
    return _finish(obj, material, bevel, subdiv)


# ------------------------------------------------------- geometry generators
def box(name, loc, dims, material, rot=(0, 0, 0), bevel=0.0, subdiv=0):
    x, y, z = dims[0] / 2, dims[1] / 2, dims[2] / 2
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return _mesh_obj(name, verts, faces, loc, rot, material,
                     bevel=bevel, subdiv=subdiv)


def cyl(name, loc, radius, depth, material, rot=(0, 0, 0), r_top=None,
        seg=20, smooth=True):
    """Cylinder (or cone/taper when r_top differs), axis = local Z."""
    rt = radius if r_top is None else max(r_top, 0.001)
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts.append((radius * math.cos(a), radius * math.sin(a),
                      -depth / 2))
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts.append((rt * math.cos(a), rt * math.sin(a), depth / 2))
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((i, j, seg + j, seg + i))
    faces.append(tuple(reversed(range(seg))))
    faces.append(tuple(range(seg, 2 * seg)))
    return _mesh_obj(name, verts, faces, loc, rot, material, smooth=smooth)


def cone(name, loc, radius, depth, material, rot=(0, 0, 0), seg=16):
    return cyl(name, loc, radius, depth, material, rot=rot, r_top=0.001,
               seg=seg)


def ball(name, loc, radii, material, seg=20, rings=12):
    """UV sphere with per-axis radii (ellipsoid when radii differ)."""
    if isinstance(radii, (int, float)):
        radii = (radii, radii, radii)
    rx, ry, rz = radii
    verts = [(0, 0, rz)]
    for r in range(1, rings):
        phi = math.pi * r / rings
        for i in range(seg):
            th = 2 * math.pi * i / seg
            verts.append((rx * math.sin(phi) * math.cos(th),
                          ry * math.sin(phi) * math.sin(th),
                          rz * math.cos(phi)))
    verts.append((0, 0, -rz))
    faces = []
    for i in range(seg):                       # top fan
        faces.append((0, 1 + (i + 1) % seg, 1 + i))
    for r in range(rings - 2):
        a0 = 1 + r * seg
        b0 = a0 + seg
        for i in range(seg):
            j = (i + 1) % seg
            faces.append((a0 + i, a0 + j, b0 + j, b0 + i))
    base = 1 + (rings - 2) * seg
    last = len(verts) - 1
    for i in range(seg):                       # bottom fan
        faces.append((last, base + i, base + (i + 1) % seg))
    return _mesh_obj(name, verts, faces, loc, (0, 0, 0), material,
                     smooth=True)


def torus(name, loc, big_r, small_r, material, rot=(0, 0, 0),
          arc=360.0, start=0.0, major=28, minor=10):
    """Torus in local XY plane; arc<360 gives an open band (headphones)."""
    verts, faces = [], []
    steps = max(4, int(major * arc / 360.0))
    for i in range(steps + 1):
        a = math.radians(start + arc * i / steps)
        cx, cy = big_r * math.cos(a), big_r * math.sin(a)
        for j in range(minor):
            b = 2 * math.pi * j / minor
            verts.append((cx + small_r * math.cos(b) * math.cos(a),
                          cy + small_r * math.cos(b) * math.sin(a),
                          small_r * math.sin(b)))
    for i in range(steps):
        for j in range(minor):
            jn = (j + 1) % minor
            faces.append((i * minor + j, (i + 1) * minor + j,
                          (i + 1) * minor + jn, i * minor + jn))
    return _mesh_obj(name, verts, faces, loc, rot, material, smooth=True)


def prism(name, loc, length, width, height, material, rot=(0, 0, 0)):
    """Triangular prism (roof): ridge along X, base centred on loc."""
    x, y, z = length / 2, width / 2, height / 2
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, 0, z), (x, 0, z)]
    faces = [(3, 2, 1, 0), (0, 1, 5, 4), (2, 3, 4, 5),
             (3, 0, 4), (1, 2, 5)]
    return _mesh_obj(name, verts, faces, loc, rot, material)


def limb(name, p1, p2, radius, material, r2=None, seg=14):
    """Tapered tube between two points (arms, branches, lamp posts)."""
    dx, dy, dz = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    length = math.sqrt(dx * dx + dy * dy + dz * dz) or 0.001
    mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, (p1[2] + p2[2]) / 2)
    obj = cyl(name, mid, radius, length, material,
              r_top=radius if r2 is None else r2, seg=seg)
    # Quaternion rotating local +Z onto the p1->p2 direction.
    ux, uy, uz = dx / length, dy / length, dz / length
    try:
        obj.rotation_mode = "QUATERNION"
        if uz < -0.9999:
            obj.rotation_quaternion = (0.0, 1.0, 0.0, 0.0)
        else:
            w = 1.0 + uz
            qx, qy, qz = -uy, ux, 0.0          # cross((0,0,1), u)
            norm = math.sqrt(w * w + qx * qx + qy * qy + qz * qz)
            obj.rotation_quaternion = (w / norm, qx / norm,
                                       qy / norm, qz / norm)
    except Exception:
        pass
    return obj


def ground_disc(radius, material, name="Ground"):
    return cyl(name, (0, 0, -0.06), radius, 0.12, material, seg=36)


def tree(x, y, scale, trunk_m, leaf_m, pine=False, name="Tree"):
    """One low-poly tree: trunk + layered cones (pine) or canopy balls."""
    cyl(name + "Trunk", (x, y, 0.45 * scale), 0.09 * scale, 0.9 * scale,
        trunk_m, r_top=0.06 * scale, seg=10)
    if pine:
        cone(name + "PineLow", (x, y, 1.25 * scale), 0.75 * scale,
             1.5 * scale, leaf_m, seg=12)
        cone(name + "PineTop", (x, y, 2.0 * scale), 0.5 * scale,
             1.2 * scale, leaf_m, seg=12)
    else:
        ball(name + "Canopy", (x, y, 1.55 * scale),
             (0.75 * scale, 0.75 * scale, 0.65 * scale), leaf_m,
             seg=16, rings=10)
        ball(name + "CanopySide", (x + 0.45 * scale, y + 0.15 * scale,
             1.25 * scale), 0.45 * scale, leaf_m, seg=14, rings=9)


# ------------------------------------------------------------ camera / light
def _aim_euler(pos, target):
    """Euler (XYZ) aiming a camera/area-light -Z axis at target."""
    dx, dy, dz = (target[0] - pos[0], target[1] - pos[1],
                  target[2] - pos[2])
    return (math.atan2(math.hypot(dx, dy), -dz),
            0.0, math.atan2(-dx, dy))


def _camera(pos, target, lens=42):
    data = bpy.data.cameras.new(A("كاميرا المشهد"))
    data.lens = lens
    obj = bpy.data.objects.new(A("كاميرا المشهد"), data)
    obj.location = pos
    obj.rotation_euler = _aim_euler(pos, target)
    _link(obj)
    bpy.context.scene.camera = obj
    return obj


def _light(name, kind, pos, target, energy, color=(1, 1, 1), size=3.0):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if kind == "AREA":
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = size * 0.65
    if kind == "SUN":
        data.angle = 0.6
    obj = bpy.data.objects.new(name, data)
    obj.location = pos
    obj.rotation_euler = _aim_euler(pos, target)
    _link(obj)
    return obj


def _world(color, strength):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new(A("عالم المشهد"))
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (*color, 1.0)
        bg.inputs[1].default_value = strength


# ============================================================ scene builders
# Each builder adds ground/floor + content only; the framework adds the
# camera, key/fill lights and world from the SCENES spec below.

def _build_living_room():
    floor = mat("FloorWood", (0.55, 0.40, 0.27), roughness=0.75)
    wall = mat("Wall", (0.88, 0.85, 0.79), roughness=0.95)
    sofa = mat("SofaSage", SAGE, roughness=0.95)
    cushion = mat("CushionGold", GOLD, roughness=0.9)
    wood = mat("WoodDark", WOOD_DARK, roughness=0.7)
    rug_m = mat("Rug", (0.78, 0.72, 0.64), roughness=1.0)
    pane = mat("WindowGlow", (0.85, 0.90, 0.95), roughness=0.2,
               emission=(0.75, 0.85, 1.0), emission_strength=0.7)
    leaf = mat("PlantLeaf", (0.30, 0.50, 0.32), roughness=0.9)
    box("Floor", (0, 0, -0.05), (7.2, 6.4, 0.1), floor)
    box("BackWall", (0, 3.2, 1.7), (7.2, 0.12, 3.4), wall)
    box("SideWall", (-3.6, 0, 1.7), (0.12, 6.4, 3.4), wall)
    box("Rug", (0.2, 0.4, 0.03), (4.2, 3.2, 0.05), rug_m, bevel=0.02)
    # Window with frame on the back wall.
    box("WindowPane", (1.9, 3.12, 1.95), (1.9, 0.06, 1.7), pane)
    box("WindowBarV", (1.9, 3.08, 1.95), (0.07, 0.08, 1.7), wood)
    box("WindowBarH", (1.9, 3.08, 1.95), (1.9, 0.08, 0.07), wood)
    # Wall art.
    box("ArtFrame", (-1.7, 3.1, 2.0), (1.5, 0.07, 1.1), wood)
    box("ArtCanvas", (-1.7, 3.05, 2.0), (1.32, 0.05, 0.92),
        mat("ArtBlue", DUSTY_BLUE, roughness=0.9))
    # Sofa: base, back, arms, seat cushions, gold pillows, legs.
    box("SofaBase", (-0.4, 1.9, 0.48), (3.0, 1.15, 0.62), sofa, bevel=0.09)
    box("SofaBack", (-0.4, 2.42, 1.05), (3.0, 0.28, 0.85), sofa, bevel=0.09)
    for sx in (-1.82, 1.02):
        box("SofaArm", (sx, 1.9, 0.82), (0.34, 1.15, 0.75), sofa,
            bevel=0.09)
    for sx in (-1.05, 0.25):
        box("SofaSeat", (sx, 1.78, 0.82), (1.22, 0.95, 0.22), sofa,
            bevel=0.08, subdiv=1)
    for sx, rz in ((-1.35, 0.25), (0.55, -0.2)):
        box("Pillow", (sx, 2.18, 1.12), (0.5, 0.18, 0.5), cushion,
            rot=(0.15, 0, rz), bevel=0.1, subdiv=1)
    for sx in (-1.7, 0.9):
        for sy in (1.45, 2.35):
            cyl("SofaLeg", (sx, sy, 0.09), 0.045, 0.18, wood, seg=10)
    # Coffee table + book + mug.
    box("TableTop", (-0.4, 0.35, 0.44), (1.7, 0.85, 0.08), wood,
        bevel=0.02)
    for sx in (-1.12, 0.32):
        for sy in (0.05, 0.65):
            cyl("TableLeg", (sx, sy, 0.2), 0.04, 0.4, wood, seg=10)
    box("Book", (-0.75, 0.35, 0.53), (0.55, 0.4, 0.07),
        mat("BookRed", TERRACOTTA, roughness=0.8), rot=(0, 0, 0.3))
    cyl("Mug", (0.05, 0.45, 0.56), 0.09, 0.16,
        mat("MugWhite", WARM_WHITE, roughness=0.35), seg=16)
    # Floor lamp + plant corner.
    cyl("LampBase", (2.35, 2.2, 0.04), 0.22, 0.07, wood, seg=16)
    limb("LampPole", (2.35, 2.2, 0.05), (2.35, 2.2, 1.75), 0.03,
         mat("LampMetal", GOLD, metallic=0.8, roughness=0.35))
    cone("LampShade", (2.35, 2.2, 1.92), 0.34, 0.42,
         mat("Shade", (0.95, 0.88, 0.72), roughness=0.9,
             emission=(1.0, 0.85, 0.6), emission_strength=0.55), seg=18)
    cyl("PlantPot", (-2.9, 2.35, 0.28), 0.34, 0.56,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.42, seg=16)
    limb("PlantStem", (-2.9, 2.35, 0.5), (-2.9, 2.35, 1.35), 0.045,
         mat("Stem", WOOD_DARK, roughness=1.0))
    ball("PlantTop", (-2.9, 2.35, 1.75), (0.62, 0.62, 0.72), leaf,
         seg=16, rings=10)
    ball("PlantSide", (-2.45, 2.2, 1.35), 0.4, leaf, seg=14, rings=9)


def _build_office():
    floor = mat("FloorWood", (0.60, 0.46, 0.32), roughness=0.75)
    wall = mat("Wall", (0.86, 0.87, 0.85), roughness=0.95)
    desk_m = mat("DeskWood", WOOD, roughness=0.6)
    dark = mat("Charcoal", CHARCOAL, roughness=0.5)
    screen = mat("ScreenGlow", (0.35, 0.55, 0.80), roughness=0.25,
                 emission=(0.30, 0.50, 0.85), emission_strength=1.1)
    chair_m = mat("ChairBlue", DUSTY_BLUE, roughness=0.9)
    box("Floor", (0, 0, -0.05), (7.0, 6.0, 0.1), floor)
    box("BackWall", (0, 3.0, 1.7), (7.0, 0.12, 3.4), wall)
    box("SideWall", (-3.5, 0, 1.7), (0.12, 6.0, 3.4), wall)
    box("Rug", (0, 0.6, 0.03), (3.6, 2.8, 0.05),
        mat("Rug", (0.62, 0.68, 0.72), roughness=1.0), bevel=0.02)
    # Desk with drawer unit.
    box("DeskTop", (-0.3, 1.7, 1.02), (3.2, 1.15, 0.09), desk_m,
        bevel=0.02)
    box("DrawerUnit", (0.95, 1.7, 0.5), (0.85, 1.0, 0.95),
        mat("DrawerWhite", WARM_WHITE, roughness=0.7), bevel=0.02)
    for i, z in enumerate((0.28, 0.58, 0.85)):
        box("DrawerFront", (0.95, 1.18, z), (0.72, 0.04, 0.22), desk_m)
    for sx in (-1.75,):
        for sy in (1.25, 2.15):
            cyl("DeskLeg", (sx, sy, 0.49), 0.045, 0.98, dark, seg=10)
    # Monitor, keyboard, mouse, mug, desk lamp.
    box("Monitor", (-0.55, 1.95, 1.62), (1.45, 0.07, 0.88), dark,
        bevel=0.02)
    box("MonitorScreen", (-0.55, 1.90, 1.62), (1.32, 0.04, 0.76), screen)
    box("MonitorStand", (-0.55, 1.98, 1.16), (0.14, 0.3, 0.22), dark)
    box("Keyboard", (-0.55, 1.32, 1.09), (1.05, 0.36, 0.045), dark,
        bevel=0.015)
    ball("Mouse", (0.28, 1.32, 1.10), (0.09, 0.13, 0.05), dark,
         seg=14, rings=9)
    cyl("Mug", (0.72, 1.45, 1.16), 0.085, 0.17,
        mat("MugGold", GOLD, metallic=0.6, roughness=0.35), seg=16)
    limb("DeskLampArm", (-1.55, 2.05, 1.06), (-1.25, 1.8, 1.75), 0.03,
         dark)
    cone("DeskLampHead", (-1.2, 1.72, 1.82), 0.17, 0.26,
         mat("LampHead", GOLD, metallic=0.7, roughness=0.35,
             emission=(1.0, 0.85, 0.6), emission_strength=0.4),
         rot=(0.7, 0, 0), seg=16)
    # Office chair.
    box("ChairSeat", (-0.55, 0.35, 0.68), (0.78, 0.75, 0.16), chair_m,
        bevel=0.07, subdiv=1)
    box("ChairBack", (-0.55, -0.02, 1.35), (0.74, 0.15, 1.05), chair_m,
        rot=(-0.1, 0, 0), bevel=0.07, subdiv=1)
    for sx in (-1.0, -0.1):
        limb("ChairArm", (sx, 0.05, 0.95), (sx, 0.6, 0.95), 0.04, dark)
    cyl("ChairPost", (-0.55, 0.35, 0.34), 0.05, 0.55, dark, seg=12)
    cyl("ChairBase", (-0.55, 0.35, 0.06), 0.42, 0.07, dark, seg=20)
    # Bookshelf with colourful book rows on the side wall.
    box("ShelfFrame", (-3.15, 0.4, 1.35), (0.45, 2.0, 2.7), desk_m,
        bevel=0.02)
    book_cols = [TERRACOTTA, DUSTY_BLUE, SAGE, GOLD, (0.55, 0.45, 0.62)]
    for shelf_i, z in enumerate((0.55, 1.25, 1.95)):
        box("ShelfBoard", (-2.95, 0.4, z - 0.28), (0.4, 1.85, 0.06),
            mat("ShelfWhite", WARM_WHITE, roughness=0.8))
        for i in range(7):
            h = 0.42 + 0.05 * ((i + shelf_i) % 3)
            box("Book", (-2.95, -0.32 + i * 0.24, z - 0.25 + h / 2),
                (0.3, 0.16, h),
                mat("Book%d" % ((i + shelf_i) % 5),
                    book_cols[(i + shelf_i) % 5], roughness=0.85))
    # Plant + wall clock.
    cyl("PlantPot", (2.55, 2.2, 0.3), 0.36, 0.6,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.44, seg=16)
    ball("PlantTop", (2.55, 2.2, 1.45), (0.6, 0.6, 0.75),
         mat("PlantLeaf", (0.30, 0.50, 0.32), roughness=0.9),
         seg=16, rings=10)
    cyl("Clock", (1.8, 2.92, 2.45), 0.42, 0.07,
        mat("ClockWhite", WARM_WHITE, roughness=0.5),
        rot=(math.pi / 2, 0, 0), seg=24)
    box("ClockHand", (1.8, 2.87, 2.58), (0.05, 0.03, 0.3), dark)


def _build_kitchen():
    floor = mat("FloorTile", (0.80, 0.79, 0.76), roughness=0.5)
    wall = mat("Wall", (0.90, 0.88, 0.83), roughness=0.95)
    cabinet = mat("CabinetSage", (0.42, 0.54, 0.47), roughness=0.65)
    counter = mat("CounterStone", (0.92, 0.90, 0.86), roughness=0.3)
    steel = mat("Steel", (0.75, 0.77, 0.80), metallic=0.9, roughness=0.3)
    dark = mat("Charcoal", CHARCOAL, roughness=0.45)
    box("Floor", (0, 0, -0.05), (7.4, 6.2, 0.1), floor)
    box("BackWall", (0, 3.1, 1.8), (7.4, 0.12, 3.6), wall)
    box("SideWall", (-3.7, 0, 1.8), (0.12, 6.2, 3.6), wall)
    # Back counter run: cabinets, doors, handles, worktop.
    box("Cabinets", (-0.7, 2.55, 0.55), (5.2, 0.95, 1.1), cabinet)
    box("Worktop", (-0.7, 2.52, 1.14), (5.35, 1.05, 0.09), counter,
        bevel=0.02)
    for i in range(5):
        x = -2.85 + i * 1.07
        box("CabinetDoor", (x, 2.06, 0.55), (0.92, 0.05, 0.92), cabinet,
            bevel=0.015)
        box("Handle", (x, 2.0, 0.92), (0.4, 0.05, 0.05),
            mat("HandleGold", GOLD, metallic=0.85, roughness=0.3))
    # Upper cabinets + under-light strip.
    box("UpperCabinets", (-1.9, 2.78, 2.55), (3.4, 0.6, 1.15), cabinet,
        bevel=0.02)
    box("UnderLight", (-1.9, 2.45, 1.95), (3.2, 0.06, 0.05),
        mat("StripGlow", (1, 0.9, 0.7), emission=(1, 0.88, 0.65),
            emission_strength=1.6))
    # Sink + faucet, hob + burners, oven front.
    box("Sink", (-2.2, 2.52, 1.16), (1.0, 0.65, 0.06), steel)
    limb("FaucetUp", (-2.2, 2.82, 1.18), (-2.2, 2.82, 1.62), 0.035, steel)
    limb("FaucetArm", (-2.2, 2.82, 1.62), (-2.2, 2.5, 1.62), 0.03, steel)
    box("Hob", (0.55, 2.52, 1.19), (1.15, 0.85, 0.03), dark)
    for dx in (-0.28, 0.28):
        for dy in (-0.2, 0.2):
            cyl("Burner", (0.55 + dx, 2.52 + dy, 1.22), 0.15, 0.025,
                mat("BurnerGrey", (0.25, 0.25, 0.27), roughness=0.6),
                seg=18)
    box("OvenFront", (0.55, 2.04, 0.55), (0.95, 0.05, 0.8), dark,
        bevel=0.02)
    box("OvenGlass", (0.55, 2.0, 0.52), (0.75, 0.04, 0.5),
        mat("OvenGlass", (0.10, 0.13, 0.18), roughness=0.15))
    # Fridge.
    box("Fridge", (2.75, 2.5, 1.15), (1.05, 0.95, 2.3), steel, bevel=0.04)
    box("FridgeSplit", (2.75, 2.0, 1.55), (0.95, 0.04, 0.04), dark)
    limb("FridgeHandle", (2.32, 1.98, 0.9), (2.32, 1.98, 1.45), 0.03, dark)
    # Island + stools + pendants + fruit bowl.
    box("Island", (-0.4, 0.1, 0.55), (2.9, 1.05, 1.1), cabinet,
        bevel=0.03)
    box("IslandTop", (-0.4, 0.1, 1.14), (3.1, 1.25, 0.09), counter,
        bevel=0.02)
    for sx in (-1.35, -0.4, 0.55):
        cyl("StoolSeat", (sx, -0.95, 0.82), 0.3, 0.09,
            mat("StoolWood", WOOD, roughness=0.65), seg=18)
        cyl("StoolLeg", (sx, -0.95, 0.4), 0.045, 0.78, dark, seg=10)
        cyl("StoolBase", (sx, -0.95, 0.04), 0.24, 0.06, dark, seg=16)
    for sx in (-1.25, 0.45):
        limb("PendantCord", (sx, 0.1, 3.4), (sx, 0.1, 2.35), 0.018, dark)
        cone("PendantShade", (sx, 0.1, 2.2), 0.3, 0.34,
             mat("PendantGold", GOLD, metallic=0.75, roughness=0.35),
             seg=18)
        ball("PendantBulb", (sx, 0.1, 2.02), 0.09,
             mat("BulbGlow", (1, 0.92, 0.75), emission=(1, 0.88, 0.62),
                 emission_strength=2.2), seg=12, rings=8)
    cyl("FruitBowl", (-0.4, 0.1, 1.26), 0.34, 0.16,
        mat("BowlWhite", WARM_WHITE, roughness=0.35), r_top=0.42, seg=20)
    for i, (dx, dy, col) in enumerate(((-0.14, 0, (0.85, 0.45, 0.15)),
                                       (0.13, 0.08, (0.75, 0.20, 0.18)),
                                       (0, -0.14, (0.55, 0.72, 0.30)))):
        ball("Fruit", (-0.4 + dx, 0.1 + dy, 1.42), 0.13,
             mat("Fruit%d" % i, col, roughness=0.5), seg=14, rings=9)


def _build_city():
    ground = mat("CityGround", (0.55, 0.60, 0.55), roughness=1.0)
    road = mat("Asphalt", (0.16, 0.16, 0.18), roughness=0.95)
    walk = mat("Sidewalk", (0.72, 0.71, 0.68), roughness=0.95)
    line = mat("RoadLine", (0.95, 0.93, 0.85), roughness=0.8)
    win = mat("WindowGlow", (0.95, 0.82, 0.55), roughness=0.3,
              emission=(1.0, 0.80, 0.45), emission_strength=0.85)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.32, 0.52, 0.34), roughness=0.95)
    box("Ground", (0, 0, -0.08), (15, 13, 0.16), ground)
    box("RoadH", (0, -0.6, 0.02), (15, 2.2, 0.06), road)
    box("RoadV", (1.8, 0, 0.02), (2.2, 13, 0.06), road)
    box("SidewalkH", (0, 0.85, 0.03), (15, 0.7, 0.07), walk)
    for i in range(7):                       # dashed centre lines
        box("Dash", (-5.6 + i * 1.85, -0.6, 0.06), (0.85, 0.14, 0.02), line)
    # Buildings: varied heights/colours, glowing window strips, roof caps.
    specs = [(-5.2, 3.4, 2.4, 5.6, (0.72, 0.68, 0.62)),
             (-2.4, 3.6, 2.0, 4.0, DUSTY_BLUE),
             (-0.1, 3.3, 1.8, 6.4, (0.78, 0.70, 0.60)),
             (4.6, 3.5, 2.3, 4.8, SAGE),
             (6.6, 3.2, 1.7, 3.2, TERRACOTTA),
             (-4.6, -3.8, 2.2, 3.4, (0.66, 0.62, 0.70)),
             (5.4, -3.9, 2.6, 5.2, (0.60, 0.66, 0.72))]
    for i, (x, y, w, h, col) in enumerate(specs):
        box("Building", (x, y, h / 2), (w, 2.0, h),
            mat("Building%d" % i, col, roughness=0.85), bevel=0.03)
        box("RoofCap", (x, y, h + 0.09), (w + 0.18, 2.18, 0.18),
            mat("RoofDark", CHARCOAL, roughness=0.8))
        rows = max(2, int(h // 1.45))
        for r in range(rows):
            box("WindowStrip", (x, y - 1.02, 0.8 + r * 1.35),
                (w * 0.72, 0.05, 0.42), win)
    for x, y, s in ((-6.3, 1.6, 1.0), (-3.4, 1.55, 0.85), (0.2, 1.6, 1.1),
                    (3.6, 1.55, 0.9), (6.8, 1.6, 1.0)):
        tree(x, y, s, trunk, leaf, name="CityTree")
    lamp_m = mat("LampPost", CHARCOAL, roughness=0.6)
    bulb = mat("StreetGlow", (1, 0.9, 0.7), emission=(1, 0.86, 0.6),
               emission_strength=1.8)
    for x in (-5.5, -0.5, 5.2):
        limb("StreetLamp", (x, 0.55, 0), (x, 0.55, 2.3), 0.05, lamp_m)
        ball("StreetBulb", (x, 0.55, 2.42), 0.14, bulb, seg=12, rings=8)
    # One simple car on the road for life.
    paint = mat("CarPaint", (0.70, 0.25, 0.22), metallic=0.35,
                roughness=0.3)
    glass = mat("CarGlass", (0.12, 0.18, 0.26), roughness=0.12)
    tyre = mat("Tyre", (0.04, 0.04, 0.05), roughness=0.95)
    box("CityCarBody", (-3.2, -1.05, 0.42), (2.1, 0.95, 0.5), paint,
        bevel=0.12)
    box("CityCarCabin", (-3.3, -1.05, 0.85), (1.15, 0.85, 0.45), glass,
        bevel=0.12)
    for dx in (-0.68, 0.68):
        for dy in (-0.48, 0.48):
            cyl("CityCarWheel", (-3.2 + dx, -1.05 + dy, 0.26), 0.26, 0.16,
                tyre, rot=(math.pi / 2, 0, 0), seg=16)


def _build_castle():
    stone = mat("Stone", (0.62, 0.60, 0.57), roughness=0.95)
    stone_d = mat("StoneDark", (0.48, 0.46, 0.44), roughness=0.95)
    roof = mat("RoofBlue", (0.25, 0.35, 0.55), roughness=0.7)
    wood = mat("GateWood", WOOD_DARK, roughness=0.85)
    gold = mat("FlagGold", GOLD, metallic=0.5, roughness=0.45)
    win = mat("WindowGlow", (0.95, 0.80, 0.5),
              emission=(1.0, 0.78, 0.42), emission_strength=1.0)
    grass = mat("Grass", (0.38, 0.58, 0.36), roughness=1.0)
    ground_disc(7.5, grass, "GroundHill")
    cyl("Hill", (0, 0.6, 0.18), 4.4, 0.36,
        mat("HillGrass", (0.42, 0.62, 0.38), roughness=1.0),
        r_top=3.9, seg=28)
    # Keep + battlements.
    box("Keep", (0, 0.9, 2.1), (3.6, 2.6, 3.5), stone, bevel=0.04)
    for i in range(6):
        box("Battlement", (-1.55 + i * 0.62, -0.32, 4.02),
            (0.4, 0.28, 0.36), stone_d)
    box("KeepRoof", (0, 0.9, 4.05), (2.2, 1.7, 0.35), roof, bevel=0.03)
    prism("KeepRoofTop", (0, 0.9, 4.55), 2.3, 1.8, 0.75, roof)
    # Four corner towers with cone roofs and gold flags.
    for sx in (-2.15, 2.15):
        for sy in (-0.5, 2.3):
            cyl("Tower", (sx, sy, 2.2), 0.72, 4.1, stone, seg=18)
            cyl("TowerRing", (sx, sy, 4.32), 0.84, 0.28, stone_d, seg=18)
            cone("TowerRoof", (sx, sy, 5.25), 0.95, 1.6, roof, seg=18)
            limb("FlagPole", (sx, sy, 5.9), (sx, sy, 6.7), 0.035, wood)
            box("Flag", (sx + 0.3, sy, 6.5), (0.62, 0.04, 0.34), gold)
            box("TowerWindow", (sx, sy - 0.7, 3.3), (0.22, 0.08, 0.5), win)
    # Gate, door, windows, path, trees, rocks.
    box("GateArch", (0, -0.45, 1.15), (1.35, 0.3, 2.0), stone_d,
        bevel=0.05)
    box("GateDoor", (0, -0.58, 1.05), (1.05, 0.14, 1.8), wood, bevel=0.03)
    for x in (-1.15, 1.15):
        box("KeepWindow", (x, -0.43, 2.9), (0.34, 0.08, 0.72), win)
    box("Path", (0, -3.4, 0.04), (1.5, 4.6, 0.07),
        mat("PathStone", (0.76, 0.72, 0.64), roughness=1.0))
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.30, 0.52, 0.32), roughness=0.95)
    for x, y, s in ((-4.6, -1.6, 1.25), (4.7, -1.9, 1.1),
                    (-4.2, 2.6, 1.0), (4.4, 2.8, 1.3)):
        tree(x, y, s, trunk, leaf, pine=True, name="CastlePine")
    for x, y, r in ((-3.1, -3.2, 0.5), (3.3, -3.6, 0.65), (2.6, -2.6, 0.4)):
        ball("Rock", (x, y, r * 0.45), (r, r * 0.85, r * 0.6), stone_d,
             seg=12, rings=8)


def _build_house():
    grass = mat("Grass", (0.40, 0.60, 0.38), roughness=1.0)
    wall = mat("WallCream", (0.93, 0.88, 0.78), roughness=0.9)
    roof = mat("RoofTerracotta", TERRACOTTA, roughness=0.8)
    wood = mat("Wood", WOOD, roughness=0.75)
    door_m = mat("DoorSage", (0.35, 0.50, 0.42), roughness=0.7)
    pane = mat("WindowGlow", (0.90, 0.84, 0.62),
               emission=(1.0, 0.85, 0.55), emission_strength=0.8)
    ground_disc(7.0, grass, "GroundLawn")
    box("HouseWalls", (0, 0.7, 1.25), (4.4, 3.2, 2.5), wall, bevel=0.03)
    prism("Roof", (0, 0.7, 3.15), 5.1, 3.9, 1.5, roof)
    box("Chimney", (1.45, 0.9, 3.95), (0.55, 0.55, 1.1),
        mat("ChimneyBrick", (0.62, 0.38, 0.32), roughness=0.95))
    box("Door", (-0.9, -0.95, 0.95), (0.95, 0.1, 1.9), door_m, bevel=0.03)
    ball("DoorKnob", (-0.55, -1.04, 0.95), 0.06,
         mat("KnobGold", GOLD, metallic=0.85, roughness=0.3),
         seg=10, rings=7)
    for x in (0.15, 1.45):
        box("WindowFrame", (x, -0.94, 1.55), (1.05, 0.09, 1.05), wood)
        box("WindowPane", (x, -0.97, 1.55), (0.88, 0.06, 0.88), pane)
        box("WindowBar", (x, -1.0, 1.55), (0.07, 0.05, 0.88), wood)
    # Porch: slab, posts, flat roof.
    box("PorchSlab", (-0.9, -1.55, 0.1), (2.0, 1.15, 0.2),
        mat("PorchStone", (0.74, 0.70, 0.64), roughness=0.95))
    for sx in (-1.75, -0.05):
        cyl("PorchPost", (sx, -1.95, 1.15), 0.07, 2.1, wood, seg=10)
    box("PorchRoof", (-0.9, -1.6, 2.28), (2.2, 1.3, 0.12), roof,
        rot=(0.12, 0, 0), bevel=0.02)
    # Stepping-stone path, fence, tree, bushes, flowers, mailbox.
    for i in range(4):
        cyl("PathStone", (-0.9 + 0.12 * (i % 2), -2.6 - i * 0.85, 0.05),
            0.42, 0.09, mat("Stone", (0.78, 0.74, 0.67), roughness=1.0),
            seg=14)
    for i in range(7):
        box("FencePost", (-4.5 + i * 1.5, -4.6, 0.45), (0.12, 0.12, 0.9),
            wood)
    box("FenceRail", (0, -4.6, 0.62), (9.2, 0.07, 0.14), wood)
    box("FenceRailLow", (0, -4.6, 0.3), (9.2, 0.07, 0.14), wood)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.33, 0.55, 0.35), roughness=0.95)
    tree(3.6, -0.6, 1.7, trunk, leaf, name="HouseTree")
    tree(-3.9, 1.8, 1.15, trunk, leaf, pine=True, name="HousePine")
    for x, y in ((-2.5, -1.1), (1.9, -1.15), (2.6, -0.9)):
        ball("Bush", (x, y, 0.38), (0.55, 0.5, 0.42), leaf,
             seg=14, rings=9)
    cols = [(0.85, 0.45, 0.5), (0.95, 0.75, 0.35), (0.65, 0.55, 0.85)]
    for i in range(9):
        ball("Flower", (-2.9 + i * 0.62, -2.15 + 0.18 * (i % 2), 0.22),
             0.11, mat("Flower%d" % (i % 3), cols[i % 3], roughness=0.8),
             seg=10, rings=7)
    limb("MailboxPost", (1.7, -4.15, 0), (1.7, -4.15, 0.95), 0.05, wood)
    box("Mailbox", (1.7, -4.15, 1.12), (0.62, 0.42, 0.4),
        mat("MailboxBlue", DUSTY_BLUE, roughness=0.6), bevel=0.06)


def _build_character():
    skin = mat("Skin", (0.87, 0.65, 0.50), roughness=0.65)
    hair = mat("Hair", (0.16, 0.11, 0.08), roughness=0.85)
    shirt = mat("ShirtBlue", DUSTY_BLUE, roughness=0.9)
    pants = mat("Pants", (0.24, 0.26, 0.34), roughness=0.9)
    shoe = mat("Shoes", WARM_WHITE, roughness=0.6)
    dark = mat("Eyes", (0.05, 0.05, 0.06), roughness=0.35)
    ground_disc(2.6, mat("GroundDark", (0.13, 0.13, 0.15), roughness=0.85),
                "GroundPodium")
    cyl("PodiumTrim", (0, 0, 0.03), 2.62, 0.05,
        mat("TrimGold", GOLD, metallic=0.8, roughness=0.35), seg=36)
    for sx in (-0.24, 0.24):
        box("Shoe", (sx, -0.10, 0.10), (0.30, 0.55, 0.19), shoe,
            bevel=0.07)
        limb("Leg", (sx, 0, 0.18), (sx, 0, 1.28), 0.17, pants, r2=0.20)
    box("Hips", (0, 0, 1.38), (0.78, 0.48, 0.38), pants, bevel=0.12)
    ball("Torso", (0, 0, 2.05), (0.52, 0.36, 0.62), shirt,
         seg=20, rings=12)
    torus("Belt", (0, 0, 1.56), 0.46, 0.07,
          mat("BeltGold", GOLD, metallic=0.7, roughness=0.4),
          major=24, minor=8)
    # Bent arms: shoulder -> elbow -> hand.
    for side in (-1, 1):
        limb("UpperArm", (side * 0.5, 0, 2.42), (side * 0.82, -0.05, 1.95),
             0.15, shirt, r2=0.13)
        limb("Forearm", (side * 0.82, -0.05, 1.95),
             (side * 0.72, -0.28, 1.5), 0.115, skin, r2=0.10)
        ball("Hand", (side * 0.72, -0.30, 1.42), 0.14, skin,
             seg=14, rings=9)
    torus("Scarf", (0, 0, 2.62), 0.30, 0.11,
          mat("ScarfGold", GOLD, roughness=0.9), major=22, minor=9)
    ball("Head", (0, 0, 3.05), (0.42, 0.40, 0.46), skin, seg=22, rings=14)
    ball("HairCap", (0, 0.07, 3.22), (0.45, 0.43, 0.42), hair,
         seg=20, rings=12)
    for sx in (-0.16, 0.16):
        ball("Eye", (sx, -0.385, 3.10), 0.045, dark, seg=10, rings=7)
        ball("Cheek", (sx * 1.7, -0.36, 2.94), (0.09, 0.04, 0.06),
             mat("CheekPink", (0.92, 0.62, 0.58), roughness=0.8),
             seg=10, rings=7)
    ball("Nose", (0, -0.42, 2.99), 0.055, skin, seg=10, rings=7)


def _build_car():
    paint = mat("PaintTeal", (0.10, 0.42, 0.48), metallic=0.45,
                roughness=0.28)
    glass = mat("Glass", (0.10, 0.16, 0.24), metallic=0.2, roughness=0.1)
    tyre = mat("Tyre", (0.04, 0.04, 0.05), roughness=0.95)
    hub = mat("HubSilver", (0.82, 0.84, 0.87), metallic=0.9, roughness=0.25)
    chrome = mat("ChromeTrim", GOLD, metallic=0.9, roughness=0.25)
    box("GroundRoad", (0, 0, -0.07), (9.5, 6.0, 0.14),
        mat("Asphalt", (0.14, 0.14, 0.16), roughness=0.95))
    box("RoadStripe", (0, 1.9, 0.015), (9.5, 0.16, 0.03),
        mat("StripeGold", GOLD, roughness=0.7))
    box("RoadStripe2", (0, -1.9, 0.015), (9.5, 0.16, 0.03),
        mat("StripeGold", GOLD, roughness=0.7))
    # Sculpted body: lower shell, shoulder, cabin, roof, spoiler.
    box("CarBody", (0, 0, 0.62), (4.5, 1.95, 0.72), paint, bevel=0.22)
    box("CarShoulder", (-0.15, 0, 1.02), (3.9, 1.82, 0.34), paint,
        bevel=0.16)
    box("CarCabin", (-0.35, 0, 1.42), (2.35, 1.68, 0.72), glass,
        bevel=0.24)
    box("CarRoof", (-0.4, 0, 1.82), (1.9, 1.55, 0.14), paint, bevel=0.06)
    box("Spoiler", (-2.15, 0, 1.32), (0.42, 1.85, 0.1), paint,
        rot=(0, -0.18, 0), bevel=0.04)
    for sy in (-0.65, 0.65):
        box("SpoilerPost", (-2.05, sy, 1.12), (0.12, 0.12, 0.34),
            mat("PostDark", CHARCOAL, roughness=0.6))
    # Wheels with hubs.
    for dx in (-1.5, 1.5):
        for dy in (-0.98, 0.98):
            cyl("Wheel", (dx, dy, 0.46), 0.46, 0.3, tyre,
                rot=(math.pi / 2, 0, 0), seg=24)
            cyl("Hub", (dx, dy * 1.06, 0.46), 0.24, 0.32, hub,
                rot=(math.pi / 2, 0, 0), seg=18)
    # Lights, grille, mirrors, door lines, exhaust.
    head = mat("Headlight", (0.95, 0.92, 0.78),
               emission=(1.0, 0.95, 0.80), emission_strength=1.4)
    tail = mat("Taillight", (0.75, 0.12, 0.12),
               emission=(0.9, 0.10, 0.10), emission_strength=1.0)
    for sy in (-0.62, 0.62):
        box("Headlight", (2.24, sy, 0.82), (0.1, 0.55, 0.2), head,
            bevel=0.04)
        box("Taillight", (-2.24, sy, 0.86), (0.1, 0.55, 0.18), tail,
            bevel=0.04)
        box("Mirror", (0.72, sy * 1.72, 1.42), (0.3, 0.14, 0.22), paint,
            bevel=0.05)
        box("DoorLine", (-0.35, sy * 1.55, 0.78), (1.7, 0.04, 0.05),
            chrome)
    box("Grille", (2.26, 0, 0.52), (0.08, 1.15, 0.34),
        mat("GrilleDark", CHARCOAL, roughness=0.5), bevel=0.03)
    cyl("Exhaust", (-2.3, -0.55, 0.34), 0.09, 0.3, hub,
        rot=(0, math.pi / 2, 0), seg=14)


def _build_robot():
    body = mat("BodyWhite", (0.88, 0.89, 0.90), metallic=0.25,
               roughness=0.35)
    joint = mat("JointDark", (0.16, 0.17, 0.20), metallic=0.6,
                roughness=0.4)
    accent = mat("AccentGold", GOLD, metallic=0.8, roughness=0.3)
    face = mat("FaceScreen", (0.05, 0.08, 0.12), roughness=0.2)
    eye = mat("EyeGlow", (0.45, 0.90, 1.0),
              emission=(0.35, 0.85, 1.0), emission_strength=2.4)
    ground_disc(2.7, mat("GroundDark", (0.12, 0.12, 0.14), roughness=0.8),
                "GroundPodium")
    torus("PodiumRing", (0, 0, 0.05), 2.35, 0.05, accent,
          major=40, minor=8)
    for sx in (-0.42, 0.42):
        box("Foot", (sx, -0.08, 0.14), (0.52, 0.85, 0.26), joint,
            bevel=0.09)
        limb("Shin", (sx, 0, 0.28), (sx, 0, 1.05), 0.19, body, r2=0.16)
        ball("Knee", (sx, -0.05, 1.12), 0.21, accent, seg=14, rings=9)
        limb("Thigh", (sx, 0, 1.18), (sx * 0.9, 0, 1.78), 0.22, body,
             r2=0.19)
    box("Hips", (0, 0, 1.92), (1.05, 0.62, 0.42), joint, bevel=0.12)
    box("Torso", (0, 0, 2.72), (1.35, 0.8, 1.25), body, bevel=0.2)
    box("ChestPanel", (0, -0.42, 2.82), (0.85, 0.07, 0.8), face,
        bevel=0.05)
    cyl("Core", (0, -0.48, 2.82), 0.24, 0.07, eye,
        rot=(math.pi / 2, 0, 0), seg=22)
    torus("CoreRing", (0, -0.48, 2.82), 0.32, 0.045, accent,
          rot=(math.pi / 2, 0, 0), major=26, minor=8)
    for side in (-1, 1):
        ball("Shoulder", (side * 0.82, 0, 3.18), 0.30, accent,
             seg=16, rings=10)
        limb("UpperArm", (side * 0.88, 0, 3.1), (side * 1.12, -0.05, 2.45),
             0.17, body, r2=0.14)
        ball("Elbow", (side * 1.12, -0.05, 2.4), 0.17, joint,
             seg=14, rings=9)
        limb("Forearm", (side * 1.12, -0.05, 2.35),
             (side * 1.02, -0.3, 1.85), 0.15, body, r2=0.18)
        for fx in (-0.11, 0.11):
            box("Claw", (side * 1.02 + fx, -0.36, 1.66),
                (0.11, 0.16, 0.34), joint, bevel=0.03)
    cyl("Neck", (0, 0, 3.48), 0.2, 0.28, joint, seg=16)
    box("Head", (0, 0, 4.05), (1.15, 0.92, 0.92), body, bevel=0.24)
    box("Face", (0, -0.44, 4.08), (0.92, 0.08, 0.62), face, bevel=0.08)
    for sx in (-0.24, 0.24):
        ball("Eye", (sx, -0.50, 4.16), (0.10, 0.045, 0.13), eye,
             seg=12, rings=8)
        cyl("EarDisc", (sx * 2.45, 0, 4.05), 0.2, 0.12, accent,
            rot=(0, math.pi / 2, 0), seg=18)
    box("Mouth", (0, -0.50, 3.88), (0.34, 0.04, 0.06), eye)
    limb("Antenna", (0.3, 0, 4.48), (0.42, 0, 5.05), 0.035, joint)
    ball("AntennaBall", (0.44, 0, 5.14), 0.11,
         mat("AntennaGlow", GOLD, emission=GOLD, emission_strength=1.2),
         seg=12, rings=8)


def _build_airplane():
    body = mat("BodyWhite", (0.93, 0.94, 0.95), metallic=0.15,
               roughness=0.32)
    stripe = mat("StripeBlue", DUSTY_BLUE, metallic=0.2, roughness=0.4)
    gold = mat("AccentGold", GOLD, metallic=0.7, roughness=0.35)
    glass = mat("CockpitGlass", (0.08, 0.14, 0.22), roughness=0.1)
    dark = mat("EngineDark", (0.14, 0.15, 0.18), metallic=0.5,
               roughness=0.45)
    box("GroundRunway", (0, 0, -0.07), (13, 6.5, 0.14),
        mat("Runway", (0.30, 0.36, 0.42), roughness=0.9))
    for i in range(6):
        box("RunwayDash", (-5 + i * 2.0, 0, 0.015), (1.1, 0.22, 0.03),
            mat("DashWhite", WARM_WHITE, roughness=0.8))
    # Fuselage along X, nose at +X, on landing gear.
    cyl("Fuselage", (0, 0, 1.85), 0.78, 6.4, body,
        rot=(0, math.pi / 2, 0), seg=26)
    ball("Nose", (3.35, 0, 1.85), (0.95, 0.76, 0.76), body,
         seg=22, rings=14)
    cyl("TailCone", (-3.75, 0, 2.05), 0.72, 1.5, body,
        rot=(0, math.pi / 2 - 0.22, 0), r_top=0.22, seg=22)
    ball("Cockpit", (3.55, 0, 2.28), (0.62, 0.58, 0.42), glass,
         seg=18, rings=11)
    cyl("Stripe", (0.2, 0, 1.62), 0.80, 5.6, stripe,
        rot=(0, math.pi / 2, 0), seg=26)
    win = mat("WindowGlow", (0.75, 0.88, 1.0),
              emission=(0.65, 0.82, 1.0), emission_strength=0.9)
    for i in range(8):
        for sy in (-0.79, 0.79):
            ball("Window", (2.35 - i * 0.62, sy, 2.12),
                 (0.13, 0.035, 0.15), win, seg=10, rings=7)
    # Swept wings + engines.
    for side in (-1, 1):
        box("Wing", (-0.35, side * 2.15, 1.55), (1.9, 3.1, 0.16), body,
            rot=(0, 0, side * 0.30), bevel=0.05)
        box("WingTip", (-1.15, side * 3.55, 1.72), (0.8, 0.14, 0.55),
            gold, rot=(0, 0, side * 0.30), bevel=0.04)
        cyl("Engine", (0.55, side * 1.85, 1.08), 0.42, 1.25, body,
            rot=(0, math.pi / 2, 0), seg=20)
        cyl("EngineIntake", (1.2, side * 1.85, 1.08), 0.34, 0.08, dark,
            rot=(0, math.pi / 2, 0), seg=20)
        limb("GearLeg", (0.1, side * 0.85, 1.15), (0.1, side * 0.95, 0.35),
             0.07, dark)
        cyl("GearWheel", (0.1, side * 0.98, 0.3), 0.3, 0.2,
            mat("Tyre", (0.05, 0.05, 0.06), roughness=0.95),
            rot=(math.pi / 2, 0, 0), seg=18)
    limb("NoseGear", (2.9, 0, 1.2), (2.9, 0, 0.32), 0.06, dark)
    cyl("NoseWheel", (2.9, 0, 0.27), 0.27, 0.16,
        mat("Tyre", (0.05, 0.05, 0.06), roughness=0.95),
        rot=(math.pi / 2, 0, 0), seg=18)
    # Tail fin + stabilisers.
    box("TailFin", (-4.15, 0, 3.15), (1.25, 0.14, 1.65), stripe,
        rot=(0, 0.32, 0), bevel=0.05)
    ball("TailLogo", (-4.3, -0.1, 3.35), (0.34, 0.05, 0.34), gold,
         seg=16, rings=10)
    for side in (-1, 1):
        box("Stabiliser", (-4.25, side * 0.95, 2.45), (0.95, 1.55, 0.12),
            body, rot=(0, 0, side * 0.25), bevel=0.04)


def _build_bottle():
    glass = mat("GlassAmber", (0.85, 0.62, 0.30), metallic=0.1,
                roughness=0.08, alpha=0.55)
    liquid = mat("Liquid", (0.78, 0.45, 0.14), roughness=0.2,
                 emission=(0.55, 0.28, 0.05), emission_strength=0.25)
    gold = mat("GoldMetal", GOLD, metallic=0.95, roughness=0.22)
    dark = mat("GroundDark", (0.09, 0.09, 0.11), roughness=0.35)
    ground_disc(3.4, dark, "GroundStudio")
    cyl("Podium", (0, 0, 0.28), 1.55, 0.56,
        mat("PodiumStone", (0.16, 0.16, 0.19), roughness=0.4), seg=36)
    torus("PodiumTrim", (0, 0, 0.57), 1.55, 0.045, gold,
          major=44, minor=8)
    # Perfume bottle: liquid core, glass shell, shoulder, neck, cap, label.
    box("LiquidCore", (0, 0, 1.45), (1.28, 0.72, 1.62), liquid,
        bevel=0.16)
    box("BottleGlass", (0, 0, 1.52), (1.48, 0.88, 1.85), glass,
        bevel=0.2)
    cyl("Shoulder", (0, 0, 2.58), 0.52, 0.34, glass, r_top=0.30, seg=24)
    cyl("NeckRing", (0, 0, 2.82), 0.33, 0.18, gold, seg=24)
    box("Cap", (0, 0, 3.32), (0.78, 0.78, 0.85), gold, bevel=0.1)
    box("CapStripe", (0, -0.40, 3.32), (0.5, 0.04, 0.55),
        mat("CapDark", CHARCOAL, roughness=0.4))
    box("Label", (0, -0.47, 1.55), (0.95, 0.05, 0.85),
        mat("LabelCream", (0.96, 0.93, 0.86), roughness=0.6), bevel=0.02)
    box("LabelLine", (0, -0.51, 1.72), (0.62, 0.03, 0.09), gold)
    box("LabelLine2", (0, -0.51, 1.45), (0.45, 0.03, 0.06),
        mat("LabelText", (0.35, 0.30, 0.24), roughness=0.7))
    # Decorative gold spheres + backdrop arc.
    for x, y, r in ((-2.1, 0.7, 0.42), (2.15, 0.55, 0.55),
                    (1.75, -1.15, 0.3)):
        ball("GoldSphere", (x, y, r), r, gold, seg=20, rings=12)
    torus("BackdropArc", (0, 1.15, 0.1), 2.9, 0.07,
          mat("ArcGlow", GOLD, emission=GOLD, emission_strength=0.7),
          rot=(math.pi / 2, 0, 0), arc=180, start=0, major=40, minor=8)


def _build_headphones():
    shell = mat("ShellCharcoal", (0.13, 0.13, 0.16), metallic=0.35,
                roughness=0.38)
    cushion = mat("Cushion", (0.20, 0.20, 0.24), roughness=0.95)
    gold = mat("AccentGold", GOLD, metallic=0.9, roughness=0.28)
    ground_disc(3.1, mat("GroundDark", (0.11, 0.11, 0.13), roughness=0.5),
                "GroundStudio")
    # Display stand.
    cyl("StandBase", (0, 0, 0.09), 0.95, 0.18, shell, seg=30)
    torus("StandTrim", (0, 0, 0.19), 0.95, 0.04, gold, major=36, minor=8)
    limb("StandPole", (0, 0.45, 0.15), (0, 0.45, 2.95), 0.07, shell)
    ball("StandKnob", (0, 0.3, 3.02), (0.55, 0.34, 0.16), cushion,
         seg=16, rings=10)
    # Headband: open torus arc in the XZ plane (cups on the X axis,
    # facing the camera), padded top, gold stripe.
    torus("Headband", (0, 0, 1.55), 1.42, 0.13, shell,
          rot=(math.pi / 2, 0, 0), arc=192, start=-6, major=40, minor=10)
    torus("HeadbandPad", (0, 0, 1.55), 1.33, 0.15, cushion,
          rot=(math.pi / 2, 0, 0), arc=104, start=38, major=30, minor=10)
    torus("HeadbandStripe", (0, 0, 1.55), 1.57, 0.045, gold,
          rot=(math.pi / 2, 0, 0), arc=192, start=-6, major=40, minor=8)
    # Ear cups: shell, cushion ring, gold cap, yoke arms.
    for side in (-1, 1):
        x = side * 1.42
        limb("Yoke", (x, 0, 1.72), (x, 0, 1.42), 0.06, gold)
        cyl("EarCup", (x, 0, 1.28), 0.62, 0.42, shell,
            rot=(0, math.pi / 2, 0), seg=26)
        torus("EarCushion", (x - side * 0.24, 0, 1.28), 0.44, 0.17,
              cushion, rot=(0, math.pi / 2, 0), major=28, minor=10)
        cyl("EarCap", (x + side * 0.24, 0, 1.28), 0.4, 0.08, gold,
            rot=(0, math.pi / 2, 0), seg=24)
        ball("EarLogo", (x + side * 0.30, 0, 1.28), (0.04, 0.16, 0.16),
             shell, seg=14, rings=9)


def _build_logo():
    gold = mat("LogoGold", GOLD, metallic=0.95, roughness=0.24)
    dark = mat("GroundDark", (0.07, 0.07, 0.09), roughness=0.3)
    panel = mat("PanelDark", (0.11, 0.11, 0.14), metallic=0.3,
                roughness=0.45)
    ground_disc(4.2, dark, "GroundStudio")
    torus("GroundRing", (0, 0, 0.04), 3.5, 0.05,
          mat("RingGlow", GOLD, emission=GOLD, emission_strength=0.9),
          major=48, minor=8)
    box("BackdropPanel", (0, 0.85, 1.9), (5.6, 0.22, 3.8), panel,
        bevel=0.08)
    box("PanelTrim", (0, 0.72, 3.82), (5.6, 0.1, 0.09), gold)
    # Rotated gold cube mark above the wordmark.
    box("LogoCube", (0, 0.35, 3.05), (0.85, 0.85, 0.85), gold,
        rot=(0.6, 0, 0.785), bevel=0.09)
    torus("LogoRing", (0, 0.3, 3.05), 0.85, 0.06, gold,
          rot=(0.5, 0.3, 0), major=36, minor=8)
    # Extruded 3D text (Latin wordmark; Arabic font shaping is not
    # available for FONT objects, so the brand stays "FORGE 3D").
    try:
        curve = bpy.data.curves.new("LogoText", "FONT")
        curve.body = "FORGE 3D"
        curve.align_x = "CENTER"
        curve.align_y = "CENTER"
        curve.size = 1.05
        curve.extrude = 0.16
        curve.bevel_depth = 0.025
        curve.bevel_resolution = 2
        text_obj = bpy.data.objects.new("LogoText", curve)
        text_obj.location = (0, 0.45, 1.55)
        text_obj.rotation_euler = (math.pi / 2, 0, 0)
        _link(text_obj)
        _finish(text_obj, gold)
    except Exception as exc:
        print("Forge Scenes: logo text skipped:", exc)
        box("LogoBar", (0, 0.45, 1.55), (3.6, 0.3, 0.7), gold, bevel=0.08)
    box("TaglineBar", (0, 0.55, 0.78), (2.6, 0.14, 0.16), gold,
        bevel=0.04)
    for sx in (-2.55, 2.55):
        box("LightStrip", (sx, 0.6, 1.9), (0.09, 0.09, 3.3),
            mat("StripGlow", GOLD, emission=GOLD, emission_strength=1.5))


def _cloud(x, y, z, scale, material):
    ball("Cloud", (x, y, z), (1.15 * scale, 0.62 * scale, 0.42 * scale),
         material, seg=16, rings=10)
    ball("CloudPuff", (x + 0.75 * scale, y, z + 0.18 * scale),
         (0.72 * scale, 0.5 * scale, 0.38 * scale), material,
         seg=14, rings=9)


def _build_lake_forest():
    grass = mat("Grass", (0.36, 0.56, 0.34), roughness=1.0)
    sand = mat("Sand", (0.88, 0.78, 0.56), roughness=1.0)
    water = mat("LakeWater", (0.14, 0.44, 0.68), metallic=0.1,
                roughness=0.12, alpha=0.92)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    pine = mat("PineLeaf", (0.20, 0.42, 0.28), roughness=0.95)
    leaf = mat("Leaf", (0.34, 0.56, 0.34), roughness=0.95)
    rock = mat("Rock", (0.55, 0.55, 0.53), roughness=0.95)
    cloud_m = mat("CloudWhite", (0.97, 0.97, 0.98), roughness=1.0)
    ground_disc(9.0, grass, "GroundMeadow")
    cyl("LakeSand", (1.1, -1.7, 0.03), 3.6, 0.09, sand, seg=36)
    cyl("Lake", (1.1, -1.7, 0.09), 3.25, 0.09, water, seg=36)
    ball("LakeShine", (0.2, -2.3, 0.15), (1.15, 0.4, 0.03),
         mat("WaterShine", (0.75, 0.88, 0.98), roughness=0.15,
             emission=(0.5, 0.7, 0.9), emission_strength=0.35),
         seg=16, rings=8)
    # Distant mountains with snow caps.
    mtn = mat("Mountain", (0.45, 0.52, 0.62), roughness=1.0)
    snow = mat("Snow", (0.96, 0.97, 0.99), roughness=0.85)
    for x, y, r, h in ((-5.6, 5.2, 2.9, 4.6), (0.4, 6.4, 3.6, 5.8),
                       (5.8, 5.0, 2.6, 4.0)):
        cone("Mountain", (x, y, h / 2), r, h, mtn, seg=9)
        cone("SnowCap", (x, y, h - h * 0.16), r * 0.34, h * 0.32, snow,
             seg=9)
    for x, y, s in ((-4.8, 1.4, 1.5), (-3.4, 3.1, 1.25), (4.9, 1.8, 1.45),
                    (3.9, 3.4, 1.2), (-5.6, -1.8, 1.3), (6.0, -0.9, 1.15)):
        tree(x, y, s, trunk, pine, pine=True, name="LakePine")
    tree(-2.7, -0.6, 1.35, trunk, leaf, name="LakeTree")
    for x, y, r in ((-1.9, -3.4, 0.55), (4.3, -3.1, 0.7), (-3.6, -2.4, 0.4)):
        ball("Rock", (x, y, r * 0.45), (r, r * 0.85, r * 0.6), rock,
             seg=12, rings=8)
    reed = mat("Reed", (0.42, 0.60, 0.34), roughness=1.0)
    for i, (x, y) in enumerate(((-1.7, -1.2), (-1.45, -1.9), (3.9, -0.8),
                                (4.15, -1.5), (0.6, -4.6))):
        cone("Reed", (x, y, 0.5), 0.09, 1.0, reed, seg=8)
    _cloud(-4.4, 4.6, 6.6, 1.15, cloud_m)
    _cloud(3.8, 5.2, 7.4, 1.4, cloud_m)


def _build_mountains():
    grass = mat("Grass", (0.40, 0.58, 0.38), roughness=1.0)
    mtn = mat("Mountain", (0.48, 0.54, 0.64), roughness=1.0)
    mtn2 = mat("MountainWarm", (0.56, 0.54, 0.56), roughness=1.0)
    snow = mat("Snow", (0.96, 0.97, 0.99), roughness=0.85)
    water = mat("LakeWater", (0.16, 0.46, 0.70), metallic=0.15,
                roughness=0.1, alpha=0.94)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    pine = mat("PineLeaf", (0.22, 0.44, 0.30), roughness=0.95)
    cloud_m = mat("CloudWhite", (0.97, 0.97, 0.98), roughness=1.0)
    ground_disc(10.5, grass, "GroundValley")
    # Three faceted peaks (low segment count = stylised flat facets).
    for x, y, r, h, m in ((-4.6, 3.6, 3.6, 6.2, mtn2),
                          (0.3, 4.8, 4.4, 8.0, mtn),
                          (5.0, 3.4, 3.3, 5.6, mtn2)):
        cone("Peak", (x, y, h / 2), r, h, m, seg=8)
        cone("SnowCap", (x, y, h - h * 0.15), r * 0.32, h * 0.3, snow,
             seg=8)
    cyl("Lake", (0.2, -3.3, 0.07), 3.9, 0.12, water, seg=36)
    ball("LakeShine", (-0.9, -3.9, 0.15), (1.4, 0.45, 0.03),
         mat("WaterShine", (0.78, 0.90, 0.99), roughness=0.15,
             emission=(0.5, 0.7, 0.9), emission_strength=0.35),
         seg=16, rings=8)
    for x, y, s in ((-5.4, -0.6, 1.5), (-4.2, 0.9, 1.2), (5.6, -0.4, 1.45),
                    (4.5, 1.1, 1.15), (-6.3, -2.6, 1.1), (6.5, -2.8, 1.25)):
        tree(x, y, s, trunk, pine, pine=True, name="ValleyPine")
    # Tiny lakeside cabin.
    box("Cabin", (-3.1, -2.9, 0.62), (1.7, 1.35, 1.25),
        mat("CabinWood", WOOD, roughness=0.85), bevel=0.03)
    prism("CabinRoof", (-3.1, -2.9, 1.62), 2.0, 1.7, 0.8,
          mat("CabinRoof", TERRACOTTA, roughness=0.85))
    box("CabinDoor", (-3.1, -3.6, 0.55), (0.5, 0.07, 1.0),
        mat("CabinDoor", WOOD_DARK, roughness=0.9))
    box("CabinWindow", (-2.45, -3.6, 0.85), (0.42, 0.07, 0.42),
        mat("CabinGlow", (0.95, 0.82, 0.55),
            emission=(1.0, 0.82, 0.5), emission_strength=1.0))
    _cloud(-5.2, 3.4, 8.2, 1.25, cloud_m)
    _cloud(4.6, 4.2, 9.0, 1.5, cloud_m)
    _cloud(0.2, 6.0, 10.2, 1.1, cloud_m)


def _build_garden():
    grass = mat("Grass", (0.38, 0.60, 0.36), roughness=1.0)
    trunk_m = mat("Trunk", (0.36, 0.24, 0.15), roughness=1.0)
    leaf = mat("Leaf", (0.32, 0.56, 0.34), roughness=0.95)
    leaf2 = mat("LeafLight", (0.45, 0.66, 0.38), roughness=0.95)
    wood = mat("BenchWood", WOOD, roughness=0.8)
    soil = mat("Soil", (0.30, 0.21, 0.14), roughness=1.0)
    ground_disc(7.2, grass, "GroundGarden")
    # Hero tree: tapered trunk, three branches, layered canopy.
    cyl("TreeTrunk", (-1.6, 0.9, 1.25), 0.34, 2.5, trunk_m, r_top=0.20,
        seg=14)
    limb("BranchL", (-1.6, 0.9, 2.3), (-2.7, 0.7, 3.3), 0.13, trunk_m,
         r2=0.07)
    limb("BranchR", (-1.6, 0.9, 2.4), (-0.55, 0.75, 3.45), 0.13, trunk_m,
         r2=0.07)
    limb("BranchC", (-1.6, 0.9, 2.5), (-1.55, 1.15, 3.8), 0.12, trunk_m,
         r2=0.06)
    for x, y, z, r, m in ((-1.6, 0.9, 4.15, 1.45, leaf),
                          (-2.75, 0.7, 3.6, 0.95, leaf2),
                          (-0.5, 0.75, 3.75, 1.0, leaf),
                          (-1.7, 0.15, 3.55, 0.9, leaf2),
                          (-1.45, 1.65, 3.7, 0.85, leaf)):
        ball("Canopy", (x, y, z), (r, r * 0.9, r * 0.82), m,
             seg=18, rings=11)
    # Swing hanging from the right branch.
    for dx in (-0.32, 0.32):
        limb("SwingRope", (-0.55 + dx, 0.55, 3.35),
             (-0.55 + dx, 0.55, 1.55), 0.025,
             mat("Rope", (0.75, 0.68, 0.55), roughness=1.0))
    box("SwingSeat", (-0.55, 0.55, 1.48), (0.95, 0.42, 0.09), wood,
        bevel=0.02)
    # Bench.
    for i in range(3):
        box("BenchSlat", (2.3, -0.7 + i * 0.24, 0.72), (1.9, 0.18, 0.07),
            wood)
        box("BenchBack", (2.3, -0.08, 1.05 + i * 0.26), (1.9, 0.07, 0.18),
            wood, rot=(-0.15, 0, 0))
    for sx in (1.55, 3.05):
        box("BenchLeg", (sx, -0.45, 0.35), (0.12, 0.65, 0.7),
            mat("BenchIron", CHARCOAL, roughness=0.6))
    # Flower beds + flowers, stone path, bushes, birdhouse, fence.
    cols = [(0.88, 0.45, 0.52), (0.96, 0.76, 0.34), (0.68, 0.56, 0.88),
            (0.95, 0.60, 0.35)]
    for bx, by in ((-3.4, -2.3), (3.3, -2.5)):
        cyl("FlowerBed", (bx, by, 0.1), 1.25, 0.2, soil, seg=22)
        for i in range(6):
            a = i * 2.4
            fx = bx + 0.75 * math.cos(a)
            fy = by + 0.75 * math.sin(a)
            limb("Stem", (fx, fy, 0.18), (fx, fy, 0.52), 0.025, leaf)
            ball("Flower", (fx, fy, 0.62), 0.14,
                 mat("Flower%d" % (i % 4), cols[i % 4], roughness=0.8),
                 seg=10, rings=7)
    for i in range(5):
        cyl("PathStone", (0.35 * math.sin(i * 1.2), -4.6 + i * 0.95, 0.05),
            0.48, 0.09, mat("Stone", (0.79, 0.75, 0.68), roughness=1.0),
            seg=14)
    for x, y, r in ((4.3, 1.6, 0.8), (-4.5, 0.8, 0.7), (3.6, 3.2, 0.9)):
        ball("Bush", (x, y, r * 0.62), (r, r * 0.9, r * 0.72), leaf2,
             seg=16, rings=10)
    limb("BirdhousePole", (4.0, -0.9, 0), (4.0, -0.9, 1.7), 0.055, wood)
    box("Birdhouse", (4.0, -0.9, 2.0), (0.55, 0.55, 0.62),
        mat("BirdhouseBlue", DUSTY_BLUE, roughness=0.8), bevel=0.03)
    prism("BirdhouseRoof", (4.0, -0.9, 2.48), 0.72, 0.72, 0.36,
          mat("BirdhouseRoof", TERRACOTTA, roughness=0.85))
    ball("Birdhole", (4.0, -1.2, 2.08), (0.11, 0.04, 0.11),
         mat("HoleDark", CHARCOAL, roughness=0.9), seg=10, rings=7)
    for i in range(7):
        box("FencePost", (-4.5 + i * 1.5, 4.35, 0.5), (0.13, 0.13, 1.0),
            wood)
    box("FenceRail", (0, 4.35, 0.72), (10.8, 0.07, 0.15), wood)
    box("FenceRailLow", (0, 4.35, 0.35), (10.8, 0.07, 0.15), wood)


# ------------------------------------------------- v14 shared helpers
def _anim_spin(obj, frames=96, axis="Z"):
    """Ready one-turn spin keyframes (object stays at its start pose)."""
    try:
        idx = "XYZ".index(axis)
        start = list(obj.rotation_euler)
        obj.rotation_euler = start
        obj.keyframe_insert(data_path="rotation_euler", index=idx, frame=1)
        end = list(start)
        end[idx] += 2 * math.pi
        obj.rotation_euler = end
        obj.keyframe_insert(data_path="rotation_euler", index=idx,
                            frame=frames + 1)
        obj.rotation_euler = start
    except Exception:
        pass
    return obj


def _anim_bob(obj, height=0.25, frames=48):
    """Ready float up/down keyframes."""
    try:
        loc = tuple(obj.location)
        for frame, dz in ((1, 0.0), (frames // 2 + 1, height),
                          (frames + 1, 0.0)):
            obj.location = (loc[0], loc[1], loc[2] + dz)
            obj.keyframe_insert(data_path="location", frame=frame)
        obj.location = loc
    except Exception:
        pass
    return obj


def _anim_pulse(obj, amount=0.12, frames=48):
    """Ready gentle scale pulse keyframes."""
    try:
        base = tuple(obj.scale)
        for frame, f in ((1, 1.0), (frames // 2 + 1, 1.0 + amount),
                         (frames + 1, 1.0)):
            obj.scale = tuple(v * f for v in base)
            obj.keyframe_insert(data_path="scale", frame=frame)
        obj.scale = base
    except Exception:
        pass
    return obj


def _room_shell(wall_color=(0.88, 0.85, 0.79),
                floor_color=(0.55, 0.40, 0.27), width=7.2, depth=6.2,
                height=3.4):
    floor = mat("RoomFloor", floor_color, roughness=0.75)
    wall = mat("RoomWall", wall_color, roughness=0.95)
    box("Floor", (0, 0, -0.05), (width, depth, 0.1), floor)
    box("BackWall", (0, depth / 2, height / 2), (width, 0.12, height), wall)
    box("SideWall", (-width / 2, 0, height / 2), (0.12, depth, height), wall)
    return floor, wall


def _podium(radius=2.6, color=(0.11, 0.11, 0.13), trim=True):
    ground_disc(radius + 0.9, mat("GroundStudio", color, roughness=0.45),
                "GroundStudio")
    cyl("Podium", (0, 0, 0.16), radius, 0.32,
        mat("PodiumStone", (0.16, 0.16, 0.19), roughness=0.4), seg=36)
    if trim:
        torus("PodiumTrim", (0, 0, 0.33), radius, 0.04,
              mat("TrimGold", GOLD, metallic=0.9, roughness=0.28),
              major=44, minor=8)


def _text3d(body, loc, size, material):
    """Extruded Latin wordmark for logo templates (guarded)."""
    try:
        curve = bpy.data.curves.new("LogoText", "FONT")
        curve.body = body
        curve.align_x = "CENTER"
        curve.align_y = "CENTER"
        curve.size = size
        curve.extrude = 0.14
        curve.bevel_depth = 0.02
        curve.bevel_resolution = 2
        obj = bpy.data.objects.new("LogoText", curve)
        obj.location = loc
        obj.rotation_euler = (math.pi / 2, 0, 0)
        _link(obj)
        return _finish(obj, material)
    except Exception:
        return box("LogoBar", loc, (3.2, 0.28, 0.62), material, bevel=0.07)


def _logo_base(word, accent=GOLD):
    gold = mat("LogoAccent", accent, metallic=0.9, roughness=0.26)
    ground_disc(4.2, mat("GroundDark", (0.07, 0.07, 0.09), roughness=0.3),
                "GroundStudio")
    torus("GroundRing", (0, 0, 0.04), 3.5, 0.05,
          mat("RingGlow", accent, emission=accent, emission_strength=0.9),
          major=48, minor=8)
    box("BackdropPanel", (0, 0.85, 1.9), (5.6, 0.22, 3.8),
        mat("PanelDark", (0.11, 0.11, 0.14), metallic=0.3, roughness=0.45),
        bevel=0.08)
    box("PanelTrim", (0, 0.72, 3.82), (5.6, 0.1, 0.09), gold)
    _text3d(word, (0, 0.45, 1.35), 0.92, gold)
    box("TaglineBar", (0, 0.55, 0.68), (2.4, 0.14, 0.15), gold, bevel=0.04)
    for sx in (-2.55, 2.55):
        box("LightStrip", (sx, 0.6, 1.9), (0.09, 0.09, 3.3),
            mat("StripGlow", accent, emission=accent,
                emission_strength=1.5))
    return gold


def _triangle_plate(name, loc, width, height, depth, material,
                    rot=(0, 0, 0)):
    """Flat extruded triangle in the XZ plane, apex toward +X."""
    x, y, z = width / 2, depth / 2, height / 2
    verts = [(-x, -y, -z), (-x, -y, z), (x, -y, 0),
             (-x, y, -z), (-x, y, z), (x, y, 0)]
    faces = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3),
             (1, 2, 5, 4), (2, 0, 3, 5)]
    return _mesh_obj(name, verts, faces, loc, rot, material, bevel=0.02)


def _heart(loc, scale, material):
    parts = []
    for sx in (-0.34, 0.34):
        parts.append(ball("HeartLobe", (loc[0] + sx * scale, loc[1],
                                        loc[2] + 0.30 * scale),
                          (0.42 * scale, 0.30 * scale, 0.42 * scale),
                          material, seg=18, rings=11))
    parts.append(box("HeartPoint", (loc[0], loc[1], loc[2] - 0.18 * scale),
                     (0.92 * scale, 0.55 * scale, 0.92 * scale), material,
                     rot=(0, 0, math.pi / 4), bevel=0.10 * scale))
    return parts


def _palm(x, y, scale, trunk_m, leaf_m, name="Palm"):
    top = (x + 0.55 * scale, y, 2.6 * scale)
    limb(name + "Trunk", (x, y, 0), (x + 0.25 * scale, y, 1.4 * scale),
         0.13 * scale, trunk_m, r2=0.10 * scale)
    limb(name + "TrunkTop", (x + 0.25 * scale, y, 1.4 * scale), top,
         0.10 * scale, trunk_m, r2=0.07 * scale)
    for i in range(6):
        a = i * math.pi / 3
        end = (top[0] + 1.25 * scale * math.cos(a),
               top[1] + 1.25 * scale * math.sin(a), top[2] - 0.45 * scale)
        limb(name + "Frond", top, end, 0.16 * scale, leaf_m,
             r2=0.03 * scale, seg=8)
    ball(name + "Coconuts", (top[0], top[1], top[2] - 0.22 * scale),
         0.20 * scale, trunk_m, seg=12, rings=8)


# ======================================================= v14 rooms
def _build_bedroom():
    _room_shell((0.87, 0.84, 0.80), (0.58, 0.44, 0.31))
    wood = mat("WoodDark", WOOD_DARK, roughness=0.7)
    linen = mat("Linen", WARM_WHITE, roughness=0.95)
    blanket = mat("BlanketBlue", DUSTY_BLUE, roughness=0.95)
    gold = mat("AccentGold", GOLD, metallic=0.7, roughness=0.4)
    box("Rug", (-0.4, 0.2, 0.03), (4.4, 3.4, 0.05),
        mat("Rug", (0.78, 0.73, 0.66), roughness=1.0), bevel=0.02)
    box("WindowPane", (2.0, 3.02, 2.0), (1.8, 0.06, 1.7),
        mat("WindowGlow", (0.85, 0.90, 0.95),
            emission=(0.75, 0.85, 1.0), emission_strength=0.7))
    box("WindowBarV", (2.0, 2.98, 2.0), (0.07, 0.08, 1.7), wood)
    box("WindowBarH", (2.0, 2.98, 2.0), (1.8, 0.08, 0.07), wood)
    box("Headboard", (-1.1, 2.75, 1.05), (3.0, 0.22, 1.7), wood, bevel=0.06)
    box("BedFrame", (-1.1, 1.35, 0.38), (3.0, 2.9, 0.5), wood, bevel=0.05)
    box("Mattress", (-1.1, 1.32, 0.78), (2.85, 2.75, 0.34), linen,
        bevel=0.10, subdiv=1)
    box("Blanket", (-1.1, 0.85, 0.98), (2.9, 1.85, 0.20), blanket,
        bevel=0.10, subdiv=1)
    box("BlanketStripe", (-1.1, 0.05, 1.02), (2.9, 0.28, 0.22),
        mat("StripeGold", GOLD, roughness=0.9), bevel=0.06)
    for sx in (-1.85, -0.35):
        box("Pillow", (sx, 2.35, 1.08), (1.15, 0.72, 0.26), linen,
            rot=(-0.18, 0, 0), bevel=0.12, subdiv=1)
    for sx in (-3.05, 0.85):
        box("Nightstand", (sx, 2.55, 0.42), (0.75, 0.7, 0.84), wood,
            bevel=0.03)
        cyl("LampBase", (sx, 2.55, 0.92), 0.16, 0.08, gold, seg=14)
        limb("LampPole", (sx, 2.55, 0.95), (sx, 2.55, 1.45), 0.03, gold)
        cone("LampShade", (sx, 2.55, 1.58), 0.30, 0.38,
             mat("Shade", (0.96, 0.89, 0.74),
                 emission=(1.0, 0.86, 0.62), emission_strength=0.7), seg=16)
    box("Wardrobe", (2.95, 1.4, 1.35), (1.15, 2.6, 2.7),
        mat("WardrobeWood", WOOD, roughness=0.65), bevel=0.03)
    for sy in (0.78, 2.02):
        box("WardrobeDoor", (2.35, sy, 1.35), (0.05, 1.12, 2.45),
            mat("WardrobeDoor", (0.55, 0.40, 0.26), roughness=0.65))
        limb("WardrobeHandle", (2.30, sy + 0.42, 1.0),
             (2.30, sy + 0.42, 1.6), 0.03, gold)
    box("Bench", (-1.1, -0.55, 0.42), (2.4, 0.55, 0.28),
        mat("BenchSage", SAGE, roughness=0.95), bevel=0.08, subdiv=1)
    cyl("PlantPot", (2.9, -1.9, 0.3), 0.34, 0.6,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.42, seg=16)
    ball("PlantTop", (2.9, -1.9, 1.35), (0.58, 0.58, 0.72),
         mat("PlantLeaf", (0.30, 0.50, 0.32), roughness=0.9),
         seg=16, rings=10)


def _build_bathroom():
    _room_shell((0.84, 0.89, 0.90), (0.76, 0.80, 0.82))
    ceramic = mat("Ceramic", (0.96, 0.97, 0.98), roughness=0.22)
    steel = mat("Steel", (0.78, 0.80, 0.83), metallic=0.9, roughness=0.28)
    glass = mat("Glass", (0.72, 0.86, 0.94), roughness=0.08, alpha=0.35)
    wood = mat("Wood", WOOD, roughness=0.65)
    box("TileStripe", (0, 3.02, 1.15), (7.2, 0.05, 0.28),
        mat("TileBlue", DUSTY_BLUE, roughness=0.4))
    # Freestanding tub with water and faucet.
    box("Tub", (-1.7, 1.55, 0.52), (3.1, 1.45, 0.95), ceramic, bevel=0.28)
    box("TubWater", (-1.7, 1.55, 0.94), (2.75, 1.12, 0.10),
        mat("Water", (0.35, 0.68, 0.88), roughness=0.1, alpha=0.9),
        bevel=0.16)
    limb("TubFaucet", (-3.15, 1.55, 0.7), (-3.15, 1.55, 1.45), 0.04, steel)
    limb("TubSpout", (-3.15, 1.55, 1.45), (-2.85, 1.55, 1.45), 0.035, steel)
    for sx in (-2.85, -0.55):
        cyl("TubFoot", (sx, 1.05, 0.08), 0.07, 0.16, steel, seg=10)
        cyl("TubFoot", (sx, 2.05, 0.08), 0.07, 0.16, steel, seg=10)
    # Vanity, basin, mirror, lights.
    box("Vanity", (1.85, 2.55, 0.55), (2.5, 0.95, 1.1), wood, bevel=0.03)
    box("VanityTop", (1.85, 2.52, 1.14), (2.65, 1.05, 0.09), ceramic,
        bevel=0.02)
    cyl("Basin", (1.85, 2.45, 1.28), 0.46, 0.24, ceramic, r_top=0.55, seg=22)
    limb("BasinFaucet", (1.85, 2.88, 1.18), (1.85, 2.88, 1.62), 0.035, steel)
    limb("BasinSpout", (1.85, 2.88, 1.62), (1.85, 2.58, 1.62), 0.03, steel)
    cyl("Mirror", (1.85, 3.0, 2.15), 0.72, 0.07,
        mat("Mirror", (0.82, 0.90, 0.96), metallic=0.85, roughness=0.08),
        rot=(math.pi / 2, 0, 0), seg=28)
    torus("MirrorFrame", (1.85, 2.96, 2.15), 0.72, 0.045,
          mat("FrameGold", GOLD, metallic=0.9, roughness=0.3),
          rot=(math.pi / 2, 0, 0), major=36, minor=8)
    for sx in (0.85, 2.85):
        ball("VanityLight", (sx, 2.9, 2.55), 0.11,
             mat("BulbGlow", (1, 0.92, 0.75), emission=(1, 0.88, 0.62),
                 emission_strength=1.8), seg=12, rings=8)
    # Toilet and shower corner.
    box("ToiletTank", (3.05, 0.55, 0.95), (0.75, 0.32, 0.85), ceramic,
        bevel=0.06)
    cyl("ToiletSeat", (3.05, -0.05, 0.58), 0.42, 0.22, ceramic, seg=20)
    cyl("ToiletBase", (3.05, 0.05, 0.26), 0.30, 0.52, ceramic,
        r_top=0.38, seg=18)
    box("ShowerGlass", (-3.05, -1.55, 1.35), (0.06, 1.9, 2.7), glass)
    box("ShowerTray", (-2.45, -1.55, 0.08), (1.25, 1.9, 0.16), ceramic,
        bevel=0.03)
    limb("ShowerPipe", (-3.35, -2.25, 0.4), (-3.35, -2.25, 2.55), 0.035,
         steel)
    cyl("ShowerHead", (-3.05, -2.05, 2.58), 0.26, 0.07, steel, seg=18)
    for i, col in enumerate((SAGE, GOLD, DUSTY_BLUE)):
        box("Towel", (-0.4 + i * 0.55, 2.98, 1.75), (0.42, 0.07, 0.95),
            mat("Towel%d" % i, col, roughness=1.0), bevel=0.05, subdiv=1)
    box("BathMat", (-1.7, 0.15, 0.04), (2.2, 0.85, 0.06),
        mat("BathMat", (0.72, 0.80, 0.84), roughness=1.0), bevel=0.03)
    cyl("PlantPot", (0.65, -2.2, 0.26), 0.3, 0.52,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.38, seg=14)
    ball("PlantTop", (0.65, -2.2, 1.05), (0.5, 0.5, 0.62),
         mat("PlantLeaf", (0.30, 0.52, 0.34), roughness=0.9),
         seg=14, rings=9)


def _build_kids_room():
    _room_shell((0.90, 0.88, 0.82), (0.66, 0.52, 0.38))
    cols = [(0.85, 0.42, 0.40), (0.35, 0.58, 0.82), (0.96, 0.74, 0.32),
            (0.45, 0.72, 0.48), (0.66, 0.52, 0.86)]
    box("Rug", (0.2, -0.2, 0.03), (4.6, 3.4, 0.05),
        mat("RugBlue", (0.55, 0.68, 0.86), roughness=1.0), bevel=0.03)
    cyl("RugCircle", (0.2, -0.2, 0.07), 1.05, 0.04,
        mat("RugYellow", (0.97, 0.80, 0.42), roughness=1.0), seg=28)
    box("BedFrame", (-2.15, 1.9, 0.36), (2.5, 1.7, 0.48),
        mat("BedWood", WOOD, roughness=0.7), bevel=0.05)
    box("Mattress", (-2.15, 1.9, 0.72), (2.38, 1.58, 0.3),
        mat("Linen", WARM_WHITE, roughness=0.95), bevel=0.09, subdiv=1)
    box("Blanket", (-1.85, 1.9, 0.92), (1.75, 1.62, 0.18),
        mat("BlanketRed", cols[0], roughness=0.95), bevel=0.09, subdiv=1)
    box("Pillow", (-3.05, 1.9, 0.98), (0.62, 1.05, 0.24),
        mat("Pillow", WARM_WHITE, roughness=0.95), bevel=0.1, subdiv=1)
    box("Headboard", (-3.42, 1.9, 0.95), (0.16, 1.7, 1.35),
        mat("BedWood", WOOD, roughness=0.7), bevel=0.04)
    # Play tent, toy blocks, ball, rocket, shelf, bunting.
    prism("PlayTent", (2.35, 1.75, 0.95), 2.1, 1.9, 1.9,
          mat("Tent", cols[3], roughness=0.9), rot=(0, 0, math.pi / 2))
    _triangle_plate("TentDoor", (2.35, 0.72, 0.72), 0.95, 1.35, 0.07,
                    mat("TentDoor", (0.16, 0.24, 0.20), roughness=0.95),
                    rot=(0, 0, -math.pi / 2))
    for i in range(8):
        box("ToyBlock", (-1.5 + (i % 4) * 0.62, -1.55 + (i // 4) * 0.62,
                         0.28), (0.52, 0.52, 0.52),
            mat("Block%d" % i, cols[i % 5], roughness=0.7),
            rot=(0, 0, i * 0.18), bevel=0.05)
    ball("PlayBall", (1.65, -1.35, 0.48), 0.48,
         mat("BallRed", cols[0], roughness=0.45), seg=20, rings=12)
    torus("BallStripe", (1.65, -1.35, 0.48), 0.48, 0.07,
          mat("BallWhite", WARM_WHITE, roughness=0.5),
          rot=(0.5, 0.3, 0), major=28, minor=8)
    cyl("RocketBody", (-2.9, -1.7, 0.85), 0.34, 1.25,
        mat("RocketWhite", WARM_WHITE, roughness=0.4), seg=18)
    cone("RocketNose", (-2.9, -1.7, 1.78), 0.34, 0.62,
         mat("RocketRed", cols[0], roughness=0.5), seg=18)
    for a in (0, 2.1, 4.2):
        box("RocketFin", (-2.9 + 0.38 * math.cos(a),
                          -1.7 + 0.38 * math.sin(a), 0.42),
            (0.1, 0.42, 0.62), mat("RocketBlue", cols[1], roughness=0.5),
            rot=(0, 0, a))
    box("Shelf", (0.35, 2.78, 1.15), (2.3, 0.5, 2.3),
        mat("ShelfWood", WOOD, roughness=0.7), bevel=0.03)
    for row, z in enumerate((0.55, 1.25, 1.95)):
        for i in range(4):
            box("KidsBook", (-0.45 + i * 0.5, 2.48, z), (0.34, 0.12, 0.5),
                mat("KidsBook%d" % ((i + row) % 5), cols[(i + row) % 5],
                    roughness=0.85))
    for i in range(9):
        x = -3.1 + i * 0.78
        z = 3.05 - 0.22 * math.sin(i * math.pi / 8)
        ball("Bunting", (x, 2.98, z), (0.17, 0.05, 0.22),
             mat("Bunting%d" % (i % 5), cols[i % 5], roughness=0.85),
             seg=10, rings=7)


def _build_gaming_room():
    _room_shell((0.13, 0.13, 0.17), (0.10, 0.10, 0.12))
    dark = mat("Charcoal", CHARCOAL, roughness=0.5)
    neon = mat("NeonCyan", (0.15, 0.85, 1.0),
               emission=(0.10, 0.80, 1.0), emission_strength=2.2)
    pink = mat("NeonPink", (1.0, 0.30, 0.75),
               emission=(1.0, 0.22, 0.70), emission_strength=2.0)
    screen = mat("ScreenGlow", (0.25, 0.45, 0.95),
                 emission=(0.20, 0.42, 1.0), emission_strength=1.5)
    box("Rug", (0, 0.1, 0.03), (4.8, 3.6, 0.05),
        mat("RugDark", (0.16, 0.16, 0.22), roughness=1.0), bevel=0.03)
    torus("RugRing", (0, 0.1, 0.07), 1.45, 0.045, neon,
          major=40, minor=8)
    box("DeskTop", (-0.5, 1.85, 1.02), (3.7, 1.15, 0.09), dark, bevel=0.02)
    for sx in (-2.2, 1.2):
        box("DeskLeg", (sx, 1.85, 0.5), (0.14, 0.95, 1.0), dark)
    box("DeskGlow", (-0.5, 1.26, 0.96), (3.7, 0.05, 0.06), neon)
    for i, (x, rz) in enumerate(((-1.35, 0.22), (0.15, -0.05),
                                 (1.55, -0.38))):
        box("Monitor", (x, 2.05, 1.72), (1.35, 0.07, 0.85), dark,
            rot=(0, 0, rz), bevel=0.02)
        box("MonitorScreen", (x - 0.05 * math.sin(rz), 1.99, 1.72),
            (1.22, 0.04, 0.73), screen if i != 1 else pink, rot=(0, 0, rz))
        box("MonitorStand", (x, 2.08, 1.18), (0.13, 0.28, 0.26), dark)
    box("Keyboard", (-0.35, 1.42, 1.10), (1.5, 0.48, 0.06), dark,
        bevel=0.02)
    for i in range(8):
        box("KeyGlow", (-0.95 + i * 0.17, 1.42, 1.14), (0.11, 0.3, 0.02),
            neon if i % 2 else pink)
    ball("Mouse", (0.85, 1.42, 1.12), (0.11, 0.16, 0.06), dark,
         seg=14, rings=9)
    # Gaming chair and glowing PC tower.
    chair = mat("ChairPurple", (0.32, 0.22, 0.52), roughness=0.9)
    box("ChairSeat", (-0.35, 0.35, 0.68), (0.95, 0.9, 0.2), chair,
        bevel=0.09, subdiv=1)
    box("ChairBack", (-0.35, -0.08, 1.5), (0.92, 0.2, 1.55), chair,
        rot=(-0.1, 0, 0), bevel=0.1, subdiv=1)
    box("ChairStripe", (-0.35, -0.20, 1.55), (0.18, 0.05, 1.3), neon)
    for sx in (-0.92, 0.22):
        limb("ChairArm", (sx, 0.0, 1.0), (sx, 0.65, 1.0), 0.05, dark)
    cyl("ChairPost", (-0.35, 0.35, 0.34), 0.06, 0.55, dark, seg=12)
    cyl("ChairBase", (-0.35, 0.35, 0.06), 0.5, 0.07, dark, seg=20)
    box("PcTower", (2.55, 1.75, 0.85), (0.85, 1.25, 1.7), dark, bevel=0.05)
    box("PcGlass", (2.10, 1.75, 0.9), (0.05, 1.05, 1.45),
        mat("PcGlass", (0.35, 0.65, 0.95), roughness=0.1, alpha=0.4))
    for z in (0.45, 0.95, 1.45):
        torus("PcFan", (2.06, 1.75, z), 0.20, 0.035, neon,
              rot=(0, math.pi / 2, 0), major=24, minor=8)
    # LED wall strips, poster, shelf with figures.
    for i, x in enumerate((-2.8, -1.9, 2.9)):
        box("LedStrip", (x, 3.02, 2.0), (0.09, 0.05, 2.6),
            neon if i % 2 == 0 else pink)
    box("Poster", (0.4, 3.02, 2.45), (2.3, 0.06, 1.25),
        mat("PosterBlue", (0.16, 0.28, 0.62), roughness=0.8))
    ball("PosterPlanet", (0.0, 2.96, 2.5), (0.38, 0.05, 0.38), pink,
         seg=18, rings=10)
    torus("PosterRing", (0.0, 2.94, 2.5), 0.55, 0.035, neon,
          rot=(math.pi / 2, 0, 0.35), major=32, minor=8)
    box("Shelf", (-3.25, 0.2, 1.5), (0.45, 2.4, 0.1),
        mat("ShelfDark", (0.18, 0.18, 0.22), roughness=0.7))
    box("Shelf2", (-3.25, 0.2, 2.25), (0.45, 2.4, 0.1),
        mat("ShelfDark", (0.18, 0.18, 0.22), roughness=0.7))
    for i, y in enumerate((-0.7, 0.1, 0.9)):
        ball("FigureHead", (-3.25, y, 1.95), 0.19,
             mat("Figure%d" % i,
                 ((0.15, 0.85, 1.0), (1.0, 0.30, 0.75), GOLD)[i],
                 roughness=0.6), seg=14, rings=9)
        cyl("FigureBody", (-3.25, y, 1.68), 0.16, 0.3, dark, seg=12)


def _build_studio_room():
    _room_shell((0.82, 0.83, 0.85), (0.42, 0.42, 0.45))
    dark = mat("Charcoal", CHARCOAL, roughness=0.55)
    backdrop = mat("Backdrop", (0.92, 0.90, 0.86), roughness=0.95)
    box("BackdropWall", (0.6, 2.55, 1.65), (4.6, 0.14, 3.3), backdrop,
        bevel=0.04)
    box("BackdropFloor", (0.6, 0.9, 0.04), (4.6, 3.4, 0.07), backdrop,
        bevel=0.03)
    cyl("BackdropRoll", (0.6, 2.45, 3.38), 0.14, 4.8, backdrop,
        rot=(0, math.pi / 2, 0), seg=16)
    cyl("StoolSeat", (0.6, 1.15, 0.92), 0.42, 0.14,
        mat("StoolWood", WOOD, roughness=0.65), seg=20)
    cyl("StoolPost", (0.6, 1.15, 0.46), 0.06, 0.85, dark, seg=12)
    cyl("StoolBase", (0.6, 1.15, 0.05), 0.38, 0.08, dark, seg=20)
    # Two softboxes on stands.
    for sx, rz in ((-2.55, 0.5), (3.15, -0.5)):
        limb("LightStand", (sx, 0.2, 0), (sx, 0.2, 2.15), 0.045, dark)
        for a in (0, 2.1, 4.2):
            limb("StandFoot", (sx, 0.2, 0.35),
                 (sx + 0.55 * math.cos(a), 0.2 + 0.55 * math.sin(a), 0.02),
                 0.03, dark)
        box("Softbox", (sx, 0.05, 2.45), (1.05, 0.55, 1.35), dark,
            rot=(0.25, 0, rz), bevel=0.05)
        box("SoftboxFace", (sx - 0.28 * math.sin(rz), -0.22, 2.38),
            (0.92, 0.06, 1.2),
            mat("SoftGlow", (1, 0.96, 0.88), emission=(1, 0.94, 0.84),
                emission_strength=1.7), rot=(0.25, 0, rz))
    # Camera on tripod facing the backdrop.
    box("StudioCamera", (0.6, -2.15, 1.55), (0.85, 0.95, 0.62), dark,
        bevel=0.07)
    cyl("StudioLens", (0.6, -1.55, 1.55), 0.24, 0.45,
        mat("LensGlass", (0.10, 0.18, 0.30), roughness=0.1),
        rot=(math.pi / 2, 0, 0), seg=20)
    box("CameraScreen", (0.6, -2.66, 1.62), (0.62, 0.05, 0.42),
        mat("ScreenGlow", (0.35, 0.60, 0.95),
            emission=(0.30, 0.55, 0.95), emission_strength=1.2))
    for a in (-0.7, 0.7, 3.14):
        limb("TripodLeg", (0.6, -2.15, 1.25),
             (0.6 + 0.85 * math.sin(a), -2.15 + 0.85 * math.cos(a), 0.02),
             0.04, dark)
    cyl("PlantPot", (-3.0, 2.35, 0.3), 0.34, 0.6,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.42, seg=16)
    ball("PlantTop", (-3.0, 2.35, 1.4), (0.6, 0.6, 0.75),
         mat("PlantLeaf", (0.30, 0.52, 0.34), roughness=0.9),
         seg=16, rings=10)
    box("PropCrate", (3.0, 2.3, 0.4), (0.95, 0.95, 0.8),
        mat("CrateWood", WOOD, roughness=0.8), rot=(0, 0, 0.25), bevel=0.03)


def _build_cafe():
    _room_shell((0.89, 0.84, 0.76), (0.50, 0.38, 0.27))
    wood = mat("Wood", WOOD, roughness=0.65)
    dark = mat("Charcoal", CHARCOAL, roughness=0.55)
    sage = mat("Sage", SAGE, roughness=0.8)
    box("Counter", (-1.15, 2.25, 0.62), (4.6, 1.05, 1.24), sage, bevel=0.04)
    box("CounterTop", (-1.15, 2.2, 1.30), (4.85, 1.25, 0.12), wood,
        bevel=0.03)
    for i in range(5):
        box("CounterPanel", (-3.0 + i * 0.92, 1.70, 0.62),
            (0.72, 0.05, 0.95), mat("PanelWood", WOOD_DARK, roughness=0.75))
    box("MenuBoard", (-1.15, 3.02, 2.55), (3.6, 0.07, 1.05), dark,
        bevel=0.03)
    for i in range(4):
        box("MenuLine", (-2.35 + (i % 2) * 2.3, 2.97, 2.78 - (i // 2) * 0.42),
            (1.55, 0.04, 0.09),
            mat("MenuChalk", WARM_WHITE, roughness=0.9))
    box("PastryCase", (0.55, 2.15, 1.68), (1.7, 0.85, 0.65),
        mat("CaseGlass", (0.78, 0.90, 0.96), roughness=0.08, alpha=0.35),
        bevel=0.04)
    for i, col in enumerate(((0.88, 0.62, 0.35), (0.92, 0.55, 0.55),
                             (0.55, 0.38, 0.25))):
        ball("Pastry", (0.05 + i * 0.5, 2.15, 1.55), (0.2, 0.2, 0.14),
             mat("Pastry%d" % i, col, roughness=0.7), seg=14, rings=9)
    box("CoffeeMachine", (-2.65, 2.45, 1.85), (1.05, 0.8, 0.95),
        mat("Steel", (0.76, 0.78, 0.81), metallic=0.9, roughness=0.3),
        bevel=0.05)
    cyl("MachineCup", (-2.65, 2.0, 1.45), 0.13, 0.18,
        mat("CupWhite", WARM_WHITE, roughness=0.35), seg=14)
    # Round tables, chairs, cups, pendants, awning stripes.
    for tx, ty in ((-2.3, -0.9), (0.35, -1.25), (2.75, -0.55)):
        cyl("CafeTable", (tx, ty, 0.92), 0.72, 0.09, wood, seg=24)
        cyl("TablePost", (tx, ty, 0.46), 0.06, 0.88, dark, seg=12)
        cyl("TableBase", (tx, ty, 0.05), 0.42, 0.08, dark, seg=20)
        cyl("CafeCup", (tx + 0.25, ty - 0.15, 1.06), 0.11, 0.16,
            mat("CupWhite", WARM_WHITE, roughness=0.35), seg=14)
        for a in (0.6, 2.5, 4.4):
            cx, cy = tx + 1.05 * math.cos(a), ty + 1.05 * math.sin(a)
            box("CafeChairSeat", (cx, cy, 0.55), (0.58, 0.58, 0.1), sage,
                rot=(0, 0, -a), bevel=0.04)
            box("CafeChairBack", (cx + 0.28 * math.cos(a),
                                  cy + 0.28 * math.sin(a), 0.95),
                (0.1, 0.58, 0.75), sage, rot=(0, 0, -a), bevel=0.04)
            cyl("CafeChairLeg", (cx, cy, 0.26), 0.045, 0.52, dark, seg=10)
    for sx in (-2.4, -0.2, 2.0):
        limb("PendantCord", (sx, 0.6, 3.4), (sx, 0.6, 2.55), 0.018, dark)
        cone("PendantShade", (sx, 0.6, 2.38), 0.34, 0.4,
             mat("PendantGold", GOLD, metallic=0.75, roughness=0.35), seg=18)
        ball("PendantBulb", (sx, 0.6, 2.18), 0.1,
             mat("BulbGlow", (1, 0.92, 0.75), emission=(1, 0.88, 0.62),
                 emission_strength=2.0), seg=12, rings=8)
    for i in range(6):
        box("AwningStripe", (-3.0 + i * 1.05, 2.72, 3.28),
            (1.02, 0.85, 0.07),
            mat("Awning%d" % (i % 2),
                TERRACOTTA if i % 2 else WARM_WHITE, roughness=0.9),
            rot=(0.45, 0, 0))
    cyl("PlantPot", (3.15, 2.35, 0.32), 0.36, 0.64,
        mat("Pot", TERRACOTTA, roughness=0.9), r_top=0.44, seg=16)
    ball("PlantTop", (3.15, 2.35, 1.45), (0.62, 0.62, 0.78),
         mat("PlantLeaf", (0.30, 0.52, 0.34), roughness=0.9),
         seg=16, rings=10)


# ======================================================= v14 games
def _build_game_level():
    grass = mat("Grass", (0.36, 0.62, 0.34), roughness=1.0)
    dirt = mat("Dirt", (0.48, 0.34, 0.22), roughness=1.0)
    gold = mat("CoinGold", GOLD, metallic=0.9, roughness=0.25,
               emission=GOLD, emission_strength=0.35)
    ground_disc(8.0, mat("SkyGround", (0.55, 0.75, 0.92), roughness=1.0),
                "GroundSky")
    platforms = [(-4.6, 0.4, 0.0, 3.4), (-1.2, -0.6, 1.15, 2.6),
                 (1.9, 0.5, 2.3, 2.5), (4.9, -0.3, 3.45, 2.7),
                 (0.4, 2.6, 3.3, 2.2)]
    for i, (x, y, z, w) in enumerate(platforms):
        box("Platform", (x, y, z), (w, 2.0, 0.55), dirt, bevel=0.06)
        box("PlatformGrass", (x, y, z + 0.34), (w + 0.12, 2.12, 0.16),
            grass, bevel=0.05)
        for j in range(3):
            coin = cyl("Coin", (x - w / 3 + j * w / 3, y - 0.35,
                                z + 1.05), 0.30, 0.09, gold,
                       rot=(math.pi / 2, 0, 0), seg=20)
            _anim_spin(coin, axis="Y")
    # Crates, pipe, spikes, flag goal, hero capsule, clouds.
    crate = mat("CrateWood", WOOD, roughness=0.8)
    for x, y, z in ((-5.4, 1.15, 0.75), (-4.55, 1.15, 0.75),
                    (-4.95, 1.15, 1.58)):
        box("Crate", (x, y, z), (0.78, 0.78, 0.78), crate, bevel=0.04)
    cyl("Pipe", (-2.9, -1.7, 0.65), 0.52, 1.3,
        mat("PipeGreen", (0.20, 0.62, 0.34), roughness=0.55), seg=20)
    cyl("PipeRim", (-2.9, -1.7, 1.34), 0.62, 0.2,
        mat("PipeGreen", (0.20, 0.62, 0.34), roughness=0.55), seg=20)
    for i in range(4):
        cone("Spike", (3.15 + i * 0.42, -1.85, 0.35), 0.19, 0.7,
             mat("SpikeStone", (0.62, 0.63, 0.66), roughness=0.8), seg=10)
    limb("FlagPole", (5.9, 0.25, 3.8), (5.9, 0.25, 6.1), 0.05,
         mat("PoleDark", CHARCOAL, roughness=0.6))
    flag = _triangle_plate("GoalFlag", (6.45, 0.25, 5.75), 1.15, 0.72,
                           0.06, mat("FlagRed", (0.85, 0.25, 0.25),
                                     roughness=0.8))
    _anim_bob(flag, 0.12)
    ball("HeroHead", (-4.4, -0.55, 1.55), 0.42,
         mat("Skin", (0.87, 0.65, 0.50), roughness=0.65), seg=18, rings=11)
    cyl("HeroBody", (-4.4, -0.55, 0.92), 0.38, 0.75,
        mat("HeroBlue", DUSTY_BLUE, roughness=0.85), r_top=0.30, seg=16)
    ball("HeroCap", (-4.4, -0.55, 1.82), (0.45, 0.45, 0.26),
         mat("CapRed", (0.85, 0.25, 0.25), roughness=0.8),
         seg=16, rings=10)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-5.2, 3.6, 5.6, 1.1, cloud)
    _cloud(3.8, 4.2, 6.6, 1.35, cloud)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    tree(-6.2, -2.2, 1.2, trunk, grass, name="LevelTree")
    tree(6.4, 2.2, 1.0, trunk, grass, pine=True, name="LevelPine")


def _build_racing_track():
    grass = mat("Grass", (0.38, 0.60, 0.36), roughness=1.0)
    asphalt = mat("Asphalt", (0.15, 0.15, 0.17), roughness=0.95)
    white = mat("LineWhite", WARM_WHITE, roughness=0.8)
    red = mat("CurbRed", (0.82, 0.28, 0.26), roughness=0.8)
    ground_disc(8.6, grass, "GroundTrack")
    track = torus("Track", (0, 0, 0.10), 4.9, 1.55, asphalt,
                  major=48, minor=12)
    track.scale = (1.25, 0.92, 0.10)
    ring = torus("TrackLine", (0, 0, 0.24), 4.9, 0.07, white,
                 major=48, minor=8)
    ring.scale = (1.25, 0.92, 0.35)
    for i in range(16):
        a = i * math.pi / 8
        box("Curb", (7.55 * math.cos(a), 5.55 * math.sin(a), 0.16),
            (0.85, 0.42, 0.18), red if i % 2 else white, rot=(0, 0, a))
    for i in range(4):
        box("StartSquare", (6.15, -1.15 + i * 0.72, 0.27),
            (0.72, 0.66, 0.04),
            mat("StartDark", CHARCOAL, roughness=0.8) if i % 2 else white)
    cone_m = mat("ConeOrange", (0.94, 0.48, 0.16), roughness=0.7)
    for x, y in ((-6.4, 2.6), (-5.6, -3.4), (2.8, 4.7), (5.2, -4.2),
                 (-1.8, 5.1)):
        cone("TrafficCone", (x, y, 0.42), 0.34, 0.84, cone_m, seg=14)
        box("ConeBase", (x, y, 0.05), (0.62, 0.62, 0.09), cone_m)
    tyre = mat("Tyre", (0.05, 0.05, 0.06), roughness=0.95)
    for x, y in ((-7.2, -1.2), (7.3, 1.8), (0.4, -5.9)):
        for i in range(3):
            torus("TyreStack", (x, y, 0.28 + i * 0.42), 0.42, 0.20, tyre,
                  major=22, minor=10)
    # Little race car on the start line.
    paint = mat("RaceRed", (0.80, 0.20, 0.20), metallic=0.4, roughness=0.3)
    box("RaceBody", (5.1, -2.55, 0.55), (2.5, 1.15, 0.5), paint,
        rot=(0, 0, 0.5), bevel=0.14)
    box("RaceCabin", (4.95, -2.45, 0.98), (1.25, 0.95, 0.45),
        mat("RaceGlass", (0.10, 0.16, 0.26), roughness=0.15),
        rot=(0, 0, 0.5), bevel=0.14)
    box("RaceSpoiler", (4.05, -3.05, 1.05), (0.35, 1.35, 0.1), paint,
        rot=(0, 0, 0.5), bevel=0.04)
    for dx, dy in ((-0.85, -0.62), (0.85, -0.62), (-0.85, 0.62),
                   (0.85, 0.62)):
        ca, sa = math.cos(0.5), math.sin(0.5)
        cyl("RaceWheel", (5.1 + dx * ca - dy * sa,
                          -2.55 + dx * sa + dy * ca, 0.34), 0.34, 0.24,
            tyre, rot=(math.pi / 2, 0, 0.5), seg=18)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    for x, y, s in ((-2.6, 0.8, 1.15), (1.8, -0.7, 1.3), (0.2, 2.2, 0.95)):
        tree(x, y, s, trunk, grass, name="TrackTree")
    limb("FlagPole", (-6.9, 4.4, 0), (-6.9, 4.4, 3.4), 0.05,
         mat("PoleDark", CHARCOAL, roughness=0.6))
    _triangle_plate("RaceFlag", (-6.25, 4.4, 3.05), 1.3, 0.8, 0.06,
                    mat("FlagGold", GOLD, roughness=0.8))


def _build_space_ship():
    _podium(3.1, color=(0.05, 0.06, 0.10))
    body = mat("ShipWhite", (0.90, 0.92, 0.95), metallic=0.35,
               roughness=0.3)
    accent = mat("ShipOrange", (0.92, 0.48, 0.18), metallic=0.3,
                 roughness=0.4)
    glass = mat("CockpitGlass", (0.15, 0.55, 0.85), roughness=0.1,
                emission=(0.10, 0.45, 0.85), emission_strength=0.7)
    dark = mat("EngineDark", (0.14, 0.15, 0.19), metallic=0.6,
               roughness=0.4)
    cyl("ShipBody", (0, 0, 2.15), 0.78, 3.3, body, seg=26)
    cone("ShipNose", (0, 0, 4.45), 0.78, 1.35, accent, seg=26)
    ball("Cockpit", (0, -0.58, 3.25), (0.5, 0.34, 0.62), glass,
         seg=20, rings=12)
    torus("ShipRing", (0, 0, 2.55), 0.82, 0.09, accent, major=32, minor=10)
    torus("ShipRing2", (0, 0, 1.45), 0.82, 0.07,
          mat("RingGold", GOLD, metallic=0.85, roughness=0.3),
          major=32, minor=10)
    for side in (-1, 1):
        box("ShipFin", (side * 1.05, 0, 1.05), (1.05, 0.16, 1.65), accent,
            rot=(0, side * 0.35, 0), bevel=0.06)
        cyl("Booster", (side * 1.05, 0, 1.15), 0.34, 1.9, body, seg=18)
        cone("BoosterNose", (side * 1.05, 0, 2.35), 0.34, 0.55, accent,
             seg=18)
        flame = cone("Flame", (side * 1.05, 0, 0.02), 0.30, 0.85,
                     mat("FlameGlow", (1.0, 0.62, 0.18),
                         emission=(1.0, 0.55, 0.12),
                         emission_strength=2.4), rot=(math.pi, 0, 0), seg=16)
        _anim_pulse(flame, 0.18)
    flame = cone("MainFlame", (0, 0, 0.08), 0.48, 1.15,
                 mat("FlameGlow", (1.0, 0.62, 0.18),
                     emission=(1.0, 0.55, 0.12), emission_strength=2.4),
                 rot=(math.pi, 0, 0), seg=18)
    _anim_pulse(flame, 0.15)
    cyl("EngineBell", (0, 0, 0.62), 0.42, 0.5, dark, r_top=0.58, seg=20)
    planet = ball("Planet", (3.3, 1.7, 3.4), 0.85,
                  mat("PlanetBlue", (0.30, 0.55, 0.90), roughness=0.6),
                  seg=22, rings=14)
    _anim_spin(planet, axis="Z")
    torus("PlanetRing", (3.3, 1.7, 3.4), 1.25, 0.09,
          mat("RingGold", GOLD, metallic=0.8, roughness=0.35),
          rot=(1.15, 0, 0.4), major=36, minor=8)
    star = mat("StarGlow", (1, 0.95, 0.80), emission=(1, 0.92, 0.70),
               emission_strength=2.0)
    for i in range(14):
        a = i * 2.4
        ball("Star", (4.6 * math.cos(a), 2.6 + 1.4 * math.sin(a * 1.7),
                      1.2 + (i % 5) * 0.95), 0.09, star, seg=8, rings=6)


def _build_treasure_chest():
    ground_disc(4.6, mat("Sand", (0.88, 0.76, 0.52), roughness=1.0),
                "GroundSand")
    wood = mat("ChestWood", (0.42, 0.27, 0.16), roughness=0.8)
    wood_d = mat("ChestWoodDark", WOOD_DARK, roughness=0.85)
    gold = mat("TreasureGold", GOLD, metallic=0.95, roughness=0.22,
               emission=GOLD, emission_strength=0.25)
    box("ChestBase", (0, 0, 0.72), (2.9, 1.75, 1.35), wood, bevel=0.07)
    for i in range(4):
        box("ChestPlank", (-1.05 + i * 0.7, -0.90, 0.72),
            (0.58, 0.05, 1.2), wood_d)
    lid = box("ChestLid", (0, 0.95, 1.85), (2.9, 1.75, 0.55), wood,
              rot=(-0.95, 0, 0), bevel=0.16)
    _anim_bob(lid, 0.05)
    for sx in (-1.18, 0, 1.18):
        box("ChestBand", (sx, 0, 0.74), (0.24, 1.84, 1.42),
            mat("BandIron", (0.20, 0.20, 0.23), metallic=0.7,
                roughness=0.4))
    box("LockPlate", (0, -0.94, 1.18), (0.55, 0.09, 0.7), gold, bevel=0.05)
    cyl("LockHole", (0, -1.0, 1.18), 0.11, 0.06,
        mat("LockDark", CHARCOAL, roughness=0.5), rot=(math.pi / 2, 0, 0),
        seg=14)
    ball("GoldPile", (0, 0, 1.42), (1.25, 0.72, 0.42), gold,
         seg=22, rings=12)
    for i in range(16):
        a = i * 2.39
        r = 0.35 + 0.75 * ((i * 37) % 10) / 10.0
        cyl("Coin", (r * math.cos(a), 0.55 * r * math.sin(a),
                     1.72 + 0.10 * ((i * 13) % 3)), 0.17, 0.05, gold,
            rot=(0.3 * math.sin(a), 0.3 * math.cos(a), a), seg=14)
    gem_cols = [(0.85, 0.20, 0.30), (0.20, 0.75, 0.45), (0.25, 0.50, 0.95),
                (0.70, 0.40, 0.95)]
    for i, col in enumerate(gem_cols):
        gem = cone("Gem", (-0.85 + i * 0.55, -0.25 + 0.18 * (i % 2), 1.95),
                   0.20, 0.42,
                   mat("Gem%d" % i, col, roughness=0.15, emission=col,
                       emission_strength=0.8), rot=(math.pi, 0, 0), seg=6)
        _anim_spin(gem, axis="Z")
    cyl("GobletStem", (1.95, -0.9, 0.35), 0.09, 0.55, gold, seg=12)
    cyl("GobletCup", (1.95, -0.9, 0.82), 0.20, 0.45, gold, r_top=0.34,
        seg=16)
    for x, y in ((-2.2, -1.1), (2.5, 0.6), (-1.8, 1.4)):
        ball("GoldMound", (x, y, 0.18), (0.62, 0.5, 0.3), gold,
             seg=16, rings=10)
    _palm(-3.4, 1.8, 1.25, mat("Trunk", WOOD_DARK, roughness=1.0),
          mat("PalmLeaf", (0.28, 0.58, 0.34), roughness=0.95))
    _palm(3.7, 2.1, 1.0, mat("Trunk", WOOD_DARK, roughness=1.0),
          mat("PalmLeaf", (0.28, 0.58, 0.34), roughness=0.95), name="Palm2")


def _build_dungeon():
    stone = mat("Stone", (0.42, 0.42, 0.46), roughness=0.95)
    stone_d = mat("StoneDark", (0.30, 0.30, 0.34), roughness=0.95)
    wood = mat("WoodDark", WOOD_DARK, roughness=0.85)
    box("Floor", (0, 0, -0.06), (8.4, 6.8, 0.12), stone_d)
    for i in range(6):
        box("FloorSlab", (-3.5 + i * 1.4, -1.8, 0.02), (1.25, 1.5, 0.05),
            stone)
        box("FloorSlab", (-3.5 + i * 1.4, 0.4, 0.02), (1.25, 1.5, 0.05),
            stone)
    box("BackWall", (0, 3.4, 2.1), (8.4, 0.35, 4.2), stone)
    box("SideWall", (-4.2, 0, 2.1), (0.35, 6.8, 4.2), stone)
    for i in range(5):
        box("WallBlock", (-3.2 + i * 1.6, 3.2, 1.1 + (i % 2) * 1.5),
            (1.35, 0.08, 1.1), stone_d)
    # Arched doorway with glowing portal.
    box("DoorFrame", (0.4, 3.15, 1.55), (1.9, 0.3, 3.1), stone_d, bevel=0.05)
    box("Portal", (0.4, 3.05, 1.45), (1.45, 0.12, 2.75),
        mat("PortalGlow", (0.35, 0.75, 1.0), emission=(0.25, 0.65, 1.0),
            emission_strength=1.8), bevel=0.08)
    torus("PortalRing", (0.4, 2.95, 1.55), 0.95, 0.09,
          mat("RingGold", GOLD, metallic=0.85, roughness=0.3),
          rot=(math.pi / 2, 0, 0), major=36, minor=8)
    # Torches with animated flames.
    for sx in (-2.6, 3.3):
        limb("TorchStick", (sx, 3.05, 1.7), (sx, 2.82, 2.35), 0.06, wood)
        cyl("TorchCup", (sx, 2.8, 2.42), 0.16, 0.22,
            mat("TorchIron", CHARCOAL, metallic=0.6, roughness=0.45), seg=12)
        flame = cone("TorchFlame", (sx, 2.8, 2.85), 0.22, 0.65,
                     mat("FlameGlow", (1.0, 0.62, 0.18),
                         emission=(1.0, 0.55, 0.12),
                         emission_strength=2.6), seg=12)
        _anim_pulse(flame, 0.16)
    # Barrels, crates, table with potions, rug, chains, crystals.
    for x, y in ((-3.2, 1.9), (-2.35, 2.15), (3.35, 1.7)):
        cyl("Barrel", (x, y, 0.58), 0.46, 1.16, wood, r_top=0.40, seg=16)
        torus("BarrelBand", (x, y, 0.85), 0.47, 0.035,
              mat("BandIron", CHARCOAL, metallic=0.7, roughness=0.4),
              major=24, minor=8)
    for x, y, z in ((2.6, -1.9, 0.45), (3.5, -1.75, 0.45), (3.05, -1.85, 1.32)):
        box("Crate", (x, y, z), (0.85, 0.85, 0.85),
            mat("CrateWood", WOOD, roughness=0.85), rot=(0, 0, x * 0.1),
            bevel=0.04)
    box("TableTop", (-1.9, -1.15, 0.95), (2.3, 1.15, 0.12), wood,
        bevel=0.03)
    for dx in (-0.95, 0.95):
        for dy in (-0.42, 0.42):
            cyl("TableLeg", (-1.9 + dx, -1.15 + dy, 0.45), 0.06, 0.9, wood,
                seg=10)
    potion_cols = [(0.30, 0.90, 0.50), (0.95, 0.35, 0.75), (0.35, 0.65, 1.0)]
    for i, col in enumerate(potion_cols):
        ball("Potion", (-2.55 + i * 0.65, -1.2, 1.22), 0.21,
             mat("Potion%d" % i, col, roughness=0.15, emission=col,
                 emission_strength=1.1), seg=16, rings=10)
        cyl("PotionNeck", (-2.55 + i * 0.65, -1.2, 1.52), 0.08, 0.28,
            mat("PotionGlass", (0.80, 0.90, 0.95), roughness=0.1,
                alpha=0.5), seg=12)
    box("Rug", (0.4, 0.2, 0.05), (2.4, 3.6, 0.06),
        mat("RugRed", (0.55, 0.20, 0.22), roughness=1.0), bevel=0.03)
    for i in range(5):
        torus("ChainLink", (-3.95, -0.6, 3.5 - i * 0.34), 0.17, 0.04,
              mat("ChainIron", (0.35, 0.36, 0.40), metallic=0.85,
                  roughness=0.35), rot=(0, math.pi / 2 if i % 2 else 0, 0),
              major=16, minor=8)
    for i, (x, y) in enumerate(((-3.5, -2.5), (-3.05, -2.75), (1.9, 2.6))):
        crystal = cone("Crystal", (x, y, 0.55), 0.26, 1.1,
                       mat("Crystal%d" % i, (0.45, 0.80, 1.0),
                           roughness=0.15, emission=(0.30, 0.70, 1.0),
                           emission_strength=1.2),
                       rot=(0.18 * (i - 1), 0.12, 0), seg=6)
        _anim_pulse(crystal, 0.06)


def _build_soccer_field():
    green = mat("PitchGreen", (0.30, 0.62, 0.34), roughness=1.0)
    green2 = mat("PitchStripe", (0.36, 0.68, 0.38), roughness=1.0)
    white = mat("LineWhite", WARM_WHITE, roughness=0.85)
    box("Pitch", (0, 0, -0.06), (13.5, 8.6, 0.12), green)
    for i in range(6):
        box("PitchStripe", (-5.6 + i * 2.25, 0, 0.015), (1.12, 8.6, 0.03),
            green2)
    box("LineTop", (0, 3.9, 0.04), (12.4, 0.14, 0.03), white)
    box("LineBottom", (0, -3.9, 0.04), (12.4, 0.14, 0.03), white)
    box("LineLeft", (-6.2, 0, 0.04), (0.14, 7.9, 0.03), white)
    box("LineRight", (6.2, 0, 0.04), (0.14, 7.9, 0.03), white)
    box("LineCenter", (0, 0, 0.04), (0.14, 7.9, 0.03), white)
    circle = torus("CenterCircle", (0, 0, 0.05), 1.45, 0.07, white,
                   major=40, minor=8)
    circle.scale = (1, 1, 0.3)
    for side in (-1, 1):
        box("BoxLine", (side * 5.15, 0, 0.04), (0.14, 4.4, 0.03), white)
        box("BoxLineTop", (side * 5.68, 2.2, 0.04), (1.2, 0.14, 0.03), white)
        box("BoxLineBottom", (side * 5.68, -2.2, 0.04), (1.2, 0.14, 0.03),
            white)
        # Goal frame and net back.
        post = mat("GoalPost", WARM_WHITE, metallic=0.4, roughness=0.4)
        for sy in (-1.55, 1.55):
            limb("GoalPost", (side * 6.2, sy, 0), (side * 6.2, sy, 1.85),
                 0.07, post)
        limb("GoalBar", (side * 6.2, -1.55, 1.85), (side * 6.2, 1.55, 1.85),
             0.07, post)
        box("GoalNet", (side * 6.75, 0, 0.9), (0.06, 3.1, 1.8),
            mat("Net", (0.92, 0.94, 0.96), roughness=0.9, alpha=0.35))
    ball_obj = ball("SoccerBall", (0.9, -0.7, 0.42), 0.42,
                    mat("BallWhite", WARM_WHITE, roughness=0.45),
                    seg=22, rings=14)
    _anim_spin(ball_obj, axis="Z")
    for i in range(7):
        a = i * 2.4
        ball("BallPatch", (0.9 + 0.38 * math.cos(a),
                           -0.7 + 0.38 * math.sin(a),
                           0.42 + 0.22 * math.sin(a * 2)), 0.11,
             mat("BallBlack", CHARCOAL, roughness=0.6), seg=10, rings=7)
    cone_m = mat("ConeOrange", (0.94, 0.48, 0.16), roughness=0.7)
    for i in range(5):
        cone("TrainingCone", (-3.6 + i * 0.9, -3.15, 0.3), 0.24, 0.6,
             cone_m, seg=12)
    for sx in (-6.6, 6.6):
        limb("FloodPole", (sx, 4.7, 0), (sx, 4.7, 4.4), 0.09,
             mat("PoleDark", CHARCOAL, roughness=0.6))
        box("FloodHead", (sx, 4.55, 4.55), (1.15, 0.18, 0.55),
            mat("FloodGlow", (1, 0.97, 0.90), emission=(1, 0.95, 0.85),
                emission_strength=1.6), rot=(0.35, 0, 0))
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    for x, y in ((-5.5, 5.6), (0.5, 5.9), (5.8, 5.6)):
        tree(x, y, 1.15, trunk, green, name="PitchTree")


# ==================================================== v14 products
def _build_smartphone():
    _podium(2.3)
    body = mat("PhoneBody", (0.10, 0.10, 0.13), metallic=0.55,
               roughness=0.32)
    screen = mat("PhoneScreen", (0.22, 0.48, 0.95),
                 emission=(0.18, 0.42, 0.95), emission_strength=1.1)
    gold = mat("AccentGold", GOLD, metallic=0.9, roughness=0.28)
    phone = box("Phone", (0, 0, 1.85), (1.55, 0.16, 3.1), body,
                rot=(-0.10, 0, 0.08), bevel=0.09)
    _anim_bob(phone, 0.08)
    box("Screen", (-0.06, -0.10, 1.90), (1.38, 0.05, 2.9), screen,
        rot=(-0.10, 0, 0.08), bevel=0.06)
    box("ScreenBar", (-0.06, -0.14, 3.12), (0.85, 0.04, 0.16),
        mat("UiWhite", WARM_WHITE, roughness=0.5), rot=(-0.10, 0, 0.08))
    cols = [(0.92, 0.45, 0.42), (0.40, 0.78, 0.50), (0.97, 0.76, 0.34),
            (0.62, 0.50, 0.92), (0.30, 0.75, 0.90), (0.95, 0.58, 0.78)]
    for i, col in enumerate(cols):
        icon = box("AppIcon", (-0.48 + (i % 3) * 0.42, -0.15,
                               2.55 - (i // 3) * 0.52),
                   (0.32, 0.04, 0.32),
                   mat("App%d" % i, col, roughness=0.45, emission=col,
                       emission_strength=0.45),
                   rot=(-0.10, 0, 0.08), bevel=0.07)
        _anim_bob(icon, 0.03)
    box("ScreenDock", (-0.06, -0.14, 0.78), (1.15, 0.04, 0.34),
        mat("UiGlass", (0.85, 0.92, 1.0), roughness=0.3, alpha=0.65),
        rot=(-0.10, 0, 0.08), bevel=0.08)
    cyl("FrontCamera", (-0.06, -0.15, 3.28), 0.055, 0.04, body,
        rot=(math.pi / 2 - 0.10, 0, 0), seg=12)
    for z in (2.55, 2.25):
        box("SideButton", (0.82, 0.02, z), (0.05, 0.12, 0.34), gold)
    torus("PhoneRing", (0, 0, 0.36), 1.55, 0.045,
          mat("RingGlow", GOLD, emission=GOLD, emission_strength=1.0),
          major=40, minor=8)
    for i, (x, z, col) in enumerate(((-1.85, 2.7, cols[1]), (1.9, 3.05,
                                     cols[2]), (1.75, 1.35, cols[4]),
                                     (-1.8, 1.15, cols[5]))):
        bubble = ball("FloatBubble", (x, 0.25, z), 0.30,
                      mat("Bubble%d" % i, col, roughness=0.3, emission=col,
                          emission_strength=0.7), seg=16, rings=10)
        _anim_bob(bubble, 0.22)


def _build_laptop():
    _podium(2.9)
    alu = mat("Aluminium", (0.78, 0.80, 0.84), metallic=0.85,
              roughness=0.32)
    dark = mat("Charcoal", CHARCOAL, roughness=0.5)
    screen = mat("LaptopScreen", (0.25, 0.52, 0.95),
                 emission=(0.20, 0.46, 0.95), emission_strength=1.15)
    box("LaptopBase", (0, -0.15, 0.48), (3.5, 2.35, 0.18), alu, bevel=0.06)
    box("KeyboardDeck", (0, 0.28, 0.59), (3.05, 1.25, 0.05), dark,
        bevel=0.03)
    for row in range(3):
        for i in range(9):
            box("Key", (-1.28 + i * 0.32, 0.68 - row * 0.36, 0.63),
                (0.25, 0.27, 0.035),
                mat("KeyGrey", (0.24, 0.25, 0.29), roughness=0.6),
                bevel=0.02)
    box("Trackpad", (0, -0.78, 0.59), (1.25, 0.78, 0.04),
        mat("Trackpad", (0.68, 0.70, 0.74), metallic=0.7, roughness=0.4),
        bevel=0.04)
    cyl("Hinge", (0, 1.02, 0.58), 0.09, 3.2, dark, rot=(0, math.pi / 2, 0),
        seg=14)
    box("LaptopLid", (0, 1.28, 1.72), (3.5, 0.16, 2.35), alu,
        rot=(-0.22, 0, 0), bevel=0.06)
    box("Display", (0, 1.16, 1.74), (3.22, 0.06, 2.08), screen,
        rot=(-0.22, 0, 0), bevel=0.03)
    box("DisplayBar", (-0.75, 1.08, 2.42), (1.55, 0.04, 0.28),
        mat("UiWhite", WARM_WHITE, roughness=0.5), rot=(-0.22, 0, 0))
    for i, col in enumerate(((0.92, 0.45, 0.42), (0.40, 0.78, 0.50),
                             (0.97, 0.76, 0.34))):
        box("DisplayCard", (-1.05 + i * 1.05, 1.10, 1.55),
            (0.82, 0.04, 0.95),
            mat("Card%d" % i, col, roughness=0.5, emission=col,
                emission_strength=0.5), rot=(-0.22, 0, 0), bevel=0.05)
    ball("LaptopMouse", (2.35, -0.75, 0.48), (0.34, 0.52, 0.20), dark,
         seg=18, rings=11)
    box("MouseGlow", (2.35, -0.75, 0.66), (0.07, 0.62, 0.04),
        mat("MouseNeon", (0.20, 0.85, 1.0), emission=(0.15, 0.80, 1.0),
            emission_strength=1.6))
    cyl("DeskMug", (-2.45, -0.85, 0.58), 0.30, 0.52,
        mat("MugGold", GOLD, metallic=0.7, roughness=0.35), seg=18)
    torus("MugHandle", (-2.82, -0.85, 0.58), 0.20, 0.045,
          mat("MugGold", GOLD, metallic=0.7, roughness=0.35),
          rot=(0, math.pi / 2, 0), arc=180, start=-90, major=20, minor=8)


def _build_sneaker():
    _podium(2.7)
    upper = mat("ShoeRed", (0.82, 0.28, 0.30), roughness=0.75)
    white = mat("SoleWhite", WARM_WHITE, roughness=0.55)
    dark = mat("ShoeDark", CHARCOAL, roughness=0.7)
    box("Sole", (0, 0, 0.52), (3.9, 1.35, 0.34), white, bevel=0.15)
    box("SoleStripe", (0, -0.66, 0.50), (3.7, 0.07, 0.16),
        mat("StripeGold", GOLD, metallic=0.6, roughness=0.4))
    ball("ToeBox", (1.45, 0, 0.82), (0.95, 0.62, 0.42), upper,
         seg=20, rings=12)
    box("MidUpper", (0.25, 0, 1.02), (2.0, 1.18, 0.78), upper,
        rot=(0, -0.16, 0), bevel=0.24, subdiv=1)
    box("Heel", (-1.45, 0, 1.18), (1.05, 1.22, 1.25), upper, bevel=0.24,
        subdiv=1)
    box("AnkleCollar", (-1.45, 0, 1.88), (0.95, 1.05, 0.34), dark,
        bevel=0.14, subdiv=1)
    box("Tongue", (-0.55, 0, 1.62), (1.15, 0.82, 0.24),
        mat("TongueWhite", WARM_WHITE, roughness=0.85),
        rot=(0, -0.45, 0), bevel=0.09)
    for i in range(5):
        x = 0.75 - i * 0.34
        z = 1.28 + i * 0.17
        limb("Lace", (x, -0.48, z), (x - 0.18, 0.48, z + 0.10), 0.055, white)
        limb("LaceCross", (x, 0.48, z), (x - 0.18, -0.48, z + 0.10), 0.055,
             white)
    box("SideSwoosh", (0.15, -0.63, 0.98), (2.15, 0.06, 0.34),
        mat("SwooshGold", GOLD, metallic=0.75, roughness=0.35),
        rot=(0, -0.22, 0), bevel=0.05)
    box("HeelTab", (-2.02, 0, 1.72), (0.14, 0.42, 0.62), dark, bevel=0.05)
    for i, (x, z) in enumerate(((-2.4, 2.6), (2.55, 2.35), (2.1, 0.75))):
        orb = ball("FloatOrb", (x, 0.5, z), 0.28,
                   mat("Orb%d" % i, (GOLD, (0.35, 0.70, 0.95),
                                     (0.92, 0.45, 0.42))[i],
                       roughness=0.35, emission=(GOLD, (0.35, 0.70, 0.95),
                                                 (0.92, 0.45, 0.42))[i],
                       emission_strength=0.6), seg=16, rings=10)
        _anim_bob(orb, 0.2)


def _build_watch():
    _podium(2.2)
    dark = mat("WatchBody", (0.12, 0.12, 0.15), metallic=0.6,
               roughness=0.32)
    strap = mat("StrapBlue", (0.20, 0.38, 0.68), roughness=0.85)
    gold = mat("AccentGold", GOLD, metallic=0.9, roughness=0.28)
    cyl("StandPost", (0, 0.55, 0.85), 0.09, 1.15, dark, seg=12)
    ball("StandTop", (0, 0.35, 1.48), (0.55, 0.42, 0.22),
         mat("StandPad", (0.20, 0.20, 0.24), roughness=0.95),
         seg=16, rings=10)
    # Curved strap segments around an ellipse in the YZ plane.
    for i in range(14):
        a = i * 2 * math.pi / 14
        y = 0.95 * math.sin(a)
        z = 1.95 + 1.25 * math.cos(a)
        box("StrapSegment", (0, y, z), (0.82, 0.42, 0.14), strap,
            rot=(a, 0, 0), bevel=0.05)
    cyl("WatchCase", (0, -0.72, 2.55), 0.78, 0.34, dark,
        rot=(math.pi / 2, 0, 0), seg=30)
    torus("WatchBezel", (0, -0.90, 2.55), 0.72, 0.07, gold,
          rot=(math.pi / 2, 0, 0), major=36, minor=10)
    cyl("WatchScreen", (0, -0.91, 2.55), 0.66, 0.05,
        mat("WatchFace", (0.10, 0.22, 0.45), roughness=0.15,
            emission=(0.12, 0.35, 0.85), emission_strength=1.0),
        rot=(math.pi / 2, 0, 0), seg=30)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        box("WatchTick", (0.48 * math.cos(a), -0.95,
                          2.55 + 0.48 * math.sin(a)), (0.09, 0.03, 0.2),
            mat("TickWhite", WARM_WHITE, roughness=0.5), rot=(0, -a, 0))
    limb("HourHand", (0, -0.96, 2.55), (0.30, -0.96, 2.82), 0.045,
         mat("HandWhite", WARM_WHITE, roughness=0.4))
    limb("MinuteHand", (0, -0.96, 2.55), (-0.42, -0.96, 2.72), 0.035, gold)
    ball("WatchCenter", (0, -0.97, 2.55), 0.08, gold, seg=12, rings=8)
    cyl("WatchCrown", (0.88, -0.72, 2.55), 0.14, 0.2, gold,
        rot=(0, math.pi / 2, 0), seg=16)
    for i, (x, z) in enumerate(((-1.75, 3.15), (1.8, 1.5))):
        orb = ball("FloatOrb", (x, 0.3, z), 0.24,
                   mat("Orb%d" % i, (GOLD, (0.30, 0.75, 0.95))[i],
                       roughness=0.35, emission=(GOLD, (0.30, 0.75, 0.95))[i],
                       emission_strength=0.7), seg=14, rings=9)
        _anim_bob(orb, 0.18)


def _build_chair():
    _podium(2.5)
    fabric = mat("ChairSage", SAGE, roughness=0.95)
    cushion = mat("CushionGold", GOLD, roughness=0.9)
    wood = mat("LegWood", WOOD_DARK, roughness=0.65)
    box("ChairSeat", (0, 0, 1.02), (1.85, 1.65, 0.42), fabric, bevel=0.16,
        subdiv=1)
    box("ChairBack", (0, 0.82, 1.95), (1.85, 0.34, 1.75), fabric,
        rot=(-0.10, 0, 0), bevel=0.16, subdiv=1)
    for sx in (-1.02, 1.02):
        box("ChairArm", (sx, 0.05, 1.52), (0.34, 1.55, 0.34), fabric,
            bevel=0.13, subdiv=1)
        box("ChairArmPost", (sx, -0.55, 1.12), (0.3, 0.3, 0.75), fabric,
            bevel=0.1)
    box("ChairPillow", (-0.35, 0.48, 1.55), (0.85, 0.24, 0.85), cushion,
        rot=(-0.18, 0, 0.16), bevel=0.14, subdiv=1)
    for sx in (-0.78, 0.78):
        for sy in (-0.62, 0.62):
            limb("ChairLeg", (sx, sy, 0.86),
                 (sx * 1.18, sy * 1.18, 0.30), 0.075, wood, r2=0.055)
    cyl("SideTable", (2.05, -0.35, 0.98), 0.55, 0.09, wood, seg=22)
    cyl("SideTablePost", (2.05, -0.35, 0.58), 0.06, 0.75, wood, seg=12)
    cyl("SideTableBase", (2.05, -0.35, 0.34), 0.36, 0.07, wood, seg=18)
    box("TableBook", (2.05, -0.35, 1.10), (0.62, 0.45, 0.09),
        mat("BookBlue", DUSTY_BLUE, roughness=0.8), rot=(0, 0, 0.3))
    cyl("TableMug", (2.32, -0.62, 1.14), 0.11, 0.2,
        mat("MugWhite", WARM_WHITE, roughness=0.35), seg=14)


def _build_desk_lamp():
    _podium(2.4)
    dark = mat("LampDark", CHARCOAL, metallic=0.5, roughness=0.4)
    gold = mat("AccentGold", GOLD, metallic=0.9, roughness=0.28)
    box("DeskSurface", (0, 0.25, 0.36), (3.6, 2.2, 0.14),
        mat("DeskWood", WOOD, roughness=0.65), bevel=0.03)
    cyl("LampBase", (-1.05, 0.45, 0.52), 0.55, 0.16, dark, seg=24)
    torus("LampBaseTrim", (-1.05, 0.45, 0.61), 0.55, 0.04, gold,
          major=32, minor=8)
    limb("LampArmLow", (-1.05, 0.45, 0.6), (-0.72, 0.35, 2.05), 0.07, dark)
    ball("LampJoint", (-0.72, 0.35, 2.08), 0.15, gold, seg=14, rings=9)
    limb("LampArmHigh", (-0.72, 0.35, 2.08), (0.55, 0.05, 2.72), 0.065,
         dark)
    ball("LampJoint2", (0.58, 0.05, 2.74), 0.14, gold, seg=14, rings=9)
    cone("LampShade", (0.92, -0.12, 2.55), 0.62, 0.85, dark,
         rot=(0.85, 0, -0.55), seg=24)
    bulb = ball("LampBulb", (1.08, -0.38, 2.28), 0.24,
                mat("BulbGlow", (1, 0.92, 0.75), emission=(1, 0.88, 0.62),
                    emission_strength=2.6), seg=16, rings=10)
    _anim_pulse(bulb, 0.05)
    cone("LightBeam", (1.25, -0.55, 1.45), 0.95, 1.7,
         mat("Beam", (1.0, 0.90, 0.68), roughness=1.0, alpha=0.18,
             emission=(1.0, 0.88, 0.60), emission_strength=0.5),
         rot=(math.pi + 0.35, 0, -0.3), seg=24)
    box("OpenBookLeft", (0.95, -0.45, 0.50), (1.05, 1.35, 0.07),
        mat("PageWhite", (0.97, 0.95, 0.90), roughness=0.9),
        rot=(0, 0.07, 0.15), bevel=0.02)
    box("OpenBookRight", (1.95, -0.62, 0.50), (1.05, 1.35, 0.07),
        mat("PageWhite", (0.97, 0.95, 0.90), roughness=0.9),
        rot=(0, -0.07, 0.15), bevel=0.02)
    for i in range(4):
        box("BookLine", (0.95, -0.85 + i * 0.28, 0.55), (0.78, 0.07, 0.02),
            mat("InkGrey", (0.45, 0.45, 0.48), roughness=0.9),
            rot=(0, 0, 0.15))
    cyl("PencilCup", (-1.65, -0.55, 0.68), 0.26, 0.5, gold, seg=16)
    for i, col in enumerate(((0.88, 0.35, 0.35), (0.35, 0.60, 0.92),
                             (0.45, 0.78, 0.48))):
        limb("Pencil", (-1.72 + i * 0.1, -0.55, 0.85),
             (-1.88 + i * 0.16, -0.62, 1.45), 0.035,
             mat("Pencil%d" % i, col, roughness=0.7))


def _build_backpack():
    _podium(2.4)
    fabric = mat("PackTeal", (0.16, 0.48, 0.52), roughness=0.92)
    dark = mat("PackDark", (0.12, 0.20, 0.24), roughness=0.9)
    gold = mat("AccentGold", GOLD, metallic=0.8, roughness=0.35)
    box("PackBody", (0, 0, 1.72), (2.05, 1.15, 2.75), fabric, bevel=0.34,
        subdiv=1)
    box("PackFlap", (0, -0.18, 2.92), (2.12, 1.22, 0.72), dark, bevel=0.24,
        subdiv=1)
    box("FrontPocket", (0, -0.66, 1.35), (1.35, 0.34, 1.35),
        mat("PocketGold", (0.85, 0.68, 0.38), roughness=0.9), bevel=0.18,
        subdiv=1)
    box("PocketZipper", (0, -0.86, 1.92), (1.05, 0.05, 0.09), dark)
    box("MainZipper", (0, -0.62, 2.48), (1.65, 0.05, 0.1), gold)
    torus("PackHandle", (0, 0, 3.32), 0.42, 0.09, dark,
          rot=(math.pi / 2, 0, 0), arc=180, start=0, major=24, minor=10)
    for sx in (-0.62, 0.62):
        torus("ShoulderStrap", (sx, 0.72, 1.95), 0.85, 0.13, dark,
              rot=(0, math.pi / 2, 0), arc=210, start=-105, major=30,
              minor=10)
        box("StrapBuckle", (sx, -0.64, 2.55), (0.34, 0.08, 0.42), gold,
            bevel=0.04)
    cyl("SideBottle", (1.22, 0, 1.05), 0.30, 1.05,
        mat("BottleBlue", (0.30, 0.62, 0.92), roughness=0.25, alpha=0.85),
        seg=18)
    cyl("BottleCap", (1.22, 0, 1.68), 0.17, 0.22, gold, seg=14)
    box("SidePocket", (1.12, 0, 0.72), (0.42, 0.85, 0.85), dark, bevel=0.12)
    ball("PackBadge", (-0.55, -0.88, 1.35), (0.24, 0.05, 0.24), gold,
         seg=18, rings=11)
    box("PackPatch", (0.42, -0.86, 1.05), (0.55, 0.05, 0.38),
        mat("PatchRed", (0.85, 0.38, 0.36), roughness=0.9), bevel=0.04)


def _build_coffee_cup():
    _podium(2.2)
    cup = mat("CupWhite", (0.96, 0.94, 0.90), roughness=0.35)
    sleeve = mat("SleeveKraft", (0.72, 0.54, 0.36), roughness=0.9)
    coffee = mat("Coffee", (0.24, 0.14, 0.08), roughness=0.25)
    cyl("Saucer", (0, 0, 0.40), 1.25, 0.12, cup, r_top=1.38, seg=32)
    cyl("Cup", (0, 0, 1.42), 0.78, 1.95, cup, r_top=0.98, seg=30)
    cyl("CupSleeve", (0, 0, 1.28), 0.88, 0.85, sleeve, r_top=0.94, seg=30)
    cyl("CoffeeTop", (0, 0, 2.42), 0.92, 0.08, coffee, seg=30)
    ball("LatteHeart", (0, 0, 2.48), (0.34, 0.30, 0.035),
         mat("LatteFoam", (0.94, 0.84, 0.66), roughness=0.7),
         seg=18, rings=10)
    torus("CupLogo", (0, -0.96, 1.32), 0.34, 0.055,
          mat("LogoGold", GOLD, metallic=0.85, roughness=0.3),
          rot=(math.pi / 2, 0, 0), major=28, minor=8)
    limb("Straw", (0.35, 0.15, 2.35), (0.85, 0.35, 3.55), 0.09,
         mat("StrawRed", (0.88, 0.32, 0.34), roughness=0.55))
    limb("StrawStripe", (0.58, 0.25, 2.95), (0.85, 0.35, 3.55), 0.095,
         mat("StrawWhite", WARM_WHITE, roughness=0.55))
    for i in range(3):
        steam = torus("Steam", (-0.38 + i * 0.38, 0.1, 2.95 + i * 0.28),
                      0.30, 0.055,
                      mat("SteamWhite", (0.96, 0.97, 0.99), roughness=1.0,
                          alpha=0.55),
                      rot=(math.pi / 2, 0, 0.4), arc=210, start=0,
                      major=24, minor=8)
        _anim_bob(steam, 0.16)
    bean = mat("CoffeeBean", (0.32, 0.19, 0.11), roughness=0.55)
    for i in range(9):
        a = i * 2.4
        ball("Bean", (1.55 * math.cos(a), 1.35 * math.sin(a), 0.42),
             (0.20, 0.14, 0.11), bean, seg=12, rings=8)
    box("SugarPacket", (1.55, -0.95, 0.48), (0.72, 0.5, 0.08),
        mat("PacketGold", GOLD, metallic=0.6, roughness=0.45),
        rot=(0, 0, 0.4), bevel=0.03)


# ======================================================= v14 logos
def _build_logo_crown():
    gold = _logo_base("ROYAL")
    box("CrownBase", (0, 0.35, 2.72), (1.85, 0.42, 0.5), gold, bevel=0.09)
    for i, x in enumerate((-0.72, 0, 0.72)):
        h = 1.05 if i == 1 else 0.8
        cone("CrownPoint", (x, 0.35, 2.95 + h / 2), 0.34, h, gold, seg=4)
        gem = ball("CrownGem", (x, 0.12, 2.72), 0.15,
                   mat("Gem%d" % i,
                       ((0.88, 0.25, 0.35), (0.25, 0.65, 0.95),
                        (0.30, 0.85, 0.50))[i],
                       roughness=0.15, emission=(0.88, 0.25, 0.35),
                       emission_strength=0.5), seg=14, rings=9)
        _anim_pulse(gem, 0.1)
    ball("CrownOrb", (0, 0.35, 4.22), 0.2, gold, seg=16, rings=10)


def _build_logo_leaf():
    green = (0.38, 0.72, 0.42)
    accent = _logo_base("ECO", accent=green)
    leaf = ball("LeafMark", (0.12, 0.35, 3.05), (0.72, 0.24, 1.05), accent,
                seg=22, rings=14)
    leaf.rotation_euler = (0, 0, -0.55)
    _anim_bob(leaf, 0.07)
    limb("LeafStem", (-0.55, 0.28, 2.25), (0.55, 0.28, 3.85), 0.055,
         mat("StemDark", (0.18, 0.42, 0.24), roughness=0.8))
    ball("LeafDrop", (0.95, 0.3, 2.45), (0.24, 0.16, 0.36),
         mat("DropBlue", (0.30, 0.70, 0.95), roughness=0.12,
             emission=(0.25, 0.65, 0.95), emission_strength=0.7),
         seg=16, rings=10)
    torus("LeafRing", (0, 0.32, 3.05), 1.12, 0.055, accent,
          rot=(0.35, 0.2, 0), arc=285, start=25, major=40, minor=8)


def _build_logo_rocket():
    accent = _logo_base("ORBIT", accent=(0.35, 0.75, 1.0))
    body = mat("RocketWhite", WARM_WHITE, metallic=0.3, roughness=0.35)
    cyl("LogoRocketBody", (0, 0.35, 3.05), 0.46, 1.45, body,
        rot=(0, 0.45, 0), seg=22)
    cone("LogoRocketNose", (0.34, 0.35, 3.92), 0.46, 0.72, accent,
         rot=(0, 0.45, 0), seg=22)
    cyl("LogoRocketWindow", (-0.05, 0.02, 3.35), 0.20, 0.08,
        mat("WindowBlue", (0.15, 0.55, 0.90), roughness=0.12,
            emission=(0.12, 0.50, 0.90), emission_strength=0.9),
        rot=(math.pi / 2, 0, 0), seg=18)
    for side in (-1, 1):
        box("LogoRocketFin", (side * 0.52 - 0.28, 0.35, 2.48),
            (0.55, 0.14, 0.75), accent, rot=(0, 0.45, side * 0.35),
            bevel=0.05)
    flame = cone("LogoFlame", (-0.48, 0.35, 2.05), 0.30, 0.8,
                 mat("FlameGlow", (1.0, 0.62, 0.18),
                     emission=(1.0, 0.55, 0.12), emission_strength=2.2),
                 rot=(math.pi, -0.45, 0), seg=16)
    _anim_pulse(flame, 0.16)
    ring = torus("OrbitRing", (0, 0.32, 3.05), 1.25, 0.05, accent,
                 rot=(1.15, 0, 0.45), major=44, minor=8)
    _anim_spin(ring, axis="Z")
    ball("OrbitPlanet", (1.18, 0.15, 3.62), 0.2,
         mat("PlanetGold", GOLD, metallic=0.85, roughness=0.3),
         seg=16, rings=10)


def _build_logo_play():
    accent = _logo_base("PLAY", accent=(0.95, 0.42, 0.45))
    ring = torus("PlayRing", (0, 0.35, 3.05), 0.95, 0.16, accent,
                 rot=(math.pi / 2, 0, 0), major=44, minor=12)
    _anim_spin(ring, axis="Y")
    tri = _triangle_plate("PlayTriangle", (0.12, 0.28, 3.05), 1.05, 1.25,
                          0.34, mat("PlayWhite", WARM_WHITE, roughness=0.4))
    _anim_pulse(tri, 0.07)
    for i, (x, z) in enumerate(((-1.45, 3.85), (1.5, 2.35), (1.35, 3.95))):
        ball("PlayDot", (x, 0.3, z), 0.14,
             mat("Dot%d" % i, (GOLD, (0.35, 0.75, 1.0),
                               (0.45, 0.85, 0.55))[i],
                 roughness=0.4, emission=(GOLD, (0.35, 0.75, 1.0),
                                          (0.45, 0.85, 0.55))[i],
                 emission_strength=0.8), seg=12, rings=8)


def _build_logo_heart():
    pink = (0.94, 0.38, 0.55)
    accent = _logo_base("LOVE", accent=pink)
    heart_m = mat("HeartPink", pink, roughness=0.28, emission=pink,
                  emission_strength=0.35)
    for part in _heart((0, 0.35, 3.05), 1.15, heart_m):
        _anim_pulse(part, 0.08)
    torus("HeartRing", (0, 0.38, 3.05), 1.18, 0.05, accent,
          rot=(0.3, 0.25, 0), arc=300, start=30, major=44, minor=8)
    for x, z, s in ((-1.35, 3.8, 0.42), (1.42, 2.5, 0.34)):
        for part in _heart((x, 0.3, z), s, heart_m):
            _anim_bob(part, 0.12)


def _build_logo_diamond():
    cyan = (0.40, 0.85, 1.0)
    accent = _logo_base("GEM", accent=cyan)
    gem_m = mat("Diamond", cyan, roughness=0.08, alpha=0.82,
                emission=cyan, emission_strength=0.55)
    cyl("DiamondTop", (0, 0.35, 3.55), 0.95, 0.55, gem_m, r_top=0.62,
        seg=6)
    point = cone("DiamondPoint", (0, 0.35, 2.72), 0.95, 1.15, gem_m,
                 rot=(math.pi, 0, 0), seg=6)
    _anim_spin(point, axis="Z")
    torus("DiamondSetting", (0, 0.35, 3.86), 0.66, 0.07,
          mat("SettingGold", GOLD, metallic=0.95, roughness=0.25),
          major=32, minor=8)
    for i, (x, z) in enumerate(((-1.4, 3.95), (1.45, 3.65), (1.25, 2.35))):
        spark = cone("Sparkle", (x, 0.3, z), 0.16, 0.55,
                     mat("Sparkle%d" % i, WARM_WHITE, roughness=0.3,
                         emission=(1, 0.95, 0.85), emission_strength=1.6),
                     seg=4)
        _anim_pulse(spark, 0.2)


# ====================================================== v14 nature
def _build_desert():
    sand = mat("Sand", (0.90, 0.74, 0.48), roughness=1.0)
    sand_d = mat("SandDark", (0.82, 0.64, 0.40), roughness=1.0)
    ground_disc(9.0, sand, "GroundDesert")
    for x, y, rx, rz in ((-4.8, 3.4, 3.4, 1.15), (3.9, 4.2, 4.0, 1.45),
                         (-5.8, -2.6, 2.8, 0.8), (6.0, -3.2, 3.1, 0.95)):
        ball("Dune", (x, y, 0), (rx, rx * 0.62, rz), sand_d,
             seg=22, rings=12)
    cyl("Oasis", (0.4, -1.4, 0.07), 2.55, 0.12,
        mat("OasisWater", (0.16, 0.58, 0.78), roughness=0.1, alpha=0.94),
        seg=36)
    ball("OasisShine", (-0.5, -2.0, 0.15), (1.0, 0.36, 0.03),
         mat("WaterShine", (0.78, 0.92, 0.99), roughness=0.15,
             emission=(0.55, 0.78, 0.95), emission_strength=0.4),
         seg=16, rings=8)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("PalmLeaf", (0.28, 0.58, 0.34), roughness=0.95)
    _palm(-2.5, -0.5, 1.35, trunk, leaf)
    _palm(3.1, -2.6, 1.1, trunk, leaf, name="Palm2")
    _palm(2.6, 1.2, 0.9, trunk, leaf, name="Palm3")
    cactus = mat("Cactus", (0.30, 0.62, 0.38), roughness=0.9)
    for x, y, s in ((-4.3, -3.6, 1.0), (5.2, 0.6, 0.8)):
        cyl("CactusBody", (x, y, 0.95 * s), 0.30 * s, 1.9 * s, cactus,
            seg=14)
        ball("CactusTop", (x, y, 1.92 * s), 0.30 * s, cactus,
             seg=14, rings=9)
        limb("CactusArm", (x + 0.3 * s, y, 1.15 * s),
             (x + 0.72 * s, y, 1.15 * s), 0.16 * s, cactus)
        limb("CactusArmUp", (x + 0.72 * s, y, 1.15 * s),
             (x + 0.72 * s, y, 1.65 * s), 0.16 * s, cactus)
        ball("CactusFlower", (x, y - 0.28 * s, 2.05 * s), 0.13 * s,
             mat("FlowerPink", (0.94, 0.50, 0.62), roughness=0.8),
             seg=10, rings=7)
    sun = ball("Sun", (-5.6, 5.4, 6.4), 0.95,
               mat("SunGlow", (1.0, 0.80, 0.38), emission=(1.0, 0.75, 0.30),
                   emission_strength=2.0), seg=22, rings=14)
    _anim_pulse(sun, 0.04)
    rock = mat("Rock", (0.62, 0.52, 0.44), roughness=1.0)
    for x, y, r in ((-3.4, -4.3, 0.55), (4.6, -4.6, 0.7), (-6.2, 0.8, 0.5)):
        ball("Rock", (x, y, r * 0.45), (r, r * 0.85, r * 0.6), rock,
             seg=12, rings=8)
    prism("DesertTent", (-1.8, 2.9, 0.75), 2.3, 2.0, 1.5,
          mat("TentCanvas", (0.92, 0.84, 0.68), roughness=0.95),
          rot=(0, 0, 0.35))


def _build_snow_forest():
    snow = mat("Snow", (0.96, 0.97, 0.99), roughness=0.9)
    pine = mat("PineLeaf", (0.20, 0.44, 0.32), roughness=0.95)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    ground_disc(9.0, snow, "GroundSnow")
    cyl("FrozenLake", (1.4, -2.5, 0.06), 3.1, 0.1,
        mat("Ice", (0.62, 0.82, 0.95), roughness=0.12, alpha=0.95), seg=36)
    for x, y, s in ((-5.2, 1.8, 1.6), (-3.6, 3.6, 1.35), (4.9, 2.2, 1.55),
                    (3.7, 4.0, 1.25), (-6.1, -1.6, 1.3), (6.2, -0.8, 1.2),
                    (-1.8, 4.6, 1.45)):
        tree(x, y, s, trunk, pine, pine=True, name="SnowPine")
        cone("SnowCap", (x, y, 2.62 * s), 0.42 * s, 0.75 * s, snow, seg=12)
    mtn = mat("Mountain", (0.55, 0.62, 0.74), roughness=1.0)
    for x, y, r, h in ((-5.4, 6.2, 3.2, 5.2), (4.8, 6.6, 3.8, 6.2)):
        cone("SnowMountain", (x, y, h / 2), r, h, mtn, seg=9)
        cone("MountainSnow", (x, y, h - h * 0.18), r * 0.38, h * 0.36,
             snow, seg=9)
    # Cabin with snowy roof and warm window.
    box("Cabin", (-3.3, -2.6, 0.72), (2.2, 1.8, 1.45),
        mat("CabinWood", WOOD, roughness=0.85), bevel=0.04)
    prism("CabinRoof", (-3.3, -2.6, 1.88), 2.6, 2.2, 1.0,
          mat("RoofSnow", (0.96, 0.97, 0.99), roughness=0.9))
    box("CabinDoor", (-3.3, -3.54, 0.62), (0.58, 0.07, 1.15),
        mat("CabinDoor", WOOD_DARK, roughness=0.9))
    box("CabinWindow", (-2.55, -3.54, 0.95), (0.5, 0.07, 0.5),
        mat("CabinGlow", (0.98, 0.84, 0.55),
            emission=(1.0, 0.82, 0.5), emission_strength=1.4))
    # Snowman.
    ball("SnowmanBase", (3.9, -3.4, 0.55), 0.62, snow, seg=20, rings=12)
    ball("SnowmanBody", (3.9, -3.4, 1.42), 0.46, snow, seg=18, rings=11)
    ball("SnowmanHead", (3.9, -3.4, 2.12), 0.34, snow, seg=16, rings=10)
    cone("CarrotNose", (3.9, -3.82, 2.12), 0.09, 0.42,
         mat("Carrot", (0.94, 0.52, 0.18), roughness=0.8),
         rot=(-math.pi / 2, 0, 0), seg=10)
    cyl("SnowmanHat", (3.9, -3.4, 2.52), 0.30, 0.34,
        mat("HatDark", CHARCOAL, roughness=0.8), seg=16)
    cyl("HatBrim", (3.9, -3.4, 2.38), 0.46, 0.06,
        mat("HatDark", CHARCOAL, roughness=0.8), seg=18)
    for side in (-1, 1):
        limb("SnowmanArm", (3.9 + side * 0.42, -3.4, 1.55),
             (3.9 + side * 1.05, -3.55, 1.95), 0.045, trunk)
        ball("SnowmanEye", (3.9 + side * 0.12, -3.72, 2.24), 0.045,
             mat("EyeDark", CHARCOAL, roughness=0.6), seg=8, rings=6)
    torus("SnowmanScarf", (3.9, -3.4, 1.82), 0.34, 0.10,
          mat("ScarfRed", (0.85, 0.30, 0.32), roughness=0.95),
          major=22, minor=9)
    for i in range(18):
        a = i * 2.4
        flake = ball("Snowflake", (6.5 * math.cos(a), 4.5 * math.sin(a),
                                   2.2 + (i % 6) * 0.85), 0.09, snow,
                     seg=8, rings=6)
        _anim_bob(flake, -0.35)


def _build_beach():
    sand = mat("Sand", (0.92, 0.80, 0.56), roughness=1.0)
    water = mat("SeaWater", (0.14, 0.55, 0.80), roughness=0.12, alpha=0.94)
    ground_disc(9.0, sand, "GroundBeach")
    box("Sea", (0, -5.4, 0.05), (17, 6.4, 0.1), water)
    for i in range(4):
        foam = torus("WaveFoam", (-4.5 + i * 3.0, -2.55 - 0.35 * (i % 2),
                                  0.13), 1.15, 0.09,
                     mat("FoamWhite", WARM_WHITE, roughness=0.9),
                     arc=180, start=180, major=28, minor=8)
        foam.scale = (1, 0.45, 0.35)
        _anim_bob(foam, 0.04)
    # Umbrella, towel, beach ball, bucket.
    limb("UmbrellaPole", (-2.4, 0.6, 0), (-2.15, 0.45, 2.65), 0.05,
         mat("PoleWood", WOOD_DARK, roughness=0.8))
    cone("Umbrella", (-2.1, 0.42, 2.85), 1.85, 0.75,
         mat("UmbrellaRed", (0.88, 0.38, 0.36), roughness=0.85),
         rot=(0.12, 0.1, 0), seg=18)
    cone("UmbrellaStripe", (-2.1, 0.42, 2.92), 1.25, 0.62,
         mat("UmbrellaWhite", WARM_WHITE, roughness=0.85),
         rot=(0.12, 0.1, 0), seg=18)
    box("Towel", (-2.3, -0.75, 0.06), (2.5, 1.35, 0.07),
        mat("TowelBlue", (0.35, 0.65, 0.92), roughness=1.0), bevel=0.03)
    for i in range(4):
        box("TowelStripe", (-3.15 + i * 0.58, -0.75, 0.11),
            (0.28, 1.35, 0.03), mat("TowelWhite", WARM_WHITE, roughness=1.0))
    ball_obj = ball("BeachBall", (1.3, -0.9, 0.58), 0.58,
                    mat("BallWhite", WARM_WHITE, roughness=0.4),
                    seg=22, rings=14)
    _anim_bob(ball_obj, 0.14)
    for i, col in enumerate(((0.88, 0.38, 0.36), (0.97, 0.76, 0.34),
                             (0.35, 0.65, 0.92))):
        torus("BallStripe", (1.3, -0.9, 0.58), 0.58, 0.09,
              mat("BallStripe%d" % i, col, roughness=0.45),
              rot=(i * 1.05, 0.4, 0), major=30, minor=8)
    cyl("Bucket", (2.65, 0.35, 0.34), 0.36, 0.62,
        mat("BucketYellow", (0.97, 0.76, 0.34), roughness=0.6), r_top=0.45,
        seg=18)
    torus("BucketHandle", (2.65, 0.35, 0.68), 0.42, 0.04,
          mat("HandleRed", (0.88, 0.38, 0.36), roughness=0.6),
          rot=(math.pi / 2, 0, 0), arc=180, start=0, major=24, minor=8)
    ball("SandCastle", (4.3, 1.5, 0.45), (0.85, 0.75, 0.55),
         mat("CastleSand", (0.88, 0.74, 0.50), roughness=1.0),
         seg=18, rings=11)
    for dx in (-0.55, 0.55):
        cyl("CastleTower", (4.3 + dx, 1.5, 0.85), 0.30, 1.15,
            mat("CastleSand", (0.88, 0.74, 0.50), roughness=1.0), seg=14)
        cone("CastleRoof", (4.3 + dx, 1.5, 1.68), 0.38, 0.55,
             mat("CastleRoof", TERRACOTTA, roughness=0.9), seg=14)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("PalmLeaf", (0.28, 0.58, 0.34), roughness=0.95)
    _palm(-5.3, 2.4, 1.45, trunk, leaf)
    _palm(5.9, 3.0, 1.2, trunk, leaf, name="Palm2")
    sun = ball("Sun", (5.8, 5.6, 6.6), 0.9,
               mat("SunGlow", (1.0, 0.82, 0.40), emission=(1.0, 0.78, 0.32),
                   emission_strength=2.0), seg=22, rings=14)
    _anim_pulse(sun, 0.04)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-4.6, 4.8, 6.8, 1.2, cloud)
    _cloud(1.8, 5.6, 7.6, 1.4, cloud)


def _build_waterfall():
    grass = mat("Grass", (0.36, 0.58, 0.36), roughness=1.0)
    rock = mat("Rock", (0.50, 0.52, 0.56), roughness=0.95)
    rock_d = mat("RockDark", (0.38, 0.40, 0.44), roughness=0.95)
    water = mat("FallsWater", (0.45, 0.78, 0.98), roughness=0.08,
                alpha=0.72, emission=(0.30, 0.65, 0.95),
                emission_strength=0.35)
    ground_disc(9.0, grass, "GroundFalls")
    for x, y, z, w, h in ((-3.4, 3.6, 2.2, 4.2, 4.4), (3.4, 3.6, 2.2, 4.2, 4.4),
                          (0, 4.6, 3.1, 3.4, 2.4)):
        box("Cliff", (x, y, z), (w, 2.6, h), rock, bevel=0.18)
    for i in range(7):
        ball("CliffRock", (-4.6 + i * 1.55, 2.45, 0.55 + (i % 3) * 0.5),
             (0.75, 0.6, 0.62), rock_d, seg=12, rings=8)
    falls = box("Waterfall", (0, 2.85, 2.55), (1.85, 0.22, 4.6), water,
                bevel=0.08)
    _anim_bob(falls, -0.10)
    for sx in (-0.55, 0.55):
        box("FallsStreak", (sx, 2.70, 2.55), (0.34, 0.08, 4.3),
            mat("FallsWhite", (0.92, 0.98, 1.0), roughness=0.2, alpha=0.8))
    cyl("TopRiver", (0, 4.35, 4.42), 1.15, 0.14, water, seg=26)
    cyl("Pool", (0, -0.7, 0.07), 3.6, 0.13,
        mat("PoolWater", (0.16, 0.56, 0.84), roughness=0.1, alpha=0.94),
        seg=38)
    for i in range(6):
        a = i * 1.05
        mist = ball("Mist", (1.35 * math.cos(a), 1.55 + 0.7 * math.sin(a),
                             0.42), (0.62, 0.45, 0.34),
                    mat("MistWhite", (0.96, 0.98, 1.0), roughness=1.0,
                        alpha=0.55), seg=14, rings=9)
        _anim_bob(mist, 0.14)
    rainbow_cols = [(0.90, 0.35, 0.35), (0.97, 0.70, 0.30),
                    (0.97, 0.88, 0.40), (0.45, 0.82, 0.50),
                    (0.38, 0.62, 0.95)]
    for i, col in enumerate(rainbow_cols):
        torus("Rainbow", (0, 3.9, 4.1), 3.5 - i * 0.24, 0.11,
              mat("Rainbow%d" % i, col, roughness=0.7, emission=col,
                  emission_strength=0.45),
              rot=(math.pi / 2, 0, 0), arc=180, start=0, major=40, minor=8)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    pine = mat("PineLeaf", (0.22, 0.48, 0.32), roughness=0.95)
    for x, y, s in ((-5.4, 0.6, 1.45), (5.5, 0.8, 1.35), (-4.4, -2.8, 1.15),
                    (4.7, -2.6, 1.25)):
        tree(x, y, s, trunk, pine, pine=True, name="FallsPine")
    for x, y, r in ((-3.2, -3.6, 0.6), (3.5, -3.9, 0.75), (2.4, -4.4, 0.45)):
        ball("PoolRock", (x, y, r * 0.45), (r, r * 0.85, r * 0.6), rock,
             seg=12, rings=8)


def _build_volcano():
    ash = mat("AshGround", (0.34, 0.32, 0.34), roughness=1.0)
    rock = mat("VolcanoRock", (0.42, 0.36, 0.34), roughness=0.98)
    lava = mat("Lava", (1.0, 0.42, 0.10), roughness=0.35,
               emission=(1.0, 0.36, 0.06), emission_strength=2.2)
    ground_disc(9.0, ash, "GroundVolcano")
    cone("Volcano", (0, 1.2, 2.7), 4.6, 5.4, rock, seg=18)
    cyl("Crater", (0, 1.2, 5.42), 1.25, 0.28,
        mat("CraterDark", (0.20, 0.16, 0.15), roughness=1.0), seg=22)
    lava_top = cyl("LavaTop", (0, 1.2, 5.58), 1.02, 0.16, lava, seg=22)
    _anim_pulse(lava_top, 0.05)
    for i, a in enumerate((0.5, 2.4, 4.3)):
        x = 2.55 * math.cos(a)
        y = 1.2 + 2.55 * math.sin(a)
        box("LavaStream", (x, y - 0.55, 2.65), (0.62, 0.18, 4.5), lava,
            rot=(0.62 * math.sin(a), -0.62 * math.cos(a), 0), bevel=0.08)
        ball("LavaPool", (x * 1.55, 1.2 + (y - 1.2) * 1.55 - 0.9, 0.10),
             (0.95, 0.7, 0.12), lava, seg=18, rings=10)
    smoke = mat("Smoke", (0.55, 0.55, 0.58), roughness=1.0, alpha=0.75)
    for i in range(5):
        puff = ball("SmokePuff", (0.35 * i, 1.35 + 0.22 * i, 6.25 + i * 0.72),
                    (0.72 + i * 0.20, 0.58 + i * 0.15, 0.52 + i * 0.12),
                    smoke, seg=16, rings=10)
        _anim_bob(puff, 0.28)
    for i in range(12):
        a = i * 2.4
        ember = ball("Ember", (2.1 * math.cos(a), 1.2 + 1.7 * math.sin(a),
                               5.9 + (i % 4) * 0.55), 0.10, lava,
                     seg=8, rings=6)
        _anim_bob(ember, 0.3)
    trunk = mat("DeadTrunk", (0.24, 0.18, 0.14), roughness=1.0)
    for x, y in ((-5.2, -2.4), (5.4, -2.8), (-4.2, 2.8)):
        limb("DeadTree", (x, y, 0), (x + 0.25, y, 1.9), 0.13, trunk,
             r2=0.07)
        limb("DeadBranch", (x + 0.18, y, 1.45), (x + 1.0, y - 0.2, 2.25),
             0.06, trunk, r2=0.03)
        limb("DeadBranch2", (x + 0.22, y, 1.7), (x - 0.75, y + 0.15, 2.4),
             0.055, trunk, r2=0.03)
    for x, y, r in ((-3.6, -4.2, 0.7), (3.9, -4.5, 0.85), (6.1, 0.8, 0.6),
                    (-6.3, 0.4, 0.65)):
        ball("AshRock", (x, y, r * 0.45), (r, r * 0.85, r * 0.6),
             mat("RockDark", (0.30, 0.28, 0.30), roughness=1.0),
             seg=12, rings=8)
    cone("SmallCone", (-5.6, 4.4, 1.15), 1.9, 2.3, rock, seg=14)
    cyl("SmallLava", (-5.6, 4.4, 2.34), 0.42, 0.12, lava, seg=16)


def _build_autumn_park():
    grass = mat("AutumnGrass", (0.55, 0.62, 0.36), roughness=1.0)
    trunk = mat("Trunk", (0.36, 0.24, 0.15), roughness=1.0)
    ground_disc(8.2, grass, "GroundPark")
    cols = [(0.90, 0.52, 0.24), (0.85, 0.36, 0.26), (0.96, 0.72, 0.32),
            (0.72, 0.42, 0.30)]
    for i, (x, y, s) in enumerate(((-4.6, 1.8, 1.55), (-1.8, 3.4, 1.3),
                                   (2.2, 3.2, 1.5), (5.0, 1.5, 1.25),
                                   (-5.4, -2.2, 1.15), (5.6, -2.4, 1.35))):
        tree(x, y, s, trunk, mat("AutumnLeaf%d" % i, cols[i % 4],
                                 roughness=0.95), name="AutumnTree")
    for i in range(26):
        a = i * 2.39
        r = 1.2 + 5.6 * ((i * 37) % 10) / 10.0
        leaf = ball("FallenLeaf", (r * math.cos(a), r * math.sin(a) - 0.6,
                                   0.07), (0.24, 0.17, 0.035),
                    mat("Leaf%d" % (i % 4), cols[i % 4], roughness=1.0),
                    seg=10, rings=6)
        leaf.rotation_euler = (0, 0, a)
    for i in range(6):
        cyl("PathStone", (0.45 * math.sin(i * 1.1), -5.2 + i * 1.05, 0.05),
            0.55, 0.09, mat("Stone", (0.78, 0.74, 0.67), roughness=1.0),
            seg=14)
    wood = mat("BenchWood", WOOD, roughness=0.8)
    for i in range(3):
        box("BenchSlat", (2.6, -1.15 + i * 0.26, 0.72), (2.1, 0.19, 0.07),
            wood)
        box("BenchBack", (2.6, -0.52, 1.08 + i * 0.27), (2.1, 0.07, 0.19),
            wood, rot=(-0.15, 0, 0))
    for sx in (1.75, 3.45):
        box("BenchLeg", (sx, -0.88, 0.35), (0.13, 0.7, 0.7),
            mat("BenchIron", CHARCOAL, roughness=0.6))
    for x, y in ((-3.1, -1.4), (-2.35, -1.75), (4.35, 0.35)):
        ball("Pumpkin", (x, y, 0.34), (0.48, 0.44, 0.38),
             mat("PumpkinOrange", (0.92, 0.52, 0.18), roughness=0.7),
             seg=18, rings=11)
        cyl("PumpkinStem", (x, y, 0.78), 0.07, 0.24,
            mat("StemGreen", (0.32, 0.52, 0.30), roughness=0.95), seg=10)
    limb("LampPost", (-1.6, -3.2, 0), (-1.6, -3.2, 2.7), 0.06,
         mat("LampIron", CHARCOAL, roughness=0.6))
    ball("LampGlobe", (-1.6, -3.2, 2.92), 0.28,
         mat("LampGlow", (1, 0.90, 0.70), emission=(1, 0.86, 0.58),
             emission_strength=1.7), seg=16, rings=10)
    for i in range(7):
        box("FencePost", (-4.8 + i * 1.6, 4.9, 0.5), (0.13, 0.13, 1.0), wood)
    box("FenceRail", (0, 4.9, 0.72), (11.2, 0.07, 0.15), wood)
    box("FenceRailLow", (0, 4.9, 0.35), (11.2, 0.07, 0.15), wood)


# ====================================================== v14 models
def _build_train():
    grass = mat("Grass", (0.40, 0.60, 0.38), roughness=1.0)
    steel = mat("RailSteel", (0.72, 0.74, 0.78), metallic=0.9,
                roughness=0.3)
    wood = mat("SleeperWood", WOOD_DARK, roughness=0.9)
    box("Ground", (0, 0, -0.08), (15, 8.5, 0.16), grass)
    box("TrackBed", (0, -0.4, 0.05), (15, 2.1, 0.1),
        mat("Gravel", (0.58, 0.56, 0.53), roughness=1.0))
    for sy in (-0.95, 0.15):
        box("Rail", (0, sy, 0.20), (15, 0.12, 0.14), steel)
    for i in range(13):
        box("Sleeper", (-6.6 + i * 1.1, -0.4, 0.12), (0.42, 1.85, 0.09), wood)
    body = mat("TrainRed", (0.72, 0.26, 0.26), metallic=0.3, roughness=0.42)
    dark = mat("TrainDark", CHARCOAL, roughness=0.55)
    cyl("Boiler", (2.35, -0.4, 1.35), 0.72, 3.1, body,
        rot=(0, math.pi / 2, 0), seg=24)
    ball("BoilerFront", (3.95, -0.4, 1.35), (0.35, 0.70, 0.70), dark,
         seg=18, rings=11)
    cyl("Chimney", (3.45, -0.4, 2.35), 0.24, 0.75, dark, r_top=0.36, seg=16)
    ball("SteamDome", (2.45, -0.4, 2.12), 0.36,
         mat("DomeGold", GOLD, metallic=0.9, roughness=0.3),
         seg=16, rings=10)
    box("Cab", (0.35, -0.4, 1.55), (1.65, 1.85, 2.15), body, bevel=0.07)
    box("CabRoof", (0.35, -0.4, 2.78), (1.95, 2.1, 0.18), dark, bevel=0.05)
    box("CabWindow", (0.35, -1.36, 1.95), (0.95, 0.06, 0.8),
        mat("CabGlass", (0.70, 0.86, 0.98), roughness=0.15,
            emission=(0.55, 0.75, 0.95), emission_strength=0.6))
    box("TrainBase", (2.0, -0.4, 0.62), (5.2, 1.75, 0.32), dark, bevel=0.05)
    box("Cowcatcher", (4.55, -0.4, 0.55), (0.85, 1.65, 0.85),
        mat("CowcatcherGold", GOLD, metallic=0.7, roughness=0.4),
        rot=(0, 0.6, 0), bevel=0.05)
    for x, r in ((0.35, 0.62), (1.75, 0.62), (3.35, 0.44)):
        for sy in (-1.28, 0.48):
            cyl("TrainWheel", (x, sy, r), r, 0.18, dark,
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("WheelHub", (x, sy - 0.04 if sy < 0 else sy + 0.04, r),
                r * 0.42, 0.22, mat("HubGold", GOLD, metallic=0.85,
                                    roughness=0.32),
                rot=(math.pi / 2, 0, 0), seg=16)
    # Wagon with crates.
    box("Wagon", (-2.85, -0.4, 1.05), (3.1, 1.85, 1.25),
        mat("WagonBlue", DUSTY_BLUE, roughness=0.7), bevel=0.06)
    box("WagonBase", (-2.85, -0.4, 0.42), (3.3, 1.9, 0.26), dark)
    for x in (-3.85, -1.85):
        for sy in (-1.28, 0.48):
            cyl("WagonWheel", (x, sy, 0.42), 0.42, 0.18, dark,
                rot=(math.pi / 2, 0, 0), seg=20)
    for i, x in enumerate((-3.7, -2.85, -2.0)):
        box("WagonCrate", (x, -0.4, 2.05), (0.72, 0.95, 0.72),
            mat("CrateWood", WOOD, roughness=0.85), rot=(0, 0, i * 0.14),
            bevel=0.04)
    smoke = mat("Steam", (0.96, 0.97, 0.99), roughness=1.0, alpha=0.8)
    for i in range(4):
        puff = ball("SteamPuff", (3.45 - i * 0.42, -0.4, 3.05 + i * 0.55),
                    (0.42 + i * 0.16, 0.38 + i * 0.13, 0.36 + i * 0.12),
                    smoke, seg=16, rings=10)
        _anim_bob(puff, 0.24)
    box("Platform", (0.4, 2.25, 0.28), (9.5, 1.9, 0.56),
        mat("PlatformStone", (0.74, 0.71, 0.66), roughness=0.95))
    box("StationSign", (0.4, 2.95, 2.15), (3.4, 0.12, 0.72),
        mat("SignBlue", DUSTY_BLUE, roughness=0.7), bevel=0.04)
    for sx in (-1.1, 1.9):
        limb("SignPost", (sx, 2.95, 0.55), (sx, 2.95, 1.85), 0.06, dark)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    for x, y, s in ((-6.2, 3.0, 1.25), (6.3, 3.1, 1.4), (5.2, -3.2, 1.1)):
        tree(x, y, s, trunk, grass, name="TrainTree")


def _build_boat():
    water = mat("SeaWater", (0.14, 0.52, 0.80), roughness=0.12, alpha=0.95)
    ground_disc(7.6, water, "GroundSea")
    for i in range(5):
        a = i * 1.35
        wave = torus("Wave", (4.9 * math.cos(a), 4.4 * math.sin(a), 0.08),
                     0.95, 0.10, mat("FoamWhite", WARM_WHITE, roughness=0.9),
                     arc=200, start=0, major=28, minor=8)
        wave.scale = (1, 0.55, 0.4)
        _anim_bob(wave, 0.05)
    hull = mat("HullRed", (0.72, 0.30, 0.28), roughness=0.6)
    wood = mat("DeckWood", WOOD, roughness=0.75)
    boat_parts = []
    boat_parts.append(box("Hull", (0, 0, 0.72), (4.6, 1.85, 0.95), hull,
                          bevel=0.22))
    boat_parts.append(cone("Bow", (2.75, 0, 0.72), 0.88, 1.5, hull,
                           rot=(0, math.pi / 2, 0), seg=18))
    boat_parts.append(box("Deck", (0, 0, 1.24), (4.35, 1.62, 0.14), wood,
                          bevel=0.05))
    boat_parts.append(box("HullStripe", (0, -0.94, 0.92), (4.35, 0.06, 0.22),
                          mat("StripeWhite", WARM_WHITE, roughness=0.6)))
    boat_parts.append(limb("Mast", (0.25, 0, 1.25), (0.25, 0, 5.15), 0.07,
                           mat("MastWood", WOOD_DARK, roughness=0.8)))
    sail = _triangle_plate("MainSail", (1.18, 0.06, 3.35), 1.85, 3.15, 0.07,
                           mat("SailWhite", (0.97, 0.95, 0.90),
                               roughness=0.9), rot=(0, 0, math.pi))
    boat_parts.append(sail)
    sail2 = _triangle_plate("FrontSail", (-0.85, -0.06, 3.0), 1.55, 2.55,
                            0.07, mat("SailGold", (0.94, 0.80, 0.52),
                                      roughness=0.9))
    boat_parts.append(sail2)
    flag = _triangle_plate("BoatFlag", (0.72, 0, 5.02), 0.95, 0.52, 0.05,
                           mat("FlagRed", (0.88, 0.32, 0.32), roughness=0.85))
    boat_parts.append(flag)
    boat_parts.append(box("Cabin", (-1.45, 0, 1.62), (1.45, 1.25, 0.72),
                          mat("CabinWhite", WARM_WHITE, roughness=0.7),
                          bevel=0.07))
    boat_parts.append(box("CabinWindow", (-1.45, -0.65, 1.70),
                          (0.95, 0.05, 0.42),
                          mat("CabinGlass", (0.35, 0.65, 0.92),
                              roughness=0.15, emission=(0.30, 0.60, 0.92),
                              emission_strength=0.6)))
    for part in boat_parts:
        _anim_bob(part, 0.10)
    sun = ball("Sun", (-5.4, 4.8, 6.2), 0.85,
               mat("SunGlow", (1.0, 0.82, 0.40), emission=(1.0, 0.78, 0.32),
                   emission_strength=2.0), seg=22, rings=14)
    _anim_pulse(sun, 0.04)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(4.4, 4.4, 6.4, 1.25, cloud)
    _cloud(-2.8, 5.4, 7.2, 1.05, cloud)
    for i, (x, y, z) in enumerate(((-3.8, -2.2, 3.6), (-3.1, -2.7, 3.95),
                                   (3.9, -2.5, 4.1))):
        for side in (-1, 1):
            limb("SeagullWing", (x, y, z),
                 (x + side * 0.55, y, z + 0.22), 0.045,
                 mat("GullWhite", WARM_WHITE, roughness=0.9))


def _build_windmill():
    grass = mat("Grass", (0.42, 0.62, 0.38), roughness=1.0)
    wall = mat("MillWall", (0.93, 0.88, 0.78), roughness=0.9)
    wood = mat("MillWood", WOOD_DARK, roughness=0.85)
    ground_disc(7.4, grass, "GroundMill")
    cyl("MillTower", (0, 0.7, 2.15), 1.55, 4.3, wall, r_top=1.12, seg=22)
    cone("MillRoof", (0, 0.7, 5.05), 1.55, 1.65,
         mat("RoofTerracotta", TERRACOTTA, roughness=0.85), seg=22)
    box("MillDoor", (0, -0.78, 0.95), (0.85, 0.12, 1.85),
        mat("DoorSage", (0.35, 0.50, 0.42), roughness=0.75), bevel=0.05)
    ball("DoorKnob", (0.28, -0.88, 0.95), 0.06,
         mat("KnobGold", GOLD, metallic=0.85, roughness=0.3),
         seg=10, rings=7)
    for z in (2.35, 3.55):
        box("MillWindow", (0, -0.72 if z < 3 else -0.55, z),
            (0.62, 0.09, 0.78),
            mat("WindowGlow", (0.95, 0.84, 0.58),
                emission=(1.0, 0.85, 0.55), emission_strength=0.9))
        box("WindowBar", (0, -0.78 if z < 3 else -0.61, z),
            (0.07, 0.05, 0.78), wood)
    hub = cyl("BladeHub", (0, -0.95, 4.35), 0.34, 0.5,
              mat("HubGold", GOLD, metallic=0.85, roughness=0.32),
              rot=(math.pi / 2, 0, 0), seg=18)
    _anim_spin(hub, axis="Y")
    sail = mat("BladeSail", (0.96, 0.93, 0.86), roughness=0.9)
    for i, ang in enumerate((0.55, 0.55 + math.pi / 2)):
        blade = box("BladeCross", (0, -1.02, 4.35), (4.7, 0.10, 0.52),
                    wood, rot=(0, ang, 0), bevel=0.04)
        _anim_spin(blade, axis="Y")
        panel = box("BladePanel", (0, -1.10, 4.35), (4.15, 0.06, 0.30),
                    sail, rot=(0, ang, 0), bevel=0.03)
        _anim_spin(panel, axis="Y")
    for i in range(5):
        cyl("PathStone", (0.25 * math.sin(i * 1.2), -1.9 - i * 0.9, 0.05),
            0.46, 0.09, mat("Stone", (0.79, 0.75, 0.68), roughness=1.0),
            seg=14)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    for x, y, s in ((-4.4, 0.6, 1.45), (4.6, 1.0, 1.3), (3.8, -2.8, 1.05)):
        tree(x, y, s, trunk, grass, name="MillTree")
    cols = [(0.90, 0.55, 0.45), (0.97, 0.78, 0.38), (0.70, 0.58, 0.92)]
    for i in range(12):
        a = i * 2.4
        ball("MillFlower", (3.4 * math.cos(a), -1.2 + 2.8 * math.sin(a),
                            0.24), 0.14,
             mat("Flower%d" % (i % 3), cols[i % 3], roughness=0.85),
             seg=10, rings=7)
    box("MillFence", (-3.4, -3.4, 0.55), (3.6, 0.09, 0.16), wood)
    box("MillFenceLow", (-3.4, -3.4, 0.28), (3.6, 0.09, 0.16), wood)
    for i in range(4):
        box("FencePost", (-5.0 + i * 1.05, -3.4, 0.42), (0.13, 0.13, 0.85),
            wood)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-4.8, 4.2, 7.0, 1.2, cloud)
    _cloud(4.2, 4.8, 7.8, 1.4, cloud)


def _build_lighthouse():
    water = mat("SeaWater", (0.14, 0.50, 0.78), roughness=0.12, alpha=0.95)
    ground_disc(8.4, water, "GroundSea")
    rock = mat("Rock", (0.48, 0.48, 0.50), roughness=0.98)
    ball("RockIsland", (0, 0.6, 0.15), (3.1, 2.6, 0.95), rock,
         seg=22, rings=12)
    for x, y, r in ((-2.9, -1.5, 0.8), (3.0, -1.2, 0.95), (2.2, 2.5, 0.7),
                    (-2.5, 2.6, 0.65)):
        ball("SeaRock", (x, y, r * 0.35), (r, r * 0.85, r * 0.62), rock,
             seg=14, rings=9)
    white = mat("TowerWhite", WARM_WHITE, roughness=0.7)
    red = mat("TowerRed", (0.82, 0.32, 0.30), roughness=0.65)
    for i in range(5):
        cyl("TowerStripe", (0, 0.6, 1.15 + i * 0.92),
            1.08 - i * 0.09, 0.94, red if i % 2 else white, seg=24)
    cyl("Gallery", (0, 0.6, 5.92), 1.12, 0.22,
        mat("GalleryDark", CHARCOAL, roughness=0.6), seg=24)
    for i in range(10):
        a = i * math.pi / 5
        limb("GalleryRail", (1.02 * math.cos(a), 0.6 + 1.02 * math.sin(a),
                             6.02),
             (1.02 * math.cos(a), 0.6 + 1.02 * math.sin(a), 6.55),
             0.03, mat("RailDark", CHARCOAL, roughness=0.6))
    lamp = cyl("LampRoom", (0, 0.6, 6.48), 0.72, 0.92,
               mat("LampGlass", (1.0, 0.88, 0.55), roughness=0.15,
                   emission=(1.0, 0.85, 0.48), emission_strength=2.0),
               seg=20)
    _anim_pulse(lamp, 0.03)
    cone("LampRoof", (0, 0.6, 7.42), 0.95, 1.0, red, seg=20)
    ball("RoofBall", (0, 0.6, 8.02), 0.16,
         mat("BallGold", GOLD, metallic=0.9, roughness=0.3),
         seg=12, rings=8)
    beam = cone("LightBeam", (3.6, -1.1, 6.35), 1.35, 6.4,
                mat("Beam", (1.0, 0.92, 0.70), roughness=1.0, alpha=0.16,
                    emission=(1.0, 0.90, 0.62), emission_strength=0.6),
                rot=(0, -math.pi / 2 + 0.18, 0), seg=22)
    _anim_bob(beam, 0.10)
    box("TowerDoor", (0, -0.42, 1.05), (0.62, 0.1, 1.35),
        mat("DoorDark", WOOD_DARK, roughness=0.85), bevel=0.04)
    for z in (2.6, 4.15):
        box("TowerWindow", (0, -0.38 if z < 3 else -0.22, z),
            (0.42, 0.08, 0.58),
            mat("WindowGlow", (0.95, 0.84, 0.58),
                emission=(1.0, 0.85, 0.55), emission_strength=1.0))
    box("KeeperHouse", (2.55, 1.85, 0.95), (1.9, 1.6, 1.35), white,
        bevel=0.05)
    prism("KeeperRoof", (2.55, 1.85, 1.95), 2.25, 1.95, 0.85, red)
    box("KeeperWindow", (2.55, 1.0, 1.05), (0.55, 0.07, 0.55),
        mat("WindowGlow", (0.95, 0.84, 0.58),
            emission=(1.0, 0.85, 0.55), emission_strength=1.1))
    for i in range(4):
        wave = torus("Wave", (-5.2 + i * 3.4, -4.3 + (i % 2) * 1.1, 0.08),
                     1.05, 0.10, mat("FoamWhite", WARM_WHITE, roughness=0.9),
                     arc=200, start=0, major=28, minor=8)
        wave.scale = (1, 0.55, 0.4)
        _anim_bob(wave, 0.05)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-5.0, 4.6, 8.4, 1.25, cloud)
    _cloud(4.6, 5.2, 9.2, 1.45, cloud)


def _build_bridge():
    grass = mat("Grass", (0.40, 0.62, 0.38), roughness=1.0)
    water = mat("RiverWater", (0.16, 0.55, 0.84), roughness=0.1, alpha=0.94)
    stone = mat("BridgeStone", (0.72, 0.68, 0.62), roughness=0.92)
    wood = mat("BridgeWood", WOOD, roughness=0.8)
    box("Ground", (0, 0, -0.1), (15, 10, 0.2), grass)
    box("River", (0, 0, 0.03), (15, 3.4, 0.08), water)
    for i in range(5):
        foam = torus("RiverFoam", (-5.6 + i * 2.8, -0.8 + (i % 2) * 1.5,
                                   0.10), 0.85, 0.08,
                     mat("FoamWhite", WARM_WHITE, roughness=0.9),
                     arc=200, start=0, major=26, minor=8)
        foam.scale = (1, 0.5, 0.35)
        _anim_bob(foam, 0.035)
    # Arched deck segments across the river (along Y).
    for i in range(9):
        t = (i - 4) / 4.0
        y = t * 3.1
        z = 1.05 + 0.95 * (1 - t * t)
        box("DeckSegment", (0, y, z), (2.5, 0.92, 0.28), wood,
            rot=(math.atan2(-2 * 0.95 * t / 3.1, 1), 0, 0), bevel=0.04)
        for sx in (-1.18, 1.18):
            limb("RailPost", (sx, y, z + 0.12), (sx, y, z + 0.95), 0.055,
                 mat("RailDark", CHARCOAL, roughness=0.6))
    for sx in (-1.18, 1.18):
        for i in range(8):
            t1, t2 = (i - 4) / 4.0, (i - 3) / 4.0
            limb("Handrail", (sx, t1 * 3.1, 2.0 + 0.95 * (1 - t1 * t1)),
                 (sx, t2 * 3.1, 2.0 + 0.95 * (1 - t2 * t2)), 0.06, wood)
    arch = torus("BridgeArch", (0, 0, 0.15), 3.05, 0.34, stone,
                 rot=(0, math.pi / 2, 0), arc=180, start=0, major=36,
                 minor=10)
    arch.scale = (1, 1, 0.72)
    for sy in (-3.35, 3.35):
        box("BridgeAbutment", (0, sy, 0.55), (3.1, 1.15, 1.1), stone,
            bevel=0.06)
        box("Path", (0, sy * 1.45, 0.06), (2.2, 2.1, 0.1),
            mat("PathStone", (0.79, 0.75, 0.68), roughness=1.0))
    for sx, sy in ((-1.65, -3.2), (1.65, -3.2), (-1.65, 3.2), (1.65, 3.2)):
        limb("BridgeLampPost", (sx, sy, 0), (sx, sy, 2.35), 0.055,
             mat("LampIron", CHARCOAL, roughness=0.6))
        ball("BridgeLamp", (sx, sy, 2.55), 0.24,
             mat("LampGlow", (1, 0.90, 0.70), emission=(1, 0.86, 0.58),
                 emission_strength=1.7), seg=14, rings=9)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    for x, y, s in ((-4.8, 3.4, 1.4), (4.9, 3.6, 1.25), (-5.2, -3.6, 1.2),
                    (5.4, -3.4, 1.45)):
        tree(x, y, s, trunk, grass, name="BridgeTree")
    rock = mat("Rock", (0.55, 0.55, 0.53), roughness=0.98)
    for x, y, r in ((-3.4, -1.1, 0.55), (3.7, 0.9, 0.7), (2.8, -1.35, 0.45)):
        ball("RiverRock", (x, y, r * 0.4), (r, r * 0.85, r * 0.6), rock,
             seg=12, rings=8)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-5.0, 4.4, 7.2, 1.2, cloud)
    _cloud(4.4, 5.0, 8.0, 1.4, cloud)


def _build_camp_tent():
    grass = mat("NightGrass", (0.24, 0.42, 0.30), roughness=1.0)
    ground_disc(8.0, grass, "GroundCamp")
    prism("Tent", (-1.9, 1.35, 1.05), 3.4, 2.9, 2.1,
          mat("TentOrange", (0.92, 0.55, 0.26), roughness=0.9),
          rot=(0, 0, 0.18))
    _triangle_plate("TentDoor", (-1.35, -0.18, 0.88), 1.35, 1.65, 0.08,
                    mat("TentDoor", (0.30, 0.20, 0.14), roughness=0.95),
                    rot=(0, 0, -math.pi / 2 + 0.18))
    limb("TentPole", (-3.45, 1.35, 0), (-3.45, 1.35, 2.35), 0.045,
         mat("PoleWood", WOOD_DARK, roughness=0.85))
    _triangle_plate("TentFlag", (-3.05, 1.35, 2.18), 0.85, 0.48, 0.05,
                    mat("FlagGold", GOLD, roughness=0.85))
    # Campfire with animated flames and log seats.
    for i in range(6):
        a = i * math.pi / 3
        ball("FireStone", (1.65 + 0.78 * math.cos(a),
                           -0.55 + 0.78 * math.sin(a), 0.18),
             (0.30, 0.26, 0.22), mat("Stone", (0.50, 0.50, 0.52),
                                     roughness=0.98), seg=11, rings=7)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        limb("FireLog", (1.65 - 0.55 * math.cos(a), -0.55 - 0.55 * math.sin(a),
                         0.16),
             (1.65 + 0.55 * math.cos(a), -0.55 + 0.55 * math.sin(a), 0.30),
             0.11, mat("LogWood", WOOD_DARK, roughness=0.95))
    for i, (r, h, col) in enumerate(((0.52, 1.15, (1.0, 0.48, 0.12)),
                                     (0.36, 0.9, (1.0, 0.70, 0.20)),
                                     (0.22, 0.65, (1.0, 0.88, 0.45)))):
        flame = cone("CampFlame", (1.65, -0.55, 0.35 + h / 2), r, h,
                     mat("Flame%d" % i, col, roughness=0.6, emission=col,
                         emission_strength=2.4), seg=14)
        _anim_pulse(flame, 0.14)
    for x, y, rz in ((0.15, -1.75, 0.2), (3.25, -1.65, -0.25),
                     (1.7, 0.95, 1.57)):
        cyl("LogSeat", (x, y, 0.32), 0.30, 1.7,
            mat("LogWood", WOOD, roughness=0.9), rot=(0, math.pi / 2, rz),
            seg=14)
    cyl("LanternBase", (3.15, 0.55, 0.18), 0.24, 0.14,
        mat("LanternDark", CHARCOAL, metallic=0.6, roughness=0.45), seg=14)
    cyl("LanternGlass", (3.15, 0.55, 0.52), 0.20, 0.55,
        mat("LanternGlow", (1.0, 0.85, 0.52), roughness=0.2,
            emission=(1.0, 0.82, 0.45), emission_strength=2.0), seg=14)
    cone("LanternTop", (3.15, 0.55, 0.92), 0.30, 0.28,
         mat("LanternDark", CHARCOAL, metallic=0.6, roughness=0.45), seg=14)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    pine = mat("PineLeaf", (0.18, 0.40, 0.28), roughness=0.95)
    for x, y, s in ((-5.2, 2.8, 1.6), (-3.4, 4.4, 1.35), (3.9, 3.6, 1.55),
                    (5.6, 1.2, 1.3), (-5.8, -1.8, 1.25), (5.9, -2.6, 1.15)):
        tree(x, y, s, trunk, pine, pine=True, name="CampPine")
    moon = ball("Moon", (5.2, 5.2, 7.4), 0.72,
                mat("MoonGlow", (0.96, 0.95, 0.88), roughness=0.9,
                    emission=(0.92, 0.92, 0.82), emission_strength=1.1),
                seg=22, rings=14)
    _anim_pulse(moon, 0.03)
    star = mat("StarGlow", (1, 0.97, 0.90), emission=(1, 0.95, 0.85),
               emission_strength=1.8)
    for i in range(20):
        a = i * 2.4
        ball("Star", (7.0 * math.cos(a), 3.6 + 2.2 * math.sin(a),
                      4.6 + (i % 6) * 0.8), 0.085, star, seg=8, rings=6)
    box("CampBackpack", (-0.15, -2.35, 0.62), (0.85, 0.55, 1.15),
        mat("PackTeal", (0.16, 0.48, 0.52), roughness=0.92), bevel=0.16,
        subdiv=1)
    box("CampMug", (2.55, -1.55, 0.68), (0.3, 0.3, 0.34),
        mat("MugRed", (0.85, 0.35, 0.35), roughness=0.5), bevel=0.05)


# ------------------------------------------------------------ v18 scenes
def _build_home_library():
    floor = mat("FloorWood", (0.50, 0.37, 0.25), roughness=0.75)
    wall = mat("WallWarm", (0.84, 0.80, 0.72), roughness=0.95)
    shelf_m = mat("ShelfWood", WOOD_DARK, roughness=0.7)
    box("Floor", (0, 0, -0.05), (7.4, 6.2, 0.1), floor)
    box("BackWall", (0, 3.1, 1.8), (7.4, 0.12, 3.6), wall)
    box("SideWall", (-3.7, 0, 1.8), (0.12, 6.2, 3.6), wall)
    box("Rug", (0.2, 0.2, 0.03), (4.4, 3.4, 0.05),
        mat("RugDeep", (0.42, 0.30, 0.34), roughness=1.0), bevel=0.02)
    book_cols = [TERRACOTTA, DUSTY_BLUE, SAGE, GOLD, (0.55, 0.45, 0.62),
                 (0.70, 0.62, 0.48)]
    for unit_x in (-2.45, -0.55, 1.35):
        box("Bookcase", (unit_x, 2.72, 1.55), (1.75, 0.42, 3.1), shelf_m,
            bevel=0.02)
        for shelf_i, z in enumerate((0.55, 1.25, 1.95, 2.65)):
            box("ShelfBoard", (unit_x, 2.48, z - 0.30), (1.58, 0.06, 0.06),
                mat("ShelfTrim", GOLD, metallic=0.5, roughness=0.4))
            for i in range(8):
                h = 0.40 + 0.06 * ((i + shelf_i) % 3)
                box("Book", (unit_x - 0.68 + i * 0.19, 2.50,
                             z - 0.27 + h / 2), (0.15, 0.30, h),
                    mat("Book%d" % ((i + shelf_i) % 6),
                        book_cols[(i + shelf_i) % 6], roughness=0.85))
    # Reading armchair + side table + lamp + globe.
    chair = mat("ChairLeather", (0.48, 0.30, 0.20), roughness=0.65)
    box("ChairSeat", (2.35, 0.15, 0.55), (1.15, 1.05, 0.42), chair,
        bevel=0.12, subdiv=1)
    box("ChairBack", (2.35, 0.62, 1.25), (1.15, 0.30, 1.25), chair,
        rot=(-0.10, 0, 0), bevel=0.12, subdiv=1)
    for sx in (1.72, 2.98):
        box("ChairArm", (sx, 0.12, 0.92), (0.28, 1.05, 0.55), chair,
            bevel=0.10, subdiv=1)
    cyl("SideTable", (3.25, 1.35, 0.42), 0.42, 0.08, shelf_m, seg=20)
    cyl("SideTableLeg", (3.25, 1.35, 0.20), 0.05, 0.40, shelf_m, seg=10)
    box("OpenBook", (3.25, 1.35, 0.52), (0.55, 0.40, 0.06),
        mat("Pages", WARM_WHITE, roughness=0.9), rot=(0, 0, 0.35))
    limb("LampPole", (-3.0, -0.6, 0), (-3.0, -0.6, 1.9), 0.035,
         mat("LampMetal", GOLD, metallic=0.8, roughness=0.35))
    cone("LampShade", (-3.0, -0.6, 2.08), 0.42, 0.5,
         mat("ShadeWarm", (0.96, 0.88, 0.70), roughness=0.9,
             emission=(1.0, 0.85, 0.58), emission_strength=0.8), seg=18)
    globe = ball("Globe", (-1.65, -0.75, 1.12), 0.52,
                 mat("GlobeBlue", (0.35, 0.55, 0.78), roughness=0.45),
                 seg=24, rings=16)
    _anim_spin(globe)
    cyl("GlobeStand", (-1.65, -0.75, 0.42), 0.30, 0.10, shelf_m, seg=18)
    limb("GlobeAxis", (-1.65, -0.75, 0.45), (-1.45, -0.75, 1.75), 0.03,
         mat("LampMetal", GOLD, metallic=0.8, roughness=0.35))
    box("CoffeeTable", (0.25, -0.35, 0.36), (1.9, 0.95, 0.09), shelf_m,
        bevel=0.02)
    for sx in (-0.55, 1.05):
        for sy in (-0.68, -0.02):
            cyl("TableLeg", (sx, sy, 0.16), 0.04, 0.32, shelf_m, seg=10)
    cyl("TeaCup", (0.55, -0.35, 0.49), 0.10, 0.16,
        mat("CupWhite", WARM_WHITE, roughness=0.3), seg=16)


def _build_rooftop_garden():
    deck = mat("DeckWood", (0.58, 0.43, 0.30), roughness=0.8)
    box("RoofDeck", (0, 0, -0.06), (8.6, 6.8, 0.12), deck)
    rail = mat("RailDark", CHARCOAL, roughness=0.55)
    for sx, sy, dims in ((0, 3.35, (8.6, 0.10, 0.85)),
                         (0, -3.35, (8.6, 0.10, 0.85)),
                         (-4.25, 0, (0.10, 6.8, 0.85)),
                         (4.25, 0, (0.10, 6.8, 0.85))):
        box("RoofRail", (sx, sy, 0.45), dims,
            mat("RailGlass", (0.70, 0.82, 0.90), roughness=0.12,
                alpha=0.45))
        box("RailTop", (sx, sy, 0.92),
            (dims[0] if dims[0] > 1 else 0.16,
             dims[1] if dims[1] > 1 else 0.16, 0.09), rail)
    # Pergola with slats and hanging warm bulbs.
    post = mat("PergolaWood", WOOD_DARK, roughness=0.75)
    for sx in (-2.6, 0.6):
        for sy in (0.7, 2.7):
            box("PergolaPost", (sx, sy, 1.35), (0.16, 0.16, 2.7), post)
    for i in range(7):
        box("PergolaSlat", (-1.0, 0.55 + i * 0.38, 2.82),
            (3.9, 0.14, 0.10), post)
    bulb = mat("BulbGlow", (1.0, 0.86, 0.58), emission=(1.0, 0.82, 0.50),
               emission_strength=2.0)
    for i in range(6):
        x = -2.7 + i * 0.68
        limb("BulbWire", (x, 0.62, 2.78), (x, 0.62, 2.42), 0.015, rail)
        ball("Bulb", (x, 0.62, 2.32), 0.09, bulb, seg=12, rings=8)
    sofa = mat("OutdoorSofa", (0.78, 0.74, 0.66), roughness=0.95)
    box("SofaBase", (-1.0, 1.95, 0.48), (3.0, 1.05, 0.55), sofa,
        bevel=0.09, subdiv=1)
    box("SofaBack", (-1.0, 2.42, 1.02), (3.0, 0.26, 0.80), sofa,
        bevel=0.09, subdiv=1)
    for sx in (-1.85, -0.15):
        box("Cushion", (sx, 2.18, 0.92), (0.62, 0.20, 0.55),
            mat("CushionSage", SAGE, roughness=0.95), bevel=0.10, subdiv=1)
    box("GardenTable", (-1.0, 0.95, 0.36), (1.6, 0.8, 0.09), post,
        bevel=0.02)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("LeafGreen", (0.32, 0.55, 0.34), roughness=0.95)
    for x, y, s in ((3.15, 2.35, 1.25), (3.45, -1.9, 1.05),
                    (-3.55, -2.35, 1.1)):
        cyl("Planter", (x, y, 0.34), 0.55, 0.68,
            mat("PlanterClay", TERRACOTTA, roughness=0.9), r_top=0.66,
            seg=18)
        tree(x, y, s, trunk, leaf, name="RoofTree")
    for i, x in enumerate((-3.4, -2.5, 1.9, 2.8)):
        box("HerbBox", (x, -2.85, 0.30), (0.78, 0.42, 0.42), post,
            bevel=0.03)
        ball("Herbs", (x, -2.85, 0.66), (0.36, 0.22, 0.24), leaf,
             seg=14, rings=9)
    # City skyline backdrop.
    city = mat("CityBlock", (0.42, 0.48, 0.58), roughness=0.85)
    win = mat("CityWindow", (1.0, 0.88, 0.62), emission=(1.0, 0.84, 0.55),
              emission_strength=0.9)
    for i, (x, h) in enumerate(((-6.5, 3.2), (-4.6, 4.4), (-2.4, 2.8),
                                (0.2, 5.0), (2.6, 3.6), (4.8, 4.6),
                                (6.6, 3.0))):
        box("Skyline", (x, 6.4, h / 2 - 0.4), (1.7, 1.2, h), city)
        for r in range(3):
            box("SkyWindow", (x - 0.45 + (r % 2) * 0.8, 5.78,
                              0.6 + r * h / 3.4), (0.34, 0.05, 0.42), win)


def _build_arab_market():
    ground = mat("MarketStone", (0.76, 0.68, 0.56), roughness=1.0)
    box("MarketFloor", (0, 0, -0.06), (9.2, 7.0, 0.12), ground)
    wall = mat("SandWall", (0.86, 0.76, 0.60), roughness=0.95)
    box("BackWall", (0, 3.45, 1.9), (9.2, 0.16, 3.8), wall)
    for sx in (-4.5, 4.5):
        box("SideWall", (sx, 0, 1.9), (0.16, 7.0, 3.8), wall)
    wood = mat("StallWood", WOOD_DARK, roughness=0.8)
    awn_cols = [(0.72, 0.32, 0.28), (0.20, 0.48, 0.52), (0.85, 0.62, 0.25)]
    goods_cols = [(0.95, 0.55, 0.20), (0.80, 0.25, 0.30), (0.45, 0.70, 0.35),
                  (0.95, 0.80, 0.30)]
    for si, sx in enumerate((-3.0, 0.0, 3.0)):
        box("StallCounter", (sx, 1.55, 0.55), (2.5, 1.05, 1.1), wood,
            bevel=0.03)
        for px in (sx - 1.15, sx + 1.15):
            limb("StallPost", (px, 1.05, 0), (px, 1.05, 2.55), 0.055, wood)
            limb("StallPost", (px, 2.15, 0), (px, 2.15, 2.95), 0.055, wood)
        box("Awning", (sx, 1.60, 2.82), (2.85, 1.75, 0.09),
            mat("Awning%d" % si, awn_cols[si], roughness=0.9),
            rot=(0.28, 0, 0), bevel=0.02)
        for i in range(5):
            cyl("GoodsBasket", (sx - 0.92 + i * 0.46, 1.35, 1.22), 0.20,
                0.24, mat("Basket", (0.66, 0.50, 0.32), roughness=0.95),
                r_top=0.24, seg=14)
            ball("Goods", (sx - 0.92 + i * 0.46, 1.35, 1.42),
                 (0.19, 0.19, 0.15),
                 mat("Goods%d" % ((i + si) % 4),
                     goods_cols[(i + si) % 4], roughness=0.7),
                 seg=14, rings=9)
        for i in range(3):
            cyl("Jar", (sx - 0.7 + i * 0.7, 2.25, 0.42), 0.24, 0.84,
                mat("JarClay", TERRACOTTA, roughness=0.85), r_top=0.16,
                seg=16)
    # Hanging lanterns across the lane.
    lamp_m = mat("LanternGold", GOLD, metallic=0.75, roughness=0.35,
                 emission=(1.0, 0.82, 0.48), emission_strength=0.9)
    for row_y in (-0.9, -2.1):
        limb("LanternWire", (-4.4, row_y, 3.35), (4.4, row_y, 3.35),
             0.018, mat("WireDark", CHARCOAL, roughness=0.7))
        for i in range(7):
            x = -3.6 + i * 1.2
            limb("LanternDrop", (x, row_y, 3.35), (x, row_y, 3.02),
                 0.015, mat("WireDark", CHARCOAL, roughness=0.7))
            ball("Lantern", (x, row_y, 2.82), (0.17, 0.17, 0.24), lamp_m,
                 seg=14, rings=10)
    # Carpet rolls + crates in the lane.
    for i, col in enumerate(((0.62, 0.24, 0.30), (0.22, 0.42, 0.58),
                             (0.80, 0.58, 0.26))):
        cyl("CarpetRoll", (-3.7 + i * 0.42, -1.55, 0.95), 0.19, 1.9,
            mat("Carpet%d" % i, col, roughness=0.95),
            rot=(0.22, 0, 0), seg=16)
    for x, y, rz in ((3.55, -1.35, 0.2), (3.45, -2.25, -0.15),
                     (2.65, -1.85, 0.45)):
        box("Crate", (x, y, 0.36), (0.85, 0.85, 0.72), wood,
            rot=(0, 0, rz), bevel=0.03)
    ball("MarketCat", (1.35, -1.7, 0.30), (0.42, 0.26, 0.26),
         mat("CatGinger", (0.88, 0.58, 0.32), roughness=0.95),
         seg=16, rings=10)
    ball("CatHead", (1.82, -1.7, 0.48), 0.22,
         mat("CatGinger", (0.88, 0.58, 0.32), roughness=0.95),
         seg=16, rings=10)
    for sy in (-1.84, -1.56):
        cone("CatEar", (1.82, sy, 0.72), 0.09, 0.20,
             mat("CatGinger", (0.88, 0.58, 0.32), roughness=0.95), seg=10)


def _build_sports_car():
    paint = mat("SportPaint", (0.78, 0.10, 0.14), metallic=0.55,
                roughness=0.22)
    dark = mat("SportDark", CHARCOAL, roughness=0.45)
    glass = mat("SportGlass", (0.10, 0.16, 0.22), roughness=0.08,
                alpha=0.82)
    ground_disc(5.2, mat("ShowroomFloor", (0.16, 0.16, 0.18),
                         roughness=0.35), "GroundShowroom")
    torus("GoldRing", (0, 0, 0.03), 3.55, 0.045,
          mat("RingGold", GOLD, metallic=0.85, roughness=0.28),
          major=48, minor=8)
    box("CarBody", (0, 0, 0.58), (4.35, 1.85, 0.62), paint, bevel=0.20,
        subdiv=1)
    box("CarNose", (2.05, 0, 0.48), (0.85, 1.70, 0.42), paint,
        rot=(0, -0.10, 0), bevel=0.16, subdiv=1)
    box("CarCabin", (-0.25, 0, 1.08), (2.05, 1.55, 0.58), glass,
        bevel=0.20, subdiv=1)
    box("CarRoof", (-0.35, 0, 1.40), (1.55, 1.42, 0.14), paint,
        bevel=0.06)
    box("SpoilerWing", (-2.12, 0, 1.28), (0.42, 1.95, 0.09), dark,
        rot=(0, 0.16, 0), bevel=0.03)
    for sy in (-0.72, 0.72):
        box("SpoilerPost", (-2.02, sy, 1.02), (0.12, 0.10, 0.48), dark)
        box("SideSkirt", (0, sy * 1.28, 0.30), (3.5, 0.10, 0.22), dark,
            bevel=0.03)
        box("Headlight", (2.42, sy, 0.66), (0.10, 0.52, 0.16),
            mat("HeadlightGlow", (0.95, 0.97, 1.0), roughness=0.15,
                emission=(0.85, 0.92, 1.0), emission_strength=1.6),
            bevel=0.04)
        box("TailLight", (-2.20, sy, 0.72), (0.09, 0.58, 0.15),
            mat("TailGlow", (0.95, 0.16, 0.20), roughness=0.2,
                emission=(0.95, 0.14, 0.18), emission_strength=1.5),
            bevel=0.04)
    tyre = mat("Tyre", (0.05, 0.05, 0.06), roughness=0.95)
    rim = mat("RimGold", GOLD, metallic=0.9, roughness=0.25)
    for x in (-1.45, 1.45):
        for y in (-0.95, 0.95):
            cyl("Wheel", (x, y, 0.42), 0.42, 0.30, tyre,
                rot=(math.pi / 2, 0, 0), seg=26)
            cyl("WheelRim", (x, y * 1.02, 0.42), 0.26, 0.32, rim,
                rot=(math.pi / 2, 0, 0), seg=20)
            for a in (0, 1.26, 2.51, 3.77, 5.03):
                box("RimSpoke", (x + 0.17 * math.cos(a), y * 1.03,
                                 0.42 + 0.17 * math.sin(a)),
                    (0.30, 0.05, 0.07), dark, rot=(0, -a, 0))
    box("FrontGrille", (2.46, 0, 0.38), (0.08, 1.15, 0.26), dark,
        bevel=0.03)
    for sy in (-0.45, 0.45):
        cyl("Exhaust", (-2.28, sy, 0.34), 0.09, 0.22, rim,
            rot=(0, math.pi / 2, 0), seg=14)


def _build_motorcycle():
    paint = mat("BikePaint", (0.14, 0.42, 0.62), metallic=0.6,
                roughness=0.25)
    dark = mat("BikeDark", CHARCOAL, roughness=0.5)
    chrome = mat("BikeChrome", (0.90, 0.91, 0.93), metallic=1.0,
                 roughness=0.14)
    ground_disc(4.4, mat("RoadDark", (0.20, 0.20, 0.22), roughness=0.9),
                "GroundRoad")
    for i in range(5):
        box("RoadDash", (-3.2 + i * 1.6, -1.55, 0.02), (0.85, 0.16, 0.03),
            mat("RoadPaint", WARM_WHITE, roughness=0.8))
    tyre = mat("Tyre", (0.05, 0.05, 0.06), roughness=0.95)
    for x in (-1.55, 1.55):
        torus("BikeWheel", (x, 0, 0.62), 0.52, 0.13, tyre,
              rot=(0, math.pi / 2, 0), major=32, minor=12)
        cyl("BikeHub", (x, 0, 0.62), 0.14, 0.16, chrome,
            rot=(math.pi / 2, 0, 0), seg=16)
        for a in (0, 1.05, 2.09, 3.14, 4.19, 5.24):
            limb("BikeSpoke", (x, 0, 0.62),
                 (x + 0.48 * math.cos(a), 0, 0.62 + 0.48 * math.sin(a)),
                 0.028, chrome)
    limb("FrontFork", (1.55, 0, 0.62), (1.05, 0, 1.62), 0.055, chrome)
    limb("RearArm", (-1.55, 0, 0.62), (-0.35, 0, 0.78), 0.06, dark)
    limb("FrameTop", (1.02, 0, 1.58), (-0.75, 0, 1.42), 0.065, paint)
    limb("FrameDown", (1.02, 0, 1.58), (0.05, 0, 0.72), 0.065, paint)
    ball("FuelTank", (0.42, 0, 1.48), (0.62, 0.30, 0.28), paint,
         seg=22, rings=14)
    box("BikeSeat", (-0.72, 0, 1.42), (1.05, 0.42, 0.18),
        mat("SeatLeather", (0.16, 0.12, 0.10), roughness=0.7),
        rot=(0, 0.06, 0), bevel=0.07, subdiv=1)
    box("Engine", (0.02, 0, 0.72), (0.85, 0.52, 0.58), dark, bevel=0.08)
    for i in range(4):
        box("EngineFin", (0.02, 0, 0.52 + i * 0.14), (0.92, 0.56, 0.05),
            chrome)
    limb("ExhaustPipe", (0.35, 0.30, 0.62), (-1.35, 0.34, 0.78), 0.075,
         chrome)
    cyl("Muffler", (-1.55, 0.34, 0.82), 0.13, 0.62, chrome,
        rot=(0, math.pi / 2 - 0.10, 0), seg=16)
    limb("HandleBar", (1.05, -0.52, 1.78), (1.05, 0.52, 1.78), 0.04, dark)
    limb("HandleStem", (1.05, 0, 1.60), (1.05, 0, 1.80), 0.045, dark)
    for sy in (-0.55, 0.55):
        limb("MirrorStem", (1.05, sy * 0.8, 1.78), (0.92, sy, 2.08),
             0.025, dark)
        ball("Mirror", (0.90, sy, 2.14), (0.10, 0.16, 0.13), chrome,
             seg=14, rings=9)
    ball("Headlamp", (1.28, 0, 1.52), 0.19,
         mat("HeadlampGlow", (1.0, 0.94, 0.78), roughness=0.2,
             emission=(1.0, 0.90, 0.65), emission_strength=1.8),
         seg=18, rings=12)
    box("TailLight", (-1.42, 0, 1.28), (0.12, 0.30, 0.14),
        mat("TailGlow", (0.95, 0.16, 0.20), emission=(0.95, 0.14, 0.18),
            emission_strength=1.4), bevel=0.03)
    limb("Kickstand", (-0.25, -0.25, 0.62), (-0.55, -0.72, 0.02), 0.035,
         dark)
    helmet = ball("Helmet", (-0.95, 0.85, 0.42), 0.42,
                  mat("HelmetGold", GOLD, metallic=0.55, roughness=0.3),
                  seg=22, rings=14)
    helmet.scale = (1, 1, 0.82)
    box("HelmetVisor", (-0.62, 0.85, 0.48), (0.30, 0.55, 0.20),
        mat("VisorDark", (0.08, 0.10, 0.14), roughness=0.12), bevel=0.05)


def _build_camera_model():
    body_m = mat("CameraBody", (0.10, 0.10, 0.12), roughness=0.42)
    grip = mat("CameraGrip", (0.16, 0.16, 0.18), roughness=0.85)
    metal = mat("CameraMetal", (0.78, 0.79, 0.82), metallic=0.95,
                roughness=0.25)
    ground_disc(3.6, mat("StudioFloor", (0.13, 0.13, 0.15),
                         roughness=0.4), "GroundStudio")
    box("CameraBody", (0, 0.25, 1.55), (2.35, 0.95, 1.55), body_m,
        bevel=0.14, subdiv=1)
    box("CameraGrip", (1.28, 0.18, 1.45), (0.42, 1.05, 1.35), grip,
        bevel=0.14, subdiv=1)
    prism("CameraPrism", (-0.15, 0.25, 2.52), 0.85, 0.80, 0.42, body_m,
          rot=(0, 0, math.pi / 2))
    cyl("LensBarrel", (-0.15, -0.55, 1.55), 0.62, 0.95, body_m,
        rot=(math.pi / 2, 0, 0), seg=32)
    cyl("LensRing", (-0.15, -1.02, 1.55), 0.64, 0.14,
        mat("LensGold", GOLD, metallic=0.85, roughness=0.28),
        rot=(math.pi / 2, 0, 0), seg=32)
    cyl("LensGlass", (-0.15, -1.10, 1.55), 0.52, 0.06,
        mat("LensGlassMat", (0.16, 0.38, 0.72), roughness=0.05,
            emission=(0.12, 0.30, 0.65), emission_strength=0.7),
        rot=(math.pi / 2, 0, 0), seg=32)
    ball("LensGlint", (-0.34, -1.15, 1.78), 0.10,
         mat("GlintWhite", (1, 1, 1), emission=(1, 1, 1),
             emission_strength=2.2), seg=12, rings=8)
    for x, r in ((-0.92, 0.24), (0.72, 0.20)):
        cyl("CameraDial", (x, 0.25, 2.42), r, 0.16, metal, seg=24)
    cyl("ShutterButton", (1.05, 0.05, 2.40), 0.11, 0.12,
        mat("ShutterRed", (0.82, 0.20, 0.24), roughness=0.35), seg=16)
    box("HotShoe", (-0.15, 0.25, 2.82), (0.52, 0.52, 0.08), metal)
    box("RearScreen", (-0.15, 0.76, 1.60), (1.45, 0.06, 0.95),
        mat("ScreenGlow", (0.30, 0.52, 0.80), roughness=0.2,
            emission=(0.25, 0.48, 0.85), emission_strength=1.0),
        bevel=0.03)
    for sx in (-1.32, 1.32):
        torus("StrapRing", (sx, 0.25, 2.05), 0.16, 0.035, metal,
              rot=(0, math.pi / 2, 0), major=20, minor=8)
    strap = torus("CameraStrap", (0, 0.45, 2.55), 1.55, 0.055,
                  mat("StrapLeather", (0.42, 0.28, 0.18), roughness=0.8),
                  rot=(0.35, 0, 0), arc=180, start=0, major=36, minor=8)
    strap.scale = (1, 0.55, 0.75)
    # Tripod.
    for a in (0.5, 2.6, 4.7):
        limb("TripodLeg", (0, 0.25, 0.82),
             (1.05 * math.cos(a), 0.25 + 1.05 * math.sin(a), 0.02),
             0.05, body_m)
    cyl("TripodHead", (0, 0.25, 0.82), 0.20, 0.22, metal, seg=18)
    # Spare lens + memory cards beside it.
    cyl("SpareLens", (1.85, -0.85, 0.42), 0.40, 0.84, body_m, seg=28)
    cyl("SpareLensTop", (1.85, -0.85, 0.88), 0.34, 0.08,
        mat("LensGlassMat", (0.16, 0.38, 0.72), roughness=0.05), seg=28)
    for i, col in enumerate((TERRACOTTA, DUSTY_BLUE)):
        box("MemoryCard", (-1.75 + i * 0.42, -0.95, 0.10),
            (0.34, 0.46, 0.05), mat("Card%d" % i, col, roughness=0.6),
            rot=(0, 0, 0.3 - i * 0.5))


def _build_suitcase():
    shell = mat("SuitcaseTeal", (0.16, 0.48, 0.52), roughness=0.38)
    dark = mat("SuitcaseDark", CHARCOAL, roughness=0.55)
    metal = mat("SuitcaseMetal", (0.82, 0.83, 0.86), metallic=0.95,
                roughness=0.22)
    ground_disc(3.8, mat("AirportFloor", (0.62, 0.64, 0.68),
                         roughness=0.35), "GroundAirport")
    box("SuitcaseBody", (0, 0, 1.45), (1.85, 0.72, 2.55), shell,
        bevel=0.16, subdiv=1)
    for i in range(6):
        box("SuitcaseRib", (-0.72 + i * 0.29, -0.38, 1.45),
            (0.13, 0.05, 2.30), mat("RibTeal", (0.12, 0.40, 0.44),
                                     roughness=0.42), bevel=0.02)
    box("SuitcaseZip", (0, 0, 1.45), (1.92, 0.78, 0.10), dark, bevel=0.03)
    for sx in (-0.42, 0.42):
        limb("HandleRod", (sx, 0.18, 2.72), (sx, 0.18, 3.62), 0.045, metal)
    limb("HandleBar", (-0.42, 0.18, 3.62), (0.42, 0.18, 3.62), 0.065, dark)
    box("TopHandle", (0, -0.05, 2.82), (0.72, 0.16, 0.14), dark,
        bevel=0.05)
    for sx in (-0.68, 0.68):
        for sy in (-0.24, 0.24):
            ball("SuitcaseWheel", (sx, sy, 0.16), 0.16, dark,
                 seg=16, rings=10)
    # Travel stickers.
    for i, (x, z, col) in enumerate(((-0.55, 2.15, TERRACOTTA),
                                     (0.42, 1.85, GOLD),
                                     (-0.30, 1.05, DUSTY_BLUE),
                                     (0.58, 0.78, SAGE))):
        cyl("Sticker", (x, -0.42, z), 0.19, 0.03,
            mat("Sticker%d" % i, col, roughness=0.6),
            rot=(math.pi / 2, 0, 0), seg=20)
    box("LuggageTag", (0.98, -0.30, 2.35), (0.10, 0.42, 0.58),
        mat("TagGold", GOLD, roughness=0.6), rot=(0, 0, -0.25),
        bevel=0.03)
    # Passport + sunglasses + small backpack beside it.
    box("Passport", (-1.55, -0.75, 0.10), (0.62, 0.85, 0.09),
        mat("PassportBlue", (0.16, 0.28, 0.58), roughness=0.6),
        rot=(0, 0, 0.4), bevel=0.02)
    cyl("PassportSeal", (-1.55, -0.75, 0.16), 0.16, 0.03,
        mat("SealGold", GOLD, metallic=0.7, roughness=0.35), seg=20)
    for sx in (-0.28, 0.28):
        torus("SunglassLens", (1.55 + sx, -0.85, 0.22), 0.24, 0.045, dark,
              rot=(math.pi / 2.4, 0, 0), major=24, minor=8)
    limb("SunglassBridge", (1.27, -0.85, 0.30), (1.83, -0.85, 0.30),
         0.035, dark)
    box("MiniBackpack", (1.95, 0.75, 0.72), (0.95, 0.62, 1.35),
        mat("PackMustard", (0.88, 0.62, 0.24), roughness=0.9),
        bevel=0.16, subdiv=1)
    box("BackpackPocket", (1.95, 0.40, 0.62), (0.62, 0.14, 0.72),
        mat("PackPocket", (0.72, 0.48, 0.18), roughness=0.9), bevel=0.08)


def _build_palm_oasis():
    sand = mat("OasisSand", (0.90, 0.76, 0.52), roughness=1.0)
    ground_disc(8.4, sand, "GroundOasis")
    water = mat("OasisWater", (0.20, 0.62, 0.78), roughness=0.12,
                alpha=0.90)
    pond = cyl("OasisPond", (0.4, 0.3, 0.04), 2.7, 0.10, water, seg=40)
    pond.scale = (1.25, 0.85, 1)
    _anim_pulse(pond, 0.015)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    for x, y, h, lean in ((-3.3, 1.9, 4.6, 0.35), (3.6, 2.2, 5.1, -0.4),
                          (-4.1, -1.6, 3.9, 0.5), (4.3, -1.9, 4.3, -0.55),
                          (0.2, 3.6, 4.9, 0.15)):
        top = (x + lean, y, h)
        limb("PalmTrunk", (x, y, 0), top, 0.17, trunk, r2=0.11)
        for i in range(8):
            a = i * math.pi / 4
            end = (top[0] + 1.75 * math.cos(a),
                   top[1] + 1.75 * math.sin(a), h - 0.75)
            limb("PalmFrond", top, end, 0.075, leaf, r2=0.02)
            ball("FrondTip", end, (0.42, 0.16, 0.10), leaf,
                 seg=12, rings=8)
        for i in range(5):
            a = i * 1.26
            ball("DateCluster", (top[0] + 0.30 * math.cos(a),
                                 top[1] + 0.30 * math.sin(a), h - 0.38),
                 0.15, mat("Dates", (0.85, 0.48, 0.18), roughness=0.7),
                 seg=12, rings=8)
    for x, y, r in ((-2.9, -0.4, 0.65), (3.1, 0.6, 0.8), (-1.8, 2.9, 0.5),
                    (2.2, -2.8, 0.6)):
        ball("OasisRock", (x, y, r * 0.42), (r, r * 0.82, r * 0.62),
             mat("RockWarm", (0.66, 0.58, 0.48), roughness=0.98),
             seg=13, rings=9)
    for i in range(14):
        a = i * 0.85
        x, y = 3.15 * math.cos(a), 0.3 + 2.35 * math.sin(a)
        cone("Reed", (x, y, 0.42), 0.07, 0.85, leaf, seg=8)
    # Small tent + rug + tea pot by the water.
    prism("OasisTent", (-3.9, 3.15, 0.85), 2.6, 2.2, 1.7,
          mat("TentCloth", (0.88, 0.80, 0.66), roughness=0.95),
          rot=(0, 0, 0.35))
    box("OasisRug", (2.55, -2.55, 0.05), (2.3, 1.6, 0.06),
        mat("RugRed", (0.66, 0.26, 0.28), roughness=1.0),
        rot=(0, 0, -0.25), bevel=0.02)
    ball("Teapot", (2.35, -2.55, 0.34), (0.30, 0.30, 0.28),
         mat("TeapotGold", GOLD, metallic=0.85, roughness=0.28),
         seg=18, rings=12)
    limb("TeapotSpout", (2.58, -2.55, 0.42), (2.92, -2.55, 0.62), 0.05,
         mat("TeapotGold", GOLD, metallic=0.85, roughness=0.28), r2=0.03)
    for dx, dy in ((-0.45, 0.35), (0.15, 0.48)):
        cyl("TeaGlass", (2.55 + dx, -2.55 + dy, 0.18), 0.09, 0.24,
            mat("TeaAmber", (0.85, 0.52, 0.20), roughness=0.2, alpha=0.8),
            seg=14)
    sun = ball("OasisSun", (-6.2, 5.2, 6.8), 0.85,
               mat("SunGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(4.6, 5.0, 7.6, 1.25, cloud)
    _cloud(-2.8, 5.6, 8.4, 1.0, cloud)



# ======================================================= v18 new scenes
def _pyramid(name, x, y, size, height, material):
    h = size / 2
    verts = [(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0), (0, 0, height)]
    faces = [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
    return _mesh_obj(name, verts, faces, (x, y, 0), (0, 0, 0), material)


def _build_pyramids_giza():
    sand = mat("GizaSand", (0.90, 0.76, 0.52), roughness=1.0)
    stone = mat("PyramidStone", (0.82, 0.68, 0.46), roughness=0.95)
    stone2 = mat("PyramidStone2", (0.76, 0.62, 0.42), roughness=0.95)
    ground_disc(9.5, sand, "GroundDesert")
    _pyramid("GreatPyramid", -2.6, 1.4, 5.2, 3.6, stone)
    _pyramid("SecondPyramid", 2.2, 2.4, 4.0, 2.9, stone2)
    _pyramid("ThirdPyramid", 4.9, 0.6, 2.6, 1.9, stone)
    for x, y in ((-5.6, -0.6), (-4.9, -1.3), (5.9, 2.6)):
        _pyramid("QueenPyramid", x, y, 1.1, 0.8, stone2)
    # Sphinx: lion body, paws, head with nemes stripes.
    body_m = mat("SphinxStone", (0.80, 0.66, 0.45), roughness=0.95)
    box("SphinxBody", (0.2, -2.7, 0.62), (3.4, 1.15, 1.05), body_m,
        bevel=0.22, subdiv=1)
    for sy in (-3.12, -2.28):
        box("SphinxPaw", (2.35, sy, 0.30), (1.5, 0.42, 0.55), body_m,
            bevel=0.14, subdiv=1)
    ball("SphinxHead", (1.95, -2.7, 1.85), (0.52, 0.46, 0.62), body_m,
         seg=20, rings=13)
    for i in range(4):
        box("NemesStripe", (1.62 - i * 0.16, -2.7, 2.18 - i * 0.20),
            (0.16, 1.05, 0.30),
            mat("NemesBlue", (0.20, 0.36, 0.66) if i % 2 else GOLD,
                roughness=0.6), rot=(0, 0.35, 0), bevel=0.03)
    for sx, sy in ((-6.4, 3.4), (6.6, -2.2), (-1.5, -4.6)):
        ball("Dune", (sx, sy, 0.18), (1.7, 1.0, 0.42), sand,
             seg=16, rings=9)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(-6.2, -3.4, 1.15, trunk, leaf, name="GizaPalm")
    _palm(6.4, 3.8, 1.0, trunk, leaf, name="GizaPalm2")
    sun = ball("DesertSun", (-6.8, 5.4, 7.0), 0.9,
               mat("SunGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)
    _cloud(4.8, 5.2, 7.8, 1.2, mat("CloudWhite", (0.98, 0.98, 0.99),
                                    roughness=1.0))


def _build_mosque():
    ground_disc(8.6, mat("Courtyard", (0.78, 0.72, 0.62), roughness=0.9),
                "GroundCourtyard")
    wall = mat("MosqueWall", (0.93, 0.88, 0.78), roughness=0.9)
    teal = mat("DomeTeal", (0.16, 0.52, 0.55), metallic=0.25, roughness=0.35)
    gold = mat("CrescentGold", GOLD, metallic=0.9, roughness=0.28)
    box("PrayerHall", (0, 0.7, 1.35), (6.4, 4.2, 2.7), wall, bevel=0.06)
    box("HallRoof", (0, 0.7, 2.82), (6.8, 4.6, 0.28),
        mat("RoofStone", (0.72, 0.64, 0.52), roughness=0.85), bevel=0.04)
    dome = ball("MainDome", (0, 0.7, 3.55), (1.95, 1.95, 1.55), teal,
                seg=30, rings=16)
    cyl("DomeDrum", (0, 0.7, 3.05), 1.95, 0.45, wall, seg=30)
    limb("CrescentStem", (0, 0.7, 4.95), (0, 0.7, 5.75), 0.045, gold)
    torus("Crescent", (0, 0.7, 6.05), 0.34, 0.075, gold,
          rot=(0, 0, 0), arc=300, start=120, major=30, minor=9)
    for sx in (-2.55, 2.55):
        ball("SideDome", (sx, 0.7, 3.30), (1.0, 1.0, 0.82), teal,
             seg=24, rings=13)
        limb("SideFinial", (sx, 0.7, 4.05), (sx, 0.7, 4.55), 0.035, gold)
        ball("FinialBall", (sx, 0.7, 4.62), 0.11, gold, seg=14, rings=9)
    # Minarets.
    for sx in (-4.35, 4.35):
        cyl("MinaretBase", (sx, 0.7, 0.75), 0.62, 1.5, wall, seg=8)
        cyl("MinaretShaft", (sx, 0.7, 3.55), 0.40, 4.2, wall,
            r_top=0.34, seg=16)
        cyl("MinaretBalcony", (sx, 0.7, 5.15), 0.66, 0.28, teal, seg=18)
        cyl("MinaretTop", (sx, 0.7, 5.85), 0.34, 1.15, wall, seg=14)
        cone("MinaretCap", (sx, 0.7, 6.95), 0.55, 1.15, teal, seg=18)
        ball("MinaretBall", (sx, 0.7, 7.68), 0.13, gold, seg=14, rings=9)
        for z in (2.2, 3.6, 4.7):
            box("MinaretWindow", (sx, 0.7 - 0.40, z), (0.26, 0.08, 0.55),
                mat("WindowGlow", (1.0, 0.85, 0.55), roughness=0.3,
                    emission=(1.0, 0.80, 0.45), emission_strength=1.0),
                bevel=0.05)
    # Arched windows + door on the front face.
    glow = mat("WindowGlow", (1.0, 0.85, 0.55), roughness=0.3,
               emission=(1.0, 0.80, 0.45), emission_strength=1.0)
    for x in (-2.5, -1.5, 1.5, 2.5):
        box("ArchWindow", (x, -1.44, 1.55), (0.62, 0.08, 1.35), glow,
            bevel=0.10)
        cyl("ArchTop", (x, -1.44, 2.22), 0.31, 0.08, glow,
            rot=(math.pi / 2, 0, 0), seg=18)
    box("MainDoor", (0, -1.44, 1.05), (1.05, 0.10, 2.1),
        mat("DoorWood", WOOD_DARK, roughness=0.7), bevel=0.08)
    cyl("DoorArch", (0, -1.44, 2.10), 0.52, 0.10, gold,
        rot=(math.pi / 2, 0, 0), seg=22)
    # Courtyard fountain + palms + lanterns.
    cyl("FountainBasin", (0, -3.6, 0.32), 1.25, 0.55,
        mat("FountainStone", (0.80, 0.76, 0.68), roughness=0.7), seg=26)
    water = cyl("FountainWater", (0, -3.6, 0.58), 1.05, 0.08,
                mat("FountainBlue", (0.25, 0.62, 0.82), roughness=0.12,
                    alpha=0.92), seg=26)
    _anim_pulse(water, 0.02)
    cyl("FountainStem", (0, -3.6, 0.95), 0.14, 0.8, wall, seg=14)
    ball("FountainTop", (0, -3.6, 1.45), 0.30, teal, seg=18, rings=11)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(-5.6, -3.2, 1.05, trunk, leaf, name="MosquePalm")
    _palm(5.6, -3.2, 1.05, trunk, leaf, name="MosquePalm2")
    for sx in (-2.2, 2.2):
        limb("LanternPost", (sx, -3.5, 0), (sx, -3.5, 1.9), 0.04,
             mat("LanternMetal", CHARCOAL, roughness=0.5))
        ball("LanternGlow", (sx, -3.5, 2.05), 0.20,
             mat("LanternWarm", (1.0, 0.86, 0.58), emission=(1.0, 0.82, 0.5),
                 emission_strength=1.8), seg=16, rings=10)


def _build_treehouse():
    ground_disc(8.2, mat("Grass", (0.36, 0.56, 0.34), roughness=1.0),
                "GroundGrass")
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.30, 0.56, 0.32), roughness=0.95)
    cyl("BigTrunk", (0, 0.6, 2.1), 0.55, 4.2, trunk, r_top=0.38, seg=16)
    for a in (0.6, 2.2, 3.8, 5.4):
        limb("Branch", (0, 0.6, 3.9),
             (2.1 * math.cos(a), 0.6 + 2.1 * math.sin(a), 5.0), 0.16,
             trunk, r2=0.07)
    for x, y, z, r in ((0, 0.6, 5.9, 2.15), (-1.9, 0.2, 5.2, 1.35),
                       (1.9, 0.9, 5.3, 1.4), (0.4, 2.0, 5.1, 1.2)):
        ball("Canopy", (x, y, z), (r, r * 0.9, r * 0.78), leaf,
             seg=20, rings=12)
    wood = mat("HouseWood", (0.62, 0.44, 0.28), roughness=0.85)
    box("Deck", (0, -0.5, 2.55), (4.4, 3.4, 0.18), wood, bevel=0.04)
    box("TreeHouse", (-0.5, 0.15, 3.75), (2.9, 2.5, 2.2), wood, bevel=0.08)
    prism("HouseRoof", (-0.5, 0.15, 5.30), 3.5, 3.1, 1.15,
          mat("RoofRed", TERRACOTTA, roughness=0.8))
    box("HouseDoor", (-1.15, -1.13, 3.55), (0.75, 0.08, 1.55),
        mat("DoorTeal", (0.20, 0.52, 0.55), roughness=0.6), bevel=0.05)
    glow = mat("WindowGlow", (1.0, 0.86, 0.58), roughness=0.3,
               emission=(1.0, 0.82, 0.5), emission_strength=1.2)
    box("HouseWindow", (0.35, -1.13, 4.05), (0.85, 0.08, 0.85), glow,
        bevel=0.06)
    # Rope ladder + swing + railing.
    rope = mat("Rope", (0.72, 0.62, 0.45), roughness=1.0)
    for sx in (-1.55, -0.95):
        limb("LadderRope", (sx, -2.05, 2.55), (sx, -2.05, 0.05), 0.035, rope)
    for i in range(6):
        limb("LadderRung", (-1.55, -2.05, 0.35 + i * 0.40),
             (-0.95, -2.05, 0.35 + i * 0.40), 0.045, wood)
    swing = box("SwingSeat", (2.6, -1.6, 1.05), (1.05, 0.42, 0.10), wood,
                bevel=0.03)
    for sx in (2.2, 3.0):
        limb("SwingRope", (sx, -1.6, 1.10), (2.6, -0.9, 3.9), 0.03, rope)
    _anim_bob(swing, 0.10)
    for x in (-2.05, -1.0, 0.05, 1.1, 2.05):
        cyl("RailPost", (x, -2.12, 3.05), 0.05, 0.85, wood, seg=10)
    limb("RailTop", (-2.15, -2.12, 3.48), (2.15, -2.12, 3.48), 0.05, wood)
    for x, y, s in ((-4.6, 2.6, 1.25), (4.8, 2.2, 1.1), (-5.2, -2.4, 0.95),
                    (5.4, -2.8, 1.0)):
        tree(x, y, s, trunk, leaf, name="SideTree")
    for i in range(10):
        a = i * 0.9
        ball("Flower", (3.4 * math.cos(a), -3.4 + 0.8 * math.sin(a), 0.16),
             0.13, mat("Flower%d" % (i % 3),
                       (TERRACOTTA, GOLD, (0.90, 0.55, 0.70))[i % 3],
                       roughness=0.8), seg=12, rings=8)


def _build_hot_air_balloon():
    ground_disc(7.6, mat("Meadow", (0.40, 0.60, 0.36), roughness=1.0),
                "GroundMeadow")
    cols = ((0.85, 0.30, 0.28), (0.96, 0.78, 0.32), (0.24, 0.50, 0.80),
            (0.45, 0.72, 0.42))
    envelope = ball("BalloonEnvelope", (0, 0, 4.55), (1.85, 1.85, 2.15),
                    mat("BalloonRed", cols[0], roughness=0.55),
                    seg=28, rings=18)
    _anim_bob(envelope, 0.22)
    for i in range(8):
        a = i * math.pi / 4
        stripe = ball("BalloonStripe",
                      (1.72 * math.cos(a), 1.72 * math.sin(a), 4.55),
                      (0.42, 0.42, 1.95),
                      mat("Stripe%d" % (i % 4), cols[i % 4], roughness=0.55),
                      seg=14, rings=12)
        stripe.rotation_euler = (0, 0, a)
    cyl("BalloonMouth", (0, 0, 2.55), 0.62, 0.55,
        mat("MouthDark", CHARCOAL, roughness=0.6), r_top=0.95, seg=22)
    basket_m = mat("BasketWicker", (0.62, 0.45, 0.27), roughness=0.95)
    box("Basket", (0, 0, 1.35), (1.35, 1.35, 1.05), basket_m, bevel=0.10)
    for z in (1.05, 1.35, 1.65):
        box("BasketBand", (0, 0, z), (1.42, 1.42, 0.10),
            mat("BasketBand", WOOD_DARK, roughness=0.9), bevel=0.03)
    rope = mat("Rope", (0.35, 0.28, 0.20), roughness=1.0)
    for sx in (-0.55, 0.55):
        for sy in (-0.55, 0.55):
            limb("Rigging", (sx, sy, 1.88), (sx * 0.8, sy * 0.8, 2.45),
                 0.028, rope)
    cyl("Burner", (0, 0, 2.08), 0.20, 0.34,
        mat("BurnerMetal", (0.55, 0.56, 0.60), metallic=0.9, roughness=0.3),
        seg=16)
    flame = cone("BurnerFlame", (0, 0, 2.48), 0.22, 0.55,
                 mat("FlameGlow", (1.0, 0.62, 0.25),
                     emission=(1.0, 0.55, 0.20), emission_strength=2.4),
                 seg=16)
    _anim_pulse(flame, 0.18)
    for sx in (-0.35, 0.35):
        ball("PassengerHead", (sx, 0, 2.12), 0.24,
             mat("SkinTone", (0.87, 0.65, 0.50), roughness=0.7),
             seg=16, rings=11)
        cyl("PassengerHat", (sx, 0, 2.34), 0.30, 0.10,
            mat("HatGold", GOLD, roughness=0.8), seg=18)
    for x, y, s in ((-4.8, 3.2, 1.2), (5.0, 2.6, 1.05), (-5.4, -2.6, 0.9)):
        tree(x, y, s, mat("Trunk", WOOD_DARK, roughness=1.0),
             mat("Leaf", (0.32, 0.56, 0.34), roughness=0.95), name="FieldTree")
    cloud = mat("CloudWhite", (0.98, 0.98, 0.99), roughness=1.0)
    _cloud(-4.6, 4.2, 6.4, 1.15, cloud)
    _cloud(4.8, 4.6, 7.2, 1.35, cloud)
    _cloud(0.5, 5.4, 8.2, 1.0, cloud)


def _build_helicopter():
    ground_disc(6.4, mat("Helipad", (0.22, 0.23, 0.26), roughness=0.85),
                "GroundHelipad")
    torus("PadRing", (0, 0, 0.03), 3.4, 0.09,
          mat("PadPaint", (0.96, 0.80, 0.30), roughness=0.7),
          major=44, minor=8)
    _pad_h = _text3d("H", (0, 0, 0.06), 1.6,
                     mat("PadPaint", (0.96, 0.80, 0.30), roughness=0.7))
    try:
        _pad_h.rotation_euler = (0, 0, 0)   # lie flat on the pad
    except Exception:
        pass
    paint = mat("HeliPaint", (0.16, 0.46, 0.66), metallic=0.45, roughness=0.3)
    dark = mat("HeliDark", CHARCOAL, roughness=0.5)
    glass = mat("CockpitGlass", (0.35, 0.62, 0.85), roughness=0.08, alpha=0.75)
    ball("Fuselage", (0.35, 0, 1.75), (1.95, 0.92, 0.92), paint,
         seg=26, rings=16)
    ball("Cockpit", (1.55, 0, 1.95), (0.95, 0.80, 0.78), glass,
         seg=24, rings=15)
    box("CabinStripe", (0.15, 0, 1.45), (3.1, 1.88, 0.30),
        mat("StripeGold", GOLD, metallic=0.6, roughness=0.35), bevel=0.08)
    limb("TailBoom", (-1.2, 0, 1.95), (-4.1, 0, 2.25), 0.34, paint, r2=0.16)
    box("TailFin", (-4.25, 0, 2.75), (0.55, 0.10, 1.25), paint, bevel=0.06)
    rotor_tail = box("TailRotor", (-4.25, -0.16, 2.75), (0.10, 0.06, 1.55),
                     dark, bevel=0.02)
    _anim_spin(rotor_tail, axis="Y")
    box("TailWing", (-3.9, 0, 2.15), (0.65, 1.7, 0.09), paint, bevel=0.03)
    cyl("RotorMast", (0.35, 0, 2.85), 0.14, 0.55, dark, seg=14)
    rotor = box("MainRotor", (0.35, 0, 3.18), (6.6, 0.34, 0.07), dark,
                bevel=0.03)
    box("MainRotorCross", (0.35, 0, 3.20), (0.34, 6.6, 0.07), dark,
        bevel=0.03)
    _anim_spin(rotor)
    for sy in (-0.95, 0.95):
        limb("Skid", (-1.35, sy, 0.28), (1.95, sy, 0.28), 0.07, dark)
        limb("SkidUp", (1.95, sy, 0.28), (2.35, sy, 0.62), 0.07, dark)
        for x in (-0.8, 1.1):
            limb("SkidLeg", (x, sy, 0.30), (x, sy * 0.62, 1.05), 0.055, dark)
    ball("SearchLight", (2.15, 0, 1.15), 0.22,
         mat("SearchGlow", (1.0, 0.94, 0.78), emission=(1.0, 0.90, 0.65),
             emission_strength=1.8), seg=16, rings=10)
    for sy in (-0.94, 0.94):
        box("SideWindow", (0.55, sy, 2.05), (1.15, 0.06, 0.62), glass,
            bevel=0.08)
    cyl("Winch", (-0.55, -1.05, 2.15), 0.20, 0.30, dark,
        rot=(math.pi / 2, 0, 0), seg=16)


def _build_submarine():
    water = mat("SeaWater", (0.10, 0.42, 0.62), roughness=0.15, alpha=0.94)
    ground_disc(8.4, mat("SeaFloor", (0.55, 0.58, 0.48), roughness=1.0),
                "GroundSeaFloor")
    cyl("SeaSurface", (0, 0, 5.6), 8.2, 0.10, water, seg=40)
    hull = mat("SubHull", (0.96, 0.72, 0.22), metallic=0.35, roughness=0.35)
    dark = mat("SubDark", CHARCOAL, roughness=0.5)
    ball("Hull", (0, 0, 2.35), (3.15, 1.02, 1.02), hull, seg=30, rings=18)
    cyl("ConningTower", (0.75, 0, 3.55), 0.62, 1.05, hull, seg=22)
    ball("TowerTop", (0.75, 0, 4.08), (0.62, 0.62, 0.34), hull,
         seg=22, rings=12)
    limb("Periscope", (0.75, 0, 4.25), (0.75, 0, 5.05), 0.09, dark)
    limb("PeriscopeHead", (0.75, 0, 5.05), (1.25, 0, 5.05), 0.11, dark)
    glass = mat("PortholeGlass", (0.45, 0.78, 0.95), roughness=0.08,
                emission=(0.30, 0.62, 0.90), emission_strength=0.7)
    for x in (-1.9, -0.9, 0.1, 1.55, 2.35):
        cyl("Porthole", (x, -0.98, 2.55), 0.27, 0.10, glass,
            rot=(math.pi / 2, 0, 0), seg=20)
        torus("PortholeRing", (x, -1.02, 2.55), 0.30, 0.045, dark,
              major=24, minor=8)
    box("TailFinV", (-3.25, 0, 2.85), (0.85, 0.10, 1.55), hull, bevel=0.06)
    box("TailFinH", (-3.25, 0, 2.35), (0.85, 1.85, 0.10), hull, bevel=0.06)
    prop = box("Propeller", (-3.85, 0, 2.35), (0.08, 0.30, 1.85),
               mat("PropMetal", (0.82, 0.83, 0.86), metallic=0.95,
                   roughness=0.22), bevel=0.03)
    _anim_spin(prop, axis="X")
    for sy in (-1.25, 1.25):
        box("DivePlane", (1.65, sy, 2.15), (1.05, 0.85, 0.09), hull,
            bevel=0.04)
    ball("HeadLamp", (3.05, 0, 2.35), 0.30,
         mat("LampGlow", (1.0, 0.94, 0.78), emission=(1.0, 0.90, 0.65),
             emission_strength=2.0), seg=18, rings=12)
    bubble = mat("Bubble", (0.80, 0.93, 1.0), roughness=0.05, alpha=0.45)
    for i in range(14):
        x = -3.4 + i * 0.55
        b = ball("Bubble", (x, -1.6 + (i % 3) * 0.5, 3.4 + (i % 4) * 0.45),
                 0.11 + (i % 3) * 0.05, bubble, seg=12, rings=8)
        _anim_bob(b, 0.35)
    coral = mat("Coral", (0.92, 0.48, 0.45), roughness=0.9)
    for x, y in ((-4.8, -2.6), (4.6, -3.0), (-3.6, 3.4), (5.2, 2.4)):
        for j in range(4):
            limb("CoralBranch", (x, y, 0),
                 (x + 0.45 * math.cos(j * 1.7), y + 0.45 * math.sin(j * 1.7),
                  0.85), 0.11, coral, r2=0.05)
        ball("SeaRock", (x + 0.8, y + 0.4, 0.28), (0.65, 0.55, 0.40),
             mat("SeaRock", (0.45, 0.52, 0.52), roughness=1.0),
             seg=13, rings=9)
    fish_m = mat("FishOrange", (0.96, 0.58, 0.24), roughness=0.6)
    for x, y, z in ((-2.2, -3.2, 3.6), (2.8, -3.6, 4.1), (0.4, 3.8, 3.9)):
        fish = ball("Fish", (x, y, z), (0.42, 0.16, 0.22), fish_m,
                    seg=16, rings=10)
        cone("FishTail", (x - 0.52, y, z), 0.24, 0.42, fish_m,
             rot=(0, -math.pi / 2, 0), seg=12)
        _anim_bob(fish, 0.16)


def _build_bicycle():
    ground_disc(5.2, mat("PathStone", (0.62, 0.60, 0.56), roughness=0.9),
                "GroundPath")
    frame = mat("BikeFrame", (0.78, 0.28, 0.30), metallic=0.5, roughness=0.3)
    dark = mat("BikeDark", CHARCOAL, roughness=0.55)
    chrome = mat("BikeChrome", (0.90, 0.91, 0.93), metallic=1.0, roughness=0.16)
    tyre = mat("Tyre", (0.06, 0.06, 0.07), roughness=0.95)
    for x in (-1.85, 1.85):
        torus("Wheel", (x, 0, 0.95), 0.88, 0.075, tyre,
              rot=(0, math.pi / 2, 0), major=40, minor=10)
        cyl("Hub", (x, 0, 0.95), 0.10, 0.14, chrome,
            rot=(math.pi / 2, 0, 0), seg=14)
        for i in range(8):
            a = i * math.pi / 4
            limb("Spoke", (x, 0, 0.95),
                 (x + 0.84 * math.cos(a), 0, 0.95 + 0.84 * math.sin(a)),
                 0.018, chrome)
    rear, front = (-1.85, 0, 0.95), (1.85, 0, 0.95)
    seat_top, head_top, crank = (-0.55, 0, 2.05), (1.35, 0, 1.95), (0.05, 0, 0.85)
    for p1, p2 in ((rear, seat_top), (seat_top, head_top), (head_top, crank),
                   (crank, seat_top), (crank, rear), (head_top, front)):
        limb("FrameTube", p1, p2, 0.055, frame)
    box("Saddle", (-0.62, 0, 2.18), (0.72, 0.34, 0.14),
        mat("SaddleLeather", (0.42, 0.28, 0.18), roughness=0.75), bevel=0.06)
    limb("HandleStem", head_top, (1.45, 0, 2.25), 0.045, chrome)
    limb("HandleBar", (1.45, -0.62, 2.28), (1.45, 0.62, 2.28), 0.04, chrome)
    for sy in (-0.62, 0.62):
        cyl("Grip", (1.45, sy, 2.28), 0.065, 0.30, dark,
            rot=(math.pi / 2, 0, 0), seg=12)
    cyl("ChainRing", crank, 0.34, 0.06, dark, rot=(math.pi / 2, 0, 0), seg=24)
    for a in (0.7, 0.7 + math.pi):
        end = (crank[0] + 0.52 * math.cos(a), 0.16 if a < 2 else -0.16,
               crank[2] + 0.52 * math.sin(a))
        limb("CrankArm", crank, end, 0.04, chrome)
        box("Pedal", end, (0.42, 0.26, 0.07), dark, bevel=0.02)
    box("Basket", (2.05, 0, 1.72), (0.55, 0.95, 0.62),
        mat("BasketWicker", (0.68, 0.50, 0.30), roughness=0.95), bevel=0.07)
    for i, col in enumerate((TERRACOTTA, GOLD, (0.90, 0.55, 0.70))):
        ball("BasketFlower", (2.05, -0.28 + i * 0.28, 2.12), 0.16,
             mat("Flower%d" % i, col, roughness=0.8), seg=13, rings=9)
    ball("Bell", (1.42, -0.30, 2.38), 0.11,
         mat("BellGold", GOLD, metallic=0.9, roughness=0.25), seg=14, rings=9)
    limb("Kickstand", (-1.15, -0.10, 0.85), (-1.55, -0.62, 0.03), 0.04, dark)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.32, 0.56, 0.34), roughness=0.95)
    tree(-3.9, 2.8, 1.15, trunk, leaf, name="PathTree")
    tree(4.1, 2.5, 1.0, trunk, leaf, name="PathTree2")


def _build_guitar():
    _podium(2.9)
    body_m = mat("GuitarWood", (0.72, 0.42, 0.22), roughness=0.42)
    dark = mat("GuitarDark", (0.24, 0.15, 0.10), roughness=0.55)
    lower = ball("GuitarBodyLow", (0, 0, 1.35), (1.25, 0.34, 1.05), body_m,
                 seg=28, rings=16)
    ball("GuitarBodyUp", (0, 0, 2.25), (0.95, 0.33, 0.82), body_m,
         seg=26, rings=15)
    cyl("SoundHole", (0, -0.34, 2.18), 0.34, 0.06, dark,
        rot=(math.pi / 2, 0, 0), seg=26)
    torus("Rosette", (0, -0.38, 2.18), 0.42, 0.045,
          mat("RosetteGold", GOLD, metallic=0.6, roughness=0.4),
          major=30, minor=8)
    box("Bridge", (0, -0.36, 1.28), (0.95, 0.08, 0.20), dark, bevel=0.03)
    neck = box("Neck", (0, 0, 3.85), (0.46, 0.20, 2.15), dark, bevel=0.04)
    neck.rotation_euler = (0, 0.10, 0)
    head = box("Headstock", (0.24, 0, 5.12), (0.58, 0.18, 0.72), body_m,
               bevel=0.06)
    head.rotation_euler = (0, 0.10, 0)
    for i in range(7):
        box("Fret", (0.02 + i * 0.02, -0.12, 3.05 + i * 0.27),
            (0.48, 0.03, 0.035),
            mat("FretMetal", (0.85, 0.86, 0.88), metallic=1.0, roughness=0.25))
    string_m = mat("StringMetal", (0.92, 0.92, 0.94), metallic=1.0,
                   roughness=0.2)
    for i in range(6):
        x = -0.17 + i * 0.068
        limb("GuitarString", (x, -0.42, 1.28), (x + 0.20, -0.16, 5.05),
             0.012, string_m)
    for sx in (-0.36, 0.36):
        for z in (4.88, 5.12, 5.36):
            cyl("TuningPeg", (0.24 + sx, 0, z), 0.07, 0.16, string_m,
                rot=(0, math.pi / 2, 0), seg=12)
    stand = mat("StandDark", CHARCOAL, roughness=0.5)
    for a in (0.5, 2.6, 4.7):
        limb("StandLeg", (0, 0.25, 0.85),
             (1.0 * math.cos(a), 0.25 + 1.0 * math.sin(a), 0.34), 0.045, stand)
    limb("StandPost", (0, 0.25, 0.85), (0, 0.30, 1.65), 0.05, stand)
    pick = prism("Pick", (1.65, -1.15, 0.48), 0.55, 0.62, 0.10,
                 mat("PickGold", GOLD, metallic=0.5, roughness=0.35),
                 rot=(math.pi / 2, 0, 0.5))
    _anim_spin(pick)
    _anim_bob(lower, 0.03)


def _build_piano():
    ground_disc(5.6, mat("StageFloor", (0.30, 0.22, 0.16), roughness=0.55),
                "GroundStage")
    black = mat("PianoBlack", (0.05, 0.05, 0.07), metallic=0.25, roughness=0.16)
    gold = mat("PianoGold", GOLD, metallic=0.9, roughness=0.28)
    box("PianoBody", (0, 0.55, 1.55), (3.6, 2.5, 0.62), black, bevel=0.16)
    ball("PianoCurve", (1.55, 1.35, 1.55), (1.15, 1.05, 0.31), black,
         seg=24, rings=12)
    lid = box("PianoLid", (-0.15, 1.15, 2.55), (3.5, 2.3, 0.12), black,
              bevel=0.08)
    lid.rotation_euler = (-0.62, 0, 0)
    limb("LidStick", (1.35, 0.35, 1.85), (1.35, 1.55, 3.05), 0.045, gold)
    box("KeyBed", (0, -0.95, 1.42), (3.35, 0.85, 0.34), black, bevel=0.06)
    white = mat("KeyWhite", (0.97, 0.96, 0.93), roughness=0.3)
    for i in range(18):
        box("WhiteKey", (-1.53 + i * 0.18, -1.28, 1.62), (0.155, 0.62, 0.07),
            white, bevel=0.012)
    for i in range(13):
        if i % 7 in (2, 6):
            continue
        box("BlackKey", (-1.44 + i * 0.24, -1.12, 1.70), (0.10, 0.38, 0.09),
            black, bevel=0.012)
    for x, y in ((-1.55, -0.55), (1.55, -0.55), (1.35, 1.55)):
        cyl("PianoLeg", (x, y, 0.62), 0.13, 1.24, black, r_top=0.17, seg=16)
        ball("Caster", (x, y, 0.10), 0.12, gold, seg=14, rings=9)
    box("PedalBox", (0, -0.35, 0.42), (0.75, 0.30, 0.75), black, bevel=0.05)
    for x in (-0.22, 0, 0.22):
        box("Pedal", (x, -0.62, 0.14), (0.12, 0.34, 0.06), gold, bevel=0.02)
    box("MusicStand", (0, -0.35, 2.35), (1.35, 0.06, 0.95), black,
        rot=(-0.35, 0, 0), bevel=0.03)
    sheet = box("SheetMusic", (0, -0.42, 2.38), (1.15, 0.03, 0.80),
                mat("SheetPaper", WARM_WHITE, roughness=0.9),
                rot=(-0.35, 0, 0))
    for i in range(5):
        box("StaffLine", (0, -0.45, 2.16 + i * 0.12), (0.95, 0.015, 0.025),
            mat("InkDark", CHARCOAL, roughness=0.8), rot=(-0.35, 0, 0))
    box("BenchSeat", (0, -2.45, 0.92), (1.85, 0.62, 0.20),
        mat("BenchVelvet", (0.45, 0.16, 0.24), roughness=0.95),
        bevel=0.07, subdiv=1)
    for sx in (-0.78, 0.78):
        for sy in (-2.65, -2.25):
            cyl("BenchLeg", (sx, sy, 0.42), 0.06, 0.82, black, seg=12)
    for sx in (-2.55, 2.55):
        limb("Candelabra", (sx, 1.9, 0), (sx, 1.9, 2.5), 0.05, gold)
        flame = ball("CandleFlame", (sx, 1.9, 2.78), (0.13, 0.13, 0.24),
                     mat("FlameGlow", (1.0, 0.78, 0.42),
                         emission=(1.0, 0.72, 0.35), emission_strength=2.2),
                     seg=14, rings=10)
        _anim_pulse(flame, 0.15)


def _build_dinosaur():
    ground_disc(8.0, mat("JurassicGround", (0.42, 0.52, 0.32), roughness=1.0),
                "GroundJurassic")
    skin = mat("DinoSkin", (0.38, 0.58, 0.38), roughness=0.85)
    belly = mat("DinoBelly", (0.82, 0.78, 0.58), roughness=0.9)
    ball("DinoBody", (-0.2, 0, 2.15), (2.05, 0.95, 1.05), skin,
         seg=28, rings=17)
    ball("DinoBelly", (-0.1, 0, 1.75), (1.75, 0.88, 0.80), belly,
         seg=24, rings=14)
    limb("DinoNeck", (1.55, 0, 2.55), (2.55, 0, 3.35), 0.52, skin, r2=0.42)
    head = ball("DinoHead", (3.15, 0, 3.55), (0.85, 0.55, 0.58), skin,
                seg=24, rings=15)
    _anim_bob(head, 0.10)
    box("DinoJaw", (3.45, 0, 3.12), (1.05, 0.62, 0.28), belly, bevel=0.10)
    tooth = mat("ToothWhite", WARM_WHITE, roughness=0.4)
    for i in range(6):
        cone("Tooth", (3.05 + i * 0.17, -0.24, 3.30), 0.055, 0.22, tooth,
             rot=(math.pi, 0, 0), seg=8)
        cone("ToothUp", (3.05 + i * 0.17, 0.24, 3.30), 0.055, 0.22, tooth,
             rot=(math.pi, 0, 0), seg=8)
    for sy in (-0.50, 0.50):
        ball("DinoEye", (3.35, sy, 3.82), 0.13,
             mat("EyeDark", (0.05, 0.05, 0.06), roughness=0.2),
             seg=14, rings=10)
        ball("EyeGlint", (3.42, sy * 1.04, 3.90), 0.045,
             mat("GlintWhite", (1, 1, 1), emission=(1, 1, 1),
                 emission_strength=1.6), seg=10, rings=7)
    limb("DinoTail", (-1.95, 0, 2.35), (-4.55, 0, 1.55), 0.62, skin, r2=0.10)
    for i in range(7):
        x = -2.3 + i * 0.62
        cone("BackSpike", (x, 0, 3.28 - abs(i - 3) * 0.10), 0.20, 0.62,
             mat("SpikeGold", (0.88, 0.66, 0.30), roughness=0.7), seg=10)
    for x, sy in ((1.05, -0.62), (1.05, 0.62), (-1.35, -0.68), (-1.35, 0.68)):
        limb("DinoLeg", (x, sy, 1.65), (x, sy, 0.35), 0.34, skin, r2=0.27)
        ball("DinoFoot", (x + 0.22, sy, 0.20), (0.48, 0.34, 0.22), skin,
             seg=16, rings=10)
        for dy in (-0.18, 0, 0.18):
            cone("Claw", (x + 0.72, sy + dy, 0.16), 0.07, 0.30, tooth,
                 rot=(0, math.pi / 2, 0), seg=8)
    for sy in (-0.72, 0.72):
        limb("DinoArm", (1.55, sy, 2.05), (2.05, sy * 1.12, 1.55), 0.16,
             skin, r2=0.11)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("FernLeaf", (0.24, 0.52, 0.30), roughness=0.95)
    for x, y, s in ((-5.4, 3.0, 1.5), (5.2, 3.4, 1.35), (-6.0, -2.8, 1.2),
                    (5.8, -3.0, 1.15)):
        tree(x, y, s, trunk, leaf, pine=True, name="JurassicPine")
    for i in range(9):
        a = i * 0.8
        cone("Fern", (4.6 * math.cos(a), -3.9 + 0.7 * math.sin(a), 0.38),
             0.30, 0.78, leaf, seg=9)
    egg = ball("DinoEgg", (-3.4, -3.1, 0.55), (0.48, 0.48, 0.62),
               mat("EggShell", (0.92, 0.86, 0.72), roughness=0.8),
               seg=20, rings=13)
    _anim_pulse(egg, 0.03)


def _build_cat():
    _podium(2.7, color=(0.16, 0.15, 0.17))
    fur = mat("CatFur", (0.92, 0.58, 0.30), roughness=0.95)
    cream = mat("CatCream", (0.97, 0.90, 0.78), roughness=0.95)
    ball("CatBody", (0, 0.25, 1.05), (0.95, 0.78, 0.78), fur,
         seg=26, rings=16)
    ball("CatChest", (0, -0.45, 1.15), (0.62, 0.42, 0.66), cream,
         seg=22, rings=14)
    head = ball("CatHead", (0, -0.15, 2.25), (0.78, 0.70, 0.70), fur,
                seg=28, rings=17)
    _anim_bob(head, 0.05)
    for sx in (-0.48, 0.48):
        cone("CatEar", (sx, -0.10, 2.95), 0.30, 0.62, fur, seg=14)
        cone("CatEarInner", (sx, -0.30, 2.90), 0.17, 0.42,
             mat("EarPink", (0.95, 0.62, 0.66), roughness=0.9), seg=12)
    for sx in (-0.32, 0.32):
        ball("CatEye", (sx, -0.80, 2.38), 0.13,
             mat("EyeGreen", (0.16, 0.55, 0.32), roughness=0.15,
                 emission=(0.10, 0.45, 0.25), emission_strength=0.5),
             seg=16, rings=11)
        ball("EyeGlint", (sx + 0.04, -0.90, 2.46), 0.045,
             mat("GlintWhite", (1, 1, 1), emission=(1, 1, 1),
                 emission_strength=1.8), seg=10, rings=7)
    cone("CatNose", (0, -0.86, 2.12), 0.11, 0.14,
         mat("NosePink", (0.92, 0.45, 0.52), roughness=0.7),
         rot=(-math.pi / 2, 0, 0), seg=12)
    whisker = mat("Whisker", WARM_WHITE, roughness=0.6)
    for sx in (-1, 1):
        for dz in (-0.08, 0.02, 0.12):
            limb("Whisker", (sx * 0.18, -0.82, 2.10 + dz),
                 (sx * 1.05, -1.05, 2.02 + dz * 1.6), 0.014, whisker)
    for sx in (-0.48, 0.48):
        limb("FrontLeg", (sx, -0.55, 0.95), (sx, -0.62, 0.42), 0.20, fur,
             r2=0.17)
        ball("FrontPaw", (sx, -0.78, 0.42), (0.26, 0.34, 0.16), cream,
             seg=16, rings=10)
        ball("HindPaw", (sx * 1.65, -0.35, 0.48), (0.34, 0.52, 0.24), fur,
             seg=18, rings=11)
    tail = torus("CatTail", (1.05, 0.55, 0.75), 0.85, 0.16, fur,
                 rot=(0, 0.5, 0), arc=230, start=-40, major=30, minor=10)
    _anim_bob(tail, 0.08)
    torus("CatCollar", (0, -0.12, 1.72), 0.58, 0.07,
          mat("CollarTeal", (0.16, 0.55, 0.58), roughness=0.5),
          rot=(math.pi / 2.25, 0, 0), major=30, minor=9)
    bell = ball("CollarBell", (0, -0.72, 1.52), 0.15,
                mat("BellGold", GOLD, metallic=0.9, roughness=0.25),
                seg=16, rings=11)
    _anim_pulse(bell, 0.08)
    yarn = ball("YarnBall", (1.85, -1.35, 0.62), 0.42,
                mat("YarnTeal", (0.22, 0.65, 0.68), roughness=0.95),
                seg=22, rings=14)
    for a in (0, 1.05, 2.09):
        torus("YarnWrap", (1.85, -1.35, 0.62), 0.42, 0.035,
              mat("YarnLight", (0.45, 0.82, 0.84), roughness=0.95),
              rot=(a, a * 0.7, 0), major=28, minor=7)
    _anim_spin(yarn)
    cyl("MilkBowl", (-1.85, -1.25, 0.45), 0.48, 0.26,
        mat("BowlBlue", DUSTY_BLUE, roughness=0.4), r_top=0.58, seg=24)
    cyl("Milk", (-1.85, -1.25, 0.57), 0.48, 0.05, cream, seg=24)


def _build_aquarium():
    ground_disc(5.4, mat("RoomFloorDark", (0.18, 0.17, 0.19), roughness=0.5),
                "GroundRoom")
    stand = mat("StandWood", WOOD_DARK, roughness=0.75)
    box("TankStand", (0, 0, 0.75), (4.5, 1.9, 1.5), stand, bevel=0.06)
    for sx in (-1.05, 1.05):
        box("StandDoor", (sx, -0.97, 0.78), (1.75, 0.06, 1.15),
            mat("StandDoorWood", WOOD, roughness=0.8), bevel=0.04)
        ball("DoorKnob", (sx * 0.35, -1.04, 0.78), 0.07,
             mat("KnobGold", GOLD, metallic=0.85, roughness=0.3),
             seg=12, rings=8)
    glass = mat("TankGlass", (0.72, 0.90, 0.97), roughness=0.05, alpha=0.22)
    box("TankGlass", (0, 0, 2.85), (4.6, 2.0, 2.55), glass, bevel=0.03)
    water = box("TankWater", (0, 0, 2.78), (4.35, 1.78, 2.32),
                mat("TankBlue", (0.16, 0.52, 0.76), roughness=0.12,
                    alpha=0.55), bevel=0.02)
    _anim_pulse(water, 0.006)
    box("TankRimTop", (0, 0, 4.18), (4.75, 2.15, 0.16), stand, bevel=0.04)
    box("TankRimBase", (0, 0, 1.55), (4.75, 2.15, 0.16), stand, bevel=0.04)
    box("TankLight", (0, 0, 4.38), (3.2, 0.7, 0.18),
        mat("TankLightGlow", (0.85, 0.95, 1.0), emission=(0.65, 0.88, 1.0),
            emission_strength=1.8), bevel=0.05)
    box("Gravel", (0, 0, 1.72), (4.3, 1.72, 0.22),
        mat("GravelSand", (0.82, 0.74, 0.58), roughness=1.0), bevel=0.03)
    coral = mat("Coral", (0.92, 0.48, 0.45), roughness=0.9)
    for x in (-1.75, 1.8):
        for j in range(4):
            limb("CoralBranch", (x, 0.35, 1.82),
                 (x + 0.4 * math.cos(j * 1.7), 0.35 + 0.3 * math.sin(j * 1.7),
                  2.55), 0.09, coral, r2=0.04)
    leaf = mat("PlantLeaf", (0.24, 0.62, 0.36), roughness=0.9)
    for x in (-1.15, -0.55, 0.95, 1.45):
        for j in range(3):
            limb("WaterPlant", (x, 0.55, 1.82),
                 (x + 0.28 * math.sin(j * 2.1), 0.55, 3.15 + j * 0.22),
                 0.055, leaf, r2=0.02)
    box("TreasureChestMini", (0.15, -0.35, 1.98), (0.85, 0.58, 0.42),
        mat("ChestWood", WOOD, roughness=0.8), bevel=0.05)
    ball("ChestGold", (0.15, -0.35, 2.24), (0.34, 0.24, 0.16),
         mat("ChestGoldMat", GOLD, metallic=0.85, roughness=0.3),
         seg=16, rings=10)
    fish_cols = ((0.96, 0.58, 0.24), (0.30, 0.65, 0.95),
                 (0.95, 0.80, 0.30), (0.90, 0.45, 0.70),
                 (0.45, 0.85, 0.55))
    for i, (x, y, z) in enumerate(((-1.35, -0.35, 3.25), (-0.25, -0.55, 2.75),
                                   (0.95, -0.30, 3.45), (1.65, -0.60, 2.85),
                                   (-0.85, -0.15, 3.70))):
        fm = mat("Fish%d" % i, fish_cols[i], roughness=0.55)
        fish = ball("TankFish", (x, y, z), (0.36, 0.14, 0.20), fm,
                    seg=18, rings=11)
        cone("TankFishTail", (x - 0.46, y, z), 0.21, 0.36, fm,
             rot=(0, -math.pi / 2, 0), seg=12)
        ball("TankFishEye", (x + 0.24, y - 0.13, z + 0.06), 0.045,
             mat("EyeDark", CHARCOAL, roughness=0.25), seg=10, rings=7)
        _anim_bob(fish, 0.13)
    bubble = mat("Bubble", (0.85, 0.95, 1.0), roughness=0.05, alpha=0.5)
    for i in range(12):
        b = ball("TankBubble", (-1.9 + (i % 4) * 1.25, -0.65,
                                2.1 + (i // 4) * 0.62),
                 0.06 + (i % 3) * 0.03, bubble, seg=11, rings=8)
        _anim_bob(b, 0.28)


# ======================================================= v19 new scenes
def _build_egyptian_temple():
    sand = mat("TempleSand", (0.90, 0.76, 0.52), roughness=1.0)
    stone = mat("TempleStone", (0.84, 0.70, 0.48), roughness=0.95)
    stone2 = mat("TempleStone2", (0.76, 0.62, 0.42), roughness=0.95)
    gold = mat("TempleGold", GOLD, metallic=0.9, roughness=0.3)
    teal = mat("TempleTeal", (0.16, 0.52, 0.55), roughness=0.5)
    ground_disc(9.2, sand, "GroundTemple")
    box("TemplePlatform", (0, 0.8, 0.25), (8.4, 5.6, 0.5), stone2, bevel=0.05)
    for i in range(4):
        box("TempleStep", (0, -2.6 - i * 0.42, 0.32 - i * 0.08),
            (3.2 - i * 0.3, 0.45, 0.16), stone)
    # Pylon towers with sloped fronts + doorway.
    for sx in (-2.5, 2.5):
        box("Pylon", (sx, 1.6, 2.4), (2.6, 1.6, 4.8), stone, bevel=0.08)
        box("PylonTrim", (sx, 0.78, 4.55), (2.7, 0.12, 0.35), teal)
        for j in range(3):
            box("PylonGlyph", (sx - 0.7 + j * 0.7, 0.76, 3.4),
                (0.34, 0.08, 0.9), gold if j == 1 else teal, bevel=0.03)
    box("TempleDoor", (0, 1.6, 1.9), (1.7, 1.7, 3.8),
        mat("TempleDark", (0.16, 0.12, 0.09), roughness=0.9))
    box("DoorLintel", (0, 0.72, 3.95), (2.3, 0.14, 0.4), gold)
    ball("SunDisc", (0, 0.65, 4.55), 0.42,
         mat("SunDiscGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
             emission_strength=1.6), seg=20, rings=13)
    # Colonnade + obelisks.
    for sx in (-3.6, -1.8, 1.8, 3.6):
        cyl("TempleColumn", (sx, -0.6, 1.9), 0.34, 3.4, stone,
            r_top=0.28, seg=14)
        cyl("ColumnCapital", (sx, -0.6, 3.75), 0.48, 0.35, teal,
            r_top=0.34, seg=14)
    box("ColonnadeRoof", (0, -0.6, 4.05), (8.4, 1.1, 0.3), stone2, bevel=0.04)
    for sx in (-5.2, 5.2):
        cyl("Obelisk", (sx, -1.8, 2.2), 0.42, 4.4, stone2, r_top=0.26, seg=4)
        cone("ObeliskTip", (sx, -1.8, 4.75), 0.38, 0.7, gold, seg=4)
        box("ObeliskBase", (sx, -1.8, 0.3), (1.2, 1.2, 0.6), stone)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(-6.6, 2.6, 1.1, trunk, leaf, name="TemplePalm")
    _palm(6.6, 2.6, 1.0, trunk, leaf, name="TemplePalm2")
    sun = ball("TempleSun", (-6.5, 5.5, 7.2), 0.85,
               mat("SunGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)


def _build_nile_felucca():
    water = mat("NileWater", (0.12, 0.42, 0.66), roughness=0.12, alpha=0.94)
    ground_disc(9.0, water, "GroundNile")
    wood = mat("FeluccaWood", WOOD, roughness=0.75)
    wood_d = mat("FeluccaWoodDark", WOOD_DARK, roughness=0.8)
    sail_m = mat("SailWhite", (0.96, 0.94, 0.88), roughness=0.9)
    # Hull: tapered box + raised bow/stern.
    box("Hull", (0, 0, 0.55), (5.6, 1.5, 0.8), wood, bevel=0.28, subdiv=1)
    box("HullTrim", (0, 0, 0.98), (5.7, 1.56, 0.14),
        mat("HullGold", GOLD, metallic=0.7, roughness=0.4), bevel=0.05)
    cone("Bow", (3.25, 0, 0.85), 0.55, 1.5, wood,
         rot=(0, -math.pi / 2.6, 0), seg=12)
    cone("Stern", (-3.2, 0, 0.9), 0.5, 1.4, wood_d,
         rot=(0, math.pi / 2.6, 0), seg=12)
    for x in (-1.8, -0.6, 0.6, 1.8):
        box("Bench", (x, 0, 1.05), (0.7, 1.25, 0.12), wood_d, bevel=0.03)
    # Mast, lateen yard and triangular sail.
    limb("Mast", (0.3, 0, 0.9), (0.3, 0, 5.4), 0.09, wood_d)
    limb("Yard", (-2.5, 0, 2.0), (2.4, 0, 5.9), 0.06, wood_d)
    _triangle_plate("Sail", (0.05, 0.05, 3.55), 4.6, 3.5, 0.06, sail_m,
                    rot=(0, 0, math.radians(38)))
    limb("RopeBow", (2.4, 0, 5.9), (3.4, 0, 1.2), 0.025, wood_d, seg=6)
    limb("RopeStern", (-2.5, 0, 2.0), (-3.3, 0, 1.2), 0.025, wood_d, seg=6)
    flag = box("Flag", (0.72, 0, 5.55), (0.85, 0.05, 0.45),
               mat("FlagRed", (0.82, 0.26, 0.28), roughness=0.8), bevel=0.02)
    _anim_pulse(flag, 0.06)
    # River bank, palms, reeds, sun.
    box("Bank", (0, 5.6, 0.18), (15.0, 3.4, 0.36),
        mat("BankSand", (0.88, 0.76, 0.54), roughness=1.0), bevel=0.1)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    for x, sc in ((-5.5, 1.15), (-2.5, 0.95), (3.2, 1.1), (6.0, 0.9)):
        _palm(x, 5.4, sc, trunk, leaf, name="NilePalm")
    reed = mat("Reed", (0.30, 0.58, 0.34), roughness=0.95)
    for i in range(14):
        x = -6.5 + i * 1.0
        limb("Reed", (x, 3.7, 0), (x + 0.15, 3.7, 1.1 + (i % 3) * 0.25),
             0.035, reed, r2=0.015, seg=6)
    for i in range(5):
        wave = torus("WaveRing", (-4.5 + i * 2.2, -2.6 + (i % 2), 0.06),
                     0.55, 0.045, mat("Foam", (0.92, 0.96, 0.98),
                                      roughness=0.4), major=24, minor=6)
        _anim_pulse(wave, 0.10)
    _cloud(4.5, 5.0, 7.6, 1.2, mat("CloudWhite", (0.98, 0.98, 0.99),
                                   roughness=1.0))


def _build_bakery():
    _room_shell((0.94, 0.88, 0.78), (0.72, 0.56, 0.38))
    wood = mat("BakeryWood", WOOD, roughness=0.7)
    cream = mat("BakeryCream", (0.97, 0.93, 0.84), roughness=0.8)
    pink = mat("BakeryPink", (0.94, 0.62, 0.68), roughness=0.8)
    glass = mat("BakeryGlass", (0.78, 0.90, 0.96), roughness=0.08, alpha=0.35)
    box("Counter", (0, 0.9, 0.75), (5.6, 1.5, 1.5), wood, bevel=0.05)
    box("CounterTop", (0, 0.9, 1.56), (5.8, 1.7, 0.12), cream, bevel=0.03)
    box("DisplayGlass", (0, 0.55, 2.05), (5.2, 0.08, 0.95), glass)
    box("DisplayShelf", (0, 0.95, 1.95), (5.2, 0.9, 0.07), cream)
    # Cakes, cupcakes, croissants on display.
    cake_cols = [(0.94, 0.62, 0.68), (0.55, 0.36, 0.24), (0.97, 0.90, 0.76),
                 (0.62, 0.80, 0.62), (0.72, 0.58, 0.90)]
    for i, col in enumerate(cake_cols):
        x = -2.1 + i * 1.05
        cyl("Cake", (x, 0.95, 2.22), 0.34, 0.42,
            mat("CakeIcing", col, roughness=0.65), seg=20)
        ball("Cherry", (x, 0.95, 2.52), 0.10,
             mat("Cherry", (0.78, 0.12, 0.22), roughness=0.3),
             seg=12, rings=8)
        cyl("Cupcake", (x, 0.35, 1.78), 0.17, 0.22,
            mat("CupcakeWrap", (0.88, 0.70, 0.48), roughness=0.8),
            r_top=0.22, seg=14)
        ball("CupcakeTop", (x, 0.35, 1.97), (0.22, 0.22, 0.16),
             mat("Frosting", col, roughness=0.7), seg=14, rings=9)
    # Bread shelves on the back wall.
    bread = mat("Bread", (0.84, 0.62, 0.36), roughness=0.9)
    for shelf_z in (1.5, 2.3):
        box("BreadShelf", (-1.6, 2.95, shelf_z), (4.6, 0.35, 0.09), wood)
        for i in range(6):
            ball("Loaf", (-3.5 + i * 0.76, 2.9, shelf_z + 0.24),
                 (0.32, 0.20, 0.20), bread, seg=14, rings=9)
    # Awning sign + hanging lamps + cafe tables.
    box("SignBoard", (1.9, 3.0, 2.75), (2.6, 0.1, 0.85), pink, bevel=0.05)
    _text3d("CAKE", (1.9, 2.9, 2.75), 0.52,
            mat("SignGold", GOLD, metallic=0.8, roughness=0.35))
    for x in (-2.2, 0, 2.2):
        limb("LampCord", (x, -0.4, 3.4), (x, -0.4, 2.85), 0.025,
             mat("CordDark", CHARCOAL, roughness=0.6), seg=6)
        cone("LampShade", (x, -0.4, 2.68), 0.34, 0.36,
             mat("ShadePink", (0.94, 0.62, 0.68), roughness=0.6), seg=18)
        ball("LampBulb", (x, -0.4, 2.5), 0.13,
             mat("BulbWarm", (1.0, 0.88, 0.62), emission=(1.0, 0.84, 0.55),
                 emission_strength=1.7), seg=14, rings=9)
    for x in (-2.3, 2.3):
        cyl("CafeTable", (x, -1.9, 0.95), 0.62, 0.09, cream, seg=22)
        cyl("TableLeg", (x, -1.9, 0.45), 0.07, 0.9, wood, seg=10)
        cyl("PlateCake", (x, -1.9, 1.08), 0.26, 0.16, pink, seg=18)


def _build_workshop():
    _room_shell((0.82, 0.80, 0.76), (0.52, 0.42, 0.30))
    wood = mat("BenchWood", WOOD, roughness=0.75)
    wood_d = mat("BenchWoodDark", WOOD_DARK, roughness=0.8)
    metal = mat("ToolMetal", (0.62, 0.64, 0.68), metallic=0.9, roughness=0.35)
    red = mat("ToolRed", (0.80, 0.24, 0.24), roughness=0.55)
    box("Workbench", (0, 1.2, 1.0), (5.8, 1.6, 0.22), wood, bevel=0.04)
    for sx in (-2.6, 2.6):
        for sy in (0.6, 1.8):
            box("BenchLeg", (sx, sy, 0.45), (0.22, 0.22, 0.9), wood_d)
    box("BenchShelf", (0, 1.2, 0.35), (5.4, 1.3, 0.12), wood_d)
    # Planks, saw, hammer, drill, toolbox on the bench.
    for i in range(3):
        box("Plank", (-1.9, 1.5 - i * 0.28, 1.22 + i * 0.09),
            (2.4, 0.24, 0.08), mat("PlankWood", (0.78, 0.60, 0.40),
                                   roughness=0.85), rot=(0, 0, 0.06 * i))
    box("SawBlade", (0.7, 1.0, 1.28), (1.3, 0.05, 0.30), metal,
        rot=(0, 0, -0.18), bevel=0.02)
    box("SawHandle", (1.45, 0.92, 1.30), (0.42, 0.14, 0.42), wood_d,
        bevel=0.06)
    limb("HammerHandle", (1.9, 1.55, 1.18), (2.55, 1.15, 1.18), 0.05, wood)
    box("HammerHead", (2.62, 1.10, 1.22), (0.34, 0.16, 0.16), metal,
        rot=(0, 0, -0.55), bevel=0.02)
    box("Toolbox", (-2.45, 0.85, 1.38), (1.15, 0.6, 0.55), red, bevel=0.05)
    torus("ToolboxHandle", (-2.45, 0.85, 1.78), 0.34, 0.045, metal,
          rot=(0, math.pi / 2, 0), arc=180, major=18, minor=7)
    # Pegboard with hanging tools.
    box("Pegboard", (0.4, 3.02, 2.15), (5.2, 0.1, 1.9),
        mat("Pegboard", (0.72, 0.58, 0.42), roughness=0.9))
    for i in range(6):
        x = -1.9 + i * 0.92
        limb("HangTool", (x, 2.92, 2.75), (x, 2.92, 1.95), 0.045,
             metal if i % 2 else red, seg=8)
        ball("ToolKnob", (x, 2.92, 2.82), 0.09, wood_d, seg=10, rings=7)
    # Stool, lamp, shelf with paint cans, half-built chair.
    cyl("StoolSeat", (-1.7, -0.9, 0.85), 0.48, 0.12, wood, seg=20)
    for a in range(4):
        ang = a * math.pi / 2 + 0.4
        limb("StoolLeg", (-1.7 + 0.34 * math.cos(ang),
                          -0.9 + 0.34 * math.sin(ang), 0),
             (-1.7 + 0.28 * math.cos(ang), -0.9 + 0.28 * math.sin(ang),
              0.82), 0.045, wood_d, seg=8)
    limb("LampArm", (2.75, 1.75, 1.1), (2.35, 1.35, 2.15), 0.045, metal)
    cone("DeskLamp", (2.25, 1.28, 2.25), 0.30, 0.38, red,
         rot=(0.7, 0, 0.4), seg=18)
    box("ChairSeat", (1.75, -1.15, 0.72), (0.95, 0.9, 0.12), wood, bevel=0.03)
    for sx in (1.38, 2.12):
        for sy in (-1.5, -0.8):
            box("ChairLeg", (sx, sy, 0.36), (0.11, 0.11, 0.72), wood_d)
    box("ChairBack", (1.75, -0.72, 1.35), (0.95, 0.11, 1.15), wood,
        bevel=0.03)
    for i, col in enumerate([(0.82, 0.30, 0.30), (0.30, 0.52, 0.86),
                             (0.36, 0.72, 0.44), (0.95, 0.78, 0.32)]):
        cyl("PaintCan", (-2.9 + i * 0.62, 2.75, 0.78), 0.24, 0.5,
            mat("PaintCan", col, metallic=0.4, roughness=0.45), seg=16)


def _build_classroom():
    _room_shell((0.90, 0.90, 0.86), (0.66, 0.54, 0.40), width=8.4, depth=6.8,
                height=3.8)
    wood = mat("DeskWood", (0.76, 0.60, 0.42), roughness=0.75)
    board_m = mat("BoardGreen", (0.16, 0.38, 0.30), roughness=0.85)
    box("Blackboard", (0, 3.32, 2.15), (5.6, 0.1, 2.0), board_m, bevel=0.03)
    box("BoardFrame", (0, 3.36, 2.15), (5.85, 0.06, 2.25), wood)
    for i in range(4):
        box("ChalkLine", (-1.9 + (i % 2) * 2.2, 3.25, 2.65 - i * 0.38),
            (1.7 - (i % 3) * 0.35, 0.04, 0.07),
            mat("Chalk", (0.96, 0.96, 0.94), roughness=1.0))
    ball("Globe", (3.15, 2.35, 1.55), 0.52,
         mat("GlobeBlue", (0.28, 0.52, 0.84), roughness=0.55),
         seg=22, rings=14)
    for dx, dz in ((-0.25, 0.15), (0.22, -0.1), (0.05, 0.35)):
        ball("Continent", (3.15 + dx, 1.88, 1.55 + dz), (0.20, 0.10, 0.16),
             mat("Continent", (0.38, 0.66, 0.40), roughness=0.8),
             seg=12, rings=8)
    cyl("GlobeStand", (3.15, 2.35, 0.85), 0.07, 0.85,
        mat("StandMetal", CHARCOAL, metallic=0.6, roughness=0.4), seg=10)
    # Teacher desk + apple + books.
    box("TeacherDesk", (-2.7, 2.1, 0.62), (2.2, 1.0, 1.05), wood, bevel=0.04)
    ball("Apple", (-3.2, 1.95, 1.32), 0.17,
         mat("AppleRed", (0.82, 0.20, 0.22), roughness=0.35),
         seg=16, rings=11)
    limb("AppleStem", (-3.2, 1.95, 1.45), (-3.14, 1.95, 1.62), 0.025,
         mat("StemBrown", WOOD_DARK, roughness=0.9), seg=6)
    book_cols = [(0.82, 0.30, 0.30), (0.30, 0.52, 0.86), (0.36, 0.72, 0.44)]
    for i, col in enumerate(book_cols):
        box("Book", (-2.25, 2.15, 1.22 + i * 0.13), (0.62, 0.45, 0.11),
            mat("BookCover", col, roughness=0.8), rot=(0, 0, 0.12 * i),
            bevel=0.02)
    # Student desks in rows with chairs and backpacks.
    for row in range(2):
        for col_i in range(3):
            x = -2.5 + col_i * 2.5
            y = 0.55 - row * 2.1
            box("StudentDesk", (x, y, 0.78), (1.55, 0.95, 0.12), wood,
                bevel=0.03)
            for sx in (-0.65, 0.65):
                box("DeskLeg", (x + sx, y, 0.36), (0.1, 0.8, 0.72),
                    mat("DeskMetal", (0.55, 0.57, 0.60), metallic=0.7,
                        roughness=0.4))
            box("StudentChair", (x, y - 0.95, 0.48), (0.85, 0.8, 0.1),
                mat("ChairBlue", (0.30, 0.48, 0.82), roughness=0.7),
                bevel=0.03)
            box("ChairBack", (x, y - 1.32, 0.95), (0.85, 0.09, 0.85),
                mat("ChairBlue", (0.30, 0.48, 0.82), roughness=0.7),
                bevel=0.03)
            box("Notebook", (x - 0.25, y, 0.90), (0.55, 0.42, 0.05),
                mat("Notebook", book_cols[(row + col_i) % 3],
                    roughness=0.85), rot=(0, 0, 0.2), bevel=0.01)
    # Clock + alphabet cards.
    cyl("Clock", (-3.4, 3.3, 3.05), 0.42, 0.09,
        mat("ClockWhite", (0.96, 0.95, 0.92), roughness=0.6),
        rot=(math.pi / 2, 0, 0), seg=24)
    limb("ClockHand", (-3.4, 3.23, 3.05), (-3.4, 3.23, 3.32), 0.03,
         mat("HandDark", CHARCOAL, roughness=0.6), seg=6)
    limb("ClockHand2", (-3.4, 3.23, 3.05), (-3.18, 3.23, 2.95), 0.03,
         mat("HandDark", CHARCOAL, roughness=0.6), seg=6)
    for i, col in enumerate(book_cols + [(0.95, 0.78, 0.32),
                                        (0.72, 0.58, 0.90)]):
        box("Card", (-4.12, 2.2 - i * 0.85, 2.7), (0.06, 0.68, 0.85),
            mat("CardColor", col, roughness=0.85), bevel=0.02)


def _build_farm():
    grass = mat("FarmGrass", (0.40, 0.62, 0.34), roughness=1.0)
    ground_disc(9.4, grass, "GroundFarm")
    barn_m = mat("BarnRed", (0.72, 0.28, 0.24), roughness=0.85)
    roof_m = mat("BarnRoof", (0.42, 0.30, 0.22), roughness=0.9)
    white = mat("FarmWhite", (0.95, 0.93, 0.88), roughness=0.85)
    box("Barn", (-2.6, 2.2, 1.7), (4.6, 3.6, 3.4), barn_m, bevel=0.05)
    prism("BarnRoof", (-2.6, 2.2, 4.15), 5.1, 4.1, 1.7, roof_m,
          rot=(0, 0, math.pi / 2))
    box("BarnDoor", (-2.6, 0.36, 1.35), (1.9, 0.1, 2.5), white, bevel=0.03)
    for ang in (0.85, -0.85):
        box("DoorCross", (-2.6, 0.30, 1.35), (2.7, 0.06, 0.22), barn_m,
            rot=(ang, 0, 0))
    box("BarnWindow", (-2.6, 0.36, 3.25), (0.9, 0.1, 0.9), white, bevel=0.03)
    cyl("Silo", (0.9, 2.9, 2.6), 0.95, 5.2,
        mat("SiloMetal", (0.78, 0.80, 0.83), metallic=0.7, roughness=0.4),
        seg=22)
    ball("SiloTop", (0.9, 2.9, 5.25), (0.98, 0.98, 0.75),
         mat("SiloRoof", (0.62, 0.64, 0.68), metallic=0.7, roughness=0.4),
         seg=22, rings=12)
    # Fence, hay bales, tractor, cow, crops, tree, sun.
    fence_m = mat("FenceWood", WOOD, roughness=0.9)
    for i in range(9):
        x = -6.4 + i * 1.6
        box("FencePost", (x, -2.9, 0.55), (0.14, 0.14, 1.1), fence_m)
    for z in (0.45, 0.85):
        box("FenceRail", (0, -2.9, z), (13.2, 0.09, 0.16), fence_m)
    hay = mat("Hay", (0.90, 0.74, 0.40), roughness=1.0)
    for x, y in ((3.6, 0.6), (4.9, -0.7), (-5.6, -0.9)):
        cyl("HayBale", (x, y, 0.62), 0.62, 1.0, hay,
            rot=(math.pi / 2, 0, 0), seg=20)
    green = mat("TractorGreen", (0.24, 0.56, 0.30), roughness=0.5)
    box("TractorBody", (3.4, -1.9, 0.95), (2.3, 1.15, 0.95), green,
        bevel=0.12)
    box("TractorCab", (2.85, -1.9, 1.95), (1.15, 1.1, 1.15),
        mat("CabGlass", (0.45, 0.68, 0.86), roughness=0.15, alpha=0.75),
        bevel=0.08)
    for x, r in ((2.65, 0.72), (4.35, 0.48)):
        for sy in (-2.55, -1.25):
            cyl("TractorWheel", (x, sy, r), r, 0.34,
                mat("Tire", (0.10, 0.10, 0.11), roughness=0.95),
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("WheelHub", (x, sy + (0.19 if sy < -1.9 else -0.19), r),
                r * 0.42, 0.06, mat("HubYellow", (0.95, 0.78, 0.30),
                                    roughness=0.5),
                rot=(math.pi / 2, 0, 0), seg=16)
    cow_m = mat("CowWhite", (0.95, 0.94, 0.90), roughness=0.9)
    spot_m = mat("CowSpot", (0.22, 0.20, 0.20), roughness=0.9)
    ball("CowBody", (-4.6, -1.7, 1.25), (1.05, 0.62, 0.62), cow_m,
         seg=20, rings=13)
    ball("CowSpot1", (-4.85, -2.28, 1.45), (0.42, 0.10, 0.34), spot_m,
         seg=14, rings=9)
    ball("CowHead", (-3.35, -1.7, 1.45), (0.48, 0.42, 0.46), cow_m,
         seg=18, rings=12)
    ball("CowMuzzle", (-2.95, -1.7, 1.28), (0.28, 0.34, 0.30),
         mat("MuzzlePink", (0.94, 0.70, 0.70), roughness=0.85),
         seg=14, rings=9)
    for dx in (-0.75, 0.75):
        for dy in (-0.38, 0.38):
            limb("CowLeg", (-4.6 + dx, -1.7 + dy, 0.85),
                 (-4.6 + dx, -1.7 + dy, 0.02), 0.13, cow_m, seg=10)
    crop = mat("CropGreen", (0.32, 0.66, 0.32), roughness=1.0)
    for row in range(3):
        for i in range(7):
            cone("Crop", (1.8 + i * 0.85, 4.6 - row * 0.8, 0.42),
                 0.30, 0.85, crop, seg=9)
    tree(-6.6, 3.6, 1.35, mat("Trunk", WOOD_DARK, roughness=1.0),
         mat("Leaf", (0.32, 0.58, 0.34), roughness=0.95), name="FarmTree")
    sun = ball("FarmSun", (6.8, 5.6, 7.4), 0.85,
               mat("SunGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)


def _build_space_station():
    ground_disc(8.6, mat("SpaceGround", (0.03, 0.04, 0.09), roughness=0.4),
                "GroundSpace")
    hull = mat("StationHull", (0.86, 0.88, 0.91), metallic=0.65,
               roughness=0.32)
    dark = mat("StationDark", (0.20, 0.22, 0.28), metallic=0.6, roughness=0.45)
    gold = mat("StationGold", GOLD, metallic=0.9, roughness=0.3)
    panel_m = mat("SolarPanel", (0.14, 0.30, 0.72), metallic=0.5,
                  roughness=0.28)
    cyl("CoreModule", (0, 0, 3.1), 0.95, 5.6, hull,
        rot=(0, math.pi / 2, 0), seg=26)
    for x in (-1.9, 0, 1.9):
        torus("ModuleRing", (x, 0, 3.1), 0.97, 0.09, gold,
              rot=(0, math.pi / 2, 0), major=30, minor=8)
    cyl("LabModule", (0.4, 0, 3.1), 0.72, 4.4, hull,
        rot=(math.pi / 2, 0, 0), seg=24)
    ball("Cupola", (0.4, -2.45, 3.1), 0.78,
         mat("CupolaGlass", (0.45, 0.72, 0.92), roughness=0.1, alpha=0.7),
         seg=22, rings=14)
    # Truss + solar wings.
    limb("Truss", (-5.6, 0, 3.1), (5.6, 0, 3.1), 0.13, dark, seg=10)
    for sx in (-4.1, 4.1):
        for sz in (4.35, 1.85):
            box("SolarWing", (sx, 0, sz), (2.7, 0.08, 2.1), panel_m,
                bevel=0.03)
            for i in range(3):
                box("PanelLine", (sx - 0.85 + i * 0.85, -0.06, sz),
                    (0.07, 0.04, 2.0), hull)
    # Docked capsule, dish, antenna, lights.
    cone("Capsule", (-3.6, 0, 3.1), 0.85, 1.7, hull,
         rot=(0, math.pi / 2, 0), seg=24)
    cyl("CapsuleBand", (-2.95, 0, 3.1), 0.88, 0.35, gold,
        rot=(0, math.pi / 2, 0), seg=24)
    dish = ball("Dish", (2.9, -1.3, 4.35), (0.95, 0.95, 0.38), hull,
                seg=24, rings=12)
    dish.rotation_euler = (math.radians(55), 0, 0)
    limb("DishArm", (2.2, -0.5, 3.5), (2.9, -1.25, 4.3), 0.07, dark)
    limb("Antenna", (1.6, 0.6, 3.9), (1.9, 0.9, 5.9), 0.04, dark, seg=8)
    beacon = ball("Beacon", (1.9, 0.9, 6.0), 0.16,
                  mat("BeaconRed", (1.0, 0.30, 0.30),
                      emission=(1.0, 0.22, 0.22), emission_strength=2.4),
                  seg=14, rings=9)
    _anim_pulse(beacon, 0.25)
    for x in (-2.4, -1.2, 1.2, 2.4):
        ball("Porthole", (x, -0.92, 3.35), 0.20,
             mat("PortholeGlow", (1.0, 0.88, 0.62),
                 emission=(1.0, 0.84, 0.55), emission_strength=1.5),
             seg=14, rings=9)
    # Earth below + stars.
    earth = ball("Earth", (4.8, 4.6, 0.7), 1.55,
                 mat("EarthBlue", (0.22, 0.50, 0.88), roughness=0.5),
                 seg=26, rings=17)
    for dx, dy, dz in ((-0.6, -1.25, 0.5), (0.55, -1.3, -0.25),
                       (0.1, -1.45, 0.75)):
        ball("EarthLand", (4.8 + dx, 4.6 + dy, 0.7 + dz),
             (0.55, 0.22, 0.42),
             mat("EarthGreen", (0.34, 0.68, 0.42), roughness=0.8),
             seg=14, rings=9)
    _anim_spin(earth, axis="Z")
    star_m = mat("Star", (1.0, 0.97, 0.90), emission=(1.0, 0.95, 0.85),
                 emission_strength=1.8)
    for i in range(26):
        ang = i * 2.39996
        rad = 5.2 + (i % 5) * 0.75
        ball("Star", (rad * math.cos(ang), 3.5 + (i % 4),
                      2.2 + (i % 7) * 0.85), 0.07 + (i % 3) * 0.03,
             star_m, seg=8, rings=6)


def _build_pirate_ship():
    water = mat("SeaWater", (0.10, 0.40, 0.62), roughness=0.14, alpha=0.94)
    ground_disc(9.2, water, "GroundSea")
    wood = mat("ShipWood", (0.48, 0.32, 0.20), roughness=0.8)
    wood_d = mat("ShipWoodDark", (0.32, 0.21, 0.14), roughness=0.85)
    sail_m = mat("PirateSail", (0.94, 0.90, 0.80), roughness=0.95)
    box("Hull", (0, 0, 1.05), (6.4, 2.1, 1.7), wood, bevel=0.42, subdiv=1)
    box("HullStripe", (0, 0, 1.72), (6.5, 2.16, 0.30),
        mat("StripeGold", GOLD, metallic=0.7, roughness=0.4), bevel=0.08)
    box("Deck", (0, 0, 1.98), (6.0, 1.85, 0.16), wood_d, bevel=0.04)
    box("SternCastle", (-2.55, 0, 2.75), (1.7, 1.9, 1.5), wood, bevel=0.10)
    box("SternRoof", (-2.55, 0, 3.62), (1.95, 2.1, 0.22), wood_d, bevel=0.05)
    cone("BowSpike", (3.9, 0, 1.9), 0.34, 1.9, wood_d,
         rot=(0, -math.pi / 2.3, 0), seg=12)
    ball("Figurehead", (3.55, 0, 2.35), 0.34,
         mat("FigureGold", GOLD, metallic=0.9, roughness=0.3),
         seg=16, rings=11)
    for x in (-2.2, -1.1, 0, 1.1, 2.2):
        cyl("Porthole", (x, -1.08, 1.25), 0.21, 0.10,
            mat("PortholeDark", CHARCOAL, roughness=0.5),
            rot=(math.pi / 2, 0, 0), seg=14)
        torus("PortholeRing", (x, -1.12, 1.25), 0.23, 0.04,
              mat("RingGold", GOLD, metallic=0.85, roughness=0.35),
              major=18, minor=6)
    # Masts, yards, sails, crow's nest, flag.
    for x, top in ((-1.5, 6.4), (1.15, 7.1)):
        limb("Mast", (x, 0, 1.9), (x, 0, top), 0.11, wood_d)
        for frac, width in ((0.55, 2.9), (0.82, 2.3)):
            z = 1.9 + (top - 1.9) * frac
            limb("Yard", (x, -width / 2, z + 0.75), (x, width / 2, z + 0.75),
                 0.055, wood_d, seg=8)
            box("Sail", (x - 0.16, 0, z), (0.07, width * 0.92, 1.45),
                sail_m, bevel=0.16, subdiv=1)
    cyl("CrowsNest", (1.15, 0, 6.15), 0.42, 0.55, wood,
        r_top=0.52, seg=16)
    flag = box("PirateFlag", (1.75, 0, 7.25), (1.15, 0.05, 0.62),
               mat("FlagBlack", (0.08, 0.08, 0.09), roughness=0.9),
               bevel=0.02)
    ball("Skull", (1.75, -0.06, 7.25), (0.24, 0.06, 0.24), sail_m,
         seg=14, rings=9)
    _anim_pulse(flag, 0.05)
    # Cannons, barrels, treasure, wheel.
    for x in (-0.9, 0.4, 1.7):
        cyl("Cannon", (x, -1.15, 2.25), 0.16, 0.95,
            mat("CannonIron", (0.16, 0.16, 0.18), metallic=0.8,
                roughness=0.4), rot=(math.pi / 2, 0, 0), seg=14)
    for x, y in ((-1.9, -0.65), (-1.25, -0.7), (2.55, 0.6)):
        cyl("Barrel", (x, y, 2.45), 0.34, 0.8, wood, seg=16)
        torus("BarrelBand", (x, y, 2.45), 0.35, 0.035, wood_d,
              major=20, minor=6)
    torus("ShipWheel", (-2.0, 0, 3.15), 0.52, 0.06, wood_d,
          rot=(0, math.pi / 2, 0), major=24, minor=7)
    for i in range(6):
        wave = torus("WaveRing", (-5.5 + i * 2.1, -3.1 + (i % 2) * 0.9,
                                  0.07), 0.6, 0.05,
                     mat("Foam", (0.92, 0.96, 0.98), roughness=0.4),
                     major=24, minor=6)
        _anim_pulse(wave, 0.10)
    _cloud(-4.6, 5.2, 7.8, 1.15, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))


def _build_dragon():
    ground_disc(8.4, mat("DragonGround", (0.30, 0.34, 0.30), roughness=1.0),
                "GroundDragon")
    body_m = mat("DragonGreen", (0.24, 0.58, 0.38), roughness=0.62)
    belly_m = mat("DragonBelly", (0.92, 0.82, 0.58), roughness=0.8)
    wing_m = mat("DragonWing", (0.72, 0.36, 0.30), roughness=0.7, alpha=0.96)
    horn_m = mat("DragonHorn", (0.94, 0.90, 0.80), roughness=0.6)
    ball("DragonBody", (-0.5, 0, 1.75), (1.85, 1.05, 1.05), body_m,
         seg=26, rings=17)
    ball("DragonBelly", (-0.35, -0.72, 1.45), (1.45, 0.55, 0.85), belly_m,
         seg=22, rings=14)
    # Neck + head + snout + horns + eyes + teeth.
    limb("Neck", (1.1, 0, 2.1), (2.45, 0, 3.55), 0.62, body_m, r2=0.48,
         seg=18)
    ball("DragonHead", (2.95, 0, 3.95), (0.95, 0.72, 0.72), body_m,
         seg=24, rings=16)
    box("Snout", (3.85, 0, 3.72), (1.05, 0.85, 0.62), body_m, bevel=0.20,
        subdiv=1)
    for sy in (-0.28, 0.28):
        ball("Nostril", (4.38, sy, 3.88), 0.11,
             mat("NostrilDark", (0.14, 0.16, 0.14), roughness=0.8),
             seg=10, rings=7)
        ball("Eye", (3.25, sy * 2.05, 4.28), 0.20,
             mat("EyeGold", (1.0, 0.78, 0.30), emission=(1.0, 0.70, 0.22),
                 emission_strength=0.9), seg=14, rings=10)
        cone("Horn", (2.45, sy * 1.7, 4.75), 0.20, 1.05, horn_m,
             rot=(0, -0.55, 0), seg=12)
        cone("EarFin", (2.55, sy * 2.6, 4.05), 0.34, 0.75, wing_m,
             rot=(sy * 2.2, 0, 0), seg=10)
    for i in range(5):
        cone("Tooth", (3.55 + i * 0.20, -0.40, 3.38), 0.07, 0.30, horn_m,
             rot=(math.pi, 0, 0), seg=8)
    flame = cone("Flame", (5.05, 0, 3.72), 0.42, 1.7,
                 mat("FlameOrange", (1.0, 0.55, 0.18),
                     emission=(1.0, 0.45, 0.12), emission_strength=2.2),
                 rot=(0, -math.pi / 2, 0), seg=16)
    _anim_pulse(flame, 0.16)
    # Back spikes, wings, legs, tail.
    for i in range(6):
        x = 1.55 - i * 0.72
        cone("BackSpike", (x, 0, 2.95 - abs(i - 2) * 0.16), 0.22, 0.72,
             horn_m, rot=(0, 0.35, 0), seg=10)
    for sy in (-1, 1):
        wing = _triangle_plate("Wing", (-0.75, sy * 2.15, 3.55), 3.6, 2.5,
                               0.08, wing_m, rot=(sy * 0.5, 0, sy * 0.25))
        _anim_bob(wing, 0.14)
        limb("WingArm", (0.35, sy * 0.8, 2.7), (-1.15, sy * 3.15, 4.55),
             0.13, body_m, r2=0.07, seg=10)
    for dx in (-1.25, 0.95):
        for dy in (-0.78, 0.78):
            limb("DragonLeg", (-0.5 + dx, dy, 1.15),
                 (-0.5 + dx, dy * 1.12, 0.18), 0.34, body_m, r2=0.28,
                 seg=14)
            ball("DragonFoot", (-0.35 + dx, dy * 1.12, 0.20),
                 (0.48, 0.36, 0.22), body_m, seg=14, rings=9)
    limb("Tail", (-2.2, 0, 1.7), (-4.15, 0.7, 0.85), 0.55, body_m, r2=0.16,
         seg=16)
    cone("TailSpade", (-4.55, 0.85, 0.95), 0.42, 0.95, wing_m,
         rot=(0, math.pi / 2.4, 0), seg=4)
    # Gold pile + rocks.
    gold = mat("TreasureGold", GOLD, metallic=0.9, roughness=0.3)
    cone("GoldPile", (2.9, -2.5, 0.42), 1.25, 0.85, gold, seg=22)
    for i in range(10):
        ang = i * 2.4
        cyl("Coin", (2.9 + 0.95 * math.cos(ang), -2.5 + 0.95 * math.sin(ang),
                     0.10), 0.17, 0.06, gold, seg=14)
    for x, y, sc in ((-5.4, 2.8, 1.0), (5.2, 2.9, 0.8), (-4.8, -3.0, 0.7)):
        ball("Rock", (x, y, 0.45 * sc), (0.95 * sc, 0.75 * sc, 0.55 * sc),
             mat("RockGrey", (0.52, 0.53, 0.55), roughness=0.95),
             seg=14, rings=9)


def _build_elephant():
    ground_disc(8.2, mat("Savanna", (0.78, 0.68, 0.46), roughness=1.0),
                "GroundSavanna")
    skin = mat("ElephantSkin", (0.58, 0.60, 0.66), roughness=0.85)
    skin_d = mat("ElephantEar", (0.68, 0.62, 0.66), roughness=0.9)
    ivory = mat("TuskIvory", (0.96, 0.93, 0.84), roughness=0.5)
    ball("ElephantBody", (-0.4, 0, 2.35), (2.05, 1.25, 1.30), skin,
         seg=28, rings=18)
    ball("ElephantHead", (1.95, 0, 2.75), (1.05, 0.98, 1.05), skin,
         seg=26, rings=17)
    for sy in (-1, 1):
        ear = ball("Ear", (1.45, sy * 1.05, 2.85), (0.95, 0.20, 1.05),
                   skin_d, seg=22, rings=14)
        _anim_bob(ear, 0.05)
        ball("Eye", (2.62, sy * 0.72, 3.15), 0.14,
             mat("EyeDark", (0.10, 0.10, 0.12), roughness=0.35),
             seg=12, rings=8)
        limb("Tusk", (2.75, sy * 0.48, 2.15), (3.85, sy * 0.62, 1.72),
             0.13, ivory, r2=0.045, seg=12)
    # Trunk in segments, raised tip.
    pts = [(2.85, 0, 2.55), (3.55, 0, 1.95), (3.85, 0, 1.15),
           (3.95, 0, 0.55), (4.25, 0, 0.85)]
    for i in range(len(pts) - 1):
        limb("Trunk", pts[i], pts[i + 1], 0.34 - i * 0.055, skin,
             r2=0.30 - i * 0.055, seg=16)
    for dx in (-1.35, 1.05):
        for dy in (-0.78, 0.78):
            cyl("ElephantLeg", (-0.4 + dx, dy, 0.95), 0.44, 1.9, skin,
                r_top=0.50, seg=18)
            cyl("ToenailBand", (-0.4 + dx, dy, 0.16), 0.47, 0.30, ivory,
                seg=18)
    limb("Tail", (-2.42, 0, 2.9), (-2.95, 0.25, 1.55), 0.11, skin, r2=0.07,
         seg=10)
    ball("TailTuft", (-2.98, 0.27, 1.42), 0.20,
         mat("TuftDark", (0.25, 0.24, 0.26), roughness=0.95),
         seg=12, rings=8)
    # Decorated saddle blanket.
    box("Blanket", (-0.45, 0, 3.62), (2.1, 1.9, 0.18),
        mat("BlanketRed", (0.78, 0.28, 0.30), roughness=0.9), bevel=0.06)
    box("BlanketTrim", (-0.45, 0, 3.74), (2.2, 2.0, 0.07),
        mat("TrimGold", GOLD, metallic=0.7, roughness=0.4), bevel=0.03)
    # Acacia tree, grass tufts, sun.
    trunk_m = mat("AcaciaTrunk", WOOD_DARK, roughness=1.0)
    limb("AcaciaTrunk", (-5.3, 3.1, 0), (-5.05, 3.1, 2.3), 0.20, trunk_m,
         r2=0.13, seg=10)
    for dx in (-1.15, 0, 1.15):
        limb("AcaciaBranch", (-5.05, 3.1, 2.3), (-5.05 + dx, 3.1, 3.15),
             0.09, trunk_m, r2=0.05, seg=8)
    ball("AcaciaTop", (-5.05, 3.1, 3.45), (2.15, 1.35, 0.55),
         mat("AcaciaLeaf", (0.34, 0.58, 0.34), roughness=0.95),
         seg=22, rings=12)
    grass_m = mat("GrassTuft", (0.52, 0.66, 0.34), roughness=1.0)
    for i in range(16):
        ang = i * 2.39996
        rad = 3.6 + (i % 5) * 0.85
        cone("GrassTuft", (rad * math.cos(ang), rad * math.sin(ang), 0.30),
             0.30, 0.62, grass_m, seg=8)
    sun = ball("SavannaSun", (6.4, 5.4, 7.2), 0.9,
               mat("SunGlow", (1.0, 0.80, 0.46), emission=(1.0, 0.76, 0.40),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)


def _build_dog():
    _podium(3.1)
    fur = mat("DogFur", (0.82, 0.62, 0.42), roughness=0.95)
    cream = mat("DogCream", (0.96, 0.90, 0.80), roughness=0.95)
    dark = mat("DogDark", (0.20, 0.16, 0.14), roughness=0.8)
    ball("DogBody", (-0.25, 0, 1.55), (1.35, 0.78, 0.78), fur,
         seg=26, rings=17)
    ball("DogChest", (0.72, -0.42, 1.38), (0.72, 0.48, 0.66), cream,
         seg=20, rings=13)
    ball("DogHead", (1.45, 0, 2.35), (0.78, 0.72, 0.72), fur,
         seg=26, rings=17)
    ball("Muzzle", (2.18, 0, 2.12), (0.52, 0.44, 0.40), cream,
         seg=20, rings=13)
    ball("Nose", (2.66, 0, 2.28), (0.20, 0.24, 0.18), dark,
         seg=14, rings=10)
    tongue = box("Tongue", (2.42, 0, 1.78), (0.55, 0.34, 0.10),
                 mat("TonguePink", (0.94, 0.52, 0.58), roughness=0.65),
                 rot=(0, -0.35, 0), bevel=0.05)
    _anim_bob(tongue, 0.04)
    for sy in (-1, 1):
        ball("Eye", (1.92, sy * 0.46, 2.62), 0.14, dark, seg=14, rings=10)
        ball("EyeShine", (1.98, sy * 0.52, 2.70), 0.05,
             mat("Shine", (1.0, 1.0, 1.0), emission=(1, 1, 1),
                 emission_strength=0.8), seg=8, rings=6)
        ear = ball("FloppyEar", (1.05, sy * 0.78, 2.35),
                   (0.48, 0.20, 0.78),
                   mat("EarBrown", (0.52, 0.36, 0.24), roughness=0.95),
                   seg=18, rings=12)
        _anim_bob(ear, 0.05)
    torus("Collar", (1.02, 0, 2.02), 0.68, 0.11,
          mat("CollarRed", (0.82, 0.26, 0.28), roughness=0.6),
          rot=(0, math.pi / 2.25, 0), major=28, minor=9)
    ball("CollarTag", (1.42, -0.52, 1.55), 0.17,
         mat("TagGold", GOLD, metallic=0.9, roughness=0.3),
         seg=14, rings=10)
    for dx in (-0.95, 0.75):
        for dy in (-0.48, 0.48):
            limb("DogLeg", (-0.25 + dx, dy, 1.05), (-0.25 + dx, dy, 0.38),
                 0.24, fur, r2=0.21, seg=14)
            ball("Paw", (-0.08 + dx, dy, 0.38), (0.38, 0.28, 0.20), cream,
                 seg=14, rings=9)
    tail = limb("Tail", (-1.55, 0, 1.95), (-2.45, 0.35, 2.85), 0.20, fur,
                r2=0.13, seg=14)
    _anim_bob(tail, 0.10)
    ball("TailTip", (-2.5, 0.37, 2.92), 0.22, cream, seg=14, rings=10)
    # Ball + bone toys.
    ball_toy = ball("ToyBall", (2.35, -1.65, 0.72), 0.42,
                    mat("BallRed", (0.84, 0.28, 0.30), roughness=0.5),
                    seg=20, rings=13)
    _anim_bob(ball_toy, 0.16)
    torus("BallStripe", (2.35, -1.65, 0.72), 0.42, 0.055, cream,
          major=26, minor=7)
    limb("Bone", (-2.2, -1.55, 0.48), (-1.15, -1.85, 0.48), 0.13, cream,
         seg=12)
    for bx, by in ((-2.28, -1.48), (-2.28, -1.72), (-1.08, -1.78),
                   (-1.08, -2.02)):
        ball("BoneKnob", (bx, by, 0.48), 0.19, cream, seg=12, rings=8)


def _build_penguin():
    ground_disc(8.4, mat("IceGround", (0.88, 0.93, 0.98), roughness=0.55),
                "GroundIce")
    black = mat("PenguinBlack", (0.13, 0.14, 0.18), roughness=0.72)
    white = mat("PenguinWhite", (0.97, 0.97, 0.96), roughness=0.85)
    orange = mat("BeakOrange", (0.96, 0.58, 0.20), roughness=0.6)
    ball("PenguinBody", (0, 0, 1.85), (1.02, 0.88, 1.55), black,
         seg=28, rings=19)
    ball("PenguinBelly", (0, -0.52, 1.70), (0.78, 0.50, 1.28), white,
         seg=24, rings=16)
    ball("PenguinHead", (0, 0, 3.62), (0.72, 0.66, 0.68), black,
         seg=26, rings=17)
    ball("FacePatch", (0, -0.42, 3.55), (0.52, 0.34, 0.52), white,
         seg=20, rings=13)
    cone("Beak", (0, -0.95, 3.48), 0.24, 0.62, orange,
         rot=(-math.pi / 2, 0, 0), seg=14)
    for sx in (-0.30, 0.30):
        ball("Eye", (sx, -0.62, 3.82), 0.11,
             mat("EyeDark", (0.08, 0.08, 0.10), roughness=0.3),
             seg=12, rings=8)
        ball("Cheek", (sx * 1.75, -0.52, 3.42), (0.20, 0.10, 0.16),
             mat("CheekPink", (0.96, 0.68, 0.68), roughness=0.85),
             seg=12, rings=8)
        flipper = ball("Flipper", (sx * 3.35, 0.05, 2.05),
                       (0.24, 0.52, 0.95), black, seg=18, rings=12)
        flipper.rotation_euler = (0, sx * 0.55, 0)
        _anim_bob(flipper, 0.07)
        ball("Foot", (sx * 1.45, -0.55, 0.16), (0.34, 0.55, 0.16), orange,
             seg=16, rings=10)
    # Scarf + baby penguin.
    torus("Scarf", (0, 0, 3.12), 0.66, 0.19,
          mat("ScarfRed", (0.82, 0.28, 0.32), roughness=0.9),
          major=28, minor=10)
    box("ScarfTail", (0.62, -0.55, 2.55), (0.42, 0.14, 0.95),
        mat("ScarfRed", (0.82, 0.28, 0.32), roughness=0.9),
        rot=(0.15, 0, -0.12), bevel=0.05)
    grey = mat("BabyGrey", (0.62, 0.66, 0.72), roughness=0.95)
    baby = ball("BabyBody", (2.15, -0.85, 0.95), (0.58, 0.52, 0.82), grey,
                seg=22, rings=15)
    _anim_bob(baby, 0.07)
    ball("BabyBelly", (2.15, -1.18, 0.88), (0.42, 0.28, 0.62), white,
         seg=18, rings=12)
    cone("BabyBeak", (2.15, -1.52, 1.52), 0.15, 0.38, orange,
         rot=(-math.pi / 2, 0, 0), seg=12)
    for sx in (-0.20, 0.20):
        ball("BabyEye", (2.15 + sx, -1.36, 1.66), 0.08,
             mat("EyeDark", (0.08, 0.08, 0.10), roughness=0.3),
             seg=10, rings=7)
    # Icebergs, snowballs, aurora ribbons.
    ice = mat("Iceberg", (0.78, 0.89, 0.97), roughness=0.4)
    for x, y, sc in ((-5.2, 3.2, 1.3), (5.4, 2.9, 1.0), (-4.4, -2.6, 0.7),
                     (4.7, -2.9, 0.8)):
        cone("Iceberg", (x, y, 0.95 * sc), 1.35 * sc, 2.1 * sc, ice, seg=7)
    for i in range(7):
        ball("Snowball", (-3.4 + i * 1.05, -3.15 + (i % 2) * 0.55,
                          0.30 + (i % 3) * 0.10), 0.30 + (i % 3) * 0.08,
             white, seg=16, rings=11)
    for i, col in enumerate([(0.35, 0.95, 0.62), (0.40, 0.75, 1.0),
                             (0.72, 0.48, 1.0)]):
        ribbon = box("Aurora", (-1.5 + i * 1.6, 5.6, 6.6 - i * 0.55),
                     (6.8, 0.10, 0.75),
                     mat("AuroraGlow", col, emission=col,
                         emission_strength=1.1, alpha=0.75),
                     rot=(0, 0, 0.16 - i * 0.12), bevel=0.25)
        _anim_pulse(ribbon, 0.04)


def _build_food_truck():
    ground_disc(8.6, mat("StreetGround", (0.42, 0.43, 0.47), roughness=0.95),
                "GroundStreet")
    body_m = mat("TruckCream", (0.96, 0.92, 0.84), roughness=0.5)
    accent = mat("TruckTeal", (0.16, 0.62, 0.62), roughness=0.5)
    orange = mat("TruckOrange", (0.96, 0.56, 0.24), roughness=0.55)
    box("TruckBody", (-0.7, 0, 2.05), (5.6, 2.5, 2.7), body_m, bevel=0.14)
    box("TruckStripe", (-0.7, -1.27, 1.35), (5.65, 0.06, 0.55), accent)
    box("Cab", (3.15, 0, 1.55), (1.9, 2.3, 1.9), accent, bevel=0.18)
    box("Windshield", (3.95, 0, 2.05), (0.35, 1.95, 0.95),
        mat("CabGlass", (0.45, 0.68, 0.86), roughness=0.12, alpha=0.8),
        rot=(0, -0.28, 0), bevel=0.05)
    box("Bumper", (4.18, 0, 0.72), (0.35, 2.35, 0.45),
        mat("BumperMetal", (0.70, 0.72, 0.75), metallic=0.8, roughness=0.35),
        bevel=0.06)
    for sy in (-0.78, 0.78):
        ball("Headlight", (4.32, sy, 1.25), 0.20,
             mat("HeadlightGlow", (1.0, 0.90, 0.66),
                 emission=(1.0, 0.86, 0.55), emission_strength=1.4),
             seg=14, rings=10)
    # Serving hatch, awning, counter, menu, food.
    box("HatchDark", (-0.9, -1.28, 2.55), (3.6, 0.08, 1.35),
        mat("HatchDark", (0.16, 0.15, 0.16), roughness=0.8))
    box("Awning", (-0.9, -1.95, 3.45), (4.1, 1.55, 0.10), orange,
        rot=(-0.42, 0, 0), bevel=0.04)
    for i in range(6):
        box("AwningStripe", (-2.65 + i * 0.70, -1.97, 3.47),
            (0.34, 1.56, 0.11), body_m, rot=(-0.42, 0, 0))
    box("Counter", (-0.9, -1.75, 1.82), (3.9, 0.85, 0.14), accent,
        bevel=0.04)
    for i in range(4):
        x = -2.35 + i * 0.95
        cyl("BurgerBun", (x, -1.78, 2.02), 0.30, 0.16,
            mat("Bun", (0.90, 0.68, 0.42), roughness=0.85), seg=18)
        cyl("BurgerPatty", (x, -1.78, 2.15), 0.32, 0.12,
            mat("Patty", (0.42, 0.27, 0.18), roughness=0.9), seg=18)
        ball("BurgerTop", (x, -1.78, 2.30), (0.31, 0.31, 0.20),
             mat("Bun", (0.90, 0.68, 0.42), roughness=0.85),
             seg=18, rings=11)
    box("MenuBoard", (1.85, -1.30, 2.55), (1.15, 0.08, 1.45),
        mat("MenuDark", (0.14, 0.15, 0.17), roughness=0.7), bevel=0.03)
    for i in range(4):
        box("MenuLine", (1.85, -1.36, 3.0 - i * 0.32),
            (0.85 - (i % 2) * 0.25, 0.04, 0.09),
            mat("MenuChalk", (0.96, 0.94, 0.88), roughness=1.0))
    _text3d("FOOD", (-0.9, -1.34, 3.62), 0.62,
            mat("SignOrange", (0.96, 0.56, 0.24), roughness=0.5))
    # Wheels, string lights, stools, umbrella table.
    for x in (-2.6, 2.9):
        for sy in (-1.28, 1.28):
            cyl("TruckWheel", (x, sy, 0.68), 0.68, 0.36,
                mat("Tire", (0.10, 0.10, 0.11), roughness=0.95),
                rot=(math.pi / 2, 0, 0), seg=24)
            cyl("WheelHub", (x, sy + (0.20 if sy < 0 else -0.20), 0.68),
                0.30, 0.07, mat("HubCream", (0.94, 0.90, 0.82),
                                roughness=0.5),
                rot=(math.pi / 2, 0, 0), seg=18)
    bulb_cols = [(1.0, 0.78, 0.42), (1.0, 0.52, 0.48), (0.55, 0.90, 0.95)]
    for i in range(9):
        x = -3.1 + i * 0.72
        z = 4.05 - abs(i - 4) * 0.07
        ball("StringBulb", (x, -2.35, z), 0.13,
             mat("BulbGlow", bulb_cols[i % 3], emission=bulb_cols[i % 3],
                 emission_strength=1.6), seg=12, rings=8)
    for x in (-2.2, -0.9, 0.4):
        cyl("StoolSeat", (x, -3.15, 0.92), 0.42, 0.12, orange, seg=20)
        cyl("StoolLeg", (x, -3.15, 0.45), 0.07, 0.9,
            mat("StoolMetal", CHARCOAL, metallic=0.6, roughness=0.4),
            seg=10)


def _build_greenhouse():
    ground_disc(8.8, mat("GardenGround", (0.38, 0.58, 0.34), roughness=1.0),
                "GroundGarden")
    glass = mat("GreenhouseGlass", (0.72, 0.90, 0.94), roughness=0.08,
                alpha=0.32)
    frame = mat("FrameWhite", (0.93, 0.93, 0.90), metallic=0.4, roughness=0.4)
    box("GlassHouse", (0, 0.7, 1.95), (6.4, 4.6, 3.9), glass)
    prism("GlassRoof", (0, 0.7, 4.65), 6.6, 4.9, 1.6, glass)
    for x in (-3.2, -1.6, 0, 1.6, 3.2):
        box("FramePost", (x, -1.62, 1.95), (0.13, 0.13, 3.95), frame)
        box("FramePostBack", (x, 3.02, 1.95), (0.13, 0.13, 3.95), frame)
    for z in (0.15, 1.95, 3.9):
        box("FrameBeam", (0, -1.62, z), (6.55, 0.13, 0.13), frame)
    box("Door", (0, -1.66, 1.35), (1.25, 0.09, 2.6),
        mat("DoorGlass", (0.62, 0.86, 0.90), roughness=0.1, alpha=0.55),
        bevel=0.03)
    ball("DoorKnob", (0.48, -1.76, 1.35), 0.09,
         mat("KnobGold", GOLD, metallic=0.9, roughness=0.3),
         seg=12, rings=8)
    # Plant benches with pots and flowers inside.
    bench_m = mat("BenchWood", WOOD, roughness=0.8)
    leaf_cols = [(0.30, 0.62, 0.34), (0.38, 0.70, 0.38), (0.24, 0.52, 0.30)]
    flower_cols = [(0.94, 0.48, 0.56), (0.97, 0.78, 0.32),
                   (0.72, 0.52, 0.94), (0.96, 0.60, 0.36)]
    for side in (-1.95, 1.95):
        box("PlantBench", (side, 0.75, 0.85), (2.5, 3.6, 0.16), bench_m,
            bevel=0.03)
        for i in range(6):
            x = side - 0.75 + (i % 2) * 1.5
            y = -0.55 + (i // 2) * 1.25
            cyl("Pot", (x, y, 1.18), 0.34, 0.52,
                mat("Terracotta", TERRACOTTA, roughness=0.9),
                r_top=0.42, seg=16)
            ball("PlantTop", (x, y, 1.78), (0.48, 0.48, 0.44),
                 mat("PlantLeaf", leaf_cols[i % 3], roughness=0.95),
                 seg=16, rings=11)
            for j in range(3):
                ang = j * 2.1 + i
                ball("Flower", (x + 0.36 * math.cos(ang),
                                y + 0.36 * math.sin(ang), 2.05), 0.13,
                     mat("FlowerPetal", flower_cols[(i + j) % 4],
                         roughness=0.75), seg=12, rings=8)
    # Path, fountain, trees, butterflies.
    box("GardenPath", (0, -3.6, 0.05), (1.7, 3.6, 0.10),
        mat("PathStone", (0.80, 0.76, 0.68), roughness=0.9), bevel=0.03)
    for i in range(4):
        cyl("SteppingStone", (0, -2.5 - i * 0.85, 0.13), 0.52, 0.09,
            mat("StoneGrey", (0.72, 0.72, 0.70), roughness=0.9), seg=18)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.34, 0.58, 0.34), roughness=0.95)
    tree(-5.6, 2.9, 1.3, trunk, leaf, name="GardenTree")
    tree(5.7, 2.6, 1.15, trunk, leaf, pine=True, name="GardenPine")
    for i, col in enumerate(flower_cols):
        bx = -2.6 + i * 1.7
        for sy in (-1, 1):
            wing = ball("ButterflyWing", (bx + sy * 0.20, -2.9, 2.3 + i * 0.22),
                        (0.24, 0.07, 0.17),
                        mat("Butterfly", col, roughness=0.7),
                        seg=12, rings=8)
            _anim_bob(wing, 0.09)
    sun = ball("GardenSun", (6.6, 5.4, 7.4), 0.82,
               mat("SunGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.78, 0.42),
                   emission_strength=1.9), seg=22, rings=14)
    _anim_pulse(sun, 0.04)


def _build_telescope():
    _podium(3.4)
    tube_m = mat("ScopeWhite", (0.94, 0.94, 0.92), metallic=0.35,
                 roughness=0.32)
    dark = mat("ScopeDark", (0.14, 0.15, 0.19), metallic=0.6, roughness=0.4)
    gold = mat("ScopeGold", GOLD, metallic=0.9, roughness=0.3)
    # Main tube aimed up, finder scope, eyepiece, lens glow.
    limb("ScopeTube", (-1.55, 0, 2.15), (1.75, 0, 4.35), 0.52, tube_m,
         r2=0.58, seg=26)
    limb("ScopeBand", (0.95, 0, 3.82), (1.30, 0, 4.06), 0.62, gold,
         r2=0.62, seg=26)
    limb("ScopeBand2", (-0.85, 0, 2.62), (-0.52, 0, 2.84), 0.57, dark,
         r2=0.57, seg=26)
    ball("Lens", (1.82, 0, 4.40), (0.30, 0.50, 0.50),
         mat("LensBlue", (0.35, 0.68, 0.96), roughness=0.08, alpha=0.85,
             emission=(0.25, 0.55, 0.95), emission_strength=0.7),
         seg=22, rings=14)
    limb("Finder", (-0.55, 0.62, 3.25), (1.15, 0.62, 4.38), 0.16, dark,
         r2=0.18, seg=16)
    limb("Eyepiece", (-1.55, 0, 2.15), (-2.25, 0, 1.72), 0.20, dark,
         r2=0.26, seg=16)
    # Mount + tripod legs + knobs.
    ball("MountJoint", (-0.15, 0, 2.72), 0.55, dark, seg=20, rings=13)
    cyl("MountPost", (-0.15, 0, 1.95), 0.24, 1.15, dark, seg=16)
    for i in range(3):
        ang = i * 2.094 + 0.5
        limb("TripodLeg", (-0.15, 0, 1.75),
             (-0.15 + 1.85 * math.cos(ang), 1.85 * math.sin(ang), 0.38),
             0.11, dark, r2=0.08, seg=12)
        ball("TripodFoot", (-0.15 + 1.9 * math.cos(ang),
                            1.9 * math.sin(ang), 0.36), 0.17, gold,
             seg=12, rings=8)
    for sy in (-0.72, 0.72):
        cyl("Knob", (-0.15, sy, 2.72), 0.20, 0.22, gold,
            rot=(math.pi / 2, 0, 0), seg=16)
    # Moon, stars, planet ring, star chart table.
    moon = ball("Moon", (3.6, 3.4, 5.6), 0.95,
                mat("MoonGlow", (0.94, 0.93, 0.86),
                    emission=(0.92, 0.90, 0.80), emission_strength=0.9),
                seg=26, rings=17)
    _anim_pulse(moon, 0.03)
    for dx, dz, r in ((-0.35, 0.3, 0.20), (0.3, -0.25, 0.15),
                      (0.05, 0.55, 0.12)):
        ball("Crater", (3.6 + dx, 2.52, 5.6 + dz), (r, 0.08, r),
             mat("CraterGrey", (0.78, 0.77, 0.72), roughness=0.9),
             seg=12, rings=8)
    planet = ball("Planet", (-3.9, 3.2, 4.7), 0.62,
                  mat("PlanetPurple", (0.62, 0.48, 0.92), roughness=0.55),
                  seg=22, rings=14)
    torus("PlanetRing", (-3.9, 3.2, 4.7), 1.05, 0.09, gold,
          rot=(math.radians(68), 0, 0.35), major=36, minor=7)
    _anim_spin(planet, axis="Z")
    star_m = mat("Star", (1.0, 0.97, 0.90), emission=(1.0, 0.95, 0.85),
                 emission_strength=1.7)
    for i in range(24):
        ang = i * 2.39996
        rad = 4.4 + (i % 4) * 0.8
        ball("Star", (rad * math.cos(ang), 3.0 + (i % 3),
                      2.6 + (i % 6) * 0.8), 0.06 + (i % 3) * 0.025,
             star_m, seg=8, rings=6)
    box("ChartTable", (2.55, -1.85, 0.95), (1.7, 1.15, 0.12),
        mat("TableWood", WOOD, roughness=0.75), bevel=0.03)
    box("StarChart", (2.55, -1.85, 1.05), (1.45, 0.95, 0.04),
        mat("ChartPaper", (0.94, 0.91, 0.82), roughness=0.9),
        rot=(0, 0, 0.18))
    for dx, dy in ((-0.4, -0.2), (0.1, 0.25), (0.45, -0.3)):
        ball("ChartStar", (2.55 + dx, -1.85 + dy, 1.10), 0.07, gold,
             seg=8, rings=6)


def _build_drum_set():
    _podium(3.8)
    shell = mat("DrumShell", (0.72, 0.24, 0.28), metallic=0.35, roughness=0.35)
    head_m = mat("DrumHead", (0.96, 0.94, 0.88), roughness=0.85)
    chrome = mat("DrumChrome", (0.86, 0.88, 0.91), metallic=1.0,
                 roughness=0.2)
    brass = mat("CymbalBrass", (0.88, 0.70, 0.34), metallic=0.95,
                roughness=0.28)
    # Bass drum facing camera.
    cyl("BassDrum", (0, 0.55, 1.45), 1.18, 1.05, shell,
        rot=(math.pi / 2, 0, 0), seg=32)
    cyl("BassHead", (0, 0.0, 1.45), 1.10, 0.07, head_m,
        rot=(math.pi / 2, 0, 0), seg=32)
    torus("BassRing", (0, -0.05, 1.45), 1.13, 0.06, chrome, major=40, minor=8)
    ball("BassLogo", (0, -0.10, 1.55), (0.42, 0.06, 0.42),
         mat("LogoGold", GOLD, metallic=0.85, roughness=0.32),
         seg=20, rings=13)
    # Rack toms, floor tom, snare.
    for x, z, r in ((-0.78, 2.85, 0.58), (0.78, 2.85, 0.64)):
        tom = cyl("RackTom", (x, 0.35, z), r, 0.72, shell,
                  rot=(math.radians(68), 0, 0), seg=26)
        cyl("TomHead", (x, 0.02, z + 0.30), r * 0.94, 0.06, head_m,
            rot=(math.radians(68), 0, 0), seg=26)
    cyl("FloorTom", (2.15, -0.35, 1.55), 0.72, 1.25, shell, seg=28)
    cyl("FloorTomHead", (2.15, -0.35, 2.20), 0.68, 0.07, head_m, seg=28)
    for ang in (0.4, 2.5, 4.6):
        limb("TomLeg", (2.15 + 0.68 * math.cos(ang),
                        -0.35 + 0.68 * math.sin(ang), 1.9),
             (2.15 + 0.82 * math.cos(ang), -0.35 + 0.82 * math.sin(ang),
              0.35), 0.045, chrome, seg=8)
    cyl("Snare", (-2.05, -0.55, 1.85), 0.68, 0.42, chrome, seg=28)
    cyl("SnareHead", (-2.05, -0.55, 2.09), 0.64, 0.06, head_m, seg=28)
    limb("SnareStand", (-2.05, -0.55, 1.62), (-2.05, -0.55, 0.40), 0.06,
         chrome, seg=10)
    # Cymbals on stands: hi-hat, crash, ride.
    for x, y, z, r, tilt in ((-2.85, 0.55, 2.95, 0.78, 0.10),
                             (-1.85, 1.15, 3.95, 0.92, 0.28),
                             (2.65, 0.85, 3.55, 1.05, -0.22)):
        limb("CymbalStand", (x, y, 0.40), (x, y, z - 0.12), 0.05, chrome,
             seg=10)
        cym = cyl("Cymbal", (x, y, z), r, 0.07, brass,
                  rot=(tilt, 0, tilt * 0.6), r_top=r * 0.35, seg=32)
        _anim_pulse(cym, 0.03)
        ball("CymbalBell", (x, y, z + 0.10), 0.20, brass, seg=16, rings=10)
    cyl("HiHatBottom", (-2.85, 0.55, 2.80), 0.78, 0.06, brass,
        r_top=0.30, seg=32)
    # Stool + sticks + pedal.
    cyl("DrumStool", (0, 2.15, 1.55), 0.62, 0.22,
        mat("StoolBlack", (0.12, 0.12, 0.14), roughness=0.7), seg=24)
    limb("StoolPost", (0, 2.15, 1.42), (0, 2.15, 0.40), 0.07, chrome, seg=10)
    for sx, ang in ((-1, 0.5), (1, -0.4)):
        limb("DrumStick", (sx * 1.55, -1.35, 2.55),
             (sx * 0.55, -0.75, 2.25), 0.045,
             mat("StickWood", (0.84, 0.68, 0.48), roughness=0.8),
             r2=0.07, seg=10)
    box("Pedal", (0, -1.05, 0.45), (0.55, 0.95, 0.10), chrome,
        rot=(-0.25, 0, 0), bevel=0.03)


# ======================================================= v20 new scenes
def _build_cairo_tower():
    stone = mat("TowerStone", (0.84, 0.76, 0.62), roughness=0.9)
    stone2 = mat("TowerStone2", (0.74, 0.65, 0.52), roughness=0.9)
    gold = mat("TowerGold", GOLD, metallic=0.85, roughness=0.32)
    glass = mat("TowerGlass", (0.45, 0.72, 0.92), roughness=0.1, alpha=0.55)
    ground_disc(8.6, mat("TowerGround", (0.42, 0.56, 0.36), roughness=1.0),
                "GroundTower")
    cyl("TowerBase", (0, 0, 0.45), 2.5, 0.9, stone2, r_top=2.1, seg=28)
    # Lattice shaft: stacked tapered rings + diagonal struts.
    for i in range(7):
        z = 1.4 + i * 1.05
        r = 1.55 - i * 0.10
        cyl("TowerRing", (0, 0, z), r, 0.30, stone, seg=22)
        for j in range(8):
            a = j * math.pi / 4 + i * 0.2
            limb("TowerStrut",
                 (r * math.cos(a), r * math.sin(a), z - 0.45),
                 ((r - 0.08) * math.cos(a + 0.45),
                  (r - 0.08) * math.sin(a + 0.45), z + 0.55),
                 0.075, stone2, seg=7)
    cyl("TowerDeck", (0, 0, 9.15), 1.65, 0.75, glass, r_top=1.45, seg=26)
    cyl("TowerDeckTrim", (0, 0, 8.72), 1.72, 0.16, gold, seg=26)
    cone("TowerRoof", (0, 0, 10.15), 1.35, 1.3, stone, seg=26)
    ball("TowerBeacon", (0, 0, 11.0), 0.24,
         mat("BeaconGlow", (1.0, 0.72, 0.35), emission=(1.0, 0.66, 0.28),
             emission_strength=2.0), seg=16, rings=10)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    for x, y, sc in ((-4.6, -2.2, 1.0), (4.7, -2.0, 0.9), (-4.2, 2.8, 0.85),
                     (4.4, 2.9, 1.05)):
        _palm(x, y, sc, trunk, leaf, name="TowerPalm")
    box("NileStrip", (0, -6.4, 0.05), (15.0, 2.6, 0.1),
        mat("NileWater", (0.14, 0.44, 0.68), roughness=0.12, alpha=0.94))
    _cloud(-5.5, 4.5, 9.8, 1.1, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))
    _cloud(5.8, 5.0, 10.6, 0.9, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))


def _build_alexandria_library():
    stone = mat("LibraryStone", (0.86, 0.82, 0.74), roughness=0.85)
    glass = mat("LibraryGlass", (0.42, 0.70, 0.92), roughness=0.08,
                alpha=0.5)
    gold = mat("LibraryGold", GOLD, metallic=0.85, roughness=0.32)
    ground_disc(9.4, mat("LibraryGround", (0.78, 0.74, 0.66), roughness=1.0),
                "GroundLibrary")
    # Slanted disc roof over a glass reading hall.
    cyl("LibraryHall", (0, 0.6, 1.55), 4.6, 3.1, glass, seg=36)
    cyl("LibraryBase", (0, 0.6, 0.28), 5.0, 0.56, stone, seg=36)
    roof = cyl("LibraryRoof", (0, 0.6, 3.75), 5.1, 0.55, stone,
               r_top=4.7, seg=36)
    roof.rotation_euler = (0.10, 0, 0)
    ring = torus("LibraryRing", (0, 0.6, 4.15), 3.4, 0.10, gold,
                 major=44, minor=8)
    ring.rotation_euler = (0.10, 0, 0)
    for i in range(12):
        a = i * math.pi / 6
        limb("LibraryColumn",
             (4.75 * math.cos(a), 0.6 + 4.75 * math.sin(a), 0.5),
             (4.55 * math.cos(a), 0.6 + 4.55 * math.sin(a), 3.45),
             0.13, stone, seg=9)
    # Book stacks glowing inside + plaza books sculpture.
    cols = [(0.82, 0.30, 0.30), (0.26, 0.52, 0.86), (0.34, 0.70, 0.42),
            (0.94, 0.70, 0.28), (0.62, 0.44, 0.88)]
    for i, col in enumerate(cols):
        box("BookStack", (-2.6 + i * 1.3, -0.4, 1.15), (0.85, 0.6, 2.3),
            mat("BookSpine", col, roughness=0.8), bevel=0.05)
    for i, col in enumerate(cols):
        b = box("PlazaBook", (-4.4 + i * 0.55, -4.6, 0.75 + i * 0.12),
                (0.45, 1.5, 1.5 + i * 0.22),
                mat("PlazaBook", col, roughness=0.75), bevel=0.04)
        b.rotation_euler = (0, 0, -0.10 + i * 0.05)
    box("SeaStrip", (0, -7.2, 0.05), (16.0, 2.4, 0.1),
        mat("SeaWater", (0.12, 0.46, 0.72), roughness=0.12, alpha=0.94))
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(6.2, -3.4, 1.0, trunk, leaf, name="LibraryPalm")
    _palm(-6.4, -3.0, 0.9, trunk, leaf, name="LibraryPalm2")


def _build_cairo_citadel():
    stone = mat("CitadelStone", (0.82, 0.70, 0.52), roughness=0.95)
    stone2 = mat("CitadelStone2", (0.72, 0.60, 0.44), roughness=0.95)
    dome_m = mat("CitadelDome", (0.42, 0.62, 0.60), metallic=0.35,
                 roughness=0.45)
    gold = mat("CitadelGold", GOLD, metallic=0.9, roughness=0.3)
    ground_disc(9.6, mat("CitadelGround", (0.86, 0.74, 0.54), roughness=1.0),
                "GroundCitadel")
    cyl("CitadelHill", (0, 1.0, 0.8), 6.8, 1.6, stone2, r_top=5.6, seg=30)
    # Fortress walls with crenellations + corner towers.
    box("CitadelWallF", (0, -3.4, 2.6), (10.6, 0.9, 2.2), stone, bevel=0.06)
    box("CitadelWallB", (0, 4.6, 2.6), (10.6, 0.9, 2.2), stone, bevel=0.06)
    for sx in (-5.1, 5.1):
        box("CitadelWallS", (sx, 0.6, 2.6), (0.9, 8.6, 2.2), stone,
            bevel=0.06)
    for i in range(13):
        box("Crenel", (-4.8 + i * 0.8, -3.4, 3.95), (0.42, 0.7, 0.5), stone2)
    for sx, sy in ((-5.1, -3.4), (5.1, -3.4), (-5.1, 4.6), (5.1, 4.6)):
        cyl("CitadelTower", (sx, sy, 3.3), 1.05, 3.8, stone, seg=18)
        cone("CitadelTowerRoof", (sx, sy, 5.75), 1.2, 1.1, dome_m, seg=18)
    box("CitadelGate", (0, -3.9, 2.3), (1.9, 0.35, 2.6),
        mat("GateDark", (0.20, 0.15, 0.11), roughness=0.9), bevel=0.05)
    # Mosque: prayer hall, big dome, twin minarets.
    box("MosqueHall", (0, 1.6, 3.0), (5.4, 4.2, 2.8), stone, bevel=0.08)
    ball("MosqueDome", (0, 1.6, 4.9), (2.15, 2.15, 1.75), dome_m,
         seg=28, rings=16)
    cyl("DomeDrum", (0, 1.6, 4.45), 2.25, 0.5, stone2, seg=28)
    ball("DomeFinial", (0, 1.6, 6.95), 0.22, gold, seg=14, rings=9)
    for sx in (-3.6, 3.6):
        cyl("Minaret", (sx, 1.6, 4.9), 0.42, 6.6, stone, r_top=0.30, seg=16)
        cyl("MinaretBalcony", (sx, 1.6, 7.15), 0.62, 0.32, stone2, seg=16)
        cone("MinaretCap", (sx, 1.6, 8.45), 0.55, 1.9, dome_m, seg=16)
        ball("MinaretFinial", (sx, 1.6, 9.55), 0.15, gold, seg=12, rings=8)
    for sx in (-1.7, 0, 1.7):
        ball("SideDome", (sx, -0.2, 4.15), (0.85, 0.85, 0.68), dome_m,
             seg=20, rings=12)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(-7.4, -4.4, 1.0, trunk, leaf, name="CitadelPalm")
    _palm(7.5, -4.2, 0.9, trunk, leaf, name="CitadelPalm2")


def _build_khan_market():
    stone = mat("KhanStone", (0.84, 0.72, 0.54), roughness=0.95)
    wood = mat("KhanWood", WOOD, roughness=0.8)
    ground_disc(8.8, mat("KhanGround", (0.80, 0.68, 0.50), roughness=1.0),
                "GroundKhan")
    # Arched gateway.
    for sx in (-2.6, 2.6):
        box("KhanTower", (sx, 2.8, 2.6), (2.2, 1.6, 5.2), stone, bevel=0.08)
        ball("KhanTowerDome", (sx, 2.8, 5.55), (1.05, 0.85, 0.8),
             mat("KhanDome", (0.45, 0.64, 0.60), metallic=0.3,
                 roughness=0.5), seg=20, rings=12)
    box("KhanArchTop", (0, 2.8, 4.9), (7.6, 1.6, 1.5), stone, bevel=0.08)
    box("KhanArchTrim", (0, 1.95, 4.15), (3.4, 0.14, 0.35),
        mat("KhanGold", GOLD, metallic=0.85, roughness=0.32))
    # Market stalls with striped awnings + goods.
    awn_cols = [(0.82, 0.30, 0.30), (0.20, 0.55, 0.62), (0.94, 0.68, 0.26),
                (0.52, 0.36, 0.78)]
    for i in range(4):
        x = -4.8 + i * 3.2
        y = -1.6 if i % 2 == 0 else -3.4
        box("StallCounter", (x, y, 0.85), (2.5, 1.3, 1.7), wood, bevel=0.05)
        awn = box("StallAwning", (x, y - 0.15, 2.55), (2.9, 1.9, 0.12),
                  mat("Awning", awn_cols[i], roughness=0.9), bevel=0.03)
        awn.rotation_euler = (0.32, 0, 0)
        for sx in (-1.25, 1.25):
            limb("StallPost", (x + sx, y - 0.75, 0), (x + sx, y - 0.75, 2.5),
                 0.06, wood, seg=8)
        for j in range(5):
            ball("StallGoods", (x - 0.9 + j * 0.45, y - 0.25, 1.95),
                 0.20, mat("Goods", awn_cols[(i + j) % 4], roughness=0.6),
                 seg=12, rings=8)
        cyl("Lantern", (x, y - 0.95, 2.05), 0.16, 0.42,
            mat("LanternGlow", (1.0, 0.82, 0.48), metallic=0.6,
                roughness=0.35, emission=(1.0, 0.76, 0.40),
                emission_strength=1.4), r_top=0.10, seg=10)
    # Hanging lantern strings across the lane.
    for i in range(9):
        x = -5.6 + i * 1.4
        z = 4.35 - 0.35 * math.sin(i * math.pi / 8)
        ball("StringLantern", (x, 0.6, z), 0.17,
             mat("LanternGlow", (1.0, 0.82, 0.48), emission=(1.0, 0.76, 0.40),
                 emission_strength=1.5), seg=12, rings=8)


def _build_nile_bridge():
    stone = mat("BridgeStone", (0.84, 0.78, 0.68), roughness=0.9)
    bronze = mat("BridgeBronze", (0.45, 0.38, 0.26), metallic=0.8,
                 roughness=0.42)
    ground_disc(10.0, mat("BridgeWater", (0.13, 0.44, 0.68), roughness=0.12,
                          alpha=0.94), "GroundBridge")
    box("BridgeDeck", (0, 0, 1.55), (15.0, 3.4, 0.55), stone, bevel=0.06)
    box("BridgeRoad", (0, 0, 1.86), (15.0, 2.2, 0.08),
        mat("BridgeAsphalt", (0.16, 0.16, 0.18), roughness=0.95))
    for i in range(9):
        box("RoadDash", (-6.4 + i * 1.6, 0, 1.92), (0.8, 0.14, 0.03),
            mat("RoadPaint", (0.96, 0.94, 0.88), roughness=0.7))
    for sx in (-4.6, 0, 4.6):
        box("BridgePier", (sx, 0, 0.65), (1.5, 2.8, 1.3), stone, bevel=0.08)
        cyl("PierArch", (sx, 0, 1.05), 0.85, 3.0,
            mat("ArchShade", (0.30, 0.42, 0.55), roughness=0.8),
            rot=(math.pi / 2, 0, 0), seg=18)
    for sy in (-1.55, 1.55):
        box("BridgeRail", (0, sy, 2.55), (15.0, 0.16, 0.16), bronze)
        for i in range(16):
            cyl("RailPost", (-7.0 + i * 0.93, sy, 2.2), 0.055, 0.75,
                bronze, seg=8)
    # Four lion statues on pedestals.
    for sx, sy in ((-6.4, -2.2), (6.4, -2.2), (-6.4, 2.2), (6.4, 2.2)):
        box("LionPedestal", (sx, sy, 1.15), (1.5, 1.1, 2.3), stone,
            bevel=0.06)
        ball("LionBody", (sx, sy, 2.85), (0.78, 0.42, 0.48), bronze,
             seg=18, rings=11)
        ball("LionHead", (sx + (0.85 if sx > 0 else -0.85), sy, 3.25),
             0.42, bronze, seg=18, rings=11)
        ball("LionMane", (sx + (0.62 if sx > 0 else -0.62), sy, 3.22),
             (0.42, 0.52, 0.52), bronze, seg=16, rings=10)
        for lx in (-0.5, 0.5):
            cyl("LionLeg", (sx + lx, sy, 2.45), 0.13, 0.55, bronze, seg=10)
    for x in (-4.5, 4.5):
        limb("LampPost", (x, -1.55, 1.85), (x, -1.55, 4.1), 0.07, bronze,
             seg=9)
        ball("LampGlobe", (x, -1.55, 4.35), 0.30,
             mat("LampGlow", (1.0, 0.90, 0.68), emission=(1.0, 0.86, 0.58),
                 emission_strength=1.6), seg=16, rings=10)
    for i in range(6):
        wave = torus("WaveRing", (-6.0 + i * 2.4, -3.6 + (i % 2) * 7.2, 0.07),
                     0.6, 0.05, mat("Foam", (0.92, 0.96, 0.98),
                                    roughness=0.4), major=24, minor=6)
        _anim_pulse(wave, 0.08)


def _build_opera_house():
    stone = mat("OperaStone", (0.88, 0.84, 0.76), roughness=0.85)
    glass = mat("OperaGlass", (0.48, 0.72, 0.92), roughness=0.08, alpha=0.5)
    gold = mat("OperaGold", GOLD, metallic=0.88, roughness=0.3)
    ground_disc(9.2, mat("OperaGround", (0.72, 0.68, 0.60), roughness=1.0),
                "GroundOpera")
    box("OperaSteps", (0, -3.6, 0.35), (9.0, 2.2, 0.7), stone, bevel=0.05)
    box("OperaHall", (0, 1.2, 2.2), (8.6, 5.2, 4.4), stone, bevel=0.1)
    box("OperaGlassFront", (0, -1.45, 2.3), (7.4, 0.14, 3.6), glass)
    for i in range(8):
        cyl("OperaColumn", (-3.85 + i * 1.1, -1.85, 2.3), 0.17, 4.0, stone,
            seg=14)
    prism("OperaRoof", (0, 1.2, 5.15), 9.4, 6.0, 1.6,
          mat("OperaRoof", (0.38, 0.52, 0.58), metallic=0.35, roughness=0.5))
    box("OperaTrim", (0, -1.55, 4.55), (8.8, 0.16, 0.35), gold)
    _text3d("OPERA", (0, -1.75, 5.35), 0.72, gold)
    # Musical notes sculpture + fountain.
    for x, z, sc in ((-5.6, 2.2, 1.0), (5.7, 2.7, 1.25)):
        limb("NoteStem", (x, -3.2, 0.4), (x, -3.2, z + 1.3 * sc), 0.09,
             gold, seg=9)
        ball("NoteHead", (x - 0.28 * sc, -3.2, z), (0.42 * sc, 0.16 * sc,
                                                    0.32 * sc), gold,
             seg=16, rings=10)
        flag = box("NoteFlag", (x + 0.32 * sc, -3.2, z + 1.45 * sc),
                   (0.65 * sc, 0.08, 0.45 * sc), gold, bevel=0.04)
        flag.rotation_euler = (0, 0, -0.45)
    cyl("FountainBasin", (0, -5.6, 0.45), 1.9, 0.9, stone, seg=28)
    cyl("FountainWater", (0, -5.6, 0.92), 1.65, 0.10,
        mat("FountainWater", (0.30, 0.66, 0.92), roughness=0.1, alpha=0.85),
        seg=28)
    jet = cone("FountainJet", (0, -5.6, 1.85), 0.42, 1.9,
               mat("JetFoam", (0.90, 0.96, 1.0), roughness=0.35, alpha=0.8),
               seg=16)
    _anim_pulse(jet, 0.07)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    _palm(-6.8, 1.5, 1.0, trunk, leaf, name="OperaPalm")
    _palm(6.8, 1.5, 0.95, trunk, leaf, name="OperaPalm2")


def _build_dining_room():
    _room_shell((0.90, 0.86, 0.78), (0.58, 0.44, 0.31))
    wood = mat("DiningWood", WOOD, roughness=0.65)
    wood_d = mat("DiningWoodDark", WOOD_DARK, roughness=0.7)
    cream = mat("DiningCream", (0.97, 0.94, 0.88), roughness=0.85)
    gold = mat("DiningGold", GOLD, metallic=0.85, roughness=0.32)
    box("Rug", (0, -0.2, 0.03), (5.2, 3.8, 0.05),
        mat("RugRed", (0.62, 0.30, 0.28), roughness=1.0), bevel=0.02)
    box("DiningTable", (0, -0.2, 1.05), (3.9, 1.9, 0.16), wood, bevel=0.04)
    for sx, sy in ((-1.75, -0.95), (1.75, -0.95), (-1.75, 0.55),
                   (1.75, 0.55)):
        cyl("TableLeg", (sx, sy, 0.5), 0.09, 1.0, wood_d, seg=10)
    box("TableRunner", (0, -0.2, 1.15), (3.9, 0.55, 0.03),
        mat("RunnerGold", GOLD, roughness=0.9))
    for i in range(3):
        for sy in (-1.55, 1.15):
            x = -1.35 + i * 1.35
            box("ChairSeat", (x, sy, 0.72), (0.78, 0.72, 0.12), wood,
                bevel=0.04)
            box("ChairBack", (x, sy + (0.36 if sy > 0 else -0.36), 1.35),
                (0.78, 0.10, 1.15), wood_d, bevel=0.04)
            cyl("Plate", (x, -0.2 + (0.55 if sy > 0 else -0.55), 1.18),
                0.30, 0.05, cream, seg=20)
            cyl("GlassCup", (x + 0.42, -0.2 + (0.55 if sy > 0 else -0.55),
                             1.32), 0.09, 0.26,
                mat("CupGlass", (0.78, 0.90, 0.96), roughness=0.08,
                    alpha=0.4), seg=12)
    cyl("Vase", (0, -0.2, 1.42), 0.20, 0.55,
        mat("VaseTeal", (0.20, 0.58, 0.60), roughness=0.35), r_top=0.13,
        seg=16)
    for i, col in enumerate(((0.92, 0.42, 0.50), (0.96, 0.72, 0.30),
                             (0.94, 0.58, 0.78))):
        ball("Flower", (-0.28 + i * 0.28, -0.2, 1.95), 0.19,
             mat("Flower", col, roughness=0.8), seg=14, rings=9)
    # Chandelier + sideboard + wall art.
    limb("ChandelierRod", (0, -0.2, 3.4), (0, -0.2, 2.75), 0.035, gold,
         seg=8)
    torus("ChandelierRing", (0, -0.2, 2.62), 0.85, 0.06, gold, major=36,
          minor=8)
    for i in range(6):
        a = i * math.pi / 3
        ball("ChandelierBulb", (0.85 * math.cos(a), -0.2 + 0.85 * math.sin(a),
                                2.82), 0.13,
             mat("BulbWarm", (1.0, 0.88, 0.62), emission=(1.0, 0.84, 0.55),
                 emission_strength=1.7), seg=12, rings=8)
    box("Sideboard", (-2.2, 2.75, 0.85), (3.4, 0.75, 1.7), wood_d, bevel=0.05)
    box("WallArt", (1.9, 3.02, 2.25), (2.3, 0.08, 1.5),
        mat("ArtCanvas", (0.45, 0.62, 0.72), roughness=0.85), bevel=0.03)
    ball("ArtSun", (1.45, 2.96, 2.55), (0.34, 0.05, 0.34),
         mat("ArtGold", GOLD, roughness=0.7), seg=18, rings=10)


def _build_music_room():
    _room_shell((0.84, 0.82, 0.88), (0.50, 0.40, 0.30))
    dark = mat("MusicDark", (0.12, 0.12, 0.15), roughness=0.45)
    gold = mat("MusicGold", GOLD, metallic=0.85, roughness=0.32)
    cream = mat("MusicCream", (0.96, 0.94, 0.90), roughness=0.8)
    box("Rug", (0, -0.3, 0.03), (5.4, 3.6, 0.05),
        mat("RugPurple", (0.42, 0.34, 0.62), roughness=1.0), bevel=0.02)
    # Grand piano silhouette.
    box("PianoBody", (-1.2, 0.7, 1.15), (3.6, 1.9, 0.42), dark, bevel=0.16,
        subdiv=1)
    lid = box("PianoLid", (-1.2, 1.35, 1.95), (3.5, 1.7, 0.10), dark,
              bevel=0.05)
    lid.rotation_euler = (-0.55, 0, 0)
    box("PianoKeys", (-1.2, -0.42, 1.12), (2.9, 0.42, 0.10), cream)
    for i in range(14):
        box("PianoBlackKey", (-2.45 + i * 0.19, -0.50, 1.20),
            (0.09, 0.26, 0.05), dark)
    for sx, sy in ((-2.7, 0.1), (0.3, 0.1), (-1.2, 1.45)):
        cyl("PianoLeg", (sx, sy, 0.48), 0.09, 0.95, dark, seg=10)
    box("PianoBench", (-1.2, -1.25, 0.72), (1.7, 0.55, 0.16),
        mat("BenchVelvet", (0.52, 0.16, 0.28), roughness=0.95), bevel=0.05)
    # Guitar on stand, drum, speakers, vinyl shelf.
    ball("GuitarBody", (2.55, 1.9, 1.05), (0.62, 0.20, 0.78),
         mat("GuitarWood", (0.72, 0.46, 0.26), roughness=0.6),
         seg=20, rings=13)
    ball("GuitarWaist", (2.55, 1.9, 1.72), (0.46, 0.19, 0.48),
         mat("GuitarWood", (0.72, 0.46, 0.26), roughness=0.6),
         seg=18, rings=11)
    cyl("GuitarHole", (2.55, 1.68, 1.62), 0.20, 0.06, dark,
        rot=(math.pi / 2, 0, 0), seg=18)
    limb("GuitarNeck", (2.55, 1.9, 2.05), (2.55, 1.9, 3.05), 0.09,
         mat("NeckWood", WOOD_DARK, roughness=0.7), seg=9)
    cyl("Drum", (2.7, -0.9, 0.75), 0.72, 0.95,
        mat("DrumRed", (0.80, 0.24, 0.28), roughness=0.5), seg=24)
    cyl("DrumSkin", (2.7, -0.9, 1.25), 0.68, 0.06, cream, seg=24)
    for x in (-3.15, 3.25):
        box("Speaker", (x, 2.55, 1.35), (0.85, 0.65, 2.3), dark, bevel=0.06)
        cyl("SpeakerCone", (x, 2.20, 1.75), 0.30, 0.08, gold,
            rot=(math.pi / 2, 0, 0), seg=20)
        cyl("SpeakerTweeter", (x, 2.20, 2.35), 0.15, 0.08, cream,
            rot=(math.pi / 2, 0, 0), seg=16)
    box("VinylShelf", (1.35, 2.85, 0.75), (2.2, 0.45, 1.5),
        mat("ShelfWood", WOOD, roughness=0.7), bevel=0.04)
    for i, col in enumerate(((0.86, 0.32, 0.32), (0.30, 0.56, 0.88),
                             (0.96, 0.72, 0.30), (0.42, 0.74, 0.48),
                             (0.72, 0.48, 0.90))):
        box("Vinyl", (0.65 + i * 0.36, 2.60, 0.85), (0.30, 0.06, 1.15),
            mat("VinylCover", col, roughness=0.8), bevel=0.02)
    _text3d("MUSIC", (0.2, 2.95, 2.85), 0.62, gold)


def _build_art_studio():
    _room_shell((0.93, 0.91, 0.86), (0.66, 0.54, 0.40))
    wood = mat("EaselWood", WOOD, roughness=0.75)
    cream = mat("CanvasCream", (0.98, 0.96, 0.92), roughness=0.9)
    # Easel with a painted canvas (sun + hills + sea bands).
    for sx in (-0.95, 0.95):
        limb("EaselLeg", (sx - 0.4, 0.9, 0), (sx - 0.4, 0.55, 3.0), 0.07,
             wood, seg=9)
    limb("EaselBack", (-0.4, 1.55, 0), (-0.4, 0.62, 2.9), 0.07, wood, seg=9)
    box("EaselTray", (-0.4, 0.62, 0.95), (2.3, 0.22, 0.12), wood)
    canvas = box("Canvas", (-0.4, 0.58, 2.05), (2.15, 0.10, 1.85), cream,
                 bevel=0.03)
    canvas.rotation_euler = (-0.08, 0, 0)
    ball("CanvasSun", (-1.0, 0.50, 2.62), (0.34, 0.04, 0.34),
         mat("PaintSun", (0.97, 0.72, 0.26), roughness=0.85), seg=18,
         rings=10)
    ball("CanvasHill", (-0.95, 0.50, 1.55), (0.85, 0.04, 0.48),
         mat("PaintHill", (0.36, 0.62, 0.40), roughness=0.9), seg=18,
         rings=10)
    ball("CanvasHill2", (0.25, 0.50, 1.45), (0.80, 0.04, 0.42),
         mat("PaintHill2", (0.26, 0.52, 0.36), roughness=0.9), seg=18,
         rings=10)
    box("CanvasSea", (-0.4, 0.50, 1.22), (2.0, 0.04, 0.28),
        mat("PaintSea", (0.24, 0.54, 0.86), roughness=0.85))
    # Paint table with jars, palette, brushes.
    box("PaintTable", (2.35, 0.4, 0.95), (1.9, 1.2, 0.14), wood, bevel=0.03)
    for sx, sy in ((1.6, 0.0), (3.1, 0.0), (1.6, 0.85), (3.1, 0.85)):
        cyl("TableLeg", (sx, sy, 0.45), 0.06, 0.9, wood, seg=9)
    cols = [(0.86, 0.28, 0.30), (0.97, 0.76, 0.28), (0.28, 0.56, 0.90),
            (0.36, 0.72, 0.42), (0.94, 0.54, 0.74), (0.62, 0.44, 0.90)]
    for i, col in enumerate(cols):
        cyl("PaintJar", (1.75 + (i % 3) * 0.55, 0.15 + (i // 3) * 0.55,
                         1.22), 0.19, 0.38,
            mat("PaintJar", col, roughness=0.55), seg=16)
    ball("Palette", (2.45, -0.75, 1.06), (0.55, 0.42, 0.05),
         mat("PaletteWood", (0.82, 0.66, 0.46), roughness=0.8), seg=20,
         rings=12)
    for i, col in enumerate(cols):
        a = i * math.pi / 3
        ball("PaletteBlob", (2.45 + 0.34 * math.cos(a),
                             -0.75 + 0.26 * math.sin(a), 1.13), 0.10,
             mat("PaintBlob", col, roughness=0.5), seg=12, rings=8)
    for i in range(4):
        limb("Brush", (1.65 + i * 0.16, -1.15, 1.04),
             (1.95 + i * 0.16, -0.55, 1.04), 0.035, wood, r2=0.05, seg=7)
    # Finished paintings leaning on the wall + stool + plant.
    for i, col in enumerate(((0.45, 0.65, 0.85), (0.92, 0.60, 0.55),
                             (0.55, 0.78, 0.55))):
        p = box("LeaningArt", (-2.9 + i * 0.28, 2.55 - i * 0.12, 1.05),
                (1.35, 0.09, 1.9), mat("LeaningCanvas", col, roughness=0.9),
                bevel=0.03)
        p.rotation_euler = (-0.16, 0, 0)
    cyl("Stool", (-0.5, -1.35, 0.78), 0.48, 0.14, wood, seg=20)
    cyl("StoolPost", (-0.5, -1.35, 0.38), 0.07, 0.72, wood, seg=10)
    cyl("PlantPot", (3.15, 2.45, 0.42), 0.42, 0.84,
        mat("PotClay", (0.72, 0.42, 0.32), roughness=0.9), r_top=0.50, seg=18)
    ball("PlantTop", (3.15, 2.45, 1.55), (0.62, 0.62, 0.72),
         mat("PlantLeaf", (0.32, 0.60, 0.38), roughness=0.95), seg=18,
         rings=11)


def _build_gym_room():
    _room_shell((0.86, 0.88, 0.90), (0.30, 0.32, 0.36))
    dark = mat("GymDark", (0.13, 0.14, 0.17), roughness=0.55)
    metal = mat("GymMetal", (0.66, 0.68, 0.72), metallic=0.9, roughness=0.3)
    accent = mat("GymAccent", (0.92, 0.52, 0.24), roughness=0.6)
    box("GymMat", (0, -0.6, 0.03), (6.2, 4.0, 0.05),
        mat("MatTeal", (0.20, 0.55, 0.58), roughness=1.0), bevel=0.02)
    # Treadmill.
    box("TreadmillBase", (-2.1, 0.9, 0.42), (1.35, 3.1, 0.35), dark,
        bevel=0.08)
    box("TreadmillBelt", (-2.1, 0.75, 0.62), (1.05, 2.7, 0.06),
        mat("BeltGrey", (0.24, 0.24, 0.27), roughness=0.95))
    for sx in (-2.72, -1.48):
        limb("TreadmillPost", (sx, -0.45, 0.55), (sx, -0.75, 2.05), 0.07,
             metal, seg=9)
    box("TreadmillScreen", (-2.1, -0.82, 2.25), (1.45, 0.14, 0.75), dark,
        bevel=0.05)
    box("ScreenGlow", (-2.1, -0.90, 2.25), (1.25, 0.04, 0.58),
        mat("ScreenGlow", (0.35, 0.80, 0.95), emission=(0.25, 0.72, 0.95),
            emission_strength=1.2))
    # Weight bench + barbell.
    box("Bench", (1.15, 0.9, 0.85), (0.75, 2.5, 0.18), accent, bevel=0.05)
    for sy in (0.05, 1.75):
        box("BenchLeg", (1.15, sy, 0.4), (0.7, 0.16, 0.8), dark)
    limb("BarbellBar", (0.15, 1.95, 1.85), (2.15, 1.95, 1.85), 0.045, metal,
         seg=9)
    for sx in (0.32, 1.98):
        for k in range(3):
            cyl("WeightPlate", (sx + (0.14 if sx < 1 else -0.14) * k, 1.95,
                                1.85), 0.52 - k * 0.09, 0.11, dark,
                rot=(0, math.pi / 2, 0), seg=24)
    for sx in (0.35, 1.95):
        limb("RackPost", (sx, 1.95, 0.1), (sx, 1.95, 1.85), 0.07, metal,
             seg=9)
    # Dumbbell rack + kettlebell + exercise ball + mirror.
    box("DumbbellRack", (2.95, 2.55, 0.75), (1.9, 0.55, 0.14), dark)
    box("DumbbellRackLow", (2.95, 2.55, 0.32), (1.9, 0.55, 0.14), dark)
    for i in range(4):
        x = 2.35 + i * 0.42
        limb("DumbbellBar", (x - 0.14, 2.55, 0.98), (x + 0.14, 2.55, 0.98),
             0.035, metal, seg=8)
        for sx in (-0.17, 0.17):
            cyl("DumbbellHead", (x + sx, 2.55, 0.98), 0.15, 0.09, dark,
                rot=(0, math.pi / 2, 0), seg=14)
    ball("Kettlebell", (2.75, -1.15, 0.42), 0.40, accent, seg=20, rings=13)
    torus("KettleHandle", (2.75, -1.15, 0.92), 0.30, 0.06, dark,
          rot=(0, 0, 0), arc=180, major=20, minor=8)
    ball("ExerciseBall", (-2.65, -1.55, 0.78), 0.78,
         mat("BallPurple", (0.58, 0.40, 0.88), roughness=0.55), seg=24,
         rings=15)
    box("Mirror", (-0.6, 3.04, 2.05), (4.6, 0.07, 2.1),
        mat("MirrorGlass", (0.82, 0.90, 0.96), metallic=0.85,
            roughness=0.08))
    _text3d("GYM", (2.7, 3.0, 2.85), 0.62, accent)


def _build_maze_level():
    wall = mat("MazeWall", (0.42, 0.52, 0.68), roughness=0.8)
    wall2 = mat("MazeWall2", (0.52, 0.62, 0.78), roughness=0.8)
    ground_disc(8.8, mat("MazeGround", (0.34, 0.58, 0.38), roughness=1.0),
                "GroundMaze")
    box("MazeFloor", (0, 0, 0.08), (11.6, 11.6, 0.16),
        mat("MazeFloor", (0.88, 0.84, 0.72), roughness=0.95))
    # Labyrinth walls (grid segments with gaps).
    segs = [(-5.2, 5.2, 11.2, 0.5), (-5.2, -5.2, 11.2, 0.5),
            (-5.55, 0, 0.5, 10.9), (5.55, 0, 0.5, 10.9),
            (-2.6, 3.4, 5.6, 0.45), (2.9, 3.4, 4.6, 0.45),
            (-3.9, 1.5, 0.45, 4.2), (0.4, 1.6, 6.4, 0.45),
            (3.9, 0.2, 0.45, 4.6), (-1.8, -0.4, 4.4, 0.45),
            (-3.9, -2.6, 0.45, 3.6), (1.2, -2.2, 6.2, 0.45),
            (2.6, -3.9, 0.45, 3.4), (-2.4, -4.0, 5.0, 0.45)]
    for i, (x, y, w, d) in enumerate(segs):
        box("MazeWall", (x, y, 0.95), (w, d, 1.6),
            wall if i % 2 == 0 else wall2, bevel=0.05)
        box("MazeTrim", (x, y, 1.82), (w, d, 0.14),
            mat("MazeGold", GOLD, metallic=0.7, roughness=0.4))
    # Hero, coins, key, goal flag, trees outside.
    ball("HeroHead", (-4.4, -4.3, 1.05), 0.34,
         mat("HeroSkin", (0.88, 0.66, 0.50), roughness=0.8), seg=18, rings=11)
    cyl("HeroBody", (-4.4, -4.3, 0.55), 0.34, 0.75,
        mat("HeroBlue", (0.24, 0.48, 0.88), roughness=0.8), r_top=0.26, seg=16)
    cone("HeroHat", (-4.4, -4.3, 1.52), 0.38, 0.45,
         mat("HeroRed", (0.84, 0.28, 0.30), roughness=0.8), seg=16)
    for x, y in ((-1.2, 4.4), (4.6, 2.4), (-4.7, 0.4), (0.6, -1.3),
                 (-1.4, -3.1), (4.7, -4.5)):
        coin = cyl("Coin", (x, y, 0.75), 0.34, 0.09,
                   mat("CoinGold", GOLD, metallic=0.95, roughness=0.25),
                   rot=(math.pi / 2, 0, 0), seg=20)
        _anim_spin(coin, axis="Y")
    torus("KeyRing", (4.6, 4.45, 0.85), 0.30, 0.07,
          mat("KeyGold", GOLD, metallic=0.95, roughness=0.25), major=22,
          minor=8)
    limb("KeyStem", (4.6, 4.45, 0.55), (4.6, 4.45, 0.12), 0.06,
         mat("KeyGold", GOLD, metallic=0.95, roughness=0.25), seg=8)
    limb("GoalPole", (0.2, 0.55, 0.15), (0.2, 0.55, 3.0), 0.06,
         mat("PoleWood", WOOD_DARK, roughness=0.8), seg=9)
    flag = box("GoalFlag", (0.85, 0.55, 2.68), (1.25, 0.06, 0.62),
               mat("FlagGreen", (0.30, 0.76, 0.42), roughness=0.85),
               bevel=0.02)
    _anim_pulse(flag, 0.05)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.32, 0.58, 0.36), roughness=0.95)
    for x, y in ((-7.2, 3.5), (7.3, 3.2), (-7.0, -3.8), (7.1, -4.0)):
        tree(x, y, 1.15, trunk, leaf, name="MazeTree")


def _build_tower_defense():
    stone = mat("DefenseStone", (0.72, 0.68, 0.62), roughness=0.95)
    ground_disc(9.4, mat("DefenseGround", (0.40, 0.62, 0.38), roughness=1.0),
                "GroundDefense")
    # Winding path.
    for i in range(11):
        x = -7.5 + i * 1.5
        y = 2.6 * math.sin(i * 0.85)
        box("PathTile", (x, y, 0.07), (1.65, 1.7, 0.14),
            mat("PathSand", (0.88, 0.76, 0.54), roughness=1.0), bevel=0.04)
    # Castle keep at the end of the path.
    box("Keep", (6.9, 0.4, 1.9), (2.9, 2.9, 3.8), stone, bevel=0.09)
    ball("KeepDome", (6.9, 0.4, 4.35), (1.55, 1.55, 1.15),
         mat("KeepRoof", (0.72, 0.34, 0.30), roughness=0.7), seg=24, rings=14)
    box("KeepGate", (5.4, 0.4, 1.05), (0.18, 1.15, 2.1),
        mat("GateDark", (0.20, 0.15, 0.11), roughness=0.9))
    flag = box("KeepFlag", (7.45, 0.4, 5.85), (1.05, 0.06, 0.55),
               mat("FlagBlue", (0.26, 0.50, 0.90), roughness=0.85), bevel=0.02)
    limb("KeepPole", (6.9, 0.4, 5.2), (6.9, 0.4, 6.2), 0.05,
         mat("PoleWood", WOOD_DARK, roughness=0.8), seg=8)
    _anim_pulse(flag, 0.05)
    # Defense towers with crystal tops.
    for x, y, col in ((-4.6, 3.6, (0.35, 0.80, 1.0)),
                      (-0.8, -3.4, (1.0, 0.52, 0.30)),
                      (2.8, 3.9, (0.62, 0.44, 0.95)),
                      (4.9, -3.2, (0.42, 0.90, 0.55))):
        cyl("DefenseTower", (x, y, 1.55), 0.95, 3.1, stone, r_top=0.78,
            seg=18)
        cyl("TowerCrown", (x, y, 3.25), 1.05, 0.35, stone, seg=18)
        crystal = cone("TowerCrystal", (x, y, 4.15), 0.52, 1.5,
                       mat("Crystal", col, roughness=0.2, emission=col,
                           emission_strength=1.5, alpha=0.9), seg=6)
        _anim_bob(crystal, 0.14)
        _anim_spin(crystal)
    # Enemy blobs marching on the path + trees/rocks.
    for i, (x, y) in enumerate(((-6.8, 1.9), (-5.2, 2.9), (-3.4, 1.2))):
        ball("Enemy", (x, y, 0.72), (0.55, 0.55, 0.62),
             mat("EnemyPurple", (0.55, 0.36, 0.82), roughness=0.8),
             seg=18, rings=11)
        for sx in (-0.2, 0.2):
            ball("EnemyEye", (x + sx, y - 0.48, 0.92), 0.11,
                 mat("EyeWhite", (0.98, 0.98, 0.98), roughness=0.4),
                 seg=12, rings=8)
        cone("EnemyHorn", (x, y, 1.55), 0.18, 0.5,
             mat("HornCream", (0.95, 0.90, 0.80), roughness=0.7), seg=10)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.30, 0.58, 0.36), roughness=0.95)
    for x, y in ((-7.6, -3.6), (-2.2, 5.2), (1.8, -5.4), (7.8, 4.6)):
        tree(x, y, 1.05, trunk, leaf, pine=(x < 0), name="DefenseTree")


def _build_kart_race():
    ground_disc(9.6, mat("KartGround", (0.42, 0.64, 0.40), roughness=1.0),
                "GroundKart")
    asphalt = mat("KartAsphalt", (0.20, 0.20, 0.23), roughness=0.95)
    # Oval track ring + infield.
    torus("KartTrack", (0, 0, 0.10), 5.6, 1.55, asphalt, major=56, minor=4)
    cyl("KartInfield", (0, 0, 0.10), 4.15, 0.2,
        mat("InfieldGrass", (0.46, 0.70, 0.44), roughness=1.0), seg=36)
    for i in range(24):
        a = i * math.pi / 12
        col = (0.92, 0.30, 0.30) if i % 2 == 0 else (0.96, 0.95, 0.93)
        box("TrackCurb", (7.05 * math.cos(a), 7.05 * math.sin(a), 0.16),
            (0.95, 0.42, 0.20), mat("Curb", col, roughness=0.8),
            rot=(0, 0, a + math.pi / 2), bevel=0.03)
    # Start gantry with checkered banner.
    for sy in (-2.0, 2.0):
        limb("GantryPost", (5.6, sy, 0), (5.6, sy, 3.4), 0.11,
             mat("GantryMetal", (0.66, 0.68, 0.72), metallic=0.85,
                 roughness=0.35), seg=10)
    box("GantryBeam", (5.6, 0, 3.45), (0.35, 4.6, 0.5),
        mat("GantryDark", (0.14, 0.14, 0.17), roughness=0.6), bevel=0.04)
    for i in range(8):
        for j in range(2):
            col = (0.08, 0.08, 0.09) if (i + j) % 2 == 0 else (0.97, 0.97,
                                                                0.97)
            box("Checker", (5.38, -1.75 + i * 0.5, 3.45 + (j - 0.5) * 0.26),
                (0.06, 0.48, 0.24), mat("Checker", col, roughness=0.8))
    # Three karts with drivers.
    for (x, y, ang, col) in ((5.6, -0.9, 0.0, (0.86, 0.28, 0.30)),
                             (4.9, 1.15, 0.35, (0.26, 0.52, 0.90)),
                             (-5.6, 0.8, math.pi, (0.97, 0.76, 0.28))):
        paint = mat("KartPaint", col, metallic=0.3, roughness=0.4)
        body = box("KartBody", (x, y, 0.48), (1.65, 0.95, 0.42), paint,
                   rot=(0, 0, ang), bevel=0.12)
        seat = box("KartSeat", (x - 0.45 * math.cos(ang),
                                y - 0.45 * math.sin(ang), 0.92),
                   (0.55, 0.75, 0.75), mat("KartSeat", (0.14, 0.14, 0.17),
                                           roughness=0.8),
                   rot=(0, 0, ang), bevel=0.08)
        for dx, dy in ((-0.62, -0.58), (0.62, -0.58), (-0.62, 0.58),
                       (0.62, 0.58)):
            wx = x + dx * math.cos(ang) - dy * math.sin(ang)
            wy = y + dx * math.sin(ang) + dy * math.cos(ang)
            cyl("KartWheel", (wx, wy, 0.32), 0.32, 0.24,
                mat("KartTyre", (0.08, 0.08, 0.09), roughness=0.95),
                rot=(math.pi / 2, 0, ang), seg=18)
        ball("DriverHelmet", (x - 0.35 * math.cos(ang),
                              y - 0.35 * math.sin(ang), 1.55), 0.34, paint,
             seg=18, rings=11)
        torus("KartSteering", (x + 0.25 * math.cos(ang),
                               y + 0.25 * math.sin(ang), 1.05), 0.30, 0.05,
              mat("SteeringDark", (0.12, 0.12, 0.14), roughness=0.6),
              rot=(0, 1.1, ang), major=20, minor=7)
    # Cones, tires, podium in infield.
    for i in range(6):
        a = i * math.pi / 3 + 0.4
        cone("TrafficCone", (4.35 * math.cos(a), 4.35 * math.sin(a), 0.42),
             0.30, 0.85, mat("ConeOrange", (0.95, 0.52, 0.20), roughness=0.7),
             seg=14)
    for i, h in enumerate((0.55, 0.95, 0.75)):
        box("PodiumStep", (-0.95 + i * 0.95, 0, h / 2), (0.9, 0.9, h),
            mat("PodiumGold", GOLD, metallic=0.75, roughness=0.38),
            bevel=0.04)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("Leaf", (0.32, 0.58, 0.36), roughness=0.95)
    tree(-2.6, 2.4, 1.0, trunk, leaf, name="KartTree")
    tree(2.7, -2.5, 0.9, trunk, leaf, pine=True, name="KartPine")


def _build_island_game():
    water = mat("IslandWater", (0.12, 0.48, 0.74), roughness=0.12, alpha=0.94)
    ground_disc(10.0, water, "GroundIslandGame")
    sand = mat("IslandSand", (0.92, 0.80, 0.56), roughness=1.0)
    grass = mat("IslandGrass", (0.38, 0.66, 0.40), roughness=1.0)
    ball("IslandBase", (0, 0, -0.85), (6.4, 5.2, 1.9), sand, seg=32, rings=16)
    ball("IslandTop", (0, 0.4, -0.15), (5.2, 4.1, 1.55), grass, seg=32,
         rings=16)
    # Volcano peak with lava + smoke.
    cone("IslandVolcano", (-2.4, 2.2, 2.2), 2.1, 3.6,
         mat("VolcanoRock", (0.42, 0.38, 0.36), roughness=0.95), seg=22)
    cyl("LavaPool", (-2.4, 2.2, 3.95), 0.72, 0.22,
        mat("LavaGlow", (1.0, 0.48, 0.18), emission=(1.0, 0.42, 0.12),
            emission_strength=2.0), seg=20)
    for i in range(3):
        puff = ball("SmokePuff", (-2.4 + i * 0.35, 2.2, 4.7 + i * 0.75),
                    0.55 + i * 0.22,
                    mat("Smoke", (0.92, 0.92, 0.94), roughness=1.0, alpha=0.85),
                    seg=16, rings=10)
        _anim_bob(puff, 0.18)
    # Treasure X, chest, palms, hut, boat, coins path.
    for ang in (0.7, -0.7):
        box("TreasureX", (2.9, -1.7, 1.02), (1.15, 0.22, 0.08),
            mat("XRed", (0.86, 0.26, 0.28), roughness=0.8), rot=(0, 0, ang))
    box("Chest", (2.9, -0.45, 1.25), (1.25, 0.85, 0.75),
        mat("ChestWood", WOOD, roughness=0.75), bevel=0.06)
    box("ChestLid", (2.9, -0.45, 1.72), (1.3, 0.9, 0.28),
        mat("ChestWoodDark", WOOD_DARK, roughness=0.8), bevel=0.10)
    box("ChestLock", (2.9, -0.92, 1.5), (0.28, 0.08, 0.36),
        mat("LockGold", GOLD, metallic=0.92, roughness=0.28))
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.60, 0.36), roughness=0.9)
    for x, y, sc in ((-4.3, -1.6, 1.05), (4.4, 1.8, 0.95), (0.6, 3.4, 0.85),
                     (-1.2, -3.3, 0.9)):
        _palm(x, y, sc, trunk, leaf, name="IslandPalm")
    box("Hut", (1.6, 2.6, 1.35), (1.9, 1.6, 1.5),
        mat("HutWood", WOOD, roughness=0.85), bevel=0.05)
    prism("HutRoof", (1.6, 2.6, 2.45), 2.4, 2.1, 0.95,
          mat("HutThatch", (0.84, 0.68, 0.40), roughness=1.0))
    box("BoatHull", (-4.9, -4.6, 0.35), (2.6, 1.05, 0.65),
        mat("BoatWood", WOOD, roughness=0.8), rot=(0, 0, 0.6), bevel=0.18)
    limb("BoatMast", (-4.9, -4.6, 0.6), (-4.9, -4.6, 2.9), 0.06,
         mat("MastWood", WOOD_DARK, roughness=0.8), seg=8)
    _triangle_plate("BoatSail", (-4.55, -4.6, 1.95), 1.7, 1.9, 0.05,
                    mat("SailWhite", (0.97, 0.95, 0.90), roughness=0.9),
                    rot=(0, 0, 0.5))
    for i in range(5):
        coin = cyl("PathCoin", (-2.8 + i * 1.25, -2.9 + i * 0.35, 1.05),
                   0.30, 0.08,
                   mat("CoinGold", GOLD, metallic=0.95, roughness=0.25),
                   rot=(math.pi / 2, 0, 0), seg=18)
        _anim_spin(coin, axis="Y")


def _build_espresso_machine():
    _podium(2.7)
    steel = mat("EspressoSteel", (0.78, 0.80, 0.84), metallic=0.95,
                roughness=0.24)
    dark = mat("EspressoDark", (0.12, 0.12, 0.14), roughness=0.5)
    copper = mat("EspressoCopper", (0.82, 0.48, 0.32), metallic=0.95,
                 roughness=0.3)
    box("MachineBody", (0, 0.25, 2.15), (2.9, 1.9, 2.5), steel, bevel=0.16,
        subdiv=1)
    box("MachineTop", (0, 0.25, 3.52), (3.0, 2.0, 0.24), dark, bevel=0.06)
    box("MachineFace", (0, -0.72, 2.55), (2.5, 0.10, 1.5), dark, bevel=0.05)
    cyl("BoilerGauge", (-0.85, -0.80, 2.95), 0.34, 0.09, copper,
        rot=(math.pi / 2, 0, 0), seg=22)
    cyl("GaugeFace", (-0.85, -0.86, 2.95), 0.27, 0.05,
        mat("GaugeCream", (0.97, 0.94, 0.86), roughness=0.6),
        rot=(math.pi / 2, 0, 0), seg=22)
    for i, col in enumerate(((0.86, 0.30, 0.30), (0.36, 0.76, 0.44),
                             (0.97, 0.78, 0.30))):
        ball("MachineButton", (0.25 + i * 0.52, -0.80, 3.02), 0.13,
             mat("ButtonGlow", col, emission=col, emission_strength=1.1),
             seg=14, rings=9)
    # Group head, portafilter, twin spouts, cup with crema.
    cyl("GroupHead", (0, -0.85, 1.95), 0.52, 0.42, copper, seg=24)
    limb("Portafilter", (0.35, -0.95, 1.78), (1.75, -1.55, 1.62), 0.13,
         dark, r2=0.16, seg=12)
    for sx in (-0.20, 0.20):
        stream = cyl("CoffeeStream", (sx, -0.95, 1.30), 0.045, 0.75,
                     mat("Coffee", (0.32, 0.18, 0.10), roughness=0.35), seg=10)
        _anim_pulse(stream, 0.05)
    cyl("Cup", (0, -0.95, 0.78), 0.52, 0.62,
        mat("CupWhite", (0.97, 0.95, 0.92), roughness=0.3), r_top=0.60,
        seg=26)
    cyl("Crema", (0, -0.95, 1.10), 0.52, 0.05,
        mat("Crema", (0.72, 0.46, 0.26), roughness=0.55), seg=26)
    torus("CupHandle", (0.68, -0.95, 0.82), 0.30, 0.07,
          mat("CupWhite", (0.97, 0.95, 0.92), roughness=0.3),
          rot=(0, math.pi / 2, 0), major=22, minor=8)
    box("DripTray", (0, -0.95, 0.42), (2.5, 1.35, 0.16), dark, bevel=0.04)
    for i in range(5):
        box("TraySlot", (-0.9 + i * 0.45, -0.95, 0.52), (0.20, 1.1, 0.04),
            steel)
    # Steam wand + milk pitcher + beans.
    limb("SteamWand", (-1.45, -0.5, 2.2), (-2.05, -1.25, 1.15), 0.06, steel,
         seg=10)
    cyl("MilkPitcher", (-2.05, -1.35, 0.72), 0.42, 0.85, steel, r_top=0.36,
        seg=22)
    ball("MilkFoam", (-2.05, -1.35, 1.18), (0.34, 0.34, 0.16),
         mat("FoamWhite", (0.99, 0.98, 0.96), roughness=0.9), seg=18,
         rings=10)
    for i in range(7):
        a = i * 2.4
        ball("CoffeeBean", (1.75 + 0.35 * math.cos(a), -1.55 + 0.3 *
                            math.sin(a), 0.48), (0.17, 0.12, 0.10),
             mat("BeanBrown", (0.36, 0.22, 0.14), roughness=0.65),
             seg=12, rings=8)


def _build_gaming_console():
    _podium(2.8)
    dark = mat("ConsoleDark", (0.10, 0.10, 0.13), roughness=0.42)
    white = mat("ConsoleWhite", (0.95, 0.95, 0.96), roughness=0.38)
    glow = mat("ConsoleGlow", (0.30, 0.80, 1.0), emission=(0.20, 0.72, 1.0),
               emission_strength=1.8)
    # Tower console with curved side plates.
    box("ConsoleCore", (-0.9, 0, 2.05), (1.15, 1.75, 3.5), dark, bevel=0.14,
        subdiv=1)
    for sx in (-1.62, -0.18):
        plate = box("ConsolePlate", (sx, 0, 2.15), (0.22, 2.05, 3.85), white,
                    bevel=0.16, subdiv=1)
        plate.rotation_euler = (0, 0.05 if sx < -1 else -0.05, 0)
    box("ConsoleGlowStrip", (-0.9, -0.92, 2.2), (0.16, 0.06, 3.1), glow)
    cyl("ConsoleBase", (-0.9, 0, 0.42), 1.05, 0.20, dark, seg=28)
    # Controller in front.
    body = box("Controller", (1.55, -0.85, 0.95), (2.35, 0.62, 1.15), white,
               rot=(-0.35, 0, 0), bevel=0.28, subdiv=1)
    for sx in (0.75, 2.35):
        grip = cyl("ControllerGrip", (sx, -0.72, 0.62), 0.30, 1.05, white,
                   rot=(0.5, 0, 0.25 if sx < 1.5 else -0.25), seg=16)
    for sx in (1.12, 1.98):
        cyl("Thumbstick", (sx, -1.22, 1.12), 0.21, 0.22, dark,
            rot=(math.pi / 2 - 0.35, 0, 0), seg=18)
    cols = [(0.86, 0.32, 0.34), (0.36, 0.76, 0.46), (0.30, 0.56, 0.92),
            (0.97, 0.78, 0.30)]
    for i, col in enumerate(cols):
        a = i * math.pi / 2
        ball("PadButton", (2.28 + 0.30 * math.cos(a), -1.24,
                           1.42 + 0.30 * math.sin(a)), 0.115,
             mat("PadButton", col, roughness=0.45), seg=14, rings=9)
    box("PadTouch", (1.55, -1.20, 1.52), (0.85, 0.06, 0.42), dark, bevel=0.04)
    box("PadGlow", (1.55, -1.25, 1.52), (0.70, 0.03, 0.07), glow)
    # Game cases + headset stand.
    for i, col in enumerate(((0.30, 0.56, 0.92), (0.86, 0.36, 0.42),
                             (0.42, 0.78, 0.50))):
        case = box("GameCase", (2.35, 0.85 + i * 0.16, 1.25),
                   (1.15, 0.13, 1.75), mat("GameCase", col, roughness=0.55),
                   bevel=0.03)
        case.rotation_euler = (0, 0, -0.06 + i * 0.05)
    limb("HeadsetStand", (-2.35, 0.75, 0.35), (-2.35, 0.75, 2.15), 0.07,
         dark, seg=10)
    torus("HeadsetBand", (-2.35, 0.75, 2.45), 0.72, 0.10, dark,
          rot=(0, math.pi / 2, 0), arc=200, start=-10, major=28, minor=9)
    for sy in (0.08, 1.42):
        cyl("EarCup", (-2.35, sy, 2.05), 0.42, 0.30, dark,
            rot=(math.pi / 2, 0, 0), seg=22)
        cyl("EarGlow", (-2.35, sy + (0.17 if sy > 1 else -0.17), 2.05),
            0.28, 0.05, glow, rot=(math.pi / 2, 0, 0), seg=22)


def _build_electric_scooter():
    _podium(3.0)
    paint = mat("ScooterPaint", (0.20, 0.62, 0.66), metallic=0.35,
                roughness=0.38)
    dark = mat("ScooterDark", (0.12, 0.12, 0.14), roughness=0.6)
    chrome = mat("ScooterChrome", (0.88, 0.89, 0.92), metallic=1.0,
                 roughness=0.18)
    box("ScooterDeck", (0, 0, 0.72), (3.5, 0.72, 0.22), paint, bevel=0.08)
    box("DeckGrip", (0, 0, 0.85), (3.1, 0.58, 0.05), dark)
    for x, r in ((-1.95, 0.52), (1.95, 0.52)):
        torus("ScooterWheel", (x, 0, 0.85), r, 0.17, dark,
              rot=(math.pi / 2, 0, 0), major=30, minor=10)
        cyl("WheelHub", (x, 0, 0.85), 0.20, 0.20, chrome,
            rot=(math.pi / 2, 0, 0), seg=18)
        for i in range(3):
            a = i * math.pi / 3
            limb("WheelSpoke", (x - r * math.cos(a), 0, 0.85 - r *
                                math.sin(a)),
                 (x + r * math.cos(a), 0, 0.85 + r * math.sin(a)), 0.045,
                 chrome, seg=8)
    limb("ScooterStem", (1.95, 0, 0.85), (1.55, 0, 3.55), 0.11, paint,
         seg=12)
    limb("Handlebar", (1.55, -0.95, 3.62), (1.55, 0.95, 3.62), 0.07, chrome,
         seg=10)
    for sy in (-0.95, 0.95):
        cyl("Grip", (1.55, sy, 3.62), 0.11, 0.42, dark,
            rot=(math.pi / 2, 0, 0), seg=14)
        limb("MirrorStem", (1.55, sy * 0.75, 3.62), (1.42, sy * 1.05, 4.15),
             0.035, chrome, seg=8)
        ball("Mirror", (1.42, sy * 1.08, 4.25), (0.10, 0.26, 0.20), chrome,
             seg=16, rings=10)
    box("ScooterDisplay", (1.48, 0, 3.78), (0.16, 0.72, 0.48), dark,
        bevel=0.05)
    box("DisplayGlow", (1.38, 0, 3.78), (0.04, 0.58, 0.34),
        mat("DisplayGlow", (0.35, 0.90, 0.85), emission=(0.25, 0.85, 0.80),
            emission_strength=1.4))
    ball("Headlight", (1.78, 0, 3.25), (0.20, 0.26, 0.26),
         mat("HeadlightGlow", (1.0, 0.92, 0.70), emission=(1.0, 0.88, 0.60),
             emission_strength=1.8), seg=18, rings=11)
    box("RearLight", (-2.05, 0, 1.15), (0.14, 0.42, 0.20),
        mat("RearGlow", (0.92, 0.26, 0.28), emission=(0.90, 0.20, 0.24),
            emission_strength=1.4), bevel=0.04)
    # Seat post + saddle + battery pack + kickstand.
    limb("SeatPost", (-1.15, 0, 0.8), (-1.30, 0, 2.35), 0.09, chrome, seg=11)
    ball("Saddle", (-1.38, 0, 2.52), (0.62, 0.42, 0.20), dark, seg=20,
         rings=12)
    box("BatteryPack", (-0.25, 0, 0.48), (1.9, 0.62, 0.30),
        mat("BatteryTeal", (0.16, 0.48, 0.52), roughness=0.5), bevel=0.06)
    for i in range(4):
        ball("BatteryDot", (-0.85 + i * 0.4, -0.34, 0.48), 0.07,
             mat("DotGlow", (0.45, 0.95, 0.55), emission=(0.35, 0.92, 0.48),
                 emission_strength=1.3), seg=10, rings=7)
    limb("Kickstand", (-0.6, 0.3, 0.65), (-0.95, 0.95, 0.35), 0.05, chrome,
         seg=9)


def _build_office_chair():
    _podium(2.6)
    fabric = mat("ChairFabric", (0.28, 0.42, 0.62), roughness=0.95)
    mesh_m = mat("ChairMesh", (0.16, 0.20, 0.28), roughness=0.9)
    chrome = mat("ChairChrome", (0.88, 0.89, 0.92), metallic=1.0,
                 roughness=0.18)
    seat = box("ChairSeat", (0, -0.15, 1.55), (1.85, 1.75, 0.34), fabric,
               bevel=0.16, subdiv=1)
    back = box("ChairBack", (0, 0.78, 2.95), (1.75, 0.28, 2.55), mesh_m,
               bevel=0.18, subdiv=1)
    back.rotation_euler = (0.10, 0, 0)
    box("Headrest", (0, 0.95, 4.45), (1.05, 0.30, 0.55), fabric, bevel=0.14,
        subdiv=1)
    box("LumbarPad", (0, 0.58, 2.35), (1.25, 0.22, 0.62),
        mat("LumbarGold", GOLD, roughness=0.9), bevel=0.10, subdiv=1)
    for sx in (-1.12, 1.12):
        limb("ArmPost", (sx, 0.25, 1.65), (sx, 0.25, 2.35), 0.08, chrome,
             seg=10)
        box("ArmPad", (sx, -0.10, 2.48), (0.34, 1.35, 0.18), mesh_m,
            bevel=0.07)
    cyl("ChairPiston", (0, 0, 0.95), 0.14, 0.95, chrome, seg=16)
    cyl("ChairHub", (0, 0, 0.52), 0.30, 0.22, chrome, seg=18)
    for i in range(5):
        a = i * 2 * math.pi / 5 + 0.4
        end = (1.45 * math.cos(a), 1.45 * math.sin(a), 0.42)
        limb("ChairSpoke", (0, 0, 0.50), end, 0.09, chrome, r2=0.07, seg=10)
        ball("CasterWheel", (end[0], end[1], 0.34), 0.20,
             mat("CasterDark", (0.10, 0.10, 0.12), roughness=0.7),
             seg=16, rings=10)
    limb("HeightLever", (0.55, -0.35, 1.32), (1.15, -0.65, 1.22), 0.045,
         chrome, seg=9)
    ball("LeverKnob", (1.22, -0.68, 1.20), 0.11,
         mat("KnobDark", (0.10, 0.10, 0.12), roughness=0.6), seg=12, rings=8)


def _build_floor_lamp():
    _podium(2.4)
    brass = mat("LampBrass", (0.78, 0.60, 0.28), metallic=0.95, roughness=0.3)
    shade_m = mat("LampShade", (0.96, 0.90, 0.78), roughness=0.9)
    cyl("LampBase", (0, 0, 0.42), 0.85, 0.20, brass, seg=30)
    limb("LampPole", (0, 0, 0.5), (0, 0, 3.55), 0.075, brass, seg=12)
    # Arc arm over a reading chair corner.
    for i in range(7):
        a = i * math.pi / 12
        x = 1.55 * math.sin(a)
        z = 3.55 + 0.85 * math.sin(a * 0.9)
        ball("ArcJoint", (x, 0, z), 0.085, brass, seg=12, rings=8)
    limb("ArcArm", (0, 0, 3.55), (1.55, 0, 4.32), 0.065, brass, seg=11)
    cone("LampShade", (1.72, 0, 3.95), 0.78, 0.95, shade_m, seg=28)
    ball("LampBulb", (1.72, 0, 3.62), 0.30,
         mat("BulbWarm", (1.0, 0.88, 0.62), emission=(1.0, 0.84, 0.55),
             emission_strength=2.0), seg=18, rings=11)
    beam = cone("LightBeam", (1.72, 0, 2.55), 1.05, 2.1,
                mat("BeamGlow", (1.0, 0.90, 0.68), roughness=1.0, alpha=0.16),
                seg=24)
    beam.rotation_euler = (math.pi, 0, 0)
    # Reading chair + side table + book.
    fabric = mat("ReadingFabric", SAGE, roughness=0.95)
    box("ReadingSeat", (1.72, 0.15, 0.95), (1.65, 1.45, 0.55), fabric,
        bevel=0.16, subdiv=1)
    box("ReadingBack", (1.72, 0.85, 1.85), (1.65, 0.35, 1.75), fabric,
        bevel=0.16, subdiv=1)
    for sx in (0.98, 2.46):
        box("ReadingArm", (sx, 0.05, 1.45), (0.34, 1.35, 0.85), fabric,
            bevel=0.12, subdiv=1)
    box("Cushion", (1.72, 0.55, 1.55), (0.95, 0.28, 0.85),
        mat("CushionGold", GOLD, roughness=0.95), bevel=0.12, subdiv=1)
    cyl("SideTable", (-1.35, -0.55, 1.05), 0.62, 0.10,
        mat("TableWood", WOOD, roughness=0.65), seg=24)
    cyl("SideTableLeg", (-1.35, -0.55, 0.55), 0.07, 0.95, brass, seg=11)
    book = box("OpenBook", (-1.35, -0.55, 1.18), (0.85, 0.60, 0.09),
               mat("BookPages", (0.98, 0.96, 0.90), roughness=0.9),
               rot=(0, 0, 0.4), bevel=0.02)
    cyl("TeaCup", (-1.05, -1.05, 1.22), 0.17, 0.22,
        mat("TeaCup", (0.94, 0.62, 0.68), roughness=0.4), seg=18)


def _build_sofa():
    _podium(3.1)
    fabric = mat("SofaFabric", (0.36, 0.52, 0.58), roughness=0.97)
    fabric2 = mat("SofaFabric2", (0.42, 0.58, 0.64), roughness=0.97)
    wood = mat("SofaWood", WOOD_DARK, roughness=0.7)
    box("SofaBase", (0, 0, 1.02), (4.7, 1.95, 0.95), fabric, bevel=0.18,
        subdiv=1)
    box("SofaBack", (0, 0.92, 2.05), (4.7, 0.55, 1.95), fabric, bevel=0.20,
        subdiv=1)
    for sx in (-2.35, 2.35):
        box("SofaArm", (sx, 0, 1.72), (0.62, 2.05, 1.65), fabric, bevel=0.20,
            subdiv=1)
    for i in range(3):
        x = -1.45 + i * 1.45
        box("SeatCushion", (x, -0.18, 1.62), (1.32, 1.45, 0.38), fabric2,
            bevel=0.14, subdiv=1)
        back_c = box("BackCushion", (x, 0.62, 2.42), (1.32, 0.34, 1.25),
                     fabric2, bevel=0.14, subdiv=1)
        back_c.rotation_euler = (0.12, 0, 0)
    cols = [(0.94, 0.68, 0.30), (0.92, 0.54, 0.62), (0.96, 0.92, 0.84)]
    for i, col in enumerate(cols):
        pillow = box("ThrowPillow", (-1.55 + i * 1.55, 0.38, 2.15),
                     (0.82, 0.30, 0.82), mat("Pillow", col, roughness=0.97),
                     bevel=0.16, subdiv=1)
        pillow.rotation_euler = (0.15, 0, -0.12 + i * 0.12)
    throw = box("ThrowBlanket", (1.95, -0.55, 1.72), (1.05, 1.15, 0.16),
                mat("ThrowCream", (0.95, 0.88, 0.76), roughness=1.0),
                bevel=0.06, subdiv=1)
    throw.rotation_euler = (0, 0, 0.18)
    for sx, sy in ((-2.15, -0.8), (2.15, -0.8), (-2.15, 0.8), (2.15, 0.8)):
        cyl("SofaLeg", (sx, sy, 0.42), 0.09, 0.55, wood, r_top=0.065, seg=11)
    # Coffee table + book + mug in front.
    cyl("CoffeeTable", (0, -2.15, 0.92), 1.05, 0.12, wood, seg=30)
    cyl("CoffeeTableLeg", (0, -2.15, 0.48), 0.09, 0.8, wood, seg=12)
    box("CoffeeBook", (-0.35, -2.1, 1.06), (0.95, 0.68, 0.12),
        mat("BookTeal", (0.20, 0.58, 0.60), roughness=0.8), rot=(0, 0, 0.3),
        bevel=0.02)
    cyl("Mug", (0.55, -2.3, 1.14), 0.20, 0.30,
        mat("MugGold", GOLD, metallic=0.6, roughness=0.4), seg=18)


def _build_owl():
    ground_disc(4.6, mat("OwlGround", (0.16, 0.22, 0.30), roughness=1.0),
                "GroundOwl")
    brown = mat("OwlBrown", (0.52, 0.38, 0.26), roughness=0.95)
    cream = mat("OwlCream", (0.94, 0.86, 0.70), roughness=0.95)
    limb("Branch", (-2.6, 0, 0.85), (2.6, 0, 1.05), 0.24,
         mat("BranchWood", WOOD_DARK, roughness=0.95), r2=0.18, seg=12)
    ball("OwlBody", (0, 0, 2.15), (1.05, 0.88, 1.25), brown, seg=26, rings=17)
    ball("OwlBelly", (0, -0.62, 1.95), (0.78, 0.42, 0.95), cream, seg=22,
         rings=14)
    for i in range(3):
        torus("BellyMark", (0, -1.0, 1.55 + i * 0.42), 0.34 - i * 0.05, 0.045,
              brown, rot=(0.35, 0, 0), arc=200, start=170, major=20, minor=7)
    for sx in (-1, 1):
        wing = ball("OwlWing", (sx * 1.02, 0.05, 2.15), (0.34, 0.72, 1.05),
                    mat("WingBrown", (0.44, 0.32, 0.22), roughness=0.95),
                    seg=20, rings=13)
        wing.rotation_euler = (0, sx * 0.18, 0)
        cone("EarTuft", (sx * 0.72, 0, 3.62), 0.30, 0.85, brown,
             rot=(0, sx * -0.35, 0), seg=12)
        ball("EyeDisc", (sx * 0.44, -0.80, 2.95), (0.40, 0.16, 0.40), cream,
             seg=20, rings=12)
        ball("OwlEye", (sx * 0.44, -0.94, 2.95), 0.21,
             mat("EyeAmber", (0.96, 0.68, 0.22), roughness=0.3,
                 emission=(0.92, 0.60, 0.16), emission_strength=0.5),
             seg=18, rings=11)
        ball("OwlPupil", (sx * 0.44, -1.10, 2.95), 0.10,
             mat("PupilDark", (0.06, 0.06, 0.08), roughness=0.35),
             seg=14, rings=9)
        for toe in (-0.18, 0, 0.18):
            limb("OwlToe", (sx * 0.42 + toe, -0.12, 1.02),
                 (sx * 0.42 + toe * 1.6, -0.42, 0.88), 0.055,
                 mat("ToeGold", GOLD, roughness=0.7), r2=0.03, seg=8)
    cone("OwlBeak", (0, -0.98, 2.62), 0.20, 0.42,
         mat("BeakGold", (0.94, 0.66, 0.26), roughness=0.6),
         rot=(-math.pi / 2.3, 0, 0), seg=12)
    moon = ball("Moon", (3.4, 3.2, 5.6), 0.85,
                mat("MoonGlow", (0.97, 0.95, 0.86), emission=(0.95, 0.92, 0.80),
                    emission_strength=1.3), seg=24, rings=15)
    _anim_pulse(moon, 0.03)
    for i in range(14):
        a = i * 2.39
        ball("Star", (4.6 * math.cos(a), 3.4 + 0.8 * math.sin(a * 2),
                      4.4 + (i % 5) * 0.65), 0.09,
             mat("StarGlow", (1.0, 0.97, 0.88), emission=(1.0, 0.95, 0.82),
                 emission_strength=1.6), seg=10, rings=7)
    leaf = mat("LeafDark", (0.24, 0.46, 0.32), roughness=0.95)
    for x in (-2.2, 2.3):
        ball("LeafCluster", (x, 0.25, 1.55), (0.62, 0.5, 0.5), leaf, seg=16,
             rings=10)


def _build_fox():
    ground_disc(5.2, mat("FoxGround", (0.52, 0.68, 0.44), roughness=1.0),
                "GroundFox")
    orange = mat("FoxOrange", (0.88, 0.50, 0.24), roughness=0.92)
    cream = mat("FoxCream", (0.97, 0.92, 0.84), roughness=0.95)
    dark = mat("FoxDark", (0.22, 0.16, 0.13), roughness=0.9)
    ball("FoxBody", (-0.35, 0, 1.55), (1.65, 0.82, 0.82), orange, seg=28,
         rings=17)
    ball("FoxChest", (0.95, -0.35, 1.45), (0.75, 0.62, 0.72), cream, seg=22,
         rings=14)
    ball("FoxHead", (1.85, 0, 2.25), (0.78, 0.72, 0.72), orange, seg=26,
         rings=16)
    cone("FoxSnout", (2.72, 0, 2.05), 0.42, 1.05, cream,
         rot=(0, -math.pi / 2, 0), seg=18)
    ball("FoxNose", (3.28, 0, 2.05), 0.15, dark, seg=14, rings=9)
    for sx in (-1, 1):
        cone("FoxEar", (1.62, sx * 0.48, 3.15), 0.34, 0.95, orange,
             rot=(sx * 0.28, -0.12, 0), seg=14)
        cone("FoxEarInner", (1.66, sx * 0.50, 3.08), 0.20, 0.62, cream,
             rot=(sx * 0.28, -0.12, 0), seg=12)
        ball("FoxEye", (2.42, sx * 0.42, 2.48), 0.11, dark, seg=14, rings=9)
        ball("FoxCheek", (2.15, sx * 0.62, 1.95), (0.42, 0.30, 0.42), cream,
             seg=18, rings=11)
    for x, y in ((0.95, -0.48), (0.95, 0.48), (-1.45, -0.48), (-1.45, 0.48)):
        limb("FoxLeg", (x, y, 1.05), (x, y, 0.28), 0.20, orange, r2=0.15,
             seg=13)
        ball("FoxPaw", (x + 0.12, y, 0.22), (0.30, 0.20, 0.16), dark, seg=14,
             rings=9)
    # Big bushy tail with cream tip, gently bobbing.
    tail = ball("FoxTail", (-2.55, 0.35, 1.75), (1.25, 0.62, 0.72), orange,
                seg=24, rings=15)
    tail.rotation_euler = (0, -0.45, 0.25)
    tip = ball("FoxTailTip", (-3.55, 0.62, 2.25), (0.62, 0.50, 0.55), cream,
               seg=20, rings=13)
    _anim_bob(tail, 0.08)
    _anim_bob(tip, 0.08)
    trunk = mat("Trunk", WOOD_DARK, roughness=1.0)
    leaf = mat("LeafAutumn", (0.88, 0.55, 0.28), roughness=0.95)
    tree(-3.9, 2.6, 1.1, trunk, leaf, name="FoxTree")
    tree(4.1, 2.9, 0.95, trunk, mat("Leaf", (0.36, 0.60, 0.38),
                                    roughness=0.95), name="FoxTree2")
    for i in range(8):
        ball("FallenLeaf", (-3.2 + i * 0.9, -2.5 + (i % 3) * 0.7, 0.10),
             (0.28, 0.20, 0.05),
             mat("LeafFall", (0.90, 0.58, 0.30) if i % 2 else
                 (0.82, 0.38, 0.28), roughness=1.0), seg=12, rings=7)


def _build_turtle():
    ground_disc(6.4, mat("TurtleSand", (0.92, 0.82, 0.60), roughness=1.0),
                "GroundTurtle")
    box("SeaEdge", (0, -4.9, 0.06), (13.0, 3.2, 0.12),
        mat("SeaWater", (0.16, 0.55, 0.78), roughness=0.12, alpha=0.92))
    shell = mat("ShellGreen", (0.30, 0.58, 0.40), roughness=0.75)
    shell2 = mat("ShellPattern", (0.22, 0.46, 0.32), roughness=0.8)
    skin = mat("TurtleSkin", (0.55, 0.74, 0.52), roughness=0.9)
    ball("TurtleShell", (0, 0.25, 1.25), (2.05, 1.75, 1.05), shell, seg=32,
         rings=19)
    torus("ShellRim", (0, 0.25, 0.78), 1.92, 0.20, shell2, major=40, minor=9)
    # Hexagon-ish shell plates.
    for x, y, z, sc in ((0, 0.25, 2.32, 0.62), (-1.05, 0.25, 2.05, 0.52),
                        (1.05, 0.25, 2.05, 0.52), (-0.55, -0.85, 2.02, 0.48),
                        (0.55, -0.85, 2.02, 0.48), (-0.55, 1.35, 2.02, 0.48),
                        (0.55, 1.35, 2.02, 0.48)):
        cyl("ShellPlate", (x, y, z), sc, 0.14, shell2, seg=6)
    ball("TurtleHead", (0, -2.25, 1.05), (0.62, 0.72, 0.55), skin, seg=24,
         rings=15)
    for sx in (-1, 1):
        ball("TurtleEye", (sx * 0.40, -2.78, 1.28), 0.12,
             mat("EyeDark", (0.08, 0.08, 0.10), roughness=0.4), seg=14,
             rings=9)
        ball("TurtleCheek", (sx * 0.58, -2.55, 0.95), (0.20, 0.16, 0.16),
             mat("CheekPink", (0.95, 0.62, 0.66), roughness=0.9), seg=14,
             rings=9)
        flipper = ball("FrontFlipper", (sx * 2.05, -1.25, 0.62),
                       (0.95, 0.48, 0.22), skin, seg=20, rings=12)
        flipper.rotation_euler = (0, 0, sx * -0.5)
        back = ball("BackFlipper", (sx * 1.95, 1.65, 0.55),
                    (0.78, 0.42, 0.20), skin, seg=18, rings=11)
        back.rotation_euler = (0, 0, sx * 0.55)
    cone("TurtleTail", (0, 2.25, 0.85), 0.28, 0.85, skin,
         rot=(math.pi / 2.4, 0, 0), seg=13)
    # Baby turtles + shells + starfish.
    for x, y, sc in ((-3.6, -2.6, 0.42), (3.7, -2.2, 0.36)):
        ball("BabyShell", (x, y, 0.42 * sc + 0.18), (1.5 * sc, 1.3 * sc,
                                                    0.85 * sc), shell,
             seg=20, rings=12)
        ball("BabyHead", (x, y - 1.55 * sc, 0.42), 0.52 * sc, skin, seg=16,
             rings=10)
    for i in range(5):
        a = i * 2 * math.pi / 5
        limb("StarfishArm", (3.9, 1.9, 0.14),
             (3.9 + 0.55 * math.cos(a), 1.9 + 0.55 * math.sin(a), 0.14),
             0.16, mat("Starfish", (0.95, 0.62, 0.34), roughness=0.9),
             r2=0.06, seg=9)
    for x, y in ((-4.3, 1.2), (-3.7, 2.1), (4.5, 0.6)):
        ball("Seashell", (x, y, 0.20), (0.36, 0.28, 0.20),
             mat("ShellPink", (0.96, 0.78, 0.74), roughness=0.7), seg=16,
             rings=10)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.60, 0.36), roughness=0.9)
    _palm(-4.9, 3.4, 1.0, trunk, leaf, name="TurtlePalm")


def _build_octopus():
    ground_disc(6.6, mat("OctoSand", (0.88, 0.78, 0.58), roughness=1.0),
                "GroundOctopus")
    body_m = mat("OctoPink", (0.92, 0.52, 0.66), roughness=0.75)
    belly = mat("OctoCream", (0.98, 0.86, 0.78), roughness=0.85)
    ball("OctoHead", (0, 0, 2.55), (1.55, 1.35, 1.55), body_m, seg=32,
         rings=20)
    ball("OctoFace", (0, -1.05, 2.25), (1.05, 0.55, 1.05), belly, seg=26,
         rings=16)
    for sx in (-1, 1):
        ball("OctoEyeWhite", (sx * 0.58, -1.48, 2.75), 0.34,
             mat("EyeWhite", (0.99, 0.99, 0.99), roughness=0.35), seg=20,
             rings=13)
        ball("OctoEye", (sx * 0.58, -1.74, 2.75), 0.19,
             mat("EyeDark", (0.08, 0.08, 0.12), roughness=0.35), seg=18,
             rings=11)
        ball("OctoGlint", (sx * 0.50, -1.90, 2.90), 0.07,
             mat("Glint", (1.0, 1.0, 1.0), emission=(1.0, 1.0, 1.0),
                 emission_strength=0.8), seg=10, rings=7)
        ball("OctoCheek", (sx * 1.02, -1.38, 2.25), (0.30, 0.16, 0.24),
             mat("CheekPink", (0.96, 0.58, 0.68), roughness=0.9), seg=16,
             rings=10)
    torus("OctoSmile", (0, -1.58, 2.18), 0.34, 0.055,
          mat("SmileDark", (0.35, 0.18, 0.24), roughness=0.7),
          rot=(0.25, 0, 0), arc=170, start=185, major=22, minor=7)
    # Eight curling tentacles with suckers.
    for i in range(8):
        a = i * math.pi / 4 + 0.2
        x0, y0 = 1.05 * math.cos(a), 0.95 * math.sin(a)
        x1, y1 = 2.15 * math.cos(a), 1.95 * math.sin(a)
        x2 = 2.95 * math.cos(a + 0.35)
        y2 = 2.75 * math.sin(a + 0.35)
        limb("Tentacle", (x0, y0, 1.35), (x1, y1, 0.55), 0.34, body_m,
             r2=0.24, seg=14)
        limb("TentacleTip", (x1, y1, 0.55), (x2, y2, 0.95), 0.24, body_m,
             r2=0.10, seg=12)
        for t in (0.35, 0.65, 0.9):
            ball("Sucker", (x0 + (x2 - x0) * t, y0 + (y2 - y0) * t,
                            0.62 + 0.3 * t), 0.11 - t * 0.04, belly,
                 seg=11, rings=7)
    # Spots, bow, bubbles, coral, treasure pearl.
    for x, y, z in ((-0.85, -0.75, 3.55), (0.75, -0.85, 3.75),
                    (0.1, -1.15, 3.95)):
        ball("OctoSpot", (x, y, z), 0.22,
             mat("SpotPurple", (0.72, 0.44, 0.88), roughness=0.8), seg=14,
             rings=9)
    for sx in (-1, 1):
        cone("BowLoop", (1.05 + sx * 0.34, -0.55, 4.05), 0.30, 0.62,
             mat("BowTeal", (0.22, 0.72, 0.74), roughness=0.8),
             rot=(0, sx * 1.25, 0), seg=13)
    ball("BowKnot", (1.05, -0.62, 4.05), 0.17,
         mat("BowTeal", (0.22, 0.72, 0.74), roughness=0.8), seg=14, rings=9)
    for i in range(7):
        bubble = ball("Bubble", (-3.6 + i * 1.15, -2.9 + (i % 3) * 0.8,
                                 1.6 + (i % 4) * 0.85), 0.20 + (i % 3) * 0.08,
                      mat("BubbleGlass", (0.78, 0.92, 0.98), roughness=0.05,
                          alpha=0.35), seg=16, rings=10)
        _anim_bob(bubble, 0.22)
    for x, col in ((-4.3, (0.95, 0.52, 0.45)), (4.4, (0.62, 0.48, 0.92))):
        for j in range(4):
            limb("Coral", (x, 2.3, 0.1),
                 (x + (j - 1.5) * 0.42, 2.3, 1.15 + (j % 2) * 0.5), 0.15,
                 mat("Coral", col, roughness=0.85), r2=0.07, seg=10)
    pearl = ball("Pearl", (3.3, -2.5, 0.55), 0.42,
                 mat("PearlGlow", (0.97, 0.94, 0.90), metallic=0.25,
                     roughness=0.25, emission=(0.95, 0.90, 0.80),
                     emission_strength=0.5), seg=22, rings=14)
    _anim_pulse(pearl, 0.05)


def _build_butterfly():
    ground_disc(5.6, mat("ButterflyMeadow", (0.48, 0.70, 0.44), roughness=1.0),
                "GroundButterfly")
    body_m = mat("ButterflyBody", (0.24, 0.20, 0.34), roughness=0.7)
    wing_cols = [(0.95, 0.55, 0.30), (0.62, 0.42, 0.92)]
    # Body, head, antennae.
    cyl("ButterflyBody", (0, 0, 2.15), 0.34, 2.6, body_m,
        rot=(math.pi / 2.25, 0, 0), seg=18)
    ball("ButterflyHead", (0, -1.45, 2.75), 0.48, body_m, seg=22, rings=14)
    for sx in (-1, 1):
        ball("ButterflyEye", (sx * 0.30, -1.82, 2.92), 0.15,
             mat("EyeWhite", (0.99, 0.99, 0.99), roughness=0.35), seg=14,
             rings=9)
        limb("Antenna", (sx * 0.18, -1.65, 3.15), (sx * 0.85, -2.25, 4.05),
             0.045, body_m, r2=0.03, seg=8)
        ball("AntennaTip", (sx * 0.90, -2.30, 4.12), 0.14,
             mat("TipGold", GOLD, metallic=0.7, roughness=0.4), seg=13,
             rings=8)
        # Upper + lower wings with spots (flattened ellipsoids).
        upper = ball("UpperWing", (sx * 1.85, -0.55, 2.95),
                     (1.75, 1.05, 0.14),
                     mat("WingOrange", wing_cols[0], roughness=0.65),
                     seg=28, rings=16)
        upper.rotation_euler = (0, sx * -0.42, sx * 0.35)
        lower = ball("LowerWing", (sx * 1.55, 0.95, 2.05),
                     (1.35, 0.95, 0.13),
                     mat("WingPurple", wing_cols[1], roughness=0.65),
                     seg=26, rings=15)
        lower.rotation_euler = (0, sx * -0.30, sx * -0.30)
        for dx, dy, dz, sc in ((2.45, -0.95, 3.45, 0.34),
                               (1.55, -0.25, 3.25, 0.24),
                               (2.05, 1.15, 2.35, 0.28)):
            ball("WingSpot", (sx * dx, dy, dz), (sc, sc * 0.8, 0.07),
                 mat("SpotCream", (0.98, 0.94, 0.84), roughness=0.7),
                 seg=16, rings=10)
        _anim_bob(upper, 0.10)
        _anim_bob(lower, 0.08)
    # Flower meadow + stem the butterfly hovers over.
    limb("FlowerStem", (0, 0.4, 0), (0, 0.4, 1.55), 0.09,
         mat("StemGreen", (0.30, 0.60, 0.36), roughness=0.95), seg=10)
    for i in range(8):
        a = i * math.pi / 4
        ball("Petal", (0.72 * math.cos(a), 0.4 + 0.72 * math.sin(a), 1.62),
             (0.42, 0.30, 0.12),
             mat("PetalPink", (0.95, 0.60, 0.74), roughness=0.85), seg=16,
             rings=10)
    ball("FlowerCenter", (0, 0.4, 1.72), (0.42, 0.42, 0.22),
         mat("CenterGold", (0.97, 0.76, 0.30), roughness=0.85), seg=18,
         rings=11)
    for i in range(12):
        a = i * 2.4
        x, y = 4.3 * math.cos(a), 4.0 * math.sin(a)
        limb("MeadowStem", (x, y, 0), (x, y, 0.75), 0.04,
             mat("StemGreen", (0.30, 0.60, 0.36), roughness=0.95), seg=7)
        ball("MeadowFlower", (x, y, 0.92), 0.24,
             mat("MeadowBloom", wing_cols[i % 2] if i % 3 else
                 (0.97, 0.82, 0.36), roughness=0.85), seg=14, rings=9)


def _build_rocket():
    ground_disc(6.2, mat("LaunchGround", (0.62, 0.64, 0.68), roughness=0.95),
                "GroundRocket")
    white = mat("RocketWhite", (0.95, 0.95, 0.96), metallic=0.25,
                roughness=0.38)
    red = mat("RocketRed", (0.84, 0.28, 0.30), roughness=0.5)
    dark = mat("RocketDark", (0.14, 0.15, 0.19), roughness=0.55)
    cyl("RocketBody", (0, 0, 4.15), 1.05, 5.3, white, seg=32)
    cone("RocketNose", (0, 0, 7.75), 1.05, 1.95, red, seg=32)
    cyl("RocketBand", (0, 0, 5.95), 1.09, 0.42, red, seg=32)
    cyl("RocketBandLow", (0, 0, 2.05), 1.09, 0.36,
        mat("BandTeal", (0.20, 0.62, 0.68), roughness=0.5), seg=32)
    for i in range(3):
        z = 4.95 - i * 0.95
        torus("WindowRing", (0, -1.02, z), 0.34, 0.075,
              mat("RingGold", GOLD, metallic=0.9, roughness=0.3),
              rot=(math.pi / 2, 0, 0), major=24, minor=8)
        cyl("WindowGlass", (0, -1.04, z), 0.32, 0.07,
            mat("WindowBlue", (0.35, 0.72, 0.95), roughness=0.1,
                emission=(0.25, 0.62, 0.95), emission_strength=0.7),
            rot=(math.pi / 2, 0, 0), seg=22)
    for i in range(3):
        a = i * 2 * math.pi / 3 + 0.5
        fin = box("RocketFin", (1.45 * math.cos(a), 1.45 * math.sin(a), 1.85),
                  (1.15, 0.16, 2.15), red, rot=(0, 0, a), bevel=0.07)
    cyl("EngineNozzle", (0, 0, 1.28), 0.62, 0.75, dark, r_top=0.42, seg=24)
    flame = cone("RocketFlame", (0, 0, 0.55), 0.58, 1.35,
                 mat("FlameGlow", (1.0, 0.62, 0.24), emission=(1.0, 0.55, 0.16),
                     emission_strength=2.4, alpha=0.92), seg=22)
    flame.rotation_euler = (math.pi, 0, 0)
    _anim_pulse(flame, 0.14)
    for i in range(8):
        a = i * math.pi / 4
        puff = ball("SmokePuff", (2.1 * math.cos(a), 2.1 * math.sin(a), 0.45),
                    (0.85, 0.85, 0.55),
                    mat("SmokeWhite", (0.96, 0.96, 0.97), roughness=1.0,
                        alpha=0.9), seg=18, rings=11)
        _anim_bob(puff, 0.10)
    # Launch tower + flags + stars.
    for sx, sy in ((-3.4, -0.8), (-3.4, 0.8), (-2.5, -0.8), (-2.5, 0.8)):
        limb("TowerPost", (sx, sy, 0), (sx, sy, 7.6), 0.09,
             mat("TowerMetal", (0.55, 0.58, 0.64), metallic=0.85,
                 roughness=0.4), seg=9)
    for i in range(6):
        z = 1.1 + i * 1.25
        box("TowerDeck", (-2.95, 0, z), (1.25, 1.95, 0.14),
            mat("TowerDeck", (0.42, 0.46, 0.54), roughness=0.7), bevel=0.03)
    limb("TowerArm", (-2.5, 0, 6.6), (-1.05, 0, 6.6), 0.09,
         mat("TowerMetal", (0.55, 0.58, 0.64), metallic=0.85, roughness=0.4),
         seg=9)
    for x, col in ((-4.8, (0.86, 0.30, 0.32)), (4.8, (0.28, 0.54, 0.90))):
        limb("FlagPole", (x, -2.6, 0), (x, -2.6, 3.1), 0.06, dark, seg=9)
        flag = box("LaunchFlag", (x + 0.55, -2.6, 2.78), (1.1, 0.06, 0.62),
                   mat("FlagCloth", col, roughness=0.85), bevel=0.02)
        _anim_pulse(flag, 0.05)
    for i in range(16):
        a = i * 2.39
        ball("Star", (6.2 * math.cos(a), 4.6 + 1.2 * math.sin(a * 2),
                      6.2 + (i % 5) * 0.9), 0.10,
             mat("StarGlow", (1.0, 0.97, 0.88), emission=(1.0, 0.95, 0.82),
                 emission_strength=1.5), seg=10, rings=7)


def _build_truck():
    ground_disc(7.6, mat("TruckGround", (0.36, 0.38, 0.42), roughness=0.95),
                "GroundTruck")
    paint = mat("TruckPaint", (0.24, 0.52, 0.86), metallic=0.3, roughness=0.42)
    white = mat("TruckWhite", (0.95, 0.95, 0.96), roughness=0.5)
    dark = mat("TruckDark", (0.12, 0.12, 0.14), roughness=0.7)
    glass = mat("TruckGlass", (0.42, 0.70, 0.92), roughness=0.1, alpha=0.55)
    # Cargo box with stripes + logo disc.
    box("CargoBox", (-1.55, 0, 2.55), (5.6, 2.7, 3.1), white, bevel=0.09)
    for i, col in enumerate(((0.24, 0.52, 0.86), (0.97, 0.72, 0.28),
                             (0.36, 0.74, 0.48))):
        box("CargoStripe", (-1.55, -1.38, 1.75 + i * 0.55), (5.2, 0.06, 0.34),
            mat("CargoStripe", col, roughness=0.6))
    cyl("CargoLogo", (-1.55, -1.42, 3.35), 0.62, 0.08,
        mat("LogoGold", GOLD, metallic=0.8, roughness=0.35),
        rot=(math.pi / 2, 0, 0), seg=28)
    box("CargoDoorLine", (-4.38, 0, 2.55), (0.08, 2.3, 2.7), dark)
    # Cab.
    box("TruckCab", (2.95, 0, 1.95), (2.5, 2.55, 2.35), paint, bevel=0.20,
        subdiv=1)
    box("CabRoof", (2.85, 0, 3.28), (2.3, 2.4, 0.35), paint, bevel=0.12)
    shield = box("Windshield", (4.05, 0, 2.62), (0.16, 2.15, 1.15), glass,
                 bevel=0.05)
    shield.rotation_euler = (0, -0.18, 0)
    for sy in (-1.30, 1.30):
        box("SideWindow", (3.25, sy, 2.68), (1.55, 0.06, 0.95), glass)
        limb("MirrorArm", (4.05, sy, 2.85), (4.35, sy * 1.22, 2.95), 0.045,
             dark, seg=8)
        box("TruckMirror", (4.38, sy * 1.26, 2.80), (0.12, 0.34, 0.62), dark,
            bevel=0.04)
    box("TruckGrille", (4.28, 0, 1.35), (0.18, 1.9, 0.85), dark, bevel=0.05)
    for sy in (-0.92, 0.92):
        ball("Headlight", (4.34, sy, 1.95), (0.14, 0.30, 0.24),
             mat("HeadlightGlow", (1.0, 0.92, 0.70), emission=(1.0, 0.88, 0.60),
                 emission_strength=1.5), seg=16, rings=10)
    box("TruckBumper", (4.35, 0, 0.78), (0.30, 2.6, 0.42),
        mat("BumperChrome", (0.82, 0.84, 0.88), metallic=0.9, roughness=0.28),
        bevel=0.06)
    box("Chassis", (0.2, 0, 0.82), (8.6, 2.1, 0.42), dark)
    cyl("FuelTank", (1.15, -1.25, 0.85), 0.42, 1.7,
        mat("TankChrome", (0.82, 0.84, 0.88), metallic=0.92, roughness=0.25),
        rot=(0, math.pi / 2, 0), seg=22)
    for x in (3.15, -2.15, -3.45):
        for sy in (-1.32, 1.32):
            cyl("TruckWheel", (x, sy, 0.78), 0.78, 0.42, dark,
                rot=(math.pi / 2, 0, 0), seg=28)
            cyl("TruckHub", (x, sy + (0.23 if sy > 0 else -0.23), 0.78),
                0.36, 0.08, mat("HubChrome", (0.85, 0.87, 0.90),
                                metallic=0.95, roughness=0.22),
                rot=(math.pi / 2, 0, 0), seg=22)
    for i in range(5):
        box("RoadDash", (-5.6 + i * 2.8, -3.1, 0.06), (1.5, 0.22, 0.05),
            mat("RoadPaint", (0.96, 0.94, 0.88), roughness=0.8))
    for x in (-5.4, 5.6):
        cone("TrafficCone", (x, -2.9, 0.45), 0.34, 0.9,
             mat("ConeOrange", (0.95, 0.52, 0.20), roughness=0.7), seg=15)


def _build_bus():
    ground_disc(8.0, mat("BusGround", (0.38, 0.40, 0.44), roughness=0.95),
                "GroundBus")
    paint = mat("BusPaint", (0.97, 0.72, 0.26), metallic=0.25, roughness=0.45)
    cream = mat("BusCream", (0.97, 0.94, 0.88), roughness=0.55)
    dark = mat("BusDark", (0.13, 0.13, 0.16), roughness=0.65)
    glass = mat("BusGlass", (0.42, 0.70, 0.92), roughness=0.1, alpha=0.55)
    box("BusBody", (0, 0, 2.35), (8.8, 2.75, 3.15), paint, bevel=0.28,
        subdiv=1)
    box("BusRoof", (0, 0, 4.05), (8.3, 2.45, 0.42), cream, bevel=0.16,
        subdiv=1)
    box("BusSkirt", (0, 0, 0.95), (8.85, 2.8, 0.55), dark, bevel=0.08)
    # Window band with pillars + passengers silhouettes.
    for sy in (-1.40, 1.40):
        box("WindowBand", (-0.35, sy, 3.05), (7.3, 0.07, 1.05), glass)
        for i in range(7):
            box("WindowPillar", (-3.75 + i * 1.13, sy, 3.05),
                (0.16, 0.09, 1.08), paint)
    for i, col in enumerate(((0.88, 0.42, 0.46), (0.36, 0.62, 0.90),
                             (0.42, 0.78, 0.50), (0.94, 0.70, 0.32))):
        ball("PassengerHead", (-2.9 + i * 1.55, -1.30, 3.02), 0.30,
             mat("PassengerSkin", (0.88, 0.66, 0.50), roughness=0.85),
             seg=16, rings=10)
        ball("PassengerBody", (-2.9 + i * 1.55, -1.28, 2.55),
             (0.38, 0.20, 0.42), mat("PassengerCloth", col, roughness=0.9),
             seg=16, rings=10)
    shield = box("BusWindshield", (4.42, 0, 3.0), (0.14, 2.35, 1.25), glass,
                 bevel=0.05)
    shield.rotation_euler = (0, -0.10, 0)
    box("DestinationSign", (4.48, 0, 3.95), (0.10, 1.7, 0.42), dark,
        bevel=0.04)
    box("SignGlow", (4.54, 0, 3.95), (0.04, 1.45, 0.26),
        mat("SignGlow", (1.0, 0.78, 0.35), emission=(1.0, 0.72, 0.28),
            emission_strength=1.4))
    # Folding door, grille, lights, mirrors.
    box("BusDoor", (3.55, -1.42, 1.95), (1.15, 0.08, 2.55), glass, bevel=0.04)
    box("DoorSplit", (3.55, -1.47, 1.95), (0.07, 0.05, 2.55), dark)
    box("BusGrille", (4.46, 0, 1.55), (0.14, 1.7, 0.75), dark, bevel=0.05)
    for sy in (-1.0, 1.0):
        ball("BusHeadlight", (4.48, sy, 2.05), (0.13, 0.30, 0.26),
             mat("HeadlightGlow", (1.0, 0.92, 0.70), emission=(1.0, 0.88, 0.60),
                 emission_strength=1.5), seg=16, rings=10)
        limb("MirrorArm", (4.35, sy * 1.35, 3.35), (4.65, sy * 1.62, 3.45),
             0.045, dark, seg=8)
        box("BusMirror", (4.68, sy * 1.66, 3.25), (0.12, 0.36, 0.68), dark,
            bevel=0.04)
    box("BusBumper", (4.52, 0, 0.85), (0.28, 2.75, 0.45),
        mat("BumperChrome", (0.82, 0.84, 0.88), metallic=0.9, roughness=0.28),
        bevel=0.06)
    for x in (3.0, -2.9):
        for sy in (-1.42, 1.42):
            cyl("BusWheel", (x, sy, 0.82), 0.82, 0.40, dark,
                rot=(math.pi / 2, 0, 0), seg=30)
            cyl("BusHub", (x, sy + (0.22 if sy > 0 else -0.22), 0.82), 0.38,
                0.08, cream,
                rot=(math.pi / 2, 0, 0), seg=22)
    # Bus stop sign + bench.
    limb("StopPole", (-5.6, -2.9, 0), (-5.6, -2.9, 3.3), 0.07, dark, seg=10)
    cyl("StopSign", (-5.6, -2.9, 3.55), 0.55, 0.09, paint,
        rot=(math.pi / 2, 0, 0), seg=26)
    _text3d("BUS", (-5.6, -3.02, 3.55), 0.42, dark)
    box("StopBench", (-4.2, -3.1, 0.72), (2.2, 0.62, 0.16),
        mat("BenchWood", WOOD, roughness=0.75), bevel=0.04)
    for sx in (-5.05, -3.35):
        box("BenchLeg", (sx, -3.1, 0.34), (0.16, 0.55, 0.68), dark)


def _build_coral_reef():
    ground_disc(8.6, mat("ReefSand", (0.90, 0.82, 0.62), roughness=1.0),
                "GroundReef")
    box("ReefWaterGlow", (0, 0, 0.04), (16.0, 16.0, 0.06),
        mat("ReefWater", (0.16, 0.58, 0.80), roughness=0.12, alpha=0.35))
    rock = mat("ReefRock", (0.52, 0.50, 0.52), roughness=0.95)
    for x, y, sc in ((-3.4, 1.6, 1.6), (0.2, 2.6, 2.0), (3.8, 1.4, 1.5),
                     (-1.8, -1.8, 1.2), (2.6, -2.4, 1.35)):
        ball("ReefRock", (x, y, 0.55 * sc), (sc, sc * 0.8, sc * 0.62), rock,
             seg=20, rings=12)
    # Branching corals in many colours.
    cols = [(0.96, 0.52, 0.45), (0.98, 0.68, 0.32), (0.72, 0.48, 0.94),
            (0.95, 0.58, 0.76), (0.36, 0.82, 0.74)]
    for ci, (x, y) in enumerate(((-3.6, 0.6), (-0.9, 2.2), (2.2, 2.9),
                                 (4.4, 0.2), (-2.6, -2.9), (1.4, -3.3))):
        col = cols[ci % len(cols)]
        coral_m = mat("Coral", col, roughness=0.85)
        for j in range(6):
            a = j * math.pi / 3 + ci
            limb("CoralBranch", (x, y, 0.55),
                 (x + 0.85 * math.cos(a), y + 0.85 * math.sin(a),
                  1.85 + (j % 3) * 0.45), 0.17, coral_m, r2=0.07, seg=10)
            ball("CoralTip", (x + 0.88 * math.cos(a), y + 0.88 * math.sin(a),
                              1.92 + (j % 3) * 0.45), 0.14, coral_m, seg=12,
                 rings=8)
    # Sea fans, anemones, starfish, shells.
    for x, y, col in ((-5.2, -0.8, (0.95, 0.60, 0.78)),
                      (5.6, 2.8, (0.62, 0.48, 0.94))):
        fan = ball("SeaFan", (x, y, 1.65), (1.05, 0.10, 1.25),
                   mat("SeaFan", col, roughness=0.9, alpha=0.85), seg=22,
                   rings=13)
        fan.rotation_euler = (0, 0, 0.35)
    for x, y in ((-1.4, -0.6), (3.4, -1.2)):
        cyl("AnemoneBase", (x, y, 0.65), 0.55, 0.75,
            mat("Anemone", (0.55, 0.42, 0.90), roughness=0.85), r_top=0.68,
            seg=20)
        for j in range(10):
            a = j * math.pi / 5
            limb("AnemoneTentacle", (x, y, 1.0),
                 (x + 0.62 * math.cos(a), y + 0.62 * math.sin(a), 1.55),
                 0.07, mat("AnemoneTip", (0.78, 0.62, 1.0), roughness=0.85),
                 r2=0.035, seg=8)
    # Tropical fish school (bobbing).
    fish_cols = [(0.98, 0.68, 0.26), (0.30, 0.66, 0.95), (0.95, 0.48, 0.62),
                 (0.42, 0.86, 0.55)]
    for i in range(8):
        x = -4.6 + i * 1.25
        y = -3.9 + (i % 3) * 0.9
        z = 2.7 + (i % 4) * 0.55
        fish = ball("ReefFish", (x, y, z), (0.55, 0.20, 0.32),
                    mat("FishBody", fish_cols[i % 4], roughness=0.6),
                    seg=18, rings=11)
        _triangle_plate("FishTail", (x - 0.72, y, z), 0.55, 0.62, 0.07,
                        mat("FishTail", fish_cols[i % 4], roughness=0.65),
                        rot=(0, 0, math.pi))
        ball("FishEye", (x + 0.38, y - 0.18, z + 0.10), 0.07,
             mat("EyeDark", (0.08, 0.08, 0.10), roughness=0.4), seg=10,
             rings=7)
        _anim_bob(fish, 0.14)
    for i in range(9):
        bubble = ball("Bubble", (-5.5 + i * 1.35, 3.9 - (i % 3), 3.2 +
                                 (i % 4) * 0.8), 0.16 + (i % 3) * 0.07,
                      mat("BubbleGlass", (0.80, 0.93, 0.98), roughness=0.05,
                          alpha=0.35), seg=14, rings=9)
        _anim_bob(bubble, 0.25)


def _build_canyon():
    ground_disc(10.0, mat("CanyonGround", (0.88, 0.70, 0.48), roughness=1.0),
                "GroundCanyon")
    layers = [(0.82, 0.52, 0.34), (0.76, 0.44, 0.30), (0.88, 0.62, 0.40),
              (0.70, 0.40, 0.30), (0.84, 0.58, 0.38)]
    # Layered mesas on both sides of a river gorge.
    for side in (-1, 1):
        for i, col in enumerate(layers):
            w = 6.8 - i * 0.55
            box("CanyonLayer", (side * (4.9 - i * 0.28), 1.2, 0.75 + i * 1.05),
                (w, 11.5 - i * 0.7, 1.12),
                mat("CanyonRock", col, roughness=1.0), bevel=0.14)
        cone("CanyonSpire", (side * 6.4, 4.6, 4.6), 1.15, 5.6,
             mat("SpireRock", layers[1], roughness=1.0), seg=9)
        cone("CanyonSpire2", (side * 5.6, -3.9, 3.4), 0.9, 4.2,
             mat("SpireRock2", layers[3], roughness=1.0), seg=9)
    box("CanyonRiver", (0, 0.4, 0.16), (2.7, 15.0, 0.22),
        mat("RiverWater", (0.18, 0.56, 0.78), roughness=0.12, alpha=0.94))
    for i in range(6):
        wave = torus("RiverFoam", (0, -5.8 + i * 2.3, 0.32), 0.62, 0.06,
                     mat("Foam", (0.94, 0.97, 0.98), roughness=0.5),
                     major=24, minor=6)
        _anim_pulse(wave, 0.09)
    # Rope bridge across the gorge.
    for sy in (-0.75, 0.75):
        limb("BridgeRope", (-3.6, sy - 0.6, 4.55), (0, sy - 0.6, 4.05), 0.05,
             mat("RopeBrown", (0.55, 0.42, 0.28), roughness=0.95), seg=8)
        limb("BridgeRope", (0, sy - 0.6, 4.05), (3.6, sy - 0.6, 4.55), 0.05,
             mat("RopeBrown", (0.55, 0.42, 0.28), roughness=0.95), seg=8)
    for i in range(11):
        x = -3.3 + i * 0.66
        z = 4.42 - 0.42 * math.cos(i * math.pi / 10 - math.pi / 2) ** 2 \
            if False else 4.05 + 0.38 * ((i - 5) / 5.0) ** 2
        box("BridgePlank", (x, -0.6, z), (0.52, 1.65, 0.10),
            mat("PlankWood", WOOD, roughness=0.85), bevel=0.02)
    # Cacti, eagle, sun.
    cactus = mat("Cactus", (0.30, 0.62, 0.40), roughness=0.9)
    for x, y, sc in ((-6.8, -4.6, 1.0), (6.9, -4.4, 0.85), (-7.2, 3.8, 0.8)):
        cyl("CactusTrunk", (x, y, 1.15 * sc), 0.34 * sc, 2.3 * sc, cactus,
            seg=16)
        ball("CactusTop", (x, y, 2.32 * sc), 0.34 * sc, cactus, seg=16,
             rings=10)
        for sx in (-1, 1):
            limb("CactusArm", (x + sx * 0.34 * sc, y, 1.55 * sc),
                 (x + sx * 0.78 * sc, y, 1.55 * sc), 0.16 * sc, cactus,
                 seg=11)
            limb("CactusArmUp", (x + sx * 0.78 * sc, y, 1.55 * sc),
                 (x + sx * 0.78 * sc, y, 2.15 * sc), 0.16 * sc, cactus,
                 seg=11)
    eagle = ball("EagleBody", (1.8, -1.8, 7.6), (0.55, 0.30, 0.30),
                 mat("EagleBrown", (0.38, 0.28, 0.20), roughness=0.9),
                 seg=18, rings=11)
    for sx in (-1, 1):
        wing = ball("EagleWing", (1.8 + sx * 1.05, -1.8, 7.75),
                    (1.05, 0.42, 0.10),
                    mat("EagleWing", (0.44, 0.34, 0.26), roughness=0.9),
                    seg=20, rings=12)
        wing.rotation_euler = (0, sx * -0.22, 0)
        _anim_bob(wing, 0.12)
    ball("EagleHead", (2.45, -1.8, 7.72), 0.27,
         mat("EagleWhite", (0.97, 0.96, 0.94), roughness=0.9), seg=16,
         rings=10)
    _anim_bob(eagle, 0.16)
    sun = ball("CanyonSun", (-6.8, 6.2, 8.6), 0.95,
               mat("SunGlow", (1.0, 0.80, 0.46), emission=(1.0, 0.74, 0.38),
                   emission_strength=1.9), seg=24, rings=15)
    _anim_pulse(sun, 0.04)


def _build_bamboo_forest():
    ground_disc(8.8, mat("BambooGround", (0.42, 0.62, 0.40), roughness=1.0),
                "GroundBamboo")
    box("StonePath", (0, -1.2, 0.07), (2.0, 13.0, 0.14),
        mat("PathStone", (0.78, 0.76, 0.70), roughness=0.95))
    for i in range(7):
        cyl("SteppingStone", ((0.35 if i % 2 else -0.35), -5.6 + i * 1.7,
                              0.20), 0.62, 0.16,
            mat("StepStone", (0.66, 0.66, 0.64), roughness=0.95), seg=9)
    bamboo = mat("BambooGreen", (0.42, 0.72, 0.42), roughness=0.65)
    bamboo2 = mat("BambooLight", (0.58, 0.82, 0.48), roughness=0.65)
    leaf = mat("BambooLeaf", (0.30, 0.62, 0.36), roughness=0.95)
    positions = [(-6.4, 3.8, 7.6), (-5.2, 1.2, 8.6), (-6.8, -1.8, 7.2),
                 (-4.4, -4.4, 8.2), (-3.1, 4.9, 9.0), (-2.4, -6.2, 7.8),
                 (6.4, 3.9, 8.4), (5.2, 1.0, 7.4), (6.8, -2.0, 8.8),
                 (4.4, -4.6, 7.6), (3.1, 5.0, 8.9), (2.5, -6.3, 8.1),
                 (-7.6, 0.4, 9.2), (7.6, 0.2, 9.0)]
    for idx, (x, y, h) in enumerate(positions):
        m = bamboo if idx % 2 == 0 else bamboo2
        cyl("BambooStalk", (x, y, h / 2), 0.20, h, m, r_top=0.14, seg=14)
        for j in range(1, 6):
            torus("BambooNode", (x, y, h * j / 6), 0.205, 0.035, bamboo2,
                  major=18, minor=6)
        for j in range(5):
            a = j * 1.35 + idx
            limb("BambooLeaf", (x, y, h - 0.5 - j * 0.55),
                 (x + 1.15 * math.cos(a), y + 1.15 * math.sin(a),
                  h - 0.95 - j * 0.55), 0.13, leaf, r2=0.03, seg=8)
    # Stone lanterns + panda.
    stone = mat("LanternStone", (0.68, 0.68, 0.66), roughness=0.95)
    for x, y in ((-1.9, -3.4), (1.9, 0.6), (-1.9, 3.9)):
        cyl("LanternBase", (x, y, 0.35), 0.42, 0.7, stone, seg=10)
        box("LanternBox", (x, y, 1.05), (0.72, 0.72, 0.62), stone, bevel=0.05)
        box("LanternGlow", (x, y - 0.30, 1.05), (0.44, 0.16, 0.40),
            mat("LanternWarm", (1.0, 0.86, 0.58), emission=(1.0, 0.82, 0.50),
                emission_strength=1.5))
        cone("LanternRoof", (x, y, 1.62), 0.72, 0.55, stone, seg=4)
    white = mat("PandaWhite", (0.97, 0.96, 0.94), roughness=0.95)
    black = mat("PandaBlack", (0.10, 0.10, 0.12), roughness=0.9)
    ball("PandaBody", (3.3, -2.9, 0.95), (0.95, 0.85, 0.95), white, seg=26,
         rings=17)
    ball("PandaHead", (3.3, -3.55, 2.05), 0.78, white, seg=26, rings=17)
    for sx in (-1, 1):
        ball("PandaEar", (3.3 + sx * 0.58, -3.45, 2.72), 0.30, black, seg=16,
             rings=10)
        ball("PandaEyePatch", (3.3 + sx * 0.34, -4.22, 2.18),
             (0.20, 0.10, 0.28), black, seg=16, rings=10)
        ball("PandaEye", (3.3 + sx * 0.34, -4.30, 2.22), 0.09,
             mat("EyeWhite", (0.99, 0.99, 0.99), roughness=0.4), seg=12,
             rings=8)
        limb("PandaArm", (3.3 + sx * 0.85, -3.35, 1.45),
             (3.3 + sx * 1.25, -3.85, 0.75), 0.26, black, r2=0.20, seg=13)
        ball("PandaFoot", (3.3 + sx * 0.62, -3.85, 0.32), (0.36, 0.48, 0.26),
             black, seg=16, rings=10)
    ball("PandaNose", (3.3, -4.32, 1.92), (0.16, 0.10, 0.12), black, seg=13,
         rings=8)
    limb("PandaBamboo", (4.35, -3.9, 0.55), (4.75, -4.05, 2.35), 0.11,
         bamboo, seg=11)
    for j in range(4):
        a = j * 1.6
        limb("PandaLeaf", (4.75, -4.05, 2.3),
             (4.75 + 0.75 * math.cos(a), -4.05 + 0.75 * math.sin(a), 2.75),
             0.11, leaf, r2=0.03, seg=8)


def _build_sunflower_field():
    ground_disc(9.6, mat("FieldGround", (0.50, 0.70, 0.42), roughness=1.0),
                "GroundSunflower")
    box("DirtPath", (0, -3.4, 0.06), (2.2, 12.0, 0.12),
        mat("DirtPath", (0.78, 0.62, 0.42), roughness=1.0))
    stem_m = mat("StemGreen", (0.32, 0.62, 0.36), roughness=0.95)
    petal_m = mat("PetalGold", (0.98, 0.76, 0.24), roughness=0.85)
    center_m = mat("CenterBrown", (0.42, 0.28, 0.16), roughness=0.95)
    spots = []
    for row in range(4):
        for col in range(5):
            x = -6.4 + col * 3.2 + (0.7 if row % 2 else -0.4)
            y = 4.6 - row * 2.7
            if abs(x) < 1.7 and y < 0.5:
                continue
            spots.append((x, y, 2.5 + ((row + col) % 3) * 0.45))
    for x, y, h in spots:
        limb("SunflowerStem", (x, y, 0), (x, y - 0.25, h), 0.09, stem_m,
             r2=0.06, seg=10)
        for sx in (-1, 1):
            leaf = ball("SunflowerLeaf", (x + sx * 0.55, y - 0.1, h * 0.48),
                        (0.62, 0.34, 0.10), stem_m, seg=16, rings=10)
            leaf.rotation_euler = (0, sx * -0.5, sx * 0.4)
        for i in range(12):
            a = i * math.pi / 6
            ball("SunflowerPetal",
                 (x + 0.72 * math.cos(a), y - 0.38, h + 0.72 * math.sin(a)),
                 (0.34, 0.10, 0.20), petal_m, seg=13, rings=8)
        cyl("SunflowerCenter", (x, y - 0.42, h), 0.52, 0.20, center_m,
            rot=(math.pi / 2, 0, 0), seg=24)
        for i in range(7):
            a = i * 2.4
            ball("Seed", (x + 0.30 * math.cos(a), y - 0.54,
                          h + 0.30 * math.sin(a)), 0.07,
                 mat("SeedDark", (0.26, 0.18, 0.12), roughness=0.9), seg=9,
                 rings=6)
    # Windmill silhouette + fence + bees.
    tower = mat("WindmillWood", WOOD, roughness=0.85)
    cyl("WindmillTower", (-6.9, 5.4, 2.4), 1.05, 4.8, tower, r_top=0.75,
        seg=16)
    cone("WindmillRoof", (-6.9, 5.4, 5.45), 1.15, 1.35,
         mat("WindmillRoof", (0.72, 0.36, 0.30), roughness=0.8), seg=16)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        blade = box("WindmillBlade",
                    (-6.9 + 1.55 * math.cos(a), 4.35, 4.85 + 1.55 *
                     math.sin(a)), (0.55, 0.08, 2.9),
                    mat("BladeCream", (0.96, 0.92, 0.84), roughness=0.85),
                    bevel=0.03)
        blade.rotation_euler = (a, 0, 0)
        _anim_bob(blade, 0.05)
    for i in range(7):
        x = -6.0 + i * 2.0
        if abs(x) < 1.4:
            continue
        box("FencePost", (x, -6.3, 0.62), (0.18, 0.18, 1.25), tower)
    box("FenceRail", (0, -6.3, 0.95), (13.4, 0.12, 0.18), tower)
    box("FenceRailLow", (0, -6.3, 0.45), (13.4, 0.12, 0.18), tower)
    for i, (x, y, z) in enumerate(((-2.8, -1.6, 3.6), (2.4, 0.8, 4.1),
                                   (0.4, -4.4, 3.2))):
        bee = ball("BeeBody", (x, y, z), (0.34, 0.26, 0.26),
                   mat("BeeGold", (0.97, 0.76, 0.28), roughness=0.8),
                   seg=16, rings=10)
        for sx in (-1, 1):
            wing = ball("BeeWing", (x + sx * 0.30, y, z + 0.30),
                        (0.34, 0.20, 0.06),
                        mat("WingGlass", (0.88, 0.94, 0.98), roughness=0.15,
                            alpha=0.45), seg=14, rings=8)
            _anim_bob(wing, 0.07)
        _anim_bob(bee, 0.12)
    sun = ball("FieldSun", (7.2, 6.4, 8.8), 1.0,
               mat("SunGlow", (1.0, 0.82, 0.46), emission=(1.0, 0.76, 0.38),
                   emission_strength=1.9), seg=24, rings=15)
    _anim_pulse(sun, 0.04)


def _build_ice_cave():
    ground_disc(8.8, mat("CaveSnow", (0.90, 0.94, 0.98), roughness=0.9),
                "GroundIceCave")
    ice = mat("CaveIce", (0.62, 0.84, 0.96), roughness=0.18, alpha=0.82)
    ice2 = mat("CaveIceDeep", (0.42, 0.70, 0.92), roughness=0.22, alpha=0.88)
    rock = mat("CaveRock", (0.48, 0.52, 0.60), roughness=0.95)
    # Cave arch: ring of ice blocks + back wall glow.
    for i in range(11):
        a = math.pi * i / 10
        x, z = 5.6 * math.cos(a), 0.6 + 5.2 * math.sin(a)
        block = box("CaveArchBlock", (x, 2.6, z), (1.85, 2.6, 1.85),
                    ice if i % 2 == 0 else ice2, bevel=0.22, subdiv=1)
        block.rotation_euler = (0, 0, a - math.pi / 2)
    box("CaveBackGlow", (0, 4.4, 3.1), (8.6, 0.5, 6.4),
        mat("BackGlow", (0.55, 0.82, 0.98), emission=(0.42, 0.74, 0.98),
            emission_strength=0.85, alpha=0.9), bevel=0.3)
    for sx in (-6.3, 6.3):
        ball("CaveSideRock", (sx, 1.2, 1.5), (1.9, 2.6, 2.4), rock, seg=20,
             rings=12)
        ball("CaveSnowCap", (sx, 1.2, 3.6), (1.7, 2.3, 0.8),
             mat("SnowCap", (0.97, 0.98, 1.0), roughness=0.95), seg=20,
             rings=12)
    # Stalactites + stalagmites + crystals.
    for i, (x, h) in enumerate(((-3.8, 2.2), (-2.2, 3.0), (-0.6, 2.5),
                                (1.1, 3.3), (2.8, 2.4), (4.2, 1.9))):
        cone("Stalactite", (x, 1.9, 6.1 - h / 2), 0.42, h, ice, seg=13)
        cone("Stalagmite", (x + 0.7, 0.4, h * 0.32), 0.48, h * 0.65, ice2,
             seg=13)
    for x, y, col in ((-3.4, -2.2, (0.45, 0.85, 1.0)),
                      (3.6, -2.5, (0.72, 0.52, 1.0)),
                      (0.4, 2.9, (0.45, 0.95, 0.80))):
        for j in range(4):
            crystal = cone("IceCrystal",
                           (x + (j - 1.5) * 0.42, y, 0.85 + (j % 2) * 0.4),
                           0.30, 1.7 + (j % 3) * 0.5,
                           mat("CrystalGlow", col, roughness=0.15,
                               emission=col, emission_strength=1.2,
                               alpha=0.92), seg=6)
            crystal.rotation_euler = (0, (j - 1.5) * 0.16, 0)
            _anim_pulse(crystal, 0.03)
    # Frozen lake + penguins + aurora ribbons.
    cyl("FrozenLake", (0, -3.6, 0.14), 3.4, 0.22,
        mat("LakeIce", (0.72, 0.90, 0.98), roughness=0.08, alpha=0.9), seg=36)
    for i in range(5):
        box("IceCrack", (-1.8 + i * 0.9, -3.6 + (i % 2) * 0.8 - 0.4, 0.27),
            (1.15, 0.07, 0.03), mat("CrackWhite", (0.98, 0.99, 1.0),
                                    roughness=0.6), rot=(0, 0, i * 0.7))
    for x, sc in ((-1.5, 0.85), (0.7, 0.65), (2.2, 0.95)):
        ball("PenguinBody", (x, -3.5, 0.85 * sc), (0.55 * sc, 0.48 * sc,
                                                  0.85 * sc),
             mat("PenguinBlack", (0.12, 0.13, 0.18), roughness=0.85),
             seg=20, rings=13)
        ball("PenguinBelly", (x, -3.92 * sc - 0.1, 0.78 * sc),
             (0.40 * sc, 0.24 * sc, 0.62 * sc),
             mat("PenguinWhite", (0.98, 0.98, 0.97), roughness=0.9),
             seg=18, rings=11)
        cone("PenguinBeak", (x, -4.15 * sc - 0.1, 1.55 * sc), 0.16 * sc,
             0.42 * sc, mat("BeakOrange", (0.96, 0.60, 0.24), roughness=0.7),
             rot=(-math.pi / 2, 0, 0), seg=12)
    for i, col in enumerate(((0.40, 0.95, 0.62), (0.45, 0.70, 1.0),
                             (0.72, 0.50, 1.0))):
        ribbon = box("AuroraRibbon", (-2.5 + i * 2.5, 6.8, 9.2 - i * 0.7),
                     (6.5, 0.14, 1.15),
                     mat("Aurora", col, emission=col, emission_strength=1.1,
                         alpha=0.55), bevel=0.3)
        ribbon.rotation_euler = (0, 0, -0.18 + i * 0.14)
        _anim_bob(ribbon, 0.12)


def _build_logo_star():
    gold = _logo_base("STAR", accent=(0.97, 0.76, 0.30))
    # Five-point star from cones + centre sphere.
    centre = (0, 0.35, 3.05)
    for i in range(5):
        a = math.pi / 2 + i * 2 * math.pi / 5
        tip = (centre[0] + 1.25 * math.cos(a), 0.35,
               centre[2] + 1.25 * math.sin(a))
        limb("StarPoint", centre, tip, 0.34, gold, r2=0.05, seg=12)
    ball("StarCentre", centre, (0.52, 0.30, 0.52), gold, seg=22, rings=14)
    star = ball("StarGlowCore", (0, 0.12, 3.05), 0.26,
                mat("StarGlow", (1.0, 0.88, 0.52), emission=(1.0, 0.82, 0.42),
                    emission_strength=1.8), seg=18, rings=11)
    _anim_pulse(star, 0.10)
    _anim_spin(star)


def _build_logo_wave():
    accent = (0.28, 0.72, 0.92)
    _logo_base("WAVE", accent=accent)
    wave_m = mat("WaveBlue", accent, metallic=0.35, roughness=0.3,
                 emission=accent, emission_strength=0.55)
    for row, (z, amp, col) in enumerate(((3.55, 0.42, accent),
                                         (2.95, 0.34, (0.42, 0.86, 0.82)),
                                         (2.42, 0.26, (0.97, 0.94, 0.88)))):
        m = mat("WaveRow", col, metallic=0.3, roughness=0.35, emission=col,
                emission_strength=0.45)
        prev = None
        for i in range(17):
            x = -2.3 + i * 0.29
            zz = z + amp * math.sin(i * math.pi / 4 + row)
            if prev is not None:
                limb("WaveStroke", prev, (x, 0.30, zz), 0.13 - row * 0.02, m,
                     seg=10)
            prev = (x, 0.30, zz)
    drop = ball("WaveDrop", (1.85, 0.28, 4.15), (0.30, 0.22, 0.42), wave_m,
                seg=18, rings=11)
    cone("WaveDropTip", (1.85, 0.28, 4.62), 0.24, 0.55, wave_m, seg=16)
    _anim_bob(drop, 0.10)


def _build_logo_bolt():
    accent = (0.98, 0.78, 0.26)
    gold = _logo_base("BOLT", accent=accent)
    bolt_m = mat("BoltGold", accent, metallic=0.55, roughness=0.28,
                 emission=accent, emission_strength=0.85)
    # Lightning bolt from two slanted plates.
    upper = box("BoltUpper", (0.28, 0.32, 3.65), (0.85, 0.30, 2.15), bolt_m,
                bevel=0.08)
    upper.rotation_euler = (0, 0.42, 0)
    lower = box("BoltLower", (-0.30, 0.32, 2.35), (0.78, 0.30, 1.95), bolt_m,
                bevel=0.08)
    lower.rotation_euler = (0, 0.42, 0)
    mid = box("BoltMid", (0.02, 0.32, 3.02), (1.55, 0.32, 0.62), bolt_m,
              bevel=0.08)
    mid.rotation_euler = (0, 0, -0.18)
    ring = torus("BoltRing", (0, 0.42, 3.05), 1.72, 0.09, gold,
                 major=48, minor=8)
    _anim_spin(ring, axis="Y")
    for i in range(8):
        a = i * math.pi / 4
        spark = ball("BoltSpark", (2.15 * math.cos(a), 0.30,
                                   3.05 + 2.15 * math.sin(a)), 0.11,
                     mat("SparkGlow", (1.0, 0.88, 0.52),
                         emission=(1.0, 0.82, 0.42), emission_strength=1.7),
                     seg=12, rings=8)
        _anim_pulse(spark, 0.16)



# ======================================================= v21 new scenes
def _build_abu_simbel():
    stone = mat("SimbelStone", (0.82, 0.68, 0.48), roughness=0.95)
    stone2 = mat("SimbelStone2", (0.72, 0.57, 0.39), roughness=0.95)
    gold = mat("SimbelGold", GOLD, metallic=0.85, roughness=0.32)
    ground_disc(9.6, mat("SimbelGround", (0.86, 0.73, 0.52), roughness=1.0),
                "GroundSimbel")
    # Cliff facade the temple is carved into.
    box("Cliff", (0, 3.4, 3.4), (13.5, 3.2, 6.8), stone2, bevel=0.18)
    box("Facade", (0, 1.55, 3.1), (11.6, 0.7, 6.2), stone, bevel=0.10)
    prism("FacadeTop", (0, 1.55, 6.55), 11.6, 1.1, 0.9, stone2)
    # Four seated colossi: throne, legs, torso, head, nemes headdress.
    for i, x in enumerate((-4.35, -1.55, 1.55, 4.35)):
        box("Throne", (x, 0.55, 1.15), (2.0, 1.7, 2.3), stone2, bevel=0.07)
        box("ColossusLegs", (x, -0.45, 0.95), (1.55, 0.85, 1.9), stone,
            bevel=0.10)
        box("ColossusTorso", (x, 0.75, 3.15), (1.7, 1.05, 2.5), stone,
            bevel=0.14)
        for sx in (-0.95, 0.95):
            limb("ColossusArm", (x + sx, 0.55, 4.05), (x + sx, -0.35, 2.15),
                 0.30, stone, r2=0.26, seg=12)
        ball("ColossusHead", (x, 0.72, 4.95), (0.62, 0.58, 0.72), stone,
             seg=20, rings=13)
        box("Nemes", (x, 1.02, 5.05), (1.55, 0.55, 1.35), stone2, bevel=0.08)
        box("NemesBand", (x, 0.22, 5.42), (1.30, 0.16, 0.30), gold)
        cyl("Beard", (x, 0.18, 4.35), 0.13, 0.65, stone2, seg=10)
    # Central doorway + sun disc above it.
    box("TempleDoor", (0, 1.05, 1.55), (1.25, 0.35, 3.1),
        mat("DoorDark", (0.16, 0.12, 0.09), roughness=0.95))
    disc = cyl("SunDisc", (0, 1.0, 5.55), 0.62, 0.18, gold,
               rot=(1.5708, 0, 0), seg=24)
    _anim_pulse(disc, 0.06)
    for sx in (-6.2, 6.2):
        _palm(sx, -2.6, 1.05, mat("PalmTrunk", (0.55, 0.42, 0.28),
                                  roughness=0.95),
              mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9),
              name="SimbelPalm")
    box("NubiaLake", (0, -6.6, 0.05), (16.0, 2.8, 0.1),
        mat("LakeWater", (0.13, 0.46, 0.70), roughness=0.12, alpha=0.94))


def _build_qaitbay_citadel():
    stone = mat("QaitbayStone", (0.84, 0.75, 0.60), roughness=0.95)
    stone2 = mat("QaitbayStone2", (0.73, 0.63, 0.48), roughness=0.95)
    dome_m = mat("QaitbayDome", (0.40, 0.62, 0.62), metallic=0.3,
                 roughness=0.45)
    ground_disc(9.8, mat("QaitbayGround", (0.78, 0.72, 0.60), roughness=1.0),
                "GroundQaitbay")
    box("SeaFront", (0, -6.9, 0.05), (17.0, 3.0, 0.1),
        mat("MedSea", (0.11, 0.45, 0.70), roughness=0.12, alpha=0.94))
    # Outer walls + corner towers on the harbour edge.
    box("WallFront", (0, -3.6, 1.9), (11.4, 0.9, 3.8), stone, bevel=0.07)
    box("WallBack", (0, 4.4, 1.9), (11.4, 0.9, 3.8), stone, bevel=0.07)
    for sx in (-5.45, 5.45):
        box("WallSide", (sx, 0.4, 1.9), (0.9, 8.8, 3.8), stone, bevel=0.07)
    for i in range(13):
        box("CrenelQ", (-5.0 + i * 0.84, -3.6, 4.05), (0.44, 0.7, 0.5),
            stone2)
    for sx, sy in ((-5.45, -3.6), (5.45, -3.6), (-5.45, 4.4), (5.45, 4.4)):
        cyl("CornerTower", (sx, sy, 2.6), 1.12, 5.2, stone, seg=18)
        cone("TowerCap", (sx, sy, 5.75), 1.28, 1.15, dome_m, seg=18)
    # Central keep with dome + minaret-like tower.
    box("Keep", (0, 0.7, 3.0), (5.6, 4.6, 6.0), stone, bevel=0.10)
    box("KeepTrim", (0, -1.68, 5.55), (5.9, 0.18, 0.42), stone2)
    ball("KeepDome", (0, 0.7, 6.55), (2.0, 2.0, 1.55), dome_m,
         seg=26, rings=15)
    ball("KeepFinial", (0, 0.7, 8.35), 0.20,
         mat("QaitbayGold", GOLD, metallic=0.9, roughness=0.3),
         seg=14, rings=9)
    cyl("MinaretQ", (3.9, 2.6, 4.6), 0.48, 9.2, stone, r_top=0.36, seg=16)
    cyl("MinaretBalconyQ", (3.9, 2.6, 8.15), 0.70, 0.34, stone2, seg=16)
    cone("MinaretCapQ", (3.9, 2.6, 9.45), 0.62, 1.9, dome_m, seg=16)
    for x in (-1.8, 0, 1.8):
        box("KeepWindow", (x, -1.68, 3.9), (0.72, 0.12, 1.25),
            mat("WindowGlowQ", (0.55, 0.78, 0.95), roughness=0.15,
                emission=(0.45, 0.70, 0.95), emission_strength=0.55))
    box("GateQ", (0, -4.12, 1.45), (1.8, 0.22, 2.9),
        mat("GateDarkQ", (0.22, 0.16, 0.11), roughness=0.9), bevel=0.05)
    for x, y in ((-7.6, -4.6), (7.7, -4.4)):
        _palm(x, y, 1.0, mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95),
              mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9),
              name="QaitbayPalm")


def _build_aswan_dam():
    concrete = mat("DamConcrete", (0.76, 0.75, 0.72), roughness=0.9)
    concrete2 = mat("DamConcrete2", (0.62, 0.62, 0.60), roughness=0.92)
    ground_disc(10.4, mat("DamGround", (0.84, 0.72, 0.52), roughness=1.0),
                "GroundDam")
    # Curved dam wall from angled segments.
    for i in range(9):
        x = -8.0 + i * 2.0
        y = 1.8 - 0.16 * (i - 4) ** 2 * 0.28
        seg = box("DamWall", (x, y, 2.3), (2.15, 1.7, 4.6), concrete,
                  bevel=0.06)
        seg.rotation_euler = (0, 0, (i - 4) * -0.055)
        box("DamRoad", (x, y, 4.72), (2.15, 1.9, 0.22), concrete2)
    # Spillway gates + falling water sheets.
    water = mat("SpillWater", (0.42, 0.78, 0.96), roughness=0.10, alpha=0.82)
    for i, x in enumerate((-6.0, -3.0, 0.0, 3.0, 6.0)):
        box("GateFrame", (x, 0.75, 3.55), (1.7, 0.35, 1.7), concrete2,
            bevel=0.04)
        sheet = box("WaterSheet", (x, -0.55, 1.85), (1.45, 0.16, 3.5), water)
        sheet.rotation_euler = (0.30, 0, 0)
        ball("Foam", (x, -1.55, 0.28), (0.95, 0.65, 0.30),
             mat("FoamWhite", (0.96, 0.98, 0.99), roughness=0.9),
             seg=16, rings=9)
    # Reservoir behind, river in front.
    box("Reservoir", (0, 6.4, 3.55), (17.5, 4.6, 0.16),
        mat("LakeNasser", (0.12, 0.48, 0.72), roughness=0.10, alpha=0.95))
    box("River", (0, -5.6, 0.10), (17.5, 5.4, 0.16),
        mat("NileRiver", (0.14, 0.50, 0.72), roughness=0.10, alpha=0.95))
    # Powerhouse + pylons with cables.
    box("Powerhouse", (-4.6, -2.9, 1.05), (5.6, 2.2, 2.1), concrete,
        bevel=0.08)
    for i in range(5):
        box("PowerWindow", (-6.7 + i * 1.05, -4.05, 1.35), (0.68, 0.1, 0.9),
            mat("PowerGlow", (0.65, 0.85, 0.98), roughness=0.15,
                emission=(0.55, 0.80, 1.0), emission_strength=0.7))
    steel = mat("PylonSteel", (0.38, 0.40, 0.44), metallic=0.8, roughness=0.4)
    for x in (-7.6, 7.6):
        for sx in (-0.55, 0.55):
            limb("PylonLeg", (x + sx, 4.9, 4.6), (x + sx * 0.35, 4.9, 8.6),
                 0.09, steel, seg=8)
        box("PylonArm", (x, 4.9, 8.35), (2.6, 0.14, 0.14), steel)
    for dz in (0.0, -0.45):
        limb("Cable", (-8.9, 4.9, 8.35 + dz), (0, 4.9, 7.55 + dz), 0.035,
             steel, seg=6)
        limb("Cable", (0, 4.9, 7.55 + dz), (8.9, 4.9, 8.35 + dz), 0.035,
             steel, seg=6)
    # Lotus tower monument beside the dam.
    cyl("LotusStem", (6.4, -3.4, 2.4), 0.34, 4.8, concrete, r_top=0.52,
        seg=14)
    for i in range(5):
        a = i * 2 * math.pi / 5
        petal = ball("LotusPetal",
                     (6.4 + 0.85 * math.cos(a), -3.4 + 0.85 * math.sin(a),
                      5.35), (0.52, 0.52, 1.05), concrete, seg=14, rings=9)
        petal.rotation_euler = (0.5 * math.sin(a), -0.5 * math.cos(a), 0)


def _build_petra_treasury():
    rock = mat("PetraRock", (0.78, 0.55, 0.40), roughness=0.95)
    rock2 = mat("PetraRock2", (0.66, 0.44, 0.32), roughness=0.95)
    carved = mat("PetraCarved", (0.86, 0.66, 0.48), roughness=0.92)
    ground_disc(9.4, mat("PetraGround", (0.84, 0.68, 0.50), roughness=1.0),
                "GroundPetra")
    # Canyon walls closing in on both sides.
    for sx, rz in ((-6.4, 0.28), (6.4, -0.28)):
        wall = box("CanyonWall", (sx, 0.6, 4.4), (3.4, 11.0, 8.8), rock2,
                   bevel=0.22)
        wall.rotation_euler = (0, 0, rz)
        wall2 = box("CanyonWallTop", (sx * 1.12, 2.4, 7.6),
                    (3.0, 8.0, 3.6), rock, bevel=0.2)
        wall2.rotation_euler = (0, 0, rz * 1.3)
    box("CliffBack", (0, 4.2, 4.6), (10.6, 2.6, 9.2), rock, bevel=0.18)
    # Two-storey carved facade.
    box("FacadeLow", (0, 2.75, 2.55), (7.6, 0.55, 5.1), carved, bevel=0.06)
    box("FacadeHigh", (0, 2.85, 6.35), (7.0, 0.5, 2.7), carved, bevel=0.06)
    prism("Pediment", (0, 2.75, 5.55), 8.0, 1.0, 1.0, carved)
    for x in (-3.25, -2.05, -0.85, 0.85, 2.05, 3.25):
        cyl("PetraColumn", (x, 2.25, 2.45), 0.34, 4.9, carved, seg=14)
        box("ColumnCap", (x, 2.25, 4.98), (0.85, 0.7, 0.3), rock2)
    for x in (-2.9, -1.45, 1.45, 2.9):
        cyl("PetraColumnTop", (x, 2.38, 6.35), 0.28, 2.6, carved, seg=12)
    # Central tholos + urn.
    cyl("Tholos", (0, 2.30, 6.45), 1.05, 2.5, carved, seg=20)
    cone("TholosRoof", (0, 2.30, 8.15), 1.25, 1.0, rock2, seg=20)
    urn = ball("Urn", (0, 2.30, 8.95), (0.42, 0.42, 0.58), carved,
               seg=16, rings=10)
    _anim_pulse(urn, 0.05)
    box("PetraDoor", (0, 2.42, 1.65), (1.35, 0.3, 3.3),
        mat("PetraDark", (0.15, 0.10, 0.08), roughness=0.95))
    for x in (-2.45, 2.45):
        box("Niche", (x, 2.42, 2.9), (0.95, 0.25, 1.9), rock2, bevel=0.05)
        ball("NicheFigure", (x, 2.22, 3.05), (0.34, 0.26, 0.72), carved,
             seg=14, rings=9)
    for x, z in ((-4.6, 0.5), (4.8, 0.42), (-3.9, 0.34), (4.1, 0.3)):
        ball("FallenRock", (x, -3.4, z), (z * 1.6, z * 1.3, z), rock2,
             seg=12, rings=8)


def _build_burj_khalifa():
    glass = mat("KhalifaGlass", (0.55, 0.78, 0.94), metallic=0.35,
                roughness=0.16, alpha=0.92)
    glass2 = mat("KhalifaGlass2", (0.38, 0.62, 0.84), metallic=0.35,
                 roughness=0.2, alpha=0.92)
    steel = mat("KhalifaSteel", (0.82, 0.84, 0.87), metallic=0.9,
                roughness=0.28)
    ground_disc(9.2, mat("KhalifaGround", (0.80, 0.76, 0.68), roughness=1.0),
                "GroundKhalifa")
    cyl("FountainLake", (0, -4.9, 0.10), 3.9, 0.2,
        mat("FountainWater", (0.16, 0.55, 0.78), roughness=0.10, alpha=0.94),
        seg=36)
    # Stepped tapering tiers, three-lobed feel via offset wings.
    tiers = ((2.55, 2.6), (2.25, 2.4), (1.95, 2.3), (1.66, 2.2),
             (1.38, 2.1), (1.12, 2.0), (0.88, 1.9), (0.66, 1.8),
             (0.46, 1.7))
    z = 0.0
    for i, (r, h) in enumerate(tiers):
        cyl("KhalifaTier", (0, 0.8, z + h / 2), r, h,
            glass if i % 2 == 0 else glass2, r_top=r * 0.88, seg=18)
        for a in (0.5, 2.6, 4.7):
            cyl("KhalifaWing",
                (r * 0.95 * math.cos(a), 0.8 + r * 0.95 * math.sin(a),
                 z + h / 2), r * 0.42, h * 0.96,
                glass2 if i % 2 == 0 else glass, r_top=r * 0.36, seg=12)
        torus("TierRing", (0, 0.8, z + h), r * 0.90, 0.045, steel,
              major=30, minor=6)
        z += h
    cyl("Spire", (0, 0.8, z + 1.5), 0.30, 3.0, steel, r_top=0.03, seg=12)
    beacon = ball("SpireBeacon", (0, 0.8, z + 3.15), 0.17,
                  mat("BeaconRed", (1.0, 0.32, 0.30), emission=(1.0, 0.25, 0.22),
                      emission_strength=2.2), seg=14, rings=9)
    _anim_pulse(beacon, 0.25)
    # Fountain jets + podium mall + palms.
    jet_m = mat("JetWater", (0.78, 0.92, 1.0), roughness=0.1, alpha=0.75)
    for i in range(9):
        a = i * 2 * math.pi / 9
        x, y = 2.5 * math.cos(a), -4.9 + 2.5 * math.sin(a)
        limb("FountainJet", (x, y, 0.2), (x * 0.45, -4.9 + (y + 4.9) * 0.45,
                                          1.65), 0.07, jet_m, r2=0.045, seg=8)
    box("PodiumMall", (-4.9, 1.8, 0.85), (4.6, 3.4, 1.7),
        mat("MallStone", (0.88, 0.84, 0.76), roughness=0.8), bevel=0.10)
    box("MallGlass", (-4.9, 0.02, 0.95), (4.2, 0.14, 1.25), glass)
    for x, y in ((-6.6, -3.2), (6.6, -3.0), (-5.9, 4.6), (6.1, 4.4)):
        _palm(x, y, 0.95, mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95),
              mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9),
              name="KhalifaPalm")
    _cloud(-6.4, 5.2, 12.6, 0.9, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))
    _cloud(6.6, 5.6, 14.2, 0.75, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))


def _build_home_cinema():
    _room_shell((0.16, 0.16, 0.20), (0.24, 0.18, 0.14))
    dark = mat("CinemaDark", (0.08, 0.08, 0.10), roughness=0.6)
    seat_m = mat("SeatRed", (0.55, 0.16, 0.20), roughness=0.92)
    gold = mat("CinemaGold", GOLD, metallic=0.8, roughness=0.32)
    box("RugCinema", (0, 0.2, 0.03), (5.6, 4.4, 0.05),
        mat("CinemaRug", (0.30, 0.14, 0.18), roughness=1.0), bevel=0.02)
    # Big screen with a glowing scene + gold frame.
    box("ScreenFrame", (0, 3.02, 1.95), (5.3, 0.14, 2.75), dark, bevel=0.04)
    box("Screen", (0, 2.93, 1.95), (5.0, 0.06, 2.45),
        mat("ScreenGlowC", (0.30, 0.55, 0.92), roughness=0.2,
            emission=(0.28, 0.52, 0.95), emission_strength=1.25))
    ball("ScreenSun", (-1.55, 2.88, 2.55), (0.52, 0.05, 0.52),
         mat("ScreenSunM", (1.0, 0.82, 0.42), emission=(1.0, 0.78, 0.35),
             emission_strength=1.4), seg=20, rings=12)
    for x, h in ((-0.4, 1.15), (0.9, 1.5), (2.0, 1.0)):
        cone("ScreenMountain", (x, 2.88, 1.05 + h / 2), 0.95, h,
             mat("ScreenMtn", (0.16, 0.30, 0.52), roughness=0.6,
                 emission=(0.12, 0.26, 0.50), emission_strength=0.5), seg=4)
    box("SoundBar", (0, 2.78, 0.48), (3.4, 0.34, 0.22), dark, bevel=0.05)
    # Two rows of recliners with cup holders.
    for row, (y, z0) in enumerate(((0.55, 0.0), (-1.55, 0.42))):
        if row:
            box("Riser", (0, y, 0.21), (5.6, 1.7, 0.42), dark)
        for x in (-1.95, 0.0, 1.95):
            box("SeatBase", (x, y, z0 + 0.48), (1.55, 1.25, 0.55), seat_m,
                bevel=0.12, subdiv=1)
            back = box("SeatBack", (x, y - 0.62, z0 + 1.05),
                       (1.55, 0.34, 1.25), seat_m, bevel=0.12, subdiv=1)
            back.rotation_euler = (-0.16, 0, 0)
            for sx in (-0.86, 0.86):
                box("SeatArm", (x + sx, y, z0 + 0.78), (0.24, 1.2, 0.42),
                    seat_m, bevel=0.08)
            cyl("CupHolder", (x + 0.86, y + 0.42, z0 + 1.02), 0.11, 0.06,
                gold, seg=14)
            cyl("PopcornCup", (x - 0.86, y + 0.40, z0 + 1.16), 0.13, 0.24,
                mat("PopcornCupM", (0.94, 0.92, 0.88), roughness=0.8),
                r_top=0.16, seg=14)
            ball("Popcorn", (x - 0.86, y + 0.40, z0 + 1.32), 0.15,
                 mat("PopcornM", (0.98, 0.90, 0.68), roughness=1.0),
                 seg=12, rings=8)
    # Projector + wall sconces + speakers.
    box("Projector", (0, -2.85, 3.05), (0.85, 0.95, 0.34), dark, bevel=0.05)
    cyl("ProjectorLens", (0, -2.35, 3.05), 0.15, 0.12,
        mat("LensGlow", (0.85, 0.93, 1.0), emission=(0.75, 0.88, 1.0),
            emission_strength=2.0), rot=(1.5708, 0, 0), seg=16)
    for sx in (-3.35, 3.35):
        box("Speaker", (sx, 2.55, 1.15), (0.42, 0.42, 2.3), dark, bevel=0.05)
        for z in (0.65, 1.25, 1.85):
            cyl("SpeakerCone", (sx, 2.32, z), 0.15, 0.06, gold,
                rot=(1.5708, 0, 0), seg=16)
        ball("Sconce", (sx, 0.4, 2.65), 0.17,
             mat("SconceGlow", (1.0, 0.86, 0.60), emission=(1.0, 0.80, 0.50),
                 emission_strength=1.5), seg=14, rings=9)


def _build_barber_shop():
    _room_shell((0.88, 0.85, 0.79), (0.42, 0.36, 0.30))
    chrome = mat("BarberChrome", (0.88, 0.89, 0.92), metallic=1.0,
                 roughness=0.16)
    leather = mat("BarberLeather", (0.30, 0.19, 0.13), roughness=0.72)
    wood = mat("BarberWood", WOOD_DARK, roughness=0.65)
    box("TileStrip", (0, 0.1, 0.03), (6.6, 4.6, 0.05),
        mat("BarberTile", (0.78, 0.80, 0.78), roughness=0.35), bevel=0.02)
    # Mirror wall with bulbs + counter + tools.
    box("MirrorFrame", (-0.7, 3.02, 2.05), (4.9, 0.14, 2.1), wood, bevel=0.04)
    box("Mirror", (-0.7, 2.93, 2.05), (4.55, 0.06, 1.8),
        mat("MirrorGlass", (0.82, 0.92, 0.97), metallic=0.9, roughness=0.05))
    for i in range(7):
        ball("MirrorBulb", (-2.85 + i * 0.72, 2.88, 3.22), 0.085,
             mat("BulbGlow", (1.0, 0.90, 0.68), emission=(1.0, 0.85, 0.55),
                 emission_strength=1.6), seg=12, rings=8)
    box("Counter", (-0.7, 2.55, 0.95), (4.9, 0.75, 0.12), wood, bevel=0.03)
    for x in (-2.9, 1.5):
        box("CounterLeg", (x, 2.55, 0.45), (0.14, 0.65, 0.9), wood)
    cols = ((0.85, 0.30, 0.30), (0.25, 0.55, 0.88), (0.35, 0.75, 0.45),
            (0.95, 0.72, 0.30), (0.62, 0.42, 0.88))
    for i, col in enumerate(cols):
        cyl("Bottle", (-2.6 + i * 0.55, 2.55, 1.22), 0.11, 0.42,
            mat("Bottle%d" % i, col, roughness=0.3), seg=12)
        cyl("BottleCap", (-2.6 + i * 0.55, 2.55, 1.50), 0.06, 0.14, chrome,
            seg=10)
    box("Clipper", (0.85, 2.45, 1.10), (0.22, 0.42, 0.16), chrome, bevel=0.04)
    # Two barber chairs: hydraulic base, seat, back, footrest, headrest.
    for x in (-1.85, 0.55):
        cyl("ChairBaseB", (x, 0.75, 0.09), 0.52, 0.16, chrome, seg=22)
        cyl("ChairPostB", (x, 0.75, 0.42), 0.11, 0.55, chrome, seg=12)
        box("ChairSeatB", (x, 0.75, 0.85), (1.05, 1.0, 0.26), leather,
            bevel=0.09, subdiv=1)
        back = box("ChairBackB", (x, 0.18, 1.55), (1.05, 0.24, 1.25),
                   leather, bevel=0.09, subdiv=1)
        back.rotation_euler = (-0.10, 0, 0)
        box("Headrest", (x, 0.10, 2.38), (0.62, 0.18, 0.34), leather,
            bevel=0.07)
        for sx in (-0.62, 0.62):
            limb("ChairArmB", (x + sx, 0.30, 1.28), (x + sx, 1.12, 1.28),
                 0.055, chrome, seg=9)
        box("Footrest", (x, 1.55, 0.38), (0.85, 0.55, 0.09), chrome,
            rot=(0.45, 0, 0))
    # Barber pole: striped cylinder that spins.
    cyl("PoleMount", (2.85, 2.7, 2.95), 0.30, 0.18, chrome, seg=16)
    cyl("PoleMountLow", (2.85, 2.7, 1.15), 0.30, 0.18, chrome, seg=16)
    pole = cyl("BarberPole", (2.85, 2.7, 2.05), 0.26, 1.65,
               mat("PoleWhite", (0.96, 0.95, 0.93), roughness=0.3), seg=20)
    for i in range(6):
        a = i * 1.05
        stripe = box("PoleStripe",
                     (2.85 + 0.24 * math.cos(a), 2.7 + 0.24 * math.sin(a),
                      1.45 + i * 0.24), (0.13, 0.13, 0.34),
                     mat("PoleRed" if i % 2 == 0 else "PoleBlue",
                         (0.84, 0.24, 0.28) if i % 2 == 0 else
                         (0.22, 0.42, 0.86), roughness=0.35))
        stripe.rotation_euler = (0, 0, a)
    _anim_spin(pole)
    # Waiting bench + plant.
    box("Bench", (2.55, -1.15, 0.62), (1.9, 0.75, 0.24), leather, bevel=0.08)
    box("BenchBack", (2.55, -1.55, 1.12), (1.9, 0.18, 0.85), leather,
        bevel=0.08)
    cyl("PlantPotB", (-3.0, -1.9, 0.32), 0.36, 0.64,
        mat("PotB", TERRACOTTA, roughness=0.9), r_top=0.44, seg=16)
    ball("PlantTopB", (-3.0, -1.9, 1.35), (0.58, 0.58, 0.72),
         mat("PlantLeafB", (0.30, 0.52, 0.34), roughness=0.9),
         seg=16, rings=10)


def _build_flower_shop():
    _room_shell((0.92, 0.88, 0.82), (0.66, 0.52, 0.38))
    wood = mat("FlowerWood", WOOD, roughness=0.7)
    leaf = mat("FlowerLeaf", (0.30, 0.58, 0.36), roughness=0.9)
    box("AwningIn", (0, 2.95, 3.05), (6.4, 0.55, 0.14),
        mat("AwningPink", (0.88, 0.48, 0.56), roughness=0.9),
        rot=(0.35, 0, 0))
    petal_cols = ((0.92, 0.38, 0.48), (0.97, 0.72, 0.30), (0.94, 0.60, 0.78),
                  (0.62, 0.46, 0.90), (0.96, 0.94, 0.90), (0.92, 0.30, 0.30))
    # Tiered display stands full of bouquets.
    for tier, (y, z0, n) in enumerate(((1.85, 0.95, 5), (0.55, 0.62, 5),
                                       (-0.85, 0.30, 5))):
        box("StandTop", (0, y, z0), (6.2, 1.05, 0.12), wood, bevel=0.03)
        for sx in (-2.9, 2.9):
            box("StandLeg", (sx, y, z0 / 2), (0.14, 0.9, z0), wood)
        for i in range(n):
            x = -2.45 + i * 1.22
            col = petal_cols[(i + tier * 2) % len(petal_cols)]
            cyl("Bucket", (x, y, z0 + 0.34), 0.34, 0.56,
                mat("BucketMetal", (0.72, 0.74, 0.77), metallic=0.8,
                    roughness=0.35), r_top=0.40, seg=16)
            for j in range(5):
                a = j * 2 * math.pi / 5 + tier
                fx = x + 0.22 * math.cos(a)
                fy = y + 0.22 * math.sin(a)
                limb("Stem", (x, y, z0 + 0.55), (fx, fy, z0 + 1.12), 0.028,
                     leaf, seg=7)
                ball("Bloom", (fx, fy, z0 + 1.24), 0.155,
                     mat("Bloom%d" % ((i + tier) % len(petal_cols)), col,
                         roughness=0.75), seg=13, rings=9)
            ball("BloomCentre", (x, y, z0 + 1.38), 0.18,
                 mat("BloomC%d" % tier, petal_cols[(i + 3) % 6],
                     roughness=0.75), seg=13, rings=9)
    # Counter with wrapped bouquet + vase shelf.
    box("CounterF", (2.75, -2.35, 0.62), (1.9, 0.95, 1.24), wood, bevel=0.05)
    cone("WrapCone", (2.45, -2.35, 1.62), 0.34, 0.85,
         mat("WrapPaper", (0.94, 0.86, 0.72), roughness=0.9), seg=16)
    for j in range(4):
        a = j * math.pi / 2
        ball("WrapBloom", (2.45 + 0.20 * math.cos(a),
                           -2.35 + 0.20 * math.sin(a), 2.18), 0.16,
             mat("WrapBloomM", (0.92, 0.38, 0.48), roughness=0.75),
             seg=13, rings=9)
    box("VaseShelf", (-2.85, -2.5, 1.55), (1.7, 0.4, 0.1), wood)
    for i, col in enumerate(petal_cols[:4]):
        cyl("Vase", (-3.45 + i * 0.42, -2.5, 1.86), 0.13, 0.52,
            mat("Vase%d" % i, col, roughness=0.25), r_top=0.09, seg=14)
    # Hanging planters.
    for x in (-2.2, 0.0, 2.2):
        limb("Hanger", (x, 0.6, 3.4), (x, 0.6, 2.85), 0.025, wood, seg=7)
        ball("HangingPot", (x, 0.6, 2.68), (0.34, 0.34, 0.28),
             mat("HangPot", TERRACOTTA, roughness=0.9), seg=16, rings=10)
        ball("HangingLeaf", (x, 0.6, 2.95), (0.42, 0.42, 0.34), leaf,
             seg=16, rings=10)


def _build_book_cafe():
    _room_shell((0.86, 0.80, 0.72), (0.50, 0.38, 0.26))
    wood = mat("CafeWood", WOOD_DARK, roughness=0.65)
    cream = mat("CafeCream", WARM_WHITE, roughness=0.85)
    # Floor-to-ceiling bookshelves on back + side walls.
    book_cols = (TERRACOTTA, DUSTY_BLUE, SAGE, GOLD, (0.55, 0.42, 0.68),
                 (0.72, 0.35, 0.42))
    for shelf_i, z in enumerate((0.75, 1.55, 2.35)):
        box("ShelfBoardC", (-1.15, 2.92, z - 0.38), (4.6, 0.42, 0.09), wood)
        for i in range(13):
            h = 0.52 + 0.06 * ((i + shelf_i) % 3)
            lean = 0.10 if i == 12 else 0.0
            book = box("CafeBook", (-3.15 + i * 0.335, 2.90, z - 0.34 + h / 2),
                       (0.24, 0.34, h),
                       mat("CafeBook%d" % ((i + shelf_i) % 6),
                           book_cols[(i + shelf_i) % 6], roughness=0.85))
            book.rotation_euler = (0, lean, 0)
    box("ShelfSide", (-3.42, 0.9, 1.55), (0.14, 3.6, 3.1), wood)
    for shelf_i, z in enumerate((0.75, 1.55, 2.35)):
        for i in range(8):
            h = 0.50 + 0.06 * ((i * 2 + shelf_i) % 3)
            box("SideBook", (-3.30, -0.55 + i * 0.40, z - 0.34 + h / 2),
                (0.34, 0.26, h),
                mat("SideBook%d" % ((i + shelf_i) % 6),
                    book_cols[(i + shelf_i + 2) % 6], roughness=0.85))
    # Coffee counter with espresso machine + pastry dome.
    box("CafeCounter", (2.35, 2.35, 0.62), (2.3, 1.15, 1.24), wood, bevel=0.05)
    box("CounterTopC", (2.35, 2.35, 1.30), (2.5, 1.3, 0.12), cream, bevel=0.03)
    box("EspressoBody", (1.85, 2.55, 1.78), (1.05, 0.72, 0.82),
        mat("EspressoSteel", (0.80, 0.82, 0.85), metallic=0.9, roughness=0.25),
        bevel=0.06)
    cyl("Portafilter", (1.85, 2.12, 1.62), 0.14, 0.12, wood, seg=14)
    cyl("CupUnder", (1.85, 2.12, 1.44), 0.11, 0.16, cream, seg=14)
    ball("PastryDome", (2.95, 2.30, 1.62), (0.42, 0.42, 0.34),
         mat("DomeGlass", (0.82, 0.92, 0.97), roughness=0.08, alpha=0.35),
         seg=20, rings=12)
    cyl("PastryPlate", (2.95, 2.30, 1.40), 0.46, 0.07, cream, seg=20)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        ball("Pastry", (2.95 + 0.22 * math.cos(a), 2.30 + 0.22 * math.sin(a),
                        1.52), 0.13,
             mat("PastryM", (0.88, 0.64, 0.38), roughness=0.85),
             seg=12, rings=8)
    # Round tables, chairs, open books, mugs, pendant lamps.
    for tx, ty in ((-1.7, -0.6), (0.65, -1.35), (2.55, -0.35)):
        cyl("CafeTable", (tx, ty, 0.92), 0.72, 0.09, wood, seg=24)
        cyl("TablePostC", (tx, ty, 0.45), 0.07, 0.88,
            mat("TableIron", (0.16, 0.16, 0.18), metallic=0.7, roughness=0.4),
            seg=12)
        cyl("TableBaseC", (tx, ty, 0.05), 0.42, 0.09,
            mat("TableIron", (0.16, 0.16, 0.18), metallic=0.7, roughness=0.4),
            seg=20)
        for sx, sy in ((-1.05, 0), (1.05, 0)):
            box("CafeChairSeat", (tx + sx, ty, 0.58), (0.62, 0.62, 0.12),
                mat("ChairSeatC", SAGE, roughness=0.92), bevel=0.05)
            box("CafeChairBack", (tx + sx * 1.58, ty, 1.02),
                (0.12, 0.62, 0.85), wood, bevel=0.04)
            cyl("CafeChairLeg", (tx + sx, ty, 0.28), 0.05, 0.56, wood, seg=9)
        open_book = box("OpenBook", (tx - 0.22, ty + 0.18, 1.00),
                        (0.62, 0.44, 0.05), cream, bevel=0.02)
        open_book.rotation_euler = (0, 0, 0.4)
        cyl("CafeMug", (tx + 0.38, ty - 0.25, 1.05), 0.10, 0.17,
            mat("MugTerra", TERRACOTTA, roughness=0.45), seg=14)
        limb("PendantCord", (tx, ty, 3.4), (tx, ty, 2.62), 0.025, wood, seg=7)
        cone("PendantShade", (tx, ty, 2.42), 0.34, 0.42,
             mat("PendantGold", GOLD, metallic=0.75, roughness=0.35,
                 emission=(1.0, 0.82, 0.50), emission_strength=0.55), seg=18)


def _build_yoga_room():
    _room_shell((0.90, 0.88, 0.82), (0.72, 0.58, 0.42))
    sage = mat("YogaSage", SAGE, roughness=0.95)
    cream = mat("YogaCream", WARM_WHITE, roughness=0.92)
    wood = mat("YogaWood", WOOD, roughness=0.7)
    # Mirror wall + arched window glow.
    box("YogaMirror", (-1.4, 3.02, 1.95), (3.6, 0.12, 2.3),
        mat("YogaMirrorGlass", (0.84, 0.93, 0.97), metallic=0.85,
            roughness=0.06), bevel=0.04)
    box("ArchWindow", (2.15, 3.02, 1.95), (1.7, 0.12, 2.5),
        mat("ArchGlow", (0.92, 0.94, 0.88), roughness=0.2,
            emission=(0.92, 0.90, 0.78), emission_strength=0.8), bevel=0.05)
    cyl("ArchTop", (2.15, 3.02, 3.20), 0.85, 0.12,
        mat("ArchGlow", (0.92, 0.94, 0.88), roughness=0.2,
            emission=(0.92, 0.90, 0.78), emission_strength=0.8),
        rot=(1.5708, 0, 0), seg=24)
    # Rolled + unrolled mats in calm colours.
    mat_cols = ((0.48, 0.66, 0.58), (0.72, 0.58, 0.78), (0.88, 0.66, 0.52),
                (0.45, 0.60, 0.82))
    for i, col in enumerate(mat_cols):
        x = -2.45 + i * 1.65
        y = -0.55 if i % 2 == 0 else 0.75
        box("YogaMat", (x, y, 0.045), (1.05, 2.5, 0.07),
            mat("YogaMat%d" % i, col, roughness=0.98), bevel=0.03)
        cyl("MatRoll", (x, y + 1.32, 0.16), 0.15, 1.05,
            mat("YogaMat%d" % i, col, roughness=0.98),
            rot=(0, 1.5708, 0), seg=16)
        box("YogaBlock", (x + 0.72, y - 0.85, 0.16), (0.42, 0.28, 0.32),
            cream, bevel=0.04)
        ball("MeditationCushion", (x - 0.70, y - 0.95, 0.20),
             (0.34, 0.34, 0.20), sage, seg=16, rings=10)
    # Simple figure in tree pose on the centre mat.
    skin = mat("YogaSkin", (0.87, 0.65, 0.50), roughness=0.65)
    outfit = mat("YogaOutfit", (0.36, 0.52, 0.62), roughness=0.9)
    limb("YogaLegStand", (0.85, 0.75, 0.05), (0.85, 0.75, 1.15), 0.13,
         outfit, r2=0.11, seg=11)
    limb("YogaLegBent", (0.85, 0.75, 1.12), (1.38, 0.62, 0.72), 0.12,
         outfit, r2=0.10, seg=11)
    limb("YogaFoot", (1.38, 0.62, 0.72), (0.92, 0.68, 0.92), 0.09, skin,
         r2=0.07, seg=10)
    cyl("YogaTorso", (0.85, 0.75, 1.62), 0.30, 0.95, outfit, r_top=0.24,
        seg=16)
    ball("YogaHead", (0.85, 0.75, 2.42), 0.27, skin, seg=18, rings=12)
    ball("YogaBun", (0.85, 0.98, 2.66), 0.15,
         mat("YogaHair", (0.20, 0.14, 0.10), roughness=0.9), seg=13, rings=9)
    for sx in (-1, 1):
        limb("YogaArmLow", (0.85 + sx * 0.30, 0.75, 1.95),
             (0.85 + sx * 0.72, 0.75, 2.55), 0.095, skin, r2=0.08, seg=10)
        limb("YogaArmUp", (0.85 + sx * 0.72, 0.75, 2.55),
             (0.85, 0.75, 3.05), 0.08, skin, r2=0.065, seg=10)
    # Plants, candles, singing bowl, mat rack.
    for x, y in ((-3.0, 2.35), (3.05, -1.95)):
        cyl("YogaPot", (x, y, 0.34), 0.38, 0.68,
            mat("YogaPotM", TERRACOTTA, roughness=0.9), r_top=0.46, seg=16)
        ball("YogaPlant", (x, y, 1.30), (0.62, 0.62, 0.78),
             mat("YogaLeaf", (0.32, 0.56, 0.36), roughness=0.9),
             seg=16, rings=10)
    for i, x in enumerate((-1.6, -1.25, 2.45)):
        cyl("Candle", (x, -2.35, 0.22 + i * 0.07), 0.11, 0.44 + i * 0.14,
            cream, seg=13)
        flame = ball("CandleFlame", (x, -2.35, 0.55 + i * 0.14), 0.07,
                     mat("FlameGlow", (1.0, 0.82, 0.45),
                         emission=(1.0, 0.76, 0.38), emission_strength=2.0),
                     seg=11, rings=8)
        _anim_pulse(flame, 0.18)
    ball("SingingBowl", (1.75, -2.3, 0.20), (0.42, 0.42, 0.24),
         mat("BowlGold", GOLD, metallic=0.9, roughness=0.28), seg=20, rings=11)
    box("MatRack", (-3.25, -1.5, 0.85), (0.5, 1.9, 1.7), wood, bevel=0.04)
    for i, col in enumerate(mat_cols):
        cyl("RackMat", (-3.25, -2.05 + i * 0.38, 0.95), 0.15, 1.55,
            mat("YogaMat%d" % i, col, roughness=0.98), seg=14)



def _build_football_stadium():
    grass = mat("PitchGrass", (0.30, 0.62, 0.34), roughness=1.0)
    grass2 = mat("PitchGrass2", (0.36, 0.68, 0.38), roughness=1.0)
    white = mat("PitchLine", (0.97, 0.97, 0.96), roughness=0.9)
    ground_disc(11.2, mat("StadiumGround", (0.52, 0.54, 0.52), roughness=1.0),
                "GroundStadium")
    # Striped pitch with lines, centre circle, boxes.
    for i in range(8):
        box("PitchStripe", (-7.0 + i * 2.0, 0, 0.06), (2.0, 10.4, 0.12),
            grass if i % 2 == 0 else grass2)
    box("LineTop", (0, 5.05, 0.14), (16.0, 0.16, 0.04), white)
    box("LineBottom", (0, -5.05, 0.14), (16.0, 0.16, 0.04), white)
    box("LineMid", (0, 0, 0.14), (0.16, 10.4, 0.04), white)
    torus("CentreCircle", (0, 0, 0.15), 1.7, 0.07, white, major=40, minor=6)
    for sx in (-1, 1):
        box("PenaltyBox", (sx * 6.9, 0, 0.14), (0.16, 5.6, 0.04), white)
        box("PenaltyTop", (sx * 7.55, 2.8, 0.14), (1.45, 0.16, 0.04), white)
        box("PenaltyBottom", (sx * 7.55, -2.8, 0.14), (1.45, 0.16, 0.04),
            white)
        # Goal frame + net suggestion.
        for sy in (-1.55, 1.55):
            limb("GoalPost", (sx * 8.25, sy, 0), (sx * 8.25, sy, 2.15),
                 0.075, white, seg=10)
            limb("GoalDepth", (sx * 8.25, sy, 2.15), (sx * 9.05, sy, 0.9),
                 0.045, white, seg=8)
        limb("GoalBar", (sx * 8.25, -1.55, 2.15), (sx * 8.25, 1.55, 2.15),
             0.075, white, seg=10)
        box("GoalNet", (sx * 8.78, 0, 1.0), (0.08, 3.1, 1.9),
            mat("NetWhite", (0.95, 0.96, 0.97), roughness=0.9, alpha=0.38))
    ball("MatchBall", (0.9, -1.3, 0.48), 0.46, white, seg=20, rings=13)
    for a in (0.4, 2.2, 4.1):
        ball("BallPatch", (0.9 + 0.40 * math.cos(a), -1.3 + 0.40 * math.sin(a),
                           0.62), 0.16,
             mat("BallBlack", (0.08, 0.08, 0.09), roughness=0.7),
             seg=11, rings=8)
    # Tiered stands with crowd dots + roof ring + floodlights.
    stand_cols = ((0.82, 0.30, 0.32), (0.25, 0.48, 0.86), (0.95, 0.72, 0.30),
                  (0.40, 0.72, 0.48))
    for side, (cx, cy, w, d) in enumerate(((0, 7.6, 18.5, 3.4),
                                           (0, -7.6, 18.5, 3.4),
                                           (-10.6, 0, 3.4, 12.4),
                                           (10.6, 0, 3.4, 12.4))):
        for tier in range(3):
            shrink = tier * 0.55
            box("StandTier", (cx, cy, 0.85 + tier * 0.95),
                (w - shrink if side < 2 else w,
                 d if side < 2 else d - shrink, 1.7 + tier * 0.4),
                mat("Stand%d" % side, stand_cols[side], roughness=0.9),
                bevel=0.08)
        for i in range(14):
            t = -0.44 + i * 0.068
            x = cx + (t * w if side < 2 else 0)
            y = cy + (0 if side < 2 else t * d)
            ball("CrowdDot", (x, y, 2.55 + (i % 3) * 0.55), 0.20,
                 mat("Crowd%d" % (i % 4), stand_cols[i % 4], roughness=0.9),
                 seg=10, rings=7)
    steel = mat("StadiumSteel", (0.70, 0.72, 0.75), metallic=0.85,
                roughness=0.35)
    for sx, sy in ((-9.6, -6.6), (9.6, -6.6), (-9.6, 6.6), (9.6, 6.6)):
        limb("FloodMast", (sx, sy, 0), (sx, sy, 7.6), 0.14, steel, seg=10)
        box("FloodHead", (sx, sy, 7.95), (1.7, 0.28, 0.95),
            mat("FloodDark", (0.12, 0.12, 0.14), roughness=0.55), bevel=0.05)
        for i in range(4):
            ball("FloodLamp", (sx - 0.6 + i * 0.4, sy - 0.20, 7.95), 0.15,
                 mat("FloodGlow", (1.0, 0.97, 0.88),
                     emission=(1.0, 0.95, 0.82), emission_strength=1.8),
                 seg=11, rings=8)


def _build_chess_board():
    _podium(4.6)
    light_sq = mat("ChessLight", (0.92, 0.85, 0.70), roughness=0.55)
    dark_sq = mat("ChessDark", (0.36, 0.24, 0.16), roughness=0.55)
    frame = mat("ChessFrame", WOOD_DARK, roughness=0.5)
    box("BoardFrame", (0, 0, 0.42), (7.3, 7.3, 0.34), frame, bevel=0.08)
    sq = 0.82
    for i in range(8):
        for j in range(8):
            box("Square", (-3.5 * sq + i * sq, -3.5 * sq + j * sq, 0.63),
                (sq * 0.97, sq * 0.97, 0.10),
                light_sq if (i + j) % 2 == 0 else dark_sq)
    white_p = mat("PieceWhite", (0.96, 0.93, 0.87), roughness=0.35)
    black_p = mat("PieceBlack", (0.10, 0.10, 0.12), roughness=0.35)
    gold = mat("ChessGold", GOLD, metallic=0.9, roughness=0.28)

    def piece(kind, x, y, material):
        cyl("PieceBase", (x, y, 0.76), 0.30, 0.16, material, seg=18)
        if kind == "PAWN":
            cyl("PawnBody", (x, y, 1.08), 0.20, 0.5, material, r_top=0.15,
                seg=14)
            ball("PawnHead", (x, y, 1.52), 0.21, material, seg=16, rings=10)
        elif kind == "ROOK":
            cyl("RookBody", (x, y, 1.22), 0.24, 0.78, material, seg=16)
            cyl("RookTop", (x, y, 1.72), 0.30, 0.24, material, seg=16)
            for a in (0.78, 2.36, 3.93, 5.50):
                box("RookCrenel", (x + 0.22 * math.cos(a),
                                   y + 0.22 * math.sin(a), 1.94),
                    (0.16, 0.16, 0.22), material)
        elif kind == "KNIGHT":
            cyl("KnightBody", (x, y, 1.18), 0.23, 0.7, material, seg=14)
            head = box("KnightHead", (x, y - 0.10, 1.78), (0.34, 0.62, 0.72),
                       material, bevel=0.08)
            head.rotation_euler = (0.42, 0, 0)
            cone("KnightEar", (x, y + 0.14, 2.22), 0.11, 0.34, material, seg=9)
            ball("KnightEye", (x + 0.18, y - 0.22, 1.92), 0.05, gold,
                 seg=9, rings=7)
        elif kind == "BISHOP":
            cyl("BishopBody", (x, y, 1.28), 0.23, 0.9, material, r_top=0.16,
                seg=14)
            ball("BishopHead", (x, y, 1.98), (0.24, 0.24, 0.34), material,
                 seg=16, rings=10)
            ball("BishopTip", (x, y, 2.42), 0.10, gold, seg=11, rings=8)
        elif kind == "QUEEN":
            cyl("QueenBody", (x, y, 1.38), 0.27, 1.1, material, r_top=0.18,
                seg=16)
            cyl("QueenCrown", (x, y, 2.08), 0.30, 0.30, material, seg=16)
            for a in range(6):
                ang = a * math.pi / 3
                ball("QueenPoint", (x + 0.27 * math.cos(ang),
                                    y + 0.27 * math.sin(ang), 2.36), 0.09,
                     gold, seg=10, rings=7)
            ball("QueenGem", (x, y, 2.48), 0.15,
                 mat("QueenGemM", (0.88, 0.25, 0.40), roughness=0.15,
                     emission=(0.85, 0.20, 0.35), emission_strength=0.7),
                 seg=13, rings=9)
        else:  # KING
            cyl("KingBody", (x, y, 1.45), 0.28, 1.25, material, r_top=0.19,
                seg=16)
            cyl("KingCrown", (x, y, 2.22), 0.31, 0.32, material, seg=16)
            box("KingCrossV", (x, y, 2.66), (0.13, 0.13, 0.58), gold)
            box("KingCrossH", (x, y, 2.72), (0.42, 0.13, 0.13), gold)

    back = ("ROOK", "KNIGHT", "BISHOP", "QUEEN", "KING", "BISHOP",
            "KNIGHT", "ROOK")
    for i, kind in enumerate(back):
        x = -3.5 * sq + i * sq
        piece(kind, x, -3.5 * sq, white_p)
        piece("PAWN", x, -2.5 * sq, white_p)
        piece(kind, x, 3.5 * sq, black_p)
        piece("PAWN", x, 2.5 * sq, black_p)
    # One white knight advanced + captured pieces beside the board.
    piece("KNIGHT", -0.5 * sq, -0.5 * sq, white_p)
    piece("PAWN", 4.35, -1.6, black_p)
    piece("BISHOP", 4.35, -0.5, black_p)
    piece("PAWN", -4.35, 1.2, white_p)


def _build_bowling_alley():
    _room_shell((0.18, 0.16, 0.26), (0.30, 0.24, 0.20), width=8.4, depth=13.0,
                height=3.8)
    lane_m = mat("LaneWood", (0.86, 0.70, 0.48), roughness=0.28)
    gutter = mat("GutterDark", (0.14, 0.14, 0.17), roughness=0.5)
    # Three polished lanes with gutters + arrows.
    for lane_i, x in enumerate((-2.35, 0.0, 2.35)):
        box("Lane", (x, 0.4, 0.07), (1.85, 11.6, 0.14), lane_m)
        for sx in (-1.05, 1.05):
            box("Gutter", (x + sx, 0.4, 0.05), (0.24, 11.6, 0.10), gutter)
        for j in range(5):
            cone("LaneArrow", (x - 0.6 + j * 0.3, -2.6, 0.16), 0.09, 0.30,
                 mat("ArrowDark", (0.30, 0.20, 0.14), roughness=0.6),
                 rot=(1.5708, 0, 0), seg=4)
        # Ten pins in triangle at the far end.
        pin_m = mat("PinWhite", (0.97, 0.96, 0.94), roughness=0.3)
        stripe_m = mat("PinStripe", (0.86, 0.24, 0.28), roughness=0.4)
        rows = ((0.0, 4.55), (-0.34, 4.95), (0.34, 4.95),
                (-0.68, 5.35), (0.0, 5.35), (0.68, 5.35),
                (-1.02, 5.75), (-0.34, 5.75), (0.34, 5.75), (1.02, 5.75))
        for dx, py in rows:
            ball("PinBody", (x + dx * 0.62, py, 0.42), (0.17, 0.17, 0.34),
                 pin_m, seg=14, rings=9)
            cyl("PinNeck", (x + dx * 0.62, py, 0.80), 0.09, 0.22, stripe_m,
                seg=12)
            ball("PinHead", (x + dx * 0.62, py, 0.98), 0.11, pin_m,
                 seg=12, rings=8)
    # Back wall glow sign + masking unit.
    box("MaskingUnit", (0, 6.35, 2.35), (8.2, 0.35, 2.5),
        mat("MaskDark", (0.10, 0.10, 0.16), roughness=0.6))
    for i, col in enumerate(((0.30, 0.85, 1.0), (1.0, 0.40, 0.80),
                             (1.0, 0.80, 0.35))):
        box("NeonStrip", (0, 6.14, 1.75 + i * 0.62), (7.4 - i * 0.9, 0.08,
                                                       0.16),
            mat("NeonStrip%d" % i, col, emission=col, emission_strength=1.7))
    # Balls on the return rack + seats.
    ball_cols = ((0.72, 0.20, 0.55), (0.20, 0.55, 0.90), (0.95, 0.55, 0.20),
                 (0.35, 0.80, 0.50))
    box("BallRack", (0, -5.15, 0.55), (3.6, 0.8, 0.16),
        mat("RackMetal", (0.45, 0.47, 0.52), metallic=0.85, roughness=0.35))
    for i, col in enumerate(ball_cols):
        b = ball("BowlingBall", (-1.35 + i * 0.9, -5.15, 0.98), 0.36,
                 mat("Ball%d" % i, col, roughness=0.16), seg=20, rings=13)
        if i == 1:
            _anim_bob(b, 0.05)
        for a in (0.5, 1.3, 2.1):
            ball("FingerHole",
                 (-1.35 + i * 0.9 + 0.20 * math.cos(a),
                  -5.15 - 0.28, 1.12 + 0.14 * math.sin(a)), 0.055,
                 mat("HoleDark", (0.06, 0.06, 0.07), roughness=0.8),
                 seg=9, rings=7)
    for x in (-2.9, 2.9):
        box("AlleySeat", (x, -5.5, 0.62), (1.7, 0.85, 0.26),
            mat("SeatTeal", (0.18, 0.52, 0.58), roughness=0.9), bevel=0.08)
        box("AlleySeatBack", (x, -5.95, 1.15), (1.7, 0.20, 0.9),
            mat("SeatTeal", (0.18, 0.52, 0.58), roughness=0.9), bevel=0.08)


def _build_space_base():
    hull = mat("BaseHull", (0.88, 0.89, 0.91), metallic=0.55, roughness=0.35)
    hull2 = mat("BaseHull2", (0.62, 0.66, 0.72), metallic=0.6, roughness=0.4)
    accent = mat("BaseAccent", (0.95, 0.55, 0.22), roughness=0.45)
    ground_disc(10.2, mat("MoonGround", (0.62, 0.62, 0.64), roughness=1.0),
                "GroundMoon")
    for x, y, r in ((-6.8, -3.6, 1.5), (7.0, -2.8, 1.15), (-5.4, 5.2, 1.0),
                    (6.2, 5.6, 1.7), (0.5, -7.4, 0.9)):
        cyl("Crater", (x, y, 0.06), r, 0.12,
            mat("CraterDark", (0.46, 0.46, 0.49), roughness=1.0), seg=24)
        torus("CraterRim", (x, y, 0.13), r, 0.10,
              mat("CraterRimM", (0.74, 0.74, 0.76), roughness=1.0),
              major=28, minor=7)
    # Main habitat dome with window band + airlock.
    ball("HabitatDome", (-2.2, 1.2, 0.4), (3.1, 3.1, 2.55), hull,
         seg=30, rings=17)
    torus("DomeBand", (-2.2, 1.2, 1.55), 2.92, 0.13, accent, major=40, minor=8)
    for i in range(8):
        a = i * math.pi / 4 + 0.4
        ball("DomeWindow", (-2.2 + 2.78 * math.cos(a),
                            1.2 + 2.78 * math.sin(a), 1.95), 0.30,
             mat("BaseWindow", (0.65, 0.88, 1.0), roughness=0.12,
                 emission=(0.55, 0.82, 1.0), emission_strength=1.1),
             seg=14, rings=9)
    cyl("Airlock", (-2.2, -2.35, 1.05), 0.85, 1.7, hull2,
        rot=(1.5708, 0, 0), seg=20)
    cyl("AirlockDoor", (-2.2, -3.22, 1.05), 0.62, 0.14, accent,
        rot=(1.5708, 0, 0), seg=20)
    # Connecting tunnel to lab module + greenhouse dome.
    limb("Tunnel", (0.7, 1.4, 1.15), (3.3, 1.4, 1.15), 0.78, hull2, seg=18)
    cyl("LabModule", (4.9, 1.4, 1.55), 1.55, 3.6, hull,
        rot=(0, 1.5708, 0), seg=24)
    for dx in (-1.1, 0.0, 1.1):
        torus("LabRing", (4.9 + dx, 1.4, 1.55), 1.56, 0.09, accent,
              rot=(0, 1.5708, 0), major=32, minor=7)
    ball("GreenhouseDome", (3.6, -2.9, 0.3), (1.85, 1.85, 1.5),
         mat("GreenGlass", (0.45, 0.85, 0.60), roughness=0.12, alpha=0.45),
         seg=24, rings=14)
    for i in range(5):
        a = i * 2 * math.pi / 5
        ball("CropBall", (3.6 + 0.95 * math.cos(a), -2.9 + 0.95 * math.sin(a),
                          0.62), 0.42,
             mat("CropGreen", (0.32, 0.68, 0.38), roughness=0.95),
             seg=13, rings=9)
    # Solar farm + comms dish + rover + flag.
    panel_m = mat("SolarPanel", (0.16, 0.32, 0.72), metallic=0.5,
                  roughness=0.22)
    for i, x in enumerate((-6.9, -4.7)):
        limb("SolarPost", (x, -4.6, 0), (x, -4.6, 1.15), 0.09, hull2, seg=9)
        panel = box("SolarArray", (x, -4.6, 1.65), (2.0, 0.10, 1.5), panel_m,
                    bevel=0.03)
        panel.rotation_euler = (0.55, 0, 0)
    limb("DishMast", (7.3, 4.3, 0), (7.3, 4.3, 2.6), 0.11, hull2, seg=9)
    dish = ball("CommsDish", (7.3, 3.85, 3.15), (1.25, 0.55, 1.25), hull,
                seg=22, rings=13)
    dish.rotation_euler = (0.7, 0, 0)
    limb("DishFeed", (7.3, 3.85, 3.15), (7.3, 3.05, 3.75), 0.05, accent, seg=8)
    box("RoverBody", (1.2, -4.9, 0.95), (2.1, 1.25, 0.62), hull, bevel=0.09)
    box("RoverDeck", (1.2, -4.9, 1.38), (1.7, 1.0, 0.22), accent, bevel=0.05)
    for sx in (-0.85, 0.0, 0.85):
        for sy in (-0.78, 0.78):
            cyl("RoverWheel", (1.2 + sx, -4.9 + sy, 0.42), 0.42, 0.24,
                mat("RoverWheelM", (0.16, 0.16, 0.18), roughness=0.8),
                rot=(1.5708, 0, 0), seg=18)
    limb("RoverMast", (0.55, -4.9, 1.45), (0.55, -4.9, 2.55), 0.06, hull2,
         seg=8)
    box("RoverCamera", (0.55, -5.05, 2.68), (0.55, 0.34, 0.30), hull2,
        bevel=0.05)
    limb("FlagPole", (-5.9, -1.8, 0), (-5.9, -1.8, 3.1), 0.05, hull2, seg=8)
    flag = box("BaseFlag", (-5.25, -1.8, 2.78), (1.25, 0.05, 0.62), accent,
               bevel=0.02)
    _anim_bob(flag, 0.04)
    star_m = mat("StarGlow", (1.0, 0.98, 0.92), emission=(1.0, 0.97, 0.90),
                 emission_strength=1.6)
    for i in range(14):
        a = i * 2.4
        ball("Star", (11.5 * math.cos(a), 6.5 + 3.5 * math.sin(a),
                      6.5 + (i % 5) * 1.3), 0.11, star_m, seg=8, rings=6)
    ball("EarthBall", (-8.6, 7.6, 9.6), 1.05,
         mat("EarthBlue", (0.30, 0.58, 0.92), roughness=0.4,
             emission=(0.22, 0.48, 0.90), emission_strength=0.55),
         seg=22, rings=14)


def _build_smart_tv():
    _podium(3.4)
    dark = mat("TVDark", (0.07, 0.07, 0.09), roughness=0.4)
    chrome = mat("TVChrome", (0.85, 0.86, 0.89), metallic=1.0, roughness=0.18)
    box("TVBody", (0, 0.25, 2.85), (5.9, 0.28, 3.45), dark, bevel=0.07)
    box("TVScreen", (0, 0.08, 2.85), (5.55, 0.08, 3.12),
        mat("TVGlow", (0.16, 0.42, 0.85), roughness=0.15,
            emission=(0.14, 0.40, 0.88), emission_strength=1.15))
    # On-screen landscape: sun, mountains, lake band.
    ball("TVSun", (-1.85, 0.02, 3.75), (0.55, 0.05, 0.55),
         mat("TVSunM", (1.0, 0.82, 0.40), emission=(1.0, 0.78, 0.32),
             emission_strength=1.5), seg=20, rings=12)
    for x, h in ((-1.15, 1.55), (0.35, 2.05), (1.75, 1.35)):
        cone("TVMountain", (x, 0.02, 1.85 + h / 2), 1.15, h,
             mat("TVMtn", (0.20, 0.36, 0.60), roughness=0.6,
                 emission=(0.16, 0.32, 0.58), emission_strength=0.55), seg=4)
    box("TVLake", (0, 0.02, 1.62), (5.55, 0.06, 0.55),
        mat("TVLakeM", (0.25, 0.65, 0.90), roughness=0.15,
            emission=(0.20, 0.60, 0.92), emission_strength=0.9))
    # App tiles row along the bottom of the screen.
    tile_cols = ((0.88, 0.28, 0.32), (0.30, 0.72, 0.45), (0.95, 0.70, 0.28),
                 (0.55, 0.42, 0.90), (0.25, 0.65, 0.95))
    for i, col in enumerate(tile_cols):
        box("AppTile", (-1.95 + i * 0.98, -0.02, 1.62), (0.72, 0.06, 0.42),
            mat("Tile%d" % i, col, roughness=0.35, emission=col,
                emission_strength=0.65), bevel=0.05)
    # Stand neck + feet + soundbar + remote.
    box("TVNeck", (0, 0.38, 0.95), (0.85, 0.35, 0.85), dark, bevel=0.05)
    box("TVFoot", (0, 0.05, 0.42), (3.1, 1.15, 0.20), chrome, bevel=0.06)
    box("SoundBarTV", (0, -0.85, 0.62), (3.9, 0.42, 0.34), dark, bevel=0.09)
    for i in range(9):
        cyl("SoundHole", (-1.6 + i * 0.4, -1.08, 0.62), 0.07, 0.05,
            mat("SoundGold", GOLD, metallic=0.85, roughness=0.3),
            rot=(1.5708, 0, 0), seg=12)
    remote = box("Remote", (2.55, -1.55, 0.48), (0.52, 1.55, 0.14), dark,
                 bevel=0.06)
    remote.rotation_euler = (0, 0, -0.35)
    for i in range(4):
        cyl("RemoteBtn", (2.42 + i * 0.09, -1.95 + i * 0.28, 0.58), 0.075,
            0.05, mat("RemoteBtnM", tile_cols[i], roughness=0.4), seg=12)
    ball("PowerDot", (2.62, 0.02, 1.28), 0.06,
         mat("PowerRed", (1.0, 0.30, 0.28), emission=(1.0, 0.25, 0.22),
             emission_strength=1.8), seg=10, rings=7)


def _build_gaming_pc():
    _podium(3.6)
    case_m = mat("PCCase", (0.10, 0.10, 0.13), metallic=0.4, roughness=0.4)
    glass = mat("PCGlass", (0.70, 0.85, 0.95), roughness=0.08, alpha=0.30)
    # Tower case with glass side showing the inside.
    box("TowerCase", (-1.55, 0.55, 2.15), (1.85, 3.1, 3.9), case_m, bevel=0.09)
    box("GlassSide", (-2.52, 0.55, 2.15), (0.08, 2.85, 3.6), glass)
    box("Motherboard", (-2.30, 0.75, 2.25), (0.10, 2.45, 3.15),
        mat("BoardGreen", (0.12, 0.34, 0.24), roughness=0.6))
    box("GPU", (-2.38, 0.35, 1.75), (0.16, 1.85, 0.62),
        mat("GPUDark", (0.16, 0.16, 0.20), metallic=0.5, roughness=0.4),
        bevel=0.04)
    for i in range(2):
        torus("GPUFan", (-2.50, -0.05 + i * 0.85, 1.75), 0.26, 0.07,
              mat("FanRGB%d" % i, (0.30, 0.85, 1.0) if i == 0 else
                  (1.0, 0.40, 0.80), emission=(0.30, 0.85, 1.0) if i == 0
                  else (1.0, 0.40, 0.80), emission_strength=1.6),
              rot=(0, 1.5708, 0), major=24, minor=7)
    for i in range(4):
        box("RAMStickB", (-2.40, 1.18 + i * 0.26, 3.05), (0.12, 0.16, 1.05),
            mat("RAMGlowB", (0.45, 0.95, 0.60), emission=(0.35, 0.95, 0.55),
                emission_strength=1.2))
    cyl("CPUCooler", (-2.40, 0.95, 3.15), 0.42, 0.18,
        mat("CoolerMetal", (0.80, 0.82, 0.85), metallic=0.9, roughness=0.25),
        rot=(0, 1.5708, 0), seg=22)
    torus("CoolerRing", (-2.52, 0.95, 3.15), 0.42, 0.06,
          mat("CoolerRGB", (1.0, 0.78, 0.30), emission=(1.0, 0.72, 0.25),
              emission_strength=1.6), rot=(0, 1.5708, 0), major=28, minor=7)
    for i in range(3):
        torus("CaseFan", (-2.52, -0.85, 1.15 + i * 1.05), 0.40, 0.08,
              mat("CaseFan%d" % i, ((0.30, 0.85, 1.0), (0.65, 0.45, 1.0),
                                    (1.0, 0.45, 0.75))[i],
                  emission=((0.30, 0.85, 1.0), (0.65, 0.45, 1.0),
                            (1.0, 0.45, 0.75))[i], emission_strength=1.5),
              rot=(0, 1.5708, 0), major=26, minor=7)
    # Monitor with game scene + keyboard + mouse.
    box("MonitorBody", (1.35, 1.15, 2.55), (3.9, 0.22, 2.45), case_m,
        bevel=0.06)
    box("MonitorScreenPC", (1.35, 1.02, 2.55), (3.62, 0.07, 2.18),
        mat("GameGlow", (0.22, 0.48, 0.88), roughness=0.15,
            emission=(0.20, 0.45, 0.90), emission_strength=1.1))
    cone("GameMountain", (0.55, 0.97, 2.15), 0.95, 1.5,
         mat("GameMtn", (0.18, 0.34, 0.58), roughness=0.6,
             emission=(0.15, 0.30, 0.56), emission_strength=0.55), seg=4)
    ball("GameHero", (1.95, 0.95, 2.35), 0.30,
         mat("HeroGold", GOLD, metallic=0.7, roughness=0.3,
             emission=GOLD, emission_strength=0.7), seg=16, rings=10)
    box("MonitorStandPC", (1.35, 1.25, 1.05), (0.34, 0.34, 0.75), case_m)
    box("MonitorFootPC", (1.35, 1.05, 0.42), (1.7, 0.95, 0.16), case_m,
        bevel=0.05)
    kb = box("KeyboardPC", (1.25, -0.85, 0.48), (3.3, 1.15, 0.20), case_m,
             bevel=0.06)
    kb.rotation_euler = (0, 0, 0.06)
    key_cols = ((0.30, 0.85, 1.0), (0.65, 0.45, 1.0), (1.0, 0.45, 0.75),
                (0.45, 0.95, 0.60))
    for row in range(3):
        for i in range(9):
            box("KeyCap", (-0.05 + i * 0.335, -1.18 + row * 0.34, 0.62),
                (0.27, 0.27, 0.09),
                mat("Key%d" % ((i + row) % 4), key_cols[(i + row) % 4],
                    roughness=0.45, emission=key_cols[(i + row) % 4],
                    emission_strength=0.55), bevel=0.03)
    mouse = ball("GamingMouse", (3.35, -0.85, 0.52), (0.34, 0.52, 0.24),
                 case_m, seg=18, rings=11)
    torus("MouseGlow", (3.35, -0.85, 0.55), 0.36, 0.035,
          mat("MouseRGB", (0.30, 0.85, 1.0), emission=(0.30, 0.85, 1.0),
              emission_strength=1.6), major=24, minor=6)
    _anim_bob(mouse, 0.03)


def _build_camera_drone():
    _podium(3.8, color=(0.09, 0.11, 0.15))
    body_m = mat("DroneBody", (0.92, 0.92, 0.94), metallic=0.3, roughness=0.35)
    dark = mat("DroneDark", (0.12, 0.12, 0.15), roughness=0.45)
    accent = mat("DroneAccent", (0.95, 0.55, 0.22), roughness=0.45)
    # Central body hovering above the podium.
    body = box("DroneHull", (0, 0, 3.05), (1.85, 2.35, 0.62), body_m,
               bevel=0.22, subdiv=1)
    _anim_bob(body, 0.10)
    box("DroneTop", (0, 0.15, 3.48), (1.25, 1.55, 0.30), dark, bevel=0.12)
    ball("GPSDome", (0, 0.55, 3.72), (0.42, 0.42, 0.26), accent,
         seg=16, rings=10)
    # Four arms with motors + spinning propellers + guards.
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        limb("DroneArm", (sx * 0.65, sy * 0.80, 3.12),
             (sx * 2.05, sy * 1.95, 3.28), 0.17, body_m, r2=0.13, seg=11)
        cyl("Motor", (sx * 2.05, sy * 1.95, 3.42), 0.30, 0.34, dark, seg=16)
        prop = box("Propeller", (sx * 2.05, sy * 1.95, 3.68),
                   (2.15, 0.30, 0.06), dark, bevel=0.03)
        prop.rotation_euler = (0, 0, 0.6 * sx * sy)
        _anim_spin(prop, frames=24)
        torus("PropGuard", (sx * 2.05, sy * 1.95, 3.62), 1.12, 0.045, accent,
              major=36, minor=6)
        ball("ArmLight", (sx * 2.05, sy * 1.95, 3.18), 0.11,
             mat("ArmLightM", (0.35, 1.0, 0.55) if sy < 0 else
                 (1.0, 0.32, 0.30),
                 emission=(0.30, 1.0, 0.50) if sy < 0 else (1.0, 0.28, 0.25),
                 emission_strength=1.9), seg=11, rings=8)
    # Gimbal camera under the nose.
    ball("Gimbal", (0, -1.05, 2.62), 0.42, dark, seg=18, rings=12)
    cyl("DroneLens", (0, -1.42, 2.62), 0.26, 0.30,
        mat("LensGlassD", (0.20, 0.45, 0.85), metallic=0.4, roughness=0.08,
            emission=(0.18, 0.42, 0.85), emission_strength=0.7),
        rot=(1.5708, 0, 0), seg=20)
    torus("LensRingD", (0, -1.58, 2.62), 0.27, 0.045, accent,
          rot=(1.5708, 0, 0), major=24, minor=6)
    # Landing legs + battery + controller on the podium.
    for sx in (-0.72, 0.72):
        limb("DroneLeg", (sx, -0.55, 2.78), (sx * 1.25, -0.75, 1.95), 0.09,
             dark, seg=9)
        limb("DroneLegB", (sx, 0.75, 2.78), (sx * 1.25, 0.95, 1.95), 0.09,
             dark, seg=9)
        box("DroneFoot", (sx * 1.25, 0.10, 1.90), (0.22, 2.15, 0.12), dark,
            bevel=0.04)
    box("Battery", (0, 1.05, 2.95), (1.05, 0.55, 0.5), accent, bevel=0.08)
    box("Controller", (0, -2.95, 0.62), (2.15, 0.95, 0.34), dark, bevel=0.10)
    box("ControllerScreen", (0, -2.95, 0.84), (1.15, 0.62, 0.07),
        mat("CtrlGlow", (0.30, 0.65, 0.95), roughness=0.15,
            emission=(0.28, 0.62, 0.95), emission_strength=1.0), bevel=0.03)
    for sx in (-0.82, 0.82):
        cyl("Joystick", (sx, -2.95, 0.92), 0.10, 0.24, accent, seg=12)
        ball("JoystickTop", (sx, -2.95, 1.08), 0.13, dark, seg=12, rings=8)


def _build_robot_vacuum():
    _podium(3.2, color=(0.10, 0.10, 0.12))
    body_m = mat("VacuumBody", (0.94, 0.94, 0.95), metallic=0.25, roughness=0.3)
    dark = mat("VacuumDark", (0.13, 0.13, 0.16), roughness=0.45)
    accent = mat("VacuumAccent", (0.25, 0.65, 0.90), roughness=0.4)
    # Round body with bumper, lidar turret, buttons, brush window.
    cyl("VacuumHull", (0, 0.35, 0.85), 1.95, 0.85, body_m, seg=40)
    cyl("VacuumTop", (0, 0.35, 1.33), 1.72, 0.14,
        mat("VacuumTopM", (0.86, 0.87, 0.90), metallic=0.3, roughness=0.28),
        seg=40)
    torus("VacuumRing", (0, 0.35, 1.28), 1.86, 0.06, accent, major=44, minor=7)
    cyl("LidarTurret", (0, 1.25, 1.62), 0.52, 0.42, dark, seg=24)
    cyl("LidarEye", (0, 0.78, 1.62), 0.20, 0.20,
        mat("LidarGlow", (0.35, 0.90, 1.0), emission=(0.30, 0.85, 1.0),
            emission_strength=1.7), rot=(1.5708, 0, 0), seg=16)
    for i, x in enumerate((-0.55, 0.0, 0.55)):
        cyl("VacuumBtn", (x, -0.55, 1.44), 0.17, 0.08,
            accent if i == 1 else dark, seg=16)
    box("Bumper", (0, -1.62, 0.82), (2.9, 0.34, 0.62), dark, bevel=0.14)
    for i in range(5):
        ball("BumperSensor", (-1.15 + i * 0.58, -1.82, 0.88), 0.09,
             mat("SensorGlow", (0.45, 0.95, 0.65), emission=(0.40, 0.95, 0.60),
                 emission_strength=1.4), seg=10, rings=7)
    # Side brush spinning + wheels peeking out.
    brush = cyl("SideBrush", (1.85, -1.15, 0.42), 0.52, 0.10, accent, seg=20)
    _anim_spin(brush, frames=32)
    for i in range(5):
        a = i * 2 * math.pi / 5
        limb("BrushBristle", (1.85, -1.15, 0.42),
             (1.85 + 0.72 * math.cos(a), -1.15 + 0.72 * math.sin(a), 0.36),
             0.035, accent, seg=7)
    for sx in (-1.55, 1.55):
        cyl("VacuumWheel", (sx, 0.95, 0.48), 0.48, 0.30, dark,
            rot=(0, 1.5708, 0), seg=20)
    # Charging dock behind + dust trail dots + phone app card.
    box("Dock", (0, 2.85, 1.35), (2.5, 0.75, 2.7), dark, bevel=0.12)
    box("DockGlow", (0, 2.44, 2.15), (1.7, 0.08, 0.22),
        mat("DockGlowM", (0.35, 0.95, 0.65), emission=(0.30, 0.95, 0.60),
            emission_strength=1.5))
    cyl("DockBin", (0, 2.85, 2.95), 0.85, 0.55,
        mat("DockBinM", (0.72, 0.74, 0.78), metallic=0.4, roughness=0.4),
        seg=22)
    for i in range(6):
        ball("DustDot", (-2.3 + i * 0.42, -2.45 + (i % 2) * 0.35, 0.42),
             0.09, mat("DustM", (0.82, 0.78, 0.70), roughness=1.0),
             seg=9, rings=7)
    phone = box("AppPhone", (2.85, -1.95, 1.15), (1.05, 0.14, 2.05), dark,
                bevel=0.09)
    phone.rotation_euler = (-0.18, 0, -0.22)
    box("AppScreen", (2.72, -2.06, 1.18), (0.88, 0.06, 1.82),
        mat("AppGlow", (0.55, 0.85, 0.95), roughness=0.15,
            emission=(0.50, 0.82, 0.95), emission_strength=0.95), bevel=0.05)
    torus("AppMapRing", (2.70, -2.12, 1.55), 0.30, 0.045, accent,
          rot=(1.5708, 0, 0), major=24, minor=6)


def _build_air_fryer():
    _podium(3.0)
    body_m = mat("FryerBody", (0.12, 0.12, 0.15), metallic=0.35, roughness=0.38)
    accent = mat("FryerAccent", GOLD, metallic=0.9, roughness=0.28)
    # Rounded tower body + drawer basket pulled out with fries.
    box("FryerHull", (0, 0.55, 2.05), (2.9, 2.9, 3.7), body_m, bevel=0.42,
        subdiv=1)
    box("FryerTop", (0, 0.55, 3.98), (2.45, 2.45, 0.35), body_m, bevel=0.16)
    cyl("FryerDial", (0, -0.98, 3.35), 0.52, 0.22, accent,
        rot=(1.5708, 0, 0), seg=26)
    box("DialMark", (0, -1.12, 3.78), (0.10, 0.06, 0.34), accent)
    box("FryerDisplay", (0, -0.99, 2.62), (1.55, 0.08, 0.55),
        mat("FryerGlow", (0.35, 0.90, 1.0), roughness=0.15,
            emission=(0.30, 0.85, 1.0), emission_strength=1.3), bevel=0.05)
    for i in range(3):
        cyl("FryerBtn", (-0.55 + i * 0.55, -1.00, 2.18), 0.14, 0.08, accent,
            rot=(1.5708, 0, 0), seg=14)
    box("Basket", (0, -1.85, 1.02), (2.35, 1.85, 1.05),
        mat("BasketMetal", (0.55, 0.57, 0.62), metallic=0.85, roughness=0.32),
        bevel=0.10)
    box("BasketFront", (0, -2.82, 1.12), (2.55, 0.20, 1.35), body_m, bevel=0.09)
    limb("BasketHandle", (-0.75, -3.05, 1.55), (0.75, -3.05, 1.55), 0.11,
         accent, seg=11)
    fry_m = mat("FryGold", (0.97, 0.78, 0.38), roughness=0.75)
    for i in range(14):
        x = -0.85 + (i % 5) * 0.42
        y = -2.35 + (i // 5) * 0.5
        fry = box("Fry", (x, y, 1.72 + (i % 3) * 0.10), (0.17, 0.17, 0.85),
                  fry_m, bevel=0.04)
        fry.rotation_euler = (0.35 * ((i % 3) - 1), 0.28 * ((i % 4) - 1.5),
                              0.2 * i)
    # Steam curls + side vents + feet.
    steam_m = mat("SteamM", (0.95, 0.97, 0.99), roughness=1.0, alpha=0.55)
    for i, x in enumerate((-0.6, 0.0, 0.6)):
        puff = ball("SteamPuff", (x, -1.85, 2.55 + i * 0.42),
                    (0.34, 0.34, 0.30), steam_m, seg=14, rings=9)
        _anim_bob(puff, 0.16)
    for sx in (-1.48, 1.48):
        for i in range(4):
            box("FryerVent", (sx, 0.55, 2.5 + i * 0.34), (0.06, 1.5, 0.14),
                accent)
    for sx, sy in ((-1.05, -0.45), (1.05, -0.45), (-1.05, 1.55),
                   (1.05, 1.55)):
        cyl("FryerFoot", (sx, sy, 0.28), 0.17, 0.22, body_m, seg=13)


def _build_refrigerator():
    _podium(3.6, color=(0.11, 0.12, 0.14))
    steel = mat("FridgeSteel", (0.82, 0.84, 0.87), metallic=0.9, roughness=0.24)
    dark = mat("FridgeDark", (0.14, 0.14, 0.17), roughness=0.45)
    # French-door body, one door open showing shelves of food.
    box("FridgeBody", (0.55, 0.75, 2.85), (3.6, 2.15, 5.15), steel, bevel=0.10)
    box("FridgeInterior", (0.55, -0.38, 3.35), (3.15, 0.14, 3.9),
        mat("InteriorWhite", (0.96, 0.97, 0.98), roughness=0.5,
            emission=(0.92, 0.95, 1.0), emission_strength=0.45))
    food_cols = ((0.88, 0.32, 0.30), (0.35, 0.75, 0.42), (0.97, 0.72, 0.30),
                 (0.45, 0.65, 0.95), (0.94, 0.60, 0.78))
    for shelf_i, z in enumerate((2.15, 3.15, 4.15)):
        box("FridgeShelf", (0.55, -0.52, z - 0.42), (3.05, 0.42, 0.09),
            mat("ShelfGlass", (0.82, 0.92, 0.97), roughness=0.1, alpha=0.55))
        for i in range(5):
            col = food_cols[(i + shelf_i) % 5]
            if (i + shelf_i) % 2 == 0:
                cyl("FoodJar", (-0.75 + i * 0.65, -0.55, z - 0.08), 0.20,
                    0.55, mat("Jar%d" % ((i + shelf_i) % 5), col,
                              roughness=0.35), seg=14)
            else:
                box("FoodBox", (-0.75 + i * 0.65, -0.55, z - 0.10),
                    (0.42, 0.36, 0.58),
                    mat("FoodBox%d" % ((i + shelf_i) % 5), col,
                        roughness=0.6), bevel=0.04)
    # Left door closed with dispenser + screen; right door swung open.
    box("LeftDoor", (-0.38, -0.42, 3.85), (1.72, 0.20, 3.15), steel, bevel=0.06)
    box("Dispenser", (-0.75, -0.56, 3.95), (0.72, 0.10, 1.15), dark, bevel=0.05)
    box("DispenserGlow", (-0.75, -0.63, 4.32), (0.52, 0.05, 0.30),
        mat("DispGlow", (0.40, 0.85, 1.0), emission=(0.35, 0.82, 1.0),
            emission_strength=1.2))
    cyl("GlassUnder", (-0.75, -0.72, 3.42), 0.17, 0.42,
        mat("GlassCup", (0.82, 0.92, 0.97), roughness=0.08, alpha=0.45),
        seg=16)
    limb("LeftHandle", (0.38, -0.62, 3.15), (0.38, -0.62, 4.55), 0.055, dark,
         seg=10)
    door = box("RightDoorOpen", (2.85, -1.15, 3.85), (1.72, 0.20, 3.15), steel,
               bevel=0.06)
    door.rotation_euler = (0, 0, -0.85)
    for i, z in enumerate((2.85, 3.85, 4.85)):
        bin_box = box("DoorBin", (2.62 - i * 0.02, -1.52, z),
                      (1.35, 0.42, 0.62),
                      mat("BinWhite", (0.94, 0.95, 0.96), roughness=0.5),
                      bevel=0.05)
        bin_box.rotation_euler = (0, 0, -0.85)
        cyl("DoorBottle", (2.45, -1.62, z + 0.42), 0.15, 0.55,
            mat("BottleF%d" % i, food_cols[i], roughness=0.35), seg=13)
    # Freezer drawer below + magnets + note.
    box("FreezerDrawer", (0.55, -0.42, 1.05), (3.45, 0.20, 1.55), steel,
        bevel=0.06)
    limb("DrawerHandle", (-0.85, -0.62, 1.68), (1.95, -0.62, 1.68), 0.055, dark,
         seg=10)
    for i, col in enumerate(food_cols):
        ball("Magnet", (-1.05 + i * 0.34, -0.56, 5.15 - (i % 2) * 0.32), 0.09,
             mat("Magnet%d" % i, col, roughness=0.4), seg=11, rings=8)
    note = box("FridgeNote", (0.05, -0.55, 4.95), (0.62, 0.05, 0.78),
               mat("NoteWhite", (0.98, 0.96, 0.88), roughness=0.9))
    note.rotation_euler = (0, 0, 0.10)



def _build_camel():
    sand = mat("CamelSand", (0.90, 0.76, 0.52), roughness=1.0)
    ground_disc(8.6, sand, "GroundCamel")
    for x, y, r in ((-5.6, 3.8, 3.2), (5.8, 4.4, 3.8), (0.5, 6.4, 4.2)):
        ball("Dune", (x, y, -0.5), (r, r * 0.62, 1.15), sand, seg=22, rings=13)
    fur = mat("CamelFur", (0.80, 0.62, 0.42), roughness=0.95)
    fur2 = mat("CamelFur2", (0.68, 0.50, 0.33), roughness=0.95)
    dark = mat("CamelDark", (0.16, 0.12, 0.09), roughness=0.8)
    # Body with one hump, saddle blanket, long neck and head.
    ball("CamelBody", (0, 0, 2.85), (2.35, 1.05, 1.05), fur, seg=26, rings=16)
    ball("CamelHump", (-0.15, 0, 3.95), (1.05, 0.78, 0.85), fur,
         seg=22, rings=14)
    box("SaddleBlanket", (-0.15, 0, 4.62), (1.55, 1.75, 0.22),
        mat("BlanketRed", (0.78, 0.26, 0.30), roughness=0.92), bevel=0.07)
    box("SaddleTrim", (-0.15, 0, 4.78), (1.25, 1.45, 0.14),
        mat("BlanketGold", GOLD, metallic=0.6, roughness=0.45), bevel=0.05)
    limb("CamelNeckLow", (2.05, 0, 3.15), (2.95, 0, 4.35), 0.42, fur,
         r2=0.34, seg=14)
    limb("CamelNeckUp", (2.95, 0, 4.35), (3.55, 0, 5.35), 0.34, fur,
         r2=0.28, seg=14)
    head = ball("CamelHead", (3.95, 0, 5.55), (0.78, 0.42, 0.46), fur,
                seg=20, rings=13)
    _anim_bob(head, 0.05)
    ball("CamelMuzzle", (4.62, 0, 5.42), (0.38, 0.32, 0.32), fur2,
         seg=16, rings=10)
    for sy in (-0.34, 0.34):
        ball("CamelEye", (3.95, sy, 5.78), 0.09, dark, seg=10, rings=7)
        cone("CamelEar", (3.45, sy * 1.15, 6.05), 0.14, 0.34, fur2, seg=10)
    torus("CamelHalter", (4.35, 0, 5.48), 0.40, 0.05,
          mat("HalterRed", (0.80, 0.28, 0.32), roughness=0.7),
          rot=(0, 1.5708, 0), major=22, minor=6)
    # Four long legs with knees + wide feet, tail with tuft.
    for x, y, bend in ((1.65, -0.62, 0.25), (1.65, 0.62, -0.18),
                       (-1.75, -0.62, -0.22), (-1.75, 0.62, 0.28)):
        limb("CamelLegUp", (x, y, 2.45), (x + bend, y, 1.30), 0.30, fur,
             r2=0.22, seg=12)
        limb("CamelLegLow", (x + bend, y, 1.30), (x, y, 0.22), 0.20, fur2,
             r2=0.16, seg=11)
        ball("CamelFoot", (x + 0.12, y, 0.14), (0.42, 0.30, 0.15), fur2,
             seg=14, rings=9)
    limb("CamelTail", (-2.35, 0, 3.35), (-2.95, 0, 2.15), 0.11, fur2,
         r2=0.08, seg=9)
    ball("TailTuft", (-2.98, 0, 1.95), (0.20, 0.20, 0.34), dark,
         seg=12, rings=8)
    # Oasis corner: small pond, palms, jars, sun.
    cyl("OasisPond", (-4.9, -3.9, 0.10), 1.85, 0.18,
        mat("OasisWater", (0.16, 0.58, 0.72), roughness=0.12, alpha=0.94),
        seg=28)
    for x, y, sc in ((-6.6, -2.4, 1.05), (-3.4, -5.3, 0.9), (6.4, -3.8, 1.0)):
        _palm(x, y, sc, mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95),
              mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9),
              name="CamelPalm")
    for i, x in enumerate((3.6, 4.25)):
        cyl("ClayJar", (x, -3.3, 0.48), 0.36, 0.95,
            mat("JarClay", TERRACOTTA, roughness=0.9), r_top=0.22, seg=16)
    ball("DesertSun", (-7.4, 6.2, 7.8), 0.95,
         mat("SunGlowC", (1.0, 0.82, 0.42), emission=(1.0, 0.78, 0.35),
             emission_strength=1.7), seg=20, rings=13)


def _build_horse():
    ground_disc(8.4, mat("HorseGround", (0.52, 0.68, 0.42), roughness=1.0),
                "GroundHorse")
    coat = mat("HorseCoat", (0.55, 0.36, 0.24), roughness=0.82)
    coat2 = mat("HorseCoat2", (0.44, 0.28, 0.18), roughness=0.85)
    mane_m = mat("HorseMane", (0.16, 0.11, 0.08), roughness=0.95)
    white = mat("HorseWhite", (0.96, 0.94, 0.90), roughness=0.85)
    # Athletic body, arched neck, head with blaze, mane, tail.
    ball("HorseBody", (0, 0, 2.95), (2.45, 0.98, 1.02), coat, seg=26, rings=16)
    ball("HorseChest", (2.05, 0, 3.05), (0.95, 0.88, 0.95), coat,
         seg=20, rings=13)
    limb("HorseNeck", (2.45, 0, 3.45), (3.55, 0, 4.85), 0.52, coat,
         r2=0.38, seg=15)
    head = ball("HorseHead", (4.15, 0, 5.15), (0.95, 0.42, 0.50), coat,
                seg=20, rings=13)
    head.rotation_euler = (0, 0.35, 0)
    ball("HorseMuzzle", (4.95, 0, 4.88), (0.45, 0.34, 0.36), coat2,
         seg=16, rings=10)
    box("HorseBlaze", (4.72, 0, 5.22), (0.75, 0.20, 0.55), white, bevel=0.06)
    for sy in (-0.36, 0.36):
        ball("HorseEye", (4.05, sy, 5.38), 0.09,
             mat("HorseEyeM", (0.08, 0.06, 0.05), roughness=0.35),
             seg=10, rings=7)
        cone("HorseEar", (3.55, sy * 0.85, 5.85), 0.14, 0.46, coat2, seg=10)
        ball("HorseNostril", (5.32, sy * 0.55, 4.82), 0.08, mane_m,
             seg=9, rings=7)
    for i in range(7):
        t = i / 6
        ball("ManeTuft", (2.55 + t * 1.05, 0, 4.15 + t * 1.55),
             (0.34, 0.20, 0.55), mane_m, seg=13, rings=9)
    limb("HorseTail", (-2.45, 0, 3.55), (-3.25, 0, 1.95), 0.24, mane_m,
         r2=0.34, seg=12)
    # Saddle + bridle with gold bit rings.
    box("SaddleBlanketH", (-0.15, 0, 3.92), (1.65, 1.95, 0.20),
        mat("BlanketTeal", (0.18, 0.55, 0.60), roughness=0.92), bevel=0.07)
    box("Saddle", (-0.15, 0, 4.18), (1.25, 1.05, 0.34),
        mat("SaddleLeather", (0.38, 0.24, 0.15), roughness=0.65), bevel=0.10)
    torus("Bridle", (4.72, 0, 5.02), 0.44, 0.045,
          mat("BridleLeather", (0.30, 0.19, 0.12), roughness=0.65),
          rot=(0, 1.5708, 0), major=22, minor=6)
    # Legs: one foreleg raised in a proud pose, white socks, hooves.
    leg_specs = ((1.85, -0.58, 0.55, 1.15), (1.85, 0.58, 0.0, 0.0),
                 (-1.95, -0.58, -0.12, 0.0), (-1.95, 0.58, 0.18, 0.0))
    for x, y, bend, lift in leg_specs:
        limb("HorseLegUp", (x, y, 2.55), (x + bend, y, 1.35 + lift * 0.5),
             0.30, coat, r2=0.20, seg=12)
        limb("HorseLegLow", (x + bend, y, 1.35 + lift * 0.5),
             (x + bend * 1.7, y, 0.30 + lift), 0.18, coat, r2=0.14, seg=11)
        cyl("HorseSock", (x + bend * 1.7, y, 0.42 + lift), 0.17, 0.42, white,
            seg=12)
        cyl("HorseHoof", (x + bend * 1.7 + 0.05, y, 0.14 + lift), 0.20, 0.26,
            mane_m, seg=12)
    # Fence, hay bale, bucket, trees.
    fence_m = mat("FenceWood", WOOD, roughness=0.85)
    for i in range(7):
        box("FencePost", (-6.3 + i * 2.1, 4.6, 0.85), (0.20, 0.20, 1.7),
            fence_m)
    for z in (0.65, 1.25):
        box("FenceRail", (0, 4.6, z), (13.2, 0.14, 0.20), fence_m)
    cyl("HayBale", (-4.9, -3.6, 0.85), 0.85, 1.25,
        mat("HayGold", (0.92, 0.76, 0.40), roughness=1.0),
        rot=(1.5708, 0, 0), seg=22)
    cyl("WaterBucket", (4.6, -3.4, 0.42), 0.46, 0.82,
        mat("BucketBlue", (0.25, 0.50, 0.88), roughness=0.5), r_top=0.54,
        seg=18)
    tree(-6.7, 2.2, 1.25, mat("TrunkH", WOOD_DARK, roughness=1.0),
         mat("LeafH", (0.32, 0.58, 0.36), roughness=0.95), name="HorseTree")
    tree(6.9, 2.6, 1.05, mat("TrunkH", WOOD_DARK, roughness=1.0),
         mat("LeafH", (0.32, 0.58, 0.36), roughness=0.95), name="HorseTree2")


def _build_lion():
    ground_disc(8.6, mat("SavannaGround", (0.86, 0.72, 0.46), roughness=1.0),
                "GroundLion")
    fur = mat("LionFur", (0.85, 0.64, 0.38), roughness=0.92)
    fur2 = mat("LionFur2", (0.74, 0.53, 0.30), roughness=0.92)
    mane_m = mat("LionMane", (0.52, 0.32, 0.18), roughness=0.98)
    dark = mat("LionDark", (0.14, 0.10, 0.08), roughness=0.8)
    # Powerful body, huge mane, calm face.
    ball("LionBody", (-0.3, 0, 2.55), (2.35, 1.02, 1.02), fur,
         seg=26, rings=16)
    ball("LionChest", (1.65, 0, 2.70), (1.05, 0.95, 1.05), fur,
         seg=20, rings=13)
    mane = ball("LionManeBall", (2.75, 0, 3.55), (1.02, 1.28, 1.32), mane_m,
                seg=24, rings=15)
    _anim_bob(mane, 0.03)
    for i in range(12):
        a = i * math.pi / 6
        cone("ManeSpike", (2.62, 1.22 * math.cos(a), 3.55 + 1.28 * math.sin(a)),
             0.30, 0.72, mane_m, rot=(a + 1.5708, 0, 0), seg=9)
    ball("LionHead", (3.55, 0, 3.55), (0.78, 0.72, 0.74), fur,
         seg=22, rings=14)
    ball("LionMuzzle", (4.22, 0, 3.32), (0.42, 0.46, 0.38),
         mat("LionMuzzleM", (0.94, 0.82, 0.64), roughness=0.9),
         seg=16, rings=10)
    ball("LionNose", (4.58, 0, 3.52), (0.16, 0.24, 0.15),
         mat("LionNoseM", (0.55, 0.30, 0.30), roughness=0.7), seg=12, rings=8)
    for sy in (-0.42, 0.42):
        ball("LionEye", (4.05, sy, 3.88), 0.10, dark, seg=10, rings=7)
        ball("LionEar", (3.25, sy * 1.55, 4.32), 0.24, fur2, seg=13, rings=9)
    # Legs with big paws, tail with tuft, sitting cub beside him.
    for x, y in ((1.55, -0.62), (1.55, 0.62), (-1.95, -0.62), (-1.95, 0.62)):
        limb("LionLeg", (x, y, 2.15), (x, y, 0.35), 0.36, fur, r2=0.30,
             seg=13)
        ball("LionPaw", (x + 0.22, y, 0.26), (0.52, 0.40, 0.27), fur2,
             seg=15, rings=9)
        for t in (-0.20, 0.0, 0.20):
            ball("LionToe", (x + 0.68, y + t, 0.24), 0.11, fur2,
                 seg=9, rings=7)
    limb("LionTail", (-2.65, 0, 3.05), (-3.65, 0.5, 1.55), 0.13, fur2,
         r2=0.10, seg=10)
    ball("LionTuft", (-3.72, 0.55, 1.38), (0.26, 0.26, 0.36), mane_m,
         seg=13, rings=9)
    ball("CubBody", (2.9, -2.9, 0.72), (0.85, 0.52, 0.52), fur,
         seg=18, rings=11)
    ball("CubHead", (3.85, -2.9, 1.12), 0.46, fur, seg=17, rings=11)
    for sy in (-0.34, 0.34):
        ball("CubEar", (3.68, -2.9 + sy, 1.55), 0.16, fur2, seg=11, rings=8)
        limb("CubLeg", (3.45, -2.9 + sy * 0.8, 0.55),
             (3.55, -2.9 + sy * 0.8, 0.12), 0.15, fur, seg=10)
    # Acacia tree, rocks, grass tufts, sun.
    limb("AcaciaTrunk", (-5.6, 3.4, 0), (-5.2, 3.4, 3.1), 0.26,
         mat("AcaciaBark", (0.42, 0.30, 0.20), roughness=1.0), r2=0.17, seg=11)
    for dx, dy in ((-1.7, 0), (0, 0.9), (1.7, -0.3), (0.4, -1.1)):
        limb("AcaciaBranch", (-5.2, 3.4, 3.0), (-5.2 + dx, 3.4 + dy, 4.15),
             0.11, mat("AcaciaBark", (0.42, 0.30, 0.20), roughness=1.0),
             r2=0.06, seg=8)
        ball("AcaciaCanopy", (-5.2 + dx, 3.4 + dy, 4.45), (1.45, 1.25, 0.42),
             mat("AcaciaLeaf", (0.42, 0.62, 0.34), roughness=0.95),
             seg=18, rings=11)
    for x, y, r in ((6.3, 3.6, 0.9), (-6.9, -3.2, 0.7), (5.4, -5.0, 0.55)):
        ball("SavannaRock", (x, y, r * 0.55), (r * 1.35, r, r * 0.8),
             mat("RockSav", (0.62, 0.56, 0.50), roughness=1.0),
             seg=15, rings=10)
    grass_m = mat("DryGrass", (0.82, 0.70, 0.38), roughness=1.0)
    for i in range(10):
        x = -6.5 + i * 1.45
        y = -5.6 + (i % 3) * 0.7
        cone("GrassTuft", (x, y, 0.42), 0.30, 0.85, grass_m, seg=9)
    ball("SavannaSun", (7.6, 6.4, 7.6), 0.95,
         mat("SunGlowL", (1.0, 0.80, 0.40), emission=(1.0, 0.76, 0.32),
             emission_strength=1.7), seg=20, rings=13)


def _build_shark():
    ground_disc(9.4, mat("SeaFloor", (0.76, 0.70, 0.54), roughness=1.0),
                "GroundShark")
    box("WaterVolume", (0, 1.5, 5.6), (19.0, 9.0, 0.18),
        mat("SurfaceWater", (0.35, 0.75, 0.92), roughness=0.1, alpha=0.45))
    skin = mat("SharkSkin", (0.42, 0.55, 0.68), roughness=0.55)
    belly = mat("SharkBelly", (0.94, 0.96, 0.97), roughness=0.6)
    dark = mat("SharkDark", (0.08, 0.10, 0.13), roughness=0.6)
    # Torpedo body, white belly, pointed snout, open jaw with teeth.
    ball("SharkBody", (0, 0, 3.1), (3.6, 1.05, 1.12), skin, seg=30, rings=17)
    ball("SharkBellyBall", (0.25, 0, 2.62), (3.15, 0.92, 0.82), belly,
         seg=26, rings=15)
    cone("SharkSnout", (3.95, 0, 3.18), 0.78, 1.55, skin,
         rot=(0, 1.5708, 0), seg=20)
    jaw = ball("SharkJaw", (3.55, 0, 2.42), (1.05, 0.72, 0.42), belly,
               seg=20, rings=12)
    jaw.rotation_euler = (0, 0.28, 0)
    ball("MouthDark", (3.95, 0, 2.82), (0.72, 0.58, 0.34),
         mat("MouthM", (0.45, 0.16, 0.20), roughness=0.8), seg=16, rings=10)
    tooth_m = mat("ToothWhite", (0.98, 0.98, 0.96), roughness=0.35)
    for i in range(7):
        y = -0.54 + i * 0.18
        cone("ToothTop", (4.42, y, 2.86), 0.075, 0.30, tooth_m,
             rot=(3.1416, 0, 0), seg=7)
        cone("ToothBottom", (4.30, y, 2.55), 0.065, 0.24, tooth_m, seg=7)
    for sy in (-0.82, 0.82):
        ball("SharkEye", (3.35, sy, 3.48), 0.13, dark, seg=11, rings=8)
        for g in range(3):
            box("GillSlit", (2.35 - g * 0.28, sy * 1.02, 3.15),
                (0.09, 0.06, 0.85), dark)
    # Dorsal, pectoral and tail fins.
    dorsal = cone("DorsalFin", (-0.35, 0, 4.75), 0.95, 1.85, skin, seg=4)
    dorsal.scale = (1.0, 0.22, 1.0)
    dorsal.rotation_euler = (0, -0.35, 0)
    for sy in (-1, 1):
        fin = cone("PectoralFin", (1.55, sy * 1.55, 2.45), 0.85, 2.15, skin,
                   seg=4)
        fin.scale = (1.0, 1.0, 0.20)
        fin.rotation_euler = (sy * 1.15, 0.45, 0)
        fin2 = cone("PelvicFin", (-1.85, sy * 0.95, 2.30), 0.55, 1.25, skin,
                    seg=4)
        fin2.scale = (1.0, 1.0, 0.20)
        fin2.rotation_euler = (sy * 1.05, 0.35, 0)
    tail_top = cone("TailTop", (-4.15, 0, 3.95), 0.85, 2.3, skin, seg=4)
    tail_top.scale = (1.0, 0.20, 1.0)
    tail_top.rotation_euler = (0, 0.55, 0)
    tail_low = cone("TailLow", (-4.05, 0, 2.45), 0.65, 1.55, skin, seg=4)
    tail_low.scale = (1.0, 0.20, 1.0)
    tail_low.rotation_euler = (0, -0.65, 0)
    _anim_bob(tail_top, 0.06)
    # Remora fish, bubbles, coral + seaweed on the floor.
    for x, y, z in ((0.6, -0.95, 2.35), (-1.4, 0.95, 2.45)):
        ball("Remora", (x, y, z), (0.62, 0.20, 0.22),
             mat("RemoraM", (0.55, 0.62, 0.70), roughness=0.6),
             seg=14, rings=9)
    bubble_m = mat("BubbleM", (0.85, 0.95, 1.0), roughness=0.05, alpha=0.45)
    for i in range(10):
        b = ball("Bubble", (3.9 + (i % 3) * 0.35, -1.6 + (i % 4) * 0.8,
                            3.6 + i * 0.24), 0.13 + (i % 3) * 0.05, bubble_m,
                 seg=12, rings=8)
        _anim_bob(b, 0.14)
    coral_cols = ((0.95, 0.50, 0.55), (0.98, 0.62, 0.35), (0.70, 0.48, 0.92))
    for i, (x, y) in enumerate(((-6.2, -3.4), (6.4, -3.8), (-4.6, 3.9),
                                (5.2, 4.2))):
        for j in range(4):
            limb("CoralBranch", (x, y, 0.1),
                 (x + (j - 1.5) * 0.34, y + (j % 2) * 0.3, 0.95 + j * 0.16),
                 0.13, mat("Coral%d" % i, coral_cols[i % 3], roughness=0.8),
                 r2=0.08, seg=9)
        ball("Seaweed", (x + 1.15, y - 0.4, 0.75), (0.34, 0.30, 0.85),
             mat("SeaweedM", (0.28, 0.66, 0.42), roughness=0.9),
             seg=13, rings=9)


def _build_fire_truck():
    ground_disc(9.0, mat("FireGround", (0.42, 0.42, 0.45), roughness=1.0),
                "GroundFire")
    box("RoadFire", (0, -4.4, 0.06), (17.0, 3.4, 0.1),
        mat("AsphaltF", (0.20, 0.20, 0.22), roughness=0.95))
    red = mat("FireRed", (0.84, 0.20, 0.20), metallic=0.25, roughness=0.38)
    white = mat("FireWhite", (0.96, 0.96, 0.95), roughness=0.4)
    chrome = mat("FireChrome", (0.86, 0.87, 0.90), metallic=1.0, roughness=0.2)
    glass = mat("FireGlass", (0.45, 0.72, 0.92), roughness=0.1, alpha=0.6)
    # Cab + body with shutter doors, stripe, ladder on top.
    box("FireBody", (-1.15, 0, 2.35), (6.3, 2.55, 2.9), red, bevel=0.12)
    box("FireCab", (3.35, 0, 2.05), (2.7, 2.55, 2.35), red, bevel=0.16)
    box("CabGlass", (4.05, 0, 2.78), (1.15, 2.25, 1.05), glass, bevel=0.06)
    for sy in (-1.30, 1.30):
        box("SideGlass", (3.55, sy, 2.78), (1.7, 0.08, 0.95), glass)
        box("WhiteStripe", (-0.35, sy, 1.72), (9.6, 0.07, 0.52), white)
        for i in range(3):
            box("Shutter", (-3.15 + i * 1.95, sy, 2.85), (1.65, 0.08, 1.55),
                chrome, bevel=0.04)
            for j in range(4):
                box("ShutterLine", (-3.15 + i * 1.95, sy * 1.03,
                                    2.35 + j * 0.34), (1.55, 0.05, 0.07),
                    mat("ShutterDark", (0.45, 0.47, 0.52), metallic=0.8,
                        roughness=0.4))
    box("BumperFire", (4.85, 0, 1.02), (0.42, 2.6, 0.72), chrome, bevel=0.08)
    for sy in (-0.92, 0.92):
        cyl("HeadlightF", (4.78, sy, 1.72), 0.24, 0.16,
            mat("HeadGlowF", (1.0, 0.92, 0.66), emission=(1.0, 0.88, 0.55),
                emission_strength=1.4), rot=(0, 1.5708, 0), seg=16)
    # Light bar with flashing beacons.
    box("LightBar", (3.35, 0, 3.42), (1.15, 2.3, 0.30),
        mat("LightBarDark", (0.12, 0.12, 0.15), roughness=0.5), bevel=0.06)
    for i, sy in enumerate((-0.85, -0.30, 0.30, 0.85)):
        beacon = ball("BeaconF", (3.35, sy, 3.68), 0.20,
                      mat("BeaconBlue" if i % 2 == 0 else "BeaconRedF",
                          (0.30, 0.60, 1.0) if i % 2 == 0 else
                          (1.0, 0.30, 0.28),
                          emission=(0.25, 0.55, 1.0) if i % 2 == 0 else
                          (1.0, 0.25, 0.22), emission_strength=2.2),
                      seg=13, rings=9)
        _anim_pulse(beacon, 0.22)
    # Aerial ladder raised toward a small building with flames.
    for sy in (-0.42, 0.42):
        limb("LadderRail", (-2.6, sy, 4.05), (2.9, sy, 7.6), 0.09, chrome,
             seg=9)
    for i in range(11):
        t = i / 10
        limb("LadderRung", (-2.6 + t * 5.5, -0.42, 4.05 + t * 3.55),
             (-2.6 + t * 5.5, 0.42, 4.05 + t * 3.55), 0.055, chrome, seg=8)
    cyl("LadderBase", (-2.6, 0, 3.92), 0.62, 0.42, chrome, seg=20)
    box("BurningHouse", (6.9, 3.9, 2.1), (3.6, 3.2, 4.2),
        mat("HouseWallF", (0.88, 0.80, 0.70), roughness=0.9), bevel=0.08)
    prism("HouseRoofF", (6.9, 3.9, 4.75), 4.0, 3.6, 1.15,
          mat("RoofTerra", TERRACOTTA, roughness=0.9))
    for i, (dx, dz) in enumerate(((-0.9, 5.6), (0.1, 6.05), (1.0, 5.7))):
        flame = cone("Flame", (6.9 + dx, 3.9, dz), 0.48, 1.45,
                     mat("FlameM%d" % i, (1.0, 0.55, 0.20), roughness=0.6,
                         emission=(1.0, 0.48, 0.14), emission_strength=2.0),
                     seg=12)
        _anim_pulse(flame, 0.16)
    for i in range(7):
        t = i / 6
        ball("WaterJet", (3.15 + t * 3.1, 1.4 + t * 2.1, 7.75 - t * 1.5),
             0.17, mat("JetWaterF", (0.55, 0.85, 1.0), roughness=0.1,
                       alpha=0.8), seg=11, rings=8)
    # Wheels, hose reel, cones, hydrant.
    for x in (3.35, -2.85, -0.95):
        for sy in (-1.32, 1.32):
            cyl("FireWheel", (x, sy, 0.78), 0.78, 0.42,
                mat("TyreF", (0.08, 0.08, 0.09), roughness=0.9),
                rot=(1.5708, 0, 0), seg=24)
            cyl("FireHub", (x, sy * 1.04, 0.78), 0.36, 0.46, chrome,
                rot=(1.5708, 0, 0), seg=18)
    torus("HoseReel", (-4.55, -1.05, 2.55), 0.72, 0.24,
          mat("HoseYellow", (0.97, 0.78, 0.30), roughness=0.8),
          rot=(1.5708, 0, 0), major=28, minor=10)
    for x, y in ((5.9, -3.6), (3.9, -4.5), (-4.9, -4.2)):
        cone("TrafficCone", (x, y, 0.55), 0.42, 1.1,
             mat("ConeOrange", (0.96, 0.52, 0.20), roughness=0.7), seg=16)
        cyl("ConeStripe", (x, y, 0.62), 0.30, 0.22, white, seg=16)
    cyl("Hydrant", (-6.3, -3.4, 0.62), 0.34, 1.05, red, seg=16)
    ball("HydrantTop", (-6.3, -3.4, 1.28), 0.34, red, seg=15, rings=10)
    for a in (0, 2.1, 4.2):
        cyl("HydrantCap", (-6.3 + 0.40 * math.cos(a),
                           -3.4 + 0.40 * math.sin(a), 0.85), 0.15, 0.24,
            chrome, rot=(1.5708, 0, a), seg=12)


def _build_excavator():
    ground_disc(9.2, mat("SiteGround", (0.78, 0.66, 0.48), roughness=1.0),
                "GroundSite")
    yellow = mat("ExcYellow", (0.97, 0.72, 0.20), metallic=0.3, roughness=0.42)
    dark = mat("ExcDark", (0.14, 0.14, 0.16), roughness=0.6)
    steel = mat("ExcSteel", (0.62, 0.64, 0.68), metallic=0.85, roughness=0.35)
    glass = mat("ExcGlass", (0.45, 0.72, 0.92), roughness=0.1, alpha=0.55)
    # Tracks with road wheels.
    for sy in (-1.35, 1.35):
        box("Track", (0, sy, 0.62), (5.4, 1.05, 1.15), dark, bevel=0.42)
        for i in range(5):
            cyl("RoadWheel", (-2.05 + i * 1.02, sy * 1.06, 0.62), 0.42, 0.16,
                steel, rot=(1.5708, 0, 0), seg=18)
        for i in range(9):
            box("TrackPad", (-2.45 + i * 0.61, sy, 0.10), (0.48, 1.12, 0.18),
                steel)
    cyl("SlewRing", (0, 0, 1.42), 1.85, 0.5, steel, seg=28)
    # Rotating upper body: cab, engine deck, counterweight, vents.
    box("ExcBody", (-0.55, 0, 2.75), (4.6, 3.1, 2.15), yellow, bevel=0.18)
    box("Counterweight", (-2.95, 0, 2.65), (0.85, 3.0, 2.0), yellow, bevel=0.30)
    box("Cab", (1.05, -1.05, 3.55), (1.85, 1.55, 2.5), yellow, bevel=0.12)
    box("CabGlassFront", (1.98, -1.05, 3.85), (0.10, 1.32, 1.65), glass)
    box("CabGlassSide", (1.05, -1.86, 3.85), (1.55, 0.08, 1.65), glass)
    for i in range(4):
        box("EngineVent", (-1.85, 1.58, 2.35 + i * 0.42), (1.9, 0.07, 0.20),
            dark)
    cyl("Exhaust", (-2.25, 0.95, 4.25), 0.16, 0.95, dark, seg=13)
    ball("BeaconExc", (1.05, -1.05, 5.02), 0.17,
         mat("BeaconAmber", (1.0, 0.68, 0.22), emission=(1.0, 0.62, 0.16),
             emission_strength=1.9), seg=13, rings=9)
    # Boom, stick, hydraulic cylinders, toothed bucket digging a pile.
    limb("Boom", (1.55, 0.55, 3.55), (4.55, 0.55, 6.15), 0.52, yellow,
         r2=0.40, seg=14)
    limb("BoomTwin", (1.55, -0.15, 3.55), (4.55, -0.15, 6.15), 0.52, yellow,
         r2=0.40, seg=14)
    limb("Stick", (4.55, 0.20, 6.15), (7.05, 0.20, 3.55), 0.40, yellow,
         r2=0.30, seg=13)
    limb("HydraulicBoom", (0.55, 0.20, 3.15), (3.35, 0.20, 5.35), 0.17, steel,
         r2=0.12, seg=11)
    limb("HydraulicStick", (3.55, 0.20, 6.55), (5.85, 0.20, 4.95), 0.15, steel,
         r2=0.11, seg=11)
    bucket = box("Bucket", (7.55, 0.20, 2.55), (1.55, 1.85, 1.35), dark,
                 bevel=0.16)
    bucket.rotation_euler = (0, 0.55, 0)
    for i in range(5):
        tooth = cone("BucketTooth", (8.35, -0.55 + i * 0.38, 1.85), 0.13, 0.62,
                     steel, seg=9)
        tooth.rotation_euler = (0, 2.25, 0)
    ball("DirtInBucket", (7.45, 0.20, 3.15), (0.72, 0.85, 0.45),
         mat("DirtM", (0.48, 0.36, 0.24), roughness=1.0), seg=16, rings=10)
    # Dirt piles, rocks, barriers, pipes.
    for x, y, r in ((7.9, -2.6, 2.1), (-6.4, -3.8, 1.7), (4.9, 4.9, 1.45)):
        cone("DirtPile", (x, y, r * 0.52), r, r * 1.05,
             mat("DirtM", (0.48, 0.36, 0.24), roughness=1.0), seg=20)
    for i in range(6):
        ball("SiteRock", (-5.5 + i * 0.75, -5.6 + (i % 2) * 0.6, 0.34),
             0.36, mat("RockSite", (0.60, 0.56, 0.52), roughness=1.0),
             seg=12, rings=8)
    for i, x in enumerate((-6.2, -3.9, 6.4)):
        box("Barrier", (x, 5.9, 0.72), (2.1, 0.28, 1.05),
            mat("BarrierWhite", (0.96, 0.95, 0.93), roughness=0.7), bevel=0.06)
        box("BarrierStripe", (x, 5.73, 0.72), (2.1, 0.06, 0.34),
            mat("BarrierOrange", (0.96, 0.52, 0.20), roughness=0.7))
    for i in range(3):
        cyl("Pipe", (-6.6, 1.8 - i * 0.95, 0.52), 0.46, 3.1,
            mat("PipeConcrete", (0.74, 0.73, 0.70), roughness=0.85),
            rot=(0, 1.5708, 0), seg=20)


def _build_violin():
    _podium(3.4, color=(0.10, 0.08, 0.10))
    varnish = mat("ViolinVarnish", (0.62, 0.30, 0.14), roughness=0.32)
    varnish2 = mat("ViolinVarnish2", (0.72, 0.38, 0.18), roughness=0.30)
    ebony = mat("Ebony", (0.10, 0.08, 0.08), roughness=0.45)
    maple = mat("Maple", (0.86, 0.68, 0.46), roughness=0.6)
    # Body from two bouts + waist, tilted up like a product shot.
    lower = ball("LowerBout", (0, -1.15, 1.55), (1.85, 1.65, 0.52), varnish,
                 seg=28, rings=16)
    upper = ball("UpperBout", (0, 1.35, 2.35), (1.42, 1.30, 0.48), varnish2,
                 seg=26, rings=15)
    waist = ball("ViolinWaist", (0, 0.15, 1.98), (1.18, 1.05, 0.46), varnish,
                 seg=24, rings=14)
    for obj in (lower, upper, waist):
        obj.rotation_euler = (0.32, 0, 0)
    # F-holes, bridge, tailpiece, chin rest.
    for sx in (-0.82, 0.82):
        fhole = box("FHole", (sx, -0.15, 2.52), (0.16, 1.05, 0.07), ebony,
                    bevel=0.05)
        fhole.rotation_euler = (0.32, 0, sx * 0.22)
        ball("FHoleDot", (sx, 0.42, 2.68), 0.13, ebony, seg=11, rings=8)
    box("Bridge", (0, -0.18, 2.72), (1.15, 0.16, 0.52), maple, bevel=0.04)
    tail = box("Tailpiece", (0, -1.75, 2.28), (0.85, 1.35, 0.16), ebony,
               bevel=0.07)
    tail.rotation_euler = (0.32, 0, 0)
    cyl("ChinRest", (-0.95, -2.15, 2.28), 0.52, 0.14, ebony, seg=22)
    # Neck, fingerboard, scroll, pegs.
    limb("ViolinNeck", (0, 2.15, 2.62), (0, 4.05, 3.42), 0.30, varnish2,
         r2=0.24, seg=13)
    board = box("Fingerboard", (0, 2.55, 3.12), (0.72, 3.3, 0.16), ebony,
                bevel=0.05)
    board.rotation_euler = (0.42, 0, 0)
    torus("Scroll", (0, 4.55, 3.85), 0.42, 0.17, varnish2,
          rot=(0, 1.5708, 0), major=26, minor=9)
    ball("ScrollCentre", (0, 4.55, 3.85), 0.20, varnish, seg=14, rings=9)
    for i, (sy, z) in enumerate(((-1, 3.55), (1, 3.80), (-1, 4.05),
                                 (1, 4.28))):
        limb("Peg", (0, 3.95 + i * 0.22, z), (sy * 0.72, 3.95 + i * 0.22, z),
             0.075, ebony, seg=9)
        ball("PegHead", (sy * 0.82, 3.95 + i * 0.22, z), (0.14, 0.24, 0.14),
             ebony, seg=11, rings=8)
    # Four strings from tailpiece to pegbox.
    string_m = mat("StringSilver", (0.88, 0.89, 0.92), metallic=0.9,
                   roughness=0.25)
    for i in range(4):
        x = -0.27 + i * 0.18
        limb("ViolinString", (x, -1.95, 2.48), (x * 0.8, 4.15, 3.92), 0.022,
             string_m, seg=6)
    # Bow resting diagonally + rosin block + music stand hint.
    limb("BowStick", (-2.55, -2.65, 0.95), (2.35, 1.55, 2.35), 0.055,
         mat("BowWood", (0.42, 0.24, 0.14), roughness=0.5), seg=9)
    limb("BowHair", (-2.45, -2.82, 0.82), (2.28, 1.42, 2.20), 0.028,
         mat("BowHairM", (0.96, 0.94, 0.88), roughness=0.8), seg=7)
    box("BowFrog", (-2.25, -2.38, 1.10), (0.34, 0.42, 0.20), ebony, bevel=0.04)
    box("Rosin", (2.35, -2.45, 0.62), (0.72, 0.72, 0.34),
        mat("RosinAmber", (0.94, 0.66, 0.30), roughness=0.35, alpha=0.85),
        bevel=0.08)
    note_m = mat("NoteGold", GOLD, metallic=0.8, roughness=0.3,
                 emission=GOLD, emission_strength=0.6)
    for x, y, z in ((-2.7, 1.9, 3.6), (2.75, 0.6, 4.1), (2.45, 2.6, 3.2)):
        ball("MusicNote", (x, y, z), (0.26, 0.20, 0.20), note_m,
             seg=13, rings=9)
        limb("NoteStem", (x + 0.22, y, z), (x + 0.22, y, z + 0.85), 0.045,
             note_m, seg=7)


def _build_siwa_oasis():
    ground_disc(10.0, mat("SiwaSand", (0.90, 0.78, 0.55), roughness=1.0),
                "GroundSiwa")
    # Salt lake with white salt crust edge.
    cyl("SaltLake", (2.6, -3.9, 0.12), 4.1, 0.22,
        mat("SaltWater", (0.35, 0.80, 0.88), roughness=0.08, alpha=0.94),
        seg=36)
    torus("SaltCrust", (2.6, -3.9, 0.24), 4.05, 0.20,
          mat("SaltWhite", (0.98, 0.98, 0.97), roughness=0.85),
          major=42, minor=8)
    for i in range(6):
        a = i * 1.15
        ball("SaltCrystal", (2.6 + 3.1 * math.cos(a), -3.9 + 3.1 * math.sin(a),
                             0.38), 0.30,
             mat("CrystalWhite", (0.99, 0.99, 1.0), roughness=0.35),
             seg=10, rings=7)
    # Shali fortress hill of mud-brick houses.
    mud = mat("MudBrick", (0.80, 0.66, 0.48), roughness=0.98)
    mud2 = mat("MudBrick2", (0.70, 0.55, 0.39), roughness=0.98)
    cone("ShaliHill", (-3.4, 2.6, 1.55), 4.3, 3.1, mud2, seg=26)
    house_specs = ((-5.3, 1.4, 2.2), (-3.9, 1.1, 2.9), (-2.2, 1.5, 2.5),
                   (-4.7, 3.2, 3.4), (-3.2, 3.0, 4.1), (-1.8, 3.4, 3.2),
                   (-3.9, 4.7, 3.9), (-2.6, 4.9, 4.6))
    for i, (x, y, z) in enumerate(house_specs):
        box("MudHouse", (x, y, z), (1.35, 1.25, 1.65),
            mud if i % 2 == 0 else mud2, bevel=0.07)
        box("MudWindow", (x, y - 0.66, z + 0.25), (0.42, 0.07, 0.62),
            mat("WindowDarkS", (0.22, 0.16, 0.12), roughness=0.9))
        cyl("RoofBeam", (x, y - 0.72, z + 0.88), 0.07, 1.25,
            mat("BeamWood", WOOD_DARK, roughness=0.9), rot=(0, 1.5708, 0),
            seg=9)
    cyl("ShaliTower", (-3.3, 3.6, 5.65), 0.72, 2.3, mud, r_top=0.58, seg=16)
    cone("ShaliTowerTop", (-3.3, 3.6, 7.15), 0.78, 0.85, mud2, seg=16)
    # Palm grove + olive trees + spring pool.
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    for x, y, sc in ((-0.6, -1.2, 1.15), (1.1, 0.6, 1.0), (-1.9, 0.9, 0.9),
                     (4.9, 1.6, 1.1), (6.6, 0.2, 0.95), (-6.9, -1.6, 1.0),
                     (0.4, 4.9, 1.05), (3.1, 4.2, 0.9)):
        _palm(x, y, sc, trunk, leaf, name="SiwaPalm")
    for x, y in ((-1.2, -4.6), (6.9, -5.4), (-5.8, 5.6)):
        tree(x, y, 0.95, trunk, mat("OliveLeaf", (0.48, 0.60, 0.42),
                                    roughness=0.95), name="OliveTree")
    cyl("CleopatraSpring", (-4.7, -4.3, 0.14), 1.65, 0.26,
        mat("SpringWater", (0.20, 0.68, 0.78), roughness=0.08, alpha=0.94),
        seg=30)
    torus("SpringRim", (-4.7, -4.3, 0.28), 1.62, 0.16, mud2, major=34, minor=8)
    ball("SiwaSun", (8.0, 6.8, 8.2), 0.95,
         mat("SunGlowS", (1.0, 0.82, 0.44), emission=(1.0, 0.78, 0.36),
             emission_strength=1.7), seg=20, rings=13)


def _build_mangrove_forest():
    ground_disc(10.2, mat("MudFlat", (0.52, 0.48, 0.40), roughness=1.0),
                "GroundMangrove")
    box("TidalWater", (0, -4.6, 0.16), (19.0, 6.4, 0.22),
        mat("TidalM", (0.18, 0.58, 0.70), roughness=0.10, alpha=0.92))
    trunk = mat("MangroveBark", (0.42, 0.32, 0.24), roughness=1.0)
    leaf = mat("MangroveLeaf", (0.26, 0.60, 0.36), roughness=0.92)
    leaf2 = mat("MangroveLeaf2", (0.34, 0.68, 0.40), roughness=0.92)
    # Mangrove trees on arching stilt roots.
    tree_specs = ((-6.4, 1.8, 1.15), (-3.4, 3.4, 1.3), (-0.2, 2.2, 1.05),
                  (3.1, 3.6, 1.25), (6.3, 1.9, 1.1), (-4.9, -1.3, 0.95),
                  (0.9, -0.9, 1.0), (5.2, -1.6, 0.9))
    for x, y, sc in tree_specs:
        for i in range(6):
            a = i * math.pi / 3
            limb("StiltRoot", (x + 1.05 * sc * math.cos(a),
                               y + 1.05 * sc * math.sin(a), 0.05),
                 (x, y, 1.55 * sc), 0.10 * sc, trunk, r2=0.07 * sc, seg=8)
        limb("MangroveTrunk", (x, y, 1.35 * sc), (x + 0.25 * sc, y, 3.0 * sc),
             0.24 * sc, trunk, r2=0.16 * sc, seg=11)
        for dx, dy, dz, r in ((0, 0, 3.75, 1.55), (-1.05, 0.35, 3.30, 1.05),
                              (1.05, -0.25, 3.40, 1.10), (0.25, 0.95, 3.55,
                                                         0.95)):
            ball("MangroveCanopy", (x + dx * sc, y + dy * sc, dz * sc),
                 (r * sc, r * 0.9 * sc, r * 0.72 * sc),
                 leaf if dx == 0 else leaf2, seg=18, rings=11)
        for i in range(3):
            a = i * 2.1 + x
            limb("Propagule", (x + 0.8 * math.cos(a), y + 0.8 * math.sin(a),
                               2.9 * sc),
                 (x + 0.8 * math.cos(a), y + 0.8 * math.sin(a), 2.25 * sc),
                 0.055, leaf2, r2=0.02, seg=7)
    # Mudskippers, crabs, egret, small boat.
    for x, y in ((-2.6, -4.2), (1.8, -5.3), (4.6, -3.9)):
        ball("Mudskipper", (x, y, 0.42), (0.52, 0.24, 0.24),
             mat("SkipperM", (0.55, 0.62, 0.58), roughness=0.7),
             seg=14, rings=9)
        for sy in (-0.16, 0.16):
            ball("SkipperEye", (x + 0.38, y + sy, 0.68), 0.09,
                 mat("EyeDarkM", (0.08, 0.08, 0.09), roughness=0.5),
                 seg=9, rings=7)
    crab_m = mat("CrabRed", (0.86, 0.36, 0.28), roughness=0.65)
    for x, y in ((-5.4, -5.6), (3.3, -6.3)):
        ball("CrabBody", (x, y, 0.38), (0.52, 0.40, 0.24), crab_m,
             seg=15, rings=9)
        for sx in (-1, 1):
            ball("CrabClaw", (x + sx * 0.68, y - 0.38, 0.44), 0.24, crab_m,
                 seg=12, rings=8)
            for leg_i in range(3):
                limb("CrabLeg", (x + sx * 0.45, y + (leg_i - 1) * 0.28, 0.34),
                     (x + sx * 1.02, y + (leg_i - 1) * 0.48, 0.16), 0.05,
                     crab_m, seg=7)
    white = mat("EgretWhite", (0.97, 0.97, 0.96), roughness=0.85)
    ball("EgretBody", (-1.6, -2.9, 1.55), (0.72, 0.42, 0.46), white,
         seg=17, rings=11)
    limb("EgretNeck", (-1.05, -2.9, 1.75), (-0.55, -2.9, 2.55), 0.13, white,
         r2=0.10, seg=10)
    ball("EgretHead", (-0.42, -2.9, 2.66), 0.24, white, seg=14, rings=9)
    cone("EgretBeak", (0.05, -2.9, 2.60), 0.09, 0.72,
         mat("BeakGold", (0.97, 0.72, 0.28), roughness=0.6),
         rot=(0, 1.5708, 0), seg=10)
    for sy in (-0.20, 0.20):
        limb("EgretLeg", (-1.6, -2.9 + sy, 1.25), (-1.6, -2.9 + sy, 0.22),
             0.045, mat("EgretLegM", (0.20, 0.18, 0.16), roughness=0.8), seg=8)
    box("BoatHullM", (6.9, -5.2, 0.55), (2.9, 1.15, 0.62),
        mat("BoatWoodM", WOOD, roughness=0.8), bevel=0.14)
    box("BoatBench", (6.9, -5.2, 0.92), (2.3, 0.85, 0.14),
        mat("BoatWoodM", WOOD, roughness=0.8))


def _build_desert_dunes():
    sand = mat("DuneSand", (0.92, 0.76, 0.50), roughness=1.0)
    sand2 = mat("DuneSand2", (0.88, 0.68, 0.42), roughness=1.0)
    ground_disc(11.0, sand, "GroundDunes")
    # Rolling dune ridges with sharp crests.
    dune_specs = ((-6.5, 4.8, 5.2, 2.6), (0.5, 6.2, 6.2, 3.2),
                  (7.0, 4.6, 5.0, 2.4), (-7.6, -0.6, 4.4, 1.9),
                  (7.8, -1.2, 4.6, 2.0), (-3.8, -5.9, 5.4, 1.7),
                  (4.6, -6.3, 5.8, 1.85))
    for x, y, r, h in dune_specs:
        ball("DuneMound", (x, y, -h * 0.32), (r, r * 0.58, h), sand,
             seg=26, rings=15)
        crest = torus("DuneCrest", (x, y - r * 0.18, h * 0.60), r * 0.72, 0.10,
                      sand2, major=36, minor=7)
        crest.scale = (1.0, 0.55, 0.45)
    # Footprints trail + dry shrubs + rocks + distant mesa.
    for i in range(9):
        x = -4.4 + i * 1.05
        y = -3.3 + math.sin(i * 0.9) * 0.55 + (0.28 if i % 2 else -0.28)
        ball("Footprint", (x, y, 0.10), (0.30, 0.17, 0.07), sand2,
             seg=11, rings=7)
    shrub = mat("DryShrub", (0.55, 0.52, 0.32), roughness=1.0)
    for x, y in ((-5.9, -3.1), (2.9, -2.2), (6.8, 1.6), (-2.4, 2.9)):
        for i in range(6):
            a = i * math.pi / 3
            limb("ShrubBranch", (x, y, 0.08),
                 (x + 0.62 * math.cos(a), y + 0.62 * math.sin(a), 0.72),
                 0.045, shrub, r2=0.02, seg=7)
        ball("ShrubTop", (x, y, 0.82), (0.55, 0.55, 0.40), shrub,
             seg=14, rings=9)
    for x, y, r in ((-8.3, 2.4, 0.65), (8.6, -4.4, 0.8), (1.8, 3.9, 0.5)):
        ball("DesertRock", (x, y, r * 0.55), (r * 1.4, r, r * 0.85),
             mat("RockDesert", (0.66, 0.52, 0.40), roughness=1.0),
             seg=15, rings=10)
    box("Mesa", (-8.8, 8.6, 2.2), (5.6, 2.6, 4.4),
        mat("MesaRock", (0.76, 0.52, 0.38), roughness=1.0), bevel=0.25)
    box("MesaTop", (-8.8, 8.6, 4.62), (6.1, 3.0, 0.5),
        mat("MesaRock2", (0.84, 0.60, 0.44), roughness=1.0), bevel=0.12)
    # Fennec fox with huge ears on a dune.
    fur = mat("FennecFur", (0.93, 0.80, 0.60), roughness=0.95)
    ball("FennecBody", (0.4, -0.9, 1.02), (0.95, 0.52, 0.55), fur,
         seg=19, rings=12)
    ball("FennecHead", (1.42, -0.9, 1.42), 0.46, fur, seg=17, rings=11)
    ball("FennecMuzzle", (1.86, -0.9, 1.30), (0.32, 0.26, 0.26),
         mat("FennecCream", (0.98, 0.92, 0.80), roughness=0.95),
         seg=13, rings=9)
    for sy in (-0.30, 0.30):
        ear = cone("FennecEar", (1.28, -0.9 + sy * 1.35, 2.05), 0.34, 0.95,
                   fur, seg=13)
        ear.rotation_euler = (sy * 0.55, 0, 0)
        ball("FennecEye", (1.72, -0.9 + sy, 1.56), 0.085,
             mat("EyeDarkF", (0.10, 0.08, 0.07), roughness=0.4),
             seg=10, rings=7)
        limb("FennecLeg", (0.95, -0.9 + sy * 1.15, 0.72),
             (1.05, -0.9 + sy * 1.15, 0.16), 0.13, fur, seg=10)
        limb("FennecLegB", (-0.25, -0.9 + sy * 1.15, 0.72),
             (-0.35, -0.9 + sy * 1.15, 0.16), 0.14, fur, seg=10)
    limb("FennecTail", (-0.55, -0.9, 1.15), (-1.55, -0.9, 0.62), 0.20, fur,
         r2=0.26, seg=11)
    ball("DuneSun", (8.4, 7.8, 8.6), 1.0,
         mat("SunGlowD", (1.0, 0.82, 0.44), emission=(1.0, 0.78, 0.36),
             emission_strength=1.8), seg=20, rings=13)
    _cloud(-6.8, 7.4, 9.4, 0.85, mat("CloudWhite", (0.98, 0.98, 0.99),
                                     roughness=1.0))


def _build_lavender_field():
    ground_disc(10.4, mat("LavenderGround", (0.55, 0.62, 0.40), roughness=1.0),
                "GroundLavender")
    # Purple rows converging toward a stone farmhouse.
    row_cols = ((0.55, 0.42, 0.85), (0.62, 0.48, 0.92), (0.48, 0.36, 0.78))
    for row in range(7):
        x = -6.6 + row * 2.2
        for i in range(9):
            y = -6.4 + i * 1.35
            spread = 1.0 - i * 0.045
            ball("LavenderBush", (x * spread, y, 0.52), (0.72, 0.62, 0.52),
                 mat("Lavender%d" % (row % 3), row_cols[row % 3],
                     roughness=0.95), seg=15, rings=10)
            for j in range(3):
                cone("LavenderSpike",
                     (x * spread + (j - 1) * 0.34, y + (j % 2) * 0.3, 1.22),
                     0.11, 0.62,
                     mat("LavenderSpikeM", (0.68, 0.54, 0.98), roughness=0.9),
                     seg=9)
        box("SoilRow", (x * 0.82, -1.0, 0.07), (1.15, 11.6, 0.12),
            mat("SoilM", (0.48, 0.38, 0.28), roughness=1.0))
    # Farmhouse with terracotta roof, shutters, door.
    box("Farmhouse", (0, 7.3, 1.85), (5.6, 2.9, 3.7),
        mat("FarmStone", (0.88, 0.80, 0.68), roughness=0.92), bevel=0.08)
    prism("FarmRoof", (0, 7.3, 4.35), 6.3, 3.6, 1.5,
          mat("RoofTerraL", TERRACOTTA, roughness=0.9))
    box("FarmDoor", (0, 5.80, 1.25), (1.05, 0.16, 2.3),
        mat("DoorTeal", (0.20, 0.52, 0.58), roughness=0.7), bevel=0.05)
    for x in (-1.85, 1.85):
        box("FarmWindow", (x, 5.80, 2.35), (0.95, 0.14, 1.15),
            mat("WindowGlowL", (0.70, 0.86, 0.96), roughness=0.15,
                emission=(0.62, 0.82, 0.96), emission_strength=0.6))
        for sx in (-0.68, 0.68):
            box("ShutterL", (x + sx, 5.78, 2.35), (0.36, 0.10, 1.25),
                mat("ShutterTeal", (0.22, 0.56, 0.60), roughness=0.8))
        box("FlowerBox", (x, 5.68, 1.62), (1.15, 0.34, 0.30),
            mat("FlowerBoxM", WOOD_DARK, roughness=0.85))
        for j in range(4):
            ball("WindowFlower", (x - 0.42 + j * 0.28, 5.62, 1.86), 0.13,
                 mat("WinFlower", (0.92, 0.42, 0.55), roughness=0.85),
                 seg=10, rings=7)
    cyl("ChimneyL", (1.9, 7.6, 5.15), 0.34, 1.25,
        mat("ChimneyStone", (0.72, 0.64, 0.55), roughness=0.95), seg=13)
    # Cypress trees, beehives, butterflies, path.
    for x, y in ((-4.6, 6.4), (4.7, 6.2), (-7.8, 2.8), (7.9, 2.4)):
        limb("CypressTrunk", (x, y, 0), (x, y, 0.9), 0.13,
             mat("CypressBark", WOOD_DARK, roughness=1.0), seg=9)
        cone("Cypress", (x, y, 3.0), 0.72, 4.4,
             mat("CypressLeaf", (0.22, 0.46, 0.30), roughness=0.95), seg=15)
    for i, x in enumerate((-7.6, -6.7, 7.0)):
        for level in range(3):
            box("Beehive", (x, -4.9, 0.42 + level * 0.52), (0.85, 0.85, 0.48),
                mat("HiveWhite" if level % 2 == 0 else "HiveGold",
                    (0.95, 0.93, 0.88) if level % 2 == 0 else
                    (0.94, 0.74, 0.36), roughness=0.8), bevel=0.05)
    wing_cols = ((0.95, 0.60, 0.78), (0.45, 0.75, 0.98), (0.98, 0.78, 0.35))
    for i, (x, y, z) in enumerate(((-2.8, -2.6, 2.1), (2.4, -1.4, 2.5),
                                   (0.6, 2.2, 2.3))):
        for sx in (-1, 1):
            wing = ball("ButterflyWing", (x + sx * 0.30, y, z),
                        (0.34, 0.22, 0.06),
                        mat("Wing%d" % i, wing_cols[i], roughness=0.7),
                        seg=13, rings=8)
            wing.rotation_euler = (0, sx * 0.55, 0)
            _anim_bob(wing, 0.12)
        limb("ButterflyBody", (x, y - 0.3, z), (x, y + 0.3, z), 0.055,
             mat("ButterflyDark", (0.16, 0.13, 0.12), roughness=0.8), seg=8)
    _cloud(-7.2, 7.8, 8.8, 0.9, mat("CloudWhite", (0.98, 0.98, 0.99),
                                    roughness=1.0))
    _cloud(7.4, 8.2, 9.6, 0.8, mat("CloudWhite", (0.98, 0.98, 0.99),
                                   roughness=1.0))


def _build_rice_terraces():
    ground_disc(10.6, mat("TerraceGround", (0.42, 0.60, 0.36), roughness=1.0),
                "GroundTerrace")
    water = mat("TerraceWater", (0.55, 0.82, 0.92), roughness=0.08, alpha=0.92)
    rice = mat("RiceGreen", (0.45, 0.78, 0.42), roughness=0.95)
    rice2 = mat("RiceGreen2", (0.58, 0.85, 0.45), roughness=0.95)
    earth = mat("TerraceEarth", (0.52, 0.42, 0.30), roughness=1.0)
    # Curved stepped terraces climbing the hill, alternating water/rice.
    for level in range(7):
        r = 9.2 - level * 1.18
        z = 0.42 + level * 0.78
        cyl("TerraceStep", (0, 2.6, z), r, 0.78, earth, seg=40)
        cyl("TerraceTop", (0, 2.6, z + 0.42), r - 0.22, 0.14,
            water if level % 2 == 0 else rice, seg=40)
        torus("TerraceRim", (0, 2.6, z + 0.48), r - 0.28, 0.13, rice2,
              major=44, minor=7)
        # Rice seedlings on the green levels.
        if level % 2 == 1:
            for i in range(14):
                a = -2.65 + i * 0.40
                x = (r - 0.85) * math.cos(a)
                y = 2.6 + (r - 0.85) * math.sin(a)
                cone("RiceTuft", (x, y, z + 0.85), 0.20, 0.72, rice2, seg=8)
    # Waterfall ribbon down the steps + stream at the base.
    for level in range(6):
        z = 0.85 + level * 0.78
        r = 8.6 - level * 1.18
        sheet = box("TerraceFall", (r * 0.72, 2.6 - r * 0.70, z),
                    (0.85, 0.14, 0.95), water)
        sheet.rotation_euler = (0.35, 0, -0.78)
    box("BaseStream", (5.9, -6.9, 0.14), (7.5, 2.6, 0.2), water)
    # Farmer hut on stilts + water buffalo + palms.
    hut_m = mat("HutWood", WOOD, roughness=0.85)
    for sx, sy in ((-0.95, -0.75), (0.95, -0.75), (-0.95, 0.75), (0.95, 0.75)):
        limb("HutStilt", (-6.3 + sx, -3.9 + sy, 0), (-6.3 + sx, -3.9 + sy, 1.5),
             0.11, hut_m, seg=9)
    box("HutBody", (-6.3, -3.9, 2.45), (2.7, 2.2, 1.85),
        mat("HutWall", (0.86, 0.74, 0.55), roughness=0.92), bevel=0.07)
    prism("HutRoof", (-6.3, -3.9, 3.95), 3.3, 2.9, 1.25,
          mat("ThatchM", (0.78, 0.62, 0.36), roughness=1.0))
    box("HutDoor", (-6.3, -5.06, 2.35), (0.85, 0.12, 1.55),
        mat("HutDoorM", WOOD_DARK, roughness=0.85))
    box("HutWindow", (-7.25, -5.06, 2.75), (0.70, 0.12, 0.75),
        mat("HutGlow", (1.0, 0.86, 0.58), emission=(1.0, 0.82, 0.50),
            emission_strength=0.9))
    buffalo = mat("BuffaloM", (0.38, 0.34, 0.34), roughness=0.9)
    ball("BuffaloBody", (3.4, -5.2, 1.55), (1.55, 0.72, 0.72), buffalo,
         seg=20, rings=13)
    ball("BuffaloHead", (5.05, -5.2, 1.55), (0.62, 0.48, 0.52), buffalo,
         seg=16, rings=10)
    for sy in (-1, 1):
        horn = torus("BuffaloHorn", (4.85, -5.2 + sy * 0.62, 1.95), 0.42, 0.09,
                     mat("HornM", (0.88, 0.84, 0.76), roughness=0.7),
                     rot=(1.5708, 0, 0), major=20, minor=7)
        limb("BuffaloLeg", (2.55, -5.2 + sy * 0.48, 1.15),
             (2.55, -5.2 + sy * 0.48, 0.18), 0.19, buffalo, seg=10)
        limb("BuffaloLegB", (4.25, -5.2 + sy * 0.48, 1.15),
             (4.25, -5.2 + sy * 0.48, 0.18), 0.19, buffalo, seg=10)
    trunk = mat("PalmTrunk", (0.55, 0.42, 0.28), roughness=0.95)
    leaf = mat("PalmLeaf", (0.26, 0.58, 0.34), roughness=0.9)
    for x, y, sc in ((-8.6, 1.8, 1.1), (8.7, 2.4, 1.0), (-8.2, -6.4, 0.95)):
        _palm(x, y, sc, trunk, leaf, name="TerracePalm")
    _cloud(-7.6, 8.4, 9.8, 0.9, mat("CloudWhite", (0.98, 0.98, 0.99),
                                    roughness=1.0))
    _cloud(7.8, 8.8, 10.6, 0.8, mat("CloudWhite", (0.98, 0.98, 0.99),
                                    roughness=1.0))


def _build_glacier():
    ground_disc(10.4, mat("GlacierGround", (0.88, 0.92, 0.96), roughness=0.9),
                "GroundGlacier")
    ice = mat("GlacierIce", (0.72, 0.88, 0.97), roughness=0.28, alpha=0.96)
    ice2 = mat("GlacierIce2", (0.55, 0.78, 0.94), roughness=0.32, alpha=0.96)
    snow = mat("SnowM", (0.97, 0.98, 0.99), roughness=0.9)
    # Jagged ice wall calving into a meltwater lake.
    wall_specs = ((-6.8, 5.2, 2.6, 6.4), (-3.6, 5.8, 3.0, 8.2),
                  (-0.2, 6.1, 3.3, 9.4), (3.3, 5.8, 3.0, 7.8),
                  (6.6, 5.2, 2.7, 6.0))
    for i, (x, y, r, h) in enumerate(wall_specs):
        cone("IceWall", (x, y, h / 2), r, h, ice if i % 2 == 0 else ice2,
             seg=7)
        cone("IceWallSnow", (x, y, h - 0.55), r * 0.42, 1.5, snow, seg=7)
    for i, (x, y, h) in enumerate(((-5.2, 2.2, 3.4), (-1.6, 2.8, 4.2),
                                   (2.2, 2.4, 3.7), (5.6, 2.0, 3.0))):
        spike = cone("IceSpike", (x, y, h / 2), 1.05, h, ice2, seg=6)
        spike.rotation_euler = (0.10 * (i - 1.5), 0.08 * (i % 2), 0)
    box("MeltLake", (0, -4.9, 0.14), (18.5, 6.8, 0.24),
        mat("MeltWater", (0.30, 0.72, 0.88), roughness=0.08, alpha=0.94))
    # Floating icebergs + cracks + penguins on one berg.
    berg_specs = ((-5.8, -4.2, 1.9), (-1.4, -6.0, 2.4), (3.2, -4.6, 1.7),
                  (6.8, -6.2, 2.1), (0.8, -3.1, 1.25))
    for x, y, r in berg_specs:
        berg = ball("Iceberg", (x, y, 0.35), (r, r * 0.78, r * 0.62), ice,
                    seg=9, rings=7)
        _anim_bob(berg, 0.05)
        cone("BergPeak", (x + r * 0.25, y, 0.35 + r * 0.72), r * 0.42, r * 0.9,
             snow, seg=7)
    for i in range(6):
        crack = box("IceCrack", (-6.5 + i * 2.5, -0.9 + (i % 2) * 0.8, 0.10),
                    (2.0, 0.14, 0.06),
                    mat("CrackBlue", (0.35, 0.70, 0.92), roughness=0.3))
        crack.rotation_euler = (0, 0, 0.35 * (i % 3 - 1))
    penguin_m = mat("PenguinM", (0.12, 0.13, 0.17), roughness=0.8)
    for x, y in ((-1.9, -6.0), (-0.9, -5.7), (-1.4, -6.55)):
        ball("PenguinBody", (x, y, 1.55), (0.34, 0.30, 0.52), penguin_m,
             seg=15, rings=10)
        ball("PenguinBelly", (x, y - 0.20, 1.48), (0.26, 0.16, 0.42), snow,
             seg=13, rings=9)
        ball("PenguinHead", (x, y, 2.18), 0.26, penguin_m, seg=14, rings=9)
        cone("PenguinBeak", (x, y - 0.32, 2.14), 0.09, 0.30,
             mat("BeakOrange", (0.97, 0.62, 0.24), roughness=0.6),
             rot=(-1.5708, 0, 0), seg=9)
    # Research tent + sled + aurora ribbons.
    prism("Tent", (7.6, 0.9, 0.95), 2.6, 2.3, 1.9,
          mat("TentOrange", (0.96, 0.52, 0.22), roughness=0.85))
    box("TentDoor", (7.6, -0.28, 0.78), (0.85, 0.10, 1.35),
        mat("TentDark", (0.30, 0.18, 0.12), roughness=0.9))
    box("Sled", (-7.4, -0.6, 0.42), (2.6, 1.05, 0.22),
        mat("SledWood", WOOD, roughness=0.85), bevel=0.06)
    for sy in (-0.42, 0.42):
        limb("SledRunner", (-8.8, -0.6 + sy, 0.16), (-6.0, -0.6 + sy, 0.16),
             0.07, mat("RunnerSteel", (0.75, 0.77, 0.80), metallic=0.9,
                       roughness=0.3), seg=8)
    for i, col in enumerate(((0.35, 0.95, 0.62), (0.45, 0.75, 1.0),
                             (0.72, 0.50, 1.0))):
        prev = None
        for j in range(13):
            x = -9.0 + j * 1.5
            z = 10.6 + i * 0.85 + math.sin(j * 0.85 + i) * 0.75
            if prev is not None:
                limb("AuroraRibbon", prev, (x, 9.5, z), 0.30 - i * 0.05,
                     mat("Aurora%d" % i, col, roughness=0.6, emission=col,
                         emission_strength=1.15, alpha=0.75), seg=8)
            prev = (x, 9.5, z)


def _build_rainforest():
    ground_disc(10.4, mat("RainGround", (0.34, 0.52, 0.32), roughness=1.0),
                "GroundRain")
    trunk = mat("RainTrunk", (0.42, 0.32, 0.24), roughness=1.0)
    leaf = mat("RainLeaf", (0.24, 0.58, 0.34), roughness=0.92)
    leaf2 = mat("RainLeaf2", (0.34, 0.70, 0.40), roughness=0.92)
    leaf3 = mat("RainLeaf3", (0.18, 0.48, 0.30), roughness=0.92)
    # Layered canopy: emergent giants, mid trees, undergrowth ferns.
    giants = ((-6.8, 4.6, 1.35), (-2.2, 5.8, 1.55), (2.8, 5.4, 1.45),
              (7.0, 4.2, 1.25))
    for x, y, sc in giants:
        limb("GiantTrunk", (x, y, 0), (x + 0.4 * sc, y, 6.4 * sc), 0.42 * sc,
             trunk, r2=0.26 * sc, seg=13)
        for dx, dy, r in ((0, 0, 2.6), (-1.9, 0.6, 1.8), (1.9, -0.4, 1.9),
                          (0.4, 1.6, 1.6)):
            ball("GiantCanopy", (x + dx * sc, y + dy * sc, 7.3 * sc),
                 (r * sc, r * 0.9 * sc, r * 0.55 * sc), leaf3,
                 seg=20, rings=12)
        for i in range(4):
            a = i * math.pi / 2 + x
            limb("ButtressRoot", (x + 1.15 * math.cos(a),
                                  y + 1.15 * math.sin(a), 0.05),
                 (x, y, 1.7 * sc), 0.16, trunk, r2=0.10, seg=8)
    mids = ((-7.6, 0.4, 1.0), (-4.2, 1.8, 1.1), (0.2, 2.6, 0.95),
            (4.6, 1.6, 1.05), (8.0, 0.2, 0.9), (-1.8, -1.2, 0.85),
            (3.4, -1.6, 0.9))
    for x, y, sc in mids:
        tree(x, y, sc * 1.7, trunk, leaf, name="RainTree")
    for i in range(12):
        x = -8.2 + i * 1.5
        y = -4.6 + (i % 3) * 0.9
        for j in range(5):
            a = j * 2 * math.pi / 5
            limb("FernFrond", (x, y, 0.12),
                 (x + 0.72 * math.cos(a), y + 0.72 * math.sin(a), 0.78),
                 0.07, leaf2, r2=0.025, seg=7)
    # River bend with waterfall rocks + mist.
    box("RainRiver", (0, -6.6, 0.14), (19.0, 3.6, 0.22),
        mat("RainWater", (0.22, 0.62, 0.72), roughness=0.10, alpha=0.93))
    for x, y, r in ((-6.9, -5.2, 0.95), (6.6, -5.6, 1.1), (1.8, -5.0, 0.7)):
        ball("RiverRock", (x, y, r * 0.5), (r * 1.35, r, r * 0.8),
             mat("RockRain", (0.52, 0.54, 0.52), roughness=0.95),
             seg=15, rings=10)
        ball("MossCap", (x, y, r * 1.05), (r * 1.1, r * 0.85, r * 0.35), leaf2,
             seg=15, rings=9)
    mist_m = mat("MistM", (0.95, 0.97, 0.98), roughness=1.0, alpha=0.42)
    for x, y, z in ((-4.5, 3.4, 5.2), (3.8, 3.9, 5.8), (0.2, -2.8, 2.6)):
        puff = ball("MistPuff", (x, y, z), (2.3, 1.15, 0.55), mist_m,
                    seg=18, rings=11)
        _anim_bob(puff, 0.10)
    # Toucan on a branch + hanging vines + orchids.
    limb("ToucanBranch", (-3.4, -2.6, 3.15), (-0.6, -2.6, 3.45), 0.13, trunk,
         seg=10)
    ball("ToucanBody", (-2.0, -2.6, 3.95), (0.62, 0.46, 0.58),
         mat("ToucanBlack", (0.10, 0.10, 0.13), roughness=0.8),
         seg=17, rings=11)
    ball("ToucanChest", (-1.62, -2.78, 3.90), (0.42, 0.34, 0.46),
         mat("ToucanWhite", (0.98, 0.96, 0.90), roughness=0.85),
         seg=15, rings=10)
    ball("ToucanHead", (-1.42, -2.6, 4.62), 0.40,
         mat("ToucanBlack", (0.10, 0.10, 0.13), roughness=0.8),
         seg=16, rings=10)
    beak = cone("ToucanBeak", (-0.72, -2.6, 4.52), 0.30, 1.25,
                mat("BeakRainbow", (0.98, 0.62, 0.22), roughness=0.55),
                rot=(0, 1.85, 0), seg=13)
    cone("ToucanTail", (-2.72, -2.6, 3.15), 0.24, 1.35,
         mat("ToucanTailM", (0.16, 0.42, 0.72), roughness=0.8),
         rot=(0, -0.55, 0), seg=11)
    for x, y in ((-5.9, 2.2), (1.4, 3.4), (6.1, 1.8)):
        prev = (x, y, 6.6)
        for j in range(5):
            nxt = (x + math.sin(j * 1.2) * 0.4, y, 6.6 - (j + 1) * 0.85)
            limb("Vine", prev, nxt, 0.055, leaf3, seg=7)
            ball("VineLeaf", nxt, (0.30, 0.22, 0.16), leaf2, seg=11, rings=8)
            prev = nxt
    orchid_cols = ((0.92, 0.45, 0.78), (0.98, 0.72, 0.35), (0.70, 0.50, 0.95))
    for i, (x, y) in enumerate(((-6.1, -3.4), (5.7, -3.1), (-0.9, -4.3))):
        for j in range(5):
            a = j * 2 * math.pi / 5
            ball("OrchidPetal", (x + 0.30 * math.cos(a),
                                 y + 0.30 * math.sin(a), 0.72), 0.20,
                 mat("Orchid%d" % i, orchid_cols[i], roughness=0.8),
                 seg=11, rings=8)
        ball("OrchidCentre", (x, y, 0.80), 0.15,
             mat("OrchidGold", GOLD, metallic=0.6, roughness=0.4),
             seg=11, rings=8)


def _build_logo_moon():
    accent = (0.97, 0.80, 0.42)
    gold = _logo_base("LUNAR", accent=accent)
    moon_m = mat("MoonGold", accent, metallic=0.75, roughness=0.26,
                 emission=accent, emission_strength=0.65)
    # Crescent from a big sphere + dark overlay sphere + star.
    moon = ball("MoonDisc", (-0.25, 0.35, 3.15), (1.28, 0.34, 1.28), moon_m,
                seg=30, rings=18)
    _anim_bob(moon, 0.06)
    ball("MoonShadow", (0.38, 0.10, 3.38), (1.08, 0.36, 1.08),
         mat("PanelDarkM", (0.11, 0.11, 0.14), metallic=0.3, roughness=0.45),
         seg=28, rings=16)
    star_m = mat("MoonStar", (1.0, 0.90, 0.58), metallic=0.6, roughness=0.3,
                 emission=(1.0, 0.85, 0.45), emission_strength=1.2)
    centre = (1.35, 0.30, 3.95)
    for i in range(5):
        a = math.pi / 2 + i * 2 * math.pi / 5
        tip = (centre[0] + 0.62 * math.cos(a), 0.30,
               centre[2] + 0.62 * math.sin(a))
        limb("MoonStarPoint", centre, tip, 0.17, star_m, r2=0.03, seg=10)
    star = ball("MoonStarCore", centre, (0.27, 0.18, 0.27), star_m,
                seg=16, rings=10)
    _anim_pulse(star, 0.14)
    _anim_spin(star)
    for x, z, r in ((-2.15, 4.35, 0.11), (2.25, 2.55, 0.09),
                    (-1.95, 2.25, 0.08), (1.95, 4.65, 0.10)):
        spark = ball("MoonSpark", (x, 0.28, z), r, star_m, seg=11, rings=8)
        _anim_pulse(spark, 0.20)
    ring = torus("MoonRing", (0, 0.48, 3.15), 1.85, 0.055, gold,
                 major=48, minor=7)
    _anim_spin(ring, axis="Y")


def _build_logo_shield():
    accent = (0.35, 0.72, 0.95)
    _logo_base("GUARD", accent=accent)
    shield_m = mat("ShieldBlue", accent, metallic=0.55, roughness=0.28,
                   emission=accent, emission_strength=0.45)
    gold = mat("ShieldGold", GOLD, metallic=0.9, roughness=0.26)
    # Shield outline from stacked plates tapering to a point.
    box("ShieldTop", (0, 0.35, 3.95), (2.45, 0.34, 0.85), shield_m, bevel=0.10)
    box("ShieldMid", (0, 0.35, 3.18), (2.30, 0.34, 0.85), shield_m, bevel=0.10)
    box("ShieldLow", (0, 0.35, 2.48), (1.85, 0.34, 0.75), shield_m, bevel=0.10)
    tip = cone("ShieldTip", (0, 0.35, 1.72), 0.92, 1.05, shield_m, seg=4)
    tip.scale = (1.0, 0.20, 1.0)
    tip.rotation_euler = (3.1416, 0, 0.785)
    # Gold border inset + check mark + centre gem.
    box("ShieldInset", (0, 0.14, 3.30), (1.85, 0.10, 1.85),
        mat("ShieldInsetM", (0.16, 0.38, 0.68), metallic=0.5, roughness=0.32),
        bevel=0.08)
    limb("CheckShort", (-0.62, 0.02, 3.22), (-0.18, 0.02, 2.82), 0.14, gold,
         seg=11)
    limb("CheckLong", (-0.18, 0.02, 2.82), (0.72, 0.02, 3.88), 0.14, gold,
         seg=11)
    gem = ball("ShieldGem", (0, 0.02, 4.42), (0.30, 0.18, 0.30),
               mat("ShieldGemM", (0.45, 0.90, 1.0), roughness=0.14,
                   emission=(0.40, 0.85, 1.0), emission_strength=1.1),
               seg=16, rings=10)
    _anim_pulse(gem, 0.12)
    for sx in (-1.55, 1.55):
        wing = box("ShieldWing", (sx, 0.42, 3.55), (0.95, 0.16, 0.42), gold,
                   bevel=0.08)
        wing.rotation_euler = (0, 0, -0.38 if sx < 0 else 0.38)
        wing2 = box("ShieldWingLow", (sx * 1.08, 0.42, 3.05),
                    (0.85, 0.16, 0.36), gold, bevel=0.08)
        wing2.rotation_euler = (0, 0, -0.55 if sx < 0 else 0.55)
    ring = torus("ShieldRing", (0, 0.55, 3.25), 2.05, 0.055, gold,
                 major=52, minor=7)
    _anim_spin(ring, axis="Y")


# ======================================================= v23 scenes (36)
def _build_hatshepsut():
    stone = mat("HatStone", (0.84, 0.72, 0.54), roughness=0.95)
    stone2 = mat("HatStone2", (0.74, 0.60, 0.42), roughness=0.95)
    gold = mat("HatGold", GOLD, metallic=0.85, roughness=0.3)
    ground_disc(10.5, mat("HatGround", (0.88, 0.76, 0.56), roughness=1.0),
                "GroundHat")
    box("Cliff", (0, 4.6, 4.6), (16.0, 3.4, 9.2), stone2, bevel=0.2)
    for level, (w, y, z) in enumerate(((12.6, 0.6, 0.9), (10.6, 1.7, 2.7),
                                       (8.6, 2.8, 4.5))):
        box("Terrace", (0, y, z), (w, 2.6, 0.5), stone, bevel=0.06)
        box("TerraceWall", (0, y + 1.15, z + 0.75), (w, 0.35, 1.6), stone2,
            bevel=0.05)
        n = 9 - level
        for i in range(n):
            x = -w / 2 + 0.8 + i * (w - 1.6) / max(1, n - 1)
            cyl("Colonnade", (x, y - 0.95, z + 0.95), 0.17, 1.7, stone,
                seg=12)
        box("Ramp", (0, y - 1.7, z - 0.35), (1.7, 2.2, 0.28), stone2,
            rot=(0.42, 0, 0))
    box("Shrine", (0, 3.4, 6.1), (3.4, 1.6, 2.2), stone, bevel=0.08)
    box("ShrineDoor", (0, 2.55, 5.9), (1.0, 0.2, 1.7),
        mat("HatDoor", (0.16, 0.12, 0.09), roughness=0.95))
    disc = cyl("HatSunDisc", (0, 2.5, 7.45), 0.55, 0.16, gold,
               rot=(1.5708, 0, 0), seg=24)
    _anim_pulse(disc, 0.06)
    for sx in (-5.6, 5.6):
        _palm(sx, -3.4, 1.1, mat("HatTrunk", (0.55, 0.42, 0.28),
                                 roughness=0.95),
              mat("HatLeaf", (0.26, 0.58, 0.34), roughness=0.9),
              name="HatPalm")
    box("HatLake", (0, -6.8, 0.05), (17.0, 2.6, 0.1),
        mat("HatWater", (0.13, 0.46, 0.70), roughness=0.12, alpha=0.94))


def _build_karnak():
    stone = mat("KarnakStone", (0.82, 0.69, 0.49), roughness=0.95)
    stone2 = mat("KarnakStone2", (0.70, 0.55, 0.37), roughness=0.95)
    gold = mat("KarnakGold", GOLD, metallic=0.85, roughness=0.3)
    ground_disc(11.0, mat("KarnakGround", (0.86, 0.74, 0.54), roughness=1.0),
                "GroundKarnak")
    for sx in (-3.4, 3.4):  # first pylon towers
        box("Pylon", (sx, 2.6, 2.9), (4.6, 1.7, 5.8), stone, bevel=0.12)
        box("PylonTrim", (sx, 1.68, 5.15), (4.0, 0.18, 0.5), gold)
    box("PylonGate", (0, 2.6, 2.2), (2.2, 1.5, 4.4), stone2, bevel=0.08)
    box("GateDark", (0, 1.8, 1.8), (1.3, 0.2, 3.6),
        mat("KarnakDoor", (0.15, 0.11, 0.08), roughness=0.95))
    for i in range(6):  # sphinx avenue
        for sx in (-1.9, 1.9):
            y = -5.6 + i * 1.35
            box("SphinxBody", (sx, y, 0.55), (0.85, 1.5, 0.75), stone,
                bevel=0.14)
            ball("SphinxHead", (sx, y - 0.75, 1.15), (0.34, 0.32, 0.40),
                 stone, seg=16, rings=10)
            box("SphinxNemes", (sx, y - 0.55, 1.25), (0.85, 0.3, 0.8),
                stone2, bevel=0.06)
    for x in (-4.6, -2.3, 2.3, 4.6):  # hypostyle columns behind pylon
        cyl("Hypostyle", (x, 5.6, 2.6), 0.42, 5.2, stone, seg=16)
        cyl("Capital", (x, 5.6, 5.45), 0.62, 0.55, stone2, r_top=0.45,
            seg=16)
    for sx in (-6.4, 6.4):  # obelisks
        box("Obelisk", (sx, 0.6, 2.9), (0.75, 0.75, 5.8), stone2,
            bevel=0.05)
        cone("ObeliskTip", (sx, 0.6, 6.25), 0.52, 0.95, gold, seg=4)
    box("SacredLake", (0, -7.6, 0.05), (15.0, 2.2, 0.1),
        mat("KarnakWater", (0.13, 0.46, 0.70), roughness=0.12, alpha=0.94))


def _build_eiffel():
    iron = mat("EiffelIron", (0.32, 0.26, 0.22), metallic=0.55,
               roughness=0.55)
    iron2 = mat("EiffelIron2", (0.42, 0.34, 0.27), metallic=0.55,
                roughness=0.5)
    gold = mat("EiffelGold", GOLD, metallic=0.85, roughness=0.3,
               emission=GOLD, emission_strength=0.35)
    ground_disc(9.5, mat("EiffelGround", (0.36, 0.52, 0.34), roughness=1.0),
                "GroundEiffel")
    box("Seine", (0, -6.4, 0.05), (17.0, 3.0, 0.1),
        mat("SeineWater", (0.16, 0.42, 0.66), roughness=0.12, alpha=0.94))
    levels = ((3.1, 0.0), (2.15, 3.4), (1.35, 6.2), (0.72, 8.6),
              (0.30, 10.6))
    for (r0, z0), (r1, z1) in zip(levels, levels[1:]):
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            limb("EiffelLeg", (sx * r0, sy * r0, z0), (sx * r1, sy * r1, z1),
                 0.20 - z0 * 0.012, iron, r2=0.15 - z0 * 0.010, seg=10)
        for sx in (-1, 1):  # cross braces front/back
            limb("EiffelBrace", (-r0, sx * r0, z0 + 0.2),
                 (r1, sx * r1, z1 - 0.2), 0.07, iron2, seg=8)
            limb("EiffelBrace", (r0, sx * r0, z0 + 0.2),
                 (-r1, sx * r1, z1 - 0.2), 0.07, iron2, seg=8)
    for r, z in levels[1:-1]:
        box("EiffelDeck", (0, 0, z), (r * 2 + 0.7, r * 2 + 0.7, 0.28),
            iron2, bevel=0.05)
        torus("EiffelRail", (0, 0, z + 0.42), r + 0.28, 0.045, gold,
              major=4, minor=6)
    cyl("EiffelSpire", (0, 0, 11.35), 0.10, 1.7, iron, r_top=0.03, seg=10)
    beacon = ball("EiffelBeacon", (0, 0, 12.35), 0.24,
                  mat("BeaconGlow", (1.0, 0.85, 0.45),
                      emission=(1.0, 0.80, 0.38), emission_strength=2.4),
                  seg=16, rings=10)
    _anim_pulse(beacon, 0.25)
    for i in range(7):  # sparkle lights up the tower
        a = i * 2.4
        r = 2.7 - i * 0.34
        ball("Sparkle", (r * math.cos(a), r * math.sin(a), 1.2 + i * 1.45),
             0.11, gold, seg=10, rings=7)
    for x, y in ((-6.5, 2.5), (6.5, 2.5), (-6.0, -3.2), (6.0, -3.2)):
        tree(x, y, 1.25, mat("EiffelTrunk", (0.42, 0.30, 0.20),
                             roughness=0.95),
             mat("EiffelLeaf", (0.30, 0.58, 0.34), roughness=0.9),
             name="EiffelTree")


def _build_taj_mahal():
    marble = mat("TajMarble", (0.94, 0.92, 0.88), roughness=0.32)
    marble2 = mat("TajMarble2", (0.86, 0.83, 0.78), roughness=0.4)
    gold = mat("TajGold", GOLD, metallic=0.9, roughness=0.26)
    ground_disc(11.5, mat("TajGround", (0.38, 0.56, 0.36), roughness=1.0),
                "GroundTaj")
    box("TajPool", (0, -5.6, 0.06), (2.2, 7.5, 0.12),
        mat("TajWater", (0.20, 0.52, 0.78), roughness=0.1, alpha=0.94))
    box("TajPlatform", (0, 1.6, 0.45), (11.5, 6.4, 0.9), marble2, bevel=0.06)
    box("TajHall", (0, 2.2, 2.7), (6.4, 4.6, 3.6), marble, bevel=0.10)
    for sx in (-2.1, 0, 2.1):  # arched niches
        box("TajArch", (sx, -0.18, 2.5), (1.25, 0.18, 2.9),
            mat("TajArchDark", (0.30, 0.32, 0.38), roughness=0.6),
            bevel=0.30)
    dome = ball("TajDome", (0, 2.2, 5.55), (2.05, 2.05, 2.35), marble,
                seg=28, rings=16)
    cyl("TajDrum", (0, 2.2, 4.62), 1.72, 0.55, marble2, seg=24)
    cyl("TajFinial", (0, 2.2, 8.25), 0.07, 1.1, gold, r_top=0.02, seg=10)
    ball("TajFinialBall", (0, 2.2, 8.55), 0.17, gold, seg=14, rings=9)
    for sx, sy in ((-2.9, 0.4), (2.9, 0.4), (-2.9, 4.0), (2.9, 4.0)):
        ball("TajCupola", (sx, sy, 5.15), (0.78, 0.78, 0.95), marble,
             seg=20, rings=12)
        cyl("TajCupolaBase", (sx, sy, 4.45), 0.66, 0.4, marble2, seg=16)
    for sx, sy in ((-5.1, -0.6), (5.1, -0.6), (-5.1, 3.8), (5.1, 3.8)):
        cyl("Minaret", (sx, sy, 3.1), 0.34, 6.2, marble, r_top=0.27, seg=16)
        cyl("MinaretBalcony", (sx, sy, 5.15), 0.52, 0.22, marble2, seg=16)
        ball("MinaretDome", (sx, sy, 6.55), (0.52, 0.52, 0.66), marble,
             seg=18, rings=11)
    for sx in (-2.6, 2.6):
        for i in range(4):
            cone("Cypress", (sx, -3.2 - i * 1.7, 0.95), 0.34, 1.9,
                 mat("CypressLeaf", (0.20, 0.46, 0.28), roughness=0.9),
                 seg=12)


def _build_great_wall():
    stone = mat("WallStone", (0.62, 0.56, 0.48), roughness=0.95)
    stone2 = mat("WallStone2", (0.52, 0.47, 0.40), roughness=0.95)
    ground_disc(12.5, mat("WallGround", (0.34, 0.52, 0.32), roughness=1.0),
                "GroundWall")
    pts = [(-9.5, 3.6, 1.6), (-6.0, 1.8, 2.5), (-2.5, 2.8, 3.4),
           (1.0, 1.2, 2.7), (4.5, 2.4, 3.9), (8.0, 0.8, 3.0),
           (10.5, 2.0, 4.2)]
    for (x0, y0, z0), (x1, y1, z1) in zip(pts, pts[1:]):
        seg_len = math.hypot(x1 - x0, y1 - y0)
        ang = math.atan2(y1 - y0, x1 - x0)
        wall = box("WallSeg", ((x0 + x1) / 2, (y0 + y1) / 2,
                               (z0 + z1) / 2 - 0.8),
                   (seg_len + 0.4, 1.15, 2.6), stone)
        wall.rotation_euler = (0, -math.atan2(z1 - z0, seg_len), ang)
        top = box("WallTop", ((x0 + x1) / 2, (y0 + y1) / 2,
                              (z0 + z1) / 2 + 0.62),
                  (seg_len + 0.4, 1.35, 0.28), stone2)
        top.rotation_euler = (0, -math.atan2(z1 - z0, seg_len), ang)
    for x, y, z in pts[1:-1:2]:
        box("WatchTower", (x, y, z + 0.9), (2.0, 2.0, 3.4), stone2,
            bevel=0.08)
        prism("TowerRoof", (x, y, z + 2.95), 2.5, 2.5, 0.8,
              mat("WallRoof", (0.36, 0.30, 0.28), roughness=0.8))
        box("TowerWindow", (x, y - 1.02, z + 1.5), (0.55, 0.1, 0.8),
            mat("WallWinGlow", (1.0, 0.82, 0.50),
                emission=(1.0, 0.76, 0.42), emission_strength=1.2))
    for i, (x, y) in enumerate(((-7.5, -3.5), (-3.5, -4.5), (0.5, -3.8),
                                (4.5, -4.6), (8.0, -3.4), (-5.5, 5.5),
                                (6.5, 5.8))):
        tree(x, y, 1.5 + (i % 3) * 0.35,
             mat("WallTrunk", (0.42, 0.30, 0.20), roughness=0.95),
             mat("WallLeaf", (0.26, 0.54, 0.30), roughness=0.9),
             pine=(i % 2 == 0), name="WallTree")
    for x, y, z in ((-8.2, -1.5, 1.1), (2.8, -1.8, 1.4), (9.3, -1.2, 1.2)):
        cone("WallHill", (x, y, z - 0.4), 2.6, z * 2,
             mat("WallHillM", (0.40, 0.58, 0.36), roughness=1.0), seg=14)


def _room_props(shelf_color, accent):
    """Shared room furniture: shelves with colourful boxes + counter."""
    shelf = mat("ShelfWood", WOOD, roughness=0.7)
    cols = [(0.86, 0.36, 0.32), (0.30, 0.55, 0.85), (0.40, 0.75, 0.45),
            (0.95, 0.75, 0.30), (0.62, 0.45, 0.88), (0.92, 0.92, 0.90)]
    for level in range(3):
        z = 0.85 + level * 0.78
        box("Shelf", (-2.2, 2.82, z), (3.6, 0.34, 0.09), shelf)
        for i in range(7):
            box("ShelfItem", (-3.75 + i * 0.52, 2.80, z + 0.24),
                (0.34, 0.26, 0.40),
                mat("Item%d" % ((i + level) % 6), cols[(i + level) % 6],
                    roughness=0.55), bevel=0.03)
    box("Counter", (0.6, -0.9, 0.55), (4.6, 1.0, 1.1),
        mat("CounterM", shelf_color, roughness=0.5), bevel=0.05)
    box("CounterTop", (0.6, -0.9, 1.14), (4.85, 1.2, 0.09),
        mat("CounterTopM", WARM_WHITE, roughness=0.35), bevel=0.03)
    box("SignBoard", (0.4, 2.98, 2.95), (3.4, 0.1, 0.62),
        mat("SignM", accent, emission=accent, emission_strength=0.55),
        bevel=0.05)


def _build_pharmacy():
    _room_shell((0.90, 0.93, 0.92), (0.62, 0.66, 0.68))
    _room_props((0.20, 0.62, 0.52), (0.18, 0.72, 0.48))
    green = mat("PharmGreen", (0.16, 0.68, 0.42), emission=(0.14, 0.75, 0.42),
                emission_strength=0.9)
    box("CrossV", (2.9, 2.95, 2.45), (0.34, 0.12, 1.05), green, bevel=0.04)
    box("CrossH", (2.9, 2.95, 2.45), (1.05, 0.12, 0.34), green, bevel=0.04)
    for i, x in enumerate((-1.2, 0.1, 1.4)):
        cyl("Bottle", (x, -0.9, 1.48), 0.17, 0.58,
            mat("Bottle%d" % i, [(0.90, 0.55, 0.25), (0.35, 0.65, 0.90),
                                 (0.92, 0.92, 0.90)][i], roughness=0.3),
            seg=16)
        cyl("BottleCap", (x, -0.9, 1.84), 0.12, 0.14,
            mat("CapWhite", WARM_WHITE, roughness=0.4), seg=12)
    box("Screen", (2.55, -0.75, 1.62), (0.95, 0.08, 0.62),
        mat("ScreenGlow", (0.55, 0.85, 0.95),
            emission=(0.45, 0.80, 0.95), emission_strength=0.9), bevel=0.03)
    for x in (-2.6, 2.9):
        cyl("StoolSeat", (x, -2.2, 0.62), 0.42, 0.14,
            mat("StoolM", (0.25, 0.55, 0.60), roughness=0.6), seg=18)
        cyl("StoolLeg", (x, -2.2, 0.28), 0.07, 0.56,
            mat("StoolMetal", (0.75, 0.76, 0.78), metallic=0.8,
                roughness=0.3), seg=10)


def _build_dental_clinic():
    _room_shell((0.90, 0.93, 0.95), (0.66, 0.72, 0.76))
    teal = mat("DentalTeal", (0.20, 0.62, 0.68), roughness=0.5)
    white = mat("DentalWhite", WARM_WHITE, roughness=0.4)
    box("ChairBase", (-0.7, 0.2, 0.35), (1.1, 2.6, 0.7), white, bevel=0.10)
    seat = box("ChairSeat", (-0.7, 0.1, 0.85), (1.15, 2.2, 0.32), teal,
               bevel=0.12)
    seat.rotation_euler = (0.10, 0, 0)
    back = box("ChairBack", (-0.7, 1.45, 1.55), (1.15, 0.30, 1.7), teal,
               bevel=0.12)
    back.rotation_euler = (-0.38, 0, 0)
    box("Headrest", (-0.7, 1.95, 2.35), (0.62, 0.24, 0.55), white,
        bevel=0.10)
    limb("LampArm", (1.6, 1.9, 0.1), (1.6, 1.9, 2.7), 0.07,
         mat("LampMetal", (0.78, 0.79, 0.81), metallic=0.8, roughness=0.3),
         seg=10)
    limb("LampArm2", (1.6, 1.9, 2.7), (0.2, 0.9, 2.55), 0.06,
         mat("LampMetal2", (0.78, 0.79, 0.81), metallic=0.8, roughness=0.3),
         seg=10)
    lamp = cyl("DentalLamp", (-0.1, 0.75, 2.42), 0.42, 0.16,
               mat("LampGlow", (1.0, 0.97, 0.90),
                   emission=(1.0, 0.96, 0.88), emission_strength=1.8),
               rot=(0.5, 0, 0), seg=20)
    _anim_pulse(lamp, 0.04)
    box("Cabinet", (2.9, 2.75, 1.05), (1.7, 0.55, 2.1), white, bevel=0.05)
    for i in range(3):
        box("Drawer", (2.9, 2.45, 0.55 + i * 0.55), (1.45, 0.06, 0.42),
            teal, bevel=0.03)
    tooth = ball("ToothSign", (-2.8, 2.95, 2.55), (0.52, 0.14, 0.58),
                 white, seg=18, rings=12)
    for sx in (-0.22, 0.22):
        cone("ToothRoot", (-2.8 + sx, 2.95, 1.95), 0.16, 0.55, white,
             rot=(3.1416, 0, 0), seg=12)
    box("Poster", (1.2, 3.02, 2.35), (1.5, 0.06, 1.05),
        mat("PosterM", (0.55, 0.82, 0.92), roughness=0.6), bevel=0.02)


def _build_photo_studio():
    _room_shell((0.16, 0.16, 0.19), (0.22, 0.20, 0.20))
    box("Backdrop", (0.3, 2.55, 1.65), (4.6, 0.14, 3.3),
        mat("BackdropM", (0.92, 0.90, 0.86), roughness=0.85), bevel=0.04)
    box("BackdropFloor", (0.3, 0.9, 0.03), (4.6, 3.4, 0.06),
        mat("BackdropFloorM", (0.88, 0.86, 0.82), roughness=0.85))
    cyl("Stool", (0.3, 1.5, 0.55), 0.42, 1.1,
        mat("StudioStool", (0.30, 0.30, 0.34), roughness=0.5), seg=18)
    for sx in (-2.5, 3.1):
        limb("TripodA", (sx, -1.6, 0), (sx, -1.25, 1.9), 0.045,
             mat("TripodM", (0.12, 0.12, 0.14), metallic=0.6, roughness=0.4),
             seg=8)
        limb("TripodB", (sx - 0.55, -2.1, 0), (sx, -1.25, 1.9), 0.045,
             mat("TripodM2", (0.12, 0.12, 0.14), metallic=0.6,
                 roughness=0.4), seg=8)
        limb("TripodC", (sx + 0.55, -2.1, 0), (sx, -1.25, 1.9), 0.045,
             mat("TripodM3", (0.12, 0.12, 0.14), metallic=0.6,
                 roughness=0.4), seg=8)
        box("Softbox", (sx, -1.15, 2.15), (0.95, 0.55, 0.95),
            mat("SoftboxM", (0.10, 0.10, 0.12), roughness=0.6), bevel=0.06)
        box("SoftboxGlow", (sx, -0.85, 2.15), (0.82, 0.06, 0.82),
            mat("SoftGlow", (1.0, 0.97, 0.92),
                emission=(1.0, 0.95, 0.88), emission_strength=1.6))
    box("CameraBody", (0.3, -2.5, 1.45), (0.95, 0.62, 0.66),
        mat("CamBodyM", (0.10, 0.10, 0.12), roughness=0.45), bevel=0.08)
    cyl("CameraLens", (0.3, -2.05, 1.45), 0.26, 0.42,
        mat("LensM", (0.16, 0.22, 0.34), metallic=0.4, roughness=0.15),
        rot=(1.5708, 0, 0), seg=20)
    for sx in (-0.45, 0.45):
        limb("CamTripod", (0.3 + sx, -3.0, 0), (0.3, -2.5, 1.15), 0.04,
             mat("CamTripodM", (0.12, 0.12, 0.14), metallic=0.6,
                 roughness=0.4), seg=8)


def _build_laundry():
    _room_shell((0.88, 0.91, 0.94), (0.60, 0.68, 0.74))
    white = mat("LaundryWhite", WARM_WHITE, roughness=0.4)
    for i, x in enumerate((-2.7, -0.9, 0.9, 2.7)):
        box("Washer", (x, 2.45, 0.85), (1.5, 1.05, 1.7), white, bevel=0.07)
        cyl("WasherDoor", (x, 1.90, 0.85), 0.52, 0.10,
            mat("DoorGlass%d" % i, (0.30, 0.48, 0.66), roughness=0.12,
                alpha=0.85), rot=(1.5708, 0, 0), seg=24)
        torus("DoorRing", (x, 1.88, 0.85), 0.54, 0.06,
              mat("RingMetal", (0.78, 0.79, 0.81), metallic=0.85,
                  roughness=0.25), rot=(1.5708, 0, 0), major=28, minor=8)
        drum = cyl("DrumClothes", (x, 1.94, 0.78), 0.40, 0.06,
                   mat("Clothes%d" % i,
                       [(0.90, 0.45, 0.40), (0.40, 0.65, 0.90),
                        (0.95, 0.85, 0.45), (0.55, 0.85, 0.55)][i],
                       roughness=0.9), rot=(1.5708, 0, 0), seg=20)
        if i == 1:
            _anim_spin(drum, axis="Y")
        box("WasherPanel", (x, 1.94, 1.52), (1.3, 0.06, 0.28),
            mat("PanelGlow", (0.45, 0.85, 0.95),
                emission=(0.40, 0.80, 0.95), emission_strength=0.8))
    box("FoldTable", (0, -1.3, 0.5), (4.4, 1.3, 1.0),
        mat("FoldM", WOOD, roughness=0.65), bevel=0.05)
    for i, x in enumerate((-1.5, -0.5, 0.5, 1.5)):
        box("FoldedClothes", (x, -1.3, 1.18 + (i % 2) * 0.16),
            (0.72, 0.62, 0.30),
            mat("Fold%d" % i, [(0.92, 0.92, 0.90), (0.55, 0.72, 0.92),
                               (0.94, 0.70, 0.72), (0.62, 0.88, 0.66)][i],
                roughness=0.95), bevel=0.08)
    box("LaundrySign", (0, 3.0, 2.85), (3.2, 0.1, 0.58),
        mat("LaundrySignM", (0.30, 0.62, 0.92),
            emission=(0.28, 0.60, 0.95), emission_strength=0.6), bevel=0.05)


def _build_pet_shop():
    _room_shell((0.92, 0.89, 0.83), (0.58, 0.46, 0.33))
    _room_props((0.88, 0.58, 0.30), (0.94, 0.62, 0.28))
    glass = mat("TankGlass", (0.65, 0.85, 0.95), roughness=0.08, alpha=0.42)
    box("FishTank", (-2.6, -1.9, 1.05), (1.9, 0.95, 1.15), glass, bevel=0.03)
    box("TankWater", (-2.6, -1.9, 0.98), (1.78, 0.85, 0.95),
        mat("TankWaterM", (0.18, 0.52, 0.78), roughness=0.15, alpha=0.75))
    for i, (x, z) in enumerate(((-3.1, 1.15), (-2.6, 0.85), (-2.15, 1.25))):
        fish = ball("ShopFish", (x, -1.9, z), (0.24, 0.10, 0.13),
                    mat("FishM%d" % i,
                        [(0.96, 0.55, 0.22), (0.95, 0.80, 0.30),
                         (0.90, 0.45, 0.65)][i], roughness=0.5),
                    seg=14, rings=9)
        _triangle_plate("FishTail", (x - 0.32, -1.9, z), 0.22, 0.30, 0.05,
                        mat("TailM%d" % i,
                            [(0.96, 0.55, 0.22), (0.95, 0.80, 0.30),
                             (0.90, 0.45, 0.65)][i], roughness=0.5),
                        rot=(0, 0, 3.1416))
        if i == 0:
            _anim_bob(fish, 0.10)
    box("TankStand", (-2.6, -1.9, 0.25), (2.0, 1.05, 0.5),
        mat("StandWood", WOOD_DARK, roughness=0.7), bevel=0.04)
    for i, x in enumerate((1.7, 2.75)):
        box("Cage", (x, -2.1, 0.75), (0.9, 0.85, 1.5),
            mat("CageM", (0.78, 0.79, 0.81), metallic=0.7, roughness=0.35),
            bevel=0.03)
        ball("CageBird", (x, -2.1, 1.05), (0.20, 0.17, 0.24),
             mat("BirdM%d" % i, [(0.45, 0.75, 0.95), (0.95, 0.75, 0.35)][i],
                 roughness=0.8), seg=14, rings=9)
        cone("BirdBeak", (x, -2.42, 1.12), 0.07, 0.18,
             mat("BeakM", (0.96, 0.62, 0.22), roughness=0.6),
             rot=(-1.5708, 0, 0), seg=10)
    paw = ball("PawPad", (0, 3.0, 2.45), (0.34, 0.10, 0.28),
               mat("PawM", (0.94, 0.62, 0.28), emission=(0.94, 0.58, 0.24),
                   emission_strength=0.5), seg=16, rings=10)
    for dx, dz in ((-0.42, 0.34), (-0.15, 0.48), (0.15, 0.48), (0.42, 0.34)):
        ball("PawToe", (dx, 3.0, 2.45 + dz), (0.13, 0.09, 0.16),
             mat("PawToeM", (0.94, 0.62, 0.28),
                 emission=(0.94, 0.58, 0.24), emission_strength=0.5),
             seg=12, rings=8)


def _build_tennis_court():
    ground_disc(12.0, mat("TennisGround", (0.34, 0.54, 0.34), roughness=1.0),
                "GroundTennis")
    box("Court", (0, 0, 0.06), (13.5, 7.0, 0.12),
        mat("CourtBlue", (0.20, 0.42, 0.72), roughness=0.85))
    box("CourtInner", (0, 0, 0.13), (11.5, 5.4, 0.03),
        mat("CourtInnerM", (0.26, 0.52, 0.82), roughness=0.85))
    line = mat("CourtLine", WARM_WHITE, roughness=0.7)
    for y in (-2.7, 2.7):
        box("LineSide", (0, y, 0.16), (11.5, 0.14, 0.03), line)
    for x in (-5.75, 5.75, -3.2, 3.2):
        box("LineBase", (x, 0, 0.16), (0.14, 5.4, 0.03), line)
    box("LineCenter", (0, 0, 0.16), (6.4, 0.12, 0.03), line)
    box("Net", (0, 0, 0.62), (0.07, 6.6, 1.05),
        mat("NetM", (0.12, 0.12, 0.14), roughness=0.7, alpha=0.82))
    box("NetTop", (0, 0, 1.18), (0.10, 6.6, 0.09), line)
    for sy in (-3.4, 3.4):
        cyl("NetPost", (0, sy, 0.65), 0.07, 1.3,
            mat("PostMetal", (0.75, 0.76, 0.78), metallic=0.8,
                roughness=0.3), seg=10)
    ball_t = ball("TennisBall", (2.6, -1.4, 1.5), 0.30,
                  mat("BallYellow", (0.82, 0.92, 0.30), roughness=0.8),
                  seg=18, rings=12)
    _anim_bob(ball_t, 0.55)
    for sx in (-4.6, 4.6):
        torus("Racket", (sx, -4.6, 1.25), 0.62, 0.06,
              mat("RacketM", (0.85, 0.35, 0.30), roughness=0.45),
              rot=(0.35, 0, 0), major=26, minor=8)
        limb("RacketHandle", (sx, -4.45, 0.75), (sx, -4.25, 0.05), 0.06,
             mat("HandleM", WOOD_DARK, roughness=0.7), seg=8)
    for x in (-7.5, 7.5):
        cyl("FloodPole", (x, -4.8, 2.6), 0.09, 5.2,
            mat("PoleM", (0.70, 0.71, 0.73), metallic=0.7, roughness=0.35),
            seg=10)
        box("FloodHead", (x, -4.8, 5.35), (0.9, 0.25, 0.5),
            mat("FloodGlow", (1.0, 0.97, 0.90),
                emission=(1.0, 0.95, 0.86), emission_strength=1.4),
            bevel=0.05)


def _build_golf_course():
    ground_disc(12.5, mat("GolfGround", (0.32, 0.58, 0.32), roughness=1.0),
                "GroundGolf")
    fair = mat("Fairway", (0.42, 0.70, 0.38), roughness=1.0)
    for i, (x, y, r) in enumerate(((-5.5, -3.5, 3.2), (-1.5, -1.0, 3.8),
                                   (2.8, 1.2, 3.6), (6.2, 3.2, 3.0))):
        cyl("FairwayPatch", (x, y, 0.04 + i * 0.012), r, 0.08, fair, seg=28)
    cyl("Green", (6.2, 3.2, 0.14), 1.85, 0.10,
        mat("GreenM", (0.50, 0.80, 0.42), roughness=1.0), seg=28)
    cyl("SandBunker", (3.4, 4.6, 0.10), 1.35, 0.12,
        mat("SandM", (0.92, 0.82, 0.58), roughness=1.0), seg=24)
    cyl("Pond", (-4.8, 3.8, 0.08), 2.1, 0.10,
        mat("PondM", (0.20, 0.52, 0.80), roughness=0.12, alpha=0.94),
        seg=28)
    cyl("FlagPole", (6.2, 3.2, 1.05), 0.035, 1.9,
        mat("FlagPoleM", WARM_WHITE, roughness=0.5), seg=8)
    flag = _triangle_plate("Flag", (6.62, 3.2, 1.78), 0.85, 0.5, 0.04,
                           mat("FlagRed", (0.88, 0.26, 0.26), roughness=0.7))
    _anim_bob(flag, 0.05)
    ball_g = ball("GolfBall", (4.4, 1.9, 0.28), 0.17,
                  mat("GolfBallM", WARM_WHITE, roughness=0.45),
                  seg=16, rings=10)
    _anim_bob(ball_g, 0.16)
    box("CartBody", (-4.6, -4.4, 0.62), (2.2, 1.25, 0.55),
        mat("CartM", WARM_WHITE, roughness=0.45), bevel=0.10)
    box("CartRoof", (-4.6, -4.4, 1.85), (2.3, 1.35, 0.10),
        mat("CartRoofM", (0.30, 0.55, 0.42), roughness=0.6), bevel=0.04)
    for sx, sy in ((-0.85, -0.62), (0.85, -0.62), (-0.85, 0.62),
                   (0.85, 0.62)):
        cyl("CartWheel", (-4.6 + sx, -4.4 + sy, 0.30), 0.30, 0.16,
            mat("CartWheelM", (0.10, 0.10, 0.11), roughness=0.8),
            rot=(1.5708, 0, 0), seg=16)
        limb("CartPost", (-4.6 + sx, -4.4 + sy, 0.9),
             (-4.6 + sx, -4.4 + sy, 1.8), 0.045,
             mat("CartPostM", (0.72, 0.73, 0.75), metallic=0.7,
                 roughness=0.35), seg=8)
    for i, (x, y) in enumerate(((-8.5, 1.5), (-1.0, 5.8), (8.6, -1.8),
                                (1.5, -5.6), (-8.8, -5.2))):
        tree(x, y, 1.6, mat("GolfTrunk", (0.42, 0.30, 0.20), roughness=0.95),
             mat("GolfLeaf", (0.26, 0.56, 0.30), roughness=0.9),
             pine=(i % 2 == 0), name="GolfTree")


def _build_skate_park():
    ground_disc(11.5, mat("SkateGround", (0.55, 0.56, 0.58), roughness=0.95),
                "GroundSkate")
    conc = mat("Concrete", (0.72, 0.73, 0.75), roughness=0.9)
    conc2 = mat("Concrete2", (0.62, 0.63, 0.66), roughness=0.9)
    ramp = box("QuarterPipe", (-4.2, 1.8, 1.05), (5.2, 3.4, 0.35), conc,
               bevel=0.06)
    ramp.rotation_euler = (-0.62, 0, 0)
    box("RampDeck", (-4.2, 3.55, 2.15), (5.2, 0.9, 0.28), conc2, bevel=0.05)
    ramp2 = box("BankRamp", (4.4, 2.2, 0.8), (4.4, 3.0, 0.32), conc,
                bevel=0.06)
    ramp2.rotation_euler = (-0.48, 0, 0)
    box("FunBox", (0.2, -1.8, 0.42), (3.6, 2.2, 0.84), conc2, bevel=0.06)
    box("FunBoxTop", (0.2, -1.8, 0.88), (3.75, 2.35, 0.10),
        mat("FunTopM", (0.30, 0.55, 0.85), roughness=0.7), bevel=0.03)
    for x in (-2.8, 3.2):
        limb("Rail", (x - 1.5, -4.6, 0.62), (x + 1.5, -4.6, 0.62), 0.055,
             mat("RailMetal", (0.80, 0.81, 0.83), metallic=0.85,
                 roughness=0.25), seg=10)
        for dx in (-1.4, 1.4):
            limb("RailLeg", (x + dx, -4.6, 0), (x + dx, -4.6, 0.62), 0.045,
                 mat("RailLegM", (0.80, 0.81, 0.83), metallic=0.85,
                     roughness=0.25), seg=8)
    board = box("Skateboard", (0.2, -1.8, 1.45), (1.55, 0.48, 0.09),
                mat("BoardM", (0.90, 0.45, 0.25), roughness=0.55),
                bevel=0.16)
    board.rotation_euler = (0, -0.30, 0.15)
    _anim_bob(board, 0.22)
    for dx in (-0.52, 0.52):
        cyl("BoardWheel", (0.2 + dx, -1.8, 1.30), 0.11, 0.09,
            mat("WheelM", WARM_WHITE, roughness=0.5), rot=(1.5708, 0, 0),
            seg=14)
    for i, (x, y, c) in enumerate(((-6.8, -3.8, (0.90, 0.40, 0.55)),
                                   (6.8, -3.6, (0.35, 0.80, 0.85)),
                                   (-7.2, 4.6, (0.95, 0.78, 0.30)))):
        box("GraffitiWall", (x, y, 1.05), (2.6, 0.22, 2.1),
            mat("Graffiti%d" % i, c, roughness=0.85), bevel=0.04)


def _build_ferris_wheel():
    ground_disc(11.0, mat("FairGround", (0.40, 0.56, 0.38), roughness=1.0),
                "GroundFair")
    steel = mat("WheelSteel", (0.82, 0.83, 0.86), metallic=0.75,
                roughness=0.32)
    gold = mat("WheelGold", GOLD, metallic=0.85, roughness=0.3,
               emission=GOLD, emission_strength=0.4)
    ring = torus("FerrisRing", (0, 0.6, 5.4), 4.1, 0.11, steel,
                 rot=(0, 1.5708, 0), major=44, minor=8)
    ring2 = torus("FerrisRing2", (0, 0.6, 5.4), 3.1, 0.07, gold,
                  rot=(0, 1.5708, 0), major=40, minor=7)
    _anim_spin(ring2, axis="X")
    cabin_cols = [(0.90, 0.38, 0.34), (0.32, 0.58, 0.90), (0.45, 0.82, 0.48),
                  (0.96, 0.78, 0.30), (0.68, 0.48, 0.92), (0.94, 0.62, 0.72)]
    for i in range(12):
        a = i * math.pi / 6
        x, z = 4.1 * math.cos(a), 5.4 + 4.1 * math.sin(a)
        limb("Spoke", (0, 0.6, 5.4), (x, 0.6, z), 0.05, steel, seg=8)
        cabin = box("Cabin", (x, 0.6, z - 0.55), (0.85, 0.85, 0.95),
                    mat("Cabin%d" % (i % 6), cabin_cols[i % 6],
                        roughness=0.5), bevel=0.14)
        box("CabinGlass", (x, 0.14, z - 0.45), (0.66, 0.06, 0.5),
            mat("CabinGlassM", (0.70, 0.88, 0.98), roughness=0.12,
                alpha=0.8))
        ball("CabinLight", (x, 0.6, z + 0.12), 0.11, gold, seg=10, rings=7)
    for sx in (-2.6, 2.6):
        limb("WheelLeg", (sx, 0.6, 0), (0, 0.6, 5.4), 0.16, steel, seg=10)
        limb("WheelLegB", (sx, 2.2, 0), (0, 0.6, 5.4), 0.12, steel, seg=10)
    hub = cyl("WheelHub", (0, 0.6, 5.4), 0.42, 0.7, gold,
              rot=(1.5708, 0, 0), seg=20)
    _anim_pulse(hub, 0.08)
    box("TicketBooth", (-5.6, -3.6, 0.95), (1.9, 1.5, 1.9),
        mat("BoothM", (0.88, 0.45, 0.38), roughness=0.6), bevel=0.06)
    prism("BoothRoof", (-5.6, -3.6, 2.15), 2.3, 1.9, 0.55,
          mat("BoothRoofM", (0.96, 0.82, 0.45), roughness=0.6))
    for i, x in enumerate((-2.5, 0, 2.5)):
        cyl("FairLamp", (x, -4.8, 1.5), 0.06, 3.0, steel, seg=8)
        ball("FairLampGlow", (x, -4.8, 3.15), 0.22,
             mat("FairGlow%d" % i, cabin_cols[i],
                 emission=cabin_cols[i], emission_strength=1.4),
             seg=14, rings=9)


def _product_base(color=(0.10, 0.11, 0.14)):
    _podium(2.7, color)


def _build_air_conditioner():
    _product_base()
    body = mat("ACBody", (0.94, 0.94, 0.92), roughness=0.38)
    box("ACUnit", (0, 0.3, 2.75), (3.9, 0.95, 1.35), body, bevel=0.16)
    box("ACVent", (0, -0.20, 2.42), (3.5, 0.08, 0.42),
        mat("ACVentM", (0.55, 0.60, 0.66), roughness=0.6), bevel=0.04)
    for i in range(5):
        box("ACSlat", (0, -0.26, 2.28 + i * 0.085), (3.5, 0.05, 0.045),
            mat("ACSlatM", (0.72, 0.76, 0.80), roughness=0.5))
    flap = box("ACFlap", (0, -0.42, 2.10), (3.5, 0.06, 0.34), body,
               bevel=0.03)
    flap.rotation_euler = (0.55, 0, 0)
    box("ACDisplay", (1.45, -0.20, 3.05), (0.72, 0.06, 0.34),
        mat("ACDisplayM", (0.45, 0.90, 0.98),
            emission=(0.40, 0.88, 0.98), emission_strength=1.2), bevel=0.03)
    for i, x in enumerate((-1.2, -0.4, 0.4, 1.2)):
        drop = ball("CoolDrop", (x, -0.85, 1.55 - (i % 2) * 0.35),
                    (0.14, 0.14, 0.22),
                    mat("DropM", (0.55, 0.85, 0.98), roughness=0.15,
                        alpha=0.85), seg=14, rings=10)
        if i == 1:
            _anim_bob(drop, 0.18)
    box("Remote", (2.15, -1.15, 0.72), (0.52, 0.16, 1.25),
        mat("RemoteM", (0.16, 0.16, 0.19), roughness=0.45), bevel=0.08)
    box("RemoteScreen", (2.15, -1.25, 1.02), (0.38, 0.04, 0.42),
        mat("RemoteGlow", (0.55, 0.92, 0.98),
            emission=(0.50, 0.90, 0.98), emission_strength=1.0))


def _build_washing_machine():
    _product_base()
    body = mat("WashBody", (0.93, 0.93, 0.94), roughness=0.35)
    box("WashUnit", (0, 0.25, 1.95), (2.7, 2.1, 3.3), body, bevel=0.10)
    cyl("WashDoor", (0, -0.85, 1.85), 0.88, 0.16,
        mat("WashGlass", (0.28, 0.44, 0.62), roughness=0.12, alpha=0.88),
        rot=(1.5708, 0, 0), seg=28)
    torus("WashRing", (0, -0.92, 1.85), 0.92, 0.09,
          mat("WashChrome", (0.82, 0.83, 0.86), metallic=0.9,
              roughness=0.22), rot=(1.5708, 0, 0), major=32, minor=9)
    drum = cyl("WashDrum", (0, -0.78, 1.85), 0.72, 0.08,
               mat("WashClothes", (0.62, 0.78, 0.95), roughness=0.9),
               rot=(1.5708, 0, 0), seg=24)
    _anim_spin(drum, axis="Y")
    for i, (dx, dz, c) in enumerate(((-0.35, 0.25, (0.94, 0.55, 0.55)),
                                     (0.30, -0.20, (0.55, 0.88, 0.60)),
                                     (0.05, 0.42, (0.96, 0.85, 0.45)))):
        ball("ClothBall", (dx, -0.95, 1.85 + dz), 0.26,
             mat("ClothM%d" % i, c, roughness=0.95), seg=14, rings=9)
    box("WashPanel", (0, -0.83, 3.28), (2.45, 0.07, 0.5),
        mat("WashPanelM", (0.16, 0.17, 0.20), roughness=0.4), bevel=0.04)
    cyl("WashDial", (-0.85, -0.90, 3.28), 0.20, 0.12,
        mat("DialM", (0.82, 0.83, 0.86), metallic=0.8, roughness=0.3),
        rot=(1.5708, 0, 0), seg=18)
    box("WashDisplay", (0.55, -0.88, 3.28), (0.95, 0.05, 0.34),
        mat("WashGlow", (0.45, 0.90, 0.98),
            emission=(0.40, 0.88, 0.98), emission_strength=1.1))
    for i, x in enumerate((-1.7, -1.25, 1.55)):
        ball("Bubble", (x, -1.35, 0.85 + i * 0.55), 0.20 + i * 0.05,
             mat("BubbleM", (0.80, 0.92, 1.0), roughness=0.1, alpha=0.55),
             seg=16, rings=10)


def _build_microwave():
    _product_base()
    body = mat("MicroBody", (0.18, 0.18, 0.21), metallic=0.35,
               roughness=0.4)
    box("MicroUnit", (0, 0.25, 1.75), (3.7, 2.3, 2.15), body, bevel=0.09)
    box("MicroDoor", (-0.45, -0.93, 1.75), (2.55, 0.09, 1.75),
        mat("MicroGlass", (0.30, 0.36, 0.44), roughness=0.15, alpha=0.9),
        bevel=0.05)
    box("MicroGlowInside", (-0.45, -0.86, 1.55), (2.2, 0.05, 1.35),
        mat("MicroGlow", (1.0, 0.78, 0.45),
            emission=(1.0, 0.72, 0.38), emission_strength=0.9))
    cyl("MicroPlate", (-0.45, -0.80, 1.12), 0.72, 0.08,
        mat("PlateM", WARM_WHITE, roughness=0.35), seg=24)
    cup = cyl("MicroCup", (-0.45, -0.80, 1.48), 0.34, 0.62,
              mat("CupM", (0.90, 0.42, 0.36), roughness=0.5), seg=20)
    _anim_spin(cup, axis="Z")
    box("MicroPanel", (1.42, -0.93, 1.95), (0.72, 0.07, 1.55),
        mat("MicroPanelM", (0.10, 0.10, 0.12), roughness=0.4), bevel=0.04)
    box("MicroDisplay", (1.42, -0.98, 2.48), (0.55, 0.04, 0.32),
        mat("MicroDispGlow", (0.50, 0.95, 0.70),
            emission=(0.45, 0.95, 0.65), emission_strength=1.1))
    for r in range(3):
        for c in range(3):
            box("MicroKey", (1.24 + c * 0.19, -0.98, 2.05 - r * 0.24),
                (0.14, 0.04, 0.16),
                mat("KeyM", (0.42, 0.44, 0.48), roughness=0.5), bevel=0.02)
    cyl("MicroDial", (1.42, -0.98, 1.08), 0.24, 0.10,
        mat("MicroDialM", (0.80, 0.81, 0.84), metallic=0.8, roughness=0.3),
        rot=(1.5708, 0, 0), seg=20)
    for sx in (-1.55, 1.55):
        box("MicroFoot", (sx, -0.55, 0.55), (0.28, 0.28, 0.28), body)


def _build_electric_bike():
    _product_base((0.09, 0.12, 0.13))
    frame = mat("BikeFrame", (0.18, 0.62, 0.72), metallic=0.6,
                roughness=0.35)
    dark = mat("BikeDark", (0.10, 0.10, 0.12), roughness=0.7)
    for x in (-1.85, 1.85):
        torus("BikeWheel", (x, 0, 1.05), 0.82, 0.11, dark,
              rot=(0, 1.5708, 0), major=32, minor=9)
        cyl("BikeHub", (x, 0, 1.05), 0.14, 0.22,
            mat("HubM", (0.82, 0.83, 0.86), metallic=0.85, roughness=0.28),
            rot=(1.5708, 0, 0), seg=14)
        for i in range(6):
            a = i * math.pi / 3
            limb("Spoke", (x, 0, 1.05),
                 (x + 0.78 * math.cos(a), 0, 1.05 + 0.78 * math.sin(a)),
                 0.025, mat("SpokeM", (0.85, 0.86, 0.88), metallic=0.8,
                            roughness=0.3), seg=6)
    limb("FrameDown", (-1.85, 0, 1.05), (0.15, 0, 1.55), 0.09, frame, seg=10)
    limb("FrameTop", (-0.75, 0, 2.45), (1.45, 0, 2.55), 0.09, frame, seg=10)
    limb("FrameSeat", (-0.75, 0, 2.45), (0.15, 0, 1.55), 0.08, frame, seg=10)
    limb("FrameFork", (1.45, 0, 2.55), (1.85, 0, 1.05), 0.07, frame, seg=10)
    limb("FrameRear", (-0.75, 0, 2.45), (-1.85, 0, 1.05), 0.06, frame, seg=10)
    box("Battery", (0.55, 0, 1.95), (1.25, 0.34, 0.42),
        mat("BatteryM", (0.14, 0.15, 0.18), roughness=0.45), bevel=0.08)
    bolt = box("BatteryBolt", (0.55, -0.20, 1.95), (0.42, 0.05, 0.26),
               mat("BoltGlow", (0.55, 0.95, 0.65),
                   emission=(0.45, 0.98, 0.58), emission_strength=1.5),
               bevel=0.03)
    _anim_pulse(bolt, 0.10)
    box("BikeSeat", (-0.85, 0, 2.62), (0.85, 0.42, 0.18), dark, bevel=0.09)
    limb("HandleBar", (1.45, -0.55, 2.85), (1.45, 0.55, 2.85), 0.055, dark,
         seg=8)
    limb("HandleStem", (1.45, 0, 2.55), (1.45, 0, 2.85), 0.06, dark, seg=8)
    box("BikeDisplay", (1.45, 0, 3.02), (0.42, 0.08, 0.30),
        mat("BikeDispGlow", (0.50, 0.90, 0.98),
            emission=(0.45, 0.88, 0.98), emission_strength=1.0), bevel=0.03)
    cyl("BikeMotor", (0.15, 0, 1.55), 0.30, 0.30,
        mat("MotorM", (0.72, 0.73, 0.76), metallic=0.85, roughness=0.3),
        rot=(1.5708, 0, 0), seg=18)


def _build_gaming_chair():
    _product_base((0.08, 0.08, 0.12))
    fabric = mat("ChairFabric", (0.14, 0.14, 0.18), roughness=0.85)
    accent = mat("ChairAccent", (0.88, 0.30, 0.34), roughness=0.6,
                 emission=(0.88, 0.26, 0.30), emission_strength=0.35)
    seat = box("ChairSeat", (0, 0.15, 1.45), (1.85, 1.75, 0.42), fabric,
               bevel=0.16)
    back = box("ChairBack", (0, 0.95, 3.05), (1.75, 0.42, 3.1), fabric,
               bevel=0.20)
    back.rotation_euler = (0.10, 0, 0)
    for sx in (-0.62, 0.62):
        stripe = box("ChairStripe", (sx, 0.68, 3.05), (0.34, 0.10, 2.7),
                     accent, bevel=0.08)
        stripe.rotation_euler = (0.10, 0, 0)
        wing = box("ChairWing", (sx * 1.45, 0.55, 2.45), (0.42, 0.85, 1.9),
                   fabric, bevel=0.16)
        wing.rotation_euler = (0.10, 0, -0.12 if sx < 0 else 0.12)
    box("HeadrestPillow", (0, 0.62, 4.35), (0.95, 0.30, 0.55), accent,
        bevel=0.16)
    box("LumbarPillow", (0, 0.55, 2.05), (1.05, 0.32, 0.62), accent,
        bevel=0.16)
    for sx in (-1.15, 1.15):
        limb("ArmPost", (sx, 0.1, 1.55), (sx, 0.1, 2.25), 0.07,
             mat("ArmMetal", (0.72, 0.73, 0.76), metallic=0.8,
                 roughness=0.3), seg=8)
        box("ArmPad", (sx, 0.05, 2.38), (0.42, 1.35, 0.20), fabric,
            bevel=0.09)
    cyl("ChairLift", (0, 0.15, 0.85), 0.13, 0.85,
        mat("LiftChrome", (0.85, 0.86, 0.88), metallic=0.9, roughness=0.22),
        seg=14)
    for i in range(5):
        a = i * 2 * math.pi / 5
        x, y = 1.05 * math.cos(a), 0.15 + 1.05 * math.sin(a)
        limb("ChairLeg", (0, 0.15, 0.48), (x, y, 0.42), 0.07,
             mat("LegMetal", (0.30, 0.30, 0.34), metallic=0.7,
                 roughness=0.35), seg=8)
        ball("Caster", (x, y, 0.28), 0.17,
             mat("CasterM", (0.10, 0.10, 0.12), roughness=0.7),
             seg=14, rings=9)


def _build_drawing_tablet():
    _product_base((0.09, 0.10, 0.13))
    body = mat("TabletBody", (0.14, 0.14, 0.17), metallic=0.4,
               roughness=0.4)
    tab = box("Tablet", (0, 0.25, 1.95), (3.6, 0.22, 2.55), body, bevel=0.10)
    tab.rotation_euler = (-0.16, 0, 0)
    screen = box("TabletScreen", (0, 0.10, 1.98), (3.25, 0.06, 2.20),
                 mat("ScreenArt", (0.62, 0.82, 0.98),
                     emission=(0.50, 0.78, 0.98), emission_strength=0.75),
                 bevel=0.04)
    screen.rotation_euler = (-0.16, 0, 0)
    for i, (x, z, c) in enumerate(((-0.9, 2.45, (0.96, 0.78, 0.35)),
                                   (0.15, 2.15, (0.92, 0.50, 0.62)),
                                   (0.95, 2.55, (0.45, 0.85, 0.55)))):
        blob = ball("ArtBlob", (x, -0.02, z), (0.42, 0.06, 0.34),
                    mat("ArtM%d" % i, c, emission=c, emission_strength=0.5),
                    seg=16, rings=10)
        blob.rotation_euler = (-0.16, 0, 0)
    pen = limb("Stylus", (2.05, -0.75, 0.75), (1.15, -0.15, 2.35), 0.075,
               mat("StylusM", WARM_WHITE, roughness=0.4), seg=12)
    _anim_bob(pen, 0.08)
    cone("StylusTip", (1.08, -0.10, 2.48), 0.07, 0.28,
         mat("TipM", GOLD, metallic=0.85, roughness=0.3),
         rot=(-0.65, 0, 0.55), seg=12)
    box("TabletStand", (0, 0.85, 0.85), (2.2, 0.9, 0.18),
        mat("StandM", (0.30, 0.30, 0.34), metallic=0.6, roughness=0.4),
        bevel=0.05)
    for i, c in enumerate([(0.90, 0.36, 0.32), (0.95, 0.75, 0.30),
                           (0.45, 0.82, 0.48), (0.35, 0.60, 0.92),
                           (0.65, 0.48, 0.92)]):
        cyl("ColorDot", (-1.55 + i * 0.42, -0.95, 0.62), 0.15, 0.10,
            mat("DotM%d" % i, c, roughness=0.5), seg=16)


def _animal_ground(color=(0.52, 0.68, 0.40)):
    ground_disc(8.5, mat("AnimalGround", color, roughness=1.0),
                "GroundAnimal")


def _build_giraffe():
    _animal_ground((0.78, 0.70, 0.44))
    hide = mat("GiraffeHide", (0.92, 0.74, 0.42), roughness=0.85)
    spot = mat("GiraffeSpot", (0.62, 0.40, 0.22), roughness=0.9)
    ball("GiraffeBody", (0, 0, 3.15), (1.85, 0.95, 1.0), hide,
         seg=24, rings=14)
    for sx, sy in ((-1.25, -0.55), (1.25, -0.55), (-1.25, 0.55),
                   (1.25, 0.55)):
        limb("GiraffeLeg", (sx, sy, 2.55), (sx, sy, 0.15), 0.24, hide,
             r2=0.17, seg=12)
        cyl("GiraffeHoof", (sx, sy, 0.12), 0.20, 0.24, spot, seg=12)
    limb("GiraffeNeck", (1.55, 0, 3.55), (2.75, 0, 6.15), 0.46, hide,
         r2=0.34, seg=14)
    for i in range(6):
        t = i / 5
        ball("NeckSpot", (1.75 + t * 1.05, -0.38, 3.95 + t * 2.15),
             (0.20, 0.08, 0.26), spot, seg=12, rings=8)
        box("ManeTuft", (1.45 + t * 1.15, 0, 4.15 + t * 2.2),
            (0.16, 0.10, 0.42), spot, bevel=0.04)
    head = ball("GiraffeHead", (3.15, 0, 6.55), (0.72, 0.44, 0.52), hide,
                seg=20, rings=12)
    _anim_bob(head, 0.07)
    ball("GiraffeMuzzle", (3.85, 0, 6.35), (0.42, 0.34, 0.36),
         mat("MuzzleM", (0.96, 0.85, 0.62), roughness=0.85), seg=16, rings=10)
    for sy in (-0.30, 0.30):
        limb("Ossicone", (2.95, sy, 6.95), (2.90, sy, 7.55), 0.09, hide,
             r2=0.07, seg=8)
        ball("OssiconeTip", (2.90, sy, 7.62), 0.14, spot, seg=12, rings=8)
        ball("GiraffeEar", (2.72, sy * 1.9, 6.70), (0.16, 0.30, 0.20), hide,
             seg=12, rings=8)
        ball("GiraffeEye", (3.35, sy * 1.45, 6.72), 0.09,
             mat("EyeDark", (0.08, 0.07, 0.07), roughness=0.35),
             seg=12, rings=8)
    limb("GiraffeTail", (-1.85, 0, 3.55), (-2.45, 0, 1.95), 0.09, hide,
         r2=0.06, seg=8)
    ball("TailTuft", (-2.48, 0, 1.80), (0.16, 0.16, 0.30), spot,
         seg=12, rings=8)
    tree(-4.6, 2.6, 2.3, mat("AcaciaTrunk", (0.45, 0.33, 0.22),
                             roughness=0.95),
         mat("AcaciaLeaf", (0.38, 0.62, 0.32), roughness=0.9),
         name="Acacia")


def _build_panda():
    _animal_ground((0.45, 0.66, 0.42))
    white = mat("PandaWhite", (0.95, 0.94, 0.92), roughness=0.9)
    black = mat("PandaBlack", (0.12, 0.12, 0.14), roughness=0.9)
    ball("PandaBody", (0, 0, 1.55), (1.35, 1.05, 1.25), white,
         seg=24, rings=14)
    head = ball("PandaHead", (0, -0.55, 3.15), (1.02, 0.88, 0.92), white,
                seg=24, rings=14)
    _anim_bob(head, 0.05)
    for sx in (-0.78, 0.78):
        ball("PandaEar", (sx, -0.35, 3.95), 0.36, black, seg=16, rings=10)
        patch = ball("EyePatch", (sx * 0.48, -1.32, 3.30),
                     (0.26, 0.10, 0.36), black, seg=14, rings=9)
        patch.rotation_euler = (0, 0, -0.4 if sx < 0 else 0.4)
        ball("PandaEye", (sx * 0.48, -1.42, 3.36), 0.09,
             mat("PandaEyeM", (0.05, 0.05, 0.06), roughness=0.3),
             seg=12, rings=8)
        limb("PandaArm", (sx * 1.55, -0.25, 2.15), (sx * 1.95, -0.75, 0.85),
             0.34, black, r2=0.28, seg=12)
        ball("PandaFoot", (sx * 0.95, -1.05, 0.38), (0.48, 0.62, 0.34),
             black, seg=16, rings=10)
    ball("PandaNose", (0, -1.45, 2.98), (0.20, 0.10, 0.14), black,
         seg=14, rings=9)
    limb("Bamboo", (1.75, -1.15, 0.1), (1.95, -1.25, 3.3), 0.09,
         mat("BambooM", (0.42, 0.72, 0.38), roughness=0.8), seg=10)
    for i in range(5):
        leaf = ball("BambooLeaf", (1.95 + (0.35 if i % 2 else -0.35),
                                   -1.25, 2.1 + i * 0.32),
                    (0.42, 0.10, 0.16),
                    mat("BambooLeafM", (0.36, 0.68, 0.34), roughness=0.9),
                    seg=12, rings=8)
        leaf.rotation_euler = (0, 0, 0.5 if i % 2 else -0.5)
    for x, y in ((-3.6, 2.2), (3.8, 2.4), (-4.4, -1.5)):
        limb("BambooStalk", (x, y, 0), (x + 0.2, y, 4.4), 0.10,
             mat("StalkM", (0.45, 0.74, 0.40), roughness=0.8), seg=10)
        ball("StalkLeaves", (x + 0.2, y, 4.55), (0.85, 0.85, 0.65),
             mat("StalkLeafM", (0.34, 0.66, 0.34), roughness=0.9),
             seg=16, rings=10)


def _build_koala():
    _animal_ground((0.48, 0.66, 0.44))
    grey = mat("KoalaGrey", (0.62, 0.64, 0.68), roughness=0.95)
    light = mat("KoalaLight", (0.88, 0.88, 0.86), roughness=0.95)
    limb("EucalyptusTrunk", (0.9, 0.7, -0.2), (0.45, 0.45, 4.6), 0.34,
         mat("EucaTrunk", (0.72, 0.66, 0.58), roughness=0.95), r2=0.24,
         seg=14)
    limb("EucaBranch", (0.55, 0.5, 3.6), (-1.7, 0.2, 4.9), 0.18,
         mat("EucaBranchM", (0.72, 0.66, 0.58), roughness=0.95), r2=0.10,
         seg=10)
    for x, y, z, r in ((-1.9, 0.2, 5.25, 1.15), (0.5, 0.45, 5.5, 1.35),
                       (1.9, 0.7, 4.9, 1.0)):
        ball("EucaCanopy", (x, y, z), (r, r * 0.85, r * 0.75),
             mat("EucaLeaf", (0.45, 0.68, 0.52), roughness=0.95),
             seg=18, rings=11)
    ball("KoalaBody", (-0.25, -0.15, 2.45), (0.95, 0.80, 1.05), grey,
         seg=22, rings=13)
    ball("KoalaBelly", (-0.25, -0.78, 2.30), (0.62, 0.28, 0.78), light,
         seg=18, rings=11)
    head = ball("KoalaHead", (-0.25, -0.35, 3.95), (0.88, 0.72, 0.78), grey,
                seg=22, rings=13)
    _anim_bob(head, 0.04)
    for sx in (-0.95, 0.95):
        ball("KoalaEar", (-0.25 + sx, -0.25, 4.35), (0.42, 0.30, 0.42),
             grey, seg=16, rings=10)
        ball("KoalaEarInner", (-0.25 + sx, -0.52, 4.35), (0.28, 0.12, 0.28),
             light, seg=14, rings=9)
        ball("KoalaEye", (-0.25 + sx * 0.42, -1.02, 4.10), 0.09,
             mat("KoalaEyeM", (0.07, 0.07, 0.08), roughness=0.3),
             seg=12, rings=8)
        limb("KoalaArm", (-0.25 + sx * 0.85, -0.35, 2.95),
             (0.55 + sx * 0.25, 0.25, 3.35), 0.26, grey, r2=0.20, seg=12)
        limb("KoalaLeg", (-0.25 + sx * 0.75, -0.30, 1.75),
             (0.60 + sx * 0.30, 0.30, 1.55), 0.30, grey, r2=0.22, seg=12)
    ball("KoalaNose", (-0.25, -1.08, 3.82), (0.24, 0.12, 0.34),
         mat("KoalaNoseM", (0.16, 0.15, 0.17), roughness=0.55),
         seg=16, rings=10)


def _build_flamingo():
    ground_disc(8.5, mat("LagoonGround", (0.88, 0.80, 0.62), roughness=1.0),
                "GroundLagoon")
    cyl("Lagoon", (0, 0, 0.05), 5.6, 0.10,
        mat("LagoonWater", (0.35, 0.72, 0.85), roughness=0.12, alpha=0.92),
        seg=36)
    pink = mat("FlamingoPink", (0.96, 0.58, 0.66), roughness=0.85)
    deep = mat("FlamingoDeep", (0.92, 0.40, 0.52), roughness=0.85)
    for i, (x, y, s) in enumerate(((0, 0, 1.0), (-2.6, 1.4, 0.78),
                                   (2.7, 1.6, 0.85))):
        body = ball("FlamingoBody", (x, y, 2.35 * s),
                    (1.05 * s, 0.68 * s, 0.72 * s), pink, seg=22, rings=13)
        wing = ball("FlamingoWing", (x - 0.15 * s, y - 0.55 * s, 2.45 * s),
                    (0.85 * s, 0.22 * s, 0.52 * s), deep, seg=18, rings=11)
        limb("FlamingoNeck", (x + 0.85 * s, y, 2.65 * s),
             (x + 1.35 * s, y, 3.85 * s), 0.17 * s, pink, r2=0.14 * s, seg=12)
        head = ball("FlamingoHead", (x + 1.48 * s, y, 4.05 * s),
                    (0.40 * s, 0.30 * s, 0.32 * s), pink, seg=16, rings=10)
        cone("FlamingoBeak", (x + 1.95 * s, y, 3.82 * s), 0.16 * s,
             0.62 * s, mat("BeakM", (0.16, 0.14, 0.15), roughness=0.6),
             rot=(0, -1.15, 0), seg=12)
        limb("FlamingoLeg", (x, y, 1.85 * s), (x, y, 0.08), 0.07 * s, deep,
             seg=8)
        limb("FlamingoLegBent", (x - 0.35 * s, y + 0.25 * s, 1.85 * s),
             (x - 0.75 * s, y + 0.25 * s, 1.05 * s), 0.07 * s, deep, seg=8)
        if i == 0:
            _anim_bob(body, 0.06)
            _anim_bob(head, 0.09)
    for x, y in ((-4.6, -2.6), (4.8, -2.4), (-4.2, 3.4)):
        _palm(x, y, 1.15, mat("LagoonTrunk", (0.55, 0.42, 0.28),
                              roughness=0.95),
              mat("LagoonLeaf", (0.28, 0.60, 0.36), roughness=0.9),
              name="LagoonPalm")


def _build_peacock():
    _animal_ground((0.42, 0.64, 0.40))
    blue = mat("PeacockBlue", (0.14, 0.38, 0.82), metallic=0.35,
               roughness=0.4)
    teal = mat("PeacockTeal", (0.12, 0.68, 0.62), metallic=0.3,
               roughness=0.42)
    green = mat("PeacockGreen", (0.22, 0.72, 0.38), roughness=0.55)
    gold = mat("PeacockGold", GOLD, metallic=0.7, roughness=0.35)
    for i in range(13):
        a = -1.15 + i * (2.3 / 12)
        x, z = 3.1 * math.sin(a), 1.15 + 3.1 * math.cos(a)
        limb("TailFeather", (0, 0.75, 1.15), (x, 0.95, z), 0.055, green,
             r2=0.035, seg=7)
        eye = ball("TailEye", (x, 0.82, z), (0.30, 0.10, 0.42), teal,
                   seg=16, rings=10)
        eye.rotation_euler = (0, 0, -a)
        core = ball("TailEyeCore", (x, 0.70, z), (0.17, 0.08, 0.26), blue,
                    seg=14, rings=9)
        core.rotation_euler = (0, 0, -a)
        ball("TailEyeGold", (x, 0.62, z), (0.09, 0.06, 0.14), gold,
             seg=12, rings=8)
    ball("PeacockBody", (0, -0.15, 1.35), (0.68, 0.95, 0.72), blue,
         seg=22, rings=13)
    limb("PeacockNeck", (0, -0.75, 1.75), (0, -1.05, 2.95), 0.20, blue,
         r2=0.16, seg=12)
    head = ball("PeacockHead", (0, -1.10, 3.22), (0.34, 0.34, 0.38), blue,
                seg=18, rings=11)
    _anim_bob(head, 0.05)
    cone("PeacockBeak", (0, -1.55, 3.16), 0.11, 0.42,
         mat("PeacockBeakM", (0.30, 0.28, 0.30), roughness=0.6),
         rot=(-1.5708, 0, 0), seg=10)
    for dx in (-0.18, 0, 0.18):
        limb("CrestStem", (0, -1.10, 3.52), (dx, -1.10, 3.95), 0.028, blue,
             seg=6)
        ball("CrestFan", (dx, -1.10, 4.05), (0.13, 0.06, 0.17), teal,
             seg=12, rings=8)
    for sx in (-0.30, 0.30):
        ball("PeacockEye", (sx, -1.38, 3.32), 0.07,
             mat("PeacockEyeM", (0.06, 0.06, 0.07), roughness=0.3),
             seg=10, rings=7)
        limb("PeacockLeg", (sx, -0.15, 0.85), (sx, -0.15, 0.08), 0.06,
             mat("PeacockLegM", (0.45, 0.40, 0.36), roughness=0.8), seg=8)
    for x, y in ((-4.4, 2.8), (4.4, 2.8)):
        tree(x, y, 1.5, mat("PeacockTrunk", (0.42, 0.30, 0.20),
                            roughness=0.95),
             mat("PeacockLeaf", (0.28, 0.58, 0.34), roughness=0.9),
             name="PeacockTree")


def _build_ambulance():
    ground_disc(9.5, mat("AmbGround", (0.42, 0.44, 0.48), roughness=0.95),
                "GroundAmb")
    box("AmbRoad", (0, 0, 0.04), (16.0, 4.6, 0.08),
        mat("AmbAsphalt", (0.16, 0.16, 0.18), roughness=0.95))
    for i in range(6):
        box("RoadDash", (-6.5 + i * 2.6, 0, 0.10), (1.3, 0.18, 0.03),
            mat("DashM", WARM_WHITE, roughness=0.7))
    white = mat("AmbWhite", (0.95, 0.95, 0.94), roughness=0.38)
    red = mat("AmbRed", (0.88, 0.24, 0.26), roughness=0.45)
    box("AmbBox", (-1.15, 0, 2.05), (4.6, 2.35, 2.9), white, bevel=0.10)
    box("AmbCab", (2.55, 0, 1.55), (2.5, 2.25, 1.95), white, bevel=0.14)
    box("AmbWindshield", (3.55, 0, 2.05), (0.55, 1.95, 0.95),
        mat("AmbGlass", (0.35, 0.55, 0.75), roughness=0.12, alpha=0.9),
        bevel=0.08)
    box("AmbStripe", (-1.15, -1.20, 1.55), (4.65, 0.06, 0.55), red)
    box("AmbStripeCab", (2.55, -1.15, 1.30), (2.55, 0.06, 0.45), red)
    box("CrossV", (-1.15, -1.22, 2.75), (0.42, 0.06, 1.25), red)
    box("CrossH", (-1.15, -1.22, 2.75), (1.25, 0.06, 0.42), red)
    for x in (-2.55, 2.65):
        for sy in (-1.12, 1.12):
            cyl("AmbWheel", (x, sy, 0.62), 0.62, 0.34,
                mat("AmbTire", (0.09, 0.09, 0.10), roughness=0.85),
                rot=(1.5708, 0, 0), seg=22)
            cyl("AmbHub", (x, sy * 1.02, 0.62), 0.30, 0.36,
                mat("AmbHubM", (0.82, 0.83, 0.86), metallic=0.85,
                    roughness=0.28), rot=(1.5708, 0, 0), seg=16)
    for i, (x, c) in enumerate(((1.95, (0.92, 0.25, 0.28)),
                                (2.55, (0.30, 0.55, 0.98)),
                                (3.15, (0.92, 0.25, 0.28)))):
        lamp = box("Siren", (x, 0, 2.72), (0.48, 0.85, 0.34),
                   mat("Siren%d" % i, c, emission=c, emission_strength=1.6),
                   bevel=0.10)
        if i == 1:
            _anim_pulse(lamp, 0.12)
    for sy in (-0.78, 0.78):
        ball("AmbHeadlight", (3.82, sy, 1.15), (0.16, 0.26, 0.22),
             mat("AmbLightM", (1.0, 0.92, 0.65),
                 emission=(1.0, 0.88, 0.55), emission_strength=1.3),
             seg=14, rings=9)
    box("AmbGrille", (3.84, 0, 0.95), (0.10, 1.15, 0.55),
        mat("GrilleM", (0.25, 0.26, 0.30), metallic=0.6, roughness=0.45),
        bevel=0.04)


def _build_saxophone():
    _product_base((0.10, 0.09, 0.11))
    brass = mat("SaxBrass", (0.88, 0.66, 0.28), metallic=0.92,
                roughness=0.26)
    brass2 = mat("SaxBrass2", (0.96, 0.76, 0.36), metallic=0.92,
                 roughness=0.22)
    limb("SaxBody", (0.55, 0, 4.35), (0.15, 0, 1.55), 0.30, brass, r2=0.36,
         seg=18)
    torus("SaxBow", (-0.15, 0, 1.35), 0.62, 0.30, brass,
          rot=(0, 0, 0), arc=180.0, start=180.0, major=24, minor=14)
    limb("SaxBellTube", (-0.77, 0, 1.35), (-1.05, 0, 2.55), 0.32, brass,
         r2=0.40, seg=18)
    bell = cyl("SaxBell", (-1.18, 0, 3.05), 0.42, 1.05, brass2, r_top=0.95,
               rot=(0, 0.22, 0), seg=26)
    _anim_pulse(bell, 0.03)
    torus("SaxBellRim", (-1.30, 0, 3.55), 0.95, 0.07, brass2,
          rot=(0, 0.22, 0), major=32, minor=8)
    limb("SaxNeck", (0.55, 0, 4.35), (1.25, 0, 4.95), 0.17, brass2, r2=0.12,
         seg=14)
    box("Mouthpiece", (1.55, 0, 5.05), (0.62, 0.20, 0.24),
        mat("MouthM", (0.10, 0.10, 0.12), roughness=0.5), bevel=0.06)
    for i in range(7):
        z = 3.95 - i * 0.36
        x = 0.50 - i * 0.05
        cyl("SaxKey", (x, -0.34, z), 0.17, 0.09,
            mat("PearlKey", (0.96, 0.94, 0.90), roughness=0.3),
            rot=(1.5708, 0, 0), seg=16)
        torus("KeyGuard", (x, -0.30, z), 0.21, 0.035, brass2,
              rot=(1.5708, 0, 0), major=20, minor=6)
    for i, (x, z) in enumerate(((1.55, 1.15), (2.05, 1.75), (1.35, 2.35))):
        note = ball("MusicNote", (x, -0.55, z), (0.20, 0.12, 0.16),
                    mat("NoteM%d" % i, GOLD, metallic=0.8, roughness=0.3,
                        emission=GOLD, emission_strength=0.5),
                    seg=14, rings=9)
        limb("NoteStem", (x + 0.18, -0.55, z), (x + 0.18, -0.55, z + 0.62),
             0.035, mat("NoteStemM", GOLD, metallic=0.8, roughness=0.3),
             seg=6)
        if i == 0:
            _anim_bob(note, 0.14)


def _build_cherry_blossom():
    ground_disc(11.0, mat("CherryGround", (0.52, 0.68, 0.44), roughness=1.0),
                "GroundCherry")
    cyl("CherryPond", (0, -3.8, 0.05), 4.2, 0.10,
        mat("CherryWater", (0.42, 0.68, 0.88), roughness=0.12, alpha=0.92),
        seg=32)
    trunk = mat("CherryTrunk", (0.36, 0.26, 0.20), roughness=0.95)
    blossom = mat("Blossom", (0.97, 0.72, 0.80), roughness=0.95)
    blossom2 = mat("Blossom2", (0.99, 0.84, 0.88), roughness=0.95)
    for i, (x, y, s) in enumerate(((-4.6, 1.8, 1.25), (0, 3.0, 1.5),
                                   (4.6, 1.8, 1.25), (-2.4, -0.6, 0.95),
                                   (2.6, -0.4, 1.0))):
        limb("CherryTrunk", (x, y, 0), (x + 0.35 * s, y, 2.5 * s),
             0.26 * s, trunk, r2=0.17 * s, seg=12)
        for dx, dy, dz, r in ((0, 0, 3.35, 1.55), (-1.05, 0.2, 2.95, 1.1),
                              (1.05, -0.15, 3.05, 1.15),
                              (0.15, 0.55, 3.95, 1.05)):
            ball("BlossomCanopy", (x + dx * s, y + dy * s, dz * s),
                 (r * s, r * 0.85 * s, r * 0.72 * s),
                 blossom if (i + int(dz * 10)) % 2 else blossom2,
                 seg=18, rings=11)
    for i in range(14):
        a = i * 2.4
        petal = ball("FallingPetal",
                     (4.6 * math.cos(a), -1.5 + 2.6 * math.sin(a),
                      0.7 + (i % 5) * 0.55),
                     (0.20, 0.06, 0.14), blossom2, seg=10, rings=7)
        petal.rotation_euler = (0.4, 0.2, a)
        if i == 3:
            _anim_bob(petal, 0.30)
    bridge = box("CherryBridge", (0, -3.8, 0.55), (5.6, 1.25, 0.22),
                 mat("BridgeRed", (0.78, 0.30, 0.28), roughness=0.6),
                 bevel=0.05)
    for sx in (-2.2, -1.1, 0, 1.1, 2.2):
        cyl("BridgePost", (sx, -4.35, 0.95), 0.07, 0.85,
            mat("BridgePostM", (0.66, 0.24, 0.22), roughness=0.6), seg=8)
    limb("BridgeRail", (-2.6, -4.35, 1.38), (2.6, -4.35, 1.38), 0.06,
         mat("BridgeRailM", (0.66, 0.24, 0.22), roughness=0.6), seg=8)


def _build_cactus_desert():
    ground_disc(12.0, mat("CactusGround", (0.90, 0.76, 0.52), roughness=1.0),
                "GroundCactus")
    for x, y, r, h in ((-7.5, 4.5, 4.2, 2.2), (6.5, 5.0, 4.8, 2.7),
                       (0, 7.5, 5.5, 3.2)):
        cone("Mesa", (x, y, h / 2), r, h,
             mat("MesaM", (0.78, 0.52, 0.36), roughness=1.0), seg=18)
        cyl("MesaTop", (x, y, h + 0.06), r * 0.42, 0.14,
            mat("MesaTopM", (0.84, 0.60, 0.42), roughness=1.0), seg=18)
    green = mat("CactusGreen", (0.30, 0.62, 0.38), roughness=0.85)
    flower = mat("CactusFlower", (0.95, 0.52, 0.62), roughness=0.8,
                 emission=(0.95, 0.48, 0.58), emission_strength=0.35)
    for i, (x, y, s) in enumerate(((0, 0, 1.35), (-3.8, -1.6, 0.95),
                                   (3.9, -1.2, 1.05), (-2.2, 2.8, 0.7),
                                   (2.6, 3.0, 0.75))):
        cyl("Saguaro", (x, y, 1.7 * s), 0.42 * s, 3.4 * s, green,
            r_top=0.38 * s, seg=16)
        ball("SaguaroTop", (x, y, 3.42 * s), 0.40 * s, green,
             seg=16, rings=10)
        for sx in (-1, 1):
            limb("CactusArmH", (x + sx * 0.35 * s, y, 2.15 * s),
                 (x + sx * 0.95 * s, y, 2.15 * s), 0.24 * s, green, seg=12)
            cyl("CactusArmV", (x + sx * 0.95 * s, y, 2.75 * s), 0.24 * s,
                1.25 * s, green, r_top=0.21 * s, seg=12)
            ball("CactusArmTop", (x + sx * 0.95 * s, y, 3.40 * s),
                 0.23 * s, green, seg=12, rings=8)
        ball("CactusBloom", (x, y, 3.92 * s), 0.20 * s, flower,
             seg=12, rings=8)
    for i, (x, y) in enumerate(((-5.6, -3.6), (5.8, -3.8), (-1.2, -4.4),
                                (1.6, -4.8))):
        ball("BarrelCactus", (x, y, 0.55), (0.62, 0.62, 0.60), green,
             seg=18, rings=11)
        ball("BarrelBloom", (x, y, 1.22), 0.18, flower, seg=12, rings=8)
    sun = ball("DesertSun", (-7.8, 6.5, 6.8), 0.95,
               mat("SunGlow", (1.0, 0.82, 0.45),
                   emission=(1.0, 0.76, 0.38), emission_strength=1.8),
               seg=20, rings=12)
    _anim_pulse(sun, 0.06)


def _build_hot_spring():
    ground_disc(11.0, mat("SpringGround", (0.55, 0.60, 0.55), roughness=1.0),
                "GroundSpring")
    rock = mat("SpringRock", (0.48, 0.48, 0.50), roughness=0.95)
    for i, (x, y, r) in enumerate(((0, 0.4, 4.6), (-4.8, -2.6, 2.5),
                                   (4.9, -2.4, 2.7))):
        cyl("SpringPool", (x, y, 0.16), r, 0.32,
            mat("SpringWater%d" % i, (0.45, 0.82, 0.90), roughness=0.10,
                alpha=0.92), seg=36)
        torus("PoolRim", (x, y, 0.34), r + 0.18, 0.30, rock, major=36,
              minor=9)
        for j in range(5):
            a = j * 2.5 + i
            ball("SteamPuff", (x + (r - 1.2) * math.cos(a),
                               y + (r - 1.2) * math.sin(a),
                               0.85 + (j % 3) * 0.42),
                 (0.55, 0.55, 0.38),
                 mat("SteamM", (0.96, 0.97, 0.98), roughness=1.0,
                     alpha=0.62), seg=14, rings=9)
    for x, y, s in ((-6.8, 3.2, 1.6), (6.9, 3.4, 1.7), (0, 5.6, 1.9)):
        tree(x, y, s, mat("SpringTrunk", (0.40, 0.30, 0.22), roughness=0.95),
             mat("SpringLeaf", (0.30, 0.60, 0.38), roughness=0.9),
             pine=True, name="SpringPine")
    box("WoodDeck", (0, -5.2, 0.28), (6.4, 1.9, 0.24),
        mat("DeckWood", WOOD, roughness=0.75), bevel=0.04)
    for i in range(6):
        box("DeckPlank", (-2.7 + i * 1.08, -5.2, 0.43), (0.92, 1.75, 0.07),
            mat("PlankM", WOOD_DARK, roughness=0.8))
    for sx in (-2.9, 2.9):
        cyl("LanternPost", (sx, -5.2, 1.05), 0.07, 1.55, rock, seg=10)
        lamp = box("StoneLantern", (sx, -5.2, 2.0), (0.52, 0.52, 0.55),
                   mat("LanternGlow", (1.0, 0.85, 0.55),
                       emission=(1.0, 0.80, 0.45), emission_strength=1.3),
                   bevel=0.06)
        prism("LanternRoof", (sx, -5.2, 2.45), 0.85, 0.85, 0.35, rock)


def _build_salt_flats():
    ground_disc(13.0, mat("SaltGround", (0.96, 0.95, 0.93), roughness=0.55),
                "GroundSalt")
    cyl("SaltMirror", (0, -1.5, 0.05), 7.8, 0.08,
        mat("SaltWater", (0.72, 0.86, 0.97), roughness=0.06, alpha=0.88),
        seg=40)
    for i in range(9):
        a = i * 2.35
        r = 2.2 + (i % 4) * 1.7
        x, y = r * math.cos(a), -1.5 + r * 0.62 * math.sin(a)
        ring = torus("SaltRing", (x, y, 0.12), 0.85 + (i % 3) * 0.35, 0.07,
                     mat("SaltCrust", (0.99, 0.98, 0.96), roughness=0.7),
                     major=26, minor=7)
        ring.scale = (1.0, 0.72, 0.45)
    for x, y, h in ((-8.5, 5.5, 3.4), (-3.5, 7.0, 4.4), (2.5, 6.6, 3.8),
                    (8.0, 5.2, 3.0)):
        cone("SaltMountain", (x, y, h / 2), 3.6, h,
             mat("SaltMtnM", (0.58, 0.55, 0.62), roughness=1.0), seg=16)
        cone("SaltSnowCap", (x, y, h - 0.45), 1.15, 1.1,
             mat("SnowCapM", (0.97, 0.97, 0.98), roughness=0.85), seg=16)
    sun = ball("SaltSun", (6.8, 5.8, 6.2), 0.85,
               mat("SaltSunGlow", (1.0, 0.88, 0.60),
                   emission=(1.0, 0.84, 0.50), emission_strength=1.7),
               seg=20, rings=12)
    _anim_pulse(sun, 0.05)
    for i, (x, y) in enumerate(((-3.2, -3.4), (0.4, -4.2), (3.6, -3.2))):
        ball("SaltCrystal", (x, y, 0.42), (0.34, 0.34, 0.52),
             mat("CrystalM", (0.92, 0.96, 1.0), roughness=0.18, alpha=0.9),
             seg=8, rings=6)


def _build_pine_forest():
    ground_disc(12.0, mat("PineGround", (0.34, 0.50, 0.32), roughness=1.0),
                "GroundPine")
    box("PinePath", (0, -1.0, 0.05), (2.0, 15.0, 0.10),
        mat("PathM", (0.62, 0.52, 0.40), roughness=1.0))
    trunk = mat("PineTrunk", (0.38, 0.27, 0.19), roughness=0.95)
    leaf = mat("PineLeaf", (0.20, 0.48, 0.30), roughness=0.95)
    leaf2 = mat("PineLeaf2", (0.26, 0.56, 0.34), roughness=0.95)
    spots = [(-5.8, 3.8, 2.2), (-3.4, 1.2, 1.8), (-6.4, -1.8, 2.0),
             (-3.0, -4.2, 1.6), (3.6, 3.4, 2.1), (6.0, 0.8, 1.9),
             (3.2, -2.6, 1.7), (6.2, -4.6, 2.0), (0.2, 5.6, 2.4),
             (-1.8, 4.4, 1.7), (2.0, 5.0, 1.8)]
    for i, (x, y, s) in enumerate(spots):
        tree(x, y, s, trunk, leaf if i % 2 else leaf2, pine=True,
             name="Pine")
    cabin_x, cabin_y = 4.9, -0.9
    box("LogCabin", (cabin_x, cabin_y, 0.95), (2.6, 2.1, 1.9),
        mat("CabinWood", WOOD, roughness=0.85), bevel=0.06)
    prism("CabinRoof", (cabin_x, cabin_y, 2.35), 3.1, 2.6, 0.95,
          mat("CabinRoofM", (0.42, 0.30, 0.22), roughness=0.9))
    box("CabinWindow", (cabin_x - 0.55, cabin_y - 1.08, 1.15),
        (0.62, 0.07, 0.62),
        mat("CabinGlow", (1.0, 0.84, 0.52),
            emission=(1.0, 0.78, 0.42), emission_strength=1.2))
    box("CabinDoor", (cabin_x + 0.62, cabin_y - 1.08, 0.82),
        (0.68, 0.07, 1.55), mat("CabinDoorM", WOOD_DARK, roughness=0.85))
    for i in range(7):
        a = i * 2.2
        ball("MushroomCap", (2.4 * math.cos(a) - 1.2, -3.4 + 1.6 * math.sin(a),
                             0.34), (0.30, 0.30, 0.20),
             mat("MushroomM", (0.88, 0.36, 0.32), roughness=0.8),
             seg=14, rings=9)
        cyl("MushroomStem", (2.4 * math.cos(a) - 1.2,
                             -3.4 + 1.6 * math.sin(a), 0.16), 0.11, 0.32,
            mat("StemM", WARM_WHITE, roughness=0.9), seg=10)


def _build_tulip_field():
    ground_disc(12.0, mat("TulipGround", (0.42, 0.66, 0.36), roughness=1.0),
                "GroundTulip")
    cols = [(0.90, 0.30, 0.34), (0.96, 0.78, 0.28), (0.94, 0.58, 0.72),
            (0.62, 0.48, 0.92), (0.96, 0.94, 0.90), (0.94, 0.52, 0.28)]
    for row in range(6):
        y = -4.6 + row * 1.55
        box("TulipRowSoil", (0, y, 0.07), (14.5, 1.05, 0.14),
            mat("SoilM", (0.42, 0.32, 0.24), roughness=1.0))
        for i in range(11):
            x = -6.5 + i * 1.3 + (0.3 if row % 2 else 0)
            limb("TulipStem", (x, y, 0.12), (x, y, 0.78), 0.045,
                 mat("StemGreen", (0.30, 0.62, 0.34), roughness=0.9), seg=7)
            cup = cyl("TulipCup", (x, y, 1.02), 0.17, 0.48,
                      mat("Tulip%d" % ((row + i) % 6), cols[(row + i) % 6],
                          roughness=0.75), r_top=0.24, seg=12)
            if row == 2 and i == 5:
                _anim_bob(cup, 0.08)
    # windmill backdrop
    cyl("MillTower", (6.4, 5.2, 2.6), 1.05, 5.2,
        mat("MillM", (0.86, 0.80, 0.70), roughness=0.9), r_top=0.78, seg=18)
    cone("MillRoof", (6.4, 5.2, 5.85), 1.15, 1.35,
         mat("MillRoofM", (0.52, 0.36, 0.26), roughness=0.9), seg=18)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        blade = box("MillBlade",
                    (6.4 + 1.85 * math.cos(a), 4.05, 5.15 + 1.85 * math.sin(a)),
                    (0.55, 0.08, 3.3),
                    mat("BladeM", WARM_WHITE, roughness=0.8), bevel=0.03)
        blade.rotation_euler = (0, -a + math.pi / 2, 0)
    cyl("MillHub", (6.4, 4.0, 5.15), 0.30, 0.35,
        mat("MillHubM", WOOD_DARK, roughness=0.8), rot=(1.5708, 0, 0),
        seg=14)


def _build_olive_grove():
    ground_disc(11.5, mat("OliveGround", (0.66, 0.66, 0.44), roughness=1.0),
                "GroundOlive")
    trunk = mat("OliveTrunk", (0.48, 0.40, 0.32), roughness=1.0)
    leaf = mat("OliveLeaf", (0.48, 0.62, 0.42), roughness=0.95)
    leaf2 = mat("OliveLeaf2", (0.56, 0.68, 0.46), roughness=0.95)
    spots = [(-4.8, 2.6, 1.35), (0, 3.6, 1.55), (4.8, 2.6, 1.35),
             (-3.2, -1.2, 1.15), (3.2, -1.2, 1.15), (0, -3.4, 1.25)]
    for i, (x, y, s) in enumerate(spots):
        limb("OliveTrunkA", (x, y, 0), (x + 0.30 * s, y, 1.55 * s),
             0.34 * s, trunk, r2=0.24 * s, seg=12)
        limb("OliveTrunkB", (x + 0.30 * s, y, 1.55 * s),
             (x - 0.55 * s, y, 2.55 * s), 0.20 * s, trunk, r2=0.12 * s,
             seg=10)
        limb("OliveTrunkC", (x + 0.30 * s, y, 1.55 * s),
             (x + 1.05 * s, y, 2.65 * s), 0.20 * s, trunk, r2=0.12 * s,
             seg=10)
        for dx, dz, r in ((-0.65, 3.05, 1.15), (0.55, 3.45, 1.35),
                          (1.35, 3.05, 1.05)):
            ball("OliveCanopy", (x + dx * s, y, dz * s),
                 (r * s, r * 0.85 * s, r * 0.68 * s),
                 leaf if i % 2 else leaf2, seg=18, rings=11)
        for j in range(6):
            a = j * 1.7 + i
            ball("OliveFruit", (x + 0.45 * s + 1.05 * s * math.cos(a),
                                y - 0.95 * s, 2.85 * s + 0.45 * math.sin(a)),
                 0.11 * s, mat("OliveFruitM", (0.30, 0.42, 0.24),
                               roughness=0.6), seg=10, rings=7)
    for i, x in enumerate((-1.8, 1.8)):
        cyl("OilJar", (x, -5.3, 0.75), 0.52, 1.5,
            mat("JarClay", (0.76, 0.52, 0.36), roughness=0.85),
            r_top=0.34, seg=18)
        torus("JarRim", (x, -5.3, 1.52), 0.36, 0.07,
              mat("JarRimM", (0.66, 0.44, 0.30), roughness=0.85),
              major=20, minor=7)


def _build_logo_cup():
    accent = (0.94, 0.62, 0.30)
    gold = _logo_base("CAFE", accent)
    cup = cyl("LogoCup", (0, 0.30, 3.05), 0.78, 1.15,
              mat("CupWhite", WARM_WHITE, roughness=0.4), r_top=0.92,
              seg=26)
    _anim_bob(cup, 0.07)
    torus("CupHandle", (1.02, 0.30, 3.05), 0.42, 0.10, gold,
          rot=(0, 1.5708, 0), major=24, minor=8)
    cyl("CoffeeTop", (0, 0.30, 3.64), 0.84, 0.07,
        mat("CoffeeM", (0.30, 0.19, 0.12), roughness=0.35), seg=26)
    for dx in (-0.35, 0.05, 0.42):
        steam = torus("SteamSwirl", (dx, 0.30, 4.15), 0.20, 0.045,
                      mat("SteamGlow", accent, emission=accent,
                          emission_strength=0.9), arc=240.0, major=20,
                      minor=7)
        steam.rotation_euler = (0, 0.5, 0)


def _build_logo_gear():
    accent = (0.42, 0.72, 0.95)
    gold = _logo_base("TECH", accent)
    gear = cyl("LogoGear", (0, 0.30, 3.15), 0.95, 0.34, gold,
               rot=(1.5708, 0, 0), seg=28)
    _anim_spin(gear, axis="Y")
    for i in range(9):
        a = i * 2 * math.pi / 9
        tooth = box("GearTooth", (1.12 * math.cos(a), 0.30,
                                  3.15 + 1.12 * math.sin(a)),
                    (0.42, 0.32, 0.42), gold, bevel=0.05)
        tooth.rotation_euler = (0, -a, 0)
    cyl("GearHole", (0, 0.10, 3.15), 0.42, 0.40,
        mat("GearHoleM", (0.10, 0.11, 0.14), roughness=0.5),
        rot=(1.5708, 0, 0), seg=22)
    ball("GearCore", (0, 0.02, 3.15), (0.26, 0.14, 0.26),
         mat("GearCoreGlow", accent, emission=accent, emission_strength=1.2),
         seg=16, rings=10)


def _build_logo_home():
    accent = (0.50, 0.85, 0.58)
    gold = _logo_base("HOME", accent)
    box("LogoHouseBody", (0, 0.30, 2.85), (1.85, 0.34, 1.55),
        mat("HouseWhite", WARM_WHITE, roughness=0.45), bevel=0.06)
    roof = prism("LogoRoof", (0, 0.30, 3.95), 2.35, 0.55, 0.95, gold)
    _anim_bob(roof, 0.05)
    box("LogoDoor", (0, 0.10, 2.55), (0.55, 0.10, 0.95),
        mat("LogoDoorM", (0.42, 0.30, 0.20), roughness=0.65), bevel=0.05)
    heart = _heart((0, 0.02, 3.30), 0.52,
                   mat("HomeHeart", (0.92, 0.42, 0.48),
                       emission=(0.92, 0.38, 0.44), emission_strength=0.7))
    for sx in (-0.62, 0.62):
        box("LogoWindow", (sx, 0.10, 3.15), (0.42, 0.09, 0.42),
            mat("LogoWinGlow", (1.0, 0.85, 0.52),
                emission=(1.0, 0.80, 0.45), emission_strength=1.0),
            bevel=0.04)


# ------------------------------------------------- v23 scene builders (+40)
def _v23_mats(c1, c2, glow=False):
    return (mat("V23Main", c1, roughness=0.72),
            mat("V23Accent", c2, roughness=0.55,
                emission=c2 if glow else None,
                emission_strength=1.1 if glow else 0.0),
            mat("V23Dark", CHARCOAL, roughness=0.55),
            mat("V23White", WARM_WHITE, roughness=0.5),
            mat("V23Gold", GOLD, metallic=0.85, roughness=0.3))

def _v23_room(c1, c2, seed):
    main, accent, dark, white, gold = _v23_mats(c1, c2)
    _room_shell(wall_color=tuple(min(1.0, v + 0.08) for v in c1),
                floor_color=(0.62, 0.52, 0.42))
    box("Rug", (0, 0.1, 0.03), (4.6, 3.4, 0.05), accent, bevel=0.03)
    box("Counter", (-1.7, 2.35, 0.62), (3.4, 0.85, 1.24), main, bevel=0.04)
    box("CounterTop", (-1.7, 2.32, 1.30), (3.6, 1.0, 0.10), white, bevel=0.02)
    for i in range(4):
        box("ShelfItem", (-2.9 + i * 0.82, 2.82, 2.05 + 0.28 * ((i + seed) % 2)),
            (0.52, 0.18, 0.72), accent if i % 2 else gold, bevel=0.03)
    box("Shelf", (-1.7, 2.9, 1.82), (3.4, 0.24, 0.08), dark)
    box("Sofa", (1.65, 0.75, 0.48), (2.3, 1.0, 0.62), accent, bevel=0.10)
    box("SofaBack", (1.65, 1.22, 1.0), (2.3, 0.24, 0.85), accent, bevel=0.10)
    for sx in (0.62, 2.68):
        box("SofaArm", (sx, 0.75, 0.78), (0.28, 1.0, 0.72), main, bevel=0.08)
    box("Table", (1.55, -0.65, 0.42), (1.7, 0.85, 0.09), dark, bevel=0.02)
    for sx in (0.85, 2.25):
        for sy in (-0.95, -0.35):
            cyl("TableLeg", (sx, sy, 0.2), 0.04, 0.4, gold, seg=10)
    for i, x in enumerate((-2.4, -0.2, 2.0)):
        limb("PendantCord", (x, 0.4, 3.35), (x, 0.4, 2.55), 0.018, dark)
        cone("Pendant", (x, 0.4, 2.42), 0.30, 0.34, gold, seg=18)
        ball("Bulb", (x, 0.4, 2.24), 0.09,
             mat("V23Bulb", (1, 0.9, 0.7), emission=(1, 0.86, 0.6),
                 emission_strength=2.0), seg=12, rings=8)
    cyl("PlantPot", (-3.0, -1.7, 0.32), 0.34, 0.64, accent, r_top=0.42, seg=16)
    ball("Plant", (-3.0, -1.7, 1.25), (0.58, 0.58, 0.72),
         mat("V23Leaf", (0.32, 0.55, 0.34), roughness=0.95), seg=16, rings=10)
    box("WallArt", (1.8, 3.02, 2.15), (1.7, 0.07, 1.05), accent, bevel=0.02)
    box("WallArtInner", (1.8, 2.97, 2.15), (1.45, 0.05, 0.82), white)

def _v23_landmark(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2)
    ground_disc(8.0, mat("V23Ground", (0.62, 0.66, 0.58), roughness=1.0), "Ground")
    box("Plaza", (0, -2.6, 0.04), (7.5, 3.6, 0.08), white)
    if kind == "temple":
        box("PylonL", (-2.5, 1.2, 2.5), (2.2, 1.4, 5.0), main, bevel=0.05)
        box("PylonR", (2.5, 1.2, 2.5), (2.2, 1.4, 5.0), main, bevel=0.05)
        box("Lintel", (0, 1.2, 5.15), (7.2, 1.4, 0.55), accent)
        for x in (-3.6, -1.8, 1.8, 3.6):
            cyl("Column", (x, -0.6, 2.1), 0.34, 4.2, main, seg=16)
            box("Capital", (x, -0.6, 4.35), (0.95, 0.95, 0.32), accent)
        for x in (-1.1, 1.1):
            ball("StatueHead", (x, -1.9, 2.15), 0.42, accent, seg=16, rings=11)
            box("StatueBody", (x, -1.9, 1.0), (0.85, 0.65, 1.9), main, bevel=0.08)
    elif kind == "sphinx":
        box("Body", (0, 0.6, 1.15), (5.6, 2.2, 2.3), main, bevel=0.35)
        box("Chest", (-2.45, 0.45, 1.75), (1.5, 1.9, 3.2), main, bevel=0.25)
        ball("Head", (-2.65, 0.35, 4.15), (0.78, 0.72, 0.95), main, seg=20, rings=13)
        box("HeaddressL", (-2.65, -0.55, 3.55), (1.15, 0.28, 1.9), accent, bevel=0.08)
        box("HeaddressR", (-2.65, 1.25, 3.55), (1.15, 0.28, 1.9), accent, bevel=0.08)
        box("HeaddressTop", (-2.65, 0.35, 5.0), (1.25, 1.9, 0.35), accent, bevel=0.08)
        for sy in (-0.55, 1.25):
            box("Paw", (-4.15, sy, 0.48), (2.6, 0.62, 0.85), main, bevel=0.18)
            for i in range(3):
                ball("Toe", (-5.35, sy - 0.2 + i * 0.2, 0.42), 0.17, accent, seg=10, rings=7)
        cone("PyramidFar", (5.2, 3.8, 2.2), 3.2, 4.4, accent, seg=4)
    elif kind == "colosseum":
        for level in range(3):
            torus("ArcadeRing", (0, 0.4, 1.0 + level * 1.35), 4.4 - level * 0.18,
                  0.52, main, major=36, minor=8)
            for i in range(14):
                a = i * math.pi / 7
                box("ArchPillar", (4.4 * math.cos(a), 0.4 + 3.1 * math.sin(a),
                                   0.85 + level * 1.35), (0.42, 0.42, 1.55), accent,
                    rot=(0, 0, a))
        cyl("Arena", (0, 0.4, 0.16), 3.4, 0.3, mat("V23Sand", (0.86, 0.74, 0.52)), seg=32)
    elif kind == "clocktower":
        box("Tower", (0, 0.6, 4.4), (2.0, 2.0, 8.8), main, bevel=0.05)
        for i in range(6):
            box("TowerWindow", (0, -0.43, 1.2 + i * 1.25), (0.62, 0.06, 0.82), accent)
        cyl("ClockFace", (0, -0.48, 7.55), 0.78, 0.10, white,
            rot=(math.pi / 2, 0, 0), seg=28)
        box("ClockHandH", (0.22, -0.56, 7.72), (0.48, 0.05, 0.09), dark, rot=(0, 0, 0.5))
        box("ClockHandM", (-0.08, -0.56, 7.88), (0.09, 0.05, 0.66), dark)
        prism("TowerRoof", (0, 0.6, 9.55), 2.5, 2.5, 1.7, accent)
        cone("Spire", (0, 0.6, 10.85), 0.32, 1.5, gold, seg=12)
        box("Parliament", (3.6, 1.0, 1.5), (4.8, 2.0, 3.0), main, bevel=0.04)
        for i in range(5):
            box("ParlWindow", (1.9 + i * 0.85, -0.03, 1.7), (0.45, 0.06, 1.15), accent)
    elif kind == "opera":
        box("Podium", (0, 0.4, 0.55), (9.0, 4.6, 1.1), accent, bevel=0.08)
        for i, (x, h) in enumerate(((-3.0, 3.4), (-1.4, 4.6), (0.4, 5.4),
                                    (2.2, 4.2), (3.7, 3.0))):
            ball("Shell", (x, 0.75, 1.0 + h / 2), (0.95, 1.55, h / 2), main,
                 seg=20, rings=13)
            box("ShellGlass", (x, -0.62, 1.55), (1.05, 0.10, 1.7),
                mat("V23Glass", (0.20, 0.38, 0.55), roughness=0.15))
        box("Water", (0, -4.3, 0.03), (13.0, 3.2, 0.06),
            mat("V23Water", c2, roughness=0.15))
        for x in (-4.5, -1.5, 1.5, 4.5):
            cyl("HarbourPost", (x, -3.2, 0.55), 0.09, 1.1, dark, seg=10)
            ball("HarbourLamp", (x, -3.2, 1.22), 0.16, gold, seg=12, rings=8)
    else:  # fuji
        cone("Fuji", (0, 1.2, 3.4), 6.2, 6.8, main, seg=36)
        cone("SnowCap", (0, 1.2, 5.95), 2.35, 2.0, accent, seg=36)
        box("Lake", (0, -4.6, 0.03), (13.0, 3.4, 0.06),
            mat("V23Lake", (0.35, 0.60, 0.85), roughness=0.12))
        trunk = mat("V23Trunk", WOOD_DARK, roughness=1.0)
        leaf = mat("V23Pine", (0.25, 0.48, 0.32), roughness=0.95)
        for x, y, s in ((-5.5, -1.8, 1.2), (5.6, -1.6, 1.35), (-4.2, -3.0, 0.9),
                        (4.3, -3.1, 1.0)):
            tree(x, y, s, trunk, leaf, pine=True, name="FujiPine")
        box("Shrine", (3.4, -2.2, 0.75), (0.18, 0.18, 1.5),
            mat("V23Red", (0.82, 0.25, 0.22), roughness=0.7))
        box("Shrine2", (4.5, -2.2, 0.75), (0.18, 0.18, 1.5),
            mat("V23Red2", (0.82, 0.25, 0.22), roughness=0.7))
        box("ShrineTop", (3.95, -2.2, 1.62), (1.8, 0.24, 0.22),
            mat("V23Red3", (0.82, 0.25, 0.22), roughness=0.7))
    trunk = mat("V23Trunk2", WOOD_DARK, roughness=1.0)
    leaf = mat("V23Leaf2", (0.34, 0.56, 0.36), roughness=0.95)
    for x, y in ((-6.2, -2.8), (6.2, -2.8), (-6.0, 2.8), (6.0, 2.8)):
        tree(x, y, 1.05, trunk, leaf, name="V23Tree")

def _v23_game(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2)
    if kind == "court":
        box("Court", (0, 0, 0.02), (13, 8, 0.08), main)
        box("CourtLine", (0, 0, 0.09), (0.14, 8, 0.03), white)
        torus("CenterCircle", (0, 0, 0.10), 1.25, 0.045, white, major=36, minor=6)
        for sx in (-5.4, 5.4):
            limb("HoopPost", (sx, 0, 0), (sx, 0, 3.6), 0.09, dark)
            box("Backboard", (sx * 0.93, 0, 3.65), (0.10, 1.8, 1.1), white, bevel=0.03)
            torus("Hoop", (sx * 0.86, 0, 3.25), 0.34, 0.035, accent, major=24, minor=6)
        ball("Basketball", (1.8, -1.4, 0.42), 0.42, accent, seg=18, rings=12)
        for i in range(6):
            box("Bench", (-4.5 + i * 1.8, 4.6, 0.45), (1.5, 0.45, 0.18), dark)
    elif kind == "platforms":
        ground_disc(6.5, mat("V23Grass", (0.42, 0.65, 0.40)), "Ground")
        cols = [main, accent, mat("V23Pink", (0.92, 0.50, 0.62)),
                mat("V23Teal", (0.25, 0.75, 0.72))]
        for i in range(9):
            a = i * 0.85
            box("Platform", (3.4 * math.cos(a), 3.4 * math.sin(a), 0.7 + i * 0.62),
                (1.7, 1.7, 0.28), cols[i % 4], rot=(0, 0, a), bevel=0.05)
            ball("Coin", (3.4 * math.cos(a), 3.4 * math.sin(a), 1.25 + i * 0.62),
                 (0.30, 0.08, 0.30), gold, seg=16, rings=10)
        cyl("TowerCore", (0, 0, 3.0), 0.85, 6.0, dark, seg=20)
        cone("TowerTop", (0, 0, 6.7), 1.35, 1.5, accent, seg=20)
        ball("Star", (0, 0, 7.85), 0.42, gold, seg=14, rings=10)
    elif kind == "archery":
        box("Field", (0, 0, 0.02), (13, 9, 0.08), main)
        for i, x in enumerate((-3.6, 0, 3.6)):
            cyl("Target", (x, 3.2, 1.55), 1.05, 0.22, white,
                rot=(math.pi / 2, 0, 0), seg=28)
            cyl("TargetMid", (x, 3.06, 1.55), 0.68, 0.24,
                mat("V23Blue", (0.25, 0.50, 0.90)), rot=(math.pi / 2, 0, 0), seg=24)
            cyl("TargetBull", (x, 2.92, 1.55), 0.34, 0.26, accent,
                rot=(math.pi / 2, 0, 0), seg=20)
            limb("TargetStand", (x - 0.6, 3.35, 0), (x, 3.3, 1.2), 0.06, dark)
            limb("TargetStand2", (x + 0.6, 3.35, 0), (x, 3.3, 1.2), 0.06, dark)
            limb("Arrow", (x + 0.15, -2.6, 1.45), (x, 2.95, 1.58), 0.025, gold)
        for x in (-4.5, -1.5, 1.5, 4.5):
            cone("ConeMarker", (x, -3.4, 0.32), 0.30, 0.64, accent, seg=14)
    else:  # billiards
        _room_shell(wall_color=(0.30, 0.28, 0.30), floor_color=(0.42, 0.32, 0.24))
        box("TableTop", (0, 0.2, 1.02), (4.8, 2.6, 0.22), main, bevel=0.05)
        box("TableRail", (0, 0.2, 1.18), (5.05, 2.85, 0.14), accent, bevel=0.04)
        box("Cloth", (0, 0.2, 1.27), (4.55, 2.35, 0.05), main)
        for sx in (-2.15, 2.15):
            for sy in (-0.95, 1.35):
                cyl("TableLeg", (sx, sy, 0.45), 0.13, 0.9, accent, seg=12)
                cyl("Pocket", (sx, sy, 1.30), 0.20, 0.08, dark, seg=16)
        cols = [(0.92, 0.30, 0.28), (0.95, 0.78, 0.28), (0.28, 0.50, 0.92),
                (0.95, 0.95, 0.92), (0.12, 0.12, 0.14), (0.55, 0.35, 0.85)]
        for i, c in enumerate(cols):
            ball("Ball", (-1.4 + (i % 3) * 0.55, -0.15 + (i // 3) * 0.55, 1.45),
                 0.17, mat("V23Ball%d" % i, c, roughness=0.25), seg=16, rings=11)
        limb("Cue", (2.6, -1.5, 1.55), (0.7, 0.15, 1.42), 0.035,
             mat("V23Cue", (0.82, 0.68, 0.46), roughness=0.6))
        for x in (-1.5, 0, 1.5):
            cone("LampShade", (x, 0.2, 2.85), 0.42, 0.42, gold, seg=18)
            limb("LampCord", (x, 0.2, 3.35), (x, 0.2, 3.05), 0.018, dark)

def _v23_product(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2, glow=True)
    _podium(radius=2.3)
    if kind == "purifier":
        box("Body", (0, 0, 1.75), (1.65, 1.15, 2.9), main, bevel=0.16)
        for i in range(6):
            box("Vent", (0, -0.60, 0.85 + i * 0.34), (1.25, 0.05, 0.13), dark)
        cyl("Display", (0, -0.60, 2.95), 0.30, 0.06, accent,
            rot=(math.pi / 2, 0, 0), seg=24)
        torus("GlowRing", (0, 0, 3.28), 0.55, 0.045, accent, major=32, minor=8)
        for i in range(5):
            ball("AirDot", (-0.7 + i * 0.35, -0.9, 3.75 + 0.18 * (i % 2)), 0.09,
                 accent, seg=10, rings=7)
    elif kind == "robotarm":
        cyl("Base", (0, 0, 0.55), 0.95, 0.5, dark, seg=28)
        cyl("Turret", (0, 0, 1.15), 0.62, 0.75, main, seg=24)
        limb("ArmLow", (0, 0, 1.45), (-1.15, 0, 3.15), 0.34, main, seg=18)
        ball("Joint1", (-1.15, 0, 3.15), 0.48, dark, seg=18, rings=12)
        limb("ArmHigh", (-1.15, 0, 3.15), (0.75, 0, 4.15), 0.27, main, seg=18)
        ball("Joint2", (0.75, 0, 4.15), 0.40, dark, seg=18, rings=12)
        limb("Wrist", (0.75, 0, 4.15), (1.55, 0, 3.35), 0.19, accent, seg=16)
        for sy in (-0.28, 0.28):
            box("Gripper", (1.85, sy, 3.05), (0.55, 0.13, 0.75), dark,
                rot=(0, 0.5, 0), bevel=0.03)
        ball("HeldBall", (1.78, 0, 2.95), 0.34, gold, seg=18, rings=12)
        for i in range(4):
            cyl("BaseBolt", (0.68 * math.cos(i * 1.57), 0.68 * math.sin(i * 1.57),
                             0.84), 0.09, 0.10, gold, seg=10)
    elif kind == "vr":
        box("Headset", (0, 0, 2.15), (2.55, 1.05, 1.25), main, bevel=0.28)
        box("FacePlate", (0, -0.56, 2.15), (2.25, 0.08, 0.95), dark, bevel=0.12)
        for sx in (-0.58, 0.58):
            cyl("LensGlow", (sx, -0.63, 2.18), 0.30, 0.06, accent,
                rot=(math.pi / 2, 0, 0), seg=24)
        torus("Strap", (0, 0.55, 2.35), 1.25, 0.13, dark,
              rot=(math.pi / 2, 0, 0), major=32, minor=8)
        box("TopStrap", (0, 0.25, 3.05), (0.42, 1.7, 0.12), dark, bevel=0.04)
        for sx in (-1.85, 1.85):
            cyl("Controller", (sx, -0.5, 1.05), 0.17, 0.95, dark,
                rot=(0.5, 0, sx * 0.18), seg=16)
            torus("ControllerRing", (sx, -0.72, 1.62), 0.34, 0.055, accent,
                  major=24, minor=8)
        cyl("Stand", (0, 0, 0.85), 0.14, 1.15, gold, seg=14)
    elif kind == "speaker":
        cyl("Body", (0, 0, 1.65), 0.92, 2.5, main, r_top=0.82, seg=32)
        torus("GlowRing", (0, 0, 2.95), 0.84, 0.055, accent, major=40, minor=8)
        cyl("TopPad", (0, 0, 2.92), 0.78, 0.08, dark, seg=32)
        for i in range(4):
            a = i * math.pi / 2 + 0.4
            ball("Button", (0.45 * math.cos(a), 0.45 * math.sin(a), 2.99), 0.09,
                 accent, seg=10, rings=7)
        for i in range(7):
            torus("MeshRing", (0, 0, 0.75 + i * 0.28), 0.94 - i * 0.012, 0.018,
                  dark, major=36, minor=6)
        for i in range(5):
            ball("SoundWave", (-1.45 + i * 0.12, -0.9, 1.5 + i * 0.32), 0.08,
                 accent, seg=10, rings=7)
            ball("SoundWaveR", (1.45 - i * 0.12, -0.9, 1.5 + i * 0.32), 0.08,
                 accent, seg=10, rings=7)
    elif kind == "kettle":
        cyl("Base", (0, 0, 0.48), 1.02, 0.22, dark, seg=32)
        cyl("Body", (0, 0, 1.55), 0.92, 1.95, main, r_top=0.72, seg=32)
        cyl("Lid", (0, 0, 2.60), 0.62, 0.20, dark, seg=28)
        ball("Knob", (0, 0, 2.82), 0.20, accent, seg=14, rings=10)
        cone("Spout", (-1.05, 0, 2.05), 0.34, 1.05, main,
             rot=(0, 0.85, 0), seg=18)
        torus("Handle", (1.02, 0, 1.85), 0.62, 0.11, dark,
              rot=(0, math.pi / 2, 0), arc=210, major=28, minor=8)
        box("Gauge", (0, -0.90, 1.45), (0.34, 0.06, 1.05), accent, bevel=0.03)
        for i in range(4):
            ball("Steam", (-1.55 + 0.16 * i, 0, 2.75 + i * 0.34), 0.16 + i * 0.035,
                 white, seg=12, rings=8)
    else:  # dryer
        cyl("Barrel", (-0.25, 0, 2.55), 0.62, 2.5, main,
            rot=(0, math.pi / 2, 0), r_top=0.48, seg=28)
        cone("Nozzle", (-1.85, 0, 2.55), 0.46, 0.95, dark,
             rot=(0, -math.pi / 2, 0), seg=20)
        cyl("Intake", (1.12, 0, 2.55), 0.58, 0.16, dark,
            rot=(0, math.pi / 2, 0), seg=28)
        torus("IntakeRing", (1.22, 0, 2.55), 0.42, 0.045, accent,
              rot=(0, math.pi / 2, 0), major=28, minor=8)
        box("Handle", (0.55, 0, 1.35), (0.52, 0.58, 1.85), main,
            rot=(0, 0.16, 0), bevel=0.16)
        for i in range(3):
            ball("Button", (0.34, -0.32, 1.85 - i * 0.42), 0.11, accent,
                 seg=12, rings=8)
        limb("Cord", (0.72, 0, 0.45), (1.55, 0.5, 0.38), 0.055, dark)
        limb("Cord2", (1.55, 0.5, 0.38), (2.15, -0.25, 0.38), 0.055, dark)
        for i in range(4):
            torus("AirFlow", (-2.55 - i * 0.42, 0, 2.55), 0.30 + i * 0.10, 0.035,
                  accent, rot=(0, math.pi / 2, 0), major=24, minor=6)

def _v23_logo(kind, c1, c2):
    gold = _logo_base("FORGE", accent=c1)
    main, accent, dark, white, _g = _v23_mats(c1, c2)
    if kind == "logo_paw":
        ball("PawPad", (0, 0.15, 3.05), (0.78, 0.28, 0.62), main, seg=20, rings=13)
        for dx, dz in ((-0.95, 3.75), (-0.34, 4.05), (0.34, 4.05), (0.95, 3.75)):
            ball("Toe", (dx, 0.15, dz), (0.30, 0.24, 0.42), accent, seg=16, rings=11)
    elif kind == "logo_anchor":
        torus("AnchorRing", (0, 0.15, 4.25), 0.42, 0.11, main, major=28, minor=8)
        limb("AnchorShaft", (0, 0.15, 3.95), (0, 0.15, 2.25), 0.14, main)
        box("AnchorBar", (0, 0.15, 3.55), (1.65, 0.24, 0.24), accent, bevel=0.05)
        torus("AnchorArc", (0, 0.15, 2.75), 1.05, 0.14, main, arc=180,
              start=180, major=32, minor=8)
        for sx in (-1.05, 1.05):
            cone("AnchorFluke", (sx, 0.15, 2.95), 0.34, 0.72, accent, seg=14)
    else:
        prism("MountainBig", (-0.55, 0.15, 3.15), 2.6, 0.42, 2.1, main)
        prism("MountainSmall", (0.95, 0.15, 2.85), 1.9, 0.42, 1.55, accent)
        ball("Sun", (1.45, 0.15, 4.25), 0.42, gold, seg=18, rings=12)
        box("MountainBase", (0, 0.15, 2.08), (3.4, 0.30, 0.20), gold, bevel=0.04)

def _v23_animal(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2)
    if kind in ("dolphin", "whale"):
        box("Water", (0, 0, 0.35), (11, 7.5, 0.7),
            mat("V23Sea", (0.16, 0.45, 0.72), roughness=0.15))
        s = 1.0 if kind == "dolphin" else 1.55
        ball("Body", (0, 0, 1.55 * s), (2.5 * s, 0.85 * s, 0.95 * s), main,
             seg=24, rings=15)
        ball("Belly", (0.15, 0, 1.22 * s), (2.15 * s, 0.72 * s, 0.72 * s), accent,
             seg=22, rings=14)
        cone("Snout", (-2.75 * s, 0, 1.48 * s), 0.34 * s, 1.15 * s, main,
             rot=(0, -math.pi / 2, 0), seg=16)
        prism("Dorsal", (0.25 * s, 0, 2.62 * s), 1.0 * s, 0.16, 0.85 * s, main)
        for sy in (-0.95, 0.95):
            ball("Flipper", (-0.75 * s, sy * s, 1.05 * s),
                 (0.85 * s, 0.42 * s, 0.16), main, seg=16, rings=10)
            ball("TailFluke", (2.85 * s, sy * 0.62 * s, 1.72 * s),
                 (0.72 * s, 0.55 * s, 0.15), main, seg=16, rings=10)
        for sy in (-0.62, 0.62):
            ball("Eye", (-2.05 * s, sy * s, 1.78 * s), 0.11 * s, dark, seg=10, rings=7)
        for i in range(7):
            ball("Bubble", (-3.4 + i * 0.95, -1.8 + (i % 3) * 0.5, 0.95 + (i % 2) * 0.4),
                 0.13 + (i % 3) * 0.045, white, seg=12, rings=8)
        if kind == "whale":
            for i in range(5):
                ball("Spray", (-1.7 + (i - 2) * 0.28, 0, 3.65 + 0.28 * (2 - abs(i - 2))),
                     0.17, white, seg=12, rings=8)
        return
    ground_disc(5.6, mat("V23Savanna", (0.72, 0.72, 0.52), roughness=1.0), "Ground")
    if kind == "kangaroo":
        ball("Body", (0.25, 0, 1.85), (0.95, 0.72, 1.25), main, seg=22, rings=14)
        ball("Belly", (-0.28, 0, 1.65), (0.68, 0.55, 0.95), accent, seg=20, rings=13)
        ball("Pouch", (-0.72, 0, 1.28), (0.42, 0.48, 0.55), accent, seg=16, rings=11)
        ball("JoeyHead", (-0.78, 0, 1.92), 0.30, main, seg=16, rings=11)
        for sy in (-0.18, 0.18):
            cone("JoeyEar", (-0.78, sy, 2.32), 0.10, 0.42, main, seg=10)
        limb("Neck", (-0.25, 0, 2.75), (-0.62, 0, 3.45), 0.30, main)
        ball("Head", (-0.85, 0, 3.68), (0.52, 0.42, 0.48), main, seg=20, rings=13)
        ball("Snout", (-1.32, 0, 3.55), (0.34, 0.28, 0.28), accent, seg=16, rings=11)
        for sy in (-0.28, 0.28):
            cone("Ear", (-0.72, sy, 4.32), 0.17, 0.78, main,
                 rot=(sy * 0.7, 0, 0), seg=12)
            limb("Arm", (-0.55, sy * 1.7, 2.35), (-1.05, sy * 1.9, 1.65), 0.13, main)
            limb("Thigh", (0.45, sy * 2.0, 1.35), (-0.25, sy * 2.1, 0.55), 0.30, main)
            box("Foot", (-0.85, sy * 2.1, 0.18), (1.45, 0.30, 0.24), main, bevel=0.08)
        limb("Tail", (1.05, 0, 1.15), (2.85, 0, 0.28), 0.24, main, r2=0.08)
    elif kind in ("hippo", "rhino", "zebra"):
        ball("Body", (0.25, 0, 1.72), (2.15, 1.12, 1.08), main, seg=24, rings=15)
        ball("Head", (-2.05, 0, 1.78), (0.95, 0.82, 0.82), main, seg=22, rings=14)
        ball("Snout", (-2.92, 0, 1.52), (0.62, 0.72, 0.58), accent, seg=20, rings=13)
        for sx in (-1.35, 1.45):
            for sy in (-0.68, 0.68):
                cyl("Leg", (sx, sy, 0.55), 0.34, 1.1, main, seg=16)
                cyl("Hoof", (sx, sy, 0.09), 0.38, 0.18, dark, seg=16)
        for sy in (-0.48, 0.48):
            ball("Eye", (-2.55, sy, 2.12), 0.13, dark, seg=10, rings=7)
            cone("Ear", (-1.72, sy, 2.72), 0.20, 0.55, main,
                 rot=(sy * 0.8, 0, 0), seg=12)
            ball("Nostril", (-3.42, sy * 0.55, 1.68), 0.11, dark, seg=10, rings=7)
        limb("Tail", (2.35, 0, 2.05), (2.95, 0, 1.05), 0.11, main, r2=0.05)
        if kind == "hippo":
            for sy in (-0.34, 0.34):
                cone("Tooth", (-3.28, sy, 1.12), 0.11, 0.42, white, seg=10)
            cyl("MudPool", (0.2, 0, 0.06), 3.6, 0.10,
                mat("V23Mud", (0.42, 0.48, 0.42), roughness=0.35), seg=32)
        elif kind == "rhino":
            cone("HornBig", (-3.15, 0, 2.45), 0.30, 1.45, accent,
                 rot=(0, -0.35, 0), seg=16)
            cone("HornSmall", (-2.55, 0, 2.78), 0.20, 0.85, accent,
                 rot=(0, -0.3, 0), seg=14)
            for i in range(4):
                torus("SkinFold", (-1.0 + i * 0.85, 0, 1.78), 1.10, 0.055, accent,
                      rot=(0, math.pi / 2, 0), major=28, minor=7)
        else:
            for i in range(7):
                torus("Stripe", (-1.45 + i * 0.52, 0, 1.74), 1.08, 0.085, accent,
                      rot=(0, math.pi / 2, 0), major=28, minor=7)
            for i in range(6):
                box("Mane", (-1.85 + i * 0.24, 0, 2.72 - i * 0.05),
                    (0.16, 0.10, 0.72), accent, rot=(0, 0.35, 0))
            ball("Muzzle", (-3.05, 0, 1.62), (0.48, 0.52, 0.46), accent,
                 seg=18, rings=12)
    trunk = mat("V23Trunk3", WOOD_DARK, roughness=1.0)
    leaf = mat("V23Leaf3", (0.38, 0.60, 0.36), roughness=0.95)
    tree(4.4, 2.6, 1.25, trunk, leaf, name="AnimalTree")
    tree(-4.6, 2.9, 1.0, trunk, leaf, pine=True, name="AnimalPine")
    for i in range(8):
        ball("GrassTuft", (-4.2 + i * 1.15, -3.3 + (i % 2) * 0.7, 0.28),
             (0.34, 0.30, 0.30), leaf, seg=12, rings=8)

def _v23_instrument(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2)
    _podium(radius=2.5)
    if kind == "trumpet":
        limb("LeadPipe", (-2.2, 0, 2.45), (0.9, 0, 2.45), 0.13, main)
        limb("LowerPipe", (-1.7, 0, 1.92), (1.15, 0, 1.92), 0.12, main)
        cone("Bell", (-2.85, 0, 2.45), 0.88, 1.25, accent,
             rot=(0, -math.pi / 2, 0), seg=28)
        torus("BellRim", (-3.48, 0, 2.45), 0.88, 0.055, gold,
              rot=(0, math.pi / 2, 0), major=32, minor=8)
        for i, x in enumerate((-0.55, 0.05, 0.65)):
            cyl("Valve", (x, 0, 2.20), 0.21, 1.05, accent, seg=18)
            cyl("ValveCap", (x, 0, 2.82), 0.25, 0.14, gold, seg=18)
            limb("ValveSlide", (x, 0, 1.72), (x, 0.75, 1.72), 0.075, main)
        torus("TuningSlide", (1.35, 0, 2.18), 0.42, 0.10, main,
              rot=(0, math.pi / 2, 0), arc=180, major=24, minor=8)
        cyl("Mouthpiece", (1.62, 0, 2.45), 0.11, 0.55, gold,
            rot=(0, math.pi / 2, 0), r_top=0.16, seg=16)
        for i in range(4):
            ball("Note", (-3.9 + i * 0.35, -0.8, 3.45 + i * 0.34), 0.14, gold,
                 seg=12, rings=8)
    else:
        ball("BodyLow", (0, 0, 1.55), (1.25, 0.48, 1.05), main, seg=24, rings=15)
        ball("BodyHigh", (0, 0, 2.72), (0.98, 0.44, 0.82), main, seg=24, rings=15)
        box("WaistL", (-1.02, 0, 2.12), (0.42, 0.50, 0.72), accent, bevel=0.12)
        box("WaistR", (1.02, 0, 2.12), (0.42, 0.50, 0.72), accent, bevel=0.12)
        for sx in (-0.42, 0.42):
            box("FHole", (sx, -0.50, 2.05), (0.11, 0.05, 0.78), dark,
                rot=(0, 0, sx * 0.55))
        limb("Neck", (0, 0, 3.35), (0.18, 0, 4.75), 0.17, accent)
        box("Fingerboard", (0.08, -0.34, 3.85), (0.52, 0.10, 1.85), dark,
            rot=(0.08, 0, 0), bevel=0.03)
        ball("Scroll", (0.24, 0, 5.02), 0.30, accent, seg=16, rings=11)
        for sx in (-0.16, -0.05, 0.05, 0.16):
            limb("String", (sx, -0.52, 1.15), (sx + 0.18, -0.42, 4.82), 0.014, gold)
        limb("Endpin", (0, 0, 0.62), (0, 0, 0.05), 0.035, dark)
        limb("Bow", (1.65, -0.55, 0.75), (2.25, -0.55, 3.65), 0.035, accent)
        limb("BowHair", (1.78, -0.55, 0.82), (2.36, -0.55, 3.58), 0.014, white)

def _v23_nature(kind, c1, c2):
    main, accent, dark, white, gold = _v23_mats(c1, c2, glow=(kind == "aurora"))
    trunk = mat("V23Trunk4", WOOD_DARK, roughness=1.0)
    leaf = mat("V23Leaf4", (0.32, 0.56, 0.34), roughness=0.95)
    if kind == "savanna":
        ground_disc(8.5, main, "Savanna")
        cyl("BaobabTrunk", (-1.6, 0.8, 2.2), 1.15, 4.4, trunk, r_top=0.72, seg=20)
        for i in range(7):
            a = i * math.pi / 3.5
            limb("BaobabBranch", (-1.6, 0.8, 4.3),
                 (-1.6 + 2.2 * math.cos(a), 0.8 + 2.2 * math.sin(a), 5.65),
                 0.20, trunk, r2=0.07)
            ball("BaobabLeaf", (-1.6 + 2.35 * math.cos(a),
                                0.8 + 2.35 * math.sin(a), 5.85), 0.72, leaf,
                 seg=14, rings=9)
        ball("Sun", (5.8, 4.2, 5.6), 0.85, gold, seg=18, rings=12)
        for x, y, s in ((3.8, -1.8, 1.1), (5.6, 1.4, 0.9), (-5.4, -2.4, 1.0)):
            tree(x, y, s, trunk, leaf, name="Acacia")
        for i in range(10):
            cone("Grass", (-6 + i * 1.25, -4.2 + (i % 3) * 0.8, 0.38), 0.24, 0.76,
                 accent, seg=9)
    elif kind == "aurora":
        box("Snow", (0, 0, 0.02), (15, 11, 0.08), white)
        cyl("Lake", (0, -1.2, 0.10), 4.6, 0.10,
            mat("V23IceLake", (0.35, 0.62, 0.85), roughness=0.12), seg=36)
        for i in range(5):
            box("AuroraBand", (-4.5 + i * 2.2, 4.6, 6.4 - abs(i - 2) * 0.55),
                (2.5, 0.10, 1.15), accent, rot=(0, 0, 0.22 * (i - 2)), bevel=0.18)
        for i in range(14):
            ball("Star", (-6.5 + i * 1.0, 5.2, 7.6 + (i % 3) * 0.55), 0.09, white,
                 seg=8, rings=6)
        for x, y, s in ((-6, 1.8, 1.35), (-4.6, 3.0, 1.1), (5.8, 2.0, 1.4),
                        (4.5, 3.2, 1.05), (6.4, -2.6, 1.0)):
            tree(x, y, s, trunk, leaf, pine=True, name="AuroraPine")
        cone("Peak", (0, 5.6, 2.5), 4.6, 5.0, main, seg=24)
        cone("PeakSnow", (0, 5.6, 4.35), 1.75, 1.9, white, seg=24)
    elif kind == "volcano_island":
        cyl("Sea", (0, 0, 0.02), 8.2, 0.12,
            mat("V23Sea2", (0.18, 0.52, 0.78), roughness=0.15), seg=40)
        cyl("Island", (0, 0.5, 0.55), 5.4, 1.1,
            mat("V23Sand2", (0.88, 0.76, 0.54), roughness=0.95), r_top=4.5, seg=36)
        cone("Volcano", (0, 0.9, 3.15), 3.7, 4.6, main, seg=32)
        cyl("Crater", (0, 0.9, 5.48), 1.05, 0.24, accent, seg=28)
        for i in range(5):
            a = i * 1.26
            limb("LavaFlow", (0.75 * math.cos(a), 0.9 + 0.75 * math.sin(a), 5.35),
                 (2.9 * math.cos(a), 0.9 + 2.9 * math.sin(a), 1.35), 0.20,
                 mat("V23Lava", (0.96, 0.42, 0.16), emission=(1, 0.4, 0.1),
                     emission_strength=1.5), r2=0.34)
        for i in range(6):
            ball("Smoke", (0.35 * i - 0.8, 0.9, 6.05 + i * 0.48), 0.42 + i * 0.10,
                 mat("V23Smoke", (0.72, 0.72, 0.75), roughness=1.0),
                 seg=14, rings=9)
        for x, y in ((-4.3, -2.4), (4.4, -2.2), (-3.6, 3.4)):
            _palm(x, y, 0.85, trunk, leaf, name="IslandPalm")
    elif kind == "fjord":
        box("Water", (0, -0.5, 0.05), (5.2, 13, 0.10),
            mat("V23FjordWater", (0.20, 0.52, 0.72), roughness=0.12))
        for sx in (-1, 1):
            for i in range(4):
                cone("Cliff", (sx * (4.6 + i * 0.35), -4.5 + i * 3.0, 2.5 + i * 0.35),
                     3.0 - i * 0.22, 5.0 + i * 0.7, main, seg=18)
                cone("CliffSnow", (sx * (4.6 + i * 0.35), -4.5 + i * 3.0,
                                   4.85 + i * 0.7), 1.15, 1.5, white, seg=18)
                tree(sx * 3.55, -3.4 + i * 2.7, 0.95, trunk, leaf, pine=True,
                     name="FjordPine")
        box("BoatHull", (0, -2.6, 0.48), (1.15, 2.7, 0.62),
            mat("V23Boat", (0.82, 0.32, 0.26), roughness=0.6), bevel=0.14)
        box("BoatCabin", (0, -2.45, 1.08), (0.82, 1.15, 0.62), white, bevel=0.06)
        limb("Mast", (0, -3.25, 0.75), (0, -3.25, 3.15), 0.045, trunk)
        prism("Sail", (0.42, -3.25, 2.05), 0.95, 0.06, 1.85, white)
    elif kind == "meadow":
        ground_disc(8.5, main, "Meadow")
        cols = [(0.96, 0.55, 0.65), (0.98, 0.82, 0.35), (0.72, 0.58, 0.95),
                (0.96, 0.95, 0.92), (0.95, 0.45, 0.38)]
        for i in range(34):
            x = -6.4 + (i * 1.37) % 12.8
            y = -4.6 + (i * 2.11) % 9.0
            limb("Stem", (x, y, 0), (x, y, 0.55), 0.025, leaf)
            ball("Flower", (x, y, 0.68), 0.17,
                 mat("V23Flower%d" % (i % 5), cols[i % 5], roughness=0.7),
                 seg=12, rings=8)
        for x, y, s in ((-5.8, 3.4, 1.35), (5.9, 3.2, 1.2), (0.5, 5.0, 1.05)):
            tree(x, y, s, trunk, leaf, name="MeadowTree")
        for i in range(5):
            ball("Butterfly", (-3.5 + i * 1.7, -1.8 + (i % 2), 1.65 + (i % 3) * 0.3),
                 (0.30, 0.10, 0.20), accent, seg=12, rings=8)
    elif kind == "redwood":
        ground_disc(8.5, mat("V23ForestFloor", (0.36, 0.48, 0.32)), "ForestFloor")
        for i, (x, y, s) in enumerate(((-4.8, 2.6, 1.5), (-2.2, 3.8, 1.8),
                                       (0.6, 4.4, 2.0), (3.4, 3.6, 1.65),
                                       (5.6, 2.2, 1.4), (-5.8, -1.2, 1.15),
                                       (6.0, -1.5, 1.2))):
            cyl("RedwoodTrunk", (x, y, 2.6 * s), 0.42 * s, 5.2 * s, main,
                r_top=0.26 * s, seg=16)
            cone("RedwoodTop", (x, y, 6.1 * s), 1.35 * s, 3.4 * s, leaf, seg=16)
            cone("RedwoodMid", (x, y, 4.7 * s), 1.65 * s, 2.8 * s, leaf, seg=16)
        box("Path", (0, -3.2, 0.05), (1.7, 6.5, 0.08),
            mat("V23Path", (0.76, 0.68, 0.54), roughness=1.0))
        for i in range(9):
            ball("Fern", (-4.8 + i * 1.2, -3.9 + (i % 3) * 0.9, 0.34),
                 (0.48, 0.42, 0.34), leaf, seg=12, rings=8)
        ball("Sunbeam", (3.8, 4.8, 8.6), 0.65, gold, seg=16, rings=11)
    else:  # snowpeaks
        box("SnowField", (0, 0, 0.02), (16, 11, 0.08), white)
        for x, y, h, r in ((-5.2, 2.8, 6.4, 4.2), (-0.6, 4.0, 8.2, 5.0),
                           (4.4, 2.9, 6.9, 4.4), (7.0, 0.8, 4.8, 3.2)):
            cone("Peak", (x, y, h / 2), r, h, main, seg=26)
            cone("PeakSnow", (x, y, h - h * 0.18), r * 0.38, h * 0.36, white, seg=26)
        cyl("FrozenLake", (0, -3.3, 0.10), 3.9, 0.10,
            mat("V23Frozen", (0.62, 0.84, 0.96), roughness=0.10), seg=36)
        for x, y, s in ((-6.2, -2.2, 1.15), (6.3, -2.4, 1.25), (-4.4, -4.2, 0.9),
                        (4.6, -4.3, 0.95)):
            tree(x, y, s, trunk, leaf, pine=True, name="SnowPine")
        box("Cabin", (3.1, -3.0, 0.72), (1.9, 1.5, 1.35), trunk, bevel=0.05)
        prism("CabinRoof", (3.1, -3.0, 1.72), 2.25, 1.85, 0.85, white)
        box("CabinWindow", (3.1, -3.78, 0.82), (0.62, 0.06, 0.58), gold)

def _make_v23_builder(recipe, c1, c2, seed):
    def build():
        if recipe == "room":
            _v23_room(c1, c2, seed)
        elif recipe in ("temple", "sphinx", "colosseum", "clocktower",
                        "opera", "fuji"):
            _v23_landmark(recipe, c1, c2)
        elif recipe in ("court", "platforms", "archery", "billiards"):
            _v23_game(recipe, c1, c2)
        elif recipe in ("purifier", "robotarm", "vr", "speaker", "kettle",
                        "dryer"):
            _v23_product(recipe, c1, c2)
        elif recipe.startswith("logo_"):
            _v23_logo(recipe, c1, c2)
        elif recipe in ("trumpet", "cello"):
            _v23_instrument(recipe, c1, c2)
        elif recipe in ("savanna", "aurora", "volcano_island", "fjord",
                        "meadow", "redwood", "snowpeaks"):
            _v23_nature(recipe, c1, c2)
        else:
            _v23_animal(recipe, c1, c2)
    return build


# v24 scenes: parametric builders (landmarks, games, products, animals)
def _v24_build(shape, c1, c2, seed):
    main, accent, dark, white, gold = _v23_mats(c1, c2, glow=shape in ("jellyfish", "starry"))
    leaf = mat("V24Leaf", (0.32, 0.62, 0.36), roughness=0.9)
    trunk = mat("V24Trunk", (0.42, 0.30, 0.20), roughness=0.95)
    if shape == "room":
        _v23_room(c1, c2, seed)
        for i in range(5):
            ball("V24Decor", (-3.2 + i * 1.6, -1.9, 1.15 + (i % 2) * 0.55),
                 0.34, accent if i % 2 else gold, seg=16, rings=11)
        return
    ground_disc(8.5, main if shape in ("lagoon", "beach") else
                mat("V24Ground", (0.55, 0.62, 0.52), roughness=1.0), "Ground")
    if shape == "statue":
        box("Pedestal", (0, 0.6, 1.1), (2.4, 2.4, 2.2), accent, bevel=0.08)
        cyl("Robe", (0, 0.6, 3.6), 0.95, 3.0, main, r_top=0.55, seg=22)
        ball("Head", (0, 0.6, 5.55), (0.52, 0.52, 0.62), main, seg=20, rings=14)
        for i in range(7):
            cone("CrownSpike", (-0.66 + i * 0.22, 0.6, 6.35), 0.09, 0.75, main, seg=10)
        limb("ArmUp", (0.55, 0.6, 4.8), (1.55, 0.6, 6.15), 0.20, main)
        cyl("Torch", (1.65, 0.6, 6.55), 0.22, 0.65, gold, seg=16)
        ball("Flame", (1.65, 0.6, 7.15), 0.34, gold, seg=16, rings=11)
        box("Tablet", (-1.05, 0.35, 4.15), (0.75, 0.16, 1.05), accent, bevel=0.04)
    elif shape == "bridge":
        box("Water", (0, 0, 0.06), (17, 9, 0.10),
            mat("V24Water", (0.25, 0.52, 0.72), roughness=0.14))
        box("Deck", (0, 0, 2.15), (15.5, 2.1, 0.28), dark, bevel=0.05)
        for x in (-4.6, 4.6):
            for sy in (-0.95, 0.95):
                box("Tower", (x, sy, 3.6), (0.55, 0.42, 7.2), main, bevel=0.05)
            box("TowerBar", (x, 0, 6.15), (0.55, 2.3, 0.42), main)
            box("TowerBar2", (x, 0, 4.35), (0.55, 2.3, 0.42), main)
        for i in range(17):
            x = -7.2 + i * 0.9
            h = 2.45 + 4.3 * max(0.0, 1 - (x / 7.6) ** 2) if abs(x) < 4.6 else 3.4
            cyl("Cable", (x, -1.02, (2.3 + h) / 2), 0.035, h - 2.3, main, seg=8)
            cyl("Cable2", (x, 1.02, (2.3 + h) / 2), 0.035, h - 2.3, main, seg=8)
        for x in (-2.8, 0.4, 3.2):
            box("Car", (x, -0.45, 2.55), (1.15, 0.55, 0.42), accent, bevel=0.09)
    elif shape == "faces":
        cone("Mountain", (0, 1.6, 3.4), 6.4, 6.8, main, seg=30)
        for i, x in enumerate((-3.3, -1.1, 1.1, 3.3)):
            ball("Face", (x, -1.15, 4.35 - abs(i - 1.5) * 0.28),
                 (0.82, 0.55, 1.05), accent, seg=20, rings=14)
            ball("Nose", (x, -1.72, 4.15 - abs(i - 1.5) * 0.28), 0.24,
                 accent, seg=14, rings=10)
            box("Brow", (x, -1.66, 4.78 - abs(i - 1.5) * 0.28),
                (0.95, 0.16, 0.22), main)
        for x in (-5.6, -4.2, 4.4, 5.8):
            tree(x, -2.6, 1.05, trunk, leaf, pine=True, name="RushPine")
    elif shape == "stones":
        import math as _m
        for i in range(12):
            a = i * _m.pi / 6
            x, y = 4.3 * _m.cos(a), 4.3 * _m.sin(a) + 0.4
            box("Stone", (x, y, 1.35), (0.85, 0.55, 2.7), main, bevel=0.08)
            if i % 2 == 0:
                box("Lintel", (x, y, 2.95), (1.55, 0.62, 0.42), accent, bevel=0.06)
        cyl("Altar", (0, 0.4, 0.35), 1.25, 0.7, accent, seg=24)
        for x in (-6.2, 6.2):
            tree(x, 2.8, 1.1, trunk, leaf, name="HengeTree")
    elif shape == "temple2":
        box("Steps", (0, 0.4, 0.35), (10.5, 5.6, 0.7), accent, bevel=0.05)
        box("Steps2", (0, 0.4, 0.85), (9.6, 4.9, 0.45), main, bevel=0.05)
        for i in range(8):
            x = -4.2 + i * 1.2
            cyl("ColumnF", (x, -1.55, 2.75), 0.34, 3.5, main, seg=18)
            cyl("ColumnB", (x, 2.35, 2.75), 0.34, 3.5, main, seg=18)
        box("Roof", (0, 0.4, 4.75), (10.2, 5.2, 0.45), accent, bevel=0.05)
        prism("Pediment", (0, -1.65, 5.55), 9.4, 0.55, 1.25, main)
        box("Cella", (0, 0.55, 2.65), (6.8, 2.7, 3.3), accent, bevel=0.06)
    elif shape == "domes":
        box("Cathedral", (0, 0.7, 1.75), (5.6, 4.2, 3.5), white, bevel=0.08)
        box("Base", (0, 0.7, 0.25), (6.6, 5.0, 0.5), accent, bevel=0.05)
        for x, y, h, m in ((0, 0.7, 3.3, main), (-2.2, -0.6, 2.3, accent),
                           (2.2, -0.6, 2.3, gold), (-2.2, 2.0, 2.1, gold),
                           (2.2, 2.0, 2.1, main)):
            cyl("Drum", (x, y, 3.5 + h * 0.22), 0.72, h * 0.45, white, seg=18)
            cone("OnionDome", (x, y, 3.9 + h * 0.62), 0.95, h * 0.85, m, seg=20)
            ball("DomeTip", (x, y, 4.35 + h * 1.02), 0.20, gold, seg=14, rings=10)
        for x in (-1.6, 0, 1.6):
            box("ArchWindow", (x, -1.46, 1.75), (0.72, 0.08, 1.45), dark, bevel=0.12)
    elif shape in ("volley", "golf", "darts", "tabletennis"):
        box("Court", (0, 0.2, 0.10), (11, 6.4, 0.18), main, bevel=0.05)
        if shape == "volley":
            box("Net", (0, 0.2, 1.55), (0.08, 6.2, 1.25), white)
            for sy in (-3.0, 3.4):
                cyl("Post", (0, sy, 1.55), 0.09, 3.1, dark, seg=12)
            ball("Ball", (2.4, -1.4, 2.5), 0.42, accent, seg=18, rings=12)
            for x in (-3.4, 3.4):
                box("Line", (x, 0.2, 0.22), (0.14, 6.2, 0.04), white)
            for x, y in ((-2.6, -1.5), (-2.6, 1.8), (2.6, -1.5), (2.6, 1.8)):
                cyl("Player", (x, y, 0.95), 0.30, 1.55, accent, seg=14)
                ball("PlayerHead", (x, y, 1.98), 0.30, white, seg=14, rings=10)
        elif shape == "golf":
            for i, (x, y) in enumerate(((-3.6, -1.6), (0.2, 1.2), (3.8, -0.8))):
                cyl("Green", (x, y, 0.24), 1.45, 0.10, leaf, seg=26)
                cyl("Hole", (x + 0.5, y, 0.31), 0.22, 0.05, dark, seg=16)
                cyl("FlagPole", (x + 0.5, y, 0.95), 0.035, 1.3, white, seg=8)
                prism("Flag", (x + 0.82, y, 1.45), 0.62, 0.05, 0.42, accent)
                ball("GolfBall", (x - 0.8, y - 0.4, 0.42), 0.17, white, seg=14, rings=10)
            box("Bridge", (0, -2.5, 0.55), (3.4, 0.9, 0.18), trunk, bevel=0.05)
        elif shape == "darts":
            box("Wall", (0, 3.15, 2.2), (8.5, 0.25, 4.4), dark)
            for r, m in ((1.45, white), (1.12, dark), (0.78, accent), (0.42, white), (0.20, accent)):
                cyl("DartRing", (0, 2.95, 2.55), r, 0.12, m, seg=32)
            for x, z in ((-0.5, 2.9), (0.35, 2.3), (0.1, 2.75)):
                limb("Dart", (x, 1.55, z), (x, 2.88, z), 0.045, gold)
                cone("DartFlight", (x, 1.42, z), 0.20, 0.42, accent, seg=12)
            box("Counter", (0, -2.3, 0.65), (6.4, 1.1, 1.3), trunk, bevel=0.06)
        else:
            box("Table", (0, 0.2, 1.05), (6.8, 3.8, 0.18), main, bevel=0.04)
            box("Net", (0, 0.2, 1.42), (0.07, 3.8, 0.55), white)
            for x in (-3.0, 3.0):
                for sy in (-1.5, 1.9):
                    cyl("Leg", (x, sy, 0.5), 0.09, 1.0, dark, seg=10)
            for x, y in ((-2.4, -1.1), (2.5, 1.4)):
                cyl("Paddle", (x, y, 1.45), 0.52, 0.09, accent, seg=22)
                box("Handle", (x, y - 0.72, 1.32), (0.20, 0.55, 0.09), trunk)
            ball("Ball", (0.9, -0.7, 1.55), 0.20, white, seg=16, rings=11)
    elif shape == "appliance":
        _podium(2.7)
        box("Body", (0, 0, 1.55), (2.15, 1.65, 2.15), main, bevel=0.22)
        cyl("Top", (0, 0, 2.85), 0.78, 0.55, accent, seg=24)
        cyl("Dial", (0, -0.88, 1.75), 0.38, 0.16, gold, seg=22)
        box("Panel", (0, -0.86, 2.35), (1.25, 0.08, 0.42), dark, bevel=0.05)
        for i in range(4):
            ball("Button", (-0.66 + i * 0.44, -0.90, 1.12), 0.13,
                 accent if i % 2 else gold, seg=14, rings=10)
        limb("Handle", (1.15, 0, 2.25), (1.75, 0, 1.55), 0.13, dark)
        box("Base", (0, 0, 0.42), (2.55, 2.0, 0.32), dark, bevel=0.08)
        ball("AccentBall", (-1.85, -1.35, 0.55), 0.48, accent, seg=18, rings=12)
    elif shape.startswith("logo_"):
        _logo_base("FORGE", accent=c2)
        if shape == "logo_butterfly":
            for sx in (-1, 1):
                ball("WingTop", (sx * 1.05, 0, 2.85), (1.05, 0.28, 0.78), main, seg=20, rings=14)
                ball("WingLow", (sx * 0.92, 0, 1.78), (0.88, 0.26, 0.62), accent, seg=20, rings=14)
                limb("Antenna", (sx * 0.12, 0, 3.35), (sx * 0.72, 0, 4.05), 0.045, gold)
            cyl("Body", (0, 0, 2.45), 0.24, 1.9, dark, seg=16)
            ball("Head", (0, 0, 3.55), 0.34, dark, seg=16, rings=11)
        elif shape == "logo_key":
            torus("KeyRing", (-1.25, 0, 2.75), 0.95, 0.20, main)
            limb("KeyShaft", (-0.45, 0, 2.75), (2.15, 0, 2.75), 0.20, main)
            box("KeyTooth", (1.55, 0, 2.18), (0.34, 0.34, 0.85), main, bevel=0.05)
            box("KeyTooth2", (2.08, 0, 2.32), (0.34, 0.34, 0.58), accent, bevel=0.05)
            ball("KeyGem", (-1.25, -0.22, 2.75), 0.34, accent, seg=16, rings=11)
        else:
            ball("Globe", (0, 0, 2.75), 1.55, main, seg=28, rings=20)
            for i, (x, z, s) in enumerate(((-0.75, 3.25, 0.55), (0.55, 3.55, 0.45),
                                           (0.82, 2.35, 0.62), (-0.45, 2.05, 0.48))):
                ball("Continent", (x, -1.28, z), (s, 0.30, s * 0.78), accent, seg=16, rings=11)
            torus("Orbit", (0, 0, 2.75), 2.05, 0.07, gold)
            cyl("Stand", (0, 0, 0.95), 0.16, 1.15, dark, seg=14)
    elif shape in ("gorilla", "crocodile", "seahorse", "jellyfish"):
        if shape == "gorilla":
            ball("Body", (0, 0.2, 1.65), (1.25, 0.95, 1.35), main, seg=24, rings=17)
            ball("Belly", (0, -0.72, 1.45), (0.88, 0.45, 1.0), accent, seg=20, rings=14)
            ball("Head", (0, -0.15, 3.25), (0.78, 0.72, 0.82), main, seg=22, rings=16)
            ball("Face", (0, -0.78, 3.12), (0.55, 0.30, 0.58), accent, seg=18, rings=13)
            for sx in (-1, 1):
                limb("Arm", (sx * 1.15, -0.15, 2.45), (sx * 1.75, -0.55, 0.65), 0.34, main)
                ball("Fist", (sx * 1.78, -0.58, 0.48), 0.42, main, seg=16, rings=11)
                ball("Foot", (sx * 0.72, -0.85, 0.30), (0.55, 0.78, 0.30), main, seg=16, rings=11)
                ball("Ear", (sx * 0.78, -0.05, 3.42), 0.24, accent, seg=14, rings=10)
        elif shape == "crocodile":
            box("Water", (0, 0, 0.08), (13, 7.5, 0.14),
                mat("V24Swamp", (0.30, 0.58, 0.52), roughness=0.2))
            ball("Body", (-0.4, 0, 0.72), (3.1, 0.95, 0.62), main, seg=24, rings=16)
            box("Snout", (3.15, 0, 0.68), (2.3, 1.05, 0.52), main, bevel=0.16)
            box("Jaw", (3.05, 0, 0.34), (2.15, 0.92, 0.28), accent, bevel=0.12)
            for i in range(9):
                cone("Tooth", (2.25 + i * 0.24, -0.48, 0.48), 0.07, 0.30, white, seg=8)
                cone("BackSpike", (-2.9 + i * 0.62, 0, 1.32), 0.20, 0.48, accent, seg=10)
            for sx in (-1.9, 1.35):
                for sy in (-1.05, 1.05):
                    limb("Leg", (sx, sy * 0.72, 0.55), (sx + 0.35, sy, 0.22), 0.24, main)
            cone("Tail", (-4.35, 0, 0.62), 0.62, 2.6, main, seg=16)
            for sx in (-0.38, 0.38):
                ball("Eye", (2.15, sx, 1.18), 0.20, gold, seg=14, rings=10)
        elif shape == "seahorse":
            cyl("Sea", (0, 0, 0.05), 5.6, 0.12,
                mat("V24Sea", (0.30, 0.62, 0.82), roughness=0.16), seg=36)
            ball("Body", (0, 0, 2.35), (0.95, 0.72, 1.55), main, seg=24, rings=17)
            ball("Belly", (0.62, 0, 2.05), (0.62, 0.58, 1.15), accent, seg=20, rings=14)
            ball("Head", (0.72, 0, 4.05), (0.72, 0.58, 0.62), main, seg=20, rings=14)
            cyl("Snout", (1.62, 0, 3.95), 0.20, 1.05, accent, seg=16)
            for i in range(6):
                cone("Crown", (-0.15 + i * 0.18, 0, 4.72), 0.11, 0.48, gold, seg=10)
                cone("BackSpine", (-0.88, 0, 1.55 + i * 0.48), 0.16, 0.52, accent, seg=10)
            torus("TailCurl", (0.35, 0, 0.78), 0.72, 0.24, main)
            ball("Fin", (-0.95, 0, 2.85), (0.55, 0.14, 0.72), accent, seg=16, rings=11)
            for x in (-3.4, 3.2):
                cone("Coral", (x, -1.8, 0.75), 0.55, 1.5, accent, seg=14)
        else:
            cyl("Sea", (0, 0, 0.05), 6.2, 0.12,
                mat("V24Deep", (0.16, 0.38, 0.68), roughness=0.16), seg=36)
            ball("Bell", (0, 0, 3.55), (1.75, 1.75, 1.25), main, seg=28, rings=20)
            ball("BellGlow", (0, 0, 3.15), (1.30, 1.30, 0.78), accent, seg=24, rings=16)
            import math as _m
            for i in range(10):
                a = i * _m.pi / 5
                x, y = 1.25 * _m.cos(a), 1.25 * _m.sin(a)
                limb("Tentacle", (x, y, 2.75), (x * 1.18, y * 1.18, 0.75), 0.11, accent)
                ball("TentacleTip", (x * 1.18, y * 1.18, 0.68), 0.17, gold, seg=12, rings=9)
            for x, y in ((-3.6, -2.0), (3.7, -1.6), (-2.8, 2.6)):
                ball("Bubble", (x, y, 1.65), 0.34, white, seg=16, rings=11)
    elif shape in ("harp", "accordion", "banjo"):
        _podium(2.7)
        if shape == "harp":
            limb("Pillar", (-1.35, 0, 0.65), (-1.35, 0, 4.35), 0.20, main)
            limb("Neck", (-1.35, 0, 4.35), (1.45, 0, 3.15), 0.20, main)
            limb("Soundboard", (1.45, 0, 3.15), (0.55, 0, 0.65), 0.26, accent)
            box("Base", (0, 0, 0.58), (3.3, 0.85, 0.42), trunk, bevel=0.08)
            for i in range(9):
                x = -1.05 + i * 0.28
                top = 4.22 - i * 0.13
                limb("String", (x, -0.10, 0.85), (x, -0.10, top), 0.022, gold)
        elif shape == "accordion":
            box("LeftBox", (-1.45, 0, 2.15), (1.05, 1.25, 2.9), main, bevel=0.12)
            box("RightBox", (1.45, 0, 2.15), (1.05, 1.25, 2.9), main, bevel=0.12)
            for i in range(7):
                box("Bellows", (-0.78 + i * 0.26, 0, 2.15),
                    (0.17, 1.05 - (i % 2) * 0.14, 2.55), accent, bevel=0.04)
            for i in range(8):
                box("Key", (2.02, -0.42, 1.05 + i * 0.30), (0.10, 0.62, 0.20), white)
                ball("Button", (-2.02, -0.35 + (i % 3) * 0.35, 1.05 + i * 0.30),
                     0.11, gold, seg=12, rings=9)
        else:
            cyl("Body", (0, 0, 1.85), 1.45, 0.42, main, seg=32)
            cyl("HeadSkin", (0, -0.26, 1.85), 1.18, 0.10, white, seg=32)
            limb("Neck", (0.95, 0, 2.75), (2.55, 0, 4.55), 0.20, trunk)
            box("Headstock", (2.72, 0, 4.78), (0.62, 0.30, 0.85), dark, bevel=0.06)
            for i in range(5):
                limb("String", (-0.55 + i * 0.27, -0.34, 1.05),
                     (2.55, -0.20, 4.55), 0.022, gold)
            cyl("Bridge", (0, -0.36, 1.85), 0.34, 0.12, accent, seg=20)
    else:  # nature
        if shape == "lagoon":
            cyl("Lagoon", (0, 0, 0.10), 6.4, 0.16, main, seg=40)
            for i, (x, y) in enumerate(((-3.8, -1.8), (-1.4, 2.4), (2.2, -2.6), (4.0, 1.8), (0.4, -0.6))):
                cone("Coral", (x, y, 0.85), 0.62, 1.7, accent, seg=16)
                ball("CoralTop", (x, y, 1.78), 0.42, gold, seg=16, rings=11)
            for x in (-5.4, 5.5):
                _palm(x, 2.9, 1.05, trunk, leaf, name="LagoonPalm")
        elif shape == "misty":
            for x, y, h, r in ((-4.6, 2.6, 6.2, 4.0), (-0.4, 3.6, 7.8, 4.8), (4.2, 2.4, 6.0, 3.8)):
                cone("MistPeak", (x, y, h / 2), r, h, main, seg=28)
                cone("MistSnow", (x, y, h - h * 0.16), r * 0.36, h * 0.32, white, seg=28)
            for i, z in enumerate((1.5, 2.6, 3.7)):
                box("MistBand", (0, -0.6 - i * 0.5, z), (13.5 - i * 1.6, 1.15, 0.42), accent, bevel=0.20)
            for x in (-5.8, -3.9, 4.1, 5.9):
                tree(x, -3.4, 1.0, trunk, leaf, pine=True, name="MistPine")
        elif shape == "beach":
            box("Sand", (0, -2.6, 0.08), (15, 5.6, 0.16), main)
            box("Sea", (0, 3.4, 0.10), (15, 5.4, 0.16),
                mat("V24SunsetSea", (0.35, 0.55, 0.78), roughness=0.14))
            ball("Sun", (0, 6.4, 3.3), 1.35, accent, seg=24, rings=17)
            for x in (-5.2, 5.4):
                _palm(x, -2.2, 1.2, trunk, leaf, name="BeachPalm")
            cone("Umbrella", (-2.4, -2.8, 2.15), 1.65, 0.75, accent, seg=24)
            cyl("UmbrellaPole", (-2.4, -2.8, 1.05), 0.07, 2.1, white, seg=10)
            box("Towel", (1.8, -3.1, 0.24), (2.5, 1.35, 0.08), gold, bevel=0.03)
        elif shape == "autumn":
            for i, (x, y, s) in enumerate(((-5.2, 1.8, 1.25), (-2.7, 2.8, 1.45),
                                           (0.2, 2.0, 1.3), (3.0, 2.9, 1.5),
                                           (5.4, 1.6, 1.2), (-3.8, -2.4, 1.0),
                                           (4.0, -2.5, 1.05))):
                cyl("Trunk", (x, y, 1.25 * s), 0.20 * s, 2.5 * s, trunk, seg=14)
                ball("Canopy", (x, y, 3.15 * s), (1.25 * s, 1.25 * s, 1.05 * s),
                     main if i % 2 else accent, seg=22, rings=16)
            box("Path", (0, -2.8, 0.06), (1.8, 6.8, 0.10),
                mat("V24LeafPath", (0.82, 0.66, 0.44), roughness=1.0))
            for i in range(10):
                ball("FallenLeaf", (-4.5 + i * 0.95, -4.1 + (i % 3) * 0.8, 0.22),
                     (0.34, 0.26, 0.10), accent if i % 2 else gold, seg=12, rings=8)
        else:  # starry
            box("Desert", (0, 0, 0.04), (16, 10.5, 0.10), accent)
            for x, y, h, r in ((-4.8, 2.8, 3.4, 4.4), (0.4, 3.8, 4.4, 5.2), (5.2, 2.5, 3.2, 4.0)):
                cone("Dune", (x, y, h / 2), r, h,
                     mat("V24Dune", (0.88, 0.72, 0.50), roughness=1.0), seg=28)
            ball("Moon", (4.6, 6.2, 6.4), 0.95, white, seg=24, rings=17)
            for i in range(18):
                ball("Star", (-7.2 + (i * 0.83) % 14.4, 5.6 + (i % 3) * 0.7,
                              5.2 + (i * 0.37) % 2.6), 0.13, gold, seg=10, rings=7)
            for x in (-3.6, 3.4):
                cyl("Cactus", (x, -2.7, 1.05), 0.34, 2.1, leaf, seg=16)
                ball("CactusTop", (x, -2.7, 2.18), 0.36, leaf, seg=16, rings=11)
            box("Tent", (0, -2.9, 0.85), (2.6, 2.0, 1.55), main, bevel=0.10)
            prism("TentRoof", (0, -2.9, 1.95), 3.0, 2.3, 0.85, accent)


def _make_v24_builder(shape, c1, c2, seed):
    return lambda: _v24_build(shape, c1, c2, seed)


# ------------------------------------------------------------------- specs
# kind: (Arabic name, category, icon, builder, camera, target, lens,
#        key light (kind,pos,energy,color,size), fill energy,
#        world (color, strength))
_SCENE_ROWS = [
    ("LIVING_ROOM", "غرفة معيشة", "مشاهد", "HOME", _build_living_room,
     (5.6, -6.4, 3.9), (-0.2, 0.9, 0.9), 40,
     ("AREA", (3.5, -3.0, 4.5), 650, (1, 0.94, 0.85), 4), 220,
     ((0.55, 0.65, 0.80), 0.55)),
    ("OFFICE", "مكتب عمل", "مشاهد", "CAMERA_DATA", _build_office,
     (5.4, -6.2, 3.8), (-0.3, 0.9, 1.0), 40,
     ("AREA", (3.2, -3.0, 4.6), 650, (1, 0.96, 0.90), 4), 240,
     ((0.58, 0.66, 0.80), 0.55)),
    ("KITCHEN", "مطبخ", "مشاهد", "MATERIAL", _build_kitchen,
     (5.8, -6.6, 4.1), (-0.3, 0.9, 1.0), 40,
     ("AREA", (3.4, -3.2, 4.8), 700, (1, 0.95, 0.88), 4), 260,
     ((0.60, 0.68, 0.82), 0.55)),
    ("CITY", "مدينة صغيرة", "مشاهد", "WORLD", _build_city,
     (10.5, -12.5, 8.5), (0.3, 0.4, 1.6), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.95, 0.86), 3), 300,
     ((0.45, 0.65, 0.92), 0.85)),
    ("CASTLE", "قلعة", "مشاهد", "MESH_CONE", _build_castle,
     (9.0, -11.0, 6.4), (0, 0.4, 2.2), 40,
     ("SUN", (7, -5, 11), 3.4, (1, 0.94, 0.84), 3), 280,
     ((0.48, 0.66, 0.92), 0.85)),
    ("HOUSE", "بيت ريفي", "مشاهد", "HOME", _build_house,
     (8.2, -10.0, 5.4), (0, -0.2, 1.4), 40,
     ("SUN", (7, -5, 10), 3.5, (1, 0.95, 0.85), 3), 280,
     ((0.50, 0.68, 0.94), 0.9)),
    ("CHARACTER", "شخصية بسيطة", "موديلات", "ARMATURE_DATA",
     _build_character,
     (3.4, -5.6, 2.7), (0, 0, 1.75), 45,
     ("AREA", (3.2, -3.2, 4.6), 600, (1, 0.95, 0.88), 3.5), 220,
     ((0.10, 0.11, 0.14), 0.7)),
    ("CAR", "سيارة", "موديلات", "AUTO", _build_car,
     (6.4, -6.8, 3.2), (0, 0, 0.85), 42,
     ("AREA", (4.5, -4.0, 5.5), 800, (1, 0.96, 0.90), 5), 300,
     ((0.42, 0.58, 0.85), 0.8)),
    ("ROBOT", "روبوت", "موديلات", "MODIFIER", _build_robot,
     (4.2, -6.4, 3.4), (0, 0, 2.4), 44,
     ("AREA", (3.6, -3.6, 5.2), 650, (0.95, 0.97, 1.0), 4), 240,
     ((0.08, 0.10, 0.14), 0.75)),
    ("AIRPLANE", "طائرة", "موديلات", "RENDER_STILL", _build_airplane,
     (8.6, -9.6, 4.6), (0, 0, 1.7), 40,
     ("SUN", (8, -6, 11), 3.5, (1, 0.96, 0.90), 3), 320,
     ((0.46, 0.66, 0.94), 0.9)),
    ("BOTTLE", "زجاجة عطر", "موديلات", "MESH_CYLINDER", _build_bottle,
     (3.6, -5.4, 2.9), (0, 0, 1.8), 46,
     ("AREA", (3.4, -3.4, 4.8), 700, (1, 0.93, 0.82), 3.5), 260,
     ((0.05, 0.05, 0.07), 0.65)),
    ("HEADPHONES", "سماعات", "موديلات", "MESH_UVSPHERE",
     _build_headphones,
     (3.8, -5.6, 2.8), (0, 0, 1.65), 45,
     ("AREA", (3.4, -3.4, 4.8), 650, (1, 0.95, 0.88), 3.5), 240,
     ((0.07, 0.08, 0.11), 0.7)),
    ("LOGO", "شعار ثلاثي", "موديلات", "FONT_DATA", _build_logo,
     (0.6, -8.2, 2.6), (0, 0.4, 1.9), 44,
     ("AREA", (3.2, -4.2, 4.6), 700, (1, 0.93, 0.82), 4), 280,
     ((0.04, 0.04, 0.06), 0.65)),
    ("LAKE_FOREST", "بحيرة وغابة", "طبيعة", "WORLD", _build_lake_forest,
     (9.5, -12.0, 7.2), (0.2, 0.6, 1.2), 38,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.85), 3), 320,
     ((0.46, 0.66, 0.94), 0.9)),
    ("MOUNTAINS", "جبال وبحيرة", "طبيعة", "MESH_CONE", _build_mountains,
     (10.5, -13.5, 7.6), (0, 0.6, 2.0), 38,
     ("SUN", (8, -6, 13), 3.7, (1, 0.95, 0.86), 3), 340,
     ((0.48, 0.67, 0.94), 0.9)),
    ("GARDEN", "حديقة وشجرة", "طبيعة", "MESH_UVSPHERE", _build_garden,
     (8.4, -10.4, 5.8), (-0.2, 0.2, 1.5), 40,
     ("SUN", (7, -5, 11), 3.6, (1, 0.96, 0.87), 3), 300,
     ((0.50, 0.68, 0.94), 0.9)),
    # --- v14 rooms ---
    ("BEDROOM", "غرفة نوم", "غرف", "HOME", _build_bedroom,
     (5.8, -6.6, 4.0), (-0.3, 0.8, 1.0), 40,
     ("AREA", (3.5, -3.0, 4.6), 650, (1, 0.94, 0.85), 4), 230,
     ((0.55, 0.65, 0.82), 0.55)),
    ("BATHROOM", "حمام عصري", "غرف", "MATERIAL", _build_bathroom,
     (5.8, -6.6, 4.1), (-0.2, 0.7, 1.0), 40,
     ("AREA", (3.4, -3.2, 4.8), 720, (0.96, 0.98, 1.0), 4), 270,
     ((0.62, 0.72, 0.86), 0.6)),
    ("KIDS_ROOM", "غرفة أطفال", "غرف", "MESH_UVSPHERE", _build_kids_room,
     (5.8, -6.6, 4.0), (0, 0.5, 0.9), 40,
     ("AREA", (3.5, -3.0, 4.6), 680, (1, 0.96, 0.90), 4), 250,
     ((0.60, 0.70, 0.88), 0.6)),
    ("GAMING_ROOM", "غرفة ألعاب", "غرف", "CAMERA_DATA", _build_gaming_room,
     (5.6, -6.4, 3.9), (-0.2, 0.8, 1.2), 40,
     ("AREA", (3.2, -3.2, 4.6), 520, (0.75, 0.88, 1.0), 4), 200,
     ((0.05, 0.06, 0.12), 0.7)),
    ("STUDIO_ROOM", "استوديو تصوير", "غرف", "CAMERA_DATA",
     _build_studio_room,
     (5.8, -7.0, 4.0), (0.3, 0.6, 1.3), 40,
     ("AREA", (3.6, -3.4, 5.0), 760, (1, 0.97, 0.92), 4), 300,
     ((0.58, 0.64, 0.76), 0.55)),
    ("CAFE", "مقهى صغير", "غرف", "HOME", _build_cafe,
     (6.0, -6.8, 4.2), (-0.2, 0.7, 1.0), 40,
     ("AREA", (3.5, -3.2, 4.8), 700, (1, 0.94, 0.84), 4), 260,
     ((0.58, 0.66, 0.82), 0.55)),
    # --- v14 games ---
    ("GAME_LEVEL", "مرحلة لعبة منصات", "ألعاب", "MESH_CUBE",
     _build_game_level,
     (9.2, -11.5, 7.0), (0.2, 0.3, 1.9), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 320,
     ((0.48, 0.68, 0.95), 0.9)),
    ("RACING_TRACK", "حلبة سباق", "ألعاب", "AUTO", _build_racing_track,
     (10.5, -12.5, 8.6), (0, 0, 0.7), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 320,
     ((0.48, 0.68, 0.95), 0.9)),
    ("SPACE_SHIP", "سفينة فضاء", "ألعاب", "RENDER_STILL", _build_space_ship,
     (5.2, -7.2, 4.2), (0.3, 0.2, 2.4), 42,
     ("AREA", (4.0, -4.0, 5.6), 700, (0.92, 0.96, 1.0), 4), 260,
     ((0.03, 0.04, 0.09), 0.8)),
    ("TREASURE_CHEST", "صندوق كنز", "ألعاب", "MATERIAL",
     _build_treasure_chest,
     (5.4, -6.8, 3.8), (0, 0, 1.2), 42,
     ("SUN", (7, -5, 11), 3.5, (1, 0.94, 0.82), 3), 300,
     ((0.50, 0.68, 0.94), 0.9)),
    ("DUNGEON", "زنزانة لعبة", "ألعاب", "MESH_CONE", _build_dungeon,
     (6.4, -7.6, 4.6), (0, 0.5, 1.5), 40,
     ("AREA", (3.6, -3.6, 5.2), 560, (1, 0.82, 0.62), 4), 210,
     ((0.06, 0.06, 0.10), 0.75)),
    ("SOCCER_FIELD", "ملعب كرة قدم", "ألعاب", "WORLD", _build_soccer_field,
     (10.8, -13.0, 8.8), (0, 0.3, 0.6), 38,
     ("SUN", (8, -6, 13), 3.7, (1, 0.97, 0.90), 3), 340,
     ((0.48, 0.68, 0.95), 0.9)),
    # --- v14 products ---
    ("SMARTPHONE", "هاتف ذكي", "منتجات", "MESH_CUBE", _build_smartphone,
     (3.8, -5.8, 3.0), (0, 0, 1.9), 45,
     ("AREA", (3.4, -3.4, 4.8), 700, (1, 0.96, 0.90), 3.5), 260,
     ((0.07, 0.08, 0.12), 0.7)),
    ("LAPTOP", "لابتوب", "منتجات", "CAMERA_DATA", _build_laptop,
     (4.6, -6.2, 3.6), (0, 0, 1.2), 43,
     ("AREA", (3.8, -3.8, 5.2), 720, (1, 0.96, 0.90), 4), 270,
     ((0.08, 0.09, 0.13), 0.7)),
    ("SNEAKER", "حذاء رياضي", "منتجات", "MESH_UVSPHERE", _build_sneaker,
     (4.4, -6.0, 3.1), (0, 0, 1.1), 44,
     ("AREA", (3.6, -3.6, 5.0), 720, (1, 0.95, 0.88), 4), 270,
     ((0.07, 0.08, 0.12), 0.7)),
    ("WATCH", "ساعة ذكية", "منتجات", "MESH_CYLINDER", _build_watch,
     (3.9, -5.9, 3.2), (0, 0, 2.0), 45,
     ("AREA", (3.4, -3.4, 4.9), 700, (1, 0.95, 0.88), 3.5), 260,
     ((0.07, 0.08, 0.12), 0.7)),
    ("CHAIR", "كرسي عصري", "منتجات", "HOME", _build_chair,
     (4.4, -6.0, 3.3), (0.3, 0, 1.3), 44,
     ("AREA", (3.6, -3.6, 5.0), 700, (1, 0.95, 0.88), 4), 260,
     ((0.10, 0.11, 0.15), 0.7)),
    ("DESK_LAMP", "مصباح مكتبي", "منتجات", "LIGHT_SUN", _build_desk_lamp,
     (4.4, -6.0, 3.4), (0.1, 0, 1.5), 44,
     ("AREA", (3.6, -3.6, 5.0), 620, (1, 0.93, 0.82), 4), 240,
     ((0.06, 0.06, 0.09), 0.7)),
    ("BACKPACK", "حقيبة ظهر", "منتجات", "MESH_CUBE", _build_backpack,
     (4.1, -6.0, 3.3), (0.1, 0, 1.8), 44,
     ("AREA", (3.5, -3.5, 5.0), 700, (1, 0.96, 0.90), 4), 260,
     ((0.08, 0.09, 0.13), 0.7)),
    ("COFFEE_CUP", "كوب قهوة", "منتجات", "MESH_CYLINDER", _build_coffee_cup,
     (4.0, -5.9, 3.2), (0, 0, 1.6), 45,
     ("AREA", (3.4, -3.4, 4.9), 700, (1, 0.94, 0.85), 3.5), 260,
     ((0.08, 0.08, 0.11), 0.7)),
    # --- v14 logos ---
    ("LOGO_CROWN", "شعار تاج", "شعارات", "FONT_DATA", _build_logo_crown,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.93, 0.82), 4), 280,
     ((0.04, 0.04, 0.06), 0.65)),
    ("LOGO_LEAF", "شعار ورقة", "شعارات", "FONT_DATA", _build_logo_leaf,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.94, 1.0, 0.94), 4), 280,
     ((0.04, 0.06, 0.05), 0.65)),
    ("LOGO_ROCKET", "شعار صاروخ", "شعارات", "FONT_DATA", _build_logo_rocket,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.92, 0.96, 1.0), 4), 280,
     ((0.03, 0.04, 0.08), 0.7)),
    ("LOGO_PLAY", "شعار تشغيل", "شعارات", "FONT_DATA", _build_logo_play,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.94, 0.90), 4), 280,
     ((0.05, 0.04, 0.06), 0.65)),
    ("LOGO_HEART", "شعار قلب", "شعارات", "FONT_DATA", _build_logo_heart,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.92, 0.94), 4), 280,
     ((0.06, 0.04, 0.06), 0.65)),
    ("LOGO_DIAMOND", "شعار ألماسة", "شعارات", "FONT_DATA",
     _build_logo_diamond,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.92, 0.97, 1.0), 4), 280,
     ((0.03, 0.05, 0.08), 0.7)),
    # --- v14 nature ---
    ("DESERT", "صحراء وواحة", "طبيعة", "WORLD", _build_desert,
     (9.8, -12.5, 7.4), (0, 0.2, 1.3), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.92, 0.76), 3), 330,
     ((0.52, 0.70, 0.95), 0.9)),
    ("SNOW_FOREST", "غابة ثلجية", "طبيعة", "MESH_CONE", _build_snow_forest,
     (9.8, -12.5, 7.4), (0, 0.4, 1.5), 38,
     ("SUN", (8, -6, 12), 3.4, (0.96, 0.98, 1.0), 3), 330,
     ((0.62, 0.76, 0.96), 0.9)),
    ("BEACH", "شاطئ", "طبيعة", "WORLD", _build_beach,
     (9.8, -12.5, 7.4), (0, 0, 1.1), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.96, 0.86), 3), 340,
     ((0.48, 0.70, 0.96), 0.92)),
    ("WATERFALL", "شلال", "طبيعة", "MESH_UVSPHERE", _build_waterfall,
     (9.6, -12.5, 7.2), (0, 0.6, 2.0), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.68, 0.95), 0.9)),
    ("VOLCANO", "بركان", "طبيعة", "MESH_CONE", _build_volcano,
     (10.2, -13.0, 7.8), (0, 0.6, 2.4), 38,
     ("SUN", (8, -6, 12), 3.2, (1, 0.82, 0.66), 3), 300,
     ((0.30, 0.28, 0.36), 0.8)),
    ("AUTUMN_PARK", "حديقة خريف", "طبيعة", "MESH_UVSPHERE",
     _build_autumn_park,
     (9.4, -12.0, 7.0), (0, 0.2, 1.3), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.90, 0.74), 3), 320,
     ((0.52, 0.68, 0.94), 0.9)),
    # --- v14 models ---
    ("TRAIN", "قطار", "موديلات", "AUTO", _build_train,
     (10.5, -12.0, 7.2), (0.2, 0, 1.2), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.68, 0.95), 0.9)),
    ("BOAT", "قارب شراعي", "موديلات", "WORLD", _build_boat,
     (8.8, -11.0, 6.4), (0, 0, 2.0), 40,
     ("SUN", (8, -6, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.70, 0.96), 0.92)),
    ("WINDMILL", "طاحونة هواء", "موديلات", "HOME", _build_windmill,
     (8.8, -11.0, 6.6), (0, 0, 2.4), 40,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 320,
     ((0.50, 0.70, 0.96), 0.92)),
    ("LIGHTHOUSE", "منارة", "موديلات", "LIGHT_SUN", _build_lighthouse,
     (9.6, -12.5, 7.6), (0.3, 0.4, 3.2), 38,
     ("SUN", (8, -6, 13), 3.4, (1, 0.92, 0.80), 3), 320,
     ((0.42, 0.60, 0.88), 0.88)),
    ("BRIDGE", "جسر", "موديلات", "WORLD", _build_bridge,
     (10.5, -12.5, 8.2), (0, 0, 1.2), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.68, 0.95), 0.9)),
    ("CAMP_TENT", "مخيم ليلي", "موديلات", "MESH_CONE", _build_camp_tent,
     (9.2, -11.5, 6.8), (0, 0.2, 1.4), 38,
     ("AREA", (5.0, -5.0, 7.0), 650, (1, 0.82, 0.62), 5), 260,
     ((0.04, 0.06, 0.14), 0.85)),
    # --- v18 new scenes & models ---
    ("HOME_LIBRARY", "مكتبة منزلية", "غرف", "HOME", _build_home_library,
     (5.8, -6.8, 4.1), (0, 0.7, 1.15), 40,
     ("AREA", (3.5, -3.2, 4.8), 680, (1, 0.93, 0.82), 4), 240,
     ((0.52, 0.58, 0.72), 0.55)),
    ("ROOFTOP_GARDEN", "حديقة سطح", "مشاهد", "WORLD",
     _build_rooftop_garden,
     (8.6, -10.2, 6.4), (0, 0.4, 1.1), 39,
     ("SUN", (7, -5, 10), 3.4, (1, 0.88, 0.72), 3), 300,
     ((0.46, 0.60, 0.88), 0.85)),
    ("ARAB_MARKET", "سوق عربي", "مشاهد", "HOME", _build_arab_market,
     (8.2, -10.0, 5.6), (0, 0.5, 1.35), 40,
     ("SUN", (7, -5, 11), 3.6, (1, 0.94, 0.82), 3), 320,
     ((0.50, 0.66, 0.92), 0.9)),
    ("SPORTS_CAR", "سيارة رياضية", "موديلات", "AUTO", _build_sports_car,
     (6.2, -6.6, 3.1), (0, 0, 0.85), 42,
     ("AREA", (4.5, -4.0, 5.5), 820, (1, 0.96, 0.90), 5), 300,
     ((0.07, 0.08, 0.12), 0.7)),
    ("MOTORCYCLE", "دراجة نارية", "موديلات", "AUTO", _build_motorcycle,
     (5.6, -6.2, 3.2), (0, 0, 1.05), 43,
     ("AREA", (4.0, -3.6, 5.2), 740, (1, 0.95, 0.88), 4.5), 270,
     ((0.42, 0.58, 0.85), 0.8)),
    ("CAMERA_MODEL", "كاميرا احترافية", "منتجات", "CAMERA_DATA",
     _build_camera_model,
     (4.4, -6.2, 3.4), (0, 0, 1.45), 44,
     ("AREA", (3.6, -3.6, 5.0), 720, (1, 0.96, 0.90), 4), 270,
     ((0.07, 0.08, 0.12), 0.7)),
    ("SUITCASE", "حقيبة سفر", "منتجات", "MESH_CUBE", _build_suitcase,
     (4.2, -6.0, 3.4), (0.2, 0, 1.55), 44,
     ("AREA", (3.5, -3.5, 5.0), 700, (1, 0.96, 0.90), 4), 260,
     ((0.55, 0.64, 0.80), 0.65)),
    ("PALM_OASIS", "واحة نخيل", "طبيعة", "WORLD", _build_palm_oasis,
     (10.0, -12.5, 7.4), (0, 0.3, 1.5), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.93, 0.78), 3), 330,
     ((0.50, 0.69, 0.95), 0.92)),
    # --- v18 new scenes & models ---
    ("PYRAMIDS_GIZA", "أهرامات الجيزة", "مشاهد", "MESH_CONE",
     _build_pyramids_giza,
     (10.5, -12.5, 7.4), (0, 0.2, 1.8), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.93, 0.78), 3), 330,
     ((0.50, 0.69, 0.95), 0.92)),
    ("MOSQUE", "مسجد بقباب ومآذن", "مشاهد", "HOME", _build_mosque,
     (9.6, -11.5, 6.8), (0, 0.2, 2.6), 39,
     ("SUN", (8, -6, 12), 3.6, (1, 0.95, 0.84), 3), 320,
     ((0.50, 0.68, 0.94), 0.9)),
    ("TREEHOUSE", "بيت شجرة", "مشاهد", "HOME", _build_treehouse,
     (9.2, -11.0, 6.6), (0, 0.2, 2.7), 39,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.86), 3), 320,
     ((0.50, 0.69, 0.95), 0.92)),
    ("HOT_AIR_BALLOON", "منطاد هوائي", "موديلات", "MESH_UVSPHERE",
     _build_hot_air_balloon,
     (8.4, -10.5, 6.2), (0, 0, 3.1), 40,
     ("SUN", (8, -6, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.69, 0.96), 0.92)),
    ("HELICOPTER", "مروحية", "موديلات", "RENDER_STILL", _build_helicopter,
     (8.8, -10.5, 5.8), (-0.5, 0, 1.9), 40,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 320,
     ((0.48, 0.68, 0.95), 0.9)),
    ("SUBMARINE", "غواصة صفراء", "موديلات", "WORLD", _build_submarine,
     (9.6, -11.5, 6.4), (0, 0, 2.6), 39,
     ("AREA", (5.0, -5.0, 8.0), 760, (0.75, 0.92, 1.0), 5), 320,
     ((0.06, 0.30, 0.52), 0.85)),
    ("BICYCLE", "دراجة هوائية", "موديلات", "AUTO", _build_bicycle,
     (6.4, -7.4, 4.0), (0, 0, 1.35), 42,
     ("SUN", (7, -5, 11), 3.6, (1, 0.96, 0.88), 3), 300,
     ((0.50, 0.69, 0.95), 0.9)),
    ("GUITAR", "جيتار خشبي", "منتجات", "MATERIAL", _build_guitar,
     (4.8, -6.8, 4.2), (0, 0, 2.7), 43,
     ("AREA", (3.8, -3.8, 5.6), 740, (1, 0.95, 0.86), 4), 280,
     ((0.07, 0.07, 0.10), 0.7)),
    ("PIANO", "بيانو كبير", "منتجات", "MATERIAL", _build_piano,
     (7.2, -8.6, 5.2), (0, 0.2, 1.6), 41,
     ("AREA", (4.5, -4.5, 6.5), 820, (1, 0.96, 0.90), 5), 300,
     ((0.08, 0.08, 0.12), 0.7)),
    ("DINOSAUR", "ديناصور", "موديلات", "MESH_CONE", _build_dinosaur,
     (10.0, -12.0, 7.0), (-0.3, 0, 2.2), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.95, 0.84), 3), 320,
     ((0.48, 0.68, 0.94), 0.9)),
    ("CAT", "قطة لطيفة", "موديلات", "MESH_UVSPHERE", _build_cat,
     (4.6, -6.4, 3.8), (0, -0.2, 1.6), 44,
     ("AREA", (3.6, -3.6, 5.2), 720, (1, 0.96, 0.90), 4), 270,
     ((0.10, 0.10, 0.14), 0.7)),
    ("AQUARIUM", "حوض سمك", "منتجات", "WORLD", _build_aquarium,
     (6.8, -8.2, 4.8), (0, 0, 2.4), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (0.88, 0.96, 1.0), 4.5), 300,
     ((0.07, 0.10, 0.16), 0.75)),
    # --- v19 new scenes & models ---
    ("EGYPTIAN_TEMPLE", "معبد مصري", "مشاهد", "HOME",
     _build_egyptian_temple,
     (10.2, -12.2, 7.4), (0, 0.2, 2.4), 39,
     ("SUN", (8, -6, 12), 3.8, (1, 0.93, 0.78), 3), 330,
     ((0.50, 0.69, 0.95), 0.92)),
    ("NILE_FELUCCA", "فلوكة النيل", "موديلات", "WORLD",
     _build_nile_felucca,
     (9.4, -11.5, 6.6), (0, 0.4, 2.4), 40,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.85), 3), 320,
     ((0.48, 0.69, 0.96), 0.92)),
    ("BAKERY", "مخبز وحلويات", "غرف", "HOME", _build_bakery,
     (6.0, -7.0, 4.3), (0, 0.5, 1.5), 40,
     ("AREA", (3.5, -3.2, 4.8), 700, (1, 0.94, 0.84), 4), 260,
     ((0.58, 0.66, 0.82), 0.55)),
    ("WORKSHOP", "ورشة نجارة", "غرف", "MODIFIER", _build_workshop,
     (6.0, -7.0, 4.3), (0, 0.5, 1.4), 40,
     ("AREA", (3.5, -3.2, 4.8), 680, (1, 0.94, 0.84), 4), 250,
     ((0.55, 0.63, 0.78), 0.55)),
    ("CLASSROOM", "فصل دراسي", "غرف", "HOME", _build_classroom,
     (7.0, -8.2, 5.0), (0, 0.4, 1.5), 40,
     ("AREA", (4.0, -3.6, 5.2), 720, (0.97, 0.98, 1.0), 4.5), 270,
     ((0.60, 0.70, 0.86), 0.58)),
    ("FARM", "مزرعة وحظيرة", "طبيعة", "HOME", _build_farm,
     (10.5, -12.5, 7.6), (0, 0.2, 1.7), 38,
     ("SUN", (8, -6, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.69, 0.96), 0.92)),
    ("SPACE_STATION", "محطة فضاء", "ألعاب", "RENDER_STILL",
     _build_space_station,
     (9.8, -11.8, 7.0), (0, 0, 3.1), 39,
     ("AREA", (5.0, -5.0, 8.0), 780, (0.88, 0.94, 1.0), 5), 300,
     ((0.03, 0.04, 0.10), 0.8)),
    ("PIRATE_SHIP", "سفينة قراصنة", "ألعاب", "WORLD", _build_pirate_ship,
     (10.0, -12.0, 7.2), (0, 0, 2.8), 39,
     ("SUN", (8, -6, 12), 3.6, (1, 0.95, 0.86), 3), 320,
     ((0.46, 0.67, 0.94), 0.9)),
    ("DRAGON", "تنين", "موديلات", "MESH_CONE", _build_dragon,
     (9.6, -11.5, 6.8), (0.2, 0, 2.3), 40,
     ("SUN", (8, -6, 12), 3.5, (1, 0.94, 0.84), 3), 310,
     ((0.44, 0.62, 0.88), 0.88)),
    ("ELEPHANT", "فيل", "موديلات", "MESH_UVSPHERE", _build_elephant,
     (9.2, -11.0, 6.4), (0.2, 0, 2.2), 40,
     ("SUN", (8, -6, 12), 3.8, (1, 0.93, 0.78), 3), 330,
     ((0.52, 0.70, 0.95), 0.92)),
    ("DOG", "كلب لطيف", "موديلات", "MESH_UVSPHERE", _build_dog,
     (5.2, -6.8, 4.2), (0.1, 0, 1.7), 43,
     ("AREA", (3.8, -3.8, 5.4), 740, (1, 0.96, 0.90), 4), 280,
     ((0.09, 0.10, 0.14), 0.7)),
    ("PENGUIN", "بطريق وشفق قطبي", "طبيعة", "WORLD", _build_penguin,
     (7.6, -9.4, 5.8), (0.4, 0, 2.1), 41,
     ("AREA", (4.5, -4.5, 6.5), 720, (0.85, 0.93, 1.0), 4.5), 300,
     ((0.06, 0.10, 0.24), 0.85)),
    ("FOOD_TRUCK", "عربة طعام", "منتجات", "AUTO", _build_food_truck,
     (9.0, -10.8, 6.2), (0.2, 0, 2.0), 40,
     ("SUN", (8, -6, 12), 3.6, (1, 0.96, 0.88), 3), 320,
     ((0.48, 0.68, 0.95), 0.9)),
    ("GREENHOUSE", "صوبة زجاجية", "طبيعة", "HOME", _build_greenhouse,
     (9.6, -11.5, 7.0), (0, 0.3, 2.2), 39,
     ("SUN", (8, -6, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.69, 0.96), 0.92)),
    ("TELESCOPE", "تلسكوب ونجوم", "منتجات", "CAMERA_DATA",
     _build_telescope,
     (6.4, -8.0, 5.2), (0, 0.3, 2.6), 42,
     ("AREA", (4.0, -4.0, 6.0), 700, (0.90, 0.95, 1.0), 4.5), 280,
     ((0.04, 0.05, 0.13), 0.8)),
    ("DRUM_SET", "طقم طبول", "منتجات", "MATERIAL", _build_drum_set,
     (6.8, -8.4, 5.4), (0, 0.2, 2.1), 41,
     ("AREA", (4.2, -4.2, 6.2), 780, (1, 0.96, 0.90), 4.5), 300,
     ((0.07, 0.07, 0.11), 0.7)),
]

# --- v20 new scenes & models (36) ---
_SCENE_ROWS.extend([
    ("CAIRO_TOWER", "برج القاهرة", "مشاهد", "HOME", _build_cairo_tower,
     (10.5, -13.0, 8.6), (0, 0, 4.6), 39,
     ("SUN", (8, -6, 13), 3.8, (1, 0.94, 0.82), 3), 330,
     ((0.50, 0.69, 0.95), 0.92)),
    ("ALEXANDRIA_LIBRARY", "مكتبة الإسكندرية", "مشاهد", "HOME",
     _build_alexandria_library,
     (10.2, -12.4, 7.6), (0, 0.2, 2.2), 39,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.86), 3), 320,
     ((0.48, 0.68, 0.95), 0.92)),
    ("CAIRO_CITADEL", "قلعة القاهرة", "مشاهد", "HOME", _build_cairo_citadel,
     (11.0, -13.5, 8.4), (0, 0.4, 3.2), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.93, 0.80), 3), 330,
     ((0.52, 0.70, 0.95), 0.92)),
    ("KHAN_MARKET", "خان الخليلي", "مشاهد", "HOME", _build_khan_market,
     (9.6, -11.8, 7.2), (0, -0.2, 2.2), 39,
     ("SUN", (7, -5, 11), 3.6, (1, 0.92, 0.78), 3), 310,
     ((0.54, 0.70, 0.94), 0.9)),
    ("NILE_BRIDGE", "كوبري قصر النيل", "مشاهد", "WORLD", _build_nile_bridge,
     (11.5, -13.0, 7.8), (0, 0, 1.9), 38,
     ("SUN", (8, -6, 12), 3.7, (1, 0.94, 0.84), 3), 320,
     ((0.48, 0.68, 0.95), 0.92)),
    ("OPERA_HOUSE", "دار الأوبرا", "مشاهد", "HOME", _build_opera_house,
     (10.0, -12.2, 7.4), (0, 0, 2.4), 39,
     ("AREA", (4.5, -4.5, 6.5), 800, (1, 0.94, 0.86), 5), 300,
     ((0.16, 0.20, 0.34), 0.8)),
    ("DINING_ROOM", "غرفة طعام", "غرف", "HOME", _build_dining_room,
     (6.0, -7.0, 4.3), (0, 0.3, 1.4), 40,
     ("AREA", (3.5, -3.2, 4.8), 700, (1, 0.94, 0.85), 4), 260,
     ((0.58, 0.66, 0.84), 0.58)),
    ("MUSIC_ROOM", "غرفة موسيقى", "غرف", "MATERIAL", _build_music_room,
     (6.0, -7.0, 4.3), (0, 0.4, 1.5), 40,
     ("AREA", (3.5, -3.2, 4.8), 680, (0.92, 0.90, 1.0), 4), 250,
     ((0.30, 0.28, 0.44), 0.7)),
    ("ART_STUDIO", "مرسم فنان", "غرف", "MATERIAL", _build_art_studio,
     (6.0, -7.0, 4.3), (0, 0.4, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.0), 740, (1, 0.97, 0.92), 4), 280,
     ((0.62, 0.70, 0.86), 0.6)),
    ("GYM_ROOM", "صالة رياضية", "غرف", "MESH_CUBE", _build_gym_room,
     (6.2, -7.2, 4.5), (0, 0.4, 1.4), 40,
     ("AREA", (3.6, -3.4, 5.0), 760, (0.94, 0.97, 1.0), 4), 280,
     ((0.55, 0.65, 0.82), 0.6)),
    ("MAZE_LEVEL", "متاهة لعبة", "ألعاب", "MESH_CUBE", _build_maze_level,
     (10.5, -12.5, 9.5), (0, 0, 1.0), 38,
     ("SUN", (8, -6, 13), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.68, 0.95), 0.92)),
    ("TOWER_DEFENSE", "دفاع الأبراج", "ألعاب", "MESH_CONE",
     _build_tower_defense,
     (11.0, -13.0, 8.6), (0.4, 0, 1.8), 38,
     ("SUN", (8, -6, 12), 3.6, (1, 0.95, 0.86), 3), 320,
     ((0.48, 0.68, 0.95), 0.9)),
    ("KART_RACE", "سباق كارت", "ألعاب", "AUTO", _build_kart_race,
     (11.5, -13.5, 9.2), (0, 0, 1.2), 38,
     ("SUN", (8, -6, 13), 3.7, (1, 0.96, 0.88), 3), 340,
     ((0.48, 0.69, 0.96), 0.92)),
    ("ISLAND_GAME", "جزيرة مغامرات", "ألعاب", "WORLD", _build_island_game,
     (11.0, -13.0, 8.4), (0, 0, 1.8), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.95, 0.85), 3), 330,
     ((0.46, 0.68, 0.96), 0.92)),
    ("ESPRESSO_MACHINE", "ماكينة قهوة", "منتجات", "MATERIAL",
     _build_espresso_machine,
     (4.8, -6.6, 3.9), (0, -0.2, 2.0), 43,
     ("AREA", (3.8, -3.8, 5.4), 740, (1, 0.94, 0.86), 4), 280,
     ((0.08, 0.08, 0.11), 0.7)),
    ("GAMING_CONSOLE", "جهاز ألعاب", "منتجات", "CAMERA_DATA",
     _build_gaming_console,
     (5.0, -6.8, 4.0), (0.2, 0, 2.0), 43,
     ("AREA", (3.8, -3.8, 5.4), 700, (0.88, 0.94, 1.0), 4), 270,
     ((0.05, 0.06, 0.13), 0.75)),
    ("ELECTRIC_SCOOTER", "سكوتر كهربائي", "منتجات", "AUTO",
     _build_electric_scooter,
     (6.2, -7.6, 4.6), (0, 0, 1.9), 41,
     ("AREA", (4.2, -4.2, 6.0), 760, (1, 0.96, 0.90), 4.5), 290,
     ((0.09, 0.10, 0.14), 0.7)),
    ("OFFICE_CHAIR", "كرسي مكتب", "منتجات", "HOME", _build_office_chair,
     (4.8, -6.6, 4.1), (0, 0, 2.1), 43,
     ("AREA", (3.8, -3.8, 5.4), 730, (1, 0.96, 0.90), 4), 270,
     ((0.09, 0.10, 0.14), 0.7)),
    ("FLOOR_LAMP", "مصباح أرضي", "منتجات", "LIGHT_SUN", _build_floor_lamp,
     (5.4, -7.2, 4.4), (0.4, 0, 2.0), 42,
     ("AREA", (3.8, -3.8, 5.4), 640, (1, 0.92, 0.80), 4), 250,
     ((0.07, 0.07, 0.10), 0.7)),
    ("SOFA", "كنبة عصرية", "منتجات", "HOME", _build_sofa,
     (6.4, -8.0, 4.8), (0, -0.2, 1.7), 41,
     ("AREA", (4.2, -4.2, 6.0), 750, (1, 0.95, 0.88), 4.5), 290,
     ((0.09, 0.10, 0.14), 0.7)),
    ("OWL", "بومة ليلية", "موديلات", "MESH_UVSPHERE", _build_owl,
     (5.6, -7.4, 4.6), (0, 0, 2.3), 42,
     ("AREA", (3.8, -3.8, 5.6), 620, (0.85, 0.92, 1.0), 4), 240,
     ((0.05, 0.07, 0.16), 0.85)),
    ("FOX", "ثعلب", "موديلات", "MESH_UVSPHERE", _build_fox,
     (7.4, -9.0, 5.4), (0, 0, 1.7), 41,
     ("SUN", (7, -5, 11), 3.6, (1, 0.92, 0.78), 3), 310,
     ((0.52, 0.68, 0.94), 0.9)),
    ("TURTLE", "سلحفاة بحرية", "موديلات", "MESH_UVSPHERE", _build_turtle,
     (7.6, -9.4, 5.8), (0, -0.2, 1.3), 41,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.86), 3), 320,
     ((0.48, 0.69, 0.96), 0.92)),
    ("OCTOPUS", "أخطبوط لطيف", "موديلات", "MESH_UVSPHERE", _build_octopus,
     (7.2, -9.2, 5.6), (0, 0, 2.0), 41,
     ("AREA", (4.2, -4.2, 6.2), 720, (0.80, 0.92, 1.0), 4.5), 290,
     ((0.06, 0.20, 0.38), 0.85)),
    ("BUTTERFLY", "فراشة ملونة", "موديلات", "MESH_UVSPHERE",
     _build_butterfly,
     (7.0, -9.0, 5.6), (0, 0, 2.4), 41,
     ("SUN", (7, -5, 11), 3.7, (1, 0.95, 0.86), 3), 320,
     ((0.50, 0.69, 0.95), 0.92)),
    ("ROCKET", "صاروخ فضائي", "موديلات", "RENDER_STILL", _build_rocket,
     (9.4, -11.8, 7.6), (-0.4, 0, 3.8), 40,
     ("AREA", (4.8, -4.8, 7.0), 780, (0.92, 0.96, 1.0), 5), 300,
     ((0.04, 0.05, 0.13), 0.85)),
    ("TRUCK", "شاحنة توصيل", "موديلات", "AUTO", _build_truck,
     (10.5, -11.5, 7.0), (0, 0, 2.0), 39,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.86), 3), 330,
     ((0.48, 0.68, 0.95), 0.92)),
    ("BUS", "أتوبيس مدرسي", "موديلات", "AUTO", _build_bus,
     (10.8, -11.8, 7.2), (0, 0, 2.1), 39,
     ("SUN", (8, -6, 12), 3.7, (1, 0.95, 0.86), 3), 330,
     ((0.48, 0.68, 0.95), 0.92)),
    ("CORAL_REEF", "شعاب مرجانية", "طبيعة", "WORLD", _build_coral_reef,
     (10.2, -12.6, 7.8), (0, 0, 1.8), 39,
     ("AREA", (4.8, -4.8, 7.0), 760, (0.75, 0.92, 1.0), 5), 310,
     ((0.08, 0.38, 0.62), 0.9)),
    ("CANYON", "وادي صخري", "طبيعة", "MESH_CONE", _build_canyon,
     (11.5, -14.0, 9.0), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.90, 0.72), 3), 340,
     ((0.54, 0.70, 0.95), 0.92)),
    ("BAMBOO_FOREST", "غابة خيزران وباندا", "طبيعة", "WORLD",
     _build_bamboo_forest,
     (10.5, -13.0, 8.2), (0.4, 0, 2.8), 39,
     ("SUN", (7, -5, 12), 3.5, (0.92, 1.0, 0.86), 3), 320,
     ((0.46, 0.68, 0.90), 0.9)),
    ("SUNFLOWER_FIELD", "حقل عباد الشمس", "طبيعة", "MESH_UVSPHERE",
     _build_sunflower_field,
     (11.0, -13.5, 8.4), (0, 0.2, 2.2), 38,
     ("SUN", (8, -6, 13), 3.8, (1, 0.94, 0.80), 3), 340,
     ((0.50, 0.70, 0.96), 0.92)),
    ("ICE_CAVE", "كهف جليدي", "طبيعة", "MESH_CONE", _build_ice_cave,
     (10.2, -12.8, 7.8), (0, 0.2, 2.6), 39,
     ("AREA", (4.6, -4.6, 6.8), 720, (0.82, 0.92, 1.0), 5), 300,
     ((0.06, 0.12, 0.28), 0.88)),
    ("LOGO_STAR", "شعار نجمة", "شعارات", "FONT_DATA", _build_logo_star,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.93, 0.80), 4), 280,
     ((0.05, 0.05, 0.07), 0.65)),
    ("LOGO_WAVE", "شعار موجة", "شعارات", "FONT_DATA", _build_logo_wave,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.88, 0.96, 1.0), 4), 280,
     ((0.03, 0.07, 0.11), 0.7)),
    ("LOGO_BOLT", "شعار برق", "شعارات", "FONT_DATA", _build_logo_bolt,
     (0.6, -8.4, 2.8), (0, 0.35, 2.1), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.93, 0.78), 4), 280,
     ((0.06, 0.05, 0.04), 0.65)),
])


# --- v21 new scenes & models (36) ---
_SCENE_ROWS.extend([
    ("ABU_SIMBEL", "أبو سمبل", "مشاهد", "HOME", _build_abu_simbel,
     (11.0, -13.5, 8.2), (0, 0.4, 3.4), 38,
     ("SUN", (8, -6, 12), 3.9, (1, 0.93, 0.78), 3), 330,
     ((0.52, 0.70, 0.95), 0.92)),
    ("QAITBAY_CITADEL", "قلعة قايتباي", "مشاهد", "HOME",
     _build_qaitbay_citadel,
     (11.0, -13.5, 8.6), (0, 0.2, 3.4), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.95, 0.85), 3), 330,
     ((0.48, 0.69, 0.95), 0.92)),
    ("ASWAN_DAM", "سد أسوان", "مشاهد", "WORLD", _build_aswan_dam,
     (12.0, -14.5, 9.0), (0, 0.2, 2.8), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.84), 3), 340,
     ((0.50, 0.69, 0.95), 0.92)),
    ("PETRA_TREASURY", "خزنة البتراء", "مشاهد", "HOME",
     _build_petra_treasury,
     (8.6, -12.5, 7.4), (0, 0.8, 3.6), 40,
     ("SUN", (6, -7, 12), 3.7, (1, 0.90, 0.72), 3), 320,
     ((0.54, 0.70, 0.94), 0.9)),
    ("BURJ_KHALIFA", "برج خليفة", "مشاهد", "HOME", _build_burj_khalifa,
     (13.0, -16.0, 11.5), (0, 0.2, 7.2), 37,
     ("SUN", (9, -7, 14), 3.9, (1, 0.96, 0.88), 3), 350,
     ((0.46, 0.67, 0.94), 0.92)),
    ("HOME_CINEMA", "سينما منزلية", "غرف", "CAMERA_DATA", _build_home_cinema,
     (6.4, -7.6, 4.8), (0, 0.4, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.2), 620, (0.85, 0.90, 1.0), 4), 240,
     ((0.10, 0.10, 0.16), 0.7)),
    ("BARBER_SHOP", "صالون حلاقة", "غرف", "HOME", _build_barber_shop,
     (6.2, -7.4, 4.6), (0, 0.4, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.2), 760, (1, 0.96, 0.90), 4), 290,
     ((0.58, 0.66, 0.84), 0.6)),
    ("FLOWER_SHOP", "محل ورد", "غرف", "HOME", _build_flower_shop,
     (6.4, -7.6, 4.9), (0, 0.2, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 780, (1, 0.95, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("BOOK_CAFE", "مقهى كتب", "غرف", "HOME", _build_book_cafe,
     (6.4, -7.6, 4.8), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.2), 720, (1, 0.93, 0.82), 4), 280,
     ((0.56, 0.62, 0.80), 0.58)),
    ("YOGA_ROOM", "غرفة يوغا", "غرف", "HOME", _build_yoga_room,
     (6.4, -7.6, 4.8), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.97, 0.92), 4.5), 300,
     ((0.64, 0.74, 0.84), 0.62)),
    ("FOOTBALL_STADIUM", "استاد كرة قدم", "ألعاب", "WORLD",
     _build_football_stadium,
     (14.5, -17.0, 12.5), (0, 0, 1.6), 37,
     ("SUN", (9, -7, 14), 3.9, (1, 0.97, 0.90), 3), 360,
     ((0.46, 0.68, 0.95), 0.92)),
    ("CHESS_BOARD", "رقعة شطرنج", "ألعاب", "MESH_CUBE", _build_chess_board,
     (7.2, -8.6, 6.4), (0, 0, 1.5), 40,
     ("AREA", (4.2, -4.2, 6.4), 780, (1, 0.95, 0.87), 4.5), 300,
     ((0.08, 0.08, 0.11), 0.7)),
    ("BOWLING_ALLEY", "صالة بولينج", "ألعاب", "MESH_UVSPHERE",
     _build_bowling_alley,
     (7.6, -11.5, 7.6), (0, 0.6, 1.6), 38,
     ("AREA", (4.4, -4.6, 6.8), 740, (0.88, 0.92, 1.0), 5), 300,
     ((0.10, 0.09, 0.18), 0.72)),
    ("SPACE_BASE", "قاعدة فضائية", "ألعاب", "RENDER_STILL", _build_space_base,
     (11.5, -14.0, 9.2), (0, 0, 2.4), 38,
     ("AREA", (5.2, -5.2, 8.4), 800, (0.88, 0.94, 1.0), 5), 310,
     ((0.03, 0.04, 0.10), 0.85)),
    ("SMART_TV", "تلفزيون ذكي", "منتجات", "CAMERA_DATA", _build_smart_tv,
     (5.6, -7.4, 4.6), (0, -0.2, 2.4), 42,
     ("AREA", (4.0, -4.0, 5.8), 730, (0.92, 0.95, 1.0), 4.5), 280,
     ((0.06, 0.07, 0.12), 0.72)),
    ("GAMING_PC", "كمبيوتر ألعاب", "منتجات", "CAMERA_DATA", _build_gaming_pc,
     (6.6, -8.2, 5.2), (0.2, 0, 2.3), 41,
     ("AREA", (4.2, -4.2, 6.2), 720, (0.85, 0.92, 1.0), 4.5), 290,
     ((0.05, 0.06, 0.13), 0.75)),
    ("CAMERA_DRONE", "درون تصوير", "منتجات", "CAMERA_DATA",
     _build_camera_drone,
     (7.0, -8.6, 5.8), (0, -0.2, 2.6), 41,
     ("AREA", (4.4, -4.4, 6.6), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.10, 0.13, 0.20), 0.75)),
    ("ROBOT_VACUUM", "مكنسة روبوت", "منتجات", "HOME", _build_robot_vacuum,
     (5.8, -7.6, 4.9), (0, 0, 1.5), 42,
     ("AREA", (4.0, -4.0, 5.8), 750, (1, 0.97, 0.93), 4.5), 290,
     ((0.09, 0.10, 0.14), 0.7)),
    ("AIR_FRYER", "مقلاة هوائية", "منتجات", "MATERIAL", _build_air_fryer,
     (5.4, -7.2, 4.6), (0, -0.4, 2.1), 42,
     ("AREA", (4.0, -4.0, 5.8), 750, (1, 0.94, 0.86), 4.5), 290,
     ((0.08, 0.08, 0.11), 0.7)),
    ("REFRIGERATOR", "ثلاجة عصرية", "منتجات", "HOME", _build_refrigerator,
     (6.8, -8.4, 5.4), (0.4, -0.2, 2.8), 41,
     ("AREA", (4.4, -4.4, 6.4), 760, (0.94, 0.97, 1.0), 4.5), 300,
     ((0.09, 0.10, 0.14), 0.7)),
    ("CAMEL", "جمل صحراوي", "موديلات", "MESH_UVSPHERE", _build_camel,
     (10.0, -12.0, 7.4), (0.3, 0, 2.9), 39,
     ("SUN", (8, -6, 12), 3.9, (1, 0.93, 0.78), 3), 330,
     ((0.52, 0.70, 0.95), 0.92)),
    ("HORSE", "حصان عربي", "موديلات", "MESH_UVSPHERE", _build_horse,
     (9.8, -11.8, 7.2), (0.3, 0, 2.8), 39,
     ("SUN", (8, -6, 12), 3.8, (1, 0.95, 0.85), 3), 330,
     ((0.48, 0.68, 0.95), 0.92)),
    ("LION", "أسد", "موديلات", "MESH_UVSPHERE", _build_lion,
     (10.2, -12.2, 7.6), (0.3, 0, 2.7), 39,
     ("SUN", (8, -6, 12), 3.9, (1, 0.92, 0.74), 3), 340,
     ((0.54, 0.70, 0.94), 0.9)),
    ("SHARK", "قرش", "موديلات", "WORLD", _build_shark,
     (10.6, -12.6, 7.8), (0, 0, 3.0), 39,
     ("AREA", (5.0, -5.0, 8.0), 780, (0.75, 0.92, 1.0), 5), 320,
     ((0.07, 0.34, 0.58), 0.9)),
    ("FIRE_TRUCK", "سيارة إطفاء", "موديلات", "AUTO", _build_fire_truck,
     (11.5, -13.5, 8.6), (0.6, 0.4, 3.0), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.95, 0.86), 3), 340,
     ((0.48, 0.68, 0.95), 0.92)),
    ("EXCAVATOR", "حفار", "موديلات", "AUTO", _build_excavator,
     (11.8, -13.8, 8.8), (1.2, 0, 2.8), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.85), 3), 340,
     ((0.50, 0.69, 0.95), 0.92)),
    ("VIOLIN", "كمان", "موديلات", "MATERIAL", _build_violin,
     (6.2, -8.4, 5.6), (0, 0.4, 2.4), 41,
     ("AREA", (4.2, -4.2, 6.4), 780, (1, 0.93, 0.82), 4.5), 300,
     ((0.07, 0.06, 0.09), 0.7)),
    ("SIWA_OASIS", "واحة سيوة", "طبيعة", "WORLD", _build_siwa_oasis,
     (11.5, -14.0, 9.0), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.94, 0.80), 3), 340,
     ((0.50, 0.69, 0.95), 0.92)),
    ("MANGROVE_FOREST", "غابة مانجروف", "طبيعة", "WORLD",
     _build_mangrove_forest,
     (11.8, -14.2, 9.2), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 12), 3.7, (0.94, 1.0, 0.88), 3), 330,
     ((0.46, 0.68, 0.92), 0.9)),
    ("DESERT_DUNES", "كثبان رملية", "طبيعة", "MESH_CONE", _build_desert_dunes,
     (12.0, -14.5, 9.4), (0, 0.2, 2.2), 38,
     ("SUN", (8, -6, 13), 4.0, (1, 0.92, 0.74), 3), 350,
     ((0.54, 0.70, 0.95), 0.92)),
    ("LAVENDER_FIELD", "حقل لافندر", "طبيعة", "MESH_UVSPHERE",
     _build_lavender_field,
     (11.5, -14.5, 9.6), (0, 0.6, 2.2), 38,
     ("SUN", (8, -6, 13), 3.8, (1, 0.95, 0.86), 3), 340,
     ((0.50, 0.68, 0.95), 0.92)),
    ("RICE_TERRACES", "مدرجات أرز", "طبيعة", "WORLD", _build_rice_terraces,
     (12.5, -15.0, 10.5), (0, 0.8, 3.0), 38,
     ("SUN", (8, -6, 13), 3.8, (0.96, 1.0, 0.90), 3), 340,
     ((0.48, 0.69, 0.94), 0.92)),
    ("GLACIER", "نهر جليدي", "طبيعة", "MESH_CONE", _build_glacier,
     (12.5, -15.0, 10.0), (0, 0.4, 3.2), 38,
     ("AREA", (5.4, -5.4, 8.6), 760, (0.85, 0.93, 1.0), 5.5), 330,
     ((0.10, 0.20, 0.40), 0.88)),
    ("RAINFOREST", "غابة مطيرة", "طبيعة", "WORLD", _build_rainforest,
     (12.5, -15.5, 10.5), (0, 0.6, 3.4), 38,
     ("SUN", (7, -6, 13), 3.5, (0.92, 1.0, 0.88), 3), 340,
     ((0.42, 0.64, 0.86), 0.9)),
    ("LOGO_MOON", "شعار هلال", "شعارات", "FONT_DATA", _build_logo_moon,
     (0.6, -8.4, 2.8), (0, 0.35, 2.4), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.93, 0.80), 4), 280,
     ((0.05, 0.05, 0.08), 0.68)),
    ("LOGO_SHIELD", "شعار درع", "شعارات", "FONT_DATA", _build_logo_shield,
     (0.6, -8.4, 2.8), (0, 0.35, 2.4), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.88, 0.95, 1.0), 4), 280,
     ((0.04, 0.07, 0.12), 0.7)),
])

# --- v23 new scenes & models (36) ---
_SCENE_ROWS.extend([
    ("HATSHEPSUT", "معبد حتشبسوت", "مشاهد", "HOME", _build_hatshepsut,
     (12.0, -15.0, 9.5), (0, 0.6, 3.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.93, 0.78), 3), 340,
     ((0.52, 0.70, 0.95), 0.92)),
    ("KARNAK", "معابد الكرنك", "مشاهد", "HOME", _build_karnak,
     (12.0, -15.5, 9.5), (0, 0.2, 3.2), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.94, 0.80), 3), 340,
     ((0.52, 0.70, 0.95), 0.92)),
    ("EIFFEL", "برج إيفل", "مشاهد", "HOME", _build_eiffel,
     (11.5, -15.0, 9.0), (0, 0, 5.2), 37,
     ("SUN", (8, -6, 12), 3.6, (1, 0.90, 0.74), 3), 330,
     ((0.55, 0.68, 0.92), 0.88)),
    ("TAJ_MAHAL", "تاج محل", "مشاهد", "HOME", _build_taj_mahal,
     (11.5, -15.5, 9.0), (0, 0.6, 3.4), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.95, 0.86), 3), 340,
     ((0.54, 0.70, 0.94), 0.92)),
    ("GREAT_WALL", "سور الصين", "مشاهد", "WORLD", _build_great_wall,
     (13.5, -16.5, 11.0), (0, 1.2, 2.8), 37,
     ("SUN", (8, -6, 13), 3.8, (1, 0.95, 0.85), 3), 340,
     ((0.50, 0.69, 0.94), 0.92)),
    ("PHARMACY", "صيدلية", "غرف", "HOME", _build_pharmacy,
     (6.4, -7.6, 4.9), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 780, (0.94, 1.0, 0.96), 4.5), 300,
     ((0.62, 0.76, 0.82), 0.62)),
    ("DENTAL_CLINIC", "عيادة أسنان", "غرف", "HOME", _build_dental_clinic,
     (6.4, -7.6, 4.9), (0, 0.3, 1.7), 40,
     ("AREA", (3.6, -3.4, 5.4), 780, (0.94, 0.98, 1.0), 4.5), 300,
     ((0.64, 0.76, 0.86), 0.62)),
    ("PHOTO_STUDIO", "استوديو تصوير", "غرف", "CAMERA_DATA",
     _build_photo_studio,
     (6.6, -8.4, 5.2), (0.3, 0.2, 1.7), 40,
     ("AREA", (3.8, -3.6, 5.6), 700, (1, 0.97, 0.92), 4.5), 280,
     ((0.10, 0.10, 0.14), 0.7)),
    ("LAUNDRY", "مغسلة عصرية", "غرف", "HOME", _build_laundry,
     (6.6, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 780, (0.94, 0.97, 1.0), 4.5), 300,
     ((0.62, 0.74, 0.86), 0.62)),
    ("PET_SHOP", "محل حيوانات", "غرف", "HOME", _build_pet_shop,
     (6.6, -7.8, 5.0), (0, 0.2, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.95, 0.88), 4.5), 300,
     ((0.64, 0.72, 0.82), 0.6)),
    ("TENNIS_COURT", "ملعب تنس", "ألعاب", "WORLD", _build_tennis_court,
     (13.0, -15.5, 11.5), (0, 0, 1.2), 37,
     ("SUN", (9, -7, 14), 3.9, (1, 0.97, 0.90), 3), 350,
     ((0.46, 0.68, 0.95), 0.92)),
    ("GOLF_COURSE", "ملعب جولف", "ألعاب", "WORLD", _build_golf_course,
     (13.0, -15.5, 11.5), (0.5, 0, 1.2), 37,
     ("SUN", (9, -7, 14), 3.9, (1, 0.97, 0.90), 3), 350,
     ((0.48, 0.69, 0.94), 0.92)),
    ("SKATE_PARK", "حديقة تزلج", "ألعاب", "MESH_CUBE", _build_skate_park,
     (12.0, -14.5, 10.0), (0, 0, 1.4), 38,
     ("SUN", (8, -6, 13), 3.8, (1, 0.96, 0.88), 3), 340,
     ((0.50, 0.69, 0.94), 0.9)),
    ("FERRIS_WHEEL", "عجلة ملاهي", "ألعاب", "WORLD", _build_ferris_wheel,
     (12.5, -16.0, 9.5), (0, 0.2, 4.6), 37,
     ("AREA", (5.4, -5.4, 9.0), 820, (1, 0.90, 0.78), 5.5), 330,
     ((0.16, 0.20, 0.42), 0.82)),
    ("AIR_CONDITIONER", "مكيف هواء", "منتجات", "HOME",
     _build_air_conditioner,
     (5.8, -7.6, 4.8), (0, -0.2, 2.3), 42,
     ("AREA", (4.0, -4.0, 5.8), 750, (0.94, 0.98, 1.0), 4.5), 290,
     ((0.09, 0.12, 0.18), 0.72)),
    ("WASHING_MACHINE", "غسالة ملابس", "منتجات", "HOME",
     _build_washing_machine,
     (5.8, -7.8, 5.0), (0, -0.2, 2.2), 42,
     ("AREA", (4.0, -4.0, 5.8), 750, (0.95, 0.98, 1.0), 4.5), 290,
     ((0.09, 0.11, 0.16), 0.72)),
    ("MICROWAVE", "ميكروويف", "منتجات", "HOME", _build_microwave,
     (6.0, -7.8, 4.9), (0, -0.2, 2.0), 42,
     ("AREA", (4.0, -4.0, 5.8), 740, (1, 0.95, 0.88), 4.5), 290,
     ((0.09, 0.09, 0.13), 0.72)),
    ("ELECTRIC_BIKE", "دراجة كهربائية", "منتجات", "AUTO",
     _build_electric_bike,
     (7.2, -8.8, 5.4), (0, 0, 1.9), 41,
     ("AREA", (4.4, -4.4, 6.4), 760, (0.92, 0.97, 1.0), 4.5), 300,
     ((0.08, 0.12, 0.16), 0.74)),
    ("GAMING_CHAIR", "كرسي ألعاب", "منتجات", "HOME", _build_gaming_chair,
     (6.2, -8.2, 5.4), (0, 0, 2.5), 41,
     ("AREA", (4.2, -4.2, 6.2), 740, (0.90, 0.94, 1.0), 4.5), 295,
     ((0.06, 0.06, 0.12), 0.75)),
    ("DRAWING_TABLET", "تابلت رسم", "منتجات", "CAMERA_DATA",
     _build_drawing_tablet,
     (6.0, -7.8, 5.0), (0.2, 0, 2.0), 42,
     ("AREA", (4.0, -4.0, 5.8), 740, (0.92, 0.96, 1.0), 4.5), 290,
     ((0.07, 0.09, 0.15), 0.74)),
    ("GIRAFFE", "زرافة", "موديلات", "MESH_UVSPHERE", _build_giraffe,
     (10.5, -13.0, 8.5), (0.6, 0, 3.8), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.94, 0.80), 3), 340,
     ((0.52, 0.70, 0.95), 0.92)),
    ("PANDA", "باندا", "موديلات", "MESH_UVSPHERE", _build_panda,
     (8.6, -10.8, 6.8), (0, 0, 2.2), 40,
     ("SUN", (7, -5, 11), 3.6, (0.96, 1.0, 0.90), 3), 320,
     ((0.50, 0.69, 0.92), 0.9)),
    ("KOALA", "كوالا", "موديلات", "MESH_UVSPHERE", _build_koala,
     (8.8, -11.0, 7.2), (0, 0, 2.9), 39,
     ("SUN", (7, -5, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.50, 0.69, 0.93), 0.9)),
    ("FLAMINGO", "فلامنجو", "موديلات", "MESH_UVSPHERE", _build_flamingo,
     (9.6, -12.0, 7.6), (0.3, 0, 2.4), 39,
     ("SUN", (8, -6, 12), 3.8, (1, 0.94, 0.82), 3), 330,
     ((0.54, 0.72, 0.94), 0.92)),
    ("PEACOCK", "طاووس", "موديلات", "MESH_UVSPHERE", _build_peacock,
     (9.2, -11.6, 7.4), (0, 0, 2.5), 39,
     ("SUN", (7, -5, 12), 3.7, (1, 0.96, 0.88), 3), 330,
     ((0.48, 0.68, 0.93), 0.9)),
    ("AMBULANCE", "سيارة إسعاف", "موديلات", "AUTO", _build_ambulance,
     (11.0, -13.0, 8.4), (0.3, 0, 1.9), 38,
     ("SUN", (8, -6, 12), 3.8, (1, 0.96, 0.90), 3), 340,
     ((0.48, 0.68, 0.94), 0.92)),
    ("SAXOPHONE", "ساكسفون", "موديلات", "MATERIAL", _build_saxophone,
     (6.4, -8.6, 5.8), (0, 0, 2.8), 41,
     ("AREA", (4.2, -4.2, 6.4), 780, (1, 0.92, 0.78), 4.5), 300,
     ((0.07, 0.06, 0.09), 0.72)),
    ("CHERRY_BLOSSOM", "أزهار كرز", "طبيعة", "WORLD", _build_cherry_blossom,
     (12.0, -15.0, 9.6), (0, 0, 2.6), 38,
     ("SUN", (8, -6, 12), 3.7, (1, 0.92, 0.86), 3), 340,
     ((0.58, 0.72, 0.94), 0.9)),
    ("CACTUS_DESERT", "صحراء صبار", "طبيعة", "MESH_CONE",
     _build_cactus_desert,
     (12.0, -15.0, 9.4), (0, 0.4, 2.6), 38,
     ("SUN", (8, -6, 13), 4.0, (1, 0.92, 0.74), 3), 350,
     ((0.56, 0.70, 0.94), 0.92)),
    ("HOT_SPRING", "ينابيع ساخنة", "طبيعة", "WORLD", _build_hot_spring,
     (12.0, -15.0, 10.0), (0, 0, 1.8), 38,
     ("AREA", (5.2, -5.2, 8.4), 780, (0.90, 0.96, 1.0), 5.5), 330,
     ((0.42, 0.62, 0.82), 0.85)),
    ("SALT_FLATS", "مسطحات ملحية", "طبيعة", "WORLD", _build_salt_flats,
     (13.0, -16.0, 10.5), (0, 0.4, 1.8), 37,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 350,
     ((0.62, 0.76, 0.95), 0.94)),
    ("PINE_FOREST", "غابة صنوبر", "طبيعة", "WORLD", _build_pine_forest,
     (12.5, -15.5, 10.5), (0, 0.4, 2.6), 38,
     ("SUN", (7, -6, 13), 3.6, (0.94, 1.0, 0.90), 3), 340,
     ((0.46, 0.66, 0.90), 0.9)),
    ("TULIP_FIELD", "حقل توليب", "طبيعة", "MESH_UVSPHERE",
     _build_tulip_field,
     (12.5, -15.5, 10.5), (0.5, 0.4, 2.0), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.96, 0.88), 3), 350,
     ((0.52, 0.70, 0.95), 0.92)),
    ("OLIVE_GROVE", "بستان زيتون", "طبيعة", "WORLD", _build_olive_grove,
     (12.0, -15.0, 9.8), (0, 0, 2.4), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.94, 0.80), 3), 345,
     ((0.54, 0.70, 0.93), 0.92)),
    ("LOGO_CUP", "شعار كوب قهوة", "شعارات", "FONT_DATA", _build_logo_cup,
     (0.6, -8.6, 3.2), (0, 0.35, 2.7), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (1, 0.92, 0.80), 4), 280,
     ((0.06, 0.05, 0.07), 0.68)),
    ("LOGO_GEAR", "شعار ترس", "شعارات", "FONT_DATA", _build_logo_gear,
     (0.6, -8.6, 3.2), (0, 0.35, 2.7), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.88, 0.94, 1.0), 4), 280,
     ((0.04, 0.06, 0.11), 0.7)),
    ("LOGO_HOME", "شعار منزل", "شعارات", "FONT_DATA", _build_logo_home,
     (0.6, -8.6, 3.2), (0, 0.35, 2.7), 44,
     ("AREA", (3.2, -4.2, 4.8), 720, (0.92, 1.0, 0.90), 4), 280,
     ((0.05, 0.08, 0.07), 0.68)),
])

# --- v23 new scenes & models (40) ---
_SCENE_ROWS.extend([
    ("NURSERY", "حضانة أطفال", "غرف", "HOME",
     _make_v23_builder("room", (0.95, 0.82, 0.72), (0.55, 0.75, 0.85), 0),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("GENERAL_CLINIC", "عيادة عامة", "غرف", "HOME",
     _make_v23_builder("room", (0.88, 0.93, 0.94), (0.25, 0.65, 0.62), 1),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("RESTAURANT", "مطعم راقٍ", "غرف", "HOME",
     _make_v23_builder("room", (0.42, 0.3, 0.24), (0.79, 0.66, 0.42), 2),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("HOTEL_LOBBY", "بهو فندق", "غرف", "HOME",
     _make_v23_builder("room", (0.78, 0.74, 0.68), (0.35, 0.42, 0.55), 3),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("COWORKING", "مساحة عمل مشتركة", "غرف", "HOME",
     _make_v23_builder("room", (0.82, 0.85, 0.84), (0.95, 0.62, 0.3), 4),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("SPA", "منتجع صحي", "غرف", "HOME",
     _make_v23_builder("room", (0.72, 0.84, 0.8), (0.45, 0.62, 0.52), 5),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("LUXOR_TEMPLE", "معبد الأقصر", "مشاهد", "HOME",
     _make_v23_builder("temple", (0.82, 0.7, 0.5), (0.62, 0.5, 0.34), 6),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("SPHINX", "أبو الهول", "مشاهد", "HOME",
     _make_v23_builder("sphinx", (0.84, 0.72, 0.52), (0.66, 0.54, 0.38), 7),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("COLOSSEUM", "الكولوسيوم", "مشاهد", "HOME",
     _make_v23_builder("colosseum", (0.8, 0.72, 0.6), (0.6, 0.52, 0.42), 8),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("BIG_BEN", "ساعة بيج بن", "مشاهد", "HOME",
     _make_v23_builder("clocktower", (0.72, 0.66, 0.56), (0.3, 0.42, 0.58), 9),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("SYDNEY_OPERA", "دار أوبرا سيدني", "مشاهد", "HOME",
     _make_v23_builder("opera", (0.94, 0.93, 0.9), (0.3, 0.55, 0.75), 10),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("MOUNT_FUJI", "جبل فوجي", "مشاهد", "MESH_CONE",
     _make_v23_builder("fuji", (0.38, 0.48, 0.62), (0.96, 0.97, 0.98), 11),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("BASKETBALL_COURT", "ملعب كرة سلة", "ألعاب", "WORLD",
     _make_v23_builder("court", (0.78, 0.52, 0.32), (0.92, 0.48, 0.2), 12),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("PLATFORM_TOWER", "برج منصات", "ألعاب", "MESH_CUBE",
     _make_v23_builder("platforms", (0.35, 0.55, 0.8), (0.95, 0.75, 0.3), 13),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("ARCHERY_RANGE", "ميدان رماية", "ألعاب", "WORLD",
     _make_v23_builder("archery", (0.42, 0.65, 0.38), (0.88, 0.3, 0.28), 14),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("BILLIARDS", "صالة بلياردو", "ألعاب", "MESH_CUBE",
     _make_v23_builder("billiards", (0.16, 0.42, 0.34), (0.45, 0.3, 0.18), 15),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("AIR_PURIFIER", "منقي هواء", "منتجات", "HOME",
     _make_v23_builder("purifier", (0.92, 0.93, 0.94), (0.35, 0.65, 0.85), 16),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("ROBOT_ARM", "ذراع روبوت", "منتجات", "MODIFIER",
     _make_v23_builder("robotarm", (0.95, 0.62, 0.22), (0.2, 0.22, 0.26), 17),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("VR_HEADSET", "نظارة واقع افتراضي", "منتجات", "CAMERA_DATA",
     _make_v23_builder("vr", (0.16, 0.17, 0.2), (0.35, 0.85, 0.95), 18),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("SMART_SPEAKER", "سماعة ذكية", "منتجات", "MESH_CYLINDER",
     _make_v23_builder("speaker", (0.25, 0.28, 0.34), (0.35, 0.85, 0.95), 19),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("ELECTRIC_KETTLE", "غلاية كهربائية", "منتجات", "HOME",
     _make_v23_builder("kettle", (0.78, 0.8, 0.84), (0.2, 0.22, 0.26), 20),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("HAIR_DRYER", "مجفف شعر", "منتجات", "HOME",
     _make_v23_builder("dryer", (0.92, 0.55, 0.62), (0.25, 0.25, 0.3), 21),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("LOGO_PAW", "شعار مخلب", "شعارات", "FONT_DATA",
     _make_v23_builder("logo_paw", (0.95, 0.62, 0.3), (0.79, 0.66, 0.42), 22),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("LOGO_ANCHOR", "شعار مرساة", "شعارات", "FONT_DATA",
     _make_v23_builder("logo_anchor", (0.3, 0.55, 0.85), (0.79, 0.66, 0.42), 23),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("LOGO_MOUNTAIN", "شعار جبل", "شعارات", "FONT_DATA",
     _make_v23_builder("logo_mountain", (0.45, 0.65, 0.55), (0.79, 0.66, 0.42), 24),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("KANGAROO", "كنغر", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("kangaroo", (0.72, 0.52, 0.36), (0.9, 0.78, 0.62), 25),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("HIPPO", "فرس نهر", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("hippo", (0.55, 0.52, 0.6), (0.85, 0.68, 0.66), 26),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("RHINO", "وحيد قرن", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("rhino", (0.58, 0.58, 0.6), (0.9, 0.88, 0.82), 27),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("ZEBRA", "حمار وحشي", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("zebra", (0.94, 0.93, 0.9), (0.1, 0.1, 0.12), 28),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("DOLPHIN", "دولفين", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("dolphin", (0.45, 0.65, 0.85), (0.9, 0.95, 0.98), 29),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("WHALE", "حوت أزرق", "موديلات", "MESH_UVSPHERE",
     _make_v23_builder("whale", (0.28, 0.45, 0.7), (0.82, 0.9, 0.96), 30),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("TRUMPET", "بوق نحاسي", "موديلات", "MATERIAL",
     _make_v23_builder("trumpet", (0.9, 0.7, 0.3), (0.98, 0.85, 0.5), 31),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("CELLO", "تشيلو", "موديلات", "MATERIAL",
     _make_v23_builder("cello", (0.55, 0.32, 0.18), (0.32, 0.2, 0.12), 32),
     (6.0, -8.2, 5.2), (0, 0, 2.3), 42,
     ("AREA", (4.0, -4.0, 6.0), 760, (1, 0.95, 0.88), 4.5), 295,
     ((0.08, 0.09, 0.14), 0.72)),
    ("BAOBAB_SAVANNA", "سافانا باوباب", "طبيعة", "WORLD",
     _make_v23_builder("savanna", (0.88, 0.74, 0.48), (0.45, 0.62, 0.34), 33),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("AURORA_LAKE", "بحيرة شفق قطبي", "طبيعة", "WORLD",
     _make_v23_builder("aurora", (0.1, 0.22, 0.38), (0.35, 0.95, 0.7), 34),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("VOLCANIC_ISLAND", "جزيرة بركانية", "طبيعة", "MESH_CONE",
     _make_v23_builder("volcano_island", (0.3, 0.28, 0.28), (1.0, 0.45, 0.15), 35),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("FJORD", "مضيق فيورد", "طبيعة", "WORLD",
     _make_v23_builder("fjord", (0.3, 0.5, 0.62), (0.4, 0.62, 0.48), 36),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("FLOWER_MEADOW", "مرج زهور", "طبيعة", "MESH_UVSPHERE",
     _make_v23_builder("meadow", (0.48, 0.72, 0.4), (0.96, 0.55, 0.65), 37),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("REDWOOD_FOREST", "غابة سيكويا", "طبيعة", "WORLD",
     _make_v23_builder("redwood", (0.45, 0.3, 0.2), (0.28, 0.55, 0.34), 38),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("SNOW_PEAKS", "قمم ثلجية", "طبيعة", "MESH_CONE",
     _make_v23_builder("snowpeaks", (0.55, 0.62, 0.72), (0.97, 0.98, 1.0), 39),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
])



_SCENE_ROWS.extend([
    ("FISH_ROOM", "غرفة أحواض سمك", "غرف", "HOME",
     _make_v24_builder("room", (0.72, 0.84, 0.88), (0.25, 0.55, 0.78), 0),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("DANCE_STUDIO", "استوديو رقص", "غرف", "HOME",
     _make_v24_builder("room", (0.88, 0.82, 0.78), (0.85, 0.45, 0.62), 1),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("RECORDING_STUDIO", "استوديو تسجيل", "غرف", "HOME",
     _make_v24_builder("room", (0.32, 0.34, 0.4), (0.95, 0.62, 0.28), 2),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("STORAGE_CELLAR", "قبو تخزين", "غرف", "HOME",
     _make_v24_builder("room", (0.62, 0.52, 0.42), (0.45, 0.32, 0.22), 3),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("ATTIC_ROOM", "غرفة علّية", "غرف", "HOME",
     _make_v24_builder("room", (0.84, 0.76, 0.66), (0.55, 0.68, 0.52), 4),
     (6.4, -7.8, 5.0), (0, 0.3, 1.6), 40,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ("STATUE_LIBERTY", "تمثال الحرية", "مشاهد", "HOME",
     _make_v24_builder("statue", (0.42, 0.72, 0.66), (0.82, 0.74, 0.58), 5),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("GOLDEN_GATE", "جسر البوابة الذهبية", "مشاهد", "HOME",
     _make_v24_builder("bridge", (0.88, 0.38, 0.24), (0.35, 0.55, 0.75), 6),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("MOUNT_RUSHMORE", "جبل راشمور", "مشاهد", "MESH_CONE",
     _make_v24_builder("faces", (0.72, 0.68, 0.62), (0.45, 0.55, 0.45), 7),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("STONEHENGE", "ستونهنج", "مشاهد", "HOME",
     _make_v24_builder("stones", (0.68, 0.66, 0.6), (0.48, 0.68, 0.42), 8),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("PARTHENON", "البارثينون", "مشاهد", "HOME",
     _make_v24_builder("temple2", (0.9, 0.86, 0.76), (0.62, 0.55, 0.42), 9),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("SAINT_BASIL", "كاتدرائية باسيل", "مشاهد", "HOME",
     _make_v24_builder("domes", (0.88, 0.52, 0.42), (0.35, 0.65, 0.55), 10),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("VOLLEYBALL_COURT", "ملعب كرة طائرة", "ألعاب", "WORLD",
     _make_v24_builder("volley", (0.92, 0.82, 0.62), (0.3, 0.55, 0.85), 11),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("MINI_GOLF", "جولف مصغر", "ألعاب", "WORLD",
     _make_v24_builder("golf", (0.38, 0.72, 0.42), (0.95, 0.85, 0.45), 12),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("DARTS_ROOM", "غرفة سهام", "ألعاب", "MESH_CUBE",
     _make_v24_builder("darts", (0.42, 0.36, 0.34), (0.88, 0.32, 0.3), 13),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("TABLE_TENNIS", "تنس طاولة", "ألعاب", "MESH_CUBE",
     _make_v24_builder("tabletennis", (0.22, 0.48, 0.72), (0.95, 0.95, 0.94), 14),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("COFFEE_GRINDER", "مطحنة قهوة", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.35, 0.24, 0.18), (0.85, 0.72, 0.5), 15),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("TOASTER", "محمصة خبز", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.88, 0.88, 0.9), (0.95, 0.62, 0.3), 16),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("BLENDER_JUICER", "خلاط عصير", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.42, 0.72, 0.85), (0.95, 0.55, 0.35), 17),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("SEWING_MACHINE", "ماكينة خياطة", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.92, 0.9, 0.88), (0.85, 0.45, 0.55), 18),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("ELECTRIC_TOOTHBRUSH", "فرشاة أسنان كهربائية", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.45, 0.75, 0.95), (0.95, 0.95, 0.96), 19),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("MASSAGE_GUN", "مسدس تدليك", "منتجات", "HOME",
     _make_v24_builder("appliance", (0.25, 0.27, 0.32), (0.35, 0.85, 0.75), 20),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("LOGO_BUTTERFLY", "شعار فراشة", "شعارات", "FONT_DATA",
     _make_v24_builder("logo_butterfly", (0.85, 0.55, 0.85), (0.79, 0.66, 0.42), 21),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("LOGO_KEY", "شعار مفتاح", "شعارات", "FONT_DATA",
     _make_v24_builder("logo_key", (0.95, 0.75, 0.35), (0.79, 0.66, 0.42), 22),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("LOGO_GLOBE", "شعار كرة أرضية", "شعارات", "FONT_DATA",
     _make_v24_builder("logo_globe", (0.35, 0.65, 0.9), (0.45, 0.82, 0.55), 23),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("GORILLA", "غوريلا", "موديلات", "MESH_UVSPHERE",
     _make_v24_builder("gorilla", (0.28, 0.28, 0.32), (0.72, 0.66, 0.6), 24),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("CROCODILE", "تمساح", "موديلات", "MESH_UVSPHERE",
     _make_v24_builder("crocodile", (0.38, 0.62, 0.42), (0.82, 0.85, 0.66), 25),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("SEAHORSE", "حصان بحر", "موديلات", "MESH_UVSPHERE",
     _make_v24_builder("seahorse", (0.95, 0.72, 0.35), (0.98, 0.85, 0.55), 26),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("JELLYFISH", "قنديل بحر", "موديلات", "MESH_UVSPHERE",
     _make_v24_builder("jellyfish", (0.85, 0.62, 0.92), (0.65, 0.85, 1.0), 27),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("HARP", "قيثارة", "موديلات", "MATERIAL",
     _make_v24_builder("harp", (0.92, 0.75, 0.42), (0.98, 0.9, 0.7), 28),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("ACCORDION", "أكورديون", "موديلات", "MATERIAL",
     _make_v24_builder("accordion", (0.82, 0.28, 0.3), (0.95, 0.9, 0.82), 29),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("BANJO", "بانجو", "موديلات", "MATERIAL",
     _make_v24_builder("banjo", (0.72, 0.52, 0.32), (0.95, 0.88, 0.72), 30),
     (7.2, -9.0, 5.6), (0, 0.2, 2.0), 38,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ("CORAL_LAGOON", "بحيرة مرجانية", "طبيعة", "WORLD",
     _make_v24_builder("lagoon", (0.3, 0.72, 0.82), (0.98, 0.55, 0.48), 31),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("MISTY_MOUNTAINS", "جبال ضبابية", "طبيعة", "MESH_CONE",
     _make_v24_builder("misty", (0.48, 0.58, 0.68), (0.88, 0.92, 0.95), 32),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("SUNSET_BEACH", "شاطئ غروب", "طبيعة", "WORLD",
     _make_v24_builder("beach", (0.95, 0.72, 0.48), (0.98, 0.55, 0.35), 33),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("AUTUMN_FOREST", "غابة خريفية", "طبيعة", "WORLD",
     _make_v24_builder("autumn", (0.85, 0.55, 0.28), (0.92, 0.72, 0.35), 34),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ("STARRY_DESERT", "صحراء نجوم", "طبيعة", "WORLD",
     _make_v24_builder("starry", (0.16, 0.2, 0.42), (0.92, 0.78, 0.52), 35),
     (12.0, -15.0, 9.8), (0, 0.2, 2.6), 38,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
])



def _v25_build(shape, c1, c2, seed):
    """v25 parametric scene builders: real low-poly geometry per shape."""
    main, accent, dark, white, gold = _v23_mats(
        c1, c2, glow=shape in ("arena", "logo_flame", "crystal"))
    leaf = mat("V25Leaf", (0.34, 0.62, 0.38), roughness=0.9)
    trunk = mat("V25Trunk", (0.42, 0.30, 0.20), roughness=0.95)
    water = mat("V25Water", (0.28, 0.58, 0.85), roughness=0.14)
    if shape == "room":
        _v23_room(c1, c2, seed)
        for i in range(5):
            ball("V25Decor", (-3.2 + i * 1.6, -1.9,
                                 1.15 + (i % 2) * 0.55),
                 0.34, accent if i % 2 else gold, seg=16, rings=11)
        for i in range(4):
            box("V25Shelf", (3.6, 0.4 + i * 0.75, 1.0 + i * 0.55),
                (0.28, 0.55, 0.42), accent if i % 2 else main, bevel=0.04)
        cyl("V25Rug", (0, -0.6, 0.06), 1.7, 0.08, accent, seg=28)
        return
    ground_disc(8.8, water if shape in ("pond", "tidal", "cliffs", "basalt")
                else mat("V25Ground", (0.54, 0.62, 0.50),
                         roughness=1.0), "Ground")
    if shape == "terraces":
        for i in range(6):
            box("Terrace", (0, 2.6 - i * 0.9, 0.45 + i * 0.62),
                (11.0 - i * 1.1, 1.15, 0.55 + i * 0.3),
                leaf if i % 2 else main, bevel=0.05)
        for i, x in enumerate((-3.4, -1.2, 1.0, 3.2)):
            box("StoneHouse", (x, 1.9, 3.6), (1.5, 1.3, 1.1), accent,
                bevel=0.04)
            prism("ThatchedRoof", (x, 1.9, 4.55), 1.8, 1.6, 0.8, trunk)
        cone("Peak", (-5.2, 3.6, 3.4), 2.6, 6.8, leaf, seg=18)
        cone("Peak2", (5.4, 3.8, 3.0), 2.3, 6.0, leaf, seg=18)
    elif shape == "castle2":
        box("Keep", (0, 0.8, 2.2), (4.6, 3.2, 4.4), main, bevel=0.08)
        prism("KeepRoof", (0, 0.8, 5.0), 5.0, 3.6, 1.4, accent)
        for x, y, h in ((-2.9, -0.4, 6.4), (2.9, -0.4, 5.6),
                        (-2.9, 2.0, 5.2), (2.9, 2.0, 6.9), (0, 0.8, 7.6)):
            cyl("Tower", (x, y, h / 2), 0.72, h, white, seg=18)
            cone("Spire", (x, y, h + 1.0), 0.95, 2.0, accent, seg=18)
            ball("SpireTip", (x, y, h + 2.1), 0.16, gold, seg=12, rings=8)
        for i in range(5):
            box("Window", (-1.6 + i * 0.8, -0.85, 2.6), (0.42, 0.08, 0.8),
                dark)
        box("Gate", (0, -0.9, 0.9), (1.1, 0.12, 1.8), trunk)
        cone("Hill", (0, 1.2, 0.4), 6.4, 1.2, leaf, seg=24)
    elif shape == "temple3":
        for i in range(4):
            box("Tier", (0, 0.6, 0.5 + i * 0.85),
                (9.5 - i * 1.7, 6.5 - i * 1.1, 0.8), main, bevel=0.05)
        for x, y, h in ((0, 0.6, 6.2), (-2.8, -0.6, 4.6), (2.8, -0.6, 4.6),
                        (-2.8, 1.8, 4.6), (2.8, 1.8, 4.6)):
            cyl("LotusTower", (x, y, h / 2 + 1.2), 0.85, h, accent,
                r_top=0.28, seg=16)
            cone("TowerTip", (x, y, h + 1.7), 0.34, 1.0, gold, seg=12)
        box("Causeway", (0, -4.6, 0.28), (2.2, 4.6, 0.4), accent)
        for sx in (-1, 1):
            for i in range(4):
                ball("Naga", (sx * 1.35, -6.2 + i * 1.15, 0.75), 0.30,
                     leaf, seg=12, rings=8)
        box("Moat", (0, -7.4, 0.10), (13.0, 1.8, 0.16), water)
    elif shape == "pyramid2":
        for i in range(7):
            box("Step", (0, 0.4, 0.42 + i * 0.72),
                (9.6 - i * 1.15, 9.6 - i * 1.15, 0.72), main, bevel=0.03)
        box("Shrine", (0, 0.4, 5.9), (2.2, 2.2, 1.3), accent, bevel=0.05)
        box("Stair", (0, -3.4, 2.4), (1.7, 5.6, 0.35), white,
            rot=(-0.72, 0, 0))
        for sx in (-1, 1):
            box("SerpentHead", (sx * 1.25, -5.9, 0.55), (0.8, 1.1, 0.8),
                accent, bevel=0.08)
            cone("SerpentCrest", (sx * 1.25, -5.9, 1.25), 0.42, 0.7,
                 gold, seg=10)
        for x in (-4.6, 4.6):
            tree(x, 3.4, 1.0, trunk, leaf)
    elif shape == "lean_tower":
        cyl("Base", (0, 0.4, 0.35), 2.5, 0.7, accent, seg=28)
        for i in range(7):
            cyl("Gallery", (i * 0.16, 0.4, 1.25 + i * 0.92), 1.55, 0.86,
                white if i % 2 else main, seg=24)
            torus("GalleryRing", (i * 0.16, 0.4, 1.68 + i * 0.92),
                  1.58, 0.10, accent, major=28, minor=8)
            for j in range(8):
                a = j * 0.785
                cyl("Column", (i * 0.16 + 1.42 * math.cos(a),
                               0.4 + 1.42 * math.sin(a),
                               1.25 + i * 0.92), 0.09, 0.8, white, seg=8)
        cyl("BellTop", (1.25, 0.4, 7.9), 1.15, 1.1, white, seg=24)
        cone("BellRoof", (1.25, 0.4, 8.85), 1.3, 0.9, accent, seg=24)
        box("CathedralSide", (-4.6, 1.6, 1.5), (3.4, 2.6, 3.0), main,
            bevel=0.06)
        prism("CathedralRoof", (-4.6, 1.6, 3.6), 3.8, 3.0, 1.2, accent)
    elif shape == "arch":
        for sx in (-1, 1):
            box("Pillar", (sx * 2.5, 0.4, 2.6), (2.2, 2.6, 5.2), main,
                bevel=0.06)
            box("Relief", (sx * 2.5, -0.95, 2.8), (1.5, 0.1, 3.2), accent)
        box("Attic", (0, 0.4, 6.1), (7.4, 2.8, 1.9), main, bevel=0.06)
        box("Cornice", (0, 0.4, 7.25), (7.9, 3.1, 0.45), accent)
        cyl("Vault", (0, 0.4, 4.4), 1.55, 2.7, dark,
            rot=(math.pi / 2, 0, 0), seg=24)
        box("Avenue", (0, -4.8, 0.08), (5.4, 6.4, 0.14), dark)
        for i in range(5):
            box("Dash", (0, -7.2 + i * 1.3, 0.18), (0.22, 0.7, 0.04),
                white)
        for x in (-4.8, 4.8):
            tree(x, -2.6, 0.9, trunk, leaf)
    elif shape == "palace":
        box("PalaceWall", (0, 1.2, 2.0), (10.5, 2.4, 4.0), main,
            bevel=0.06)
        box("TowerL", (-5.6, 1.2, 3.0), (2.0, 2.6, 6.0), accent,
            bevel=0.06)
        box("TowerR", (5.6, 1.2, 2.6), (2.0, 2.6, 5.2), accent,
            bevel=0.06)
        prism("TowerRoofL", (-5.6, 1.2, 6.5), 2.4, 3.0, 1.1, leaf)
        prism("TowerRoofR", (5.6, 1.2, 5.7), 2.4, 3.0, 1.1, leaf)
        for i in range(7):
            x = -4.2 + i * 1.4
            cyl("ArchCol", (x, -0.15, 1.5), 0.16, 3.0, white, seg=10)
            torus("HorseshoeArch", (x + 0.7, -0.15, 3.1), 0.62, 0.13,
                  accent, rot=(math.pi / 2, 0, 0), major=20, minor=8)
        box("Pool", (0, -3.4, 0.14), (6.4, 3.2, 0.22), water)
        for x in (-4.4, 4.4):
            tree(x, -3.2, 0.95, trunk, leaf, pine=True)
    elif shape == "mosque2":
        box("PrayerHall", (0, 0.8, 1.9), (7.6, 5.2, 3.8), main,
            bevel=0.08)
        ball("MainDome", (0, 0.8, 4.9), (2.7, 2.7, 2.2), accent,
             seg=24, rings=16)
        cone("DomeTip", (0, 0.8, 7.4), 0.22, 1.1, gold, seg=10)
        for x, y in ((-3.1, -0.9), (3.1, -0.9), (-3.1, 2.5), (3.1, 2.5)):
            ball("HalfDome", (x, y, 4.0), (1.35, 1.35, 1.05), accent,
                 seg=18, rings=12)
        for x, y in ((-5.4, -1.6), (5.4, -1.6), (-5.4, 3.2), (5.4, 3.2),
                     (-6.6, 0.8), (6.6, 0.8)):
            cyl("Minaret", (x, y, 4.4), 0.34, 8.8, white, seg=14)
            cyl("Balcony", (x, y, 6.6), 0.58, 0.35, accent, seg=14)
            cone("MinaretCap", (x, y, 9.5), 0.55, 1.5, accent, seg=14)
        for i in range(6):
            box("Window", (-3.0 + i * 1.2, -1.85, 2.0), (0.6, 0.08, 1.5),
                dark)
    elif shape == "bridge2":
        box("Canal", (0, 0, 0.08), (16.0, 5.6, 0.14), water)
        box("DeckArch", (0, 0, 2.0), (11.5, 2.6, 0.7), main, bevel=0.08)
        for i in range(7):
            box("Step", (-4.8 + i * 1.6, 0, 2.45 + 0.55 *
                         (1 - abs(i - 3) / 3.2)), (1.5, 2.7, 0.32), accent)
        box("ShopRow", (0, 0.9, 3.9), (5.6, 1.1, 1.7), white, bevel=0.05)
        prism("ShopRoof", (0, 0.9, 5.15), 6.0, 1.5, 0.8, accent)
        for i in range(5):
            box("ArchOpening", (-2.2 + i * 1.1, 0.3, 3.9),
                (0.62, 0.08, 1.15), dark)
        for x, c in ((-6.4, accent), (6.4, leaf)):
            box("CanalHouse", (x, 3.4, 2.1), (3.0, 2.2, 4.2), c,
                bevel=0.05)
            prism("HouseRoof", (x, 3.4, 4.7), 3.4, 2.6, 1.0, trunk)
        limb("Gondola", (-3.4, -1.8, 0.45), (1.8, -1.8, 0.45), 0.34,
             dark)
        ball("GondolaSeat", (-0.8, -1.8, 0.75), (0.8, 0.4, 0.3), accent,
             seg=14, rings=9)
    elif shape == "cathedral":
        box("Nave", (0, 1.4, 2.4), (6.8, 4.6, 4.8), main, bevel=0.06)
        prism("NaveRoof", (0, 1.4, 5.6), 7.2, 5.0, 1.7, accent)
        for sx in (-1, 1):
            box("Tower", (sx * 2.5, -1.2, 3.9), (2.2, 1.8, 7.8), main,
                bevel=0.06)
            box("TowerWindow", (sx * 2.5, -2.15, 6.2), (0.8, 0.08, 2.2),
                dark)
            box("TowerTop", (sx * 2.5, -1.2, 8.0), (2.5, 2.1, 0.4),
                accent)
        cyl("RoseWindow", (0, -1.15, 5.4), 1.05, 0.14, accent,
            rot=(math.pi / 2, 0, 0), seg=28)
        torus("RoseRing", (0, -1.25, 5.4), 1.05, 0.12, gold,
              major=28, minor=8)
        for i in range(3):
            box("Portal", (-2.2 + i * 2.2, -1.15, 1.35),
                (1.15, 0.12, 2.7), dark)
            cone("PortalGable", (-2.2 + i * 2.2, -1.15, 3.15), 0.72,
                 0.9, accent, seg=4)
        cyl("Spire", (0, 2.4, 7.6), 0.16, 3.2, accent, r_top=0.02,
            seg=10)
        box("River", (0, -5.2, 0.08), (14.0, 3.4, 0.14), water)
    elif shape == "gate":
        box("Base", (0, 0.4, 0.35), (10.5, 3.0, 0.7), accent)
        for i in range(6):
            x = -4.4 + i * 1.76
            cyl("Column", (x, 0.4, 3.1), 0.52, 4.8, main, seg=18)
            box("Capital", (x, 0.4, 5.65), (1.15, 1.15, 0.35), accent)
        box("Entablature", (0, 0.4, 6.35), (10.8, 2.9, 1.15), main,
            bevel=0.05)
        box("QuadrigaBase", (0, 0.4, 7.25), (4.6, 2.0, 0.65), accent)
        for i in range(4):
            x = -1.5 + i * 1.0
            ball("Horse", (x, 0.2, 8.15), (0.42, 0.85, 0.5), leaf,
                 seg=14, rings=9)
            ball("HorseHead", (x, -0.75, 8.6), 0.30, leaf, seg=12,
                 rings=8)
            for sx in (-0.22, 0.22):
                limb("HorseLeg", (x + sx, 0.2, 7.85), (x + sx, 0.2, 7.0),
                     0.09, leaf)
        ball("Victory", (0, 1.15, 8.9), (0.42, 0.36, 0.85), leaf,
             seg=14, rings=9)
        limb("Staff", (0.45, 1.0, 8.4), (0.45, 1.0, 10.1), 0.06, gold)
        ball("Wreath", (0.45, 1.0, 10.25), 0.30, gold, seg=12, rings=8)
    elif shape == "acropolis":
        cone("RockHill", (0, 0.8, 1.5), 7.2, 3.4, accent, seg=22)
        box("Platform", (0, 0.8, 3.35), (9.6, 5.6, 0.55), main)
        for i in range(8):
            x = -4.2 + i * 1.2
            cyl("ColumnF", (x, -1.5, 5.35), 0.34, 3.5, white, seg=14)
            cyl("ColumnB", (x, 3.1, 5.35), 0.34, 3.5, white, seg=14)
        for y in (-0.2, 1.1, 2.4):
            cyl("ColumnS", (-4.2, y, 5.35), 0.34, 3.5, white, seg=14)
            cyl("ColumnS2", (4.2, y, 5.35), 0.34, 3.5, white, seg=14)
        box("Cella", (0, 0.8, 5.3), (6.6, 3.4, 3.3), main, bevel=0.05)
        box("Architrave", (0, 0.8, 7.35), (9.8, 5.8, 0.5), accent)
        prism("Pediment", (0, -1.5, 8.15), 9.8, 0.7, 1.15, white)
        prism("PedimentB", (0, 3.1, 8.15), 9.8, 0.7, 1.15, white)
        box("Propylaea", (-5.6, -2.8, 2.2), (2.6, 1.8, 2.2), main,
            bevel=0.05)
        for x in (-5.8, 5.8):
            tree(x, -3.4, 0.9, trunk, leaf)
    elif shape in ("court_ice", "court_net", "court_goal", "baseball",
                   "rugby"):
        box("Court", (0, 0, 0.14), (12.5, 7.6, 0.26), main, bevel=0.05)
        for x in (-5.6, 0, 5.6):
            box("Line", (x, 0, 0.30), (0.16, 7.2, 0.05), white)
        torus("CenterCircle", (0, 0, 0.31), 1.5, 0.07, accent,
              major=32, minor=6)
        if shape == "court_ice":
            for sx in (-1, 1):
                box("Goal", (sx * 5.2, 0, 0.75), (0.5, 1.9, 1.1), accent)
                ball("Player", (sx * 2.6, sx * 1.2, 1.0),
                     (0.45, 0.4, 0.75), accent, seg=14, rings=9)
                limb("Stick", (sx * 2.6, sx * 1.2, 0.8),
                     (sx * 1.7, sx * 0.6, 0.32), 0.06, trunk)
            cyl("Puck", (0.8, -0.5, 0.36), 0.24, 0.14, dark, seg=14)
        elif shape == "court_net":
            box("Net", (0, 0, 1.05), (0.08, 7.4, 1.15), white)
            for sy in (-3.7, 3.7):
                cyl("Post", (0, sy, 1.05), 0.09, 2.1, dark, seg=10)
            ball("Shuttle", (2.4, -1.4, 2.1), 0.30, white, seg=12,
                 rings=8)
            cone("ShuttleSkirt", (2.4, -1.4, 1.78), 0.42, 0.5, accent,
                 seg=12)
            for sx in (-1, 1):
                torus("Racket", (sx * 3.4, sx * 1.4, 1.5), 0.62, 0.07,
                      accent, rot=(0, math.pi / 2, 0), major=22, minor=6)
                limb("RacketHandle", (sx * 3.4, sx * 1.4, 0.9),
                     (sx * 3.4, sx * 1.4, 0.35), 0.06, trunk)
        elif shape == "court_goal":
            for sx in (-1, 1):
                box("GoalFrame", (sx * 5.7, 0, 1.25), (0.22, 3.4, 2.2),
                    white)
                box("GoalMouth", (sx * 5.55, 0, 1.15), (0.1, 2.9, 1.8),
                    dark)
                ball("Keeper", (sx * 4.9, 0, 1.0), (0.45, 0.42, 0.8),
                     accent, seg=14, rings=9)
            ball("Ball", (1.6, -0.8, 0.62), 0.42, accent, seg=16,
                 rings=11)
        elif shape == "baseball":
            prism("Diamond", (0, -1.2, 0.34), 6.4, 6.4, 0.18, accent,
                  rot=(0, 0, 0.785))
            cyl("Mound", (0, -0.4, 0.5), 0.85, 0.35, accent, seg=18)
            for x, y in ((0, -3.6), (-2.6, -1.2), (0, 1.4), (2.6, -1.2)):
                box("Base", (x, y, 0.48), (0.55, 0.55, 0.16), white)
            ball("Pitcher", (0, -0.4, 1.35), (0.42, 0.4, 0.72), white,
                 seg=14, rings=9)
            ball("Ball", (0.7, -1.8, 1.5), 0.20, white, seg=12, rings=8)
            box("OutfieldWall", (0, 4.4, 0.9), (12.0, 0.4, 1.5), leaf)
        else:
            for sx in (-1, 1):
                for sy in (-0.85, 0.85):
                    cyl("GoalPost", (sx * 5.8, sy, 2.2), 0.11, 4.4, white,
                        seg=10)
                cyl("Crossbar", (sx * 5.8, 0, 2.5), 0.11, 1.9, white,
                    rot=(math.pi / 2, 0, 0), seg=10)
            ball("RugbyBall", (1.4, -0.7, 0.62), (0.62, 0.4, 0.4), accent,
                 seg=16, rings=11)
            for i in range(5):
                ball("Player", (-3.6 + i * 1.8, 1.9 - (i % 2) * 1.1, 1.0),
                     (0.45, 0.42, 0.78), accent if i % 2 else white,
                     seg=14, rings=9)
    elif shape == "ring":
        box("Canvas", (0, 0, 0.75), (8.6, 8.6, 0.5), main, bevel=0.06)
        box("Apron", (0, 0, 0.32), (9.6, 9.6, 0.4), accent)
        for sx in (-1, 1):
            for sy in (-1, 1):
                cyl("CornerPost", (sx * 4.1, sy * 4.1, 2.1), 0.16, 2.7,
                    accent if sx * sy > 0 else white, seg=12)
        for level in (1.55, 2.15, 2.75):
            for sy in (-4.1, 4.1):
                limb("Rope", (-4.1, sy, level), (4.1, sy, level), 0.055,
                     accent)
            for sx in (-4.1, 4.1):
                limb("RopeS", (sx, -4.1, level), (sx, 4.1, level), 0.055,
                     white)
        for sx, m in ((-1.6, accent), (1.6, white)):
            ball("Boxer", (sx, 0, 1.95), (0.55, 0.48, 0.95), m, seg=16,
                 rings=11)
            ball("Head", (sx, 0, 3.25), 0.42, white, seg=14, rings=9)
            for sy in (-0.55, 0.55):
                ball("Glove", (sx * 0.55, sy, 2.55), 0.34, accent,
                     seg=12, rings=8)
    elif shape == "climb":
        box("Wall", (0, 1.4, 3.4), (8.6, 0.7, 6.8), main, bevel=0.06)
        box("WallTop", (0, 1.0, 7.05), (8.6, 1.5, 0.5), accent)
        cols = (accent, gold, leaf, white)
        for i in range(28):
            x = -3.8 + (i % 7) * 1.27 + (0.3 if (i // 7) % 2 else -0.2)
            z = 0.9 + (i // 7) * 1.55
            ball("Hold", (x, 0.92, z), 0.24, cols[i % 4], seg=10,
                 rings=7)
        box("Mat", (0, -1.8, 0.22), (8.8, 4.6, 0.4), accent, bevel=0.06)
        ball("Climber", (0.8, 0.55, 3.6), (0.5, 0.42, 0.9), accent,
             seg=14, rings=9)
        ball("ClimberHead", (0.8, 0.55, 4.85), 0.38, white, seg=12,
             rings=8)
        limb("ArmUp", (0.55, 0.6, 4.2), (-0.4, 0.9, 5.4), 0.13, accent)
        limb("LegDown", (0.65, 0.6, 2.9), (0.1, 0.9, 1.9), 0.15, dark)
    elif shape == "arena":
        box("Floor", (0, 0, 0.16), (12.5, 8.6, 0.3), main, bevel=0.05)
        for i in range(6):
            x = -5.0 + i * 2.0
            box("Barrier", (x, -1.8 + (i % 2) * 3.4, 1.0),
                (1.5, 0.5, 1.7), dark, bevel=0.06)
            box("GlowStrip", (x, -2.08 + (i % 2) * 3.4, 1.85),
                (1.5, 0.08, 0.16), accent)
        for sx in (-1, 1):
            ball("Player", (sx * 4.2, sx * 2.2, 1.15), (0.48, 0.44, 0.85),
                 accent, seg=14, rings=9)
            limb("LaserGun", (sx * 4.2, sx * 2.2, 1.5),
                 (sx * 3.2, sx * 1.7, 1.5), 0.09, gold)
            limb("LaserBeam", (sx * 3.2, sx * 1.7, 1.5),
                 (-sx * 1.2, -sx * 0.4, 1.5), 0.035, accent)
        for i in range(8):
            ball("GlowOrb", (-5.4 + i * 1.55, 4.0, 2.6), 0.20, accent,
                 seg=10, rings=7)
    elif shape in ("mixer", "ring_product", "mouse", "keyboard",
                   "projector", "bottle", "lock", "doorbell",
                   "humidifier", "iron", "vacuum", "grill"):
        _podium(3.1)
        if shape == "mixer":
            box("Base", (0, 0, 0.75), (2.6, 1.7, 0.7), main, bevel=0.12)
            cyl("Column", (-0.95, 0, 2.0), 0.42, 2.2, main, seg=18)
            box("HeadArm", (0.1, 0, 3.15), (2.7, 1.15, 0.85), main,
                bevel=0.14)
            cyl("Bowl", (0.75, 0, 1.55), 1.0, 1.05, accent, r_top=1.18,
                seg=24)
            cyl("Beater", (0.75, 0, 2.45), 0.09, 1.0, dark, seg=10)
            torus("BowlHandle", (1.95, 0, 1.6), 0.42, 0.09, accent,
                  rot=(0, math.pi / 2, 0), major=18, minor=7)
            cyl("Dial", (-1.35, -0.62, 3.15), 0.30, 0.18, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
        elif shape == "ring_product":
            torus("RingBand", (0, 0, 2.1), 1.55, 0.34, main,
                  rot=(math.pi / 2.6, 0, 0), major=36, minor=14)
            ball("SensorGem", (0, -1.15, 3.35), (0.62, 0.42, 0.5), accent,
                 seg=18, rings=12)
            for i in range(6):
                a = i * 1.047
                ball("SensorDot", (1.55 * math.cos(a), -0.55,
                                   2.1 + 1.55 * math.sin(a) * 0.72),
                     0.14, accent, seg=10, rings=7)
            cyl("Charger", (0, 0, 0.62), 1.5, 0.5, dark, seg=28)
        elif shape == "mouse":
            ball("MouseBody", (0, 0, 1.25), (1.55, 2.25, 0.95), main,
                 seg=24, rings=16)
            box("ClickSplit", (0, -1.55, 1.95), (0.1, 1.3, 0.22), dark)
            cyl("Wheel", (0, -1.45, 2.15), 0.34, 0.24, accent,
                rot=(0, math.pi / 2, 0), seg=18)
            torus("GlowRing", (0, 0.4, 1.05), 1.35, 0.09, accent,
                  major=30, minor=7)
            for sx in (-1, 1):
                box("SideButton", (sx * 1.5, -0.7, 1.35), (0.14, 0.8, 0.3),
                    accent, bevel=0.05)
            box("MousePad", (0, 0, 0.48), (4.6, 5.6, 0.14), dark,
                bevel=0.06)
        elif shape == "keyboard":
            box("KeyboardBase", (0, 0, 0.95), (6.4, 2.5, 0.5), main,
                bevel=0.1)
            for r in range(4):
                for c in range(12):
                    box("Key", (-2.75 + c * 0.5, -0.85 + r * 0.52,
                                1.32), (0.42, 0.42, 0.24),
                        accent if (r + c) % 5 == 0 else white, bevel=0.04)
            box("SpaceBar", (0, 1.05, 1.32), (2.8, 0.44, 0.24), accent,
                bevel=0.04)
            cyl("Knob", (2.95, -0.95, 1.45), 0.34, 0.4, gold, seg=18)
        elif shape == "projector":
            box("ProjectorBody", (0, 0.7, 1.45), (3.2, 2.4, 1.5), main,
                bevel=0.16)
            cyl("Lens", (0, -0.65, 1.6), 0.62, 0.5, dark,
                rot=(math.pi / 2, 0, 0), seg=24)
            cyl("LensGlass", (0, -0.95, 1.6), 0.46, 0.12, accent,
                rot=(math.pi / 2, 0, 0), seg=24)
            cone("LightBeam", (0, -3.4, 1.9), 1.9, 4.6, accent,
                 rot=(-math.pi / 2, 0, 0), seg=24)
            box("Screen", (0, -5.9, 2.6), (6.4, 0.16, 4.2), white,
                bevel=0.04)
            box("ScreenImage", (0, -6.0, 2.6), (5.6, 0.06, 3.5), accent)
            for sx in (-1.2, 1.2):
                cyl("Foot", (sx, 0.7, 0.6), 0.16, 0.5, dark, seg=10)
        elif shape == "bottle":
            cyl("BottleBody", (0, 0, 2.15), 1.05, 3.3, main, seg=26)
            cyl("BottleShoulder", (0, 0, 4.05), 1.05, 0.7, main,
                r_top=0.48, seg=26)
            cyl("Cap", (0, 0, 4.65), 0.52, 0.6, accent, seg=20)
            torus("GripBand", (0, 0, 2.5), 1.07, 0.13, accent,
                  major=30, minor=8)
            torus("GripBand2", (0, 0, 1.5), 1.07, 0.13, white,
                  major=30, minor=8)
            box("Label", (0, -1.06, 2.15), (1.25, 0.06, 1.5), white)
            torus("CarryLoop", (0, 0, 5.25), 0.42, 0.09, accent,
                  rot=(0, math.pi / 2, 0), major=18, minor=7)
        elif shape == "lock":
            box("LockBody", (0, 0, 1.9), (2.5, 1.1, 3.1), main,
                bevel=0.16)
            torus("Shackle", (0, 0, 3.85), 0.95, 0.24, accent,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=24, minor=10)
            cyl("Fingerprint", (0, -0.58, 2.55), 0.52, 0.12, accent,
                rot=(math.pi / 2, 0, 0), seg=22)
            for i in range(3):
                for j in range(3):
                    cyl("KeypadDot", (-0.55 + j * 0.55, -0.58,
                                      1.75 - i * 0.5), 0.13, 0.1, white,
                        rot=(math.pi / 2, 0, 0), seg=12)
            box("StatusLight", (0, -0.58, 3.25), (1.5, 0.08, 0.18),
                accent)
        elif shape == "doorbell":
            box("DoorbellBody", (0, 0, 2.3), (1.7, 0.85, 3.6), main,
                bevel=0.18)
            cyl("CameraLens", (0, -0.46, 3.35), 0.46, 0.14, dark,
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("LensGlass", (0, -0.55, 3.35), 0.30, 0.08, accent,
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("Button", (0, -0.48, 1.75), 0.55, 0.14, accent,
                rot=(math.pi / 2, 0, 0), seg=24)
            torus("ButtonRing", (0, -0.56, 1.75), 0.55, 0.07, gold,
                  major=24, minor=7)
            box("SpeakerSlots", (0, -0.46, 0.95), (1.0, 0.06, 0.5), dark)
            box("WallPlate", (0, 0.55, 2.3), (2.3, 0.25, 4.3), white,
                bevel=0.06)
        elif shape == "humidifier":
            cyl("Tank", (0, 0, 1.9), 1.35, 2.9, main, r_top=1.05, seg=26)
            cyl("WaterLevel", (0, 0, 1.25), 1.38, 1.1, accent, seg=26)
            cyl("Lid", (0, 0, 3.55), 1.02, 0.45, white, seg=26)
            cyl("Nozzle", (0, 0, 3.95), 0.34, 0.4, accent, seg=16)
            for i in range(6):
                ball("Mist", ((i % 3 - 1) * 0.42, (i % 2 - 0.5) * 0.5,
                              4.55 + i * 0.42), 0.42 + i * 0.07, white,
                     seg=14, rings=9)
            cyl("Dial", (0, -1.28, 0.95), 0.34, 0.18, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
        elif shape == "iron":
            prism("IronBody", (0, 0, 1.35), 3.6, 2.0, 1.5, main)
            box("Soleplate", (0, 0, 0.62), (3.9, 2.2, 0.28), accent,
                bevel=0.08)
            torus("Handle", (0, 0, 2.55), 1.15, 0.20, dark,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=24, minor=9)
            cyl("WaterTank", (-0.5, 0, 1.9), 0.62, 1.7, accent,
                rot=(0, math.pi / 2, 0), seg=18)
            cyl("Dial", (0.75, 0, 2.25), 0.34, 0.3, gold, seg=16)
            for i in range(5):
                ball("Steam", (1.9 + i * 0.32, (i % 2 - 0.5) * 0.7,
                               0.85 + i * 0.3), 0.30 + i * 0.06, white,
                     seg=12, rings=8)
        elif shape == "vacuum":
            cyl("DustCup", (0.4, 0, 2.6), 0.85, 2.3, accent,
                rot=(0, 0.5, 0), seg=22)
            cyl("MotorBody", (-0.9, 0, 3.7), 0.62, 1.9, main,
                rot=(0, 1.05, 0), seg=20)
            torus("Handle", (-1.9, 0, 4.15), 0.62, 0.15, dark,
                  rot=(math.pi / 2, 0, 0), arc=200.0, major=20, minor=8)
            limb("Wand", (1.15, 0, 1.85), (2.5, 0, 0.72), 0.17, dark)
            box("FloorHead", (2.85, 0, 0.62), (1.15, 2.3, 0.42), main,
                bevel=0.1)
            cyl("BrushRoll", (3.35, 0, 0.55), 0.24, 2.0, accent,
                rot=(math.pi / 2, 0, 0), seg=16)
            ball("Battery", (-1.55, 0, 3.15), (0.55, 0.45, 0.7), gold,
                 seg=14, rings=9)
        else:  # grill
            box("GrillBody", (0, 0, 1.95), (4.4, 2.7, 0.85), main,
                bevel=0.12)
            for i in range(7):
                box("Grate", (-1.8 + i * 0.6, 0, 2.45), (0.24, 2.5, 0.14),
                    dark)
            for i in range(4):
                ball("Food", (-1.35 + i * 0.9, (i % 2 - 0.5) * 1.1, 2.72),
                     (0.42, 0.34, 0.24), accent, seg=14, rings=9)
            for sx in (-1.8, 1.8):
                for sy in (-1.0, 1.0):
                    cyl("Leg", (sx, sy, 0.95), 0.13, 1.6, dark, seg=10)
            box("LidOpen", (0, 1.85, 3.15), (4.4, 0.35, 2.4), main,
                rot=(-0.5, 0, 0), bevel=0.1)
            cyl("Dial", (1.55, -1.42, 1.95), 0.32, 0.16, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
            for i in range(4):
                ball("Smoke", ((i % 2 - 0.5) * 1.6, 0, 3.35 + i * 0.45),
                     0.36 + i * 0.08, white, seg=12, rings=8)
    elif shape.startswith("logo_"):
        _logo_base("FORGE", accent=c2)
        if shape == "logo_fox":
            ball("FoxHead", (0, 0, 3.1), (1.45, 0.55, 1.25), main,
                 seg=20, rings=14)
            cone("FoxSnout", (0, -0.35, 2.35), 0.72, 1.25, white,
                 rot=(math.pi, 0, 0), seg=16)
            for sx in (-1, 1):
                cone("FoxEar", (sx * 1.05, 0, 4.55), 0.52, 1.35, main,
                     rot=(0, sx * -0.28, 0), seg=12)
                ball("FoxEye", (sx * 0.58, -0.52, 3.35), 0.16, dark,
                     seg=10, rings=7)
            ball("FoxNose", (0, -0.62, 1.95), 0.22, dark, seg=10,
                 rings=7)
        elif shape == "logo_wing":
            for i in range(6):
                box("Feather", (-0.4 - i * 0.28, 0, 2.1 + i * 0.52),
                    (3.6 - i * 0.42, 0.34, 0.5), main if i % 2 else accent,
                    rot=(0, 0.42 - i * 0.1, 0), bevel=0.1)
            ball("WingBase", (1.35, 0, 2.0), (0.75, 0.45, 1.15), gold,
                 seg=16, rings=11)
        elif shape == "logo_flame":
            cone("FlameOuter", (0, 0, 3.2), 1.35, 3.6, main, seg=20)
            cone("FlameMid", (0.35, -0.25, 2.85), 0.92, 2.7, accent,
                 rot=(0, -0.22, 0), seg=18)
            cone("FlameCore", (-0.15, -0.4, 2.45), 0.55, 1.8, gold,
                 rot=(0, 0.18, 0), seg=16)
            torus("FlameRing", (0, 0, 1.55), 1.45, 0.16, gold,
                  major=30, minor=8)
        elif shape == "logo_tree":
            cyl("Trunk", (0, 0, 2.15), 0.34, 1.9, trunk, r_top=0.22,
                seg=14)
            for sx in (-1, 1):
                limb("Branch", (0, 0, 2.9), (sx * 1.25, 0, 3.85), 0.16,
                     trunk)
            ball("Canopy", (0, 0, 4.35), (1.85, 0.85, 1.55), main,
                 seg=22, rings=15)
            for i in range(7):
                a = i * 0.9
                ball("Fruit", (1.45 * math.cos(a), -0.72,
                               4.35 + 1.15 * math.sin(a)), 0.22, gold,
                     seg=10, rings=7)
            torus("GroundRing", (0, 0, 1.35), 1.6, 0.14, accent,
                  major=30, minor=8)
        elif shape == "logo_sun":
            ball("SunDisc", (0, 0, 3.25), (1.45, 0.5, 1.45), main,
                 seg=24, rings=16)
            ball("SunCore", (0, -0.42, 3.25), (0.95, 0.3, 0.95), accent,
                 seg=20, rings=13)
            for i in range(12):
                a = i * 0.524
                limb("SunRay", (1.65 * math.cos(a), 0,
                                3.25 + 1.65 * math.sin(a)),
                     (2.45 * math.cos(a), 0, 3.25 + 2.45 * math.sin(a)),
                     0.13, gold)
        else:  # logo_chat
            box("ChatBubble", (0, 0, 3.35), (4.3, 0.7, 2.9), main,
                bevel=0.42)
            prism("ChatTail", (-1.35, 0, 1.65), 1.15, 0.65, 1.15, main,
                  rot=(0, 0, 0.6))
            for i in range(3):
                ball("ChatDot", (-1.15 + i * 1.15, -0.42, 3.35), 0.34,
                     white, seg=14, rings=9)
            torus("ChatRing", (0, 0, 1.25), 1.9, 0.13, accent,
                  major=32, minor=8)
    elif shape in ("tiger", "bear", "wolf", "deer", "rabbit", "snake",
                   "eagle", "monkey", "parrot", "frog", "spider", "bee",
                   "ladybug", "snail"):
        if shape == "snake":
            for i in range(4):
                torus("Coil", (0, 0, 0.55 + i * 0.52), 1.85 - i * 0.34,
                      0.34, main if i % 2 else accent, major=30, minor=10)
            limb("Neck", (0.7, -0.5, 2.2), (1.25, -1.15, 3.65), 0.34,
                 main)
            ball("SnakeHead", (1.35, -1.35, 3.95), (0.62, 0.85, 0.48),
                 main, seg=16, rings=11)
            for sx in (-0.28, 0.28):
                ball("Eye", (1.35 + sx, -2.05, 4.18), 0.13, dark,
                     seg=10, rings=7)
            limb("Tongue", (1.35, -2.15, 3.85), (1.35, -2.85, 3.7),
                 0.05, accent)
        elif shape == "spider":
            ball("Abdomen", (0, 0.9, 1.65), (1.25, 1.45, 1.05), main,
                 seg=20, rings=14)
            ball("Cephalo", (0, -0.95, 1.45), (0.85, 0.8, 0.72), dark,
                 seg=18, rings=12)
            ball("Mark", (0, 0.9, 2.72), (0.5, 0.7, 0.18), accent,
                 seg=14, rings=9)
            for sx in (-1, 1):
                for i in range(4):
                    y = -1.15 + i * 0.72
                    limb("LegUpper", (sx * 0.75, y, 1.55),
                         (sx * 2.45, y - 0.35 + i * 0.22, 2.35), 0.13,
                         dark)
                    limb("LegLower", (sx * 2.45, y - 0.35 + i * 0.22,
                                      2.35),
                         (sx * 3.55, y - 0.7 + i * 0.42, 0.25), 0.10,
                         dark)
            for sx in (-0.3, 0.3):
                ball("Eye", (sx, -1.68, 1.75), 0.15, accent, seg=10,
                     rings=7)
        elif shape == "bee":
            ball("BeeBody", (0, 0, 2.3), (1.15, 1.75, 1.05), main,
                 seg=22, rings=15)
            for i, y in enumerate((-0.75, 0.05, 0.85)):
                torus("BeeStripe", (0, y, 2.3), 1.08 - abs(i - 1) * 0.18,
                      0.20, accent, rot=(math.pi / 2, 0, 0), major=26,
                      minor=9)
            ball("BeeHead", (0, -1.95, 2.55), 0.72, accent, seg=18,
                 rings=12)
            for sx in (-1, 1):
                ball("Wing", (sx * 1.35, 0.25, 3.55), (1.25, 0.72, 0.14),
                     white, seg=18, rings=12)
                limb("Antenna", (sx * 0.3, -2.35, 3.1),
                     (sx * 0.75, -2.95, 3.75), 0.06, dark)
                ball("Eye", (sx * 0.36, -2.58, 2.72), 0.17, dark,
                     seg=10, rings=7)
            cone("Sting", (0, 2.05, 2.3), 0.30, 0.85, dark,
                 rot=(math.pi / 2, 0, 0), seg=12)
            for i in range(5):
                ball("Flower", (-3.6 + i * 1.8, -2.9 + (i % 2), 0.55),
                     0.42, accent if i % 2 else gold, seg=12, rings=8)
                cyl("Stem", (-3.6 + i * 1.8, -2.9 + (i % 2), 0.25),
                    0.07, 0.5, leaf, seg=8)
        elif shape == "ladybug":
            ball("Shell", (0, 0.35, 1.55), (1.85, 2.15, 1.25), main,
                 seg=24, rings=16)
            box("ShellSplit", (0, 0.35, 2.72), (0.14, 3.6, 0.2), accent)
            ball("Head", (0, -1.95, 1.35), (0.95, 0.8, 0.75), accent,
                 seg=18, rings=12)
            for x, y, z in ((-0.95, -0.5, 2.45), (0.95, -0.5, 2.45),
                            (-1.25, 0.85, 2.25), (1.25, 0.85, 2.25),
                            (-0.7, 1.7, 2.1), (0.7, 1.7, 2.1)):
                ball("Spot", (x, y, z), 0.34, accent, seg=12, rings=8)
            for sx in (-1, 1):
                for i in range(3):
                    limb("Leg", (sx * 1.55, -1.0 + i * 1.05, 0.95),
                         (sx * 2.75, -1.45 + i * 1.25, 0.22), 0.11,
                         accent)
                limb("Antenna", (sx * 0.35, -2.55, 1.75),
                     (sx * 0.85, -3.25, 2.25), 0.06, accent)
                ball("Eye", (sx * 0.42, -2.62, 1.6), 0.17, white,
                     seg=10, rings=7)
            cyl("LeafPad", (0, 0, 0.30), 3.4, 0.22, leaf, seg=28)
        elif shape == "snail":
            ball("SnailBody", (0.55, -0.4, 0.85), (1.05, 2.5, 0.72),
                 accent, seg=20, rings=13)
            ball("SnailHead", (0.55, -2.75, 1.35), (0.72, 0.72, 0.85),
                 accent, seg=16, rings=11)
            for sx in (-0.34, 0.34):
                limb("EyeStalk", (0.55 + sx, -3.05, 1.95),
                     (0.55 + sx * 1.7, -3.45, 3.05), 0.09, accent)
                ball("Eye", (0.55 + sx * 1.7, -3.45, 3.18), 0.20, dark,
                     seg=10, rings=7)
            for i in range(4):
                torus("ShellRing", (-0.75, 0.75, 2.35), 1.65 - i * 0.36,
                      0.34 - i * 0.045, main if i % 2 else gold,
                      rot=(0, math.pi / 2, 0), major=30, minor=10)
            ball("ShellCore", (-0.75, 0.75, 2.35), (0.42, 0.55, 0.55),
                 main, seg=14, rings=9)
            for i in range(5):
                ball("Pebble", (-3.4 + i * 1.7, -3.3 + (i % 2) * 0.8,
                                0.32), 0.38, white, seg=10, rings=7)
        elif shape == "frog":
            ball("FrogBody", (0, 0.25, 1.35), (1.75, 1.65, 1.15), main,
                 seg=22, rings=15)
            ball("Belly", (0, -0.95, 1.15), (1.25, 0.75, 0.92), accent,
                 seg=18, rings=12)
            for sx in (-1, 1):
                ball("EyeBump", (sx * 0.82, -1.05, 2.55), 0.48, main,
                     seg=14, rings=9)
                ball("Eye", (sx * 0.82, -1.42, 2.68), 0.30, white,
                     seg=12, rings=8)
                ball("Pupil", (sx * 0.82, -1.68, 2.72), 0.15, dark,
                     seg=10, rings=7)
                ball("Thigh", (sx * 1.95, 0.75, 0.95), (0.72, 1.15, 0.62),
                     main, seg=16, rings=11)
                limb("FrontLeg", (sx * 1.05, -1.15, 1.05),
                     (sx * 1.45, -1.85, 0.28), 0.20, main)
                for t in range(3):
                    ball("Toe", (sx * (1.25 + t * 0.38), -2.15, 0.30),
                         0.17, accent, seg=9, rings=6)
            cyl("LilyPad", (0, 0, 0.22), 3.5, 0.2, leaf, seg=30)
            ball("Lotus", (2.7, -2.2, 0.75), 0.48, accent, seg=12,
                 rings=8)
        elif shape in ("eagle", "parrot"):
            ball("BirdBody", (0, 0, 2.15), (1.05, 1.55, 1.25), main,
                 seg=20, rings=14)
            ball("BirdHead", (0, -1.55, 3.45), 0.78, accent, seg=18,
                 rings=12)
            cone("Beak", (0, -2.45, 3.25), 0.42, 1.05, gold,
                 rot=(-math.pi / 2.3, 0, 0), seg=14)
            for sx in (-1, 1):
                box("Wing", (sx * 2.15, 0.15, 2.75), (3.3, 1.55, 0.28),
                    main, rot=(0, sx * -0.38, sx * 0.18), bevel=0.1)
                for i in range(4):
                    box("Feather", (sx * (2.6 + i * 0.42), 0.75,
                                    2.35 - i * 0.22), (1.5, 0.34, 0.16),
                        accent if i % 2 else main,
                        rot=(0, sx * -0.5, sx * 0.3), bevel=0.05)
                ball("Eye", (sx * 0.48, -2.12, 3.68), 0.15, dark,
                     seg=10, rings=7)
                limb("Leg", (sx * 0.45, -0.25, 1.15),
                     (sx * 0.55, -0.35, 0.35), 0.13, gold)
            if shape == "parrot":
                for i in range(3):
                    box("TailFeather", ((i - 1) * 0.42, 2.15, 1.35),
                        (0.36, 2.6, 0.16), accent if i == 1 else gold,
                        rot=(0.62, 0, (i - 1) * 0.16), bevel=0.05)
                cyl("Perch", (0, -0.3, 0.32), 0.17, 4.6, trunk,
                    rot=(0, math.pi / 2, 0), seg=12)
            else:
                box("Tail", (0, 1.95, 1.75), (1.7, 1.5, 0.22), accent,
                    rot=(0.5, 0, 0), bevel=0.06)
                cone("Rock", (0, 0.4, 0.45), 2.6, 1.1, dark, seg=16)
        else:
            # quadrupeds / rabbit / monkey: body, head, legs, tail, ears
            ball("Body", (0, 0.35, 1.95), (1.25, 2.0, 1.12), main,
                 seg=22, rings=15)
            ball("Belly", (0, 0.1, 1.55), (1.02, 1.65, 0.92), accent,
                 seg=18, rings=12)
            ball("Head", (0, -1.95, 2.95), (0.92, 0.92, 0.88), main,
                 seg=20, rings=14)
            ball("Muzzle", (0, -2.78, 2.68), (0.55, 0.62, 0.48), accent,
                 seg=16, rings=11)
            ball("Nose", (0, -3.38, 2.82), 0.20, dark, seg=10, rings=7)
            for sx in (-1, 1):
                ball("Eye", (sx * 0.42, -2.72, 3.28), 0.15, dark,
                     seg=10, rings=7)
                for sy in (-1.15, 1.45):
                    limb("Leg", (sx * 0.78, sy, 1.35),
                         (sx * 0.85, sy, 0.28), 0.27, main)
                    ball("Paw", (sx * 0.85, sy - 0.22, 0.30),
                         (0.34, 0.46, 0.24), accent, seg=12, rings=8)
            if shape == "tiger":
                for i in range(6):
                    torus("Stripe", (0, -1.15 + i * 0.58, 1.98), 1.22,
                          0.11, accent, rot=(math.pi / 2, 0, 0),
                          major=26, minor=7)
                for sx in (-1, 1):
                    ball("Ear", (sx * 0.72, -1.85, 3.85), 0.34, main,
                         seg=12, rings=8)
                limb("Tail", (0, 2.3, 2.35), (1.15, 3.35, 3.15), 0.17,
                     main)
            elif shape == "bear":
                for sx in (-1, 1):
                    ball("RoundEar", (sx * 0.78, -1.85, 3.88), 0.40, main,
                         seg=14, rings=9)
                    ball("InnerEar", (sx * 0.78, -2.18, 3.88), 0.22,
                         accent, seg=10, rings=7)
                ball("TailBall", (0, 2.45, 2.25), 0.42, accent, seg=12,
                     rings=8)
            elif shape == "wolf":
                for sx in (-1, 1):
                    cone("PointEar", (sx * 0.62, -1.8, 4.05), 0.34, 0.85,
                         main, rot=(0, sx * -0.2, 0), seg=12)
                limb("Tail", (0, 2.35, 2.3), (-0.85, 3.6, 1.55), 0.30,
                     main)
                ball("TailTip", (-0.9, 3.68, 1.45), 0.34, accent,
                     seg=12, rings=8)
                cone("Rock", (3.4, 2.6, 0.8), 1.5, 1.8, dark, seg=12)
                ball("Moon", (-4.4, 3.8, 5.6), 0.85, white, seg=16,
                     rings=11)
            elif shape == "deer":
                for sx in (-1, 1):
                    limb("Antler", (sx * 0.45, -1.85, 3.75),
                         (sx * 1.15, -1.65, 5.15), 0.10, trunk)
                    limb("AntlerBranch", (sx * 0.85, -1.75, 4.55),
                         (sx * 1.55, -1.95, 5.05), 0.07, trunk)
                    ball("Ear", (sx * 0.95, -1.8, 3.55), (0.42, 0.2, 0.3),
                         accent, seg=12, rings=8)
                for i in range(8):
                    ball("Spot", ((i % 2 * 2 - 1) * 1.18,
                                  -0.9 + (i // 2) * 0.75,
                                  2.35 - (i % 3) * 0.3), 0.17, accent,
                         seg=9, rings=6)
                limb("Tail", (0, 2.35, 2.4), (0, 2.95, 1.9), 0.16, accent)
            elif shape == "rabbit":
                for sx in (-1, 1):
                    ball("LongEar", (sx * 0.48, -1.8, 4.85),
                         (0.30, 0.18, 1.15), main, seg=14, rings=9)
                    ball("InnerEar", (sx * 0.48, -1.98, 4.85),
                         (0.17, 0.08, 0.88), accent, seg=12, rings=8)
                ball("TailBall", (0, 2.5, 2.1), 0.48, white, seg=14,
                     rings=9)
                cone("Carrot", (1.9, -2.7, 0.65), 0.34, 1.35, gold,
                     rot=(1.25, 0, 0.4), seg=12)
                ball("CarrotTop", (1.55, -3.35, 1.05), 0.38, leaf,
                     seg=10, rings=7)
            else:  # monkey
                for sx in (-1, 1):
                    ball("Ear", (sx * 1.02, -1.9, 3.1), 0.42, accent,
                         seg=14, rings=9)
                    limb("Arm", (sx * 1.05, -0.9, 2.35),
                         (sx * 1.95, -1.65, 0.75), 0.24, main)
                    ball("Hand", (sx * 2.0, -1.75, 0.62), 0.36, accent,
                         seg=12, rings=8)
                ball("Face", (0, -2.72, 3.05), (0.68, 0.35, 0.68), accent,
                     seg=16, rings=11)
                limb("TailA", (0, 2.35, 2.3), (1.7, 3.3, 3.1), 0.14, main)
                limb("TailB", (1.7, 3.3, 3.1), (2.35, 2.7, 4.15), 0.12,
                     main)
                ball("Banana", (-2.2, -2.6, 0.75), (0.32, 0.85, 0.32),
                     gold, seg=12, rings=8)
    elif shape in ("pond", "forest2", "cliffs", "basalt", "crystal",
                   "geothermal", "tidal", "swamp", "hill", "rock_arch"):
        if shape == "pond":
            cyl("Pond", (0, 0, 0.16), 5.6, 0.24, water, seg=34)
            for i in range(9):
                a = i * 0.7
                x, y = 3.9 * math.cos(a), 3.9 * math.sin(a)
                cyl("LilyPad", (x, y, 0.34), 0.72, 0.1, leaf, seg=16)
                if i % 2 == 0:
                    cone("Lotus", (x, y, 0.85), 0.42, 0.8, accent,
                         seg=10)
                    ball("LotusCore", (x, y, 1.3), 0.2, gold, seg=10,
                         rings=7)
            for x in (-5.6, 5.8):
                tree(x, 3.2, 1.0, trunk, leaf)
            limb("Bridge", (-4.6, -3.4, 0.75), (4.6, -3.4, 0.75), 0.3,
                 trunk)
            for i in range(7):
                cyl("BridgePost", (-4.2 + i * 1.4, -3.4, 0.45), 0.12,
                    0.9, trunk, seg=8)
        elif shape == "forest2":
            for i, (x, y, h) in enumerate(((-4.8, 2.2, 4.8),
                                           (-2.4, 3.0, 5.6),
                                           (0.2, 2.4, 5.2),
                                           (2.8, 3.1, 5.8),
                                           (5.0, 2.0, 4.6),
                                           (-3.6, -1.6, 4.2),
                                           (3.8, -1.8, 4.4))):
                cyl("Trunk", (x, y, h / 2), 0.22, h, trunk, seg=10)
                ball("Canopy", (x, y, h + 0.7), 1.25,
                     main if i % 2 else accent, seg=16, rings=11)
            box("Path", (0, -3.2, 0.08), (1.5, 5.4, 0.14), trunk)
            for i in range(12):
                ball("FallenLeaf", (-4.6 + i * 0.85, -4.4 + (i % 3),
                                    0.22), 0.34, main if i % 2 else accent,
                     seg=9, rings=6)
            cyl("Stream", (0, 4.9, 0.12), 4.6, 0.16, water, seg=26)
        elif shape == "cliffs":
            box("Sea", (0, -3.6, 0.12), (16.0, 6.4, 0.2), water)
            for i, (x, h) in enumerate(((-5.2, 5.6), (-2.6, 6.8),
                                        (0.2, 6.0), (3.0, 7.2),
                                        (5.6, 5.2))):
                box("Cliff", (x, 1.9, h / 2), (2.7, 3.6, h),
                    main if i % 2 else accent, bevel=0.12)
                box("CliffTop", (x, 1.9, h + 0.22), (2.9, 3.8, 0.4), leaf)
            for i in range(6):
                ball("Foam", (-6.0 + i * 2.4, -0.9 + (i % 2) * 0.7,
                              0.32), (0.85, 0.5, 0.18), white, seg=12,
                     rings=8)
            cyl("Lighthouse", (5.6, 1.9, 6.9), 0.55, 2.6, white, seg=16)
            cone("LighthouseRoof", (5.6, 1.9, 8.6), 0.72, 0.9, accent,
                 seg=16)
            ball("Lamp", (5.6, 1.9, 8.05), 0.34, gold, seg=12, rings=8)
        elif shape == "basalt":
            box("Sea", (0, -4.2, 0.12), (16.0, 5.2, 0.2), water)
            for i in range(26):
                x = -6.2 + (i % 9) * 1.55
                y = 0.6 + (i // 9) * 1.45
                h = 2.2 + ((i * 37) % 5) * 0.85
                cyl("BasaltColumn", (x, y, h / 2), 0.68, h,
                    main if i % 3 else accent, seg=6)
            for i in range(7):
                ball("Foam", (-6.3 + i * 2.1, -2.2 + (i % 2) * 0.8,
                              0.3), (0.8, 0.45, 0.16), white, seg=12,
                     rings=8)
            cone("Headland", (6.8, 3.4, 1.7), 2.4, 3.6, leaf, seg=16)
        elif shape == "crystal":
            cone("CaveMouth", (0, 2.6, 3.2), 5.6, 6.8, main, seg=20)
            ball("CaveDark", (0, -0.6, 2.7), (3.1, 1.6, 2.6), dark,
                 seg=18, rings=12)
            for i, (x, y, h) in enumerate(((-2.8, -1.6, 3.4),
                                           (-1.4, -2.2, 4.6),
                                           (0.2, -1.8, 5.4),
                                           (1.7, -2.3, 4.2),
                                           (3.0, -1.5, 3.1),
                                           (-3.9, -0.6, 2.4),
                                           (4.1, -0.7, 2.6))):
                cone("Crystal", (x, y, h / 2 + 0.25), 0.62, h,
                     accent if i % 2 else white,
                     rot=(0.12 * (i % 3 - 1), 0.1 * (i % 2), 0), seg=6)
            for i in range(9):
                ball("GlowStone", (-4.4 + i * 1.1, -3.9 + (i % 2) * 0.7,
                                   0.38), 0.34, accent, seg=10, rings=7)
            cyl("Pool", (0, -4.9, 0.14), 3.4, 0.2, water, seg=26)
        elif shape == "geothermal":
            for x, y, r in ((-3.4, -1.4, 2.1), (0.4, 0.9, 2.7),
                            (3.9, -1.9, 1.8), (-1.8, 3.4, 1.6)):
                cyl("MineralPool", (x, y, 0.22), r, 0.3, accent, seg=28)
                torus("MineralRim", (x, y, 0.42), r, 0.22, main,
                      major=30, minor=8)
                for i in range(3):
                    ball("Steam", (x + (i - 1) * 0.55, y,
                                   1.05 + i * 0.62), 0.5 + i * 0.16, white,
                         seg=12, rings=8)
            cone("GeyserCone", (4.6, 2.9, 1.15), 1.45, 2.3, main, seg=18)
            cyl("GeyserJet", (4.6, 2.9, 4.15), 0.34, 3.9, water, seg=14)
            ball("GeyserTop", (4.6, 2.9, 6.35), 0.72, white, seg=14,
                 rings=9)
            for x in (-6.0, 6.2):
                cone("Hill", (x, 4.2, 1.5), 2.5, 3.2, leaf, seg=16)
        elif shape == "tidal":
            box("Sea", (0, -5.0, 0.12), (16.0, 4.6, 0.2), water)
            for i, (x, y, r) in enumerate(((-4.4, -1.2, 1.9),
                                           (-0.6, 0.6, 2.4),
                                           (3.6, -1.5, 1.8),
                                           (1.4, 3.1, 1.6),
                                           (-3.8, 3.3, 1.5))):
                cyl("TidePool", (x, y, 0.24), r, 0.3, water, seg=26)
                torus("RockRim", (x, y, 0.44), r, 0.30, main,
                      major=28, minor=8)
                ball("Starfish", (x + r * 0.4, y - r * 0.3, 0.55), 0.34,
                     gold, seg=10, rings=7)
                ball("Shell", (x - r * 0.45, y + r * 0.25, 0.52), 0.28,
                     white, seg=10, rings=7)
            for i in range(8):
                cone("Rock", (-6.4 + i * 1.85, 4.9, 0.75), 0.85, 1.6,
                     main, seg=10)
        elif shape == "swamp":
            cyl("SwampWater", (0, 0, 0.14), 7.6, 0.22, water, seg=34)
            for i, (x, y, h) in enumerate(((-4.8, 2.4, 5.4),
                                           (-2.2, 3.2, 6.2),
                                           (0.6, 2.6, 5.8),
                                           (3.4, 3.3, 6.4),
                                           (5.6, 1.8, 5.0),
                                           (-3.8, -1.8, 4.6),
                                           (4.2, -2.0, 4.8))):
                cyl("CypressTrunk", (x, y, h / 2), 0.34, h, trunk,
                    r_top=0.2, seg=12)
                cone("CypressTop", (x, y, h + 1.0), 1.35, 2.6, leaf,
                     seg=16)
                for j in range(3):
                    limb("SpanishMoss", (x - 0.8 + j * 0.8, y, h - 0.4),
                         (x - 0.8 + j * 0.8, y - 0.25, h - 2.0), 0.09,
                         accent)
                cone("KneeRoot", (x + 0.85, y - 0.7, 0.55), 0.30, 1.15,
                     trunk, seg=10)
            for i in range(7):
                cyl("LilyPad", (-5.4 + i * 1.8, -3.6 + (i % 2) * 1.1,
                                0.34), 0.62, 0.1, leaf, seg=14)
            ball("Firefly", (1.8, -2.6, 2.2), 0.20, gold, seg=10,
                 rings=7)
        elif shape == "hill":
            ball("Hill", (0, 1.2, -0.6), (7.6, 5.4, 3.4), main,
                 seg=28, rings=18)
            cols = (accent, gold, white, leaf)
            for i in range(36):
                a = i * 2.399
                r = 1.2 + (i % 9) * 0.62
                x, y = r * math.cos(a), 1.2 + r * 0.72 * math.sin(a)
                z = 2.75 - r * 0.30
                cyl("Stem", (x, y, z - 0.28), 0.045, 0.55, leaf, seg=6)
                ball("Wildflower", (x, y, z), 0.24, cols[i % 4], seg=10,
                     rings=7)
            tree(-5.6, 3.4, 1.05, trunk, leaf)
            tree(5.8, 3.2, 0.95, trunk, leaf)
            box("Path", (0, -4.4, 0.10), (1.5, 4.6, 0.16), trunk)
            ball("Sun", (-5.8, 5.2, 6.4), 0.95, gold, seg=16, rings=11)
        else:  # rock_arch
            box("DesertFloor", (0, -2.6, 0.10), (15.0, 6.0, 0.18), accent)
            for sx in (-1, 1):
                box("ArchLeg", (sx * 3.6, 0.8, 2.7), (2.1, 2.6, 5.4),
                    main, bevel=0.14)
            box("ArchTop", (0, 0.8, 6.15), (9.6, 2.7, 1.9), main,
                bevel=0.16)
            torus("ArchCurve", (0, 0.8, 5.15), 3.55, 0.85, main,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=30, minor=10)
            for i in range(5):
                box("Strata", (0, -0.62, 1.4 + i * 1.25), (9.2, 0.1, 0.34),
                    accent if i % 2 else gold)
            for x in (-6.4, 6.6):
                cone("Mesa", (x, 4.2, 1.8), 2.5, 3.8, accent, seg=16)
            for i in range(6):
                ball("Boulder", (-5.8 + i * 2.3, -3.9 + (i % 2), 0.5),
                     0.55, main, seg=11, rings=8)
            ball("Sun", (5.9, 5.4, 7.2), 0.9, gold, seg=16, rings=11)
    # v25 signature detail ring: path stones + accent orbs
    for i in range(7):
        a = i * 0.897 + seed * 0.13
        ball("V25Orb", (7.4 * math.cos(a), 7.4 * math.sin(a), 0.55),
             0.30, gold if i % 2 else accent, seg=11, rings=8)


def _make_v25_builder(shape, c1, c2, seed):
    return lambda: _v25_build(shape, c1, c2, seed)


# v25 scenes (+36)
_SCENE_ROWS.extend([
    ('TEA_ROOM', 'غرفة شاي', 'غرف', 'HOME',
     _make_v25_builder('room', (0.86, 0.78, 0.66), (0.42, 0.62, 0.52), 0),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('PRAYER_ROOM', 'غرفة صلاة', 'غرف', 'HOME',
     _make_v25_builder('room', (0.88, 0.84, 0.74), (0.3, 0.52, 0.48), 1),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('WARDROBE_ROOM', 'غرفة ملابس', 'غرف', 'HOME',
     _make_v25_builder('room', (0.84, 0.8, 0.76), (0.62, 0.48, 0.62), 2),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('SERVER_ROOM', 'غرفة خوادم', 'غرف', 'HOME',
     _make_v25_builder('room', (0.3, 0.34, 0.42), (0.3, 0.85, 0.9), 3),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('SUN_ROOM', 'غرفة شمسية', 'غرف', 'HOME',
     _make_v25_builder('room', (0.94, 0.88, 0.72), (0.55, 0.78, 0.45), 4),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('MACHU_PICCHU', 'ماتشو بيتشو', 'مشاهد', 'HOME',
     _make_v25_builder('terraces', (0.55, 0.68, 0.48), (0.72, 0.66, 0.54), 5),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('NEUSCHWANSTEIN', 'قلعة نويشفانشتاين', 'مشاهد', 'HOME',
     _make_v25_builder('castle2', (0.92, 0.9, 0.86), (0.42, 0.52, 0.72), 6),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ANGKOR_WAT', 'معبد أنغكور', 'مشاهد', 'HOME',
     _make_v25_builder('temple3', (0.68, 0.62, 0.52), (0.42, 0.66, 0.52), 7),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('CHICHEN_ITZA', 'هرم تشيتشن إيتزا', 'مشاهد', 'HOME',
     _make_v25_builder('pyramid2', (0.86, 0.78, 0.62), (0.62, 0.52, 0.38), 8),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('PISA_TOWER', 'برج بيزا المائل', 'مشاهد', 'HOME',
     _make_v25_builder('lean_tower', (0.92, 0.9, 0.84), (0.55, 0.72, 0.55), 9),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ARC_TRIOMPHE', 'قوس النصر', 'مشاهد', 'HOME',
     _make_v25_builder('arch', (0.88, 0.82, 0.7), (0.79, 0.66, 0.42), 10),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ICE_HOCKEY', 'هوكي جليد', 'ألعاب', 'WORLD',
     _make_v25_builder('court_ice', (0.88, 0.94, 0.98), (0.85, 0.32, 0.3), 11),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BOXING_RING', 'حلبة ملاكمة', 'ألعاب', 'WORLD',
     _make_v25_builder('ring', (0.36, 0.42, 0.68), (0.88, 0.32, 0.3), 12),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('CLIMBING_WALL', 'جدار تسلق', 'ألعاب', 'WORLD',
     _make_v25_builder('climb', (0.72, 0.68, 0.62), (0.95, 0.55, 0.3), 13),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('LASER_TAG', 'ساحة ليزر', 'ألعاب', 'WORLD',
     _make_v25_builder('arena', (0.16, 0.18, 0.3), (0.35, 0.95, 0.85), 14),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('STAND_MIXER', 'عجانة مطبخ', 'منتجات', 'HOME',
     _make_v25_builder('mixer', (0.88, 0.36, 0.38), (0.92, 0.92, 0.94), 15),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SMART_RING', 'خاتم ذكي', 'منتجات', 'HOME',
     _make_v25_builder('ring_product', (0.79, 0.66, 0.42), (0.35, 0.85, 0.9), 16),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('GAMING_MOUSE', 'فأرة ألعاب', 'منتجات', 'HOME',
     _make_v25_builder('mouse', (0.2, 0.22, 0.3), (0.85, 0.35, 0.95), 17),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MECH_KEYBOARD', 'لوحة مفاتيح ميكانيكية', 'منتجات', 'HOME',
     _make_v25_builder('keyboard', (0.24, 0.26, 0.34), (0.95, 0.62, 0.3), 18),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('PROJECTOR', 'بروجكتور محمول', 'منتجات', 'HOME',
     _make_v25_builder('projector', (0.9, 0.9, 0.92), (0.35, 0.65, 0.95), 19),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SPORT_BOTTLE', 'زجاجة ماء رياضية', 'منتجات', 'HOME',
     _make_v25_builder('bottle', (0.3, 0.72, 0.88), (0.95, 0.55, 0.3), 20),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_FOX', 'شعار ثعلب', 'شعارات', 'FONT_DATA',
     _make_v25_builder('logo_fox', (0.94, 0.55, 0.28), (0.79, 0.66, 0.42), 21),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_WING', 'شعار جناح', 'شعارات', 'FONT_DATA',
     _make_v25_builder('logo_wing', (0.55, 0.78, 0.95), (0.79, 0.66, 0.42), 22),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_FLAME', 'شعار لهب', 'شعارات', 'FONT_DATA',
     _make_v25_builder('logo_flame', (0.97, 0.52, 0.24), (0.99, 0.8, 0.35), 23),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('TIGER', 'نمر', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('tiger', (0.95, 0.58, 0.26), (0.2, 0.18, 0.18), 24),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('BEAR', 'دب بني', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('bear', (0.52, 0.36, 0.24), (0.82, 0.68, 0.5), 25),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('WOLF', 'ذئب', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('wolf', (0.55, 0.58, 0.64), (0.88, 0.9, 0.94), 26),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('DEER', 'غزال', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('deer', (0.78, 0.58, 0.4), (0.94, 0.88, 0.76), 27),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('RABBIT', 'أرنب', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('rabbit', (0.92, 0.9, 0.92), (0.96, 0.68, 0.78), 28),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SNAKE', 'ثعبان', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('snake', (0.38, 0.68, 0.42), (0.92, 0.82, 0.45), 29),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('EAGLE', 'نسر', 'موديلات', 'MESH_UVSPHERE',
     _make_v25_builder('eagle', (0.45, 0.32, 0.22), (0.95, 0.92, 0.88), 30),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOTUS_POND', 'بركة لوتس', 'طبيعة', 'WORLD',
     _make_v25_builder('pond', (0.32, 0.68, 0.72), (0.96, 0.62, 0.78), 31),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MAPLE_FOREST', 'غابة قيقب', 'طبيعة', 'WORLD',
     _make_v25_builder('forest2', (0.92, 0.48, 0.28), (0.96, 0.72, 0.35), 32),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('COASTAL_CLIFFS', 'منحدرات ساحلية', 'طبيعة', 'WORLD',
     _make_v25_builder('cliffs', (0.72, 0.68, 0.62), (0.3, 0.62, 0.85), 33),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('BASALT_COLUMNS', 'أعمدة بازلتية', 'طبيعة', 'WORLD',
     _make_v25_builder('basalt', (0.3, 0.3, 0.34), (0.35, 0.68, 0.78), 34),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('CRYSTAL_CAVE', 'كهف كريستال', 'طبيعة', 'WORLD',
     _make_v25_builder('crystal', (0.42, 0.4, 0.52), (0.72, 0.62, 0.98), 35),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
])



def _v26_build(shape, c1, c2, seed):
    """v26 parametric scene builders: real low-poly geometry per shape."""
    main, accent, dark, white, gold = _v23_mats(
        c1, c2, glow=shape in ("arena", "logo_flame", "crystal"))
    leaf = mat("V26Leaf", (0.34, 0.62, 0.38), roughness=0.9)
    trunk = mat("V26Trunk", (0.42, 0.30, 0.20), roughness=0.95)
    water = mat("V26Water", (0.28, 0.58, 0.85), roughness=0.14)
    if shape == "room":
        _v23_room(c1, c2, seed)
        for i in range(5):
            ball("V26Decor", (-3.2 + i * 1.6, -1.9,
                                 1.15 + (i % 2) * 0.55),
                 0.34, accent if i % 2 else gold, seg=16, rings=11)
        for i in range(4):
            box("V26Shelf", (3.6, 0.4 + i * 0.75, 1.0 + i * 0.55),
                (0.28, 0.55, 0.42), accent if i % 2 else main, bevel=0.04)
        cyl("V26Rug", (0, -0.6, 0.06), 1.7, 0.08, accent, seg=28)
        return
    ground_disc(8.8, water if shape in ("pond", "tidal", "cliffs", "basalt")
                else mat("V26Ground", (0.54, 0.62, 0.50),
                         roughness=1.0), "Ground")
    if shape == "terraces":
        for i in range(6):
            box("Terrace", (0, 2.6 - i * 0.9, 0.45 + i * 0.62),
                (11.0 - i * 1.1, 1.15, 0.55 + i * 0.3),
                leaf if i % 2 else main, bevel=0.05)
        for i, x in enumerate((-3.4, -1.2, 1.0, 3.2)):
            box("StoneHouse", (x, 1.9, 3.6), (1.5, 1.3, 1.1), accent,
                bevel=0.04)
            prism("ThatchedRoof", (x, 1.9, 4.55), 1.8, 1.6, 0.8, trunk)
        cone("Peak", (-5.2, 3.6, 3.4), 2.6, 6.8, leaf, seg=18)
        cone("Peak2", (5.4, 3.8, 3.0), 2.3, 6.0, leaf, seg=18)
    elif shape == "castle2":
        box("Keep", (0, 0.8, 2.2), (4.6, 3.2, 4.4), main, bevel=0.08)
        prism("KeepRoof", (0, 0.8, 5.0), 5.0, 3.6, 1.4, accent)
        for x, y, h in ((-2.9, -0.4, 6.4), (2.9, -0.4, 5.6),
                        (-2.9, 2.0, 5.2), (2.9, 2.0, 6.9), (0, 0.8, 7.6)):
            cyl("Tower", (x, y, h / 2), 0.72, h, white, seg=18)
            cone("Spire", (x, y, h + 1.0), 0.95, 2.0, accent, seg=18)
            ball("SpireTip", (x, y, h + 2.1), 0.16, gold, seg=12, rings=8)
        for i in range(5):
            box("Window", (-1.6 + i * 0.8, -0.85, 2.6), (0.42, 0.08, 0.8),
                dark)
        box("Gate", (0, -0.9, 0.9), (1.1, 0.12, 1.8), trunk)
        cone("Hill", (0, 1.2, 0.4), 6.4, 1.2, leaf, seg=24)
    elif shape == "temple3":
        for i in range(4):
            box("Tier", (0, 0.6, 0.5 + i * 0.85),
                (9.5 - i * 1.7, 6.5 - i * 1.1, 0.8), main, bevel=0.05)
        for x, y, h in ((0, 0.6, 6.2), (-2.8, -0.6, 4.6), (2.8, -0.6, 4.6),
                        (-2.8, 1.8, 4.6), (2.8, 1.8, 4.6)):
            cyl("LotusTower", (x, y, h / 2 + 1.2), 0.85, h, accent,
                r_top=0.28, seg=16)
            cone("TowerTip", (x, y, h + 1.7), 0.34, 1.0, gold, seg=12)
        box("Causeway", (0, -4.6, 0.28), (2.2, 4.6, 0.4), accent)
        for sx in (-1, 1):
            for i in range(4):
                ball("Naga", (sx * 1.35, -6.2 + i * 1.15, 0.75), 0.30,
                     leaf, seg=12, rings=8)
        box("Moat", (0, -7.4, 0.10), (13.0, 1.8, 0.16), water)
    elif shape == "pyramid2":
        for i in range(7):
            box("Step", (0, 0.4, 0.42 + i * 0.72),
                (9.6 - i * 1.15, 9.6 - i * 1.15, 0.72), main, bevel=0.03)
        box("Shrine", (0, 0.4, 5.9), (2.2, 2.2, 1.3), accent, bevel=0.05)
        box("Stair", (0, -3.4, 2.4), (1.7, 5.6, 0.35), white,
            rot=(-0.72, 0, 0))
        for sx in (-1, 1):
            box("SerpentHead", (sx * 1.25, -5.9, 0.55), (0.8, 1.1, 0.8),
                accent, bevel=0.08)
            cone("SerpentCrest", (sx * 1.25, -5.9, 1.25), 0.42, 0.7,
                 gold, seg=10)
        for x in (-4.6, 4.6):
            tree(x, 3.4, 1.0, trunk, leaf)
    elif shape == "lean_tower":
        cyl("Base", (0, 0.4, 0.35), 2.5, 0.7, accent, seg=28)
        for i in range(7):
            cyl("Gallery", (i * 0.16, 0.4, 1.25 + i * 0.92), 1.55, 0.86,
                white if i % 2 else main, seg=24)
            torus("GalleryRing", (i * 0.16, 0.4, 1.68 + i * 0.92),
                  1.58, 0.10, accent, major=28, minor=8)
            for j in range(8):
                a = j * 0.785
                cyl("Column", (i * 0.16 + 1.42 * math.cos(a),
                               0.4 + 1.42 * math.sin(a),
                               1.25 + i * 0.92), 0.09, 0.8, white, seg=8)
        cyl("BellTop", (1.25, 0.4, 7.9), 1.15, 1.1, white, seg=24)
        cone("BellRoof", (1.25, 0.4, 8.85), 1.3, 0.9, accent, seg=24)
        box("CathedralSide", (-4.6, 1.6, 1.5), (3.4, 2.6, 3.0), main,
            bevel=0.06)
        prism("CathedralRoof", (-4.6, 1.6, 3.6), 3.8, 3.0, 1.2, accent)
    elif shape == "arch":
        for sx in (-1, 1):
            box("Pillar", (sx * 2.5, 0.4, 2.6), (2.2, 2.6, 5.2), main,
                bevel=0.06)
            box("Relief", (sx * 2.5, -0.95, 2.8), (1.5, 0.1, 3.2), accent)
        box("Attic", (0, 0.4, 6.1), (7.4, 2.8, 1.9), main, bevel=0.06)
        box("Cornice", (0, 0.4, 7.25), (7.9, 3.1, 0.45), accent)
        cyl("Vault", (0, 0.4, 4.4), 1.55, 2.7, dark,
            rot=(math.pi / 2, 0, 0), seg=24)
        box("Avenue", (0, -4.8, 0.08), (5.4, 6.4, 0.14), dark)
        for i in range(5):
            box("Dash", (0, -7.2 + i * 1.3, 0.18), (0.22, 0.7, 0.04),
                white)
        for x in (-4.8, 4.8):
            tree(x, -2.6, 0.9, trunk, leaf)
    elif shape == "palace":
        box("PalaceWall", (0, 1.2, 2.0), (10.5, 2.4, 4.0), main,
            bevel=0.06)
        box("TowerL", (-5.6, 1.2, 3.0), (2.0, 2.6, 6.0), accent,
            bevel=0.06)
        box("TowerR", (5.6, 1.2, 2.6), (2.0, 2.6, 5.2), accent,
            bevel=0.06)
        prism("TowerRoofL", (-5.6, 1.2, 6.5), 2.4, 3.0, 1.1, leaf)
        prism("TowerRoofR", (5.6, 1.2, 5.7), 2.4, 3.0, 1.1, leaf)
        for i in range(7):
            x = -4.2 + i * 1.4
            cyl("ArchCol", (x, -0.15, 1.5), 0.16, 3.0, white, seg=10)
            torus("HorseshoeArch", (x + 0.7, -0.15, 3.1), 0.62, 0.13,
                  accent, rot=(math.pi / 2, 0, 0), major=20, minor=8)
        box("Pool", (0, -3.4, 0.14), (6.4, 3.2, 0.22), water)
        for x in (-4.4, 4.4):
            tree(x, -3.2, 0.95, trunk, leaf, pine=True)
    elif shape == "mosque2":
        box("PrayerHall", (0, 0.8, 1.9), (7.6, 5.2, 3.8), main,
            bevel=0.08)
        ball("MainDome", (0, 0.8, 4.9), (2.7, 2.7, 2.2), accent,
             seg=24, rings=16)
        cone("DomeTip", (0, 0.8, 7.4), 0.22, 1.1, gold, seg=10)
        for x, y in ((-3.1, -0.9), (3.1, -0.9), (-3.1, 2.5), (3.1, 2.5)):
            ball("HalfDome", (x, y, 4.0), (1.35, 1.35, 1.05), accent,
                 seg=18, rings=12)
        for x, y in ((-5.4, -1.6), (5.4, -1.6), (-5.4, 3.2), (5.4, 3.2),
                     (-6.6, 0.8), (6.6, 0.8)):
            cyl("Minaret", (x, y, 4.4), 0.34, 8.8, white, seg=14)
            cyl("Balcony", (x, y, 6.6), 0.58, 0.35, accent, seg=14)
            cone("MinaretCap", (x, y, 9.5), 0.55, 1.5, accent, seg=14)
        for i in range(6):
            box("Window", (-3.0 + i * 1.2, -1.85, 2.0), (0.6, 0.08, 1.5),
                dark)
    elif shape == "bridge2":
        box("Canal", (0, 0, 0.08), (16.0, 5.6, 0.14), water)
        box("DeckArch", (0, 0, 2.0), (11.5, 2.6, 0.7), main, bevel=0.08)
        for i in range(7):
            box("Step", (-4.8 + i * 1.6, 0, 2.45 + 0.55 *
                         (1 - abs(i - 3) / 3.2)), (1.5, 2.7, 0.32), accent)
        box("ShopRow", (0, 0.9, 3.9), (5.6, 1.1, 1.7), white, bevel=0.05)
        prism("ShopRoof", (0, 0.9, 5.15), 6.0, 1.5, 0.8, accent)
        for i in range(5):
            box("ArchOpening", (-2.2 + i * 1.1, 0.3, 3.9),
                (0.62, 0.08, 1.15), dark)
        for x, c in ((-6.4, accent), (6.4, leaf)):
            box("CanalHouse", (x, 3.4, 2.1), (3.0, 2.2, 4.2), c,
                bevel=0.05)
            prism("HouseRoof", (x, 3.4, 4.7), 3.4, 2.6, 1.0, trunk)
        limb("Gondola", (-3.4, -1.8, 0.45), (1.8, -1.8, 0.45), 0.34,
             dark)
        ball("GondolaSeat", (-0.8, -1.8, 0.75), (0.8, 0.4, 0.3), accent,
             seg=14, rings=9)
    elif shape == "cathedral":
        box("Nave", (0, 1.4, 2.4), (6.8, 4.6, 4.8), main, bevel=0.06)
        prism("NaveRoof", (0, 1.4, 5.6), 7.2, 5.0, 1.7, accent)
        for sx in (-1, 1):
            box("Tower", (sx * 2.5, -1.2, 3.9), (2.2, 1.8, 7.8), main,
                bevel=0.06)
            box("TowerWindow", (sx * 2.5, -2.15, 6.2), (0.8, 0.08, 2.2),
                dark)
            box("TowerTop", (sx * 2.5, -1.2, 8.0), (2.5, 2.1, 0.4),
                accent)
        cyl("RoseWindow", (0, -1.15, 5.4), 1.05, 0.14, accent,
            rot=(math.pi / 2, 0, 0), seg=28)
        torus("RoseRing", (0, -1.25, 5.4), 1.05, 0.12, gold,
              major=28, minor=8)
        for i in range(3):
            box("Portal", (-2.2 + i * 2.2, -1.15, 1.35),
                (1.15, 0.12, 2.7), dark)
            cone("PortalGable", (-2.2 + i * 2.2, -1.15, 3.15), 0.72,
                 0.9, accent, seg=4)
        cyl("Spire", (0, 2.4, 7.6), 0.16, 3.2, accent, r_top=0.02,
            seg=10)
        box("River", (0, -5.2, 0.08), (14.0, 3.4, 0.14), water)
    elif shape == "gate":
        box("Base", (0, 0.4, 0.35), (10.5, 3.0, 0.7), accent)
        for i in range(6):
            x = -4.4 + i * 1.76
            cyl("Column", (x, 0.4, 3.1), 0.52, 4.8, main, seg=18)
            box("Capital", (x, 0.4, 5.65), (1.15, 1.15, 0.35), accent)
        box("Entablature", (0, 0.4, 6.35), (10.8, 2.9, 1.15), main,
            bevel=0.05)
        box("QuadrigaBase", (0, 0.4, 7.25), (4.6, 2.0, 0.65), accent)
        for i in range(4):
            x = -1.5 + i * 1.0
            ball("Horse", (x, 0.2, 8.15), (0.42, 0.85, 0.5), leaf,
                 seg=14, rings=9)
            ball("HorseHead", (x, -0.75, 8.6), 0.30, leaf, seg=12,
                 rings=8)
            for sx in (-0.22, 0.22):
                limb("HorseLeg", (x + sx, 0.2, 7.85), (x + sx, 0.2, 7.0),
                     0.09, leaf)
        ball("Victory", (0, 1.15, 8.9), (0.42, 0.36, 0.85), leaf,
             seg=14, rings=9)
        limb("Staff", (0.45, 1.0, 8.4), (0.45, 1.0, 10.1), 0.06, gold)
        ball("Wreath", (0.45, 1.0, 10.25), 0.30, gold, seg=12, rings=8)
    elif shape == "acropolis":
        cone("RockHill", (0, 0.8, 1.5), 7.2, 3.4, accent, seg=22)
        box("Platform", (0, 0.8, 3.35), (9.6, 5.6, 0.55), main)
        for i in range(8):
            x = -4.2 + i * 1.2
            cyl("ColumnF", (x, -1.5, 5.35), 0.34, 3.5, white, seg=14)
            cyl("ColumnB", (x, 3.1, 5.35), 0.34, 3.5, white, seg=14)
        for y in (-0.2, 1.1, 2.4):
            cyl("ColumnS", (-4.2, y, 5.35), 0.34, 3.5, white, seg=14)
            cyl("ColumnS2", (4.2, y, 5.35), 0.34, 3.5, white, seg=14)
        box("Cella", (0, 0.8, 5.3), (6.6, 3.4, 3.3), main, bevel=0.05)
        box("Architrave", (0, 0.8, 7.35), (9.8, 5.8, 0.5), accent)
        prism("Pediment", (0, -1.5, 8.15), 9.8, 0.7, 1.15, white)
        prism("PedimentB", (0, 3.1, 8.15), 9.8, 0.7, 1.15, white)
        box("Propylaea", (-5.6, -2.8, 2.2), (2.6, 1.8, 2.2), main,
            bevel=0.05)
        for x in (-5.8, 5.8):
            tree(x, -3.4, 0.9, trunk, leaf)
    elif shape in ("court_ice", "court_net", "court_goal", "baseball",
                   "rugby"):
        box("Court", (0, 0, 0.14), (12.5, 7.6, 0.26), main, bevel=0.05)
        for x in (-5.6, 0, 5.6):
            box("Line", (x, 0, 0.30), (0.16, 7.2, 0.05), white)
        torus("CenterCircle", (0, 0, 0.31), 1.5, 0.07, accent,
              major=32, minor=6)
        if shape == "court_ice":
            for sx in (-1, 1):
                box("Goal", (sx * 5.2, 0, 0.75), (0.5, 1.9, 1.1), accent)
                ball("Player", (sx * 2.6, sx * 1.2, 1.0),
                     (0.45, 0.4, 0.75), accent, seg=14, rings=9)
                limb("Stick", (sx * 2.6, sx * 1.2, 0.8),
                     (sx * 1.7, sx * 0.6, 0.32), 0.06, trunk)
            cyl("Puck", (0.8, -0.5, 0.36), 0.24, 0.14, dark, seg=14)
        elif shape == "court_net":
            box("Net", (0, 0, 1.05), (0.08, 7.4, 1.15), white)
            for sy in (-3.7, 3.7):
                cyl("Post", (0, sy, 1.05), 0.09, 2.1, dark, seg=10)
            ball("Shuttle", (2.4, -1.4, 2.1), 0.30, white, seg=12,
                 rings=8)
            cone("ShuttleSkirt", (2.4, -1.4, 1.78), 0.42, 0.5, accent,
                 seg=12)
            for sx in (-1, 1):
                torus("Racket", (sx * 3.4, sx * 1.4, 1.5), 0.62, 0.07,
                      accent, rot=(0, math.pi / 2, 0), major=22, minor=6)
                limb("RacketHandle", (sx * 3.4, sx * 1.4, 0.9),
                     (sx * 3.4, sx * 1.4, 0.35), 0.06, trunk)
        elif shape == "court_goal":
            for sx in (-1, 1):
                box("GoalFrame", (sx * 5.7, 0, 1.25), (0.22, 3.4, 2.2),
                    white)
                box("GoalMouth", (sx * 5.55, 0, 1.15), (0.1, 2.9, 1.8),
                    dark)
                ball("Keeper", (sx * 4.9, 0, 1.0), (0.45, 0.42, 0.8),
                     accent, seg=14, rings=9)
            ball("Ball", (1.6, -0.8, 0.62), 0.42, accent, seg=16,
                 rings=11)
        elif shape == "baseball":
            prism("Diamond", (0, -1.2, 0.34), 6.4, 6.4, 0.18, accent,
                  rot=(0, 0, 0.785))
            cyl("Mound", (0, -0.4, 0.5), 0.85, 0.35, accent, seg=18)
            for x, y in ((0, -3.6), (-2.6, -1.2), (0, 1.4), (2.6, -1.2)):
                box("Base", (x, y, 0.48), (0.55, 0.55, 0.16), white)
            ball("Pitcher", (0, -0.4, 1.35), (0.42, 0.4, 0.72), white,
                 seg=14, rings=9)
            ball("Ball", (0.7, -1.8, 1.5), 0.20, white, seg=12, rings=8)
            box("OutfieldWall", (0, 4.4, 0.9), (12.0, 0.4, 1.5), leaf)
        else:
            for sx in (-1, 1):
                for sy in (-0.85, 0.85):
                    cyl("GoalPost", (sx * 5.8, sy, 2.2), 0.11, 4.4, white,
                        seg=10)
                cyl("Crossbar", (sx * 5.8, 0, 2.5), 0.11, 1.9, white,
                    rot=(math.pi / 2, 0, 0), seg=10)
            ball("RugbyBall", (1.4, -0.7, 0.62), (0.62, 0.4, 0.4), accent,
                 seg=16, rings=11)
            for i in range(5):
                ball("Player", (-3.6 + i * 1.8, 1.9 - (i % 2) * 1.1, 1.0),
                     (0.45, 0.42, 0.78), accent if i % 2 else white,
                     seg=14, rings=9)
    elif shape == "ring":
        box("Canvas", (0, 0, 0.75), (8.6, 8.6, 0.5), main, bevel=0.06)
        box("Apron", (0, 0, 0.32), (9.6, 9.6, 0.4), accent)
        for sx in (-1, 1):
            for sy in (-1, 1):
                cyl("CornerPost", (sx * 4.1, sy * 4.1, 2.1), 0.16, 2.7,
                    accent if sx * sy > 0 else white, seg=12)
        for level in (1.55, 2.15, 2.75):
            for sy in (-4.1, 4.1):
                limb("Rope", (-4.1, sy, level), (4.1, sy, level), 0.055,
                     accent)
            for sx in (-4.1, 4.1):
                limb("RopeS", (sx, -4.1, level), (sx, 4.1, level), 0.055,
                     white)
        for sx, m in ((-1.6, accent), (1.6, white)):
            ball("Boxer", (sx, 0, 1.95), (0.55, 0.48, 0.95), m, seg=16,
                 rings=11)
            ball("Head", (sx, 0, 3.25), 0.42, white, seg=14, rings=9)
            for sy in (-0.55, 0.55):
                ball("Glove", (sx * 0.55, sy, 2.55), 0.34, accent,
                     seg=12, rings=8)
    elif shape == "climb":
        box("Wall", (0, 1.4, 3.4), (8.6, 0.7, 6.8), main, bevel=0.06)
        box("WallTop", (0, 1.0, 7.05), (8.6, 1.5, 0.5), accent)
        cols = (accent, gold, leaf, white)
        for i in range(28):
            x = -3.8 + (i % 7) * 1.27 + (0.3 if (i // 7) % 2 else -0.2)
            z = 0.9 + (i // 7) * 1.55
            ball("Hold", (x, 0.92, z), 0.24, cols[i % 4], seg=10,
                 rings=7)
        box("Mat", (0, -1.8, 0.22), (8.8, 4.6, 0.4), accent, bevel=0.06)
        ball("Climber", (0.8, 0.55, 3.6), (0.5, 0.42, 0.9), accent,
             seg=14, rings=9)
        ball("ClimberHead", (0.8, 0.55, 4.85), 0.38, white, seg=12,
             rings=8)
        limb("ArmUp", (0.55, 0.6, 4.2), (-0.4, 0.9, 5.4), 0.13, accent)
        limb("LegDown", (0.65, 0.6, 2.9), (0.1, 0.9, 1.9), 0.15, dark)
    elif shape == "arena":
        box("Floor", (0, 0, 0.16), (12.5, 8.6, 0.3), main, bevel=0.05)
        for i in range(6):
            x = -5.0 + i * 2.0
            box("Barrier", (x, -1.8 + (i % 2) * 3.4, 1.0),
                (1.5, 0.5, 1.7), dark, bevel=0.06)
            box("GlowStrip", (x, -2.08 + (i % 2) * 3.4, 1.85),
                (1.5, 0.08, 0.16), accent)
        for sx in (-1, 1):
            ball("Player", (sx * 4.2, sx * 2.2, 1.15), (0.48, 0.44, 0.85),
                 accent, seg=14, rings=9)
            limb("LaserGun", (sx * 4.2, sx * 2.2, 1.5),
                 (sx * 3.2, sx * 1.7, 1.5), 0.09, gold)
            limb("LaserBeam", (sx * 3.2, sx * 1.7, 1.5),
                 (-sx * 1.2, -sx * 0.4, 1.5), 0.035, accent)
        for i in range(8):
            ball("GlowOrb", (-5.4 + i * 1.55, 4.0, 2.6), 0.20, accent,
                 seg=10, rings=7)
    elif shape in ("mixer", "ring_product", "mouse", "keyboard",
                   "projector", "bottle", "lock", "doorbell",
                   "humidifier", "iron", "vacuum", "grill"):
        _podium(3.1)
        if shape == "mixer":
            box("Base", (0, 0, 0.75), (2.6, 1.7, 0.7), main, bevel=0.12)
            cyl("Column", (-0.95, 0, 2.0), 0.42, 2.2, main, seg=18)
            box("HeadArm", (0.1, 0, 3.15), (2.7, 1.15, 0.85), main,
                bevel=0.14)
            cyl("Bowl", (0.75, 0, 1.55), 1.0, 1.05, accent, r_top=1.18,
                seg=24)
            cyl("Beater", (0.75, 0, 2.45), 0.09, 1.0, dark, seg=10)
            torus("BowlHandle", (1.95, 0, 1.6), 0.42, 0.09, accent,
                  rot=(0, math.pi / 2, 0), major=18, minor=7)
            cyl("Dial", (-1.35, -0.62, 3.15), 0.30, 0.18, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
        elif shape == "ring_product":
            torus("RingBand", (0, 0, 2.1), 1.55, 0.34, main,
                  rot=(math.pi / 2.6, 0, 0), major=36, minor=14)
            ball("SensorGem", (0, -1.15, 3.35), (0.62, 0.42, 0.5), accent,
                 seg=18, rings=12)
            for i in range(6):
                a = i * 1.047
                ball("SensorDot", (1.55 * math.cos(a), -0.55,
                                   2.1 + 1.55 * math.sin(a) * 0.72),
                     0.14, accent, seg=10, rings=7)
            cyl("Charger", (0, 0, 0.62), 1.5, 0.5, dark, seg=28)
        elif shape == "mouse":
            ball("MouseBody", (0, 0, 1.25), (1.55, 2.25, 0.95), main,
                 seg=24, rings=16)
            box("ClickSplit", (0, -1.55, 1.95), (0.1, 1.3, 0.22), dark)
            cyl("Wheel", (0, -1.45, 2.15), 0.34, 0.24, accent,
                rot=(0, math.pi / 2, 0), seg=18)
            torus("GlowRing", (0, 0.4, 1.05), 1.35, 0.09, accent,
                  major=30, minor=7)
            for sx in (-1, 1):
                box("SideButton", (sx * 1.5, -0.7, 1.35), (0.14, 0.8, 0.3),
                    accent, bevel=0.05)
            box("MousePad", (0, 0, 0.48), (4.6, 5.6, 0.14), dark,
                bevel=0.06)
        elif shape == "keyboard":
            box("KeyboardBase", (0, 0, 0.95), (6.4, 2.5, 0.5), main,
                bevel=0.1)
            for r in range(4):
                for c in range(12):
                    box("Key", (-2.75 + c * 0.5, -0.85 + r * 0.52,
                                1.32), (0.42, 0.42, 0.24),
                        accent if (r + c) % 5 == 0 else white, bevel=0.04)
            box("SpaceBar", (0, 1.05, 1.32), (2.8, 0.44, 0.24), accent,
                bevel=0.04)
            cyl("Knob", (2.95, -0.95, 1.45), 0.34, 0.4, gold, seg=18)
        elif shape == "projector":
            box("ProjectorBody", (0, 0.7, 1.45), (3.2, 2.4, 1.5), main,
                bevel=0.16)
            cyl("Lens", (0, -0.65, 1.6), 0.62, 0.5, dark,
                rot=(math.pi / 2, 0, 0), seg=24)
            cyl("LensGlass", (0, -0.95, 1.6), 0.46, 0.12, accent,
                rot=(math.pi / 2, 0, 0), seg=24)
            cone("LightBeam", (0, -3.4, 1.9), 1.9, 4.6, accent,
                 rot=(-math.pi / 2, 0, 0), seg=24)
            box("Screen", (0, -5.9, 2.6), (6.4, 0.16, 4.2), white,
                bevel=0.04)
            box("ScreenImage", (0, -6.0, 2.6), (5.6, 0.06, 3.5), accent)
            for sx in (-1.2, 1.2):
                cyl("Foot", (sx, 0.7, 0.6), 0.16, 0.5, dark, seg=10)
        elif shape == "bottle":
            cyl("BottleBody", (0, 0, 2.15), 1.05, 3.3, main, seg=26)
            cyl("BottleShoulder", (0, 0, 4.05), 1.05, 0.7, main,
                r_top=0.48, seg=26)
            cyl("Cap", (0, 0, 4.65), 0.52, 0.6, accent, seg=20)
            torus("GripBand", (0, 0, 2.5), 1.07, 0.13, accent,
                  major=30, minor=8)
            torus("GripBand2", (0, 0, 1.5), 1.07, 0.13, white,
                  major=30, minor=8)
            box("Label", (0, -1.06, 2.15), (1.25, 0.06, 1.5), white)
            torus("CarryLoop", (0, 0, 5.25), 0.42, 0.09, accent,
                  rot=(0, math.pi / 2, 0), major=18, minor=7)
        elif shape == "lock":
            box("LockBody", (0, 0, 1.9), (2.5, 1.1, 3.1), main,
                bevel=0.16)
            torus("Shackle", (0, 0, 3.85), 0.95, 0.24, accent,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=24, minor=10)
            cyl("Fingerprint", (0, -0.58, 2.55), 0.52, 0.12, accent,
                rot=(math.pi / 2, 0, 0), seg=22)
            for i in range(3):
                for j in range(3):
                    cyl("KeypadDot", (-0.55 + j * 0.55, -0.58,
                                      1.75 - i * 0.5), 0.13, 0.1, white,
                        rot=(math.pi / 2, 0, 0), seg=12)
            box("StatusLight", (0, -0.58, 3.25), (1.5, 0.08, 0.18),
                accent)
        elif shape == "doorbell":
            box("DoorbellBody", (0, 0, 2.3), (1.7, 0.85, 3.6), main,
                bevel=0.18)
            cyl("CameraLens", (0, -0.46, 3.35), 0.46, 0.14, dark,
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("LensGlass", (0, -0.55, 3.35), 0.30, 0.08, accent,
                rot=(math.pi / 2, 0, 0), seg=22)
            cyl("Button", (0, -0.48, 1.75), 0.55, 0.14, accent,
                rot=(math.pi / 2, 0, 0), seg=24)
            torus("ButtonRing", (0, -0.56, 1.75), 0.55, 0.07, gold,
                  major=24, minor=7)
            box("SpeakerSlots", (0, -0.46, 0.95), (1.0, 0.06, 0.5), dark)
            box("WallPlate", (0, 0.55, 2.3), (2.3, 0.25, 4.3), white,
                bevel=0.06)
        elif shape == "humidifier":
            cyl("Tank", (0, 0, 1.9), 1.35, 2.9, main, r_top=1.05, seg=26)
            cyl("WaterLevel", (0, 0, 1.25), 1.38, 1.1, accent, seg=26)
            cyl("Lid", (0, 0, 3.55), 1.02, 0.45, white, seg=26)
            cyl("Nozzle", (0, 0, 3.95), 0.34, 0.4, accent, seg=16)
            for i in range(6):
                ball("Mist", ((i % 3 - 1) * 0.42, (i % 2 - 0.5) * 0.5,
                              4.55 + i * 0.42), 0.42 + i * 0.07, white,
                     seg=14, rings=9)
            cyl("Dial", (0, -1.28, 0.95), 0.34, 0.18, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
        elif shape == "iron":
            prism("IronBody", (0, 0, 1.35), 3.6, 2.0, 1.5, main)
            box("Soleplate", (0, 0, 0.62), (3.9, 2.2, 0.28), accent,
                bevel=0.08)
            torus("Handle", (0, 0, 2.55), 1.15, 0.20, dark,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=24, minor=9)
            cyl("WaterTank", (-0.5, 0, 1.9), 0.62, 1.7, accent,
                rot=(0, math.pi / 2, 0), seg=18)
            cyl("Dial", (0.75, 0, 2.25), 0.34, 0.3, gold, seg=16)
            for i in range(5):
                ball("Steam", (1.9 + i * 0.32, (i % 2 - 0.5) * 0.7,
                               0.85 + i * 0.3), 0.30 + i * 0.06, white,
                     seg=12, rings=8)
        elif shape == "vacuum":
            cyl("DustCup", (0.4, 0, 2.6), 0.85, 2.3, accent,
                rot=(0, 0.5, 0), seg=22)
            cyl("MotorBody", (-0.9, 0, 3.7), 0.62, 1.9, main,
                rot=(0, 1.05, 0), seg=20)
            torus("Handle", (-1.9, 0, 4.15), 0.62, 0.15, dark,
                  rot=(math.pi / 2, 0, 0), arc=200.0, major=20, minor=8)
            limb("Wand", (1.15, 0, 1.85), (2.5, 0, 0.72), 0.17, dark)
            box("FloorHead", (2.85, 0, 0.62), (1.15, 2.3, 0.42), main,
                bevel=0.1)
            cyl("BrushRoll", (3.35, 0, 0.55), 0.24, 2.0, accent,
                rot=(math.pi / 2, 0, 0), seg=16)
            ball("Battery", (-1.55, 0, 3.15), (0.55, 0.45, 0.7), gold,
                 seg=14, rings=9)
        else:  # grill
            box("GrillBody", (0, 0, 1.95), (4.4, 2.7, 0.85), main,
                bevel=0.12)
            for i in range(7):
                box("Grate", (-1.8 + i * 0.6, 0, 2.45), (0.24, 2.5, 0.14),
                    dark)
            for i in range(4):
                ball("Food", (-1.35 + i * 0.9, (i % 2 - 0.5) * 1.1, 2.72),
                     (0.42, 0.34, 0.24), accent, seg=14, rings=9)
            for sx in (-1.8, 1.8):
                for sy in (-1.0, 1.0):
                    cyl("Leg", (sx, sy, 0.95), 0.13, 1.6, dark, seg=10)
            box("LidOpen", (0, 1.85, 3.15), (4.4, 0.35, 2.4), main,
                rot=(-0.5, 0, 0), bevel=0.1)
            cyl("Dial", (1.55, -1.42, 1.95), 0.32, 0.16, gold,
                rot=(math.pi / 2, 0, 0), seg=16)
            for i in range(4):
                ball("Smoke", ((i % 2 - 0.5) * 1.6, 0, 3.35 + i * 0.45),
                     0.36 + i * 0.08, white, seg=12, rings=8)
    elif shape.startswith("logo_"):
        _logo_base("FORGE", accent=c2)
        if shape == "logo_fox":
            ball("FoxHead", (0, 0, 3.1), (1.45, 0.55, 1.25), main,
                 seg=20, rings=14)
            cone("FoxSnout", (0, -0.35, 2.35), 0.72, 1.25, white,
                 rot=(math.pi, 0, 0), seg=16)
            for sx in (-1, 1):
                cone("FoxEar", (sx * 1.05, 0, 4.55), 0.52, 1.35, main,
                     rot=(0, sx * -0.28, 0), seg=12)
                ball("FoxEye", (sx * 0.58, -0.52, 3.35), 0.16, dark,
                     seg=10, rings=7)
            ball("FoxNose", (0, -0.62, 1.95), 0.22, dark, seg=10,
                 rings=7)
        elif shape == "logo_wing":
            for i in range(6):
                box("Feather", (-0.4 - i * 0.28, 0, 2.1 + i * 0.52),
                    (3.6 - i * 0.42, 0.34, 0.5), main if i % 2 else accent,
                    rot=(0, 0.42 - i * 0.1, 0), bevel=0.1)
            ball("WingBase", (1.35, 0, 2.0), (0.75, 0.45, 1.15), gold,
                 seg=16, rings=11)
        elif shape == "logo_flame":
            cone("FlameOuter", (0, 0, 3.2), 1.35, 3.6, main, seg=20)
            cone("FlameMid", (0.35, -0.25, 2.85), 0.92, 2.7, accent,
                 rot=(0, -0.22, 0), seg=18)
            cone("FlameCore", (-0.15, -0.4, 2.45), 0.55, 1.8, gold,
                 rot=(0, 0.18, 0), seg=16)
            torus("FlameRing", (0, 0, 1.55), 1.45, 0.16, gold,
                  major=30, minor=8)
        elif shape == "logo_tree":
            cyl("Trunk", (0, 0, 2.15), 0.34, 1.9, trunk, r_top=0.22,
                seg=14)
            for sx in (-1, 1):
                limb("Branch", (0, 0, 2.9), (sx * 1.25, 0, 3.85), 0.16,
                     trunk)
            ball("Canopy", (0, 0, 4.35), (1.85, 0.85, 1.55), main,
                 seg=22, rings=15)
            for i in range(7):
                a = i * 0.9
                ball("Fruit", (1.45 * math.cos(a), -0.72,
                               4.35 + 1.15 * math.sin(a)), 0.22, gold,
                     seg=10, rings=7)
            torus("GroundRing", (0, 0, 1.35), 1.6, 0.14, accent,
                  major=30, minor=8)
        elif shape == "logo_sun":
            ball("SunDisc", (0, 0, 3.25), (1.45, 0.5, 1.45), main,
                 seg=24, rings=16)
            ball("SunCore", (0, -0.42, 3.25), (0.95, 0.3, 0.95), accent,
                 seg=20, rings=13)
            for i in range(12):
                a = i * 0.524
                limb("SunRay", (1.65 * math.cos(a), 0,
                                3.25 + 1.65 * math.sin(a)),
                     (2.45 * math.cos(a), 0, 3.25 + 2.45 * math.sin(a)),
                     0.13, gold)
        else:  # logo_chat
            box("ChatBubble", (0, 0, 3.35), (4.3, 0.7, 2.9), main,
                bevel=0.42)
            prism("ChatTail", (-1.35, 0, 1.65), 1.15, 0.65, 1.15, main,
                  rot=(0, 0, 0.6))
            for i in range(3):
                ball("ChatDot", (-1.15 + i * 1.15, -0.42, 3.35), 0.34,
                     white, seg=14, rings=9)
            torus("ChatRing", (0, 0, 1.25), 1.9, 0.13, accent,
                  major=32, minor=8)
    elif shape in ("tiger", "bear", "wolf", "deer", "rabbit", "snake",
                   "eagle", "monkey", "parrot", "frog", "spider", "bee",
                   "ladybug", "snail"):
        if shape == "snake":
            for i in range(4):
                torus("Coil", (0, 0, 0.55 + i * 0.52), 1.85 - i * 0.34,
                      0.34, main if i % 2 else accent, major=30, minor=10)
            limb("Neck", (0.7, -0.5, 2.2), (1.25, -1.15, 3.65), 0.34,
                 main)
            ball("SnakeHead", (1.35, -1.35, 3.95), (0.62, 0.85, 0.48),
                 main, seg=16, rings=11)
            for sx in (-0.28, 0.28):
                ball("Eye", (1.35 + sx, -2.05, 4.18), 0.13, dark,
                     seg=10, rings=7)
            limb("Tongue", (1.35, -2.15, 3.85), (1.35, -2.85, 3.7),
                 0.05, accent)
        elif shape == "spider":
            ball("Abdomen", (0, 0.9, 1.65), (1.25, 1.45, 1.05), main,
                 seg=20, rings=14)
            ball("Cephalo", (0, -0.95, 1.45), (0.85, 0.8, 0.72), dark,
                 seg=18, rings=12)
            ball("Mark", (0, 0.9, 2.72), (0.5, 0.7, 0.18), accent,
                 seg=14, rings=9)
            for sx in (-1, 1):
                for i in range(4):
                    y = -1.15 + i * 0.72
                    limb("LegUpper", (sx * 0.75, y, 1.55),
                         (sx * 2.45, y - 0.35 + i * 0.22, 2.35), 0.13,
                         dark)
                    limb("LegLower", (sx * 2.45, y - 0.35 + i * 0.22,
                                      2.35),
                         (sx * 3.55, y - 0.7 + i * 0.42, 0.25), 0.10,
                         dark)
            for sx in (-0.3, 0.3):
                ball("Eye", (sx, -1.68, 1.75), 0.15, accent, seg=10,
                     rings=7)
        elif shape == "bee":
            ball("BeeBody", (0, 0, 2.3), (1.15, 1.75, 1.05), main,
                 seg=22, rings=15)
            for i, y in enumerate((-0.75, 0.05, 0.85)):
                torus("BeeStripe", (0, y, 2.3), 1.08 - abs(i - 1) * 0.18,
                      0.20, accent, rot=(math.pi / 2, 0, 0), major=26,
                      minor=9)
            ball("BeeHead", (0, -1.95, 2.55), 0.72, accent, seg=18,
                 rings=12)
            for sx in (-1, 1):
                ball("Wing", (sx * 1.35, 0.25, 3.55), (1.25, 0.72, 0.14),
                     white, seg=18, rings=12)
                limb("Antenna", (sx * 0.3, -2.35, 3.1),
                     (sx * 0.75, -2.95, 3.75), 0.06, dark)
                ball("Eye", (sx * 0.36, -2.58, 2.72), 0.17, dark,
                     seg=10, rings=7)
            cone("Sting", (0, 2.05, 2.3), 0.30, 0.85, dark,
                 rot=(math.pi / 2, 0, 0), seg=12)
            for i in range(5):
                ball("Flower", (-3.6 + i * 1.8, -2.9 + (i % 2), 0.55),
                     0.42, accent if i % 2 else gold, seg=12, rings=8)
                cyl("Stem", (-3.6 + i * 1.8, -2.9 + (i % 2), 0.25),
                    0.07, 0.5, leaf, seg=8)
        elif shape == "ladybug":
            ball("Shell", (0, 0.35, 1.55), (1.85, 2.15, 1.25), main,
                 seg=24, rings=16)
            box("ShellSplit", (0, 0.35, 2.72), (0.14, 3.6, 0.2), accent)
            ball("Head", (0, -1.95, 1.35), (0.95, 0.8, 0.75), accent,
                 seg=18, rings=12)
            for x, y, z in ((-0.95, -0.5, 2.45), (0.95, -0.5, 2.45),
                            (-1.25, 0.85, 2.25), (1.25, 0.85, 2.25),
                            (-0.7, 1.7, 2.1), (0.7, 1.7, 2.1)):
                ball("Spot", (x, y, z), 0.34, accent, seg=12, rings=8)
            for sx in (-1, 1):
                for i in range(3):
                    limb("Leg", (sx * 1.55, -1.0 + i * 1.05, 0.95),
                         (sx * 2.75, -1.45 + i * 1.25, 0.22), 0.11,
                         accent)
                limb("Antenna", (sx * 0.35, -2.55, 1.75),
                     (sx * 0.85, -3.25, 2.25), 0.06, accent)
                ball("Eye", (sx * 0.42, -2.62, 1.6), 0.17, white,
                     seg=10, rings=7)
            cyl("LeafPad", (0, 0, 0.30), 3.4, 0.22, leaf, seg=28)
        elif shape == "snail":
            ball("SnailBody", (0.55, -0.4, 0.85), (1.05, 2.5, 0.72),
                 accent, seg=20, rings=13)
            ball("SnailHead", (0.55, -2.75, 1.35), (0.72, 0.72, 0.85),
                 accent, seg=16, rings=11)
            for sx in (-0.34, 0.34):
                limb("EyeStalk", (0.55 + sx, -3.05, 1.95),
                     (0.55 + sx * 1.7, -3.45, 3.05), 0.09, accent)
                ball("Eye", (0.55 + sx * 1.7, -3.45, 3.18), 0.20, dark,
                     seg=10, rings=7)
            for i in range(4):
                torus("ShellRing", (-0.75, 0.75, 2.35), 1.65 - i * 0.36,
                      0.34 - i * 0.045, main if i % 2 else gold,
                      rot=(0, math.pi / 2, 0), major=30, minor=10)
            ball("ShellCore", (-0.75, 0.75, 2.35), (0.42, 0.55, 0.55),
                 main, seg=14, rings=9)
            for i in range(5):
                ball("Pebble", (-3.4 + i * 1.7, -3.3 + (i % 2) * 0.8,
                                0.32), 0.38, white, seg=10, rings=7)
        elif shape == "frog":
            ball("FrogBody", (0, 0.25, 1.35), (1.75, 1.65, 1.15), main,
                 seg=22, rings=15)
            ball("Belly", (0, -0.95, 1.15), (1.25, 0.75, 0.92), accent,
                 seg=18, rings=12)
            for sx in (-1, 1):
                ball("EyeBump", (sx * 0.82, -1.05, 2.55), 0.48, main,
                     seg=14, rings=9)
                ball("Eye", (sx * 0.82, -1.42, 2.68), 0.30, white,
                     seg=12, rings=8)
                ball("Pupil", (sx * 0.82, -1.68, 2.72), 0.15, dark,
                     seg=10, rings=7)
                ball("Thigh", (sx * 1.95, 0.75, 0.95), (0.72, 1.15, 0.62),
                     main, seg=16, rings=11)
                limb("FrontLeg", (sx * 1.05, -1.15, 1.05),
                     (sx * 1.45, -1.85, 0.28), 0.20, main)
                for t in range(3):
                    ball("Toe", (sx * (1.25 + t * 0.38), -2.15, 0.30),
                         0.17, accent, seg=9, rings=6)
            cyl("LilyPad", (0, 0, 0.22), 3.5, 0.2, leaf, seg=30)
            ball("Lotus", (2.7, -2.2, 0.75), 0.48, accent, seg=12,
                 rings=8)
        elif shape in ("eagle", "parrot"):
            ball("BirdBody", (0, 0, 2.15), (1.05, 1.55, 1.25), main,
                 seg=20, rings=14)
            ball("BirdHead", (0, -1.55, 3.45), 0.78, accent, seg=18,
                 rings=12)
            cone("Beak", (0, -2.45, 3.25), 0.42, 1.05, gold,
                 rot=(-math.pi / 2.3, 0, 0), seg=14)
            for sx in (-1, 1):
                box("Wing", (sx * 2.15, 0.15, 2.75), (3.3, 1.55, 0.28),
                    main, rot=(0, sx * -0.38, sx * 0.18), bevel=0.1)
                for i in range(4):
                    box("Feather", (sx * (2.6 + i * 0.42), 0.75,
                                    2.35 - i * 0.22), (1.5, 0.34, 0.16),
                        accent if i % 2 else main,
                        rot=(0, sx * -0.5, sx * 0.3), bevel=0.05)
                ball("Eye", (sx * 0.48, -2.12, 3.68), 0.15, dark,
                     seg=10, rings=7)
                limb("Leg", (sx * 0.45, -0.25, 1.15),
                     (sx * 0.55, -0.35, 0.35), 0.13, gold)
            if shape == "parrot":
                for i in range(3):
                    box("TailFeather", ((i - 1) * 0.42, 2.15, 1.35),
                        (0.36, 2.6, 0.16), accent if i == 1 else gold,
                        rot=(0.62, 0, (i - 1) * 0.16), bevel=0.05)
                cyl("Perch", (0, -0.3, 0.32), 0.17, 4.6, trunk,
                    rot=(0, math.pi / 2, 0), seg=12)
            else:
                box("Tail", (0, 1.95, 1.75), (1.7, 1.5, 0.22), accent,
                    rot=(0.5, 0, 0), bevel=0.06)
                cone("Rock", (0, 0.4, 0.45), 2.6, 1.1, dark, seg=16)
        else:
            # quadrupeds / rabbit / monkey: body, head, legs, tail, ears
            ball("Body", (0, 0.35, 1.95), (1.25, 2.0, 1.12), main,
                 seg=22, rings=15)
            ball("Belly", (0, 0.1, 1.55), (1.02, 1.65, 0.92), accent,
                 seg=18, rings=12)
            ball("Head", (0, -1.95, 2.95), (0.92, 0.92, 0.88), main,
                 seg=20, rings=14)
            ball("Muzzle", (0, -2.78, 2.68), (0.55, 0.62, 0.48), accent,
                 seg=16, rings=11)
            ball("Nose", (0, -3.38, 2.82), 0.20, dark, seg=10, rings=7)
            for sx in (-1, 1):
                ball("Eye", (sx * 0.42, -2.72, 3.28), 0.15, dark,
                     seg=10, rings=7)
                for sy in (-1.15, 1.45):
                    limb("Leg", (sx * 0.78, sy, 1.35),
                         (sx * 0.85, sy, 0.28), 0.27, main)
                    ball("Paw", (sx * 0.85, sy - 0.22, 0.30),
                         (0.34, 0.46, 0.24), accent, seg=12, rings=8)
            if shape == "tiger":
                for i in range(6):
                    torus("Stripe", (0, -1.15 + i * 0.58, 1.98), 1.22,
                          0.11, accent, rot=(math.pi / 2, 0, 0),
                          major=26, minor=7)
                for sx in (-1, 1):
                    ball("Ear", (sx * 0.72, -1.85, 3.85), 0.34, main,
                         seg=12, rings=8)
                limb("Tail", (0, 2.3, 2.35), (1.15, 3.35, 3.15), 0.17,
                     main)
            elif shape == "bear":
                for sx in (-1, 1):
                    ball("RoundEar", (sx * 0.78, -1.85, 3.88), 0.40, main,
                         seg=14, rings=9)
                    ball("InnerEar", (sx * 0.78, -2.18, 3.88), 0.22,
                         accent, seg=10, rings=7)
                ball("TailBall", (0, 2.45, 2.25), 0.42, accent, seg=12,
                     rings=8)
            elif shape == "wolf":
                for sx in (-1, 1):
                    cone("PointEar", (sx * 0.62, -1.8, 4.05), 0.34, 0.85,
                         main, rot=(0, sx * -0.2, 0), seg=12)
                limb("Tail", (0, 2.35, 2.3), (-0.85, 3.6, 1.55), 0.30,
                     main)
                ball("TailTip", (-0.9, 3.68, 1.45), 0.34, accent,
                     seg=12, rings=8)
                cone("Rock", (3.4, 2.6, 0.8), 1.5, 1.8, dark, seg=12)
                ball("Moon", (-4.4, 3.8, 5.6), 0.85, white, seg=16,
                     rings=11)
            elif shape == "deer":
                for sx in (-1, 1):
                    limb("Antler", (sx * 0.45, -1.85, 3.75),
                         (sx * 1.15, -1.65, 5.15), 0.10, trunk)
                    limb("AntlerBranch", (sx * 0.85, -1.75, 4.55),
                         (sx * 1.55, -1.95, 5.05), 0.07, trunk)
                    ball("Ear", (sx * 0.95, -1.8, 3.55), (0.42, 0.2, 0.3),
                         accent, seg=12, rings=8)
                for i in range(8):
                    ball("Spot", ((i % 2 * 2 - 1) * 1.18,
                                  -0.9 + (i // 2) * 0.75,
                                  2.35 - (i % 3) * 0.3), 0.17, accent,
                         seg=9, rings=6)
                limb("Tail", (0, 2.35, 2.4), (0, 2.95, 1.9), 0.16, accent)
            elif shape == "rabbit":
                for sx in (-1, 1):
                    ball("LongEar", (sx * 0.48, -1.8, 4.85),
                         (0.30, 0.18, 1.15), main, seg=14, rings=9)
                    ball("InnerEar", (sx * 0.48, -1.98, 4.85),
                         (0.17, 0.08, 0.88), accent, seg=12, rings=8)
                ball("TailBall", (0, 2.5, 2.1), 0.48, white, seg=14,
                     rings=9)
                cone("Carrot", (1.9, -2.7, 0.65), 0.34, 1.35, gold,
                     rot=(1.25, 0, 0.4), seg=12)
                ball("CarrotTop", (1.55, -3.35, 1.05), 0.38, leaf,
                     seg=10, rings=7)
            else:  # monkey
                for sx in (-1, 1):
                    ball("Ear", (sx * 1.02, -1.9, 3.1), 0.42, accent,
                         seg=14, rings=9)
                    limb("Arm", (sx * 1.05, -0.9, 2.35),
                         (sx * 1.95, -1.65, 0.75), 0.24, main)
                    ball("Hand", (sx * 2.0, -1.75, 0.62), 0.36, accent,
                         seg=12, rings=8)
                ball("Face", (0, -2.72, 3.05), (0.68, 0.35, 0.68), accent,
                     seg=16, rings=11)
                limb("TailA", (0, 2.35, 2.3), (1.7, 3.3, 3.1), 0.14, main)
                limb("TailB", (1.7, 3.3, 3.1), (2.35, 2.7, 4.15), 0.12,
                     main)
                ball("Banana", (-2.2, -2.6, 0.75), (0.32, 0.85, 0.32),
                     gold, seg=12, rings=8)
    elif shape in ("pond", "forest2", "cliffs", "basalt", "crystal",
                   "geothermal", "tidal", "swamp", "hill", "rock_arch"):
        if shape == "pond":
            cyl("Pond", (0, 0, 0.16), 5.6, 0.24, water, seg=34)
            for i in range(9):
                a = i * 0.7
                x, y = 3.9 * math.cos(a), 3.9 * math.sin(a)
                cyl("LilyPad", (x, y, 0.34), 0.72, 0.1, leaf, seg=16)
                if i % 2 == 0:
                    cone("Lotus", (x, y, 0.85), 0.42, 0.8, accent,
                         seg=10)
                    ball("LotusCore", (x, y, 1.3), 0.2, gold, seg=10,
                         rings=7)
            for x in (-5.6, 5.8):
                tree(x, 3.2, 1.0, trunk, leaf)
            limb("Bridge", (-4.6, -3.4, 0.75), (4.6, -3.4, 0.75), 0.3,
                 trunk)
            for i in range(7):
                cyl("BridgePost", (-4.2 + i * 1.4, -3.4, 0.45), 0.12,
                    0.9, trunk, seg=8)
        elif shape == "forest2":
            for i, (x, y, h) in enumerate(((-4.8, 2.2, 4.8),
                                           (-2.4, 3.0, 5.6),
                                           (0.2, 2.4, 5.2),
                                           (2.8, 3.1, 5.8),
                                           (5.0, 2.0, 4.6),
                                           (-3.6, -1.6, 4.2),
                                           (3.8, -1.8, 4.4))):
                cyl("Trunk", (x, y, h / 2), 0.22, h, trunk, seg=10)
                ball("Canopy", (x, y, h + 0.7), 1.25,
                     main if i % 2 else accent, seg=16, rings=11)
            box("Path", (0, -3.2, 0.08), (1.5, 5.4, 0.14), trunk)
            for i in range(12):
                ball("FallenLeaf", (-4.6 + i * 0.85, -4.4 + (i % 3),
                                    0.22), 0.34, main if i % 2 else accent,
                     seg=9, rings=6)
            cyl("Stream", (0, 4.9, 0.12), 4.6, 0.16, water, seg=26)
        elif shape == "cliffs":
            box("Sea", (0, -3.6, 0.12), (16.0, 6.4, 0.2), water)
            for i, (x, h) in enumerate(((-5.2, 5.6), (-2.6, 6.8),
                                        (0.2, 6.0), (3.0, 7.2),
                                        (5.6, 5.2))):
                box("Cliff", (x, 1.9, h / 2), (2.7, 3.6, h),
                    main if i % 2 else accent, bevel=0.12)
                box("CliffTop", (x, 1.9, h + 0.22), (2.9, 3.8, 0.4), leaf)
            for i in range(6):
                ball("Foam", (-6.0 + i * 2.4, -0.9 + (i % 2) * 0.7,
                              0.32), (0.85, 0.5, 0.18), white, seg=12,
                     rings=8)
            cyl("Lighthouse", (5.6, 1.9, 6.9), 0.55, 2.6, white, seg=16)
            cone("LighthouseRoof", (5.6, 1.9, 8.6), 0.72, 0.9, accent,
                 seg=16)
            ball("Lamp", (5.6, 1.9, 8.05), 0.34, gold, seg=12, rings=8)
        elif shape == "basalt":
            box("Sea", (0, -4.2, 0.12), (16.0, 5.2, 0.2), water)
            for i in range(26):
                x = -6.2 + (i % 9) * 1.55
                y = 0.6 + (i // 9) * 1.45
                h = 2.2 + ((i * 37) % 5) * 0.85
                cyl("BasaltColumn", (x, y, h / 2), 0.68, h,
                    main if i % 3 else accent, seg=6)
            for i in range(7):
                ball("Foam", (-6.3 + i * 2.1, -2.2 + (i % 2) * 0.8,
                              0.3), (0.8, 0.45, 0.16), white, seg=12,
                     rings=8)
            cone("Headland", (6.8, 3.4, 1.7), 2.4, 3.6, leaf, seg=16)
        elif shape == "crystal":
            cone("CaveMouth", (0, 2.6, 3.2), 5.6, 6.8, main, seg=20)
            ball("CaveDark", (0, -0.6, 2.7), (3.1, 1.6, 2.6), dark,
                 seg=18, rings=12)
            for i, (x, y, h) in enumerate(((-2.8, -1.6, 3.4),
                                           (-1.4, -2.2, 4.6),
                                           (0.2, -1.8, 5.4),
                                           (1.7, -2.3, 4.2),
                                           (3.0, -1.5, 3.1),
                                           (-3.9, -0.6, 2.4),
                                           (4.1, -0.7, 2.6))):
                cone("Crystal", (x, y, h / 2 + 0.25), 0.62, h,
                     accent if i % 2 else white,
                     rot=(0.12 * (i % 3 - 1), 0.1 * (i % 2), 0), seg=6)
            for i in range(9):
                ball("GlowStone", (-4.4 + i * 1.1, -3.9 + (i % 2) * 0.7,
                                   0.38), 0.34, accent, seg=10, rings=7)
            cyl("Pool", (0, -4.9, 0.14), 3.4, 0.2, water, seg=26)
        elif shape == "geothermal":
            for x, y, r in ((-3.4, -1.4, 2.1), (0.4, 0.9, 2.7),
                            (3.9, -1.9, 1.8), (-1.8, 3.4, 1.6)):
                cyl("MineralPool", (x, y, 0.22), r, 0.3, accent, seg=28)
                torus("MineralRim", (x, y, 0.42), r, 0.22, main,
                      major=30, minor=8)
                for i in range(3):
                    ball("Steam", (x + (i - 1) * 0.55, y,
                                   1.05 + i * 0.62), 0.5 + i * 0.16, white,
                         seg=12, rings=8)
            cone("GeyserCone", (4.6, 2.9, 1.15), 1.45, 2.3, main, seg=18)
            cyl("GeyserJet", (4.6, 2.9, 4.15), 0.34, 3.9, water, seg=14)
            ball("GeyserTop", (4.6, 2.9, 6.35), 0.72, white, seg=14,
                 rings=9)
            for x in (-6.0, 6.2):
                cone("Hill", (x, 4.2, 1.5), 2.5, 3.2, leaf, seg=16)
        elif shape == "tidal":
            box("Sea", (0, -5.0, 0.12), (16.0, 4.6, 0.2), water)
            for i, (x, y, r) in enumerate(((-4.4, -1.2, 1.9),
                                           (-0.6, 0.6, 2.4),
                                           (3.6, -1.5, 1.8),
                                           (1.4, 3.1, 1.6),
                                           (-3.8, 3.3, 1.5))):
                cyl("TidePool", (x, y, 0.24), r, 0.3, water, seg=26)
                torus("RockRim", (x, y, 0.44), r, 0.30, main,
                      major=28, minor=8)
                ball("Starfish", (x + r * 0.4, y - r * 0.3, 0.55), 0.34,
                     gold, seg=10, rings=7)
                ball("Shell", (x - r * 0.45, y + r * 0.25, 0.52), 0.28,
                     white, seg=10, rings=7)
            for i in range(8):
                cone("Rock", (-6.4 + i * 1.85, 4.9, 0.75), 0.85, 1.6,
                     main, seg=10)
        elif shape == "swamp":
            cyl("SwampWater", (0, 0, 0.14), 7.6, 0.22, water, seg=34)
            for i, (x, y, h) in enumerate(((-4.8, 2.4, 5.4),
                                           (-2.2, 3.2, 6.2),
                                           (0.6, 2.6, 5.8),
                                           (3.4, 3.3, 6.4),
                                           (5.6, 1.8, 5.0),
                                           (-3.8, -1.8, 4.6),
                                           (4.2, -2.0, 4.8))):
                cyl("CypressTrunk", (x, y, h / 2), 0.34, h, trunk,
                    r_top=0.2, seg=12)
                cone("CypressTop", (x, y, h + 1.0), 1.35, 2.6, leaf,
                     seg=16)
                for j in range(3):
                    limb("SpanishMoss", (x - 0.8 + j * 0.8, y, h - 0.4),
                         (x - 0.8 + j * 0.8, y - 0.25, h - 2.0), 0.09,
                         accent)
                cone("KneeRoot", (x + 0.85, y - 0.7, 0.55), 0.30, 1.15,
                     trunk, seg=10)
            for i in range(7):
                cyl("LilyPad", (-5.4 + i * 1.8, -3.6 + (i % 2) * 1.1,
                                0.34), 0.62, 0.1, leaf, seg=14)
            ball("Firefly", (1.8, -2.6, 2.2), 0.20, gold, seg=10,
                 rings=7)
        elif shape == "hill":
            ball("Hill", (0, 1.2, -0.6), (7.6, 5.4, 3.4), main,
                 seg=28, rings=18)
            cols = (accent, gold, white, leaf)
            for i in range(36):
                a = i * 2.399
                r = 1.2 + (i % 9) * 0.62
                x, y = r * math.cos(a), 1.2 + r * 0.72 * math.sin(a)
                z = 2.75 - r * 0.30
                cyl("Stem", (x, y, z - 0.28), 0.045, 0.55, leaf, seg=6)
                ball("Wildflower", (x, y, z), 0.24, cols[i % 4], seg=10,
                     rings=7)
            tree(-5.6, 3.4, 1.05, trunk, leaf)
            tree(5.8, 3.2, 0.95, trunk, leaf)
            box("Path", (0, -4.4, 0.10), (1.5, 4.6, 0.16), trunk)
            ball("Sun", (-5.8, 5.2, 6.4), 0.95, gold, seg=16, rings=11)
        else:  # rock_arch
            box("DesertFloor", (0, -2.6, 0.10), (15.0, 6.0, 0.18), accent)
            for sx in (-1, 1):
                box("ArchLeg", (sx * 3.6, 0.8, 2.7), (2.1, 2.6, 5.4),
                    main, bevel=0.14)
            box("ArchTop", (0, 0.8, 6.15), (9.6, 2.7, 1.9), main,
                bevel=0.16)
            torus("ArchCurve", (0, 0.8, 5.15), 3.55, 0.85, main,
                  rot=(math.pi / 2, 0, 0), arc=180.0, major=30, minor=10)
            for i in range(5):
                box("Strata", (0, -0.62, 1.4 + i * 1.25), (9.2, 0.1, 0.34),
                    accent if i % 2 else gold)
            for x in (-6.4, 6.6):
                cone("Mesa", (x, 4.2, 1.8), 2.5, 3.8, accent, seg=16)
            for i in range(6):
                ball("Boulder", (-5.8 + i * 2.3, -3.9 + (i % 2), 0.5),
                     0.55, main, seg=11, rings=8)
            ball("Sun", (5.9, 5.4, 7.2), 0.9, gold, seg=16, rings=11)
    # v26 signature detail ring: path stones + accent orbs
    for i in range(7):
        a = i * 0.897 + seed * 0.13
        ball("V26Orb", (7.4 * math.cos(a), 7.4 * math.sin(a), 0.55),
             0.30, gold if i % 2 else accent, seg=11, rings=8)


def _make_v26_builder(shape, c1, c2, seed):
    return lambda: _v26_build(shape, c1, c2, seed)


# v26 scenes (+36)
_SCENE_ROWS.extend([
    ('PODCAST_STUDIO', 'استوديو بودكاست', 'غرف', 'HOME',
     _make_v26_builder('room', (0.34, 0.36, 0.44), (0.95, 0.62, 0.3), 0),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('GUEST_ROOM', 'غرفة ضيوف', 'غرف', 'HOME',
     _make_v26_builder('room', (0.88, 0.84, 0.78), (0.55, 0.68, 0.85), 1),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('PANTRY', 'مخزن مطبخ', 'غرف', 'HOME',
     _make_v26_builder('room', (0.86, 0.8, 0.7), (0.68, 0.52, 0.36), 2),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('BALCONY_GARDEN', 'شرفة حديقة', 'غرف', 'HOME',
     _make_v26_builder('room', (0.84, 0.88, 0.8), (0.42, 0.72, 0.45), 3),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('MEDITATION_ROOM', 'غرفة تأمل', 'غرف', 'HOME',
     _make_v26_builder('room', (0.9, 0.86, 0.8), (0.62, 0.58, 0.85), 4),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('ALHAMBRA', 'قصر الحمراء', 'مشاهد', 'HOME',
     _make_v26_builder('palace', (0.88, 0.68, 0.52), (0.42, 0.66, 0.58), 5),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BLUE_MOSQUE', 'المسجد الأزرق', 'مشاهد', 'HOME',
     _make_v26_builder('mosque2', (0.82, 0.84, 0.88), (0.35, 0.58, 0.88), 6),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('RIALTO_BRIDGE', 'جسر ريالتو', 'مشاهد', 'HOME',
     _make_v26_builder('bridge2', (0.9, 0.86, 0.78), (0.35, 0.65, 0.82), 7),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('NOTRE_DAME', 'كاتدرائية نوتردام', 'مشاهد', 'HOME',
     _make_v26_builder('cathedral', (0.86, 0.82, 0.74), (0.52, 0.58, 0.72), 8),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BRANDENBURG_GATE', 'بوابة براندنبورغ', 'مشاهد', 'HOME',
     _make_v26_builder('gate', (0.88, 0.84, 0.72), (0.55, 0.68, 0.55), 9),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ACROPOLIS', 'أكروبوليس أثينا', 'مشاهد', 'HOME',
     _make_v26_builder('acropolis', (0.9, 0.86, 0.76), (0.62, 0.68, 0.55), 10),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BADMINTON_COURT', 'ملعب ريشة طائرة', 'ألعاب', 'WORLD',
     _make_v26_builder('court_net', (0.38, 0.72, 0.52), (0.95, 0.95, 0.94), 11),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('HANDBALL_COURT', 'ملعب كرة يد', 'ألعاب', 'WORLD',
     _make_v26_builder('court_goal', (0.85, 0.68, 0.45), (0.35, 0.55, 0.9), 12),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BASEBALL_FIELD', 'ملعب بيسبول', 'ألعاب', 'WORLD',
     _make_v26_builder('baseball', (0.42, 0.72, 0.42), (0.88, 0.72, 0.52), 13),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('RUGBY_FIELD', 'ملعب رجبي', 'ألعاب', 'WORLD',
     _make_v26_builder('rugby', (0.36, 0.68, 0.4), (0.95, 0.95, 0.94), 14),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SMART_LOCK', 'قفل ذكي', 'منتجات', 'HOME',
     _make_v26_builder('lock', (0.24, 0.26, 0.32), (0.35, 0.85, 0.9), 15),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('VIDEO_DOORBELL', 'جرس باب ذكي', 'منتجات', 'HOME',
     _make_v26_builder('doorbell', (0.3, 0.32, 0.4), (0.95, 0.75, 0.35), 16),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('AIR_HUMIDIFIER', 'مرطب هواء', 'منتجات', 'HOME',
     _make_v26_builder('humidifier', (0.92, 0.94, 0.96), (0.55, 0.85, 0.95), 17),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('STEAM_IRON', 'مكواة بخار', 'منتجات', 'HOME',
     _make_v26_builder('iron', (0.55, 0.72, 0.95), (0.92, 0.92, 0.94), 18),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('HAND_VACUUM', 'مكنسة يدوية', 'منتجات', 'HOME',
     _make_v26_builder('vacuum', (0.88, 0.45, 0.35), (0.3, 0.32, 0.38), 19),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ELECTRIC_GRILL', 'شواية كهربائية', 'منتجات', 'HOME',
     _make_v26_builder('grill', (0.26, 0.28, 0.34), (0.97, 0.55, 0.28), 20),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_TREE', 'شعار شجرة', 'شعارات', 'FONT_DATA',
     _make_v26_builder('logo_tree', (0.42, 0.75, 0.45), (0.79, 0.66, 0.42), 21),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_SUN', 'شعار شمس', 'شعارات', 'FONT_DATA',
     _make_v26_builder('logo_sun', (0.98, 0.78, 0.32), (0.97, 0.58, 0.28), 22),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_CHAT', 'شعار محادثة', 'شعارات', 'FONT_DATA',
     _make_v26_builder('logo_chat', (0.38, 0.72, 0.95), (0.95, 0.95, 0.96), 23),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MONKEY', 'قرد', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('monkey', (0.62, 0.45, 0.32), (0.9, 0.76, 0.58), 24),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('PARROT', 'ببغاء', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('parrot', (0.35, 0.82, 0.48), (0.97, 0.62, 0.3), 25),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('FROG', 'ضفدع', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('frog', (0.45, 0.82, 0.45), (0.92, 0.95, 0.7), 26),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SPIDER', 'عنكبوت', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('spider', (0.25, 0.24, 0.3), (0.88, 0.35, 0.35), 27),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('BEE', 'نحلة', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('bee', (0.98, 0.8, 0.3), (0.22, 0.2, 0.2), 28),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LADYBUG', 'دعسوقة', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('ladybug', (0.9, 0.3, 0.3), (0.2, 0.18, 0.2), 29),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SNAIL', 'حلزون', 'موديلات', 'MESH_UVSPHERE',
     _make_v26_builder('snail', (0.92, 0.72, 0.5), (0.62, 0.82, 0.55), 30),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('GEOTHERMAL_FIELD', 'حقل حراري', 'طبيعة', 'WORLD',
     _make_v26_builder('geothermal', (0.88, 0.82, 0.72), (0.45, 0.85, 0.88), 31),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('TIDAL_POOLS', 'برك مد وجزر', 'طبيعة', 'WORLD',
     _make_v26_builder('tidal', (0.62, 0.6, 0.55), (0.35, 0.72, 0.88), 32),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('CYPRESS_SWAMP', 'مستنقع سرو', 'طبيعة', 'WORLD',
     _make_v26_builder('swamp', (0.38, 0.55, 0.42), (0.3, 0.52, 0.55), 33),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('WILDFLOWER_HILL', 'تل زهور برية', 'طبيعة', 'WORLD',
     _make_v26_builder('hill', (0.52, 0.78, 0.45), (0.96, 0.62, 0.78), 34),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ROCK_ARCH', 'قوس صخري', 'طبيعة', 'WORLD',
     _make_v26_builder('rock_arch', (0.88, 0.62, 0.45), (0.55, 0.72, 0.92), 35),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
])


def _v27_build(shape, c1, c2, seed):
    """v27 parametric scene builders: real low-poly geometry per shape."""
    main, accent, dark, white, gold = _v23_mats(
        c1, c2, glow=shape in ("logo_falcon", "mushroom"))
    leaf = mat("V27Leaf", (0.34, 0.62, 0.38), roughness=0.9)
    trunk = mat("V27Trunk", (0.42, 0.30, 0.20), roughness=0.95)
    water = mat("V27Water", (0.28, 0.58, 0.85), roughness=0.14)
    if shape == "room":
        _v23_room(c1, c2, seed)
        for i in range(5):
            cyl("V27Pot", (-3.2 + i * 1.6, -2.0, 0.35), 0.30, 0.7,
                accent if i % 2 else gold, r_top=0.38, seg=14)
            ball("V27Plant", (-3.2 + i * 1.6, -2.0, 1.15), 0.42,
                 leaf, seg=14, rings=10)
        for i in range(4):
            box("V27Frame", (-2.7 + i * 1.8, 3.02, 2.5),
                (1.1, 0.07, 0.8), accent if i % 2 else main, bevel=0.02)
        torus("V27RugRing", (0, -0.6, 0.08), 1.55, 0.09, gold,
              major=32, minor=8)
        return
    ground_disc(8.8, water if shape in ("torii", "kelp", "glacier_lake",
                                        "canyon_river", "frozen_lake")
                else mat("V27Ground", (0.54, 0.62, 0.50),
                         roughness=1.0), "Ground")
    if shape == "hagia":
        box("Nave", (0, 0.6, 2.0), (7.5, 5.5, 4.0), main, bevel=0.08)
        ball("Dome", (0, 0.6, 5.2), (3.1, 3.1, 2.2), accent,
             seg=24, rings=14)
        cyl("DomeRing", (0, 0.6, 4.15), 3.15, 0.5, white, seg=24)
        cone("Finial", (0, 0.6, 7.8), 0.35, 1.2, gold, seg=12)
        for sx, sy in ((-3.6, -1.6), (3.6, -1.6), (-3.6, 2.8), (3.6, 2.8)):
            ball("HalfDome", (sx * 0.72, sy, 3.6), (1.5, 1.5, 1.1),
                 accent, seg=18, rings=10)
            cyl("Minaret", (sx * 1.35, sy, 4.2), 0.30, 8.4, white,
                r_top=0.22, seg=14)
            cone("MinaretTop", (sx * 1.35, sy, 9.1), 0.48, 1.5,
                 accent, seg=14)
            torus("Balcony", (sx * 1.35, sy, 6.4), 0.42, 0.09, gold,
                  major=18, minor=8)
        for i in range(7):
            box("Window", (-3.0 + i * 1.0, -2.22, 2.6), (0.55, 0.08, 1.5),
                dark)
        box("Door", (0, -2.22, 1.0), (1.3, 0.10, 2.0), trunk)
        for x in (-5.5, 5.5):
            tree(x, -3.4, 1.1, trunk, leaf)
    elif shape == "sagrada":
        box("Nave", (0, 1.2, 1.8), (8.5, 4.5, 3.6), main, bevel=0.06)
        prism("Roof", (0, 1.2, 4.3), 8.8, 4.8, 1.6, accent)
        for i, x in enumerate((-3.6, -1.8, 0, 1.8, 3.6)):
            h = 7.5 + (2.2 if i == 2 else 1.0 if i in (1, 3) else 0)
            cyl("Spire", (x, -1.2, h / 2), 0.85, h, main, r_top=0.42,
                seg=16)
            cone("SpireTop", (x, -1.2, h + 1.1), 0.62, 2.2, accent,
                 seg=16)
            ball("SpireBall", (x, -1.2, h + 2.45), 0.30, gold,
                 seg=12, rings=8)
            for j in range(4):
                box("SpireWindow", (x, -2.02, 1.6 + j * 1.7),
                    (0.42, 0.08, 0.9), dark)
        cyl("CentralTower", (0, 2.2, 5.6), 1.25, 11.2, accent,
            r_top=0.55, seg=18)
        cone("CentralTop", (0, 2.2, 12.4), 0.85, 2.6, gold, seg=18)
        for i in range(6):
            cyl("Buttress", (-4.4 + i * 1.75, 3.9, 2.6), 0.32, 5.2,
                accent, r_top=0.18, seg=10)
        box("Portal", (0, -1.35, 1.15), (1.6, 0.25, 2.3), trunk)
    elif shape == "sail":
        box("Island", (0, 0, 0.35), (7.5, 7.5, 0.7), white, bevel=0.15)
        cyl("WaterRing", (0, 0, 0.10), 7.6, 0.18, water, seg=36)
        for i in range(9):
            t = i / 8.0
            box("SailSlice", (0, 1.9 - 2.6 * t, 1.2 + i * 1.05),
                (3.6 - 2.0 * t, 0.55, 1.15), accent, bevel=0.06)
            box("GlassSlice", (0, 1.15 - 2.6 * t, 1.2 + i * 1.05),
                (3.1 - 1.7 * t, 0.4, 1.0), main, bevel=0.05)
        limb("Mast", (0, 2.15, 0.6), (0, -1.15, 11.2), 0.20, white)
        cyl("Helipad", (0, -2.15, 8.6), 1.15, 0.22, dark, seg=24)
        box("Bridge", (0, -5.6, 0.55), (2.2, 4.6, 0.35), white)
        for x in (-3.2, 3.2):
            tree(x, -3.2, 0.9, trunk, leaf)
        for i in range(5):
            ball("Lamp", (-3.2 + i * 1.6, -3.55, 0.95), 0.16, gold,
                 seg=10, rings=8)
    elif shape == "tower_bridge":
        box("Water", (0, 0, 0.08), (15.0, 6.5, 0.16), water)
        box("Deck", (0, 0, 2.1), (14.5, 2.2, 0.4), dark)
        for sx in (-3.4, 3.4):
            box("Tower", (sx, 0, 4.6), (2.3, 2.5, 9.2), main, bevel=0.08)
            prism("TowerRoof", (sx, 0, 9.9), 2.9, 3.1, 1.7, accent)
            cone("Pinnacle", (sx, 0, 11.4), 0.4, 1.6, gold, seg=10)
            for j in range(5):
                box("TowerWindow", (sx, -1.3, 2.2 + j * 1.55),
                    (0.8, 0.08, 1.0), white)
            box("Arch", (sx, -1.3, 1.15), (1.2, 0.08, 2.1), dark)
        box("Walkway", (0, 0, 8.3), (7.0, 1.5, 1.1), accent, bevel=0.05)
        for sx in (-1, 1):
            limb("Suspension", (sx * 3.4, 0, 9.2), (sx * 7.2, 0, 2.4),
                 0.09, accent)
            limb("Suspension2", (sx * 3.4, -0.9, 9.2), (sx * 7.2, -0.9, 2.4),
                 0.07, accent)
            for i in range(4):
                cyl("Hanger", (sx * (4.4 + i * 0.85), 0,
                               3.4 + (3 - i) * 1.15), 0.045,
                    2.2 + (3 - i) * 1.5, white, seg=8)
        box("BoatHull", (0, -3.6, 0.55), (3.4, 1.1, 0.7), accent,
            bevel=0.12)
        box("BoatCabin", (-0.3, -3.6, 1.25), (1.6, 0.85, 0.75), white)
    elif shape == "torii":
        box("Water", (0, 0, 0.06), (16.0, 11.0, 0.12), water)
        for sx in (-2.6, 2.6):
            cyl("Pillar", (sx, 0.6, 3.1), 0.52, 6.2, main, r_top=0.44,
                seg=18)
            cyl("PillarBase", (sx, 0.6, 0.35), 0.72, 0.7, dark, seg=18)
        box("TopBeam", (0, 0.6, 6.85), (8.6, 0.85, 0.85), main,
            bevel=0.08)
        box("TopBeam2", (0, 0.6, 7.55), (9.4, 0.95, 0.55), dark,
            bevel=0.06)
        box("MidBeam", (0, 0.6, 5.15), (6.6, 0.6, 0.6), main, bevel=0.05)
        box("Plaque", (0, 0.6, 6.0), (0.85, 0.5, 1.15), gold)
        cone("Mountain", (-6.4, 4.6, 2.6), 3.6, 5.2, leaf, seg=18)
        cone("Mountain2", (6.6, 4.8, 2.2), 3.1, 4.4, leaf, seg=18)
        for i in range(6):
            ball("Wave", (-6.0 + i * 2.4, -3.6 - (i % 2), 0.32), 0.42,
                 white, seg=12, rings=8)
        box("Shrine", (5.4, 2.6, 1.15), (2.6, 2.0, 2.3), white,
            bevel=0.05)
        prism("ShrineRoof", (5.4, 2.6, 2.85), 3.2, 2.6, 1.1, main)
    elif shape == "chateau":
        box("Water", (0, 0, 0.08), (16.0, 7.5, 0.16), water)
        box("BridgeBase", (0, 0.4, 1.5), (11.5, 3.0, 2.6), main,
            bevel=0.06)
        for i in range(5):
            torus("Arch", (-4.4 + i * 2.2, -1.15, 1.35), 0.85, 0.20,
                  white, major=20, minor=8)
        box("Gallery", (0, 0.4, 3.55), (11.5, 2.7, 1.7), white,
            bevel=0.05)
        prism("GalleryRoof", (0, 0.4, 4.95), 12.0, 3.2, 1.25, accent)
        for i in range(9):
            box("GalleryWindow", (-4.8 + i * 1.2, -1.02, 3.6),
                (0.65, 0.08, 1.1), dark)
        box("Keep", (-6.6, 1.6, 3.0), (3.6, 3.8, 6.0), main, bevel=0.08)
        prism("KeepRoof", (-6.6, 1.6, 6.8), 4.1, 4.3, 1.8, accent)
        for sx, sy in ((-8.2, 0.1), (-5.0, 0.1), (-8.2, 3.1), (-5.0, 3.1)):
            cyl("Turret", (sx, sy, 3.6), 0.72, 7.2, white, seg=16)
            cone("TurretTop", (sx, sy, 8.15), 0.95, 1.9, accent, seg=16)
        for x in (5.8, 7.0):
            tree(x, 3.4, 1.15, trunk, leaf)
        box("Boat", (2.6, -3.4, 0.5), (2.8, 1.0, 0.6), trunk, bevel=0.12)
    elif shape in ("fencing", "squash", "cricket", "ski_jump"):
        if shape == "ski_jump":
            box("Slope", (0, 1.8, 3.4), (4.6, 11.5, 0.55), main,
                rot=(0.62, 0, 0), bevel=0.08)
            box("Inrun", (0, 4.9, 7.6), (2.0, 5.5, 0.4), accent,
                rot=(0.85, 0, 0))
            box("Tower", (0, 6.6, 5.2), (3.2, 2.2, 10.4), white,
                bevel=0.08)
            box("Landing", (0, -4.6, 0.35), (6.5, 5.5, 0.7), main,
                bevel=0.1)
            for sx in (-2.9, 2.9):
                limb("Rail", (sx, 5.6, 8.6), (sx, -4.2, 1.15), 0.07,
                     accent)
                for i in range(5):
                    tree(sx * 1.55, -3.5 + i * 2.2, 1.0, trunk, leaf,
                         pine=True)
            ball("SkierBody", (0, -0.6, 4.35), (0.42, 0.42, 0.85),
                 accent, seg=14, rings=10)
            ball("SkierHead", (0, -0.95, 5.35), 0.30, white, seg=12,
                 rings=9)
            for sx in (-0.28, 0.28):
                box("Ski", (sx, -0.7, 3.55), (0.14, 2.6, 0.07), gold,
                    rot=(0.5, 0, 0))
        else:
            box("Court", (0, 0, 0.16), (13.5, 8.5, 0.32), main, bevel=0.06)
            box("Inner", (0, 0, 0.36), (11.5, 6.5, 0.10), accent)
            for sx in (-5.75, 5.75):
                box("Line", (sx, 0, 0.44), (0.16, 6.5, 0.06), white)
            box("CenterLine", (0, 0, 0.44), (0.16, 6.5, 0.06), white)
            cyl("CenterCircle", (0, 0, 0.44), 1.25, 0.07, white, seg=28)
            if shape == "fencing":
                box("Piste", (0, 0, 0.50), (10.5, 1.7, 0.08), dark)
                for sx in (-1, 1):
                    ball("Fencer", (sx * 2.4, 0, 1.45), (0.45, 0.45, 0.95),
                         white, seg=14, rings=10)
                    ball("Mask", (sx * 2.4, 0, 2.62), 0.34, dark, seg=12,
                         rings=9)
                    limb("Epee", (sx * 2.05, -0.25, 1.85),
                         (sx * 0.55, -0.25, 1.95), 0.035, gold)
                    limb("Leg", (sx * 2.4, 0.25, 0.95),
                         (sx * 3.05, 0.45, 0.45), 0.13, white)
            elif shape == "squash":
                box("FrontWall", (0, 3.55, 2.7), (11.5, 0.45, 5.4), white)
                box("Tin", (0, 3.28, 0.75), (11.5, 0.12, 0.65), accent)
                box("ServiceLine", (0, 3.28, 3.15), (11.5, 0.12, 0.14),
                    accent)
                for sx in (-5.9, 5.9):
                    box("SideWall", (sx, 0, 2.7), (0.4, 7.5, 5.4), main)
                ball("Player", (-1.8, -0.8, 1.35), (0.45, 0.45, 0.9),
                     accent, seg=14, rings=10)
                torus("Racket", (-1.05, -1.15, 2.15), 0.48, 0.06, dark,
                      rot=(0.5, 0.4, 0), major=20, minor=8)
                ball("Ball", (0.9, 1.6, 1.5), 0.17, dark, seg=10, rings=8)
            else:  # cricket
                cyl("Oval", (0, 0, 0.40), 5.6, 0.10, leaf, seg=36)
                box("Pitch", (0, 0, 0.52), (1.7, 6.8, 0.10), white)
                for sy in (-3.1, 3.1):
                    for dx in (-0.28, 0, 0.28):
                        cyl("Stump", (dx, sy, 0.95), 0.06, 0.85, gold,
                            seg=8)
                    box("Bails", (0, sy, 1.42), (0.7, 0.12, 0.08), gold)
                ball("Batsman", (0.75, -2.5, 1.45), (0.45, 0.45, 0.95),
                     white, seg=14, rings=10)
                box("Bat", (1.25, -2.15, 0.95), (0.20, 0.95, 0.12), trunk,
                    rot=(0.5, 0, -0.4))
                ball("Bowler", (-0.8, 3.6, 1.45), (0.45, 0.45, 0.95),
                     accent, seg=14, rings=10)
                ball("Ball", (0, 0.6, 0.72), 0.17, mat("V27Red",
                     (0.85, 0.25, 0.25), roughness=0.5), seg=10, rings=8)
            for x, y in ((-6.8, -4.6), (6.8, -4.6), (-6.8, 4.6), (6.8, 4.6)):
                cyl("FloodPole", (x, y, 2.6), 0.10, 5.2, dark, seg=10)
                ball("FloodLamp", (x, y, 5.45), 0.34, gold, seg=12,
                     rings=9)
    elif shape in ("rice_cooker", "fitness_band", "earbuds", "speaker",
                   "desk_fan", "shaver"):
        cyl("Pedestal", (0, 0, 0.35), 3.1, 0.7, white, seg=32)
        torus("PedestalRing", (0, 0, 0.72), 3.05, 0.10, gold, major=36,
              minor=8)
        if shape == "rice_cooker":
            cyl("Body", (0, 0, 2.15), 1.85, 2.9, main, r_top=1.65, seg=28)
            ball("Lid", (0, 0, 3.75), (1.70, 1.70, 0.75), accent,
                 seg=24, rings=12)
            ball("Knob", (0, 0, 4.55), 0.42, dark, seg=14, rings=10)
            box("Panel", (0, -1.82, 2.35), (1.5, 0.12, 0.95), dark,
                bevel=0.05)
            ball("Button", (0, -1.95, 2.35), 0.26, gold, seg=12, rings=9)
            for sx in (-1.95, 1.95):
                torus("Handle", (sx, 0, 2.9), 0.55, 0.11, dark,
                      rot=(0, 1.5708, 0), major=20, minor=8)
            for i in range(3):
                ball("Steam", (-0.6 + i * 0.6, 0, 5.15 + (i % 2) * 0.35),
                     0.30, white, seg=12, rings=9)
        elif shape == "fitness_band":
            torus("Band", (0, 0, 2.9), 1.95, 0.34, main,
                  rot=(1.5708, 0, 0), major=36, minor=12)
            box("Module", (0, -1.95, 2.9), (1.55, 0.55, 2.15), dark,
                bevel=0.22)
            box("Screen", (0, -2.26, 2.9), (1.25, 0.08, 1.85), accent,
                bevel=0.08)
            for i in range(4):
                box("ScreenBar", (-0.42 + i * 0.28, -2.32, 2.55),
                    (0.17, 0.05, 0.55 + i * 0.22), gold)
            ball("Heart", (0, -2.34, 3.65), 0.24, mat("V27Heart",
                 (0.92, 0.35, 0.45), emission=(0.92, 0.35, 0.45),
                 emission_strength=1.2), seg=12, rings=9)
        elif shape == "earbuds":
            box("Case", (0, 0.55, 1.55), (3.4, 2.3, 1.9), main, bevel=0.45)
            box("CaseLid", (0, 1.35, 2.85), (3.4, 0.45, 1.65), accent,
                rot=(-0.55, 0, 0), bevel=0.3)
            ball("CaseLight", (0, -0.68, 1.75), 0.17, gold, seg=10,
                 rings=8)
            for sx in (-1.05, 1.05):
                ball("Bud", (sx, -1.75, 2.15), (0.62, 0.62, 0.72), white,
                     seg=18, rings=12)
                cyl("Stem", (sx, -1.75, 1.25), 0.20, 1.25, white,
                    r_top=0.16, seg=14)
                ball("Tip", (sx * 0.82, -2.25, 2.35), 0.30, accent,
                     seg=12, rings=9)
                torus("BudRing", (sx, -1.75, 1.78), 0.24, 0.055, gold,
                      major=16, minor=8)
        elif shape == "speaker":
            cyl("Body", (0, 0, 2.75), 1.55, 4.1, main, r_top=1.42, seg=28)
            cyl("TopCap", (0, 0, 4.92), 1.42, 0.28, dark, seg=28)
            torus("GlowRing", (0, 0, 4.55), 1.50, 0.09, accent, major=32,
                  minor=8)
            for i in range(5):
                torus("Grille", (0, 0, 1.35 + i * 0.62), 1.56, 0.045,
                      dark, major=32, minor=6)
            ball("Button", (0, -1.52, 4.15), 0.24, gold, seg=12, rings=9)
            torus("Strap", (0, 0, 5.55), 0.85, 0.09, dark,
                  rot=(0, 0.5, 0), major=24, minor=8)
        elif shape == "desk_fan":
            cyl("Base", (0, 0, 0.95), 1.55, 0.5, main, seg=28)
            cyl("Stand", (0, 0.35, 2.15), 0.28, 2.0, dark, seg=16)
            torus("Cage", (0, -0.15, 4.05), 2.05, 0.10, accent,
                  rot=(1.5708, 0, 0), major=40, minor=8)
            torus("CageInner", (0, -0.22, 4.05), 1.45, 0.05, white,
                  rot=(1.5708, 0, 0), major=36, minor=6)
            for i in range(5):
                a = i * 1.2566
                ball("Blade", (0.95 * math.cos(a), -0.05,
                               4.05 + 0.95 * math.sin(a)),
                     (0.72, 0.14, 0.48), accent, seg=14, rings=10)
            ball("Hub", (0, -0.28, 4.05), 0.48, gold, seg=16, rings=11)
            ball("Knob", (0.85, -0.95, 1.05), 0.24, dark, seg=12, rings=9)
        else:  # shaver
            box("Body", (0, 0, 2.85), (1.85, 1.25, 4.3), main, bevel=0.42)
            box("Head", (0, -0.18, 5.25), (1.95, 1.05, 0.75), accent,
                bevel=0.18)
            for sx in (-0.48, 0.48):
                cyl("Foil", (sx, -0.78, 5.25), 0.36, 0.14, white,
                    rot=(1.5708, 0, 0), seg=20)
            box("Display", (0, -0.68, 3.65), (1.05, 0.08, 1.25), dark,
                bevel=0.06)
            ball("Power", (0, -0.70, 2.25), 0.26, gold, seg=12, rings=9)
            for i in range(4):
                torus("Grip", (0, 0, 1.25 + i * 0.42), 0.98, 0.05, dark,
                      major=24, minor=6)
    elif shape in ("logo_palm", "logo_pyramid", "logo_falcon"):
        cyl("Disc", (0, 0.55, 3.1), 2.9, 0.55, white, rot=(1.5708, 0, 0),
            seg=40)
        torus("DiscRing", (0, 0.22, 3.1), 2.9, 0.13, gold,
              rot=(1.5708, 0, 0), major=44, minor=10)
        box("Stand", (0, 0.35, 0.55), (3.6, 1.5, 0.45), dark, bevel=0.08)
        if shape == "logo_palm":
            limb("Trunk", (0, -0.05, 1.55), (0.35, -0.05, 4.15), 0.24,
                 trunk)
            for i in range(7):
                a = -1.25 + i * 0.42
                limb("Frond", (0.35, -0.05, 4.15),
                     (0.35 + 2.05 * math.sin(a), -0.05,
                      4.15 + 1.25 * math.cos(a) - 0.55 * abs(math.sin(a))),
                     0.11, main, r2=0.03)
            for dx in (-0.42, 0.42):
                ball("Date", (0.35 + dx, -0.12, 3.78), 0.27, gold,
                     seg=12, rings=9)
            torus("Sand", (0, -0.08, 1.55), 1.35, 0.13, accent,
                  rot=(1.5708, 0, 0), arc=180, major=28, minor=8)
        elif shape == "logo_pyramid":
            prism("Pyramid", (-0.45, -0.05, 3.0), 3.7, 0.65, 3.1, main)
            prism("PyramidSmall", (1.45, -0.02, 2.35), 2.1, 0.6, 1.85,
                  accent)
            ball("Sun", (1.55, -0.10, 4.75), 0.55, gold, seg=18, rings=12)
            box("BaseLine", (0, -0.08, 1.42), (4.3, 0.22, 0.20), gold)
            for i in range(4):
                box("StepLine", (-0.45, -0.42, 2.05 + i * 0.62),
                    (3.1 - i * 0.72, 0.08, 0.10), white)
        else:  # falcon
            ball("Body", (0, -0.05, 3.15), (0.95, 0.45, 1.45), main,
                 seg=20, rings=14)
            ball("Head", (0, -0.08, 4.85), 0.62, white, seg=18, rings=12)
            cone("Beak", (0, -0.62, 4.68), 0.30, 0.75, gold,
                 rot=(-1.85, 0, 0), seg=12)
            for sx in (-1, 1):
                ball("Wing", (sx * 1.55, 0.02, 3.85), (1.45, 0.32, 0.62),
                     accent, seg=18, rings=12)
                ball("Eye", (sx * 0.30, -0.58, 5.02), 0.11, dark, seg=10,
                     rings=8)
            prism("Tail", (0, 0.02, 1.55), 1.25, 0.4, 1.15, accent)
            torus("Arc", (0, 0.05, 3.1), 2.35, 0.09, gold,
                  rot=(1.5708, 0, 0), arc=210, start=165, major=36,
                  minor=8)
    elif shape in ("hedgehog", "squirrel", "raccoon", "dragonfly",
                   "chameleon", "platypus", "axolotl"):
        cyl("Stage", (0, 0, 0.28), 4.3, 0.55, leaf, seg=36)
        if shape == "dragonfly":
            limb("Body", (0, 1.9, 2.5), (0, -2.5, 2.9), 0.34, main,
                 r2=0.16)
            ball("Head", (0, 2.25, 2.65), 0.58, accent, seg=18, rings=12)
            for sx in (-1, 1):
                ball("Eye", (sx * 0.38, 2.62, 2.85), 0.30, dark, seg=14,
                     rings=10)
                ball("WingF", (sx * 2.25, 1.15, 3.25), (2.15, 0.85, 0.10),
                     white, seg=20, rings=12)
                ball("WingB", (sx * 2.0, -0.35, 3.15), (1.85, 0.72, 0.10),
                     accent, seg=20, rings=12)
                for i in range(3):
                    limb("Leg", (sx * 0.35, 1.4 - i * 0.8, 2.35),
                         (sx * 1.25, 1.1 - i * 0.8, 0.75), 0.075, dark)
            for i in range(5):
                torus("Segment", (0, 1.2 - i * 0.75, 2.58 + i * 0.07),
                      0.34 - i * 0.035, 0.05, gold, rot=(1.5708, 0, 0),
                      major=18, minor=8)
            cyl("Reed", (-2.9, -2.4, 1.7), 0.10, 3.4, leaf, seg=10)
            ball("ReedTop", (-2.9, -2.4, 3.65), 0.30, trunk, seg=12,
                 rings=9)
        elif shape == "axolotl":
            cyl("Water", (0, 0, 0.62), 4.15, 0.25, water, seg=36)
            ball("Body", (0, -0.3, 1.55), (1.25, 2.15, 0.85), main,
                 seg=22, rings=14)
            ball("Head", (0, 1.85, 1.75), (1.35, 1.05, 0.80), main,
                 seg=22, rings=14)
            for sx in (-1, 1):
                for i in range(3):
                    limb("Gill", (sx * 1.15, 2.15 - i * 0.28, 2.05),
                         (sx * 2.25, 2.55 - i * 0.55, 2.45 - i * 0.28),
                         0.13, accent, r2=0.05)
                ball("Eye", (sx * 0.55, 2.72, 2.05), 0.15, dark, seg=10,
                     rings=8)
                limb("Arm", (sx * 1.05, 0.85, 1.15), (sx * 1.95, 0.45, 0.72),
                     0.20, main, r2=0.13)
                limb("Leg", (sx * 1.05, -1.55, 1.15),
                     (sx * 1.95, -1.95, 0.72), 0.20, main, r2=0.13)
            ball("Tail", (0, -2.75, 1.45), (0.55, 1.25, 0.62), accent,
                 seg=18, rings=12)
            for i in range(5):
                ball("Bubble", (-2.6 + i * 1.3, -3.0, 1.15 + (i % 3) * 0.55),
                     0.20, white, seg=10, rings=8)
        else:
            ball("Body", (0, -0.25, 1.85), (1.55, 2.05, 1.25), main,
                 seg=24, rings=16)
            ball("Belly", (0, -1.15, 1.55), (1.15, 1.15, 0.95), accent,
                 seg=20, rings=14)
            ball("Head", (0, 1.85, 2.55), 1.02, main, seg=22, rings=15)
            ball("Muzzle", (0, 2.72, 2.30), (0.58, 0.55, 0.45), accent,
                 seg=16, rings=11)
            ball("Nose", (0, 3.22, 2.45), 0.20, dark, seg=12, rings=9)
            for sx in (-1, 1):
                ball("Eye", (sx * 0.42, 2.62, 2.92), 0.15, dark, seg=10,
                     rings=8)
                cone("Ear", (sx * 0.68, 1.72, 3.62), 0.36, 0.85,
                     accent if shape == "fennec" else main, seg=12)
                for sy in (0.95, -1.45):
                    limb("Leg", (sx * 1.05, sy, 1.25),
                         (sx * 1.45, sy, 0.55), 0.30, main, r2=0.22)
                    ball("Paw", (sx * 1.48, sy + 0.22, 0.52), 0.34,
                         accent, seg=12, rings=9)
            if shape == "hedgehog":
                for i in range(26):
                    a = i * 2.39996
                    x = 1.45 * math.cos(a)
                    y = -0.35 + 1.75 * math.sin(a)
                    cone("Spine", (x, y, 2.55 + 0.55 * math.cos(i * 1.7)),
                         0.17, 0.85, trunk, rot=(0.55 * math.sin(a),
                         0.55 * math.cos(a), 0), seg=8)
            elif shape == "squirrel":
                for i in range(5):
                    ball("Tail", (0, -2.35 - i * 0.28, 1.65 + i * 0.62),
                         0.78 - i * 0.07, accent, seg=16, rings=11)
                ball("Nut", (0, 2.15, 1.35), 0.42, trunk, seg=14, rings=10)
                cone("NutTop", (0, 2.15, 1.78), 0.46, 0.35, leaf, seg=14)
            elif shape == "raccoon":
                box("Mask", (0, 2.58, 2.92), (1.55, 0.30, 0.52), dark,
                    bevel=0.12)
                for i in range(4):
                    torus("TailRing", (0, -2.45 - i * 0.42, 1.55 + i * 0.30),
                          0.52 - i * 0.05, 0.20, dark if i % 2 else accent,
                          rot=(1.25, 0, 0), major=18, minor=9)
            elif shape == "chameleon":
                limb("Branch", (-3.4, 0, 1.05), (3.4, 0, 1.35), 0.24, trunk)
                cone("Casque", (0, 1.72, 3.85), 0.62, 1.05, accent, seg=14)
                for sx in (-1, 1):
                    ball("EyeTurret", (sx * 0.78, 2.25, 2.95), 0.38, accent,
                         seg=14, rings=10)
                for i in range(6):
                    cone("Crest", (0, 1.25 - i * 0.55, 3.25 - i * 0.10),
                         0.24, 0.62, gold, seg=10)
                torus("TailCurl", (0, -2.85, 1.65), 0.72, 0.20, main,
                      rot=(0, 1.5708, 0), arc=300, major=24, minor=9)
            elif shape == "platypus":
                ball("Bill", (0, 3.05, 2.22), (0.78, 0.72, 0.28), dark,
                     seg=18, rings=12)
                ball("Tail", (0, -2.75, 1.25), (0.95, 1.35, 0.34), trunk,
                     seg=18, rings=12)
                cyl("Pond", (0, 0, 0.60), 4.05, 0.22, water, seg=36)
    else:  # nature
        if shape == "mushroom":
            for i in range(9):
                a = i * 2.39996
                r = 1.2 + (i % 4) * 1.25
                x, y = r * math.cos(a), r * math.sin(a) * 0.8
                h = 1.5 + (i % 3) * 0.85
                cyl("Stem", (x, y, h / 2 + 0.2), 0.34, h, white,
                    r_top=0.26, seg=14)
                ball("Cap", (x, y, h + 0.55), (1.0, 1.0, 0.55),
                     accent if i % 2 else main, seg=20, rings=12)
                for j in range(3):
                    ball("Spot", (x - 0.45 + j * 0.45, y - 0.55,
                                  h + 0.92), 0.14, white, seg=10, rings=8)
            for x, y in ((-5.6, 3.4), (5.8, 3.2), (-6.2, -2.8)):
                tree(x, y, 1.25, trunk, leaf, pine=True)
            for i in range(7):
                ball("Firefly", (-4.5 + i * 1.5, -3.8, 1.4 + (i % 3) * 0.6),
                     0.13, gold, seg=10, rings=8)
        elif shape == "kelp":
            box("Sand", (0, 0, 0.18), (15.0, 10.5, 0.36),
                mat("V27Sand", (0.88, 0.80, 0.62), roughness=1.0))
            for i in range(11):
                x = -6.0 + i * 1.2
                for j in range(4):
                    ball("KelpLeaf", (x + 0.35 * math.sin(j * 1.4 + i),
                                      -2.5 + (i % 3) * 2.2,
                                      1.1 + j * 1.35),
                         (0.42, 0.16, 0.95), leaf if j % 2 else accent,
                         seg=14, rings=10)
                limb("KelpStem", (x, -2.5 + (i % 3) * 2.2, 0.35),
                     (x + 0.5, -2.5 + (i % 3) * 2.2, 5.6), 0.07, trunk)
            for i in range(6):
                ball("Fish", (-5.0 + i * 2.0, -4.2, 2.2 + (i % 3) * 0.8),
                     (0.55, 0.22, 0.30), gold if i % 2 else accent,
                     seg=14, rings=10)
                cone("FishTail", (-5.65 + i * 2.0, -4.2,
                                  2.2 + (i % 3) * 0.8), 0.30, 0.55,
                     accent, rot=(0, -1.5708, 0), seg=10)
            for i in range(8):
                ball("Bubble", (-6.3 + i * 1.8, 3.8, 1.2 + (i % 4) * 1.1),
                     0.18, white, seg=10, rings=8)
        elif shape in ("glacier_lake", "frozen_lake"):
            cyl("Lake", (0, -0.8, 0.28), 6.4, 0.42, water, seg=40)
            for i in range(7):
                a = i * 0.897
                ball("IceFloe", (4.6 * math.cos(a), -0.8 + 3.6 * math.sin(a),
                                 0.62), (1.05, 0.8, 0.28), white,
                     seg=16, rings=10)
            for x, h in ((-5.8, 6.8), (0, 8.6), (5.8, 6.2)):
                cone("Peak", (x, 4.4, h / 2), 3.4, h, accent, seg=20)
                cone("SnowCap", (x, 4.4, h - 0.85), 1.35, 1.9, white,
                     seg=20)
            if shape == "glacier_lake":
                box("Glacier", (0, 3.0, 1.55), (7.5, 2.6, 3.1), white,
                    bevel=0.25)
                for i in range(5):
                    cone("IceSpike", (-3.2 + i * 1.6, 2.2, 3.6), 0.55,
                         1.7, accent, seg=12)
            else:
                for i in range(6):
                    box("Crack", (-4.5 + i * 1.8, -1.6 + (i % 3), 0.55),
                        (1.5, 0.09, 0.05), white, rot=(0, 0, i * 0.55))
                for x in (-5.4, 5.4):
                    tree(x, -3.6, 1.15, trunk, leaf, pine=True)
            ball("Sun", (5.6, 3.2, 7.4), 0.72, gold, seg=18, rings=12)
        else:  # canyon_river
            for sx in (-1, 1):
                for i in range(4):
                    box("Cliff", (sx * (4.6 + i * 0.85), 0.4 - i * 0.35,
                                  1.5 + i * 1.05),
                        (3.4 - i * 0.35, 11.5 - i * 0.8, 3.0 + i * 1.4),
                        main if i % 2 else accent, bevel=0.18)
                for i in range(4):
                    tree(sx * 6.4, -4.2 + i * 2.7, 0.95, trunk, leaf)
            box("River", (0, 0, 0.30), (4.6, 13.5, 0.45), water)
            for i in range(7):
                ball("Rapid", (-1.2 + (i % 3) * 1.2, -5.4 + i * 1.75, 0.68),
                     0.42, white, seg=12, rings=9)
            box("Raft", (0, -1.4, 0.85), (2.5, 3.4, 0.45),
                mat("V27Raft", (0.92, 0.55, 0.30), roughness=0.6),
                bevel=0.18)
            ball("Rafter", (0, -1.4, 1.75), (0.45, 0.45, 0.85), gold,
                 seg=14, rings=10)
            ball("Sun", (0, 5.8, 8.2), 0.85, gold, seg=18, rings=12)
    for i in range(6):
        a = i * 1.047 + seed * 0.11
        ball("V27Orb", (7.6 * math.cos(a), 7.6 * math.sin(a), 0.55),
             0.28, gold if i % 2 else accent, seg=11, rings=8)


def _make_v27_builder(shape, c1, c2, seed):
    return lambda: _v27_build(shape, c1, c2, seed)


# v27 scenes (+36)
_SCENE_ROWS.extend([
    ('CRAFT_ROOM', 'غرفة حرف يدوية', 'غرف', 'HOME',
     _make_v27_builder('room', (0.9, 0.84, 0.74), (0.85, 0.5, 0.35), 0),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('READING_NOOK', 'ركن قراءة', 'غرف', 'HOME',
     _make_v27_builder('room', (0.82, 0.78, 0.7), (0.45, 0.6, 0.5), 1),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('PET_ROOM', 'غرفة حيوانات أليفة', 'غرف', 'HOME',
     _make_v27_builder('room', (0.88, 0.86, 0.8), (0.95, 0.7, 0.4), 2),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('PLANT_ROOM', 'غرفة نباتات داخلية', 'غرف', 'HOME',
     _make_v27_builder('room', (0.85, 0.9, 0.82), (0.35, 0.7, 0.42), 3),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('HOME_OFFICE_NOOK', 'ركن مكتب منزلي', 'غرف', 'HOME',
     _make_v27_builder('room', (0.8, 0.82, 0.88), (0.4, 0.55, 0.85), 4),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('HAGIA_SOPHIA', 'آيا صوفيا', 'مشاهد', 'HOME',
     _make_v27_builder('hagia', (0.88, 0.8, 0.7), (0.55, 0.62, 0.75), 5),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SAGRADA_FAMILIA', 'ساغرادا فاميليا', 'مشاهد', 'HOME',
     _make_v27_builder('sagrada', (0.9, 0.84, 0.72), (0.75, 0.55, 0.4), 6),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BURJ_AL_ARAB', 'برج العرب', 'مشاهد', 'HOME',
     _make_v27_builder('sail', (0.92, 0.94, 0.96), (0.35, 0.65, 0.9), 7),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('TOWER_BRIDGE', 'جسر البرج', 'مشاهد', 'HOME',
     _make_v27_builder('tower_bridge', (0.75, 0.82, 0.88), (0.4, 0.65, 0.85), 8),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ITSUKUSHIMA_GATE', 'بوابة إيتسوكوشيما', 'مشاهد', 'HOME',
     _make_v27_builder('torii', (0.9, 0.45, 0.3), (0.35, 0.65, 0.85), 9),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('CHATEAU_CHENONCEAU', 'قصر شينونسو', 'مشاهد', 'HOME',
     _make_v27_builder('chateau', (0.9, 0.86, 0.78), (0.5, 0.65, 0.75), 10),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('FENCING_PISTE', 'ميدان مبارزة', 'ألعاب', 'WORLD',
     _make_v27_builder('fencing', (0.45, 0.6, 0.75), (0.95, 0.95, 0.94), 11),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SQUASH_COURT', 'ملعب اسكواش', 'ألعاب', 'WORLD',
     _make_v27_builder('squash', (0.88, 0.8, 0.65), (0.85, 0.4, 0.35), 12),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('CRICKET_FIELD', 'ملعب كريكت', 'ألعاب', 'WORLD',
     _make_v27_builder('cricket', (0.4, 0.72, 0.42), (0.9, 0.85, 0.7), 13),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SKI_JUMP', 'قفز تزلجي', 'ألعاب', 'WORLD',
     _make_v27_builder('ski_jump', (0.92, 0.95, 0.98), (0.4, 0.65, 0.9), 14),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('RICE_COOKER', 'طباخة أرز', 'منتجات', 'HOME',
     _make_v27_builder('rice_cooker', (0.92, 0.92, 0.94), (0.35, 0.6, 0.9), 15),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('FITNESS_BAND', 'سوار لياقة', 'منتجات', 'HOME',
     _make_v27_builder('fitness_band', (0.25, 0.27, 0.33), (0.4, 0.9, 0.7), 16),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('WIRELESS_EARBUDS', 'سماعات لاسلكية', 'منتجات', 'HOME',
     _make_v27_builder('earbuds', (0.94, 0.94, 0.96), (0.45, 0.7, 0.95), 17),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('PORTABLE_SPEAKER', 'مكبر صوت محمول', 'منتجات', 'HOME',
     _make_v27_builder('speaker', (0.3, 0.32, 0.38), (0.95, 0.6, 0.35), 18),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('DESK_FAN', 'مروحة مكتب', 'منتجات', 'HOME',
     _make_v27_builder('desk_fan', (0.9, 0.92, 0.94), (0.5, 0.75, 0.9), 19),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ELECTRIC_SHAVER', 'ماكينة حلاقة كهربائية', 'منتجات', 'HOME',
     _make_v27_builder('shaver', (0.35, 0.38, 0.45), (0.85, 0.88, 0.9), 20),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_PALM', 'شعار نخلة', 'شعارات', 'FONT_DATA',
     _make_v27_builder('logo_palm', (0.4, 0.75, 0.45), (0.79, 0.66, 0.42), 21),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_PYRAMID', 'شعار هرم', 'شعارات', 'FONT_DATA',
     _make_v27_builder('logo_pyramid', (0.9, 0.72, 0.45), (0.79, 0.66, 0.42), 22),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_FALCON', 'شعار صقر', 'شعارات', 'FONT_DATA',
     _make_v27_builder('logo_falcon', (0.55, 0.6, 0.7), (0.95, 0.75, 0.4), 23),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('HEDGEHOG', 'قنفذ', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('hedgehog', (0.62, 0.5, 0.38), (0.9, 0.8, 0.65), 24),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SQUIRREL', 'سنجاب', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('squirrel', (0.85, 0.55, 0.35), (0.95, 0.85, 0.7), 25),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('RACCOON', 'راكون', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('raccoon', (0.6, 0.62, 0.66), (0.3, 0.3, 0.34), 26),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('DRAGONFLY', 'يعسوب', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('dragonfly', (0.35, 0.75, 0.85), (0.7, 0.9, 0.95), 27),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('CHAMELEON', 'حرباء', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('chameleon', (0.45, 0.8, 0.45), (0.9, 0.85, 0.4), 28),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('PLATYPUS', 'خلد الماء', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('platypus', (0.55, 0.42, 0.3), (0.85, 0.7, 0.5), 29),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('AXOLOTL', 'أكسولوتل', 'موديلات', 'MESH_UVSPHERE',
     _make_v27_builder('axolotl', (0.95, 0.75, 0.8), (0.9, 0.5, 0.6), 30),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MUSHROOM_FOREST', 'غابة فطر', 'طبيعة', 'WORLD',
     _make_v27_builder('mushroom', (0.5, 0.7, 0.48), (0.9, 0.45, 0.4), 31),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('KELP_FOREST', 'غابة أعشاب بحرية', 'طبيعة', 'WORLD',
     _make_v27_builder('kelp', (0.3, 0.65, 0.6), (0.45, 0.85, 0.55), 32),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('GLACIER_LAKE', 'بحيرة جليدية', 'طبيعة', 'WORLD',
     _make_v27_builder('glacier_lake', (0.88, 0.94, 0.98), (0.45, 0.75, 0.92), 33),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('CANYON_RIVER', 'نهر أخدود', 'طبيعة', 'WORLD',
     _make_v27_builder('canyon_river', (0.88, 0.6, 0.42), (0.35, 0.7, 0.85), 34),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('FROZEN_LAKE', 'بحيرة متجمدة', 'طبيعة', 'WORLD',
     _make_v27_builder('frozen_lake', (0.9, 0.95, 0.99), (0.6, 0.8, 0.92), 35),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
])


def _v28_build(shape, c1, c2, seed):
    """v28 parametric scene builders: real low-poly geometry per shape."""
    main, accent, dark, white, gold = _v23_mats(
        c1, c2, glow=shape in ("golden_temple", "logo_compass"))
    leaf = mat("V28Leaf", (0.34, 0.62, 0.38), roughness=0.9)
    trunk = mat("V28Trunk", (0.42, 0.30, 0.20), roughness=0.95)
    water = mat("V28Water", (0.28, 0.58, 0.85), roughness=0.14)
    if shape == "room":
        _v23_room(c1, c2, seed)
        for i in range(5):
            box("V28Cube", (-3.2 + i * 1.6, -2.0, 0.55 + (i % 2) * 0.5),
                (0.85, 0.85, 0.85), accent if i % 2 else gold, bevel=0.08)
        for i in range(4):
            cyl("V28Spool", (3.55, -1.6 + i * 0.95, 0.75), 0.30, 1.1,
                accent if i % 2 else main, seg=14)
        torus("V28RugRing", (0, -0.6, 0.08), 1.55, 0.09, gold,
              major=32, minor=8)
        return
    if shape == "pool_room":
        _room_shell(wall_color=tuple(min(1.0, v + 0.05) for v in c1),
                    floor_color=(0.82, 0.86, 0.88))
        box("Pool", (0, -0.4, 0.42), (6.4, 4.2, 0.85), white, bevel=0.12)
        box("PoolWater", (0, -0.4, 0.92), (5.9, 3.7, 0.18), water)
        for i in range(4):
            box("Lane", (-2.2 + i * 1.45, -0.4, 1.04), (0.14, 3.7, 0.05),
                accent)
        for sx in (-2.7, 2.7):
            cyl("Ladder", (sx, -2.75, 1.05), 0.07, 1.7, gold, seg=10)
        for i in range(3):
            box("Lounger", (-3.1 + i * 3.1, 2.55, 0.55), (1.7, 0.85, 0.35),
                accent if i % 2 else main, bevel=0.1)
            cyl("UmbrellaPole", (-3.1 + i * 3.1, 2.95, 1.45), 0.06, 2.2,
                dark, seg=8)
            cone("Umbrella", (-3.1 + i * 3.1, 2.95, 2.75), 1.05, 0.65,
                 gold if i % 2 else accent, seg=18)
        for i in range(5):
            ball("FloatRing", (-2.4 + i * 1.2, -0.4 + (i % 2) * 1.1, 1.12),
                 0.34, gold if i % 2 else accent, seg=14, rings=10)
        return
    ground_disc(8.8, water if shape in ("mont", "golden_temple",
                                        "falls_bridge", "rowing",
                                        "beach_soccer", "salt_marsh",
                                        "black_sand")
                else mat("V28Ground", (0.54, 0.62, 0.50),
                         roughness=1.0), "Ground")
    if shape == "borobudur":
        for i in range(6):
            box("Tier", (0, 0.5, 0.55 + i * 0.82),
                (11.5 - i * 1.55, 9.5 - i * 1.3, 0.82),
                main if i % 2 else accent, bevel=0.05)
        cyl("MainStupa", (0, 0.5, 6.15), 1.85, 1.7, main, r_top=0.9,
            seg=24)
        cone("StupaTop", (0, 0.5, 7.75), 0.75, 1.6, gold, seg=18)
        for ring, (radius, count, z) in enumerate(
                ((4.6, 12, 3.35), (3.4, 10, 4.2), (2.3, 8, 5.05))):
            for i in range(count):
                a = i * 6.28318 / count + ring * 0.3
                x = radius * math.cos(a)
                y = 0.5 + radius * 0.82 * math.sin(a)
                ball("BellStupa", (x, y, z), (0.52, 0.52, 0.72), white,
                     seg=14, rings=10)
                cone("BellTip", (x, y, z + 0.85), 0.20, 0.55, gold, seg=10)
        box("Stair", (0, -4.35, 2.2), (1.9, 3.6, 0.4), white,
            rot=(-0.62, 0, 0))
        for x in (-6.4, 6.4):
            tree(x, 3.8, 1.3, trunk, leaf)
    elif shape == "mont":
        cone("Island", (0, 0.6, 2.4), 6.2, 4.8, accent, seg=28)
        cyl("WaterRing", (0, 0, 0.12), 8.4, 0.22, water, seg=40)
        for i in range(4):
            cyl("VillageRing", (0, 0.6, 2.1 + i * 1.25), 4.7 - i * 1.05,
                1.25, main if i % 2 else white, r_top=4.15 - i * 1.05,
                seg=28)
            for j in range(7):
                a = j * 0.897 + i * 0.4
                r = 4.45 - i * 1.05
                box("House", (r * math.cos(a), 0.6 + r * math.sin(a),
                              2.35 + i * 1.25), (0.85, 0.7, 0.95),
                    accent if j % 2 else gold, bevel=0.05)
        box("Abbey", (0, 0.6, 7.65), (3.4, 2.8, 2.3), white, bevel=0.07)
        prism("AbbeyRoof", (0, 0.6, 9.35), 3.8, 3.2, 1.5, dark)
        cyl("Spire", (0, 0.6, 10.9), 0.42, 2.6, accent, r_top=0.10,
            seg=14)
        ball("SpireBall", (0, 0.6, 12.45), 0.30, gold, seg=12, rings=9)
        box("Causeway", (0, -6.4, 0.45), (2.0, 5.2, 0.5), white)
    elif shape == "zayed":
        box("Courtyard", (0, -1.2, 0.22), (13.5, 8.5, 0.45), white,
            bevel=0.08)
        box("Hall", (0, 2.2, 2.35), (10.5, 4.6, 4.7), main, bevel=0.08)
        ball("MainDome", (0, 2.2, 5.85), (2.9, 2.9, 2.15), white,
             seg=26, rings=15)
        cone("DomeFinial", (0, 2.2, 8.45), 0.34, 1.35, gold, seg=12)
        for sx in (-3.6, 3.6):
            ball("SideDome", (sx, 2.2, 5.05), (1.85, 1.85, 1.45), white,
                 seg=22, rings=13)
            cone("SideFinial", (sx, 2.2, 6.95), 0.26, 1.0, gold, seg=10)
        for sx, sy in ((-6.1, -1.8), (6.1, -1.8), (-6.1, 4.4), (6.1, 4.4)):
            cyl("Minaret", (sx, sy, 5.0), 0.42, 10.0, white, r_top=0.30,
                seg=16)
            cone("MinaretTop", (sx, sy, 10.85), 0.68, 1.9, accent, seg=16)
            torus("Balcony", (sx, sy, 7.6), 0.58, 0.11, gold, major=20,
                  minor=8)
        for i in range(9):
            box("Arch", (-4.4 + i * 1.1, -0.18, 2.5), (0.72, 0.10, 2.6),
                accent)
        cyl("Pool", (0, -4.6, 0.55), 2.5, 0.35, water, seg=32)
        for x in (-5.2, 5.2):
            tree(x, -4.4, 1.0, trunk, leaf)
    elif shape == "golden_temple":
        box("Lake", (0, 0, 0.16), (15.5, 11.0, 0.32), water)
        box("Causeway", (0, -4.4, 0.75), (2.4, 6.4, 0.55), white)
        box("Base", (0, 0.8, 1.05), (6.8, 5.6, 1.35), white, bevel=0.08)
        box("Temple", (0, 0.8, 3.15), (5.2, 4.2, 3.1), main, bevel=0.08)
        ball("Dome", (0, 0.8, 5.35), (2.15, 2.15, 1.55), gold,
             seg=24, rings=14)
        cone("Finial", (0, 0.8, 7.35), 0.42, 1.5, gold, seg=12)
        for sx, sy in ((-2.9, -1.2), (2.9, -1.2), (-2.9, 2.8), (2.9, 2.8)):
            cyl("CornerTower", (sx, sy, 3.35), 0.62, 4.1, main, seg=16)
            ball("CornerDome", (sx, sy, 5.85), 0.82, gold, seg=18,
                 rings=12)
        for i in range(5):
            box("Window", (-1.9 + i * 0.95, -1.38, 3.2), (0.58, 0.09, 1.35),
                dark)
        box("Door", (0, -1.38, 2.05), (1.25, 0.10, 2.1), trunk)
        for i in range(6):
            ball("Lamp", (-5.5 + i * 2.2, -5.6, 1.15), 0.22, gold,
                 seg=11, rings=8)
    elif shape == "table_mountain":
        box("Table", (0, 1.4, 4.35), (12.5, 5.8, 3.3), main, bevel=0.35)
        box("TableTop", (0, 1.4, 6.25), (12.9, 6.1, 0.55), leaf,
            bevel=0.15)
        for i in range(5):
            box("CliffStripe", (-4.8 + i * 2.4, -1.62, 4.2),
                (1.15, 0.18, 3.0), accent if i % 2 else white)
        cone("DevilPeak", (-7.6, 1.8, 3.2), 3.0, 6.4, accent, seg=20)
        cone("LionHead", (7.7, 1.6, 2.7), 2.7, 5.4, accent, seg=20)
        box("City", (0, -3.6, 0.75), (11.5, 3.4, 1.5), white, bevel=0.1)
        for i in range(9):
            h = 1.1 + (i % 4) * 0.55
            box("Building", (-5.0 + i * 1.25, -3.6, 1.5 + h / 2),
                (0.9, 1.1, h), accent if i % 2 else gold, bevel=0.05)
        box("CableCar", (2.6, -1.1, 5.15), (1.15, 1.0, 1.05), gold,
            bevel=0.12)
        limb("Cable", (2.6, -3.4, 2.4), (2.6, 0.9, 6.7), 0.045, dark)
        for i in range(5):
            ball("Cloud", (-5.2 + i * 2.6, 1.2, 7.35), (1.45, 0.85, 0.48),
                 white, seg=18, rings=11)
        box("Sea", (0, -6.6, 0.20), (16.0, 2.6, 0.4), water)
    elif shape == "falls_bridge":
        box("Gorge", (0, 0, 0.25), (16.0, 12.0, 0.5), accent)
        box("River", (0, -3.4, 0.65), (5.2, 6.5, 0.4), water)
        for sx in (-1, 1):
            box("Cliff", (sx * 5.6, 1.8, 3.4), (5.4, 7.5, 6.8), main,
                bevel=0.25)
            tree(sx * 6.2, 4.2, 1.25, trunk, leaf)
        box("Falls", (0, 2.15, 3.9), (7.6, 0.55, 6.6), white)
        for i in range(7):
            box("FallStripe", (-3.3 + i * 1.1, 1.82, 3.9),
                (0.55, 0.14, 6.3), water)
        box("Deck", (0, -0.9, 6.65), (14.5, 1.9, 0.42), dark)
        limb("ArchL", (-6.8, -0.9, 2.6), (0, -0.9, 6.45), 0.20, accent)
        limb("ArchR", (6.8, -0.9, 2.6), (0, -0.9, 6.45), 0.20, accent)
        for i in range(9):
            cyl("Hanger", (-5.6 + i * 1.4, -0.9, 5.55), 0.05, 2.0, white,
                seg=8)
        for i in range(7):
            ball("Mist", (-3.6 + i * 1.2, 0.9, 1.25 + (i % 3) * 0.5),
                 0.72, white, seg=14, rings=10)
        box("Train", (-2.8, -0.9, 7.35), (4.6, 1.25, 1.05), gold,
            bevel=0.14)
        for i in range(4):
            box("TrainWindow", (-4.4 + i * 1.05, -1.58, 7.45),
                (0.68, 0.08, 0.55), dark)
    elif shape in ("curling", "lacrosse", "beach_soccer", "rowing"):
        if shape == "rowing":
            box("WaterLane", (0, 0, 0.22), (15.5, 8.5, 0.45), water)
            for i in range(5):
                box("LaneLine", (0, -3.2 + i * 1.6, 0.50), (15.5, 0.12, 0.08),
                    white)
                for j in range(7):
                    ball("Buoy", (-6.6 + j * 2.2, -3.2 + i * 1.6, 0.72),
                         0.20, gold if j % 2 else accent, seg=11, rings=8)
            for lane, y in enumerate((-1.6, 1.6)):
                ball("Shell", (0, y, 0.78), (4.6, 0.42, 0.34),
                     gold if lane else accent, seg=22, rings=12)
                for i in range(4):
                    ball("Rower", (-2.4 + i * 1.55, y, 1.45),
                         (0.42, 0.42, 0.72), white, seg=14, rings=10)
                    limb("Oar", (-2.4 + i * 1.55, y, 1.35),
                         (-2.9 + i * 1.55, y + (1.7 if lane else -1.7), 0.62),
                         0.05, trunk)
            box("Dock", (0, 4.85, 0.65), (12.5, 1.3, 0.6), trunk)
            for x in (-5.5, 5.5):
                tree(x, 5.6, 1.05, trunk, leaf)
        else:
            box("Court", (0, 0, 0.16), (13.5, 8.5, 0.32), main, bevel=0.06)
            box("Inner", (0, 0, 0.36), (11.5, 6.5, 0.10), accent)
            for sx in (-5.75, 5.75):
                box("Line", (sx, 0, 0.44), (0.16, 6.5, 0.06), white)
            box("CenterLine", (0, 0, 0.44), (0.16, 6.5, 0.06), white)
            cyl("CenterCircle", (0, 0, 0.44), 1.25, 0.07, white, seg=28)
            if shape == "curling":
                for sx in (-4.3, 4.3):
                    for r, m in ((1.85, accent), (1.25, white), (0.65, dark)):
                        cyl("HouseRing", (sx, 0, 0.47), r, 0.07, m, seg=32)
                    cyl("Button", (sx, 0, 0.52), 0.28, 0.08, gold, seg=18)
                for i, (x, y) in enumerate(((-3.4, 0.8), (-4.9, -0.7),
                                            (1.8, -1.4), (3.2, 1.1))):
                    cyl("Stone", (x, y, 0.68), 0.42, 0.38, dark, seg=20)
                    torus("StoneHandle", (x, y, 0.98), 0.24, 0.06, gold,
                          rot=(1.5708, 0, 0), major=16, minor=8)
                ball("Curler", (0.4, 1.9, 1.35), (0.45, 0.45, 0.9), white,
                     seg=14, rings=10)
                limb("Broom", (0.75, 1.55, 1.15), (1.85, 0.65, 0.48), 0.06,
                     trunk)
            elif shape == "lacrosse":
                for sx in (-4.6, 4.6):
                    box("Goal", (sx, 0, 1.05), (0.35, 2.5, 1.7), white,
                        bevel=0.06)
                    box("GoalNet", (sx * 1.06, 0, 1.05), (0.55, 2.2, 1.45),
                        dark)
                for i, (x, y) in enumerate(((-2.2, -1.2), (0.4, 1.3),
                                            (2.6, -0.8))):
                    ball("Player", (x, y, 1.35), (0.45, 0.45, 0.92),
                         accent if i % 2 else white, seg=14, rings=10)
                    limb("Stick", (x + 0.4, y - 0.3, 1.5),
                         (x + 1.25, y - 0.75, 2.35), 0.055, trunk)
                    torus("StickHead", (x + 1.38, y - 0.82, 2.55), 0.34,
                          0.055, gold, rot=(0.6, 0.3, 0), major=18, minor=8)
                ball("Ball", (1.55, -1.15, 0.68), 0.20, gold, seg=11,
                     rings=8)
            else:  # beach soccer
                box("Sea", (0, 5.35, 0.30), (15.5, 2.8, 0.45), water)
                for sx in (-4.9, 4.9):
                    box("Goal", (sx, 0, 1.15), (0.35, 3.1, 1.95), white,
                        bevel=0.06)
                    box("GoalNet", (sx * 1.07, 0, 1.15), (0.6, 2.8, 1.7),
                        dark)
                ball("Ball", (0, 0, 0.82), 0.48, white, seg=18, rings=12)
                for i in range(5):
                    a = i * 1.2566
                    ball("BallPatch", (0.42 * math.cos(a), -0.30,
                                       0.82 + 0.42 * math.sin(a)), 0.16,
                         dark, seg=10, rings=8)
                for i, (x, y) in enumerate(((-2.4, -1.5), (1.7, 1.4),
                                            (3.1, -1.1))):
                    ball("Player", (x, y, 1.35), (0.45, 0.45, 0.92),
                         accent if i % 2 else gold, seg=14, rings=10)
                for x in (-6.3, 6.3):
                    limb("PalmTrunk", (x, 3.6, 0.3), (x * 0.92, 3.6, 3.6),
                         0.20, trunk)
                    for i in range(6):
                        a = i * 1.047
                        limb("PalmFrond", (x * 0.92, 3.6, 3.6),
                             (x * 0.92 + 1.7 * math.cos(a),
                              3.6 + 1.7 * math.sin(a), 4.25), 0.09, leaf,
                             r2=0.03)
            for x, y in ((-6.8, -4.6), (6.8, -4.6), (-6.8, 4.6), (6.8, 4.6)):
                cyl("FloodPole", (x, y, 2.6), 0.10, 5.2, dark, seg=10)
                ball("FloodLamp", (x, y, 5.45), 0.34, gold, seg=12,
                     rings=9)
    elif shape in ("slow_cooker", "waffle", "popcorn", "blanket",
                   "massage_chair", "smart_mirror"):
        cyl("Pedestal", (0, 0, 0.35), 3.1, 0.7, white, seg=32)
        torus("PedestalRing", (0, 0, 0.72), 3.05, 0.10, gold, major=36,
              minor=8)
        if shape == "slow_cooker":
            cyl("Body", (0, 0, 2.05), 2.0, 2.7, main, r_top=1.85, seg=28)
            cyl("Rim", (0, 0, 3.48), 1.92, 0.28, dark, seg=28)
            ball("GlassLid", (0, 0, 3.78), (1.78, 1.78, 0.62), accent,
                 seg=24, rings=12)
            ball("Knob", (0, 0, 4.48), 0.40, dark, seg=14, rings=10)
            box("Dial", (0, -2.02, 2.05), (1.15, 0.12, 0.85), dark,
                bevel=0.06)
            cyl("DialKnob", (0, -2.14, 2.05), 0.30, 0.16, gold,
                rot=(1.5708, 0, 0), seg=18)
            for sx in (-2.12, 2.12):
                torus("Handle", (sx, 0, 2.75), 0.55, 0.11, dark,
                      rot=(0, 1.5708, 0), major=20, minor=8)
        elif shape == "waffle":
            box("Base", (0, 0, 1.55), (3.9, 3.3, 1.15), main, bevel=0.28)
            box("Lid", (0, 0.55, 3.05), (3.9, 3.1, 0.85), accent,
                rot=(-0.42, 0, 0), bevel=0.24)
            box("Waffle", (0, -0.55, 2.28), (3.0, 2.45, 0.38),
                mat("V28Waffle", (0.92, 0.68, 0.38), roughness=0.8),
                bevel=0.12)
            for i in range(4):
                for j in range(3):
                    box("WaffleCell", (-1.08 + i * 0.72, -1.28 + j * 0.72,
                                       2.52), (0.52, 0.52, 0.10), gold)
            ball("Handle", (0, -1.95, 3.55), 0.34, dark, seg=14, rings=10)
            ball("Light", (1.35, -1.70, 1.75), 0.17, gold, seg=11, rings=8)
        elif shape == "popcorn":
            cyl("Base", (0, 0, 1.25), 1.75, 1.1, main, seg=28)
            cyl("Chamber", (0, 0, 3.05), 1.62, 2.7, accent, r_top=1.45,
                seg=28)
            cone("Roof", (0, 0, 4.95), 1.95, 1.15, main, seg=28)
            ball("RoofBall", (0, 0, 5.75), 0.34, gold, seg=14, rings=10)
            for i in range(14):
                a = i * 2.39996
                ball("Popcorn", (1.05 * math.cos(a), 1.05 * math.sin(a),
                                 2.25 + (i % 5) * 0.42), 0.34, white,
                     seg=12, rings=9)
            box("Door", (0, -1.62, 2.55), (1.65, 0.12, 1.9), dark,
                bevel=0.08)
            ball("Knob", (0.58, -1.75, 2.55), 0.17, gold, seg=11, rings=8)
            for sx in (-1.35, 1.35):
                cyl("Wheel", (sx, 0, 0.78), 0.42, 0.22, dark,
                    rot=(0, 1.5708, 0), seg=18)
        elif shape == "blanket":
            box("BedBase", (0, 0.35, 1.05), (4.6, 5.6, 0.75), white,
                bevel=0.12)
            box("Mattress", (0, 0.35, 1.62), (4.35, 5.35, 0.45), accent,
                bevel=0.14)
            box("Blanket", (0, -0.55, 2.02), (4.5, 3.9, 0.42), main,
                bevel=0.20)
            for i in range(5):
                box("HeatLine", (-1.7 + i * 0.85, -0.55, 2.28),
                    (0.20, 3.55, 0.07), gold)
            box("Pillow", (0, 2.45, 2.05), (3.1, 1.15, 0.55), white,
                bevel=0.22)
            box("Headboard", (0, 3.25, 2.35), (4.6, 0.4, 2.6), trunk,
                bevel=0.1)
            box("Controller", (2.85, -1.7, 1.25), (0.85, 1.35, 0.32), dark,
                bevel=0.12)
            ball("Dial", (2.85, -1.95, 1.48), 0.26, gold, seg=14, rings=10)
            limb("Cord", (2.45, -1.15, 1.15), (1.65, -0.55, 1.85), 0.055,
                 dark)
        elif shape == "massage_chair":
            box("Base", (0, 0.25, 0.95), (3.1, 3.6, 0.65), dark, bevel=0.18)
            box("Seat", (0, -0.15, 1.85), (2.85, 2.7, 0.85), main,
                bevel=0.32)
            box("Back", (0, 1.55, 3.65), (2.85, 0.85, 3.9), main,
                rot=(0.28, 0, 0), bevel=0.36)
            box("Headrest", (0, 2.15, 5.85), (2.15, 0.75, 1.05), accent,
                rot=(0.28, 0, 0), bevel=0.3)
            box("LegRest", (0, -1.95, 1.35), (2.55, 1.7, 0.75), main,
                rot=(-0.35, 0, 0), bevel=0.28)
            for sx in (-1.78, 1.78):
                box("Armrest", (sx, -0.15, 2.75), (0.72, 2.9, 0.65), accent,
                    bevel=0.24)
                box("ArmSide", (sx, -0.15, 1.95), (0.62, 2.7, 1.15), dark,
                    bevel=0.18)
            for i in range(4):
                ball("Roller", (-0.75 + (i % 2) * 1.5, 1.02,
                                3.15 + (i // 2) * 1.35), 0.34, gold,
                     seg=14, rings=10)
            box("Remote", (2.35, -1.55, 2.55), (0.62, 1.05, 0.22), dark,
                rot=(-0.4, 0, 0), bevel=0.08)
        else:  # smart mirror
            box("Frame", (0, 0.25, 3.35), (3.3, 0.42, 5.3), dark, bevel=0.16)
            box("Glass", (0, -0.02, 3.35), (2.95, 0.16, 4.95), main,
                bevel=0.08)
            torus("GlowRing", (0, -0.16, 5.35), 0.62, 0.07, accent,
                  rot=(1.5708, 0, 0), major=28, minor=8)
            ball("SunIcon", (0, -0.20, 5.35), 0.34, gold, seg=16, rings=11)
            for i in range(4):
                box("Widget", (-0.95 + (i % 2) * 1.9, -0.16,
                               4.15 - (i // 2) * 1.15),
                    (1.45, 0.07, 0.82), white, bevel=0.06)
            for i in range(5):
                box("TextLine", (-0.85, -0.17, 2.15 - i * 0.34),
                    (1.7 - (i % 3) * 0.35, 0.06, 0.13), accent)
            box("Stand", (0, 0.55, 0.55), (2.6, 1.5, 0.4), dark, bevel=0.08)
            limb("StandLeg", (0, 0.75, 0.65), (0, 0.35, 1.55), 0.16, dark)
    elif shape in ("logo_camel", "logo_lotus", "logo_compass"):
        cyl("Disc", (0, 0.55, 3.1), 2.9, 0.55, white, rot=(1.5708, 0, 0),
            seg=40)
        torus("DiscRing", (0, 0.22, 3.1), 2.9, 0.13, gold,
              rot=(1.5708, 0, 0), major=44, minor=10)
        box("Stand", (0, 0.35, 0.55), (3.6, 1.5, 0.45), dark, bevel=0.08)
        if shape == "logo_camel":
            ball("Body", (-0.25, -0.05, 3.15), (1.55, 0.42, 0.85), main,
                 seg=22, rings=14)
            ball("Hump", (-0.45, -0.05, 3.95), (0.72, 0.40, 0.62), accent,
                 seg=18, rings=12)
            limb("Neck", (1.05, -0.05, 3.45), (1.85, -0.05, 4.55), 0.34,
                 main, r2=0.26)
            ball("Head", (2.05, -0.05, 4.72), (0.55, 0.34, 0.38), main,
                 seg=16, rings=11)
            for dx in (-1.15, -0.65, 0.55, 1.0):
                limb("Leg", (dx, -0.05, 2.65), (dx, -0.05, 1.55), 0.17,
                     main, r2=0.13)
            limb("Tail", (-1.75, -0.05, 3.35), (-2.15, -0.05, 2.45), 0.11,
                 accent, r2=0.05)
            torus("Dune", (0, -0.08, 1.55), 1.75, 0.13, gold,
                  rot=(1.5708, 0, 0), arc=180, major=32, minor=8)
            ball("Sun", (-1.65, -0.10, 4.95), 0.45, gold, seg=16, rings=11)
        elif shape == "logo_lotus":
            for i in range(7):
                a = -1.15 + i * 0.383
                ball("Petal", (1.65 * math.sin(a), -0.05,
                               2.75 + 1.15 * math.cos(a)),
                     (0.58, 0.30, 1.05), main if i % 2 else accent,
                     seg=18, rings=12)
            ball("Center", (0, -0.12, 3.05), 0.48, gold, seg=16, rings=11)
            torus("WaterArc", (0, -0.08, 2.15), 1.95, 0.12, accent,
                  rot=(1.5708, 0, 0), arc=180, start=180, major=36,
                  minor=8)
            for dx in (-1.55, 1.55):
                ball("Leaf", (dx, -0.05, 2.05), (0.85, 0.28, 0.42), leaf,
                     seg=16, rings=11)
        else:  # compass
            torus("CompassRing", (0, -0.02, 3.25), 2.05, 0.16, main,
                  rot=(1.5708, 0, 0), major=44, minor=10)
            for i in range(8):
                a = i * 0.7854
                box("Tick", (1.78 * math.cos(a), -0.10,
                             3.25 + 1.78 * math.sin(a)),
                    (0.16, 0.10, 0.52 if i % 2 == 0 else 0.34), gold,
                    rot=(0, -a, 0))
            cone("NeedleN", (0, -0.14, 4.15), 0.42, 1.85, accent,
                 seg=14)
            cone("NeedleS", (0, -0.14, 2.35), 0.42, 1.85, dark,
                 rot=(3.1416, 0, 0), seg=14)
            ball("Hub", (0, -0.18, 3.25), 0.34, gold, seg=16, rings=11)
            ball("NorthStar", (0, -0.14, 5.55), 0.30, gold, seg=14,
                 rings=10)
    elif shape in ("otter", "beaver", "porcupine", "armadillo", "sloth",
                   "meerkat", "fennec"):
        cyl("Stage", (0, 0, 0.28), 4.3, 0.55, leaf, seg=36)
        if shape == "sloth":
            limb("Branch", (-3.6, 0, 4.65), (3.6, 0, 4.85), 0.26, trunk)
            for sx in (-1, 1):
                limb("Arm", (sx * 0.85, 0, 3.55), (sx * 1.55, 0, 4.72),
                     0.30, main, r2=0.20)
                limb("Leg", (sx * 0.80, 0, 1.65), (sx * 1.45, 0, 0.72),
                     0.32, main, r2=0.22)
            ball("Body", (0, 0, 2.65), (1.35, 1.05, 1.45), main,
                 seg=24, rings=16)
            ball("Belly", (0, -0.72, 2.45), (1.0, 0.72, 1.1), accent,
                 seg=20, rings=14)
            ball("Head", (0, -0.25, 4.15), 0.92, accent, seg=22, rings=15)
            for sx in (-1, 1):
                ball("EyePatch", (sx * 0.40, -1.02, 4.32), 0.27, dark,
                     seg=14, rings=10)
                ball("Eye", (sx * 0.40, -1.22, 4.38), 0.13, white, seg=10,
                     rings=8)
            ball("Nose", (0, -1.12, 3.95), 0.20, dark, seg=12, rings=9)
            for x in (-3.2, 3.2):
                tree(x, 2.6, 1.2, trunk, leaf)
        elif shape == "meerkat":
            ball("Body", (0, 0, 2.15), (1.05, 0.95, 1.65), main,
                 seg=24, rings=16)
            ball("Belly", (0, -0.62, 1.95), (0.78, 0.62, 1.25), accent,
                 seg=20, rings=14)
            ball("Head", (0, 0, 4.15), 0.88, main, seg=22, rings=15)
            ball("Muzzle", (0, -0.72, 3.92), (0.48, 0.45, 0.38), accent,
                 seg=16, rings=11)
            ball("Nose", (0, -1.12, 4.05), 0.16, dark, seg=11, rings=8)
            for sx in (-1, 1):
                ball("EyePatch", (sx * 0.38, -0.72, 4.42), 0.25, dark,
                     seg=14, rings=10)
                ball("Eye", (sx * 0.38, -0.92, 4.48), 0.12, white, seg=10,
                     rings=8)
                cone("Ear", (sx * 0.72, 0, 4.72), 0.28, 0.55, accent,
                     seg=12)
                limb("Arm", (sx * 0.85, -0.35, 2.75),
                     (sx * 0.42, -0.95, 1.85), 0.22, main, r2=0.15)
                ball("Foot", (sx * 0.72, -0.55, 0.62), (0.42, 0.68, 0.28),
                     accent, seg=14, rings=10)
            limb("Tail", (0, 0.85, 1.05), (0.9, 2.15, 0.62), 0.20, main,
                 r2=0.10)
            cyl("Mound", (0, 0, 0.58), 2.5, 0.35,
                mat("V28Sand", (0.90, 0.80, 0.58), roughness=1.0), seg=28)
        else:
            ball("Body", (0, -0.25, 1.85), (1.55, 2.05, 1.25), main,
                 seg=24, rings=16)
            ball("Belly", (0, -1.15, 1.55), (1.15, 1.15, 0.95), accent,
                 seg=20, rings=14)
            ball("Head", (0, 1.85, 2.55), 1.02, main, seg=22, rings=15)
            ball("Muzzle", (0, 2.72, 2.30), (0.58, 0.55, 0.45), accent,
                 seg=16, rings=11)
            ball("Nose", (0, 3.22, 2.45), 0.20, dark, seg=12, rings=9)
            for sx in (-1, 1):
                ball("Eye", (sx * 0.42, 2.62, 2.92), 0.15, dark, seg=10,
                     rings=8)
                if shape == "fennec":
                    ball("Ear", (sx * 0.78, 1.72, 3.85), (0.48, 0.22, 0.85),
                         accent, seg=16, rings=11)
                else:
                    cone("Ear", (sx * 0.68, 1.72, 3.62), 0.36, 0.85, main,
                         seg=12)
                for sy in (0.95, -1.45):
                    limb("Leg", (sx * 1.05, sy, 1.25),
                         (sx * 1.45, sy, 0.55), 0.30, main, r2=0.22)
                    ball("Paw", (sx * 1.48, sy + 0.22, 0.52), 0.34,
                         accent, seg=12, rings=9)
            if shape == "otter":
                cyl("Pond", (0, 0, 0.60), 4.05, 0.22, water, seg=36)
                limb("Tail", (0, -2.25, 1.35), (0.8, -3.65, 0.85), 0.34,
                     main, r2=0.14)
                ball("Shell", (0, 2.15, 1.35), 0.42, gold, seg=14, rings=10)
            elif shape == "beaver":
                ball("Tail", (0, -2.85, 0.95), (0.95, 1.25, 0.30), dark,
                     seg=18, rings=12)
                box("Teeth", (0, 3.12, 2.02), (0.42, 0.14, 0.42), white)
                for i in range(4):
                    cyl("Log", (-2.9 + i * 0.55, -2.9, 0.72), 0.26, 2.4,
                        trunk, rot=(1.5708, 0, 0.25), seg=12)
            elif shape == "porcupine":
                for i in range(34):
                    a = i * 2.39996
                    x = 1.50 * math.cos(a)
                    y = -0.35 + 1.80 * math.sin(a)
                    cone("Quill", (x, y, 2.60 + 0.60 * math.cos(i * 1.7)),
                         0.13, 1.15, accent if i % 2 else dark,
                         rot=(0.60 * math.sin(a), 0.60 * math.cos(a), 0),
                         seg=8)
            elif shape == "armadillo":
                for i in range(6):
                    torus("ShellBand", (0, 1.15 - i * 0.58, 2.05),
                          1.42 - abs(i - 2.5) * 0.10, 0.24,
                          accent if i % 2 else main, rot=(1.5708, 0, 0),
                          major=28, minor=10)
                limb("Tail", (0, -2.35, 1.45), (0.7, -3.7, 0.80), 0.24,
                     accent, r2=0.08)
            elif shape == "fennec":
                limb("Tail", (0, -2.25, 1.55), (0.9, -3.55, 1.05), 0.42,
                     main, r2=0.24)
                ball("TailTip", (0.95, -3.62, 1.02), 0.30, dark, seg=12,
                     rings=9)
                cyl("Sand", (0, 0, 0.58), 4.05, 0.22,
                    mat("V28Sand2", (0.92, 0.82, 0.60), roughness=1.0),
                    seg=36)
    else:  # nature
        if shape == "cloud_forest":
            cone("Mountain", (0, 2.2, 3.4), 6.4, 6.8, leaf, seg=26)
            for i in range(13):
                a = i * 2.39996
                r = 1.4 + (i % 5) * 1.05
                tree(r * math.cos(a), 0.6 + r * 0.72 * math.sin(a),
                     1.05 + (i % 3) * 0.28, trunk, leaf,
                     pine=(i % 3 == 0))
            for i in range(7):
                ball("Cloud", (-5.4 + i * 1.8, 0.8, 5.6 + (i % 3) * 0.75),
                     (1.55, 0.95, 0.55), white, seg=18, rings=11)
            box("Waterfall", (2.9, -2.5, 2.6), (0.85, 0.35, 5.0), water)
            cyl("Pool", (2.9, -3.4, 0.45), 1.65, 0.4, water, seg=26)
        elif shape == "vineyard":
            for i in range(6):
                box("Terrace", (0, 3.4 - i * 1.35, 0.55 + i * 0.72),
                    (12.5 - i * 0.7, 1.45, 0.72),
                    leaf if i % 2 else accent, bevel=0.06)
                for j in range(7):
                    x = -5.1 + j * 1.7
                    cyl("Post", (x, 3.4 - i * 1.35, 1.35 + i * 0.72), 0.07,
                        1.35, trunk, seg=8)
                    ball("Vine", (x, 3.4 - i * 1.35, 2.05 + i * 0.72),
                         0.52, leaf, seg=14, rings=10)
                    ball("Grapes", (x + 0.35, 3.05 - i * 1.35,
                                    1.72 + i * 0.72), 0.26,
                         mat("V28Grape", (0.55, 0.35, 0.75),
                             roughness=0.45), seg=12, rings=9)
            box("House", (5.6, 4.6, 1.35), (2.6, 2.2, 2.7), white,
                bevel=0.07)
            prism("HouseRoof", (5.6, 4.6, 3.25), 3.1, 2.7, 1.15, accent)
            ball("Sun", (-5.8, 4.4, 7.2), 0.78, gold, seg=18, rings=12)
        elif shape == "salt_marsh":
            box("Water", (0, -2.8, 0.28), (15.5, 5.5, 0.45), water)
            for i in range(6):
                ball("MarshIsland", (-6.0 + i * 2.4, 1.6 - (i % 3) * 1.5,
                                     0.62), (1.65, 1.05, 0.42),
                     leaf if i % 2 else main, seg=18, rings=11)
                for j in range(4):
                    cyl("Reed", (-6.5 + i * 2.4 + j * 0.34,
                                 1.6 - (i % 3) * 1.5, 1.65), 0.055, 2.1,
                        leaf, seg=8)
                    ball("ReedTop", (-6.5 + i * 2.4 + j * 0.34,
                                     1.6 - (i % 3) * 1.5, 2.85), 0.16,
                         trunk, seg=10, rings=8)
            for i in range(5):
                ball("BirdBody", (-4.8 + i * 2.4, -3.4, 3.6 + (i % 2) * 0.7),
                     (0.55, 0.32, 0.32), white, seg=14, rings=10)
                for sx in (-1, 1):
                    ball("BirdWing", (-4.8 + i * 2.4 + sx * 0.72, -3.4,
                                      3.78 + (i % 2) * 0.7),
                         (0.72, 0.28, 0.12), accent, seg=14, rings=10)
            ball("Sun", (5.9, 3.8, 6.4), 0.72, gold, seg=18, rings=12)
        elif shape == "alpine":
            for x, h in ((-5.9, 7.2), (0, 9.0), (5.9, 6.6)):
                cone("Peak", (x, 4.5, h / 2), 3.6, h, accent, seg=20)
                cone("SnowCap", (x, 4.5, h - 0.9), 1.45, 2.0, white, seg=20)
            box("Meadow", (0, -1.2, 0.42), (14.5, 7.5, 0.65), main,
                bevel=0.18)
            for i in range(28):
                a = i * 2.39996
                x = 5.9 * math.cos(a)
                y = -1.2 + 3.1 * math.sin(a)
                ball("Flower", (x, y, 0.98), 0.20,
                     accent if i % 3 else gold, seg=10, rings=8)
                cyl("Stem", (x, y, 0.72), 0.035, 0.45, leaf, seg=6)
            box("Chalet", (-4.7, 1.9, 1.45), (2.9, 2.4, 2.3), trunk,
                bevel=0.07)
            prism("ChaletRoof", (-4.7, 1.9, 3.15), 3.5, 3.0, 1.25, dark)
            for x in (4.9, 6.1):
                tree(x, 1.7, 1.2, trunk, leaf, pine=True)
            ball("Sun", (5.7, 3.4, 7.8), 0.75, gold, seg=18, rings=12)
        else:  # black_sand
            box("Sand", (0, -1.4, 0.32), (15.5, 8.0, 0.65), main)
            box("Sea", (0, 4.7, 0.38), (15.5, 4.2, 0.55), water)
            for i in range(6):
                ball("Wave", (-6.2 + i * 2.5, 3.15, 0.78), (1.05, 0.42, 0.30),
                     white, seg=16, rings=10)
            for i in range(5):
                cone("Basalt", (-5.6 + i * 1.05, 1.15, 1.9 + (i % 3) * 0.55),
                     0.52, 3.8 + (i % 3) * 1.1, dark, seg=8)
            cone("Volcano", (5.9, 3.9, 3.1), 3.1, 6.2, dark, seg=22)
            ball("Lava", (5.9, 3.9, 6.35), 0.72,
                 mat("V28Lava", (0.98, 0.48, 0.22),
                     emission=(0.98, 0.42, 0.18), emission_strength=1.8),
                 seg=16, rings=11)
            for i in range(4):
                ball("Puffin", (-1.5 + i * 1.35, -2.8, 1.05),
                     (0.42, 0.42, 0.62), dark, seg=14, rings=10)
                ball("PuffinFace", (-1.5 + i * 1.35, -3.18, 1.48), 0.30,
                     white, seg=12, rings=9)
                cone("PuffinBeak", (-1.5 + i * 1.35, -3.52, 1.42), 0.17,
                     0.42, gold, rot=(-1.5708, 0, 0), seg=10)
            ball("Sun", (-6.0, 4.6, 6.8), 0.78, gold, seg=18, rings=12)
    for i in range(6):
        a = i * 1.047 + seed * 0.11
        ball("V28Orb", (7.6 * math.cos(a), 7.6 * math.sin(a), 0.55),
             0.28, gold if i % 2 else accent, seg=11, rings=8)


def _make_v28_builder(shape, c1, c2, seed):
    return lambda: _v28_build(shape, c1, c2, seed)


# v28 scenes (+36)
_SCENE_ROWS.extend([
    ('SEWING_ROOM', 'غرفة خياطة', 'غرف', 'HOME',
     _make_v28_builder('room', (0.9, 0.85, 0.78), (0.85, 0.55, 0.65), 0),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('BOARD_GAME_ROOM', 'غرفة ألعاب لوحية', 'غرف', 'HOME',
     _make_v28_builder('room', (0.84, 0.82, 0.76), (0.45, 0.65, 0.85), 1),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('INDOOR_POOL', 'مسبح داخلي', 'غرف', 'HOME',
     _make_v28_builder('pool_room', (0.86, 0.92, 0.94), (0.35, 0.75, 0.9), 2),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('PILATES_STUDIO', 'استوديو بيلاتس', 'غرف', 'HOME',
     _make_v28_builder('room', (0.9, 0.88, 0.84), (0.65, 0.8, 0.65), 3),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('ASTRONOMY_ROOM', 'غرفة فلك', 'غرف', 'HOME',
     _make_v28_builder('room', (0.32, 0.36, 0.52), (0.95, 0.8, 0.45), 4),
     (7.4, -9.2, 5.8), (0, 0.3, 1.6), 38,
     ("AREA", (3.6, -3.4, 5.4), 760, (1, 0.96, 0.90), 4.5), 300,
     ((0.62, 0.72, 0.86), 0.62)),
    ('BOROBUDUR', 'بوروبودور', 'مشاهد', 'HOME',
     _make_v28_builder('borobudur', (0.62, 0.64, 0.62), (0.45, 0.7, 0.48), 5),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('MONT_SAINT_MICHEL', 'مون سان ميشيل', 'مشاهد', 'HOME',
     _make_v28_builder('mont', (0.85, 0.82, 0.75), (0.5, 0.65, 0.85), 6),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SHEIKH_ZAYED_MOSQUE', 'مسجد الشيخ زايد', 'مشاهد', 'HOME',
     _make_v28_builder('zayed', (0.95, 0.94, 0.9), (0.79, 0.66, 0.42), 7),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('GOLDEN_TEMPLE', 'المعبد الذهبي', 'مشاهد', 'HOME',
     _make_v28_builder('golden_temple', (0.95, 0.78, 0.35), (0.4, 0.7, 0.85), 8),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('TABLE_MOUNTAIN', 'جبل الطاولة', 'مشاهد', 'HOME',
     _make_v28_builder('table_mountain', (0.62, 0.68, 0.6), (0.5, 0.72, 0.9), 9),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('VICTORIA_FALLS_BRIDGE', 'جسر شلالات فيكتوريا', 'مشاهد', 'HOME',
     _make_v28_builder('falls_bridge', (0.55, 0.62, 0.58), (0.65, 0.88, 0.95), 10),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('CURLING_RINK', 'حلبة كيرلنج', 'ألعاب', 'WORLD',
     _make_v28_builder('curling', (0.9, 0.95, 0.98), (0.85, 0.35, 0.35), 11),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('LACROSSE_FIELD', 'ملعب لاكروس', 'ألعاب', 'WORLD',
     _make_v28_builder('lacrosse', (0.4, 0.72, 0.42), (0.95, 0.95, 0.94), 12),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('BEACH_SOCCER', 'كرة قدم شاطئية', 'ألعاب', 'WORLD',
     _make_v28_builder('beach_soccer', (0.92, 0.82, 0.58), (0.4, 0.75, 0.92), 13),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('ROWING_COURSE', 'مضمار تجديف', 'ألعاب', 'WORLD',
     _make_v28_builder('rowing', (0.38, 0.7, 0.88), (0.92, 0.92, 0.94), 14),
     (13.5, -17.0, 11.0), (0, 0.2, 2.6), 36,
     ("SUN", (8, -6, 13), 3.9, (1, 0.95, 0.86), 3), 340,
     ((0.52, 0.70, 0.94), 0.92)),
    ('SLOW_COOKER', 'طباخة بطيئة', 'منتجات', 'HOME',
     _make_v28_builder('slow_cooker', (0.85, 0.45, 0.38), (0.3, 0.32, 0.38), 15),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('WAFFLE_MAKER', 'صانعة وافل', 'منتجات', 'HOME',
     _make_v28_builder('waffle', (0.92, 0.9, 0.88), (0.95, 0.65, 0.35), 16),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('POPCORN_MAKER', 'صانعة فشار', 'منتجات', 'HOME',
     _make_v28_builder('popcorn', (0.9, 0.4, 0.38), (0.98, 0.9, 0.7), 17),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ELECTRIC_BLANKET', 'بطانية كهربائية', 'منتجات', 'HOME',
     _make_v28_builder('blanket', (0.75, 0.82, 0.92), (0.95, 0.75, 0.55), 18),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MASSAGE_CHAIR', 'كرسي تدليك', 'منتجات', 'HOME',
     _make_v28_builder('massage_chair', (0.35, 0.38, 0.45), (0.79, 0.66, 0.42), 19),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SMART_MIRROR', 'مرآة ذكية', 'منتجات', 'HOME',
     _make_v28_builder('smart_mirror', (0.75, 0.88, 0.95), (0.95, 0.85, 0.55), 20),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_CAMEL', 'شعار جمل', 'شعارات', 'FONT_DATA',
     _make_v28_builder('logo_camel', (0.9, 0.72, 0.48), (0.79, 0.66, 0.42), 21),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_LOTUS', 'شعار لوتس', 'شعارات', 'FONT_DATA',
     _make_v28_builder('logo_lotus', (0.95, 0.65, 0.78), (0.5, 0.8, 0.55), 22),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('LOGO_COMPASS', 'شعار بوصلة', 'شعارات', 'FONT_DATA',
     _make_v28_builder('logo_compass', (0.79, 0.66, 0.42), (0.85, 0.35, 0.35), 23),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('OTTER', 'ثعلب الماء', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('otter', (0.55, 0.4, 0.28), (0.9, 0.8, 0.65), 24),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('BEAVER', 'قندس', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('beaver', (0.58, 0.42, 0.3), (0.85, 0.7, 0.52), 25),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('PORCUPINE', 'شيهم', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('porcupine', (0.45, 0.4, 0.35), (0.92, 0.88, 0.78), 26),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ARMADILLO', 'مدرع', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('armadillo', (0.78, 0.68, 0.55), (0.55, 0.45, 0.35), 27),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SLOTH', 'كسلان', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('sloth', (0.65, 0.58, 0.48), (0.92, 0.88, 0.78), 28),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('MEERKAT', 'سرقاط', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('meerkat', (0.85, 0.72, 0.52), (0.55, 0.45, 0.35), 29),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('FENNEC_FOX', 'ثعلب الفنك', 'موديلات', 'MESH_UVSPHERE',
     _make_v28_builder('fennec', (0.92, 0.8, 0.6), (0.98, 0.92, 0.8), 30),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('CLOUD_FOREST', 'غابة سحابية', 'طبيعة', 'WORLD',
     _make_v28_builder('cloud_forest', (0.45, 0.72, 0.5), (0.92, 0.95, 0.97), 31),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('TERRACED_VINEYARD', 'كرم مدرج', 'طبيعة', 'WORLD',
     _make_v28_builder('vineyard', (0.55, 0.75, 0.42), (0.65, 0.45, 0.75), 32),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('SALT_MARSH', 'مستنقع ملحي', 'طبيعة', 'WORLD',
     _make_v28_builder('salt_marsh', (0.7, 0.78, 0.62), (0.55, 0.8, 0.88), 33),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('ALPINE_MEADOW', 'مرج ألبي', 'طبيعة', 'WORLD',
     _make_v28_builder('alpine', (0.55, 0.82, 0.48), (0.95, 0.75, 0.85), 34),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
    ('BLACK_SAND_BEACH', 'شاطئ رمل أسود', 'طبيعة', 'WORLD',
     _make_v28_builder('black_sand', (0.28, 0.28, 0.32), (0.4, 0.75, 0.9), 35),
     (8.4, -10.6, 6.6), (0, 0.2, 2.0), 36,
     ("AREA", (4.2, -4.0, 6.0), 820, (1, 0.96, 0.90), 4.5), 340,
     ((0.55, 0.66, 0.86), 0.72)),
])

SCENES = {}
for _row in _SCENE_ROWS:
    SCENES[_row[0]] = {
        "arabic": _row[1], "category": _row[2], "icon": _row[3],
        "builder": _row[4], "camera": _row[5], "target": _row[6],
        "lens": _row[7], "key": _row[8], "fill": _row[9],
        "world": _row[10],
    }
CATEGORIES = ("غرف", "مشاهد", "ألعاب", "منتجات", "شعارات",
              "موديلات", "طبيعة")


def build_scene(kind, context):
    """Build one library scene additively; returns created object count."""
    global _COLL, _PREFIX, _CREATED
    spec = SCENES[kind]
    _PREFIX = "F23 %s" % kind.title()
    _CREATED = []
    # Own collection named in Arabic; re-runs reuse it, never delete work.
    coll_name = A(spec["arabic"])
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        coll = bpy.data.collections.new(coll_name)
    _COLL = coll
    try:
        scene_coll = context.scene.collection
        if coll.name not in [c.name for c in scene_coll.children]:
            scene_coll.children.link(coll)
    except Exception as exc:
        print("Forge Scenes: collection link skipped:", exc)
    try:
        spec["builder"]()
    except Exception as exc:
        print("Forge Scenes: builder %s failed partway: %s" % (kind, exc))
        raise
    # Lighting rig + camera + world, each isolated.
    target = spec["target"]
    try:
        k_kind, k_pos, k_energy, k_color, k_size = spec["key"]
        _light(A("إضاءة رئيسية"), k_kind, k_pos, target, k_energy,
               color=k_color, size=k_size)
        fill_pos = (-k_pos[0] * 0.8, k_pos[1], k_pos[2] * 0.7)
        _light(A("إضاءة تعبئة"), "AREA", fill_pos, target, spec["fill"],
               color=(0.88, 0.93, 1.0), size=4.0)
        rim_pos = (0, abs(k_pos[1]) + 3.0, k_pos[2] * 0.8)
        _light(A("إضاءة حافة"), "AREA", rim_pos, target,
               spec["fill"] * 1.4, color=(1.0, 0.90, 0.74), size=3.0)
    except Exception as exc:
        print("Forge Scenes: lights skipped:", exc)
    try:
        _cam = spec["camera"]
        # v28: pull camera back so scenes are not
        # cropped at the top (was 1.28).
        _cam = tuple(target[i] + (_cam[i] - target[i]) * 1.58
                     for i in range(3))
        _camera(_cam, target, lens=spec["lens"])
    except Exception as exc:
        print("Forge Scenes: camera skipped:", exc)
    try:
        _world(*spec["world"])
    except Exception as exc:
        print("Forge Scenes: world skipped:", exc)
    # Ready animation timeline for templates with built-in motion.
    try:
        scene = context.scene
        scene.frame_start = 1
        scene.frame_end = 97
        scene.render.fps = 24
        scene.frame_set(1)
    except Exception as exc:
        print("Forge Scenes: timeline skipped:", exc)
    # Select the new scene so the user can move/edit it immediately.
    try:
        for obj in bpy.data.objects:
            obj.select_set(False)
        for obj in _CREATED:
            obj.select_set(True)
        meshes = [o for o in _CREATED if getattr(o, "type", "") == "MESH"]
        if meshes:
            context.view_layer.objects.active = meshes[0]
    except Exception as exc:
        print("Forge Scenes: selection skipped:", exc)
    # Frame it in the viewport (core operator, fully guarded).
    try:
        screen = context.screen
        if screen is not None:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    region = next((r for r in area.regions
                                   if r.type == "WINDOW"), None)
                    if region is not None:
                        for space in area.spaces:
                            if hasattr(space, "region_3d") \
                                    and space.region_3d:
                                space.region_3d.view_perspective = "CAMERA"
                        with context.temp_override(
                                window=context.window,
                                screen=screen, area=area,
                                region=region,
                                space_data=area.spaces.active):
                            bpy.ops.view3d.view_camera()
                    break
    except Exception as exc:
        print("Forge Scenes: framing skipped:", exc)
    count = len(_CREATED)
    _COLL = None
    return count


# ---------------------------------------------------------------- operator
class FORGE3D_OT_scene(Operator):
    """إضافة مشهد أو موديل جاهز من مكتبة Forge 3D بنقرة واحدة"""
    bl_description = A("أضف واحدًا من 419 مشهدًا وموديلًا جاهزًا دون مسح عملك")
    bl_idname = "forge3d.scene"
    bl_label = A("مكتبة المشاهد")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(
        items=[(k, A(v["arabic"]), "") for k, v in SCENES.items()])

    def execute(self, context):
        try:
            # Leave edit/sculpt mode so new objects are editable at once.
            active = context.view_layer.objects.active
            if active is not None and getattr(active, "mode", "OBJECT") \
                    != "OBJECT":
                try:
                    bpy.ops.object.mode_set(mode="OBJECT")
                except Exception:
                    pass
            count = build_scene(self.kind, context)
        except Exception as exc:      # never crash the phone UI
            self.report({"ERROR"}, A("تعذّرت إضافة المشهد") + ": %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, "%s: %d %s" % (A(SCENES[self.kind]["arabic"]),
                                         count, A("عنصرًا")))
        return {"FINISHED"}


class FORGE3D_PT_scenes(Panel):
    bl_idname = "FORGE3D_PT_scenes"
    bl_label = A("5 مكتبة المشاهد")
    bl_options = {"DEFAULT_CLOSED"}
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"
    bl_order = 4

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("419 مشهدًا وموديلًا بنقرة واحدة"), icon="SCENE_DATA")
        for category in CATEGORIES:
            layout.label(text=A(category))
            grid = layout.grid_flow(row_major=True, columns=2, align=True)
            grid.scale_y = 2.6
            for kind, spec in SCENES.items():
                if spec["category"] != category:
                    continue
                try:
                    grid.operator("forge3d.scene",
                                  text=A(spec["arabic"]),
                                  icon=spec["icon"]).kind = kind
                except Exception:
                    grid.operator("forge3d.scene",
                                  text=A(spec["arabic"])).kind = kind


_CLASSES = (FORGE3D_OT_scene, FORGE3D_PT_scenes)


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            # Already registered (script reload): replace it cleanly.
            try:
                bpy.utils.unregister_class(cls)
                bpy.utils.register_class(cls)
            except Exception:
                print("Forge Scenes: cannot register %s: %s"
                      % (cls.__name__, exc))
    print("Forge 3D Scene Library v28: %d scenes loaded" % len(SCENES))


def unregister():
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
