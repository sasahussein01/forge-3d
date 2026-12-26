# Forge 3D v19 — Stage D phone pack
# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D v19: قوالب وخامات وإضاءة ونحت لمسي وتصدير بزر واحد للهاتف.

This module is defensive by design: every operator reports instead of
raising, so a failure here can never block Forge 3D startup.
Every visible label is Arabic (pre-shaped by A()); no other product name
appears in the interface. Internal API identifiers stay unchanged.
"""

import json
import os

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator, Panel

# --- Arabic shaping: the UI font has no bidi/shaping, so pre-shape ---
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
    """Shape+reverse Arabic runs for the non-bidi UI font."""
    if not any("\u0600" <= c <= "\u06ff" for c in text):
        return text
    parts = []
    for token in text.split(" "):
        if any("\u0600" <= c <= "\u06ff" for c in token):
            parts.append(_shape_word(token))
        else:
            parts.append(token)
    return " ".join(reversed(parts))


APP_NAME = "Forge 3D"
APP_VERSION = "19"
TOUCH_SCALE_Y = 2.6
TOUCH_SCALE_Y_SOFT = 2.4

bl_info = {
    "name": APP_NAME + " — " + A("حزمة الهاتف"),
    "author": APP_NAME,
    "version": (19, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("قوالب وخامات وإضاءة ونحت لمسي واختصارات شاشة "
                     "وتوفير بطارية وتصدير ورندر ومشاركة ومشاريع حديثة "
                     "ودروس تفاعلية بالعربية للهاتف"),
}

# ---------------------------------------------------------------- helpers

def _active(context):
    return context.view_layer.objects.active


def _object_mode(context):
    obj = _active(context)
    if obj is not None and obj.mode != 'OBJECT':
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except RuntimeError:
            pass


def _material(name, color, metallic=0.0, roughness=0.5, emission=None,
              emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
        if emission is not None:
            key = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*emission, 1.0)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        try:
            mat.surface_render_method = 'DITHERED'
        except (AttributeError, TypeError):
            pass
    return mat


def _assign(obj, mat):
    if obj is None or obj.type != 'MESH':
        return
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def _cube(name, location, scale, mat=None, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = obj.modifiers.new("ForgeBevel", 'BEVEL')
        mod.width = bevel
        mod.segments = 3
    _assign(obj, mat)
    return obj


def _sphere(name, location, radius, scale=(1, 1, 1), mat=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.shade_smooth()
    _assign(obj, mat)
    return obj


def _cylinder(name, location, radius, depth, mat=None, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth,
                                        location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    _assign(obj, mat)
    return obj


def _light(name, kind, location, energy, color=(1, 1, 1), size=2.0,
           rotation=(0, 0, 0)):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if kind == 'AREA':
        data.shape = 'RECTANGLE'
        data.size = size
        data.size_y = size * 0.6
    if kind == 'SUN':
        data.angle = 0.5
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    obj.rotation_euler = rotation
    bpy.context.collection.objects.link(obj)
    return obj


def _camera(name, location, rotation_deg):
    import math
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    obj.rotation_euler = tuple(math.radians(d) for d in rotation_deg)
    bpy.context.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    return obj


def _world(color, strength=1.0):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ForgeWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (*color, 1.0)
        bg.inputs[1].default_value = strength


def _frame_all(context):
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            with context.temp_override(area=area, region=area.regions[-1]):
                bpy.ops.view3d.view_all()
            break


# ---------------------------------------------------------------- templates

def _tpl_product():
    gold = _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.28)
    dark = _material("Forge Dark", (0.05, 0.05, 0.06), 0.0, 0.6)
    _cube("Podium", (0, 0, 0.25), (1.4, 1.4, 0.25), dark, bevel=0.04)
    _sphere("Product", (0, 0, 1.35), 0.8, mat=gold)
    _light("Key", 'AREA', (3, -3, 4), 600, size=3)
    _light("Fill", 'AREA', (-3, -2, 2), 200, size=3)
    _camera("ForgeCam", (4.2, -4.2, 2.6), (68, 0, 45))
    _world((0.02, 0.02, 0.03), 0.6)


def _tpl_room():
    wall = _material("Wall", (0.85, 0.82, 0.78), 0.0, 0.9)
    wood = _material("Wood", (0.45, 0.28, 0.15), 0.0, 0.7)
    fabric = _material("Sofa", (0.25, 0.35, 0.45), 0.0, 0.95)
    _cube("Floor", (0, 0, -0.05), (3, 3, 0.05), wood)
    _cube("BackWall", (0, 3, 1.5), (3, 0.05, 1.5), wall)
    _cube("SideWall", (-3, 0, 1.5), (0.05, 3, 1.5), wall)
    _cube("SofaBase", (0, 1.8, 0.45), (1.3, 0.55, 0.45), fabric, bevel=0.08)
    _cube("SofaBack", (0, 2.35, 0.95), (1.3, 0.18, 0.55), fabric, bevel=0.08)
    _cube("Table", (0, 0.2, 0.3), (0.8, 0.45, 0.06), wood, bevel=0.02)
    _light("Window", 'AREA', (2.5, -1, 2.5), 800, color=(1, 0.95, 0.85), size=2)
    _camera("ForgeCam", (4.5, -5, 3.2), (65, 0, 38))
    _world((0.6, 0.7, 0.85), 0.8)


def _tpl_island():
    sand = _material("Sand", (0.9, 0.8, 0.55), 0.0, 1.0)
    grass = _material("Grass", (0.25, 0.6, 0.25), 0.0, 1.0)
    trunk = _material("Trunk", (0.4, 0.25, 0.12), 0.0, 1.0)
    water = _material("Water", (0.1, 0.45, 0.75), 0.0, 0.15, alpha=0.85)
    _cylinder("Sea", (0, 0, -0.15), 6, 0.3, water)
    _sphere("Island", (0, 0, -0.6), 2.2, scale=(1, 1, 0.45), mat=sand)
    _sphere("Hill", (0.3, 0.2, 0.1), 1.5, scale=(1, 1, 0.5), mat=grass)
    for i, (x, y) in enumerate(((-1, 0.6), (1.1, -0.4), (0.2, 1.2))):
        _cylinder(f"PalmTrunk{i}", (x, y, 0.9), 0.09, 1.4, trunk,
                  rotation=(0.15, 0, 0))
        _sphere(f"PalmTop{i}", (x, y - 0.2, 1.75), 0.55,
                scale=(1, 1, 0.45), mat=grass)
    _light("Sun", 'SUN', (5, -5, 8), 4.0, color=(1, 0.95, 0.85),
           rotation=(0.9, 0.2, 0.8))
    _camera("ForgeCam", (7, -7, 5), (62, 0, 45))
    _world((0.45, 0.7, 1.0), 1.0)


def _tpl_character():
    skin = _material("Skin", (0.85, 0.62, 0.48), 0.0, 0.7)
    cloth = _material("Cloth", (0.2, 0.3, 0.7), 0.0, 0.9)
    _sphere("Head", (0, 0, 2.55), 0.32, mat=skin)
    _cube("Torso", (0, 0, 1.75), (0.42, 0.24, 0.55), cloth, bevel=0.1)
    for side in (-1, 1):
        _cylinder("Arm", (side * 0.62, 0, 1.8), 0.11, 0.95, skin,
                  rotation=(0, side * 0.25, 0))
        _cylinder("Leg", (side * 0.22, 0, 0.6), 0.15, 1.2, cloth)
    _light("Key", 'AREA', (3, -3, 4), 500, size=3)
    _camera("ForgeCam", (3.2, -4.5, 2.0), (80, 0, 35))
    _world((0.15, 0.16, 0.2), 0.8)


def _tpl_car():
    paint = _material("CarPaint", (0.75, 0.08, 0.08), 0.4, 0.25)
    glass = _material("Glass", (0.1, 0.15, 0.2), 0.0, 0.05, alpha=0.7)
    tyre = _material("Tyre", (0.03, 0.03, 0.03), 0.0, 0.95)
    _cube("Body", (0, 0, 0.55), (1.9, 0.85, 0.35), paint, bevel=0.14)
    _cube("Cabin", (-0.1, 0, 1.05), (1.0, 0.75, 0.32), glass, bevel=0.14)
    for x in (-1.25, 1.25):
        for y in (-0.85, 0.85):
            _cylinder("Wheel", (x, y, 0.38), 0.38, 0.28, tyre,
                      rotation=(1.5708, 0, 0))
    _cube("Ground", (0, 0, -0.03), (4, 3, 0.03),
          _material("Asphalt", (0.12, 0.12, 0.13), 0.0, 1.0))
    _light("Key", 'AREA', (4, -4, 5), 700, size=4)
    _camera("ForgeCam", (5, -5, 2.6), (70, 0, 45))
    _world((0.5, 0.65, 0.9), 0.9)


def _tpl_logo():
    gold = _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.25)
    bpy.ops.object.text_add(location=(0, 0, 1.2), rotation=(1.5708, 0, 0))
    obj = bpy.context.active_object
    obj.name = "LogoText"
    obj.data.body = "FORGE 3D"
    obj.data.align_x = 'CENTER'
    obj.data.extrude = 0.12
    obj.data.bevel_depth = 0.02
    _assign(obj, gold)
    _light("Key", 'AREA', (3, -4, 4), 600, size=3)
    _camera("ForgeCam", (0, -6, 1.6), (90, 0, 0))
    _world((0.02, 0.02, 0.04), 0.7)



# ------------------------------------------------------------ v18 templates
def _cone(name, location, radius, depth, mat=None, rotation=(0, 0, 0),
          vertices=28):
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius,
                                    depth=depth, location=location,
                                    rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    _assign(obj, mat)
    return obj


def _tpl_pyramid():
    sand = _material("Forge Sand", (0.90, 0.76, 0.52), 0.0, 1.0)
    stone = _material("Forge Stone", (0.82, 0.70, 0.52), 0.0, 0.95)
    gold = _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.28)
    _cylinder("Desert", (0, 0, -0.08), 7, 0.16, sand)
    for name, loc, r, h in (("PyramidBig", (-1.4, 1.2, 1.5), 2.6, 3.0),
                            ("PyramidMid", (1.9, 1.7, 1.1), 1.9, 2.2),
                            ("PyramidSmall", (3.4, 0.6, 0.75), 1.3, 1.5)):
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=r, depth=h,
                                        location=loc,
                                        rotation=(0, 0, 0.7853981))
        obj = bpy.context.active_object
        obj.name = name
        _assign(obj, stone)
    _cone("PyramidCap", (-1.4, 1.2, 3.12), 0.42, 0.5, gold)
    _sphere("DesertSun", (-4.6, 3.4, 4.6), 0.65,
            _material("Forge Sun", (1.0, 0.82, 0.48), 0.0, 0.6,
                      emission=(1.0, 0.78, 0.42), emission_strength=1.8))
    for x, y in ((-3.6, -1.4), (3.9, -1.8), (0.4, -2.6)):
        _cylinder("PalmTrunk", (x, y, 0.8), 0.09, 1.6,
                  _material("Forge Trunk", (0.45, 0.33, 0.20), 0.0, 0.95),
                  rotation=(0.12, 0, 0))
        _sphere("PalmTop", (x + 0.2, y, 1.85), 0.62,
                _material("Forge Leaf", (0.28, 0.55, 0.32), 0.0, 0.9),
                scale=(1, 1, 0.5))
    _light("Sun", 'SUN', (6, -4, 8), 4.0, color=(1, 0.93, 0.80),
           rotation=(0.9, 0.2, 0.7))
    _camera("ForgeCam", (7.5, -8.5, 4.6), (64, 0, 42))
    _world((0.52, 0.70, 0.95), 0.9)


def _tpl_rocket():
    white = _material("Forge White", (0.94, 0.94, 0.95), 0.2, 0.35)
    red = _material("Forge Red", (0.80, 0.16, 0.20), 0.3, 0.4)
    dark = _material("Forge Dark", (0.08, 0.08, 0.10), 0.4, 0.5)
    _cylinder("LaunchPad", (0, 0, 0.08), 2.6, 0.16, dark)
    _cylinder("RocketBody", (0, 0, 2.15), 0.62, 3.1, white)
    _cone("RocketNose", (0, 0, 4.35), 0.62, 1.3, red)
    _cylinder("RocketWindow", (0, -0.58, 3.15), 0.26, 0.12,
              _material("Forge Glass", (0.30, 0.60, 0.90), 0.0, 0.1),
              rotation=(1.5708, 0, 0))
    for i in range(3):
        import math
        a = i * 2.094
        _cube("RocketFin", (0.72 * math.cos(a), 0.72 * math.sin(a), 0.95),
              (0.42, 0.07, 0.75), red)
    _cone("RocketFlame", (0, 0, 0.28), 0.42, 0.85,
          _material("Forge Flame", (1.0, 0.62, 0.20), 0.0, 0.6,
                    emission=(1.0, 0.58, 0.16), emission_strength=2.6),
          rotation=(3.14159, 0, 0))
    for x, y, z, r in ((-2.6, 1.8, 3.6, 0.30), (2.8, 2.2, 4.4, 0.38),
                       (-3.2, -0.6, 5.2, 0.24), (3.4, -1.2, 3.0, 0.27)):
        _sphere("Star", (x, y, z), r,
                _material("Forge Star", (1, 0.97, 0.88), 0.0, 0.6,
                          emission=(1, 0.94, 0.80), emission_strength=1.6))
    _light("Key", 'AREA', (4, -4, 6), 700, size=4)
    _light("Rim", 'AREA', (-4, 3, 5), 450, color=(0.70, 0.85, 1.0),
           size=3)
    _camera("ForgeCam", (5.5, -6.5, 3.4), (68, 0, 40))
    _world((0.03, 0.04, 0.10), 0.8)


def _tpl_snowman():
    snow = _material("Forge Snow", (0.96, 0.97, 0.99), 0.0, 0.85)
    _cylinder("SnowGround", (0, 0, -0.08), 5.5, 0.16, snow)
    _sphere("SnowBase", (0, 0, 0.85), 1.05, snow, scale=(1, 1, 0.9))
    _sphere("SnowMiddle", (0, 0, 2.15), 0.75, snow)
    _sphere("SnowHead", (0, 0, 3.15), 0.52, snow)
    _cone("CarrotNose", (0, -0.68, 3.12), 0.11, 0.55,
          _material("Forge Carrot", (0.95, 0.52, 0.16), 0.0, 0.7),
          rotation=(-1.5708, 0, 0))
    for sx in (-0.20, 0.20):
        _sphere("CoalEye", (sx, -0.47, 3.32), 0.065,
                _material("Forge Coal", (0.05, 0.05, 0.06), 0.0, 0.6))
    _cylinder("HatBrim", (0, 0, 3.58), 0.52, 0.08,
              _material("Forge Hat", (0.10, 0.10, 0.14), 0.0, 0.6))
    _cylinder("HatTop", (0, 0, 3.95), 0.36, 0.68,
              _material("Forge Hat", (0.10, 0.10, 0.14), 0.0, 0.6))
    _cylinder("Scarf", (0, 0, 2.72), 0.50, 0.26,
              _material("Forge Scarf", (0.78, 0.18, 0.24), 0.0, 0.9))
    _cube("ScarfTail", (0.42, -0.38, 2.32), (0.16, 0.07, 0.42),
          _material("Forge Scarf", (0.78, 0.18, 0.24), 0.0, 0.9))
    for side in (-1, 1):
        _cylinder("StickArm", (side * 1.05, 0, 2.45), 0.045, 1.5,
                  _material("Forge Wood", (0.40, 0.28, 0.16), 0.0, 0.95),
                  rotation=(0, side * 1.05, 0))
    pine = _material("Forge Pine", (0.20, 0.45, 0.30), 0.0, 0.95)
    for x, y, h in ((-3.4, 2.2, 2.6), (3.6, 2.6, 3.1), (-4.2, -0.8, 2.0)):
        _cone("PineTree", (x, y, h / 2 + 0.4), 0.85, h, pine)
        _cylinder("PineTrunk", (x, y, 0.3), 0.12, 0.6,
                  _material("Forge Wood", (0.40, 0.28, 0.16), 0.0, 0.95))
    _light("Sun", 'SUN', (6, -5, 9), 3.4, color=(0.96, 0.98, 1.0),
           rotation=(0.9, 0.2, 0.8))
    _camera("ForgeCam", (5.5, -7, 3.6), (66, 0, 38))
    _world((0.62, 0.76, 0.96), 0.9)


def _tpl_desk_set():
    wood = _material("Forge Wood", (0.55, 0.40, 0.26), 0.0, 0.65)
    dark = _material("Forge Dark", (0.10, 0.10, 0.12), 0.3, 0.5)
    _cube("Floor", (0, 0, -0.05), (3.4, 2.8, 0.05),
          _material("Forge Floor", (0.72, 0.66, 0.58), 0.0, 0.9))
    _cube("DeskTop", (0, 0.7, 1.02), (1.9, 0.65, 0.05), wood, bevel=0.02)
    for sx in (-1.7, 1.7):
        for sy in (0.2, 1.2):
            _cylinder("DeskLeg", (sx, sy, 0.5), 0.05, 1.0, dark)
    _cube("Monitor", (-0.45, 1.05, 1.72), (0.85, 0.05, 0.52), dark,
          bevel=0.02)
    _cube("MonitorScreen", (-0.45, 0.99, 1.72), (0.78, 0.03, 0.45),
          _material("Forge Screen", (0.32, 0.55, 0.85), 0.0, 0.25,
                    emission=(0.28, 0.50, 0.88), emission_strength=1.1))
    _cube("Keyboard", (-0.45, 0.45, 1.10), (0.62, 0.22, 0.03), dark,
          bevel=0.01)
    _sphere("Mouse", (0.42, 0.45, 1.11), 0.09, dark, scale=(1, 1.4, 0.55))
    _cylinder("Mug", (1.15, 0.55, 1.18), 0.10, 0.20,
              _material("Forge Gold", (0.83, 0.62, 0.25), 0.8, 0.32))
    _cube("Notebook", (1.05, 1.0, 1.09), (0.34, 0.26, 0.03),
          _material("Forge Paper", (0.95, 0.93, 0.88), 0.0, 0.9))
    _cylinder("LampBase", (-1.55, 1.05, 1.10), 0.16, 0.06, dark)
    _cylinder("LampArm", (-1.45, 0.95, 1.55), 0.035, 0.95, dark,
              rotation=(0.35, -0.25, 0))
    _cone("LampHead", (-1.25, 0.72, 1.98), 0.20, 0.32,
          _material("Forge Gold", (0.83, 0.62, 0.25), 0.8, 0.32,
                    emission=(1.0, 0.85, 0.58), emission_strength=0.7),
          rotation=(0.7, 0, 0))
    _cube("ChairSeat", (-0.3, -0.75, 0.62), (0.48, 0.45, 0.09),
          _material("Forge Chair", (0.32, 0.45, 0.60), 0.0, 0.9),
          bevel=0.05)
    _cube("ChairBack", (-0.3, -1.18, 1.25), (0.46, 0.08, 0.62),
          _material("Forge Chair", (0.32, 0.45, 0.60), 0.0, 0.9),
          bevel=0.05)
    _cylinder("ChairPost", (-0.3, -0.75, 0.30), 0.05, 0.55, dark)
    _light("Key", 'AREA', (3, -3, 4.5), 650, size=3.5)
    _camera("ForgeCam", (4.6, -5.2, 3.2), (64, 0, 42))
    _world((0.58, 0.66, 0.82), 0.6)


def _tpl_pyramids():
    sand = _material("Forge Sand", (0.90, 0.76, 0.52), 0.0, 1.0)
    stone = _material("Forge Stone", (0.82, 0.68, 0.46), 0.0, 0.95)
    _cylinder("DesertGround", (0, 0, -0.06), 6.5, 0.12, sand)
    _cone("PyramidBig", (-1.7, 0.8, 1.15), 2.35, 2.3, stone,
          rotation=(0, 0, 0.785), vertices=4)
    _cone("PyramidMid", (1.7, 1.3, 0.85), 1.8, 1.7, stone,
          rotation=(0, 0, 0.785), vertices=4)
    _cone("PyramidSmall", (3.3, -0.2, 0.55), 1.15, 1.1, stone,
          rotation=(0, 0, 0.785), vertices=4)
    _sphere("DesertSun", (-4.2, 3.4, 4.4), 0.62,
            mat=_material("Forge Sun", (1.0, 0.82, 0.48), 0.0, 0.6,
                          emission=(1.0, 0.78, 0.42),
                          emission_strength=1.9))
    _light("Key", 'SUN', (6, -4, 9), 3.8, color=(1, 0.93, 0.78),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.5, -9.0, 5.2), (62, 0, 40))
    _world((0.50, 0.69, 0.95), 0.92)


def _tpl_balloon():
    _cylinder("MeadowGround", (0, 0, -0.06), 5.6, 0.12,
              _material("Forge Meadow", (0.40, 0.60, 0.36), 0.0, 1.0))
    _sphere("Balloon", (0, 0, 3.55), 1.55,
            mat=_material("Forge Balloon", (0.85, 0.30, 0.28), 0.0, 0.55),
            scale=(1, 1, 1.18))
    _sphere("BalloonStripe", (0, 0, 3.55), 1.57,
            mat=_material("Forge BalloonGold", (0.96, 0.78, 0.32), 0.0, 0.55),
            scale=(0.45, 1, 1.18))
    _cube("Basket", (0, 0, 1.15), (1.05, 1.05, 0.85),
          _material("Forge Basket", (0.62, 0.45, 0.27), 0.0, 0.95), bevel=0.08)
    _cone("Flame", (0, 0, 1.95), 0.20, 0.5,
          _material("Forge Flame", (1.0, 0.62, 0.25), 0.0, 0.5,
                    emission=(1.0, 0.55, 0.20), emission_strength=2.2))
    _light("Key", 'SUN', (6, -4, 9), 3.7, color=(1, 0.96, 0.88),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (6.2, -7.8, 4.6), (62, 0, 39))
    _world((0.48, 0.69, 0.96), 0.92)


# ------------------------------------------------------------ v19 templates
def _tpl_temple():
    sand = _material("Forge Sand", (0.90, 0.76, 0.52), 0.0, 1.0)
    stone = _material("Forge Stone", (0.84, 0.70, 0.48), 0.0, 0.95)
    gold = _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.28)
    _cylinder("TempleGround", (0, 0, -0.06), 6.5, 0.12, sand)
    for sx in (-1.7, 1.7):
        _cube("Pylon", (sx, 1.0, 1.7), (0.95, 0.65, 1.7), stone, bevel=0.05)
    _cube("TempleDoor", (0, 1.0, 1.25), (0.62, 0.7, 1.25),
          _material("Forge Dark", (0.16, 0.12, 0.09), 0.0, 0.9))
    _sphere("SunDisc", (0, 0.25, 3.15), 0.34,
            _material("Forge Sun", (1.0, 0.82, 0.48), 0.0, 0.6,
                      emission=(1.0, 0.78, 0.42), emission_strength=1.7))
    for x in (-2.6, -1.3, 1.3, 2.6):
        _cylinder("Column", (x, -0.7, 1.25), 0.24, 2.5, stone)
    _cube("ColonnadeRoof", (0, -0.7, 2.62), (3.1, 0.45, 0.14), stone)
    for sx in (-3.7, 3.7):
        _cone("Obelisk", (sx, -1.2, 1.7), 0.34, 3.4, stone, vertices=4)
        _cone("ObeliskTip", (sx, -1.2, 3.62), 0.30, 0.5, gold, vertices=4)
    _light("Key", 'SUN', (6, -4, 9), 3.9, color=(1, 0.93, 0.78),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.0, -8.5, 4.8), (62, 0, 40))
    _world((0.50, 0.69, 0.95), 0.92)


def _tpl_felucca():
    wood = _material("Forge Wood", (0.48, 0.33, 0.20), 0.0, 0.8)
    sail = _material("Forge Sail", (0.96, 0.94, 0.88), 0.0, 0.9)
    _cylinder("Nile", (0, 0, -0.06), 6.5, 0.12,
              _material("Forge Water", (0.12, 0.42, 0.66), 0.0, 0.15))
    _cube("Hull", (0, 0, 0.45), (2.3, 0.62, 0.38), wood, bevel=0.22)
    _cylinder("Mast", (0.2, 0, 2.6), 0.06, 4.2, wood)
    _cube("Sail", (0.1, 0.05, 3.1), (1.85, 0.04, 1.35), sail, bevel=0.3)
    _cube("Flag", (0.55, 0, 4.85), (0.42, 0.03, 0.24),
          _material("Forge Red", (0.82, 0.26, 0.28), 0.0, 0.8))
    for x in (-3.6, 3.8):
        _cylinder("PalmTrunk", (x, 3.4, 1.0), 0.10, 2.0, wood,
                  rotation=(0.14, 0, 0))
        _sphere("PalmTop", (x + 0.3, 3.4, 2.3), 0.85,
                _material("Forge Leaf", (0.28, 0.55, 0.32), 0.0, 0.9),
                scale=(1, 1, 0.5))
    _light("Key", 'SUN', (6, -4, 9), 3.7, color=(1, 0.95, 0.85),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (6.5, -8.0, 4.4), (62, 0, 40))
    _world((0.48, 0.69, 0.96), 0.92)


def _tpl_dragon():
    green = _material("Forge Dragon", (0.24, 0.58, 0.38), 0.0, 0.62)
    wing = _material("Forge Wing", (0.72, 0.36, 0.30), 0.0, 0.7)
    _cylinder("DragonGround", (0, 0, -0.06), 5.8, 0.12,
              _material("Forge Ground", (0.30, 0.34, 0.30), 0.0, 1.0))
    _sphere("DragonBody", (-0.4, 0, 1.35), 1.25, green, scale=(1.5, 0.85, 0.85))
    _sphere("DragonHead", (1.85, 0, 2.55), 0.62, green)
    _cube("Snout", (2.5, 0, 2.38), (0.45, 0.36, 0.28), green, bevel=0.14)
    _cone("Flame", (3.45, 0, 2.38), 0.34, 1.3,
          _material("Forge Flame", (1.0, 0.55, 0.18), 0.0, 0.6,
                    emission=(1.0, 0.45, 0.12), emission_strength=2.2),
          rotation=(0, -1.5708, 0))
    for sy in (-1, 1):
        _cube("Wing", (-0.7, sy * 1.55, 2.45), (1.35, 0.85, 0.05), wing,
              bevel=0.3)
        _sphere("Eye", (2.15, sy * 0.42, 2.78), 0.13,
                _material("Forge Eye", (1.0, 0.78, 0.30), 0.0, 0.4,
                          emission=(1.0, 0.70, 0.22),
                          emission_strength=0.9))
    for i in range(4):
        _cone("Spike", (0.9 - i * 0.65, 0, 2.35 - i * 0.12), 0.16, 0.55,
              _material("Forge Horn", (0.94, 0.90, 0.80), 0.0, 0.6))
    _cone("GoldPile", (2.2, -2.0, 0.35), 0.95, 0.7,
          _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.3))
    _light("Key", 'SUN', (6, -4, 9), 3.5, color=(1, 0.94, 0.84),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (6.5, -8.0, 4.6), (62, 0, 40))
    _world((0.44, 0.62, 0.88), 0.88)


def _tpl_penguin():
    black = _material("Forge Penguin", (0.13, 0.14, 0.18), 0.0, 0.72)
    white = _material("Forge Snow", (0.97, 0.97, 0.96), 0.0, 0.85)
    _cylinder("Ice", (0, 0, -0.06), 5.8, 0.12,
              _material("Forge Ice", (0.88, 0.93, 0.98), 0.0, 0.55))
    _sphere("PenguinBody", (0, 0, 1.45), 1.05, black, scale=(0.85, 0.75, 1.3))
    _sphere("Belly", (0, -0.42, 1.32), 0.82, white, scale=(0.8, 0.55, 1.15))
    _sphere("Head", (0, 0, 2.95), 0.58, black)
    _cone("Beak", (0, -0.72, 2.85), 0.18, 0.5,
          _material("Forge Orange", (0.96, 0.58, 0.20), 0.0, 0.6),
          rotation=(-1.5708, 0, 0))
    _cylinder("Scarf", (0, 0, 2.52), 0.52, 0.30,
              _material("Forge Scarf", (0.82, 0.28, 0.32), 0.0, 0.9))
    for sx in (-1, 1):
        _sphere("Flipper", (sx * 0.95, 0, 1.65), 0.55, black,
                scale=(0.35, 0.7, 1.25))
        _sphere("Foot", (sx * 0.42, -0.48, 0.12), 0.34,
                _material("Forge Orange", (0.96, 0.58, 0.20), 0.0, 0.6),
                scale=(1, 1.5, 0.45))
    for x, h in ((-3.4, 2.2), (3.6, 1.7)):
        _cone("Iceberg", (x, 2.4, h / 2), 1.05, h,
              _material("Forge Iceberg", (0.78, 0.89, 0.97), 0.0, 0.4),
              vertices=7)
    _light("Key", 'AREA', (4, -4, 6), 700, color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (5.5, -7.0, 3.8), (64, 0, 38))
    _world((0.10, 0.16, 0.34), 0.85)


TEMPLATES = {
    'PRODUCT': ("منتج احترافي", _tpl_product),
    'ROOM': ("غرفة", _tpl_room),
    'ISLAND': ("جزيرة", _tpl_island),
    'CHARACTER': ("شخصية", _tpl_character),
    'CAR': ("سيارة", _tpl_car),
    'LOGO': ("شعار نصي", _tpl_logo),
    'PYRAMID': ("أهرامات", _tpl_pyramid),
    'ROCKET': ("صاروخ", _tpl_rocket),
    'SNOWMAN': ("رجل ثلج", _tpl_snowman),
    'DESK_SET': ("مكتب صغير", _tpl_desk_set),
    'PYRAMIDS': ("أهرامات", _tpl_pyramids),
    'BALLOON': ("منطاد", _tpl_balloon),
    'TEMPLE': ("معبد مصري", _tpl_temple),
    'FELUCCA': ("فلوكة النيل", _tpl_felucca),
    'DRAGON': ("تنين", _tpl_dragon),
    'PENGUIN': ("بطريق", _tpl_penguin),
}

MATERIALS = {
    'GOLD': ("ذهبي", lambda: _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.28)),
    'CHROME': ("كروم", lambda: _material("Chrome", (0.9, 0.9, 0.92), 1.0, 0.08)),
    'MATTE_BLACK': ("أسود مطفي", lambda: _material("Matte Black", (0.04, 0.04, 0.05), 0.0, 0.85)),
    'MARBLE': ("رخام", lambda: _material("Marble", (0.92, 0.91, 0.89), 0.0, 0.25)),
    'WOOD': ("خشب", lambda: _material("Wood", (0.45, 0.28, 0.15), 0.0, 0.7)),
    'GLASS': ("زجاج", lambda: _material("Glass", (0.75, 0.88, 0.95), 0.0, 0.05, alpha=0.35)),
    'NEON': ("نيون", lambda: _material("Neon", (0.1, 0.8, 1.0), 0.0, 0.4,
                                            emission=(0.1, 0.8, 1.0), emission_strength=4.0)),
    'CLAY': ("طين", lambda: _material("Clay", (0.72, 0.45, 0.35), 0.0, 0.95)),
    'SKIN': ("بشرة", lambda: _material("Skin", (0.85, 0.62, 0.48), 0.0, 0.65)),
    'FABRIC': ("قماش", lambda: _material("Fabric", (0.3, 0.35, 0.55), 0.0, 1.0)),
    'SILVER': ("فضي", lambda: _material("Silver", (0.86, 0.88, 0.91), 1.0, 0.22)),
    'COPPER': ("نحاسي", lambda: _material("Copper", (0.82, 0.48, 0.32), 0.95, 0.32)),
    'EMERALD': ("زمرد", lambda: _material("Emerald", (0.10, 0.62, 0.38), 0.15, 0.16)),
    'PEARL': ("لؤلؤي", lambda: _material("Pearl", (0.95, 0.93, 0.90), 0.25, 0.32)),
    'RUBBER': ("مطاط", lambda: _material("Rubber", (0.10, 0.10, 0.11), 0.0, 0.98)),
    'GLOW_GOLD': ("توهج ذهبي", lambda: _material(
        "Glow Gold", (1.0, 0.85, 0.55), 0.2, 0.5,
        emission=(1.0, 0.80, 0.42), emission_strength=2.2)),
    # v18 materials
    'CHAMPAGNE': ("ذهبي شمبين", lambda: _material(
        "Champagne Gold", (0.79, 0.66, 0.42), 0.95, 0.24)),
    'BRASS': ("نحاس أصفر", lambda: _material(
        "Brass", (0.78, 0.60, 0.28), 0.95, 0.34)),
    'VELVET': ("مخمل أحمر", lambda: _material(
        "Velvet Red", (0.52, 0.12, 0.20), 0.0, 0.98)),
    'CONCRETE': ("خرسانة", lambda: _material(
        "Concrete", (0.58, 0.58, 0.56), 0.0, 0.96)),
    'BAMBOO': ("خيزران", lambda: _material(
        "Bamboo", (0.82, 0.70, 0.42), 0.0, 0.68)),
    'GLASS_GREEN': ("زجاج أخضر", lambda: _material(
        "Glass Green", (0.35, 0.85, 0.55), 0.0, 0.08, alpha=0.45)),
    'NEON_ORANGE': ("نيون برتقالي", lambda: _material(
        "Neon Orange", (1.0, 0.55, 0.15), 0.0, 0.4,
        emission=(1.0, 0.48, 0.10), emission_strength=3.0)),
    'PLATINUM': ("بلاتين", lambda: _material(
        "Platinum", (0.88, 0.89, 0.92), 1.0, 0.18)),
    'AMETHYST': ("جمشت", lambda: _material(
        "Amethyst", (0.52, 0.34, 0.82), 0.15, 0.15)),
    'OAK': ("بلوط", lambda: _material("Oak", (0.62, 0.46, 0.30), 0.0, 0.70)),
    'LINEN': ("كتان", lambda: _material(
        "Linen", (0.90, 0.85, 0.74), 0.0, 0.98)),
    'SILK_PINK': ("حرير وردي", lambda: _material(
        "Silk Pink", (0.96, 0.72, 0.78), 0.10, 0.34)),
    'GLASS_RED': ("زجاج أحمر", lambda: _material(
        "Glass Red", (0.88, 0.30, 0.34), 0.0, 0.08, alpha=0.48)),
    'NEON_BLUE': ("نيون أزرق", lambda: _material(
        "Neon Blue", (0.25, 0.55, 1.0), 0.0, 0.4,
        emission=(0.18, 0.48, 1.0), emission_strength=3.0)),
    'LAVA': ("حمم بركانية", lambda: _material(
        "Lava", (0.96, 0.42, 0.16), 0.0, 0.75,
        emission=(1.0, 0.38, 0.10), emission_strength=2.6)),
    'HOLOGRAM': ("هولوغرام", lambda: _material(
        "Hologram", (0.35, 0.85, 1.0), 0.1, 0.2,
        emission=(0.25, 0.75, 1.0), emission_strength=1.6, alpha=0.45)),
}


def _rig_three_point():
    _light("Key", 'AREA', (3, -3, 4), 600, size=3)
    _light("Fill", 'AREA', (-3, -2, 2), 220, size=3)
    _light("Rim", 'AREA', (0, 3.5, 3), 450, color=(1, 0.9, 0.75), size=2)
    _world((0.03, 0.03, 0.04), 0.5)


def _rig_sunset():
    _light("Sunset", 'SUN', (6, -2, 3), 3.5, color=(1, 0.55, 0.3),
           rotation=(1.1, 0.3, 1.2))
    _light("SkyFill", 'AREA', (-3, -3, 4), 150, color=(0.5, 0.65, 1.0), size=4)
    _world((0.95, 0.55, 0.35), 0.7)


def _rig_softbox():
    _light("SoftTop", 'AREA', (0, 0, 5), 700, size=5)
    _light("SoftLeft", 'AREA', (-4, 0, 2), 350, size=3)
    _light("SoftRight", 'AREA', (4, 0, 2), 350, size=3)
    _world((0.9, 0.9, 0.92), 0.9)


def _rig_neon():
    _light("NeonCyan", 'AREA', (-3, -2, 2.5), 500, color=(0.1, 0.85, 1.0), size=2)
    _light("NeonPink", 'AREA', (3, -2, 2.5), 500, color=(1.0, 0.2, 0.75), size=2)
    _world((0.01, 0.01, 0.03), 0.4)


def _rig_golden():
    _light("GoldenSun", 'SUN', (7, -3, 4), 4.0, color=(1, 0.72, 0.45),
           rotation=(1.15, 0.3, 1.0))
    _light("GoldenFill", 'AREA', (-4, -4, 3.5), 240,
           color=(1, 0.85, 0.70), size=4)
    _world((0.85, 0.62, 0.42), 0.7)


def _rig_moon():
    _light("Moon", 'SUN', (-6, -3, 10), 2.4, color=(0.72, 0.84, 1.0),
           rotation=(0.8, -0.4, -0.7))
    _light("WarmWindow", 'POINT', (3, -3, 2.2), 180,
           color=(1, 0.82, 0.60), size=1)
    _world((0.10, 0.16, 0.32), 0.8)


def _rig_museum():
    _light("MuseumSpot", 'SPOT', (2.5, -3.5, 7), 1500,
           color=(1, 0.92, 0.80), size=2, rotation=(0.65, 0.25, 0.55))
    _light("MuseumRim", 'AREA', (-4, 3, 5), 500,
           color=(1, 0.88, 0.72), size=3)
    _world((0.16, 0.14, 0.12), 0.6)


def _rig_underwater():
    _light("WaterSun", 'SUN', (4, -3, 12), 3.2, color=(0.55, 0.90, 1.0),
           rotation=(0.55, 0.2, 0.6))
    _light("WaterGlow", 'AREA', (-4, -4, 4), 420,
           color=(0.30, 0.85, 0.95), size=5)
    _world((0.08, 0.38, 0.55), 0.85)


def _rig_forest():
    _light("ForestSun", 'SUN', (6, -4, 11), 3.4, color=(0.85, 1.0, 0.82),
           rotation=(0.85, 0.3, 0.65))
    _light("ForestFill", 'AREA', (-4, -3, 4), 300, color=(0.65, 0.90, 0.70),
           size=5)
    _world((0.30, 0.48, 0.34), 0.75)


def _rig_city_night():
    _light("CityBlue", 'AREA', (4, -3, 5), 560, color=(0.55, 0.75, 1.0),
           size=3.5)
    _light("CityLamp", 'POINT', (-3, -2.5, 2.4), 320, color=(1, 0.78, 0.45),
           size=1)
    _world((0.05, 0.07, 0.16), 0.8)


def _rig_stage():
    _light("StagePurple", 'SPOT', (4, -4, 7), 1600, color=(0.65, 0.45, 1.0),
           size=2, rotation=(0.7, 0.3, 0.6))
    _light("StageCyan", 'SPOT', (-4, -4, 7), 1400, color=(0.25, 0.80, 1.0),
           size=2, rotation=(0.7, -0.3, -0.6))
    _world((0.06, 0.04, 0.12), 0.7)


def _rig_fireplace():
    _light("FireGlow", 'POINT', (2.8, -2.8, 1.4), 520, color=(1, 0.58, 0.28),
           size=1)
    _light("WarmFill", 'AREA', (-4, -3.5, 4.5), 300, color=(1, 0.85, 0.68),
           size=4)
    _world((0.18, 0.12, 0.08), 0.6)


def _rig_egypt_sun():
    _light("EgyptSun", 'SUN', (7, -4, 10), 4.1, color=(1, 0.94, 0.80),
           rotation=(0.9, 0.3, 0.7))
    _light("SandFill", 'AREA', (-4, -3, 4), 280, color=(1, 0.90, 0.74),
           size=4)
    _world((0.52, 0.69, 0.94), 0.9)


def _rig_aurora():
    _light("AuroraGreen", 'AREA', (3.5, -2.5, 6), 640,
           color=(0.35, 0.95, 0.62), size=4)
    _light("AuroraBlue", 'AREA', (-4, 2.5, 5), 520,
           color=(0.45, 0.65, 1.0), size=3.5)
    _world((0.05, 0.14, 0.22), 0.85)


def _rig_bakery():
    _light("BakeryKey", 'AREA', (3.5, -3.5, 5), 700,
           color=(1, 0.88, 0.70), size=4)
    _light("BakeryWarm", 'POINT', (-3, -2, 2.6), 280,
           color=(1, 0.80, 0.56), size=1)
    _world((0.62, 0.54, 0.44), 0.6)


def _rig_space():
    _light("SpaceBlue", 'AREA', (4.5, -3.5, 5.5), 700,
           color=(0.55, 0.78, 1.0), size=4)
    _light("SpaceRim", 'AREA', (-4.5, 3, 4.5), 520,
           color=(0.35, 0.55, 1.0), size=3.5)
    _world((0.03, 0.05, 0.12), 0.8)


LIGHTING = {
    'THREE_POINT': ("إضاءة ثلاث نقاط", _rig_three_point),
    'SUNSET': ("غروب", _rig_sunset),
    'SOFTBOX': ("إضاءة ناعمة", _rig_softbox),
    'NEON': ("نيون ليلي", _rig_neon),
    'GOLDEN': ("ساعة ذهبية", _rig_golden),
    'MOON': ("ضوء قمر", _rig_moon),
    'MUSEUM': ("متحف دافئ", _rig_museum),
    'UNDERWATER': ("تحت الماء", _rig_underwater),
    'FOREST': ("غابة خضراء", _rig_forest),
    'CITY_NIGHT': ("مدينة ليلية", _rig_city_night),
    'STAGE': ("مسرح وحفل", _rig_stage),
    'FIREPLACE': ("مدفأة دافئة", _rig_fireplace),
    'EGYPT_SUN': ("شمس مصرية", _rig_egypt_sun),
    'AURORA': ("شفق قطبي", _rig_aurora),
    'BAKERY': ("مخبز دافئ", _rig_bakery),
    'SPACE': ("فضاء أزرق", _rig_space),
}


# ---------------------------------------------------------------- operators


def _invoke_dialog(context, operator, width):
    """Props dialog with Arabic confirm/cancel when the build allows.

    Newer cores accept confirm_text/cancel_text; older ones raise
    TypeError, so fall back step by step to the plain dialog and
    never break the tap that opened it.
    """
    wm = context.window_manager
    for kwargs in ({"confirm_text": A("تأكيد"), "cancel_text": A("إلغاء")},
                   {"confirm_text": A("تأكيد")}, {}):
        try:
            return wm.invoke_props_dialog(operator, width=width, **kwargs)
        except TypeError:
            continue
    return wm.invoke_props_dialog(operator, width=width)

class FORGE3D_OT_template(Operator):
    bl_idname = "forge3d.template"
    bl_label = A("قالب مشهد")
    bl_description = A("ابنِ قالب مشهد كامل بنقرة واحدة ثم عدّله براحتك")
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(items=[(k, A(v[0]), "") for k, v in TEMPLATES.items()])

    def execute(self, context):
        try:
            _object_mode(context)
            TEMPLATES[self.kind][1]()
            _frame_all(context)
        except Exception as exc:  # never crash the phone UI
            self.report({'ERROR'}, A("فشل إنشاء القالب") + f": {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, A("تم إنشاء القالب عدّله براحتك"))
        return {'FINISHED'}


class FORGE3D_OT_material(Operator):
    bl_idname = "forge3d.material"
    bl_label = A("خامة سريعة")
    bl_description = A("طبّق خامة جاهزة على المجسّم المحدد بنقرة واحدة")
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(items=[(k, A(v[0]), "") for k, v in MATERIALS.items()])

    def execute(self, context):
        obj = _active(context)
        if obj is None or obj.type not in {'MESH', 'FONT', 'CURVE'}:
            self.report({'WARNING'}, A("اختر مجسما أولا"))
            return {'CANCELLED'}
        try:
            _assign(obj, MATERIALS[self.kind][1]())
        except Exception as exc:
            self.report({'ERROR'}, A("فشل تطبيق الخامة") + f": {exc}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FORGE3D_OT_lighting(Operator):
    bl_idname = "forge3d.lighting"
    bl_label = A("إضاءة سريعة")
    bl_description = A("أضف إضاءة جاهزة كاملة لمشهدك بنقرة واحدة")
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(items=[(k, A(v[0]), "") for k, v in LIGHTING.items()])

    def execute(self, context):
        try:
            _object_mode(context)
            LIGHTING[self.kind][1]()
        except Exception as exc:
            self.report({'ERROR'}, A("فشل تطبيق الإضاءة") + f": {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, A("تمت الإضاءة"))
        return {'FINISHED'}


SCULPT_TOOLS = {
    'DRAW': ("رسم", "builtin_brush.Draw"),
    'CLAY': ("طين", "builtin_brush.Clay Strips"),
    'SMOOTH': ("تنعيم", "builtin_brush.Smooth"),
    'GRAB': ("سحب", "builtin_brush.Grab"),
    'PINCH': ("ضغط", "builtin_brush.Pinch"),
    'CREASE': ("تجعيد", "builtin_brush.Crease"),
    'FLATTEN': ("تسطيح", "builtin_brush.Flatten"),
    'SCRAPE': ("كشط", "builtin_brush.Scrape"),
    'INFLATE': ("نفخ", "builtin_brush.Inflate"),
    'BLOB': ("كتلة", "builtin_brush.Blob"),
    'LAYER': ("طبقة", "builtin_brush.Layer"),
    'FILL': ("ملء", "builtin_brush.Fill"),
    'SNAKE_HOOK': ("خطاف سحب", "builtin_brush.Snake Hook"),
    'MASK': ("قناع حماية", "builtin_brush.Mask"),
    'POSE': ("وضعية", "builtin_brush.Pose"),
    'NUDGE': ("دفع", "builtin_brush.Nudge"),
    'ROTATE': ("تدوير نحت", "builtin_brush.Rotate"),
    'CLOTH': ("قماش", "builtin_brush.Cloth"),
    'DRAW_SHARP': ("رسم حاد", "builtin_brush.Draw Sharp"),
    'MULTIPLANE_SCRAPE': ("كشط متعدد", "builtin_brush.Multiplane Scrape"),
    'THUMB': ("إبهام", "builtin_brush.Thumb"),
    'ELASTIC': ("تشوه مرن", "builtin_brush.Elastic Deform"),
    'BOUNDARY': ("حدود مرنة", "builtin_brush.Boundary"),
    'SLIDE_RELAX': ("إرخاء انزلاقي", "builtin_brush.Slide Relax"),
    'SIMPLIFY': ("تبسيط نحت", "builtin_brush.Simplify"),
    'CLAY_THUMB': ("إبهام طين", "builtin_brush.Clay Thumb"),
    'PAINT_SCULPT': ("رسم على النحت", "builtin_brush.Paint"),
    'SMEAR': ("مسح لوني", "builtin_brush.Smear"),
}


class FORGE3D_OT_sculpt(Operator):
    bl_idname = "forge3d.sculpt_tool"
    bl_label = A("أداة نحت")
    bl_description = A("اختر فرشاة نحت واسحب على المجسّم الشبكي")
    kind: EnumProperty(items=[(k, A(v[0]), "") for k, v in SCULPT_TOOLS.items()])

    def execute(self, context):
        obj = _active(context)
        if obj is None or obj.type != 'MESH':
            self.report({'WARNING'}, A("اختر مجسما شبكيا للنحت"))
            return {'CANCELLED'}
        try:
            bpy.ops.object.mode_set(mode='SCULPT')
            bpy.ops.wm.tool_set_by_id(name=SCULPT_TOOLS[self.kind][1])
        except Exception as exc:
            self.report({'ERROR'}, A("فشلت أداة النحت") + f": {exc}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FORGE3D_OT_model(Operator):
    bl_idname = "forge3d.model_action"
    bl_label = A("نمذجة لمسية")
    bl_description = A("أدوات نمذجة وإضافة مبسطة بأزرار لمس ضخمة")
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[
        ('ADD_CUBE', A("مكعب"), ""), ('ADD_SPHERE', A("كرة"), ""),
        ('ADD_CYLINDER', A("أسطوانة"), ""), ('ADD_CONE', A("مخروط"), ""),
        ('ADD_TORUS', A("حلقة"), ""), ('ADD_PLANE', A("سطح"), ""),
        ('SUBDIVIDE', A("تقسيم"), ""), ('MIRROR', A("مرآة"), ""),
        ('ARRAY', A("تكرار"), ""), ('SOLIDIFY', A("سماكة"), ""),
        ('BEVEL', A("حواف ناعمة"), ""), ('SMOOTH', A("تنعيم"), ""),
        ('APPLY', A("تطبيق التحويل"), ""), ('ORIGIN', A("الأصل للمركز"), ""),
        ('EDIT', A("وضع التحرير"), ""), ('OBJECT', A("وضع المجسم"), ""),
        ('ADD_ICO', A("كرة شبكية"), ""), ('ADD_MONKEY', A("قرد تجريبي"), ""),
        ('ADD_TEXT', A("نص ثلاثي"), ""), ('ADD_LIGHT', A("إضاءة"), ""),
        ('ADD_CAMERA', A("كاميرا"), ""), ('MIRROR_Y', A("مرآة أمام وخلف"), ""),
        ('ARRAY_Y', A("صف أمامي"), ""), ('DECIMATE', A("تبسيط الشكل"), ""),
        ('WIREFRAME', A("هيكل سلكي"), ""),
        ('ADD_CIRCLE', A("دائرة"), ""), ('ADD_GRID', A("شبكة أرضية"), ""),
        ('ADD_CURVE', A("منحنى"), ""), ('ADD_EMPTY', A("عنصر فارغ"), ""),
        ('MIRROR_Z', A("مرآة فوق وتحت"), ""), ('ARRAY_Z', A("صف عمودي"), ""),
        ('SCREW', A("دوران لولبي"), ""), ('WAVE', A("موجة"), ""),
    ])

    def execute(self, context):
        try:
            a = self.action
            if a == 'ADD_CUBE':
                bpy.ops.mesh.primitive_cube_add()
            elif a == 'ADD_SPHERE':
                bpy.ops.mesh.primitive_uv_sphere_add()
                bpy.ops.object.shade_smooth()
            elif a == 'ADD_CYLINDER':
                bpy.ops.mesh.primitive_cylinder_add()
                bpy.ops.object.shade_smooth()
            elif a == 'ADD_CONE':
                bpy.ops.mesh.primitive_cone_add()
            elif a == 'ADD_TORUS':
                bpy.ops.mesh.primitive_torus_add()
            elif a == 'ADD_PLANE':
                bpy.ops.mesh.primitive_plane_add()
            elif a in {'SUBDIVIDE', 'MIRROR', 'ARRAY', 'SOLIDIFY', 'BEVEL'}:
                obj = _active(context)
                if obj is None or obj.type != 'MESH':
                    self.report({'WARNING'}, A("اختر مجسما أولا"))
                    return {'CANCELLED'}
                _object_mode(context)
                kinds = {'SUBDIVIDE': 'SUBSURF', 'MIRROR': 'MIRROR',
                         'ARRAY': 'ARRAY', 'SOLIDIFY': 'SOLIDIFY',
                         'BEVEL': 'BEVEL'}
                mod = obj.modifiers.new("Forge" + a.title(), kinds[a])
                if a == 'SUBDIVIDE':
                    mod.levels = 2
                    mod.render_levels = 2
                elif a == 'ARRAY':
                    mod.count = 3
                elif a == 'SOLIDIFY':
                    mod.thickness = 0.05
                elif a == 'BEVEL':
                    mod.width = 0.03
                    mod.segments = 3
            elif a == 'ADD_ICO':
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,
                                                      radius=1.0)
                bpy.ops.object.shade_smooth()
            elif a == 'ADD_MONKEY':
                bpy.ops.mesh.primitive_monkey_add()
                bpy.ops.object.shade_smooth()
            elif a == 'ADD_TEXT':
                bpy.ops.object.text_add()
            elif a == 'ADD_LIGHT':
                bpy.ops.object.light_add(type='AREA', location=(3, -3, 4))
            elif a == 'ADD_CAMERA':
                bpy.ops.object.camera_add(location=(6, -6, 4),
                                          rotation=(1.1, 0.0, 0.785))
            elif a in {'MIRROR_Y', 'ARRAY_Y', 'DECIMATE', 'WIREFRAME',
                       'MIRROR_Z', 'ARRAY_Z', 'SCREW', 'WAVE'}:
                obj = _active(context)
                if obj is None or obj.type != 'MESH':
                    self.report({'WARNING'}, A("اختر مجسما أولا"))
                    return {'CANCELLED'}
                _object_mode(context)
                kinds = {'MIRROR_Y': 'MIRROR', 'ARRAY_Y': 'ARRAY',
                         'DECIMATE': 'DECIMATE', 'WIREFRAME': 'WIREFRAME',
                         'MIRROR_Z': 'MIRROR', 'ARRAY_Z': 'ARRAY',
                         'SCREW': 'SCREW', 'WAVE': 'WAVE'}
                mod = obj.modifiers.new("Forge" + a.title().replace("_", ""),
                                        kinds[a])
                if a == 'MIRROR_Y':
                    mod.use_axis = (False, True, False)
                    mod.use_clip = True
                elif a == 'ARRAY_Y':
                    step = max(0.2, obj.dimensions[1] * 1.35)
                    mod.count = 4
                    mod.use_relative_offset = False
                    mod.use_constant_offset = True
                    mod.constant_offset_displace = (0, step, 0)
                elif a == 'DECIMATE':
                    mod.ratio = 0.55
                elif a == 'WIREFRAME':
                    mod.thickness = 0.025
                elif a == 'MIRROR_Z':
                    mod.use_axis = (False, False, True)
                    mod.use_clip = True
                elif a == 'ARRAY_Z':
                    step = max(0.2, obj.dimensions[2] * 1.35)
                    mod.count = 4
                    mod.use_relative_offset = False
                    mod.use_constant_offset = True
                    mod.constant_offset_displace = (0, 0, step)
                elif a == 'SCREW':
                    mod.angle = 6.283185307179586
                    mod.screw_offset = 0.6
                    mod.iterations = 2
                elif a == 'WAVE':
                    mod.height = 0.35
                    mod.width = 1.4
            elif a == 'ADD_CIRCLE':
                bpy.ops.mesh.primitive_circle_add(radius=1.0, fill_type='NGON')
            elif a == 'ADD_GRID':
                bpy.ops.mesh.primitive_grid_add(size=4.0)
            elif a == 'ADD_CURVE':
                bpy.ops.curve.primitive_bezier_curve_add()
            elif a == 'ADD_EMPTY':
                bpy.ops.object.empty_add(type='PLAIN_AXES')
            elif a == 'SMOOTH':
                _object_mode(context)
                bpy.ops.object.shade_smooth()
            elif a == 'APPLY':
                _object_mode(context)
                bpy.ops.object.transform_apply(location=True, rotation=True,
                                               scale=True)
            elif a == 'ORIGIN':
                _object_mode(context)
                bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY',
                                          center='BOUNDS')
            elif a == 'EDIT':
                bpy.ops.object.mode_set(mode='EDIT')
            elif a == 'OBJECT':
                _object_mode(context)
        except Exception as exc:
            self.report({'ERROR'}, A("فشل إجراء النمذجة") + f": {exc}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FORGE3D_OT_shortcut(Operator):
    """On-screen replacement for keyboard shortcuts (phones have none)."""
    bl_idname = "forge3d.shortcut"
    bl_label = A("اختصار شاشة")
    bl_description = A("اختصارات شاشة بدل لوحة المفاتيح: تراجع وحفظ وعرض")
    action: EnumProperty(items=[
        ('UNDO', A("تراجع"), ""), ('REDO', A("إعادة"), ""),
        ('DUPLICATE', A("نسخ"), ""), ('DELETE', A("حذف"), ""),
        ('HIDE', A("إخفاء"), ""), ('SHOW_ALL', A("إظهار الكل"), ""),
        ('FRAME_SELECTED', A("توسيط المحدد"), ""), ('FRAME_ALL', A("عرض الكل"), ""),
        ('FRONT', A("أمامي"), ""), ('TOP', A("علوي"), ""),
        ('RIGHT', A("جانبي"), ""), ('CAMERA', A("الكاميرا"), ""),
        ('SOLID', A("مصمت"), ""), ('MATERIAL', A("خامات"), ""),
        ('RENDERED', A("معاينة نهائية"), ""), ('WIREFRAME', A("سلكي"), ""),
        ('XRAY', A("عرض شفاف"), ""), ('SELECT_ALL', A("تحديد الكل"), ""),
        ('DESELECT', A("إلغاء التحديد"), ""), ('SAVE', A("حفظ"), ""),
        ('LEFT', A("يساري"), ""), ('BACK', A("خلفي"), ""),
        ('BOTTOM', A("سفلي"), ""), ('ORTHO', A("منظور/متعامد"), ""),
        ('LOCAL', A("عزل المحدد"), ""), ('RENDER', A("تصوير"), ""),
    ])

    def execute(self, context):
        try:
            a = self.action
            if a == 'UNDO':
                bpy.ops.ed.undo()
            elif a == 'REDO':
                bpy.ops.ed.redo()
            elif a == 'DUPLICATE':
                _object_mode(context)
                bpy.ops.object.duplicate_move()
            elif a == 'DELETE':
                _object_mode(context)
                bpy.ops.object.delete(use_global=False)
            elif a == 'HIDE':
                _object_mode(context)
                bpy.ops.object.hide_view_set(unselected=False)
            elif a == 'SHOW_ALL':
                bpy.ops.object.hide_view_clear()
            elif a == 'SELECT_ALL':
                _object_mode(context)
                bpy.ops.object.select_all(action='SELECT')
            elif a == 'DESELECT':
                _object_mode(context)
                bpy.ops.object.select_all(action='DESELECT')
            elif a == 'SAVE':
                if bpy.data.filepath:
                    bpy.ops.wm.save_mainfile()
                else:
                    bpy.ops.wm.save_as_mainfile('INVOKE_DEFAULT')
            elif a == 'RENDER':
                bpy.ops.render.render()
            else:
                self._view(context, a)
        except Exception as exc:
            self.report({'ERROR'}, A("فشل الاختصار") + f": {exc}")
            return {'CANCELLED'}
        return {'FINISHED'}

    def _view(self, context, action):
        area = next((ar for ar in context.screen.areas
                     if ar.type == 'VIEW_3D'), None)
        if area is None:
            return
        space = area.spaces.active
        shading = {'SOLID': 'SOLID', 'MATERIAL': 'MATERIAL',
                   'RENDERED': 'RENDERED', 'WIREFRAME': 'WIREFRAME'}
        if action in shading:
            space.shading.type = shading[action]
            return
        if action == 'XRAY':
            space.shading.show_xray = not space.shading.show_xray
            return
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        with context.temp_override(area=area, region=region):
            if action == 'FRAME_SELECTED':
                bpy.ops.view3d.view_selected()
            elif action == 'FRAME_ALL':
                bpy.ops.view3d.view_all()
            elif action == 'FRONT':
                bpy.ops.view3d.view_axis(type='FRONT')
            elif action == 'TOP':
                bpy.ops.view3d.view_axis(type='TOP')
            elif action == 'RIGHT':
                bpy.ops.view3d.view_axis(type='RIGHT')
            elif action == 'CAMERA':
                bpy.ops.view3d.view_camera()
            elif action == 'LEFT':
                bpy.ops.view3d.view_axis(type='LEFT')
            elif action == 'BACK':
                bpy.ops.view3d.view_axis(type='BACK')
            elif action == 'BOTTOM':
                bpy.ops.view3d.view_axis(type='BOTTOM')
            elif action == 'ORTHO':
                bpy.ops.view3d.view_persportho()
            elif action == 'LOCAL':
                bpy.ops.view3d.localview()


class FORGE3D_OT_battery(Operator):
    """Battery saver: cuts Eevee samples/shadows/subdiv, restores on toggle."""
    bl_idname = "forge3d.battery_saver"
    bl_label = A("توفير البطارية")
    bl_description = A("قلّل العينات والظلال مؤقتًا لتوفير البطارية")
    bl_options = {'REGISTER'}

    def execute(self, context):
        scene = context.scene
        try:
            eevee = getattr(scene, "eevee", None)
            if scene.get("forge_battery_saver"):
                if eevee is not None:
                    eevee.taa_render_samples = int(
                        scene.get("forge_prev_samples", 64))
                    if hasattr(eevee, "use_shadows"):
                        eevee.use_shadows = bool(
                            scene.get("forge_prev_shadows", True))
                scene.render.use_simplify = bool(
                    scene.get("forge_prev_simplify", False))
                scene.render.resolution_percentage = int(
                    scene.get("forge_prev_res_percent", 100))
                if eevee is not None:
                    eevee.taa_samples = int(
                        scene.get("forge_prev_view_samples", 16))
                scene["forge_battery_saver"] = False
                self.report({'INFO'}, A("أوقف توفير البطارية عادت الجودة الكاملة"))
            else:
                if eevee is not None:
                    scene["forge_prev_samples"] = int(eevee.taa_render_samples)
                    eevee.taa_render_samples = 8
                    if hasattr(eevee, "use_shadows"):
                        scene["forge_prev_shadows"] = bool(eevee.use_shadows)
                        eevee.use_shadows = False
                scene["forge_prev_simplify"] = bool(scene.render.use_simplify)
                scene["forge_prev_res_percent"] = int(
                    scene.render.resolution_percentage)
                if eevee is not None:
                    scene["forge_prev_view_samples"] = int(eevee.taa_samples)
                    eevee.taa_samples = 4
                scene.render.use_simplify = True
                scene.render.simplify_subdivision = 0
                scene.render.resolution_percentage = 50
                scene["forge_battery_saver"] = True
                self.report({'INFO'}, A("توفير البطارية يعمل عينات وظلال أقل"))
        except Exception as exc:
            self.report({'ERROR'}, A("فشل توفير البطارية") + f": {exc}")
            return {'CANCELLED'}
        return {'FINISHED'}


def _export_dir():
    for candidate in ("~/Download/Forge3D", "~/Documents/Forge3D",
                      "~/Forge3D"):
        path = os.path.expanduser(candidate)
        try:
            os.makedirs(path, exist_ok=True)
            if os.access(path, os.W_OK):
                return path
        except OSError:
            continue
    return bpy.app.tempdir


class FORGE3D_OT_export(Operator):
    bl_idname = "forge3d.export_one_tap"
    bl_label = A("تصدير بزر واحد")
    bl_description = A("صدّر بتسع صيغ بزر واحد منها ABC وX3D")
    kind: EnumProperty(items=[('GLB', "GLB", A("للألعاب والويب")),
                              ('OBJ', "OBJ", A("صيغة عامة")),
                              ('STL', "STL", A("للطباعة ثلاثية الأبعاد")),
                              ('FBX', "FBX", A("لمحركات الألعاب")),
                              ('PLY', "PLY", A("للمسح والطباعة")),
                              ('GLTF', "glTF", A("ملفات منفصلة للويب")),
                              ('USD', "USD", A("للواقع المعزز")),
                              ('ABC', "ABC", A("حركة للسينما")),
                              ('X3D', "X3D", A("صيغة ويب ثلاثية")),
                              ('BLEND', A("نسخة المشروع"),
                               A("ملف قابل للتحرير"))])

    def execute(self, context):
        _object_mode(context)
        base = os.path.splitext(os.path.basename(bpy.data.filepath))[0] \
            or "forge3d-scene"
        folder = _export_dir()
        try:
            if self.kind == 'GLB':
                path = os.path.join(folder, base + ".glb")
                bpy.ops.export_scene.gltf(filepath=path,
                                          export_format='GLB')
            elif self.kind == 'OBJ':
                path = os.path.join(folder, base + ".obj")
                bpy.ops.wm.obj_export(filepath=path)
            elif self.kind == 'STL':
                path = os.path.join(folder, base + ".stl")
                bpy.ops.wm.stl_export(filepath=path)
            elif self.kind == 'FBX':
                path = os.path.join(folder, base + ".fbx")
                bpy.ops.export_scene.fbx(filepath=path)
            elif self.kind == 'PLY':
                path = os.path.join(folder, base + ".ply")
                bpy.ops.wm.ply_export(filepath=path)
            elif self.kind == 'GLTF':
                path = os.path.join(folder, base + ".gltf")
                bpy.ops.export_scene.gltf(filepath=path,
                                          export_format='GLTF_SEPARATE')
            elif self.kind == 'USD':
                path = os.path.join(folder, base + ".usdc")
                bpy.ops.wm.usd_export(filepath=path)
            elif self.kind == 'ABC':
                path = os.path.join(folder, base + ".abc")
                bpy.ops.wm.alembic_export(filepath=path)
            elif self.kind == 'X3D':
                path = os.path.join(folder, base + ".x3d")
                try:
                    bpy.ops.export_scene.x3d(filepath=path)
                except Exception:
                    bpy.ops.wm.x3d_export(filepath=path)
            else:
                path = os.path.join(folder, base + "-copy.blend")
                bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        except Exception as exc:
            self.report({'ERROR'}, A("فشل التصدير") + f": {exc}")
            return {'CANCELLED'}
        _share_path(context, path)
        self.report({'INFO'}, A("تم التصدير ونسخ المسار للمشاركة") + f": {path}")
        return {'FINISHED'}


def _share_path(context, path):
    """Prepare sharing: clipboard path + remember as last export."""
    try:
        context.window_manager.clipboard = path
    except Exception:
        pass
    try:
        context.scene["forge_last_export"] = path
    except Exception:
        pass
    return path


class FORGE3D_OT_render(Operator):
    bl_idname = "forge3d.stage_render"
    bl_label = A("تصوير المشهد")
    bl_description = A("صوّر المشهد صورة نهائية بجودة تختارها")
    bl_options = {'REGISTER'}
    quality: EnumProperty(items=[('DRAFT', A("مسودة"), ""),
                                 ('FAST', A("سريع"), ""),
                                 ('BALANCED', A("متوازن"), ""),
                                 ('HIGH', A("جودة عالية"), ""),
                                 ('ULTRA', A("فائقة"), ""),
                                 ('POSTER', A("ملصق كبير"), ""),
                                 ('CINEMA', A("سينمائي"), ""),
                                 ('PRINT', A("طباعة كبيرة"), "")],
                          default='BALANCED')

    def execute(self, context):
        import time
        scene = context.scene
        samples = {'DRAFT': 8, 'FAST': 16, 'BALANCED': 32, 'HIGH': 64,
                   'ULTRA': 128, 'POSTER': 192, 'CINEMA': 96,
                   'PRINT': 160}[self.quality]
        percent = {'DRAFT': 35, 'FAST': 50, 'BALANCED': 75, 'HIGH': 100,
                   'ULTRA': 100, 'POSTER': 125, 'CINEMA': 100,
                   'PRINT': 150}[self.quality]
        if scene.get("forge_battery_saver"):
            samples, percent = 8, 50
        eevee = getattr(scene, "eevee", None)
        if eevee is not None:
            eevee.taa_render_samples = samples
        scene.render.resolution_percentage = percent
        scene.render.filepath = os.path.join(
            _export_dir(), "forge3d-render-%d.png" % int(time.time()))
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as exc:
            self.report({'ERROR'}, A("فشل التصوير") + f": {exc}")
            return {'CANCELLED'}
        _share_path(context, scene.render.filepath)
        self.report({'INFO'},
                    A("تم تصوير المشهد ونسخ المسار للمشاركة") +
                    f": {scene.render.filepath}")
        return {'FINISHED'}


class FORGE3D_OT_share(Operator):
    bl_idname = "forge3d.stage_share"
    bl_label = A("مشاركة المشروع")
    bl_description = A("انسخ مسار ملف المشروع لمشاركته في أي تطبيق")
    bl_options = {'REGISTER'}

    def execute(self, context):
        path = context.scene.get("forge_last_export") or bpy.data.filepath
        if not path or not os.path.isfile(path):
            self.report({'WARNING'},
                        A("احفظ أو صدّر المشروع أولا ثم شاركه"))
            return {'CANCELLED'}
        _share_path(context, path)
        self.report({'INFO'},
                    A("تم نسخ مسار الملف الصقه في أي تطبيق للمشاركة") +
                    f": {path}")
        return {'FINISHED'}


# ---------------------------------------------------------------- recents

def _registry_path():
    folder = bpy.utils.user_resource('CONFIG', path="forge3d", create=True)
    return os.path.join(folder, "recent_projects.json")


def _load_recents():
    try:
        with open(_registry_path(), encoding="utf-8") as fh:
            items = json.load(fh)
        return [p for p in items if isinstance(p, str) and os.path.isfile(p)]
    except (OSError, ValueError):
        return []


def _remember(path):
    if not path:
        return
    items = [p for p in _load_recents() if p != path]
    items.insert(0, path)
    try:
        with open(_registry_path(), "w", encoding="utf-8") as fh:
            json.dump(items[:20], fh, ensure_ascii=False)
    except OSError:
        pass


def _scan_recents():
    found = []
    for root in ("~/Download/Forge3D", "~/Download", "~/Documents/Forge3D",
                 "~/Documents", "~/Forge3D"):
        folder = os.path.expanduser(root)
        try:
            for name in os.listdir(folder):
                if name.lower().endswith(".blend"):
                    found.append(os.path.join(folder, name))
        except OSError:
            continue
    merged = _load_recents() + [p for p in found if p not in _load_recents()]
    merged.sort(key=lambda x: os.path.getmtime(x)
                if os.path.isfile(x) else 0, reverse=True)
    return merged[:12]


@bpy.app.handlers.persistent
def _on_save(_dummy):
    _remember(bpy.data.filepath)


class FORGE3D_OT_open_recent(Operator):
    bl_idname = "forge3d.open_recent"
    bl_label = A("فتح مشروع")
    bl_description = A("افتح واحدًا من مشاريعك الحديثة")
    filepath: StringProperty(subtype='FILE_PATH')

    def execute(self, context):
        if not os.path.isfile(self.filepath):
            self.report({'WARNING'}, A("الملف غير موجود"))
            return {'CANCELLED'}
        _remember(self.filepath)
        bpy.ops.wm.open_mainfile(filepath=self.filepath)
        return {'FINISHED'}


TUTORIAL_STEPS = (
    ("مرحبا بك في Forge 3D",
     ("إصبع واحد يدور حول المشهد",
      "إصبعان يحركان المشهد ويكبران ويصغران",
      "ابدأ من قالب جاهز ثم عدّل براحتك",
      "جرّب زر القالب بالأسفل الآن")),
    ("القوالب والخامات",
     ("القوالب تبني مشهدا كاملا بلمسة واحدة",
      "اختر مجسما ثم طبق خامة ذهبية أو زجاجية",
      "الإضاءة الجاهزة تناسب المنتجات والغرف",
      "جرّب قالب المنتج الاحترافي الآن")),
    ("النحت والنمذجة",
     ("اختر مجسما شبكيا ثم أداة نحت واسحب",
      "التنعيم والسحب أسهل أداتين للبداية",
      "التقسيم يجعل السطح أنعم وأدق",
      "المرآة تبني الجانبين معا تلقائيا")),
    ("الحفظ والمشاريع الحديثة",
     ("احفظ كثيرا من زر الحفظ في الاختصارات",
      "مشاريعك الحديثة تظهر في لوحتها الخاصة",
      "نسخة الجلسة تحفظ تلقائيا لحمايتك",
      "استعادة الحفظ التلقائي بعد الإغلاق المفاجئ")),
    ("الأداء والبطارية",
     ("الوضع الخفيف أسرع على الهواتف الضعيفة",
      "توفير البطارية يقلل العينات والظلال",
      "أوقفه قبل التصوير النهائي للجودة الكاملة",
      "جرّب تشغيل توفير البطارية الآن")),
    ("الرندر والتصدير والمشاركة",
     ("التصوير يحول مشهدك إلى صورة نهائية",
      "التصدير بصيغة GLB يناسب الألعاب والويب",
      "صيغة STL تناسب الطباعة ثلاثية الأبعاد",
      "زر المشاركة ينسخ مسار الملف لأي تطبيق")),
    ("جديد: مشاهد أكثر",
     ("90 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "أهرامات الجيزة ومسجد ومنطاد وغواصة وقطة",
      "ابحث بالعربي عن اسم المشهد واضغط الزر",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة وكاميرات",
     ("خامات جديدة: شمبين ومخمل وهولوغرام",
      "إضاءة غابة ومدينة ليلية ومسرح ومدفأة",
      "كاميرات بطولية وعدسة بعيدة وزاوية مائلة",
      "جرّب خامة ثم إضاءة ثم كاميرا قبل الرندر")),
    ("حركات ورسم متقدم",
     ("حركات جديدة: صعود حلزوني ونبض قلب وغوص",
      "التلوين المتدرج يلون حسب الارتفاع",
      "تلوين المربعات وعكس الألوان بنقرة",
      "شغّل الحركة من زر التشغيل الكبير")),
    ("تصدير ورندر احترافي",
     ("صيغ جديدة PLY وglTF وUSD للواقع المعزز",
      "رندر المسودة للمعاينة السريعة",
      "رندر الملصق الكبير للصور الضخمة",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("مشاهد v19 الجديدة",
     ("90 مشهدًا وموديلًا: معبد مصري وفلوكة النيل",
      "مخبز وورشة وفصل ومزرعة ومحطة فضاء",
      "تنين وفيل وكلب وبطريق وعربة طعام",
      "ابحث بالعربي عن أي مشهد واضغط الزر الكبير")),
    ("خامات وإضاءة v19",
     ("خامات بلاتين وجمشت وحرير وحمم بركانية",
      "إضاءة شمس مصرية وشفق قطبي وفضاء أزرق",
      "جرّب خامة ثم إضاءة ثم كاميرا قبل الرندر",
      "كلها بنقرة واحدة من لوحات Forge 3D")),
    ("حركات ونمذجة v19",
     ("تدحرج وقفز ودوران وإعصار ومسح كاميرا",
      "مرآة مزدوجة وشبكة مكررة وقماش واقعي",
      "شغّل الحركة من زر التشغيل الكبير",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v19",
     ("تماثل وفوكسل وقناع ومجموعات وجوه",
      "تلوين مخطط وشرائط ومنقط ودائري",
      "ألوان رملي وسماوي وعشبي وشوكولاتة",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v19",
     ("تصدير ABC لحركة السينما وX3D للويب",
      "رندر سينمائي ورندر طباعة كبيرة",
      "اختر كاميرا جاهزة قبل التصوير النهائي",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("نصائح الهاتف",
     ("كل الأزرار ضخمة ومصممة للمس",
      "ابحث بالعربي بدل التنقل في القوائم",
      "الحفظ التلقائي يحمي عملك دائمًا",
      "وضع الأداء الخفيف يطيل عمر البطارية")),
)


class FORGE3D_OT_help(Operator):
    bl_idname = "forge3d.help_ar"
    bl_label = A("درس تفاعلي بالعربية")
    bl_description = A("درس تفاعلي بالعربية خطوة بخطوة على هاتفك")
    bl_options = {'REGISTER'}
    step: EnumProperty(
        name=A("خطوة الدرس"),
        items=[(str(i), A(title), "")
               for i, (title, _l) in enumerate(TUTORIAL_STEPS)],
        default='0')

    def invoke(self, context, event):
        return _invoke_dialog(context, self, 560)

    def draw(self, context):
        layout = self.layout
        idx = int(self.step)
        title, lines = TUTORIAL_STEPS[idx]
        layout.label(text=APP_NAME + "  v" + APP_VERSION, icon='MESH_CUBE')
        layout.label(text=A(title))
        layout.label(text=A("الخطوة") + " %d / %d" % (idx + 1,
                                                      len(TUTORIAL_STEPS)))
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        col.prop(self, "step", expand=False)
        layout.separator()
        for line in lines:
            layout.label(text=A(line))
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        if idx in (0, 1):
            col.operator("forge3d.template",
                         text=A("جرّب الآن قالب المنتج الاحترافي"),
                         icon='MESH_CUBE').kind = 'PRODUCT'
        elif idx == 2:
            col.operator("forge3d.sculpt_tool",
                         text=A("جرّب الآن أداة التنعيم"),
                         icon='SCULPTMODE_HLT').kind = 'SMOOTH'
        elif idx == 3:
            col.operator("forge3d.shortcut", text=A("جرّب الآن احفظ مشروعك"),
                         icon='FILE_TICK').action = 'SAVE'
        elif idx == 4:
            col.operator("forge3d.battery_saver",
                         text=A("جرّب الآن توفير البطارية"),
                         icon='LIGHT_SUN')
        else:
            col.operator("forge3d.stage_render",
                         text=A("جرّب الآن صوّر المشهد"),
                         icon='RENDER_STILL')

    def execute(self, context):
        self.report({'INFO'}, A("أحسنت أكملت الدرس التفاعلي"))
        return {'FINISHED'}


# ---------------------------------------------------------------- panels

class _ForgePanel(Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Forge 3D"


class FORGE3D_PT_templates(_ForgePanel):
    bl_label = A("12 قوالب مشاهد")
    bl_order = 30
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_templates"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y
        layout.label(text=APP_NAME, icon='MESH_CUBE')
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = TOUCH_SCALE_Y
        for key, (label, _fn) in TEMPLATES.items():
            grid.operator("forge3d.template", text=A(label)).kind = key


class FORGE3D_PT_materials(_ForgePanel):
    bl_label = A("13 خامات وإضاءة")
    bl_order = 31
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_materials"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y_SOFT
        grid = layout.grid_flow(columns=2, align=True)
        for key, (label, _fn) in MATERIALS.items():
            grid.operator("forge3d.material", text=A(label)).kind = key
        layout.separator()
        layout.label(text=A("إضاءة جاهزة"))
        grid = layout.grid_flow(columns=2, align=True)
        for key, (label, _fn) in LIGHTING.items():
            grid.operator("forge3d.lighting", text=A(label)).kind = key


class FORGE3D_PT_sculpt(_ForgePanel):
    bl_label = A("14 نحت ونمذجة")
    bl_order = 32
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_sculpt"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y_SOFT
        grid = layout.grid_flow(columns=2, align=True)
        for key, (label, _tool) in SCULPT_TOOLS.items():
            grid.operator("forge3d.sculpt_tool", text=A(label)).kind = key
        layout.separator()
        layout.label(text=A("إضافة ونمذجة"))
        grid = layout.grid_flow(columns=2, align=True)
        for action, label in (
                ('ADD_CUBE', "مكعب"), ('ADD_SPHERE', "كرة"),
                ('ADD_CYLINDER', "أسطوانة"), ('ADD_CONE', "مخروط"),
                ('ADD_TORUS', "حلقة"), ('ADD_PLANE', "سطح"),
                ('SUBDIVIDE', "تقسيم"), ('MIRROR', "مرآة"),
                ('ARRAY', "تكرار"), ('SOLIDIFY', "سماكة"),
                ('BEVEL', "حواف"), ('SMOOTH', "تنعيم"),
                ('APPLY', "تطبيق"), ('ORIGIN', "الأصل"),
                ('EDIT', "تحرير"), ('OBJECT', "مجسم"),
                ('ADD_ICO', "كرة شبكية"), ('ADD_MONKEY', "قرد تجريبي"),
                ('ADD_TEXT', "نص"), ('ADD_LIGHT', "إضاءة"),
                ('ADD_CAMERA', "كاميرا"), ('MIRROR_Y', "مرآة أمام وخلف"),
                ('ARRAY_Y', "صف أمامي"), ('DECIMATE', "تبسيط"),
                ('WIREFRAME', "هيكل سلكي"), ('ADD_CIRCLE', "دائرة"),
                ('ADD_GRID', "شبكة أرضية"), ('ADD_CURVE', "منحنى"),
                ('ADD_EMPTY', "عنصر فارغ"),
                ('MIRROR_Z', "مرآة فوق وتحت"), ('ARRAY_Z', "صف عمودي"),
                ('SCREW', "دوران لولبي"), ('WAVE', "موجة")):
            grid.operator("forge3d.model_action", text=A(label)).action = action


class FORGE3D_PT_shortcuts(_ForgePanel):
    bl_label = A("15 اختصارات الشاشة")
    bl_order = 33
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_shortcuts"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y_SOFT
        grid = layout.grid_flow(columns=2, align=True)
        for action, label in (
                ('UNDO', "تراجع"), ('REDO', "إعادة"), ('SAVE', "حفظ"),
                ('DUPLICATE', "نسخ"), ('DELETE', "حذف"), ('HIDE', "إخفاء"),
                ('SHOW_ALL', "إظهار الكل"), ('SELECT_ALL', "تحديد الكل"),
                ('DESELECT', "إلغاء التحديد"),
                ('FRAME_SELECTED', "توسيط"), ('FRAME_ALL', "عرض الكل"),
                ('CAMERA', "كاميرا"), ('FRONT', "أمامي"), ('TOP', "علوي"),
                ('RIGHT', "جانبي"), ('SOLID', "مصمت"),
                ('MATERIAL', "خامات"), ('RENDERED', "معاينة"),
                ('WIREFRAME', "سلكي"), ('XRAY', "عرض شفاف"),
                ('LEFT', "يساري"), ('BACK', "خلفي"), ('BOTTOM', "سفلي"),
                ('ORTHO', "منظور/متعامد"), ('LOCAL', "عزل المحدد"),
                ('RENDER', "تصوير")):
            grid.operator("forge3d.shortcut", text=A(label)).action = action


class FORGE3D_PT_export(_ForgePanel):
    bl_label = A("16 تصدير ورندر ومشاركة")
    bl_order = 34
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_export"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير GLB بزر واحد")).kind = 'GLB'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير OBJ بزر واحد")).kind = 'OBJ'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير STL للطباعة")).kind = 'STL'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير FBX للألعاب")).kind = 'FBX'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير PLY")).kind = 'PLY'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير glTF منفصل")).kind = 'GLTF'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير USD")).kind = 'USD'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير ABC للسينما")).kind = 'ABC'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير X3D")).kind = 'X3D'
        layout.operator("forge3d.export_one_tap",
                        text=A("حفظ نسخة المشروع")).kind = 'BLEND'
        layout.separator()
        layout.label(text=A("تصوير بجودة تختارها"), icon='RENDER_STILL')
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = TOUCH_SCALE_Y
        for quality, label in (('DRAFT', "تصوير مسودة"),
                               ('FAST', "تصوير سريع"),
                               ('BALANCED', "تصوير متوازن"),
                               ('HIGH', "تصوير عالي الجودة"),
                               ('ULTRA', "تصوير فائق"),
                               ('POSTER', "تصوير ملصق كبير"),
                               ('CINEMA', "تصوير سينمائي"),
                               ('PRINT', "تصوير طباعة كبيرة")):
            grid.operator("forge3d.stage_render", text=A(label),
                          icon='RENDER_STILL').quality = quality
        layout.operator("forge3d.stage_share", text=A("مشاركة المشروع"),
                        icon='URL')
        layout.separator()
        on = bool(context.scene.get("forge_battery_saver"))
        layout.operator(
            "forge3d.battery_saver",
            text=A("إيقاف توفير البطارية") if on else A("تشغيل توفير البطارية"),
            depress=on)
        layout.operator("forge3d.help_ar", text=A("درس تفاعلي بالعربية"),
                        icon='HELP')


class FORGE3D_PT_recents(_ForgePanel):
    bl_label = A("17 مشاريع حديثة")
    bl_order = 35
    bl_options = {"DEFAULT_CLOSED"}
    bl_idname = "FORGE3D_PT_recents"

    def draw(self, context):
        layout = self.layout
        layout.scale_y = TOUCH_SCALE_Y
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.shortcut", text=A("حفظ المشروع"),
                     icon='FILE_TICK').action = 'SAVE'
        row.operator("wm.open_mainfile", text=A("فتح ملف"),
                     icon='FILE_FOLDER')
        recents = _scan_recents()
        if not recents:
            layout.label(text=A("لا مشاريع بعد احفظ مشروعك وسيظهر هنا"))
            return
        for path in recents:
            op = layout.operator(
                "forge3d.open_recent",
                text=os.path.splitext(os.path.basename(path))[0],
                icon='FILE_BLEND')
            op.filepath = path


CLASSES = (
    FORGE3D_OT_template, FORGE3D_OT_material, FORGE3D_OT_lighting,
    FORGE3D_OT_sculpt, FORGE3D_OT_model, FORGE3D_OT_shortcut,
    FORGE3D_OT_battery, FORGE3D_OT_export, FORGE3D_OT_render,
    FORGE3D_OT_share, FORGE3D_OT_open_recent,
    FORGE3D_OT_help, FORGE3D_PT_templates, FORGE3D_PT_materials,
    FORGE3D_PT_sculpt, FORGE3D_PT_shortcuts, FORGE3D_PT_export,
    FORGE3D_PT_recents,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    if _on_save not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(_on_save)


def unregister():
    if _on_save in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.remove(_on_save)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
