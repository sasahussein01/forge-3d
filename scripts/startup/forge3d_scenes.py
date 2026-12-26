# Forge 3D Studio v6 — expanded one-tap scene/model library (stage B)
# SPDX-License-Identifier: GPL-3.0-or-later
"""مكتبة مشاهد وموديلات جاهزة موسّعة لبلندر الهاتف — نقرة واحدة.

16 مشهدًا/موديلًا مبنيًا برمجيًا بالكامل (هندسة من الكود، بلا ملفات
خارجية وبلا اعتماد على أي أوبريتور آخر): كل مشهد له أرضية وخامات
هادئة وإضاءة وكاميرا مضبوطة على المشهد، ويُضاف في مجموعة (Collection)
باسمه العربي دون مسح عمل المستخدم الحالي.

Defensive by design: every step is isolated in try/except, so a failure
here can never block Blender startup. Geometry is built through the
data API (bpy.data.meshes.from_pydata), not bpy.ops primitives, so no
operator poll/context can fail on the phone. Object counts stay small
(14-75 low-poly objects per scene) and subdivision is capped at level 1.
"""

import math

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator, Panel

bl_info = {
    "name": "Forge 3D Scene Library (Studio v6)",
    "author": "Forge 3D",
    "version": (6, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "16 one-tap Arabic scenes/models: living room, "
                   "office, kitchen, city, castle, house, character, "
                   "car, robot, airplane, bottle, headphones, logo, "
                   "lake forest, mountains, garden.",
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
_PREFIX = "F6"      # material name prefix of the current scene
_CREATED = []       # objects created by the current build


# --- Arabic shaping: Blender UI font has no bidi/shaping, so pre-shape ---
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
    """Shape+reverse Arabic runs for Blender's non-bidi UI font."""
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
    data = bpy.data.cameras.new("Forge Scene Camera")
    data.lens = lens
    obj = bpy.data.objects.new("Forge Scene Camera", data)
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
        scene.world = bpy.data.worlds.new("Forge Scene World")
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
]

SCENES = {}
for _row in _SCENE_ROWS:
    SCENES[_row[0]] = {
        "arabic": _row[1], "category": _row[2], "icon": _row[3],
        "builder": _row[4], "camera": _row[5], "target": _row[6],
        "lens": _row[7], "key": _row[8], "fill": _row[9],
        "world": _row[10],
    }
CATEGORIES = ("مشاهد", "موديلات", "طبيعة")


def build_scene(kind, context):
    """Build one library scene additively; returns created object count."""
    global _COLL, _PREFIX, _CREATED
    spec = SCENES[kind]
    _PREFIX = "F6 %s" % kind.title()
    _CREATED = []
    # Own collection named in Arabic; re-runs reuse it, never delete work.
    coll_name = "Forge: %s" % spec["arabic"]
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
        _light("Forge Key Light", k_kind, k_pos, target, k_energy,
               color=k_color, size=k_size)
        fill_pos = (-k_pos[0] * 0.8, k_pos[1], k_pos[2] * 0.7)
        _light("Forge Fill Light", "AREA", fill_pos, target, spec["fill"],
               color=(0.88, 0.93, 1.0), size=4.0)
        rim_pos = (0, abs(k_pos[1]) + 3.0, k_pos[2] * 0.8)
        _light("Forge Rim Light", "AREA", rim_pos, target,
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
    """إضافة مشهد أو موديل جاهز من مكتبة Forge بنقرة واحدة"""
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
            self.report({"ERROR"}, "Forge scene failed: %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, "%s: %d objects"
                    % (A(SCENES[self.kind]["arabic"]), count))
        return {"FINISHED"}


class FORGE3D_PT_scenes(Panel):
    bl_idname = "FORGE3D_PT_scenes"
    bl_label = A("5 مكتبة المشاهد")
    bl_options = {"DEFAULT_CLOSED"}
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"
    bl_order = 4

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("مشهد جاهز بنقرة واحدة"), icon="SCENE_DATA")
        for category in CATEGORIES:
            layout.label(text=A(category))
            grid = layout.grid_flow(row_major=True, columns=2, align=True)
            grid.scale_y = 2.2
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
    print("Forge 3D Scene Library v6: %d scenes loaded" % len(SCENES))


def unregister():
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
