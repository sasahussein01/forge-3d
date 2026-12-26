# Forge 3D v19 — one-tap scenes, rooms, games, products, logos
# SPDX-License-Identifier: GPL-3.0-or-later
"""مكتبة مشاهد وموديلات وقوالب جاهزة موسّعة لتطبيق Forge 3D على الهاتف.

90 مشهدًا/موديلًا/قالبًا مبنيًا برمجيًا بالكامل (هندسة من الكود، بلا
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
    "name": "Forge 3D — مكتبة المشاهد والقوالب v19",
    "author": "Forge 3D",
    "version": (19, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "90 قالبًا بنقرة واحدة: غرف ومشاهد وألعاب ومنتجات "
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
_PREFIX = "F19"      # material name prefix of the current scene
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
    _PREFIX = "F19 %s" % kind.title()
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
        _camera(spec["camera"], target, lens=spec["lens"])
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
                        with context.temp_override(area=area,
                                                   region=region):
                            bpy.ops.view3d.view_selected()
                    break
    except Exception as exc:
        print("Forge Scenes: framing skipped:", exc)
    count = len(_CREATED)
    _COLL = None
    return count


# ---------------------------------------------------------------- operator
class FORGE3D_OT_scene(Operator):
    """إضافة مشهد أو موديل جاهز من مكتبة Forge 3D بنقرة واحدة"""
    bl_description = A("أضف واحدًا من 90 مشهدًا وموديلًا جاهزًا دون مسح عملك")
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
        layout.label(text=A("90 مشهدًا وموديلًا بنقرة واحدة"), icon="SCENE_DATA")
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
    print("Forge 3D Scene Library v19: %d scenes loaded" % len(SCENES))


def unregister():
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
