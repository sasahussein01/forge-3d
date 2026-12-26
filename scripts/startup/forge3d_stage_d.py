# Forge 3D v28 — Stage D phone pack
# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D v28: قوالب وخامات وإضاءة ونحت لمسي وتصدير بزر واحد للهاتف.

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
APP_VERSION = "28"
TOUCH_SCALE_Y = 2.6
TOUCH_SCALE_Y_SOFT = 2.4

bl_info = {
    "name": APP_NAME + " — " + A("حزمة الهاتف"),
    "author": APP_NAME,
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("v28: 124 قالبًا عربيًا و176 خامة و106 إضاءة ونحت "
                     "ونمذجة لمسية وتصدير ورندر ودروس عربية للهاتف"),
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


def _sphere(name, location, radius, mat=None, scale=(1, 1, 1)):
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



# ------------------------------------------------------------ v20 templates
def _tpl_cairo_tower():
    stone = _material("Forge TowerStone", (0.88, 0.80, 0.66), 0.0, 0.85)
    gold = _material("Forge Gold", (0.83, 0.62, 0.25), 1.0, 0.28)
    _cylinder("Ground", (0, 0, -0.06), 6.2, 0.12,
              _material("Forge Park", (0.36, 0.58, 0.34), 0.0, 1.0))
    _cylinder("TowerBase", (0, 0, 0.35), 1.15, 0.7, stone)
    _cylinder("TowerShaft", (0, 0, 3.1), 0.42, 4.9, stone)
    for i in range(6):
        _cylinder("TowerRing", (0, 0, 1.2 + i * 0.72), 0.55, 0.10, gold)
    _sphere("TowerTop", (0, 0, 5.95), 0.95, stone, scale=(1, 1, 0.78))
    _cylinder("TowerDeck", (0, 0, 6.45), 0.72, 0.22, gold)
    _cone("TowerSpire", (0, 0, 7.05), 0.28, 1.0, gold)
    for x, y in ((-3.4, -1.6), (3.5, -1.2), (-2.8, 2.4), (3.0, 2.6)):
        _cylinder("PalmTrunk", (x, y, 0.8), 0.09, 1.6,
                  _material("Forge Trunk", (0.45, 0.33, 0.20), 0.0, 0.95))
        _sphere("PalmTop", (x, y, 1.85), 0.62,
                _material("Forge Leaf", (0.28, 0.55, 0.32), 0.0, 0.9),
                scale=(1, 1, 0.5))
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.94, 0.82),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (7.5, -9.5, 5.2), (66, 0, 40))
    _world((0.50, 0.69, 0.94), 0.9)


def _tpl_library():
    sand = _material("Forge SandStone", (0.86, 0.76, 0.58), 0.0, 0.9)
    glass = _material("Forge GlassBlue", (0.45, 0.72, 0.92), 0.1, 0.12,
                      alpha=0.55)
    _cube("Plaza", (0, 0, -0.05), (6.4, 5.2, 0.1), sand)
    _cylinder("LibraryDrum", (0, 0.4, 1.55), 3.1, 3.1, sand)
    _cylinder("LibraryGlass", (0, 0.4, 1.75), 3.16, 1.5, glass)
    _cylinder("LibraryRoof", (0, 0.4, 3.28), 3.35, 0.34, sand)
    _cube("Entrance", (0, -2.95, 0.85), (1.7, 0.5, 1.7), glass, bevel=0.05)
    for x in (-2.4, -1.2, 0, 1.2, 2.4):
        _cube("BookSlab", (x, -3.35, 0.55), (0.55, 0.18, 1.1),
              _material("Forge Book", (0.55, 0.30, 0.22), 0.0, 0.8),
              bevel=0.03)
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.95, 0.85),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (7.5, -9.0, 5.0), (64, 0, 40))
    _world((0.52, 0.71, 0.95), 0.9)


def _tpl_market():
    wall = _material("Forge MarketWall", (0.88, 0.78, 0.62), 0.0, 0.95)
    wood = _material("Forge WoodDark", (0.42, 0.27, 0.15), 0.0, 0.85)
    _cube("Alley", (0, 0, -0.05), (7.2, 5.4, 0.1),
          _material("Forge Cobble", (0.62, 0.58, 0.52), 0.0, 1.0))
    for sx in (-1, 1):
        _cube("ShopWall", (sx * 3.3, 0.6, 1.7), (1.9, 4.6, 3.4), wall,
              bevel=0.04)
        _cube("Awning", (sx * 2.15, -0.4, 2.35), (1.5, 2.2, 0.12),
              _material("Forge Awning", (0.72, 0.28, 0.24), 0.0, 0.9))
        _cube("Counter", (sx * 2.2, -0.4, 0.55), (1.35, 2.0, 1.1), wood,
              bevel=0.04)
        for i, dz in enumerate((1.25, 1.55)):
            _sphere("Goods", (sx * 2.2, -1.0 + i * 1.2, dz), 0.34,
                    _material("Forge Goods", (0.92, 0.62, 0.25), 0.0, 0.8),
                    scale=(1.4, 1.4, 0.7))
    for y in (-2.2, 0, 2.2):
        _sphere("Lantern", (0, y, 3.15), 0.24,
                _material("Forge Lantern", (1.0, 0.78, 0.42), 0.0, 0.5,
                          emission=(1.0, 0.70, 0.32),
                          emission_strength=2.0), scale=(0.85, 0.85, 1.25))
    _light("Key", 'AREA', (4, -5, 6), 650, color=(1, 0.88, 0.70), size=4)
    _camera("ForgeCam", (0, -9.5, 4.6), (68, 0, 0))
    _world((0.96, 0.80, 0.60), 0.75)


def _tpl_bridge():
    stone = _material("Forge BridgeStone", (0.84, 0.78, 0.68), 0.0, 0.9)
    _cube("Nile", (0, 0, -0.35), (8.4, 6.4, 0.12),
          _material("Forge Nile", (0.22, 0.55, 0.78), 0.05, 0.25))
    _cube("Deck", (0, 0, 1.15), (8.2, 1.9, 0.35), stone, bevel=0.04)
    for x in (-3.2, 0, 3.2):
        _cube("Pier", (x, 0, 0.35), (0.7, 1.5, 1.5), stone)
    for sx in (-1, 1):
        _cube("Rail", (0, sx * 0.88, 1.72), (8.2, 0.12, 0.55), stone)
    for x in (-3.4, -1.7, 0, 1.7, 3.4):
        _cylinder("LampPost", (x, -0.85, 2.25), 0.05, 1.1, stone)
        _sphere("Lamp", (x, -0.85, 2.95), 0.17,
                _material("Forge Lamp", (1.0, 0.85, 0.55), 0.0, 0.5,
                          emission=(1.0, 0.78, 0.42),
                          emission_strength=1.8))
    for sx in (-1, 1):
        _cube("LionBase", (sx * 3.9, -1.55, 0.55), (0.8, 0.8, 1.1), stone)
        _sphere("LionBody", (sx * 3.9, -1.55, 1.45), 0.55, stone,
                scale=(0.75, 1.25, 0.8))
        _sphere("LionHead", (sx * 3.9, -2.15, 1.95), 0.36, stone)
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.94, 0.82),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (8.0, -8.5, 5.0), (64, 0, 42))
    _world((0.50, 0.70, 0.94), 0.9)


def _tpl_maze():
    wall = _material("Forge Hedge", (0.24, 0.52, 0.30), 0.0, 1.0)
    _cube("MazeFloor", (0, 0, -0.05), (7.6, 7.6, 0.1),
          _material("Forge Path", (0.86, 0.80, 0.68), 0.0, 1.0))
    rows = [(-2.4, 1.8, 4.6), (0.4, 1.8, 3.4), (2.6, 1.8, 2.2),
            (-1.4, 0.2, 3.6), (1.8, 0.2, 2.6), (-2.8, -1.6, 2.4),
            (0.2, -1.6, 4.2), (2.9, -1.6, 1.8)]
    for x, y, length in rows:
        _cube("MazeWall", (x, y, 0.65), (length, 0.42, 1.3), wall,
              bevel=0.08)
    _sphere("GoalGem", (2.9, 2.9, 0.85), 0.45,
            _material("Forge Gem", (0.30, 0.85, 0.95), 0.15, 0.15,
                      emission=(0.20, 0.70, 0.95), emission_strength=1.4))
    _sphere("Hero", (-3.1, -3.0, 0.55), 0.42,
            _material("Forge Hero", (0.92, 0.42, 0.30), 0.0, 0.65))
    _light("Sun", 'SUN', (6, -4, 10), 3.8, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (7.0, -8.5, 8.5), (52, 0, 40))
    _world((0.52, 0.72, 0.95), 0.9)


def _tpl_kart():
    red = _material("Forge KartRed", (0.86, 0.24, 0.22), 0.25, 0.35)
    dark = _material("Forge Tire", (0.08, 0.08, 0.09), 0.0, 0.95)
    _cube("Track", (0, 0, -0.05), (8.4, 6.2, 0.1),
          _material("Forge Asphalt", (0.24, 0.25, 0.28), 0.0, 1.0))
    for x in (-3.2, -1.6, 0, 1.6, 3.2):
        _cube("TrackLine", (x, 0, 0.02), (0.85, 0.18, 0.04),
              _material("Forge White", (0.95, 0.95, 0.94), 0.0, 0.8))
    _cube("KartBody", (0, 0, 0.48), (2.5, 1.35, 0.42), red, bevel=0.12)
    _cube("KartNose", (1.55, 0, 0.42), (0.9, 1.05, 0.30), red, bevel=0.10)
    _cube("Seat", (-0.55, 0, 0.92), (0.85, 0.95, 0.85), dark, bevel=0.10)
    _cylinder("Steering", (0.55, 0, 1.02), 0.34, 0.08, dark,
              rotation=(0, 1.25, 0))
    for x, y in ((1.05, -0.82), (1.05, 0.82), (-1.0, -0.85), (-1.0, 0.85)):
        _cylinder("Wheel", (x, y, 0.42), 0.42, 0.30, dark,
                  rotation=(1.5708, 0, 0))
    _sphere("DriverHead", (-0.55, 0, 1.72), 0.38,
            _material("Forge Helmet", (0.25, 0.55, 0.95), 0.2, 0.3))
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (6.5, -7.5, 4.2), (64, 0, 42))
    _world((0.52, 0.72, 0.95), 0.9)


def _tpl_owl():
    brown = _material("Forge Owl", (0.48, 0.32, 0.20), 0.0, 0.95)
    cream = _material("Forge OwlBelly", (0.92, 0.84, 0.70), 0.0, 0.95)
    _cylinder("Branch", (0, 0, 0.55), 0.20, 4.6,
              _material("Forge Branch", (0.40, 0.27, 0.16), 0.0, 1.0),
              rotation=(0, 1.5708, 0))
    _sphere("OwlBody", (0, 0, 1.65), 0.95, brown, scale=(0.9, 0.8, 1.18))
    _sphere("OwlBelly", (0, -0.48, 1.55), 0.72, cream,
            scale=(0.82, 0.55, 1.05))
    _sphere("OwlHead", (0, 0, 2.82), 0.72, brown, scale=(1.05, 0.85, 0.9))
    for sx in (-1, 1):
        _cone("EarTuft", (sx * 0.48, 0, 3.55), 0.20, 0.55, brown,
              rotation=(0, sx * 0.35, 0))
        _sphere("EyeWhite", (sx * 0.30, -0.58, 2.92), 0.24, cream)
        _sphere("Eye", (sx * 0.30, -0.76, 2.92), 0.12,
                _material("Forge EyeDark", (0.05, 0.05, 0.06), 0.0, 0.4))
        _sphere("Wing", (sx * 0.88, 0, 1.75), 0.62, brown,
                scale=(0.35, 0.75, 1.2))
    _cone("Beak", (0, -0.72, 2.62), 0.16, 0.42,
          _material("Forge Beak", (0.95, 0.62, 0.22), 0.0, 0.6),
          rotation=(-1.5708, 0, 0))
    _sphere("Moon", (-3.6, 3.2, 4.8), 0.62,
            _material("Forge Moon", (0.96, 0.94, 0.86), 0.0, 0.7,
                      emission=(0.92, 0.90, 0.80), emission_strength=1.2))
    _light("MoonLight", 'SUN', (-5, -3, 9), 2.6,
           color=(0.75, 0.85, 1.0), rotation=(0.8, -0.3, -0.6))
    _camera("ForgeCam", (5.5, -7.5, 3.8), (66, 0, 36))
    _world((0.08, 0.13, 0.30), 0.85)


def _tpl_fox():
    orange = _material("Forge Fox", (0.90, 0.48, 0.20), 0.0, 0.9)
    cream = _material("Forge FoxCream", (0.96, 0.90, 0.80), 0.0, 0.95)
    _cylinder("Meadow", (0, 0, -0.06), 5.6, 0.12,
              _material("Forge Meadow", (0.38, 0.62, 0.34), 0.0, 1.0))
    _sphere("FoxBody", (0, 0, 1.05), 0.95, orange, scale=(1.35, 0.8, 0.85))
    _sphere("FoxHead", (1.45, 0, 1.62), 0.62, orange)
    _cone("FoxSnout", (2.15, 0, 1.45), 0.34, 0.85, cream,
          rotation=(0, 1.5708, 0))
    for sy in (-1, 1):
        _cone("FoxEar", (1.28, sy * 0.36, 2.32), 0.24, 0.65, orange,
              rotation=(sy * 0.25, 0, 0))
        _sphere("FoxEye", (1.92, sy * 0.30, 1.78), 0.09,
                _material("Forge EyeDark", (0.05, 0.05, 0.06), 0.0, 0.4))
        for x in (-0.75, 0.75):
            _cylinder("FoxLeg", (x, sy * 0.42, 0.42), 0.17, 0.85, orange)
    _sphere("FoxTail", (-1.65, 0.35, 1.25), 0.62, orange,
            scale=(1.35, 0.7, 0.8))
    _sphere("TailTip", (-2.45, 0.42, 1.35), 0.40, cream)
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.94, 0.84),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (6.5, -7.5, 4.0), (64, 0, 42))
    _world((0.52, 0.72, 0.95), 0.9)


def _tpl_turtle():
    shell = _material("Forge Shell", (0.30, 0.58, 0.38), 0.0, 0.75)
    skin = _material("Forge TurtleSkin", (0.55, 0.78, 0.58), 0.0, 0.85)
    _cube("Sea", (0, 0, -0.30), (8.6, 6.6, 0.12),
          _material("Forge Sea", (0.18, 0.58, 0.80), 0.05, 0.25))
    _sphere("Shell", (0, 0, 0.55), 1.35, shell, scale=(1.25, 1.0, 0.55))
    _sphere("ShellTop", (0, 0, 0.92), 0.95, shell, scale=(1.15, 0.9, 0.5))
    _sphere("Head", (1.95, 0, 0.62), 0.48, skin)
    for sx, sy in ((1, -1), (1, 1), (-1, -1), (-1, 1)):
        _sphere("Flipper", (sx * 1.25, sy * 1.25, 0.35), 0.55, skin,
                scale=(1.15, 0.55, 0.28))
    for sy in (-1, 1):
        _sphere("Eye", (2.32, sy * 0.26, 0.82), 0.09,
                _material("Forge EyeDark", (0.05, 0.05, 0.06), 0.0, 0.4))
    for x, y in ((-3.2, 2.0), (3.1, 2.3), (-2.8, -2.4)):
        _cone("Coral", (x, y, 0.35), 0.42, 0.9,
              _material("Forge Coral", (0.95, 0.45, 0.42), 0.0, 0.8),
              vertices=9)
    _light("Sun", 'SUN', (5, -4, 10), 3.6, color=(0.85, 0.97, 1.0),
           rotation=(0.85, 0.25, 0.65))
    _camera("ForgeCam", (6.5, -8.0, 5.0), (62, 0, 40))
    _world((0.30, 0.65, 0.88), 0.9)


def _tpl_space_rocket():
    white = _material("Forge RocketWhite", (0.94, 0.94, 0.96), 0.25, 0.32)
    red = _material("Forge RocketRed", (0.85, 0.26, 0.24), 0.2, 0.4)
    _cylinder("LaunchPad", (0, 0, 0.12), 2.6, 0.24,
              _material("Forge Pad", (0.42, 0.44, 0.48), 0.3, 0.7))
    _cylinder("RocketBody", (0, 0, 2.6), 0.72, 3.6, white)
    _cone("RocketNose", (0, 0, 5.05), 0.72, 1.35, red)
    _cylinder("Window", (0, -0.70, 3.55), 0.30, 0.10,
              _material("Forge Window", (0.35, 0.75, 0.98), 0.15, 0.12),
              rotation=(1.5708, 0, 0))
    for sx, sy in ((1, 0), (-1, 0), (0, 1)):
        _cube("Fin", (sx * 0.92, sy * 0.92, 1.15), (0.16, 0.16, 1.25)
              if sx else (0.16, 0.16, 1.25), red, bevel=0.04)
    _cone("Flame", (0, 0, 0.55), 0.48, 1.0,
          _material("Forge Flame", (1.0, 0.62, 0.22), 0.0, 0.6,
                    emission=(1.0, 0.52, 0.16), emission_strength=2.4),
          rotation=(3.14159, 0, 0))
    for x, y, z in ((-3.4, 2.6, 4.6), (3.2, 3.0, 5.4), (-2.6, 3.4, 6.2)):
        _sphere("Star", (x, y, z), 0.22,
                _material("Forge Star", (1, 0.97, 0.88), 0.0, 0.6,
                          emission=(1.0, 0.94, 0.80),
                          emission_strength=1.6))
    _light("Key", 'AREA', (5, -5, 7), 750, color=(0.85, 0.92, 1.0), size=4)
    _camera("ForgeCam", (7.0, -9.0, 5.0), (64, 0, 40))
    _world((0.04, 0.07, 0.20), 0.85)


def _tpl_truck():
    body = _material("Forge TruckBody", (0.30, 0.62, 0.88), 0.25, 0.4)
    dark = _material("Forge Tire", (0.08, 0.08, 0.09), 0.0, 0.95)
    _cube("Road", (0, 0, -0.05), (9.0, 5.6, 0.1),
          _material("Forge Asphalt", (0.24, 0.25, 0.28), 0.0, 1.0))
    _cube("CargoBox", (-1.15, 0, 1.75), (4.3, 2.2, 2.5),
          _material("Forge Cargo", (0.94, 0.94, 0.92), 0.1, 0.55),
          bevel=0.06)
    _cube("Cab", (2.25, 0, 1.28), (2.1, 2.05, 1.85), body, bevel=0.14)
    _cube("Windshield", (3.18, 0, 1.78), (0.18, 1.65, 0.85),
          _material("Forge GlassDark", (0.16, 0.30, 0.42), 0.2, 0.15))
    for x, y in ((2.35, -1.05), (2.35, 1.05), (-1.9, -1.08),
                 (-1.9, 1.08), (-0.55, -1.08), (-0.55, 1.08)):
        _cylinder("Wheel", (x, y, 0.55), 0.55, 0.34, dark,
                  rotation=(1.5708, 0, 0))
    for sy in (-1, 1):
        _sphere("Headlight", (3.34, sy * 0.68, 0.95), 0.17,
                _material("Forge Headlight", (1.0, 0.90, 0.62), 0.0, 0.4,
                          emission=(1.0, 0.85, 0.50),
                          emission_strength=1.5))
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (8.0, -8.5, 5.0), (64, 0, 44))
    _world((0.52, 0.72, 0.95), 0.9)


def _tpl_bus():
    yellow = _material("Forge BusYellow", (0.96, 0.72, 0.22), 0.2, 0.45)
    dark = _material("Forge Tire", (0.08, 0.08, 0.09), 0.0, 0.95)
    _cube("Road", (0, 0, -0.05), (9.2, 5.6, 0.1),
          _material("Forge Asphalt", (0.24, 0.25, 0.28), 0.0, 1.0))
    _cube("BusBody", (0, 0, 1.72), (6.4, 2.25, 2.55), yellow, bevel=0.22)
    _cube("BusStripe", (0, -1.14, 1.18), (6.42, 0.06, 0.42),
          _material("Forge BusStripe", (0.20, 0.24, 0.30), 0.0, 0.7))
    for x in (-2.5, -1.5, -0.5, 0.5, 1.5, 2.45):
        _cube("Window", (x, -1.15, 2.25), (0.78, 0.06, 0.78),
              _material("Forge BusGlass", (0.42, 0.72, 0.92), 0.15, 0.15))
    _cube("Windshield", (3.22, 0, 2.18), (0.08, 1.8, 0.95),
          _material("Forge BusGlass", (0.42, 0.72, 0.92), 0.15, 0.15))
    for x, y in ((2.25, -1.08), (2.25, 1.08), (-2.25, -1.08),
                 (-2.25, 1.08)):
        _cylinder("Wheel", (x, y, 0.58), 0.58, 0.34, dark,
                  rotation=(1.5708, 0, 0))
    for sy in (-1, 1):
        _sphere("Headlight", (3.28, sy * 0.72, 1.05), 0.18,
                _material("Forge Headlight", (1.0, 0.90, 0.62), 0.0, 0.4,
                          emission=(1.0, 0.85, 0.50),
                          emission_strength=1.5))
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _camera("ForgeCam", (8.0, -8.5, 5.0), (64, 0, 44))
    _world((0.52, 0.72, 0.95), 0.9)



# ------------------------------------------------------------ v21 templates
def _tpl_abu_simbel():
    stone = _material("Forge Sandstone", (0.82, 0.68, 0.47), 0.0, 0.9)
    dark = _material("Forge StoneDark", (0.55, 0.44, 0.32), 0.0, 0.92)
    _cube("Cliff", (0, 1.6, 2.2), (4.6, 1.6, 2.2), stone, bevel=0.12)
    _cube("Facade", (0, 0.05, 2.0), (4.2, 0.35, 2.0), dark, bevel=0.06)
    for x in (-3.0, -1.15, 1.15, 3.0):
        _cube("StatueBody", (x, -0.55, 1.15), (0.55, 0.5, 1.15), stone,
              bevel=0.10)
        _sphere("StatueHead", (x, -0.55, 2.62), 0.38, stone,
                scale=(0.9, 0.85, 1.05))
        _cone("StatueCrown", (x, -0.55, 3.18), 0.34, 0.55, dark)
    _cube("Door", (0, -0.38, 0.85), (0.42, 0.10, 0.85),
          _material("Forge DoorDark", (0.10, 0.08, 0.07), 0.0, 0.9))
    _cube("Sand", (0, -1.2, -0.06), (6.5, 3.2, 0.06),
          _material("Forge Sand", (0.90, 0.78, 0.52), 0.0, 1.0))
    _light("Sun", 'SUN', (6, -4, 9), 4.0, color=(1, 0.93, 0.78),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.5, -9.5, 5.5), (64, 0, 38))
    _world((0.52, 0.70, 0.95), 0.9)


def _tpl_qaitbay():
    stone = _material("Forge FortStone", (0.80, 0.72, 0.58), 0.0, 0.9)
    _cube("Sea", (0, -2.6, -0.08), (7.5, 3.0, 0.08),
          _material("Forge Sea", (0.16, 0.52, 0.78), 0.1, 0.18, alpha=0.9))
    _cube("Rock", (0, 0.8, 0.25), (4.4, 2.4, 0.25),
          _material("Forge Rock", (0.52, 0.48, 0.42), 0.0, 0.95))
    _cube("Wall", (0, 0.6, 1.25), (3.4, 1.7, 0.75), stone, bevel=0.06)
    _cube("Keep", (0, 0.9, 2.85), (1.25, 1.05, 1.05), stone, bevel=0.06)
    for x, y in ((-3.1, -0.7), (3.1, -0.7), (-3.1, 1.9), (3.1, 1.9)):
        _cylinder("Tower", (x, y, 1.55), 0.55, 2.5, stone)
        _cone("TowerRoof", (x, y, 3.15), 0.68, 0.8,
              _material("Forge RoofTeal", (0.18, 0.52, 0.55), 0.2, 0.5))
    _sphere("Dome", (0, 0.9, 4.05), 0.95,
            _material("Forge DomeTeal", (0.20, 0.58, 0.60), 0.25, 0.4),
            scale=(1, 1, 0.75))
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.85),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (8.0, -9.0, 5.5), (64, 0, 42))
    _world((0.48, 0.69, 0.95), 0.9)


def _tpl_petra():
    rose = _material("Forge PetraRose", (0.82, 0.58, 0.44), 0.0, 0.9)
    dark = _material("Forge PetraDark", (0.62, 0.42, 0.32), 0.0, 0.92)
    _cube("Cliff", (0, 1.4, 2.4), (3.6, 1.4, 2.4), dark, bevel=0.12)
    _cube("Facade", (0, 0.1, 2.1), (2.5, 0.3, 2.1), rose, bevel=0.05)
    for x in (-1.9, -0.95, 0.95, 1.9):
        _cylinder("Column", (x, -0.35, 1.5), 0.20, 2.6, rose)
    _cube("Pediment", (0, -0.3, 3.05), (2.45, 0.28, 0.28), dark)
    _cylinder("Tholos", (0, -0.3, 3.75), 0.55, 0.9, rose)
    _cone("TholosRoof", (0, -0.3, 4.5), 0.68, 0.7, dark)
    _cube("Door", (0, -0.28, 1.0), (0.45, 0.12, 1.0),
          _material("Forge PetraDoor", (0.12, 0.09, 0.08), 0.0, 0.9))
    _cube("Sand", (0, -1.4, -0.06), (5.5, 2.8, 0.06),
          _material("Forge PetraSand", (0.88, 0.72, 0.50), 0.0, 1.0))
    _light("Sun", 'SUN', (5, -5, 9), 3.8, color=(1, 0.90, 0.72),
           rotation=(0.9, 0.25, 0.6))
    _camera("ForgeCam", (6.0, -9.0, 5.0), (66, 0, 34))
    _world((0.54, 0.70, 0.94), 0.9)


def _tpl_burj_khalifa():
    glass = _material("Forge BurjGlass", (0.45, 0.68, 0.88), 0.6, 0.18)
    steel = _material("Forge BurjSteel", (0.72, 0.76, 0.82), 0.9, 0.3)
    _cylinder("Ground", (0, 0, -0.06), 5.2, 0.12,
              _material("Forge Plaza", (0.30, 0.34, 0.40), 0.0, 0.9))
    _cylinder("Lake", (2.8, -2.2, 0.02), 1.7, 0.06,
              _material("Forge Lake", (0.20, 0.58, 0.82), 0.1, 0.15,
                        alpha=0.9))
    heights = (2.2, 4.2, 6.0, 7.6, 8.9, 9.9)
    radii = (1.25, 1.0, 0.78, 0.58, 0.40, 0.24)
    for i, (h, r) in enumerate(zip(heights, radii)):
        _cylinder("Tier", (0, 0, h / 2), r, h, glass if i % 2 else steel)
    _cone("Spire", (0, 0, 10.55), 0.16, 1.5, steel)
    for x, y in ((-3.2, 1.8), (3.4, 1.6), (-2.6, -2.8)):
        _cube("Tower", (x, y, 1.1), (0.55, 0.55, 1.1), glass, bevel=0.05)
    _light("Sun", 'SUN', (7, -5, 10), 3.9, color=(1, 0.96, 0.88),
           rotation=(0.85, 0.3, 0.7))
    _camera("ForgeCam", (9.5, -11.5, 7.5), (62, 0, 40))
    _world((0.46, 0.67, 0.94), 0.9)


def _tpl_home_cinema():
    wall = _material("Forge CinemaWall", (0.16, 0.16, 0.22), 0.0, 0.95)
    _cube("Floor", (0, 0, -0.05), (3.4, 3.0, 0.05),
          _material("Forge CinemaFloor", (0.24, 0.18, 0.14), 0.0, 0.9))
    _cube("BackWall", (0, 2.9, 1.6), (3.4, 0.06, 1.6), wall)
    _cube("SideWall", (-3.4, 0, 1.6), (0.06, 3.0, 1.6), wall)
    _cube("Screen", (0, 2.78, 1.75), (2.15, 0.05, 1.05),
          _material("Forge Screen", (0.55, 0.80, 1.0), 0.0, 0.4,
                    emission=(0.45, 0.72, 1.0), emission_strength=1.6))
    sofa = _material("Forge CinemaSofa", (0.55, 0.16, 0.22), 0.0, 0.95)
    for x in (-1.25, 0, 1.25):
        _cube("Seat", (x, -0.7, 0.42), (0.58, 0.55, 0.42), sofa, bevel=0.09)
        _cube("SeatBack", (x, -1.22, 0.85), (0.58, 0.16, 0.55), sofa,
              bevel=0.09)
    for x in (-2.75, 2.75):
        _cube("Speaker", (x, 2.45, 0.85), (0.28, 0.28, 0.85),
              _material("Forge Speaker", (0.08, 0.08, 0.10), 0.2, 0.7),
              bevel=0.04)
    _light("ScreenGlow", 'AREA', (0, 2.2, 2.4), 520,
           color=(0.55, 0.75, 1.0), size=4)
    _camera("ForgeCam", (4.6, -5.6, 3.4), (64, 0, 40))
    _world((0.08, 0.08, 0.14), 0.65)


def _tpl_flower_shop():
    wall = _material("Forge FlowerWall", (0.94, 0.90, 0.84), 0.0, 0.92)
    _cube("Floor", (0, 0, -0.05), (3.4, 3.0, 0.05),
          _material("Forge FlowerFloor", (0.72, 0.62, 0.48), 0.0, 0.85))
    _cube("BackWall", (0, 2.9, 1.6), (3.4, 0.06, 1.6), wall)
    _cube("SideWall", (-3.4, 0, 1.6), (0.06, 3.0, 1.6), wall)
    _cube("Counter", (0, -1.15, 0.55), (2.2, 0.5, 0.55),
          _material("Forge CounterWood", (0.58, 0.42, 0.28), 0.0, 0.75),
          bevel=0.04)
    colors = ((0.92, 0.35, 0.45), (0.97, 0.78, 0.35), (0.72, 0.52, 0.92),
              (0.96, 0.62, 0.72), (0.95, 0.50, 0.30), (0.88, 0.88, 0.95))
    for i, color in enumerate(colors):
        x = -2.4 + i * 0.96
        _cylinder("Vase", (x, 1.35, 0.45), 0.26, 0.9,
                  _material("Forge Vase", (0.55, 0.72, 0.78), 0.2, 0.35))
        _sphere("Bouquet", (x, 1.35, 1.35), 0.42,
                _material("Forge Flower%d" % i, color, 0.0, 0.85),
                scale=(1, 1, 0.85))
        _sphere("Leaves", (x, 1.35, 1.02), 0.34,
                _material("Forge Leaves", (0.30, 0.62, 0.34), 0.0, 0.9),
                scale=(1.1, 1.1, 0.55))
    _light("Key", 'AREA', (3.5, -3.5, 5), 780, color=(1, 0.95, 0.90),
           size=4)
    _camera("ForgeCam", (4.8, -5.8, 3.6), (64, 0, 40))
    _world((0.62, 0.72, 0.86), 0.62)


def _tpl_football():
    _cube("Pitch", (0, 0, -0.05), (5.2, 3.4, 0.05),
          _material("Forge Pitch", (0.24, 0.62, 0.30), 0.0, 0.95))
    line = _material("Forge Line", (0.96, 0.96, 0.94), 0.0, 0.8)
    _cube("CenterLine", (0, 0, 0.02), (0.05, 3.3, 0.02), line)
    _cylinder("CenterCircle", (0, 0, 0.02), 0.85, 0.03, line)
    for side in (-1, 1):
        _cube("GoalBox", (side * 4.55, 0, 0.02), (0.05, 1.5, 0.02), line)
        for y in (-1.0, 1.0):
            _cylinder("Post", (side * 5.0, y, 0.55), 0.05, 1.1, line)
        _cylinder("Crossbar", (side * 5.0, 0, 1.1), 0.05, 2.05, line,
                  rotation=(1.5708, 0, 0))
    _sphere("Ball", (0.7, -0.5, 0.34), 0.34,
            _material("Forge Ball", (0.96, 0.96, 0.95), 0.0, 0.55))
    for x, y in ((-5.8, 0), (5.8, 0), (0, 4.2), (0, -4.2)):
        _cube("Stand", (x, y, 0.9), (0.7 if x else 5.4, 3.6 if x else 0.7,
              0.9), _material("Forge Stand", (0.30, 0.42, 0.72), 0.0, 0.85),
              bevel=0.08)
    _light("Sun", 'SUN', (7, -5, 10), 3.9, color=(1, 0.97, 0.90),
           rotation=(0.85, 0.3, 0.7))
    _camera("ForgeCam", (9.0, -10.5, 7.5), (58, 0, 42))
    _world((0.46, 0.68, 0.95), 0.9)


def _tpl_chess():
    light_sq = _material("Forge ChessLight", (0.94, 0.88, 0.74), 0.0, 0.7)
    dark_sq = _material("Forge ChessDark", (0.28, 0.20, 0.16), 0.0, 0.7)
    _cube("Table", (0, 0, -0.12), (3.1, 3.1, 0.12),
          _material("Forge ChessTable", (0.36, 0.24, 0.16), 0.0, 0.8))
    for ix in range(8):
        for iy in range(8):
            _cube("Square", (-2.45 + ix * 0.7, -2.45 + iy * 0.7, 0.03),
                  (0.34, 0.34, 0.03),
                  light_sq if (ix + iy) % 2 else dark_sq)
    cream = _material("Forge ChessCream", (0.96, 0.92, 0.84), 0.1, 0.45)
    black = _material("Forge ChessBlack", (0.10, 0.10, 0.12), 0.2, 0.45)
    for i in range(8):
        x = -2.45 + i * 0.7
        _cylinder("PawnW", (x, -1.75, 0.28), 0.17, 0.5, cream)
        _sphere("PawnWHead", (x, -1.75, 0.62), 0.17, cream)
        _cylinder("PawnB", (x, 1.75, 0.28), 0.17, black)
        _sphere("PawnBHead", (x, 1.75, 0.62), 0.17, black)
    for x, mat, y in ((-0.35, cream, -2.45), (0.35, black, 2.45)):
        _cylinder("King", (x, y, 0.5), 0.22, 0.95, mat)
        _sphere("KingTop", (x, y, 1.12), 0.20, mat)
    _light("Key", 'AREA', (4, -4, 6), 760, color=(1, 0.95, 0.87), size=4)
    _camera("ForgeCam", (5.5, -6.5, 5.5), (55, 0, 42))
    _world((0.08, 0.08, 0.11), 0.7)


def _tpl_drone():
    body = _material("Forge DroneBody", (0.16, 0.17, 0.20), 0.5, 0.4)
    accent = _material("Forge DroneAccent", (0.96, 0.56, 0.24), 0.3, 0.45)
    _cylinder("Podium", (0, 0, 0.18), 2.3, 0.36,
              _material("Forge DronePodium", (0.10, 0.11, 0.14), 0.3, 0.6))
    _cube("DroneBody", (0, 0, 2.15), (0.85, 0.62, 0.24), body, bevel=0.12)
    _sphere("CameraBall", (0, -0.72, 1.98), 0.30, accent)
    _cylinder("Lens", (0, -0.98, 1.98), 0.16, 0.16,
              _material("Forge Lens", (0.08, 0.20, 0.38), 0.6, 0.12),
              rotation=(1.5708, 0, 0))
    for x, y in ((-1.35, -1.05), (1.35, -1.05), (-1.35, 1.05),
                 (1.35, 1.05)):
        _cube("Arm", (x * 0.55, y * 0.55, 2.22), (0.62, 0.12, 0.08), body,
              bevel=0.03)
        _cylinder("Motor", (x, y, 2.30), 0.17, 0.20, accent)
        _cube("Propeller", (x, y, 2.46), (0.62, 0.07, 0.02),
              _material("Forge Prop", (0.75, 0.78, 0.82), 0.6, 0.35))
    _light("Key", 'AREA', (4, -4, 6), 740, color=(1, 0.96, 0.90), size=4)
    _camera("ForgeCam", (5.2, -6.4, 4.4), (62, 0, 40))
    _world((0.10, 0.13, 0.20), 0.72)


def _tpl_camel():
    fur = _material("Forge CamelFur", (0.78, 0.60, 0.40), 0.0, 0.95)
    dark = _material("Forge CamelDark", (0.52, 0.38, 0.24), 0.0, 0.95)
    _cube("Sand", (0, 0, -0.06), (5.5, 3.6, 0.06),
          _material("Forge CamelSand", (0.90, 0.76, 0.50), 0.0, 1.0))
    _sphere("Body", (0, 0, 2.05), 1.0, fur, scale=(1.65, 0.78, 0.82))
    _sphere("Hump", (-0.15, 0, 2.95), 0.62, fur, scale=(1.0, 0.72, 0.9))
    _cylinder("Neck", (1.72, 0, 2.75), 0.30, 1.7, fur,
              rotation=(0, -0.55, 0))
    _sphere("Head", (2.42, 0, 3.62), 0.42, fur, scale=(1.25, 0.72, 0.8))
    for x, y in ((-1.05, -0.42), (-1.05, 0.42), (1.05, -0.42),
                 (1.05, 0.42)):
        _cylinder("Leg", (x, y, 0.95), 0.17, 1.9, fur)
        _sphere("Foot", (x, y, 0.10), 0.24, dark, scale=(1.15, 0.9, 0.45))
    _cube("Saddle", (-0.15, 0, 3.42), (0.62, 0.62, 0.14),
          _material("Forge Saddle", (0.72, 0.22, 0.28), 0.0, 0.9),
          bevel=0.05)
    _light("Sun", 'SUN', (7, -5, 10), 4.0, color=(1, 0.93, 0.78),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.0, -8.5, 5.2), (66, 0, 40))
    _world((0.52, 0.70, 0.95), 0.9)


def _tpl_lavender():
    _cube("Ground", (0, 0.8, -0.06), (6.5, 4.6, 0.06),
          _material("Forge LavGround", (0.42, 0.58, 0.34), 0.0, 0.95))
    purple = _material("Forge Lavender", (0.58, 0.44, 0.88), 0.0, 0.9)
    deep = _material("Forge LavenderDeep", (0.46, 0.34, 0.78), 0.0, 0.9)
    for row in range(6):
        y = -2.6 + row * 1.05
        _cube("Row", (0, y, 0.28), (5.6, 0.34, 0.28),
              purple if row % 2 else deep, bevel=0.14)
        for i in range(9):
            _sphere("Bloom", (-4.8 + i * 1.2, y, 0.68), 0.30,
                    purple if (i + row) % 2 else deep,
                    scale=(1, 0.8, 0.75))
    _sphere("SunBall", (4.6, 3.8, 3.6), 0.55,
            _material("Forge LavSun", (1.0, 0.84, 0.48), 0.0, 0.5,
                      emission=(1.0, 0.78, 0.40), emission_strength=1.8))
    _light("Sun", 'SUN', (7, -4, 9), 3.8, color=(1, 0.92, 0.78),
           rotation=(0.95, 0.3, 0.75))
    _camera("ForgeCam", (8.0, -10.0, 6.5), (60, 0, 40))
    _world((0.56, 0.66, 0.94), 0.9)


def _tpl_glacier():
    ice = _material("Forge Ice", (0.78, 0.90, 0.98), 0.05, 0.28, alpha=0.92)
    deep = _material("Forge IceDeep", (0.42, 0.70, 0.92), 0.05, 0.35,
                     alpha=0.9)
    _cube("Sea", (0, -2.4, -0.08), (7.5, 3.2, 0.08),
          _material("Forge GlacierSea", (0.14, 0.44, 0.68), 0.1, 0.2,
                    alpha=0.92))
    _cube("IceShelf", (0, 1.4, 0.55), (5.6, 2.6, 0.55), ice, bevel=0.18)
    for x, h, r in ((-3.4, 3.2, 1.25), (-1.2, 4.3, 1.5), (1.3, 3.7, 1.35),
                    (3.6, 2.8, 1.1)):
        _cone("Peak", (x, 2.0, h / 2 + 0.6), r, h, ice, vertices=7)
        _cone("PeakShadow", (x + 0.55, 1.55, h / 3 + 0.5), r * 0.62,
              h * 0.66, deep, vertices=7)
    for x, y in ((-2.6, -1.8), (0.4, -2.5), (3.0, -1.6)):
        _sphere("Iceberg", (x, y, 0.28), 0.72, ice, scale=(1.25, 0.9, 0.55))
    _light("Key", 'AREA', (5, -5, 8), 720, color=(0.85, 0.93, 1.0), size=5)
    _camera("ForgeCam", (8.5, -10.5, 6.5), (62, 0, 40))
    _world((0.16, 0.32, 0.56), 0.85)


# ------------------------------------------------------------ v22 templates
def _tpl_hatshepsut():
    stone = _material("Forge HatStone", (0.84, 0.72, 0.54), 0.0, 0.95)
    stone2 = _material("Forge HatStone2", (0.74, 0.60, 0.42), 0.0, 0.95)
    _cube("Cliff", (0, 2.3, 2.3), (5.2, 1.2, 2.3), stone2, bevel=0.12)
    for level, (w, y, z) in enumerate(((4.4, 0.2, 0.55), (3.7, 1.0, 1.55),
                                       (3.0, 1.8, 2.55))):
        _cube("Terrace", (0, y, z), (w, 0.85, 0.22), stone, bevel=0.04)
        for i in range(7 - level):
            x = -w + 0.5 + i * (2 * w - 1.0) / max(1, 6 - level)
            _cylinder("Colonnade", (x, y - 0.65, z + 0.55), 0.11, 1.1, stone)
    _cube("Shrine", (0, 2.3, 3.55), (1.1, 0.6, 0.75), stone, bevel=0.05)
    _cube("Sand", (0, -1.8, -0.06), (6.5, 2.2, 0.06),
          _material("Forge HatSand", (0.90, 0.78, 0.52), 0.0, 1.0))
    _light("Sun", 'SUN', (6, -4, 9), 4.0, color=(1, 0.93, 0.78),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.5, -9.5, 5.5), (64, 0, 38))
    _world((0.52, 0.70, 0.95), 0.9)


def _tpl_karnak():
    stone = _material("Forge KarnakStone", (0.82, 0.69, 0.49), 0.0, 0.95)
    gold = _material("Forge KarnakGold", (0.83, 0.62, 0.25), 1.0, 0.28)
    for sx in (-1.9, 1.9):
        _cube("Pylon", (sx, 1.4, 1.7), (1.55, 0.6, 1.7), stone, bevel=0.08)
    _cube("Gate", (0, 1.4, 1.25), (0.65, 0.55, 1.25), stone, bevel=0.05)
    for i in range(5):
        for sx in (-1.15, 1.15):
            y = -3.4 + i * 0.95
            _cube("Sphinx", (sx, y, 0.38), (0.32, 0.55, 0.38), stone,
                  bevel=0.10)
            _sphere("SphinxHead", (sx, y - 0.55, 0.82), 0.26, mat=stone)
    for sx in (-3.7, 3.7):
        _cube("Obelisk", (sx, 0.4, 1.9), (0.28, 0.28, 1.9), stone)
        _cone("ObeliskTip", (sx, 0.4, 4.05), 0.34, 0.55, gold, vertices=4)
    _cube("Sand", (0, -1.2, -0.06), (6.5, 3.4, 0.06),
          _material("Forge KarnakSand", (0.88, 0.76, 0.54), 0.0, 1.0))
    _light("Sun", 'SUN', (6, -4, 9), 4.0, color=(1, 0.94, 0.80),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.5, -9.5, 5.5), (64, 0, 38))
    _world((0.52, 0.70, 0.95), 0.9)


def _tpl_eiffel():
    iron = _material("Forge EiffelIron", (0.34, 0.28, 0.24), 0.55, 0.55)
    gold = _material("Forge EiffelGold", (0.83, 0.62, 0.25), 1.0, 0.28,
                     emission=(0.83, 0.62, 0.25), emission_strength=0.4)
    _cylinder("Ground", (0, 0, -0.08), 5.2, 0.16,
              _material("Forge FairGrass", (0.38, 0.56, 0.36), 0.0, 1.0))
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        _cylinder("Leg", (sx * 1.55, sy * 1.55, 1.7), 0.16, 3.8, iron,
                  rotation=(sy * 0.30, -sx * 0.30, 0))
        _cylinder("LegTop", (sx * 0.62, sy * 0.62, 4.6), 0.11, 2.6, iron,
                  rotation=(sy * 0.22, -sx * 0.22, 0))
    _cube("Deck1", (0, 0, 2.55), (1.55, 1.55, 0.16), iron, bevel=0.04)
    _cube("Deck2", (0, 0, 4.55), (0.95, 0.95, 0.14), iron, bevel=0.04)
    _cylinder("Spire", (0, 0, 6.15), 0.16, 2.2, iron)
    _sphere("Beacon", (0, 0, 7.45), 0.24, mat=gold)
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.90, 0.74),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.0, -9.5, 5.8), (62, 0, 36))
    _world((0.55, 0.68, 0.92), 0.88)


def _tpl_pharmacy():
    wall = _material("Forge PharmWall", (0.90, 0.93, 0.92), 0.0, 0.9)
    green = _material("Forge PharmGreen", (0.16, 0.68, 0.42), 0.0, 0.5,
                      emission=(0.14, 0.75, 0.42), emission_strength=0.8)
    _cube("Floor", (0, 0, -0.05), (3.4, 3.0, 0.05),
          _material("Forge PharmFloor", (0.62, 0.66, 0.68), 0.0, 0.8))
    _cube("BackWall", (0, 2.9, 1.6), (3.4, 0.08, 1.6), wall)
    _cube("SideWall", (-3.4, 0, 1.6), (0.08, 3.0, 1.6), wall)
    for level in range(3):
        _cube("Shelf", (-1.3, 2.65, 0.75 + level * 0.72), (1.7, 0.22, 0.05),
              _material("Forge ShelfWood", (0.48, 0.33, 0.20), 0.0, 0.7))
        for i in range(6):
            _cube("Medicine", (-2.75 + i * 0.58, 2.62, 1.0 + level * 0.72),
                  (0.20, 0.16, 0.26),
                  _material("Forge Med%d" % ((i + level) % 4),
                            [(0.86, 0.36, 0.32), (0.30, 0.55, 0.85),
                             (0.40, 0.75, 0.45), (0.95, 0.75, 0.30)][
                                (i + level) % 4], 0.0, 0.55), bevel=0.03)
    _cube("Counter", (0.4, -0.8, 0.55), (2.2, 0.5, 0.55), green, bevel=0.05)
    _cube("CrossV", (2.3, 2.78, 2.35), (0.18, 0.07, 0.55), green)
    _cube("CrossH", (2.3, 2.78, 2.35), (0.55, 0.07, 0.18), green)
    _light("Key", 'AREA', (3, -3, 4.5), 750, color=(0.96, 1.0, 0.97), size=3)
    _camera("ForgeCam", (4.8, -6.2, 3.6), (64, 0, 38))
    _world((0.62, 0.76, 0.82), 0.62)


def _tpl_photo_studio():
    dark = _material("Forge StudioDark", (0.16, 0.16, 0.19), 0.0, 0.85)
    glow = _material("Forge SoftGlow", (1.0, 0.97, 0.92), 0.0, 0.5,
                     emission=(1.0, 0.95, 0.88), emission_strength=1.6)
    _cube("Floor", (0, 0, -0.05), (3.6, 3.2, 0.05), dark)
    _cube("Backdrop", (0.2, 2.5, 1.65), (2.3, 0.08, 1.65),
          _material("Forge Backdrop", (0.92, 0.90, 0.86), 0.0, 0.85))
    _cylinder("Stool", (0.2, 1.4, 0.55), 0.42, 1.1, dark)
    for sx in (-2.3, 2.7):
        _cylinder("Stand", (sx, -1.3, 0.95), 0.05, 1.9, dark)
        _cube("Softbox", (sx, -1.15, 2.1), (0.48, 0.28, 0.48), dark,
              bevel=0.05)
        _cube("SoftboxGlow", (sx, -0.85, 2.1), (0.42, 0.04, 0.42), glow)
    _cube("Camera", (0.2, -2.5, 1.4), (0.48, 0.32, 0.34), dark, bevel=0.06)
    _cylinder("Lens", (0.2, -2.05, 1.4), 0.26, 0.42,
              _material("Forge Lens", (0.16, 0.22, 0.34), 0.4, 0.15),
              rotation=(1.5708, 0, 0))
    _light("Key", 'AREA', (3.5, -3, 4.5), 700, size=3)
    _camera("ForgeCam", (4.8, -6.4, 3.8), (64, 0, 37))
    _world((0.10, 0.10, 0.14), 0.7)


def _tpl_ferris_wheel():
    steel = _material("Forge WheelSteel", (0.82, 0.83, 0.86), 0.75, 0.32)
    cols = [(0.90, 0.38, 0.34), (0.32, 0.58, 0.90), (0.45, 0.82, 0.48),
            (0.96, 0.78, 0.30), (0.68, 0.48, 0.92), (0.94, 0.62, 0.72)]
    _cylinder("Ground", (0, 0, -0.08), 5.6, 0.16,
              _material("Forge FairGround", (0.40, 0.56, 0.38), 0.0, 1.0))
    import math
    for i in range(12):
        a = i * math.pi / 6
        x, z = 3.4 * math.cos(a), 4.4 + 3.4 * math.sin(a)
        _cube("Cabin", (x, 0.4, z - 0.45), (0.42, 0.42, 0.48),
              _material("Forge Cabin%d" % (i % 6), cols[i % 6], 0.0, 0.5),
              bevel=0.12)
        _cylinder("Spoke", (x / 2, 0.4, (4.4 + z) / 2), 0.04, 3.4, steel,
                  rotation=(0, math.pi / 2 - a, 0))
    for sx in (-2.1, 2.1):
        _cylinder("Leg", (sx / 2, 0.4, 2.2), 0.13, 5.0, steel,
                  rotation=(0, 0.45 if sx < 0 else -0.45, 0))
    _sphere("Hub", (0, 0.4, 4.4), 0.38,
            mat=_material("Forge HubGold", (0.83, 0.62, 0.25), 1.0, 0.28))
    _light("Key", 'AREA', (5, -5, 8), 800, color=(1, 0.90, 0.78), size=4)
    _camera("ForgeCam", (7.5, -10.5, 6.0), (62, 0, 36))
    _world((0.16, 0.20, 0.42), 0.82)


def _tpl_tennis_court():
    _cylinder("Ground", (0, 0, -0.08), 7.0, 0.16,
              _material("Forge TennisGrass", (0.34, 0.54, 0.34), 0.0, 1.0))
    _cube("Court", (0, 0, 0.05), (5.8, 3.1, 0.07),
          _material("Forge CourtBlue", (0.22, 0.46, 0.78), 0.0, 0.85))
    line = _material("Forge CourtLine", (0.95, 0.94, 0.90), 0.0, 0.7)
    for y in (-2.55, 2.55):
        _cube("Line", (0, y, 0.14), (5.2, 0.07, 0.02), line)
    for x in (-5.2, 5.2):
        _cube("LineBase", (x, 0, 0.14), (0.07, 2.55, 0.02), line)
    _cube("Net", (0, 0, 0.58), (0.04, 3.1, 0.52),
          _material("Forge Net", (0.12, 0.12, 0.14), 0.0, 0.7, alpha=0.85))
    _cube("NetTop", (0, 0, 1.12), (0.06, 3.1, 0.05), line)
    _sphere("TennisBall", (2.2, -1.2, 1.15), 0.30,
            mat=_material("Forge BallYellow", (0.82, 0.92, 0.30), 0.0, 0.8))
    _light("Sun", 'SUN', (7, -5, 10), 4.0, color=(1, 0.97, 0.90),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (8.0, -10.0, 7.0), (58, 0, 39))
    _world((0.46, 0.68, 0.95), 0.92)


def _tpl_giraffe():
    hide = _material("Forge GiraffeHide", (0.92, 0.74, 0.42), 0.0, 0.85)
    spot = _material("Forge GiraffeSpot", (0.62, 0.40, 0.22), 0.0, 0.9)
    _cylinder("Ground", (0, 0, -0.08), 5.2, 0.16,
              _material("Forge Savanna", (0.78, 0.70, 0.44), 0.0, 1.0))
    _sphere("Body", (0, 0, 2.55), 1.15, scale=(1.55, 0.82, 0.88), mat=hide)
    for sx, sy in ((-1.05, -0.45), (1.05, -0.45), (-1.05, 0.45),
                   (1.05, 0.45)):
        _cylinder("Leg", (sx, sy, 1.15), 0.20, 2.3, hide)
    _cylinder("Neck", (1.85, 0, 4.15), 0.36, 2.9, hide,
              rotation=(0, -0.42, 0))
    _sphere("Head", (2.65, 0, 5.55), 0.55, scale=(1.25, 0.78, 0.9), mat=hide)
    for sy in (-0.25, 0.25):
        _cylinder("Ossicone", (2.45, sy, 6.25), 0.08, 0.55, hide)
        _sphere("OssiconeTip", (2.45, sy, 6.58), 0.13, mat=spot)
    _light("Sun", 'SUN', (6, -4, 10), 4.0, color=(1, 0.94, 0.80),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.0, -9.5, 6.2), (62, 0, 36))
    _world((0.52, 0.70, 0.95), 0.92)


def _tpl_panda():
    white = _material("Forge PandaWhite", (0.95, 0.94, 0.92), 0.0, 0.9)
    black = _material("Forge PandaBlack", (0.12, 0.12, 0.14), 0.0, 0.9)
    _cylinder("Ground", (0, 0, -0.08), 4.6, 0.16,
              _material("Forge BambooGround", (0.45, 0.66, 0.42), 0.0, 1.0))
    _sphere("Body", (0, 0, 1.35), 1.15, scale=(1.15, 0.92, 1.05), mat=white)
    _sphere("Head", (0, -0.45, 2.75), 0.88, mat=white)
    for sx in (-0.68, 0.68):
        _sphere("Ear", (sx, -0.30, 3.45), 0.32, mat=black)
        _sphere("EyePatch", (sx * 0.48, -1.18, 2.88), 0.24,
                scale=(1.0, 0.4, 1.35), mat=black)
        _cylinder("Arm", (sx * 1.45, -0.35, 1.55), 0.30, 1.5, black,
                  rotation=(0.35, sx * 0.30, 0))
        _sphere("Foot", (sx * 0.85, -0.95, 0.34), 0.42,
                scale=(1.0, 1.25, 0.7), mat=black)
    _cylinder("Bamboo", (1.75, -1.0, 1.55), 0.09, 3.1,
              _material("Forge Bamboo", (0.42, 0.72, 0.38), 0.0, 0.8),
              rotation=(0.06, -0.06, 0))
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(0.96, 1.0, 0.90),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (5.2, -7.5, 4.2), (66, 0, 35))
    _world((0.50, 0.69, 0.92), 0.9)


def _tpl_flamingo():
    pink = _material("Forge FlamingoPink", (0.96, 0.58, 0.66), 0.0, 0.85)
    deep = _material("Forge FlamingoDeep", (0.92, 0.40, 0.52), 0.0, 0.85)
    _cylinder("Lagoon", (0, 0, -0.05), 4.8, 0.14,
              _material("Forge Lagoon", (0.35, 0.72, 0.85), 0.0, 0.15,
                        alpha=0.92))
    for x, y, s in ((0, 0, 1.0), (-2.3, 1.2, 0.78), (2.4, 1.4, 0.85)):
        _sphere("Body", (x, y, 2.05 * s), 0.85 * s,
                scale=(1.25, 0.8, 0.85), mat=pink)
        _cylinder("Neck", (x + 0.95 * s, y, 2.95 * s), 0.15 * s, 1.5 * s,
                  pink, rotation=(0, -0.35, 0))
        _sphere("Head", (x + 1.35 * s, y, 3.65 * s), 0.34 * s, mat=pink)
        _cone("Beak", (x + 1.80 * s, y, 3.45 * s), 0.15 * s, 0.55 * s,
              _material("Forge Beak", (0.16, 0.14, 0.15), 0.0, 0.6),
              rotation=(0, 1.15, 0))
        _cylinder("Leg", (x, y, 0.85 * s), 0.06 * s, 1.7 * s, deep)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.94, 0.82),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (6.2, -8.5, 5.0), (64, 0, 36))
    _world((0.54, 0.72, 0.94), 0.92)


def _tpl_cherry_blossom():
    trunk = _material("Forge CherryTrunk", (0.36, 0.26, 0.20), 0.0, 0.95)
    blossom = _material("Forge Blossom", (0.97, 0.72, 0.80), 0.0, 0.95)
    blossom2 = _material("Forge Blossom2", (0.99, 0.84, 0.88), 0.0, 0.95)
    _cylinder("Ground", (0, 0, -0.08), 6.2, 0.16,
              _material("Forge CherryGrass", (0.52, 0.68, 0.44), 0.0, 1.0))
    _cylinder("Pond", (0, -3.2, 0.02), 3.4, 0.10,
              _material("Forge CherryPond", (0.42, 0.68, 0.88), 0.0, 0.15,
                        alpha=0.92))
    for i, (x, y, s) in enumerate(((-3.8, 1.6, 1.15), (0, 2.6, 1.35),
                                   (3.8, 1.6, 1.15))):
        _cylinder("Trunk", (x, y, 1.25 * s), 0.24 * s, 2.5 * s, trunk,
                  rotation=(0, -0.12, 0))
        for dx, dz, r in ((0, 3.1, 1.45), (-0.95, 2.7, 1.0), (0.95, 2.8, 1.05)):
            _sphere("Canopy", (x + dx * s, y, dz * s), r * s,
                    scale=(1, 0.85, 0.72),
                    mat=blossom if i % 2 else blossom2)
    _cube("Bridge", (0, -3.2, 0.42), (2.6, 0.55, 0.12),
          _material("Forge BridgeRed", (0.78, 0.30, 0.28), 0.0, 0.6),
          bevel=0.04)
    _light("Sun", 'SUN', (6, -4, 9), 3.8, color=(1, 0.92, 0.86),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (7.5, -10.0, 6.0), (62, 0, 37))
    _world((0.58, 0.72, 0.94), 0.9)


def _tpl_ambulance():
    white = _material("Forge AmbWhite", (0.95, 0.95, 0.94), 0.0, 0.38)
    red = _material("Forge AmbRed", (0.88, 0.24, 0.26), 0.0, 0.45)
    _cube("Road", (0, 0, -0.04), (6.5, 2.1, 0.05),
          _material("Forge Asphalt", (0.16, 0.16, 0.18), 0.0, 0.95))
    _cube("BoxBody", (-1.0, 0, 1.75), (2.1, 1.08, 1.32), white, bevel=0.08)
    _cube("Cab", (2.05, 0, 1.30), (1.15, 1.02, 0.88), white, bevel=0.12)
    _cube("Windshield", (2.95, 0, 1.70), (0.28, 0.88, 0.45),
          _material("Forge AmbGlass", (0.35, 0.55, 0.75), 0.0, 0.12,
                    alpha=0.9), bevel=0.06)
    _cube("Stripe", (-1.0, -1.10, 1.30), (2.12, 0.04, 0.26), red)
    _cube("CrossV", (-1.0, -1.12, 2.35), (0.20, 0.04, 0.58), red)
    _cube("CrossH", (-1.0, -1.12, 2.35), (0.58, 0.04, 0.20), red)
    for x in (-2.15, 2.15):
        for sy in (-1.02, 1.02):
            _cylinder("Wheel", (x, sy, 0.55), 0.55, 0.30,
                      _material("Forge Tyre", (0.09, 0.09, 0.10), 0.0, 0.85),
                      rotation=(1.5708, 0, 0))
    for i, (x, c) in enumerate(((1.55, (0.92, 0.25, 0.28)),
                                (2.05, (0.30, 0.55, 0.98)),
                                (2.55, (0.92, 0.25, 0.28)))):
        _cube("Siren", (x, 0, 2.32), (0.22, 0.40, 0.16),
              _material("Forge Siren%d" % i, c, 0.0, 0.4, emission=c,
                        emission_strength=1.6), bevel=0.06)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.96, 0.90),
           rotation=(0.9, 0.3, 0.7))
    _camera("ForgeCam", (6.5, -8.5, 4.8), (66, 0, 37))
    _world((0.48, 0.68, 0.94), 0.92)



# v23 templates: parametric builders (landmarks, rooms, animals, nature)
_V23_TPL = {
    "LUXOR_TEMPLE": ((0.88, 0.76, 0.54), (0.96, 0.72, 0.30), "columns"),
    "SPHINX": ((0.90, 0.78, 0.56), (0.62, 0.48, 0.30), "sphinx"),
    "COLOSSEUM": ((0.86, 0.74, 0.58), (0.55, 0.42, 0.30), "arena"),
    "BIG_BEN": ((0.82, 0.72, 0.54), (0.22, 0.34, 0.42), "tower"),
    "SYDNEY_OPERA": ((0.94, 0.94, 0.92), (0.30, 0.55, 0.78), "sails"),
    "RESTAURANT": ((0.62, 0.42, 0.28), (0.96, 0.78, 0.42), "tables"),
    "HOTEL_LOBBY": ((0.88, 0.84, 0.76), (0.83, 0.62, 0.25), "lobby"),
    "BASKETBALL": ((0.82, 0.52, 0.30), (0.96, 0.55, 0.20), "court"),
    "KANGAROO": ((0.76, 0.56, 0.38), (0.96, 0.88, 0.74), "roo"),
    "DOLPHIN": ((0.42, 0.62, 0.80), (0.92, 0.96, 0.98), "dolphin"),
    "AURORA_LAKE": ((0.16, 0.42, 0.62), (0.35, 0.95, 0.62), "aurora"),
    "REDWOOD": ((0.42, 0.28, 0.18), (0.20, 0.55, 0.28), "forest"),
}


def _tpl_v23(kind):
    main_c, accent_c, shape = _V23_TPL[kind]
    main = _material("Forge V23 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V23 Accent " + kind, accent_c, 0.25, 0.42,
                       emission=accent_c if shape == "aurora" else None,
                       emission_strength=1.4)
    ground = _material("Forge V23 Ground " + kind, (0.30, 0.34, 0.30),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape == "columns":
        for x in (-3.6, -1.8, 0, 1.8, 3.6):
            _cylinder("Column", (x, 0.6, 1.9), 0.34, 3.8, main)
            _cube("Capital", (x, 0.6, 3.95), (0.5, 0.5, 0.18), accent)
        _cube("Lintel", (0, 0.6, 4.25), (4.4, 0.55, 0.28), main)
        _cone("Obelisk", (4.8, -1.6, 1.7), 0.42, 3.4, accent)
    elif shape == "sphinx":
        _sphere("Body", (0, 0.4, 1.0), 1.5, scale=(1.7, 0.85, 0.72),
                mat=main)
        _sphere("Head", (2.3, 0.4, 2.35), 0.72, mat=main)
        _cube("Headdress", (2.15, 0.4, 2.75), (0.55, 0.95, 0.55), accent,
              bevel=0.12)
        for sy in (-0.62, 0.62):
            _cube("Paw", (2.5, 0.4 + sy, 0.42), (1.15, 0.34, 0.42), main,
                  bevel=0.1)
        _cone("Pyramid", (-4.2, 2.4, 1.5), 2.0, 3.0, accent)
    elif shape == "arena":
        for level in range(3):
            _cylinder("Tier", (0, 0, 0.7 + level * 1.05),
                      3.6 - level * 0.35, 1.0, main)
        _cylinder("ArenaFloor", (0, 0, 0.18), 2.3, 0.16, accent)
        for i in range(8):
            import math as _m
            _cube("Arch", (3.35 * _m.cos(i * 0.785),
                           3.35 * _m.sin(i * 0.785), 1.5),
                  (0.28, 0.28, 1.5), accent)
    elif shape == "tower":
        _cube("Tower", (0, 0.6, 3.1), (0.95, 0.95, 3.1), main, bevel=0.06)
        _cylinder("Clock", (0, -0.42, 5.15), 0.62, 0.14, accent,
                  rotation=(1.5708, 0, 0))
        _cone("Spire", (0, 0.6, 7.0), 0.85, 1.7, accent)
        _cube("Parliament", (-2.8, 0.9, 1.15), (1.9, 0.8, 1.15), main)
        _cube("Parliament2", (2.8, 0.9, 1.15), (1.9, 0.8, 1.15), main)
        for x in (-3.6, -2.0, 2.0, 3.6):
            _cone("Pinnacle", (x, 0.9, 2.75), 0.32, 0.95, accent)
    elif shape == "sails":
        _cube("Podium", (0, 0.5, 0.45), (4.2, 2.2, 0.45), accent)
        for i, (x, h) in enumerate(((-2.4, 2.2), (-0.8, 3.3),
                                    (0.9, 2.7), (2.4, 1.8))):
            _cone("Sail", (x, 0.5, 0.9 + h / 2), 0.95, h, main)
        _cylinder("Harbour", (0, -3.2, 0.02), 4.6, 0.08, accent)
    elif shape in ("tables", "lobby"):
        _cube("Floor", (0, 0.8, 0.06), (5.2, 3.2, 0.08), main)
        _cube("BackWall", (0, 3.6, 2.1), (5.2, 0.18, 2.1), accent)
        for x in (-3.2, 0, 3.2):
            _cylinder("Table", (x, 0.4, 0.85), 0.85, 0.12, accent)
            _cylinder("TableLeg", (x, 0.4, 0.42), 0.10, 0.84, main)
            for sy in (-1.25, 1.25):
                _cube("Chair", (x, 0.4 + sy, 0.55), (0.42, 0.42, 0.55),
                      main, bevel=0.08)
            _sphere("Lamp", (x, 0.4, 3.15), 0.34, mat=accent)
    elif shape == "court":
        _cube("Court", (0, 0, 0.06), (5.6, 3.0, 0.08), main)
        _cylinder("CentreCircle", (0, 0, 0.16), 0.85, 0.04, accent)
        for sx in (-4.7, 4.7):
            _cylinder("Post", (sx, 0, 1.7), 0.09, 3.4, accent)
            _cube("Backboard", (sx, 0, 3.35), (0.08, 0.85, 0.55), accent)
            _cylinder("Hoop", (sx - (0.45 if sx > 0 else -0.45), 0, 3.05),
                      0.34, 0.05, main)
        _sphere("Ball", (1.4, -1.2, 0.42), 0.42, mat=accent)
    elif shape == "roo":
        _sphere("Body", (0, 0, 1.45), 0.95, scale=(0.85, 0.72, 1.25),
                mat=main)
        _sphere("Belly", (0.55, 0, 1.25), 0.62, scale=(0.62, 0.62, 1.05),
                mat=accent)
        _sphere("Head", (0.35, 0, 2.95), 0.52, mat=main)
        for sy in (-0.30, 0.30):
            _cone("Ear", (0.22, sy, 3.62), 0.17, 0.72, main)
            _sphere("Foot", (0.75, sy * 1.5, 0.18), 0.42,
                    scale=(1.55, 0.42, 0.35), mat=main)
            _cylinder("Arm", (0.72, sy * 1.7, 1.95), 0.11, 0.85, main,
                      rotation=(0, 0.5, 0))
        _cylinder("Tail", (-1.35, 0, 0.55), 0.20, 2.3, main,
                  rotation=(0, 1.15, 0))
    elif shape == "dolphin":
        _cylinder("Sea", (0, 0, -0.12), 5.4, 0.22, accent)
        _sphere("Body", (0, 0, 1.55), 1.15, scale=(1.85, 0.62, 0.68),
                mat=main)
        _sphere("Belly", (0.15, 0, 1.22), 0.95, scale=(1.65, 0.55, 0.5),
                mat=accent)
        _cone("Nose", (2.35, 0, 1.55), 0.30, 0.95, main,
              rotation=(0, -1.5708, 0))
        _cone("Dorsal", (-0.25, 0, 2.45), 0.42, 0.85, main)
        for sy in (-0.85, 0.85):
            _sphere("Flipper", (0.45, sy, 1.05), 0.55,
                    scale=(1.15, 0.55, 0.18), mat=main)
            _sphere("Fluke", (-2.25, sy * 0.55, 1.75), 0.55,
                    scale=(0.65, 0.85, 0.16), mat=main)
    elif shape == "aurora":
        _cylinder("Lake", (0, -0.6, 0.02), 5.2, 0.10, main)
        for i, (x, h) in enumerate(((-3.4, 2.6), (-1.2, 3.6),
                                    (1.2, 3.1), (3.4, 2.3))):
            _cone("Peak", (x, 2.7, h / 2), 1.55, h, accent)
            _cone("Snow", (x, 2.7, h - 0.35), 0.55, 0.8, main)
        for i in range(5):
            _cube("AuroraBand", (-3.2 + i * 1.6, 3.9, 4.6 + (i % 2) * 0.55),
                  (0.75, 0.08, 0.42), accent, bevel=0.18)
        for x in (-4.2, -2.6, 2.8, 4.3):
            _cone("Pine", (x, 0.9, 0.95), 0.55, 1.9, accent)
    else:  # forest
        for i, (x, y, h) in enumerate(((-3.8, 1.2, 5.6), (-1.6, 2.0, 6.8),
                                       (0.8, 1.4, 6.1), (3.2, 2.1, 5.2),
                                       (-2.8, -1.2, 4.4), (2.2, -1.4, 4.8))):
            _cylinder("Trunk", (x, y, h / 2), 0.42, h, main)
            _cone("Canopy", (x, y, h + 0.9), 1.15, 2.3, accent)
        _sphere("Bush", (0, -2.2, 0.5), 0.85, scale=(1.4, 0.8, 0.6),
                mat=accent)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (7.5, -9.5, 5.2), (64, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v23(kind):
    return lambda: _tpl_v23(kind)



# v24 templates: parametric builders (landmarks, games, animals, nature)
_V24_TPL = {
    "STATUE_LIBERTY": ((0.42, 0.72, 0.66), (0.82, 0.74, 0.58), "statue"),
    "GOLDEN_GATE": ((0.88, 0.38, 0.24), (0.35, 0.55, 0.75), "bridge"),
    "STONEHENGE": ((0.68, 0.66, 0.6), (0.48, 0.68, 0.42), "stones"),
    "PARTHENON": ((0.9, 0.86, 0.76), (0.62, 0.55, 0.42), "columns"),
    "SAINT_BASIL": ((0.88, 0.52, 0.42), (0.35, 0.65, 0.55), "domes"),
    "VOLLEYBALL": ((0.92, 0.82, 0.62), (0.3, 0.55, 0.85), "court"),
    "MINI_GOLF": ((0.38, 0.72, 0.42), (0.95, 0.85, 0.45), "golf"),
    "GORILLA": ((0.28, 0.28, 0.32), (0.72, 0.66, 0.6), "gorilla"),
    "CROCODILE": ((0.38, 0.62, 0.42), (0.82, 0.85, 0.66), "croc"),
    "JELLYFISH": ((0.85, 0.62, 0.92), (0.65, 0.85, 1.0), "jelly"),
    "CORAL_LAGOON": ((0.3, 0.72, 0.82), (0.98, 0.55, 0.48), "lagoon"),
    "AUTUMN_FOREST": ((0.85, 0.55, 0.28), (0.92, 0.72, 0.35), "forest"),
}


def _tpl_v24(kind):
    main_c, accent_c, shape = _V24_TPL[kind]
    main = _material("Forge V24 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V24 Accent " + kind, accent_c, 0.25, 0.42,
                       emission=accent_c if shape == "jelly" else None,
                       emission_strength=1.4)
    ground = _material("Forge V24 Ground " + kind, (0.32, 0.38, 0.34),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape == "statue":
        _cube("Pedestal", (0, 0.6, 1.0), (1.5, 1.5, 1.0), accent, bevel=0.06)
        _cylinder("Robe", (0, 0.6, 3.1), 0.72, 2.6, main)
        _sphere("Head", (0, 0.6, 4.85), 0.5, mat=main)
        for i in range(7):
            _cone("CrownSpike", (-0.55 + i * 0.18, 0.6, 5.5), 0.08, 0.65, main)
        _cylinder("ArmUp", (0.95, 0.6, 4.9), 0.16, 1.5, main,
                  rotation=(0, -0.6, 0))
        _sphere("Flame", (1.45, 0.6, 5.95), 0.3, mat=accent)
        _cube("Tablet", (-0.95, 0.35, 3.7), (0.4, 0.1, 0.55), accent)
    elif shape == "bridge":
        _cube("Water", (0, 0, 0.02), (7.5, 3.6, 0.06), accent)
        _cube("Deck", (0, 0, 1.7), (7.2, 0.95, 0.16), main)
        for x in (-2.4, 2.4):
            for sy in (-0.8, 0.8):
                _cube("Tower", (x, sy, 3.0), (0.3, 0.24, 3.0), main)
            _cube("TowerBar", (x, 0, 5.2), (0.3, 1.0, 0.24), main)
        for i in range(13):
            x = -3.6 + i * 0.6
            _cylinder("Cable", (x, -0.85, 2.9), 0.035, 2.3, main)
            _cylinder("Cable2", (x, 0.85, 2.9), 0.035, 2.3, main)
        for x in (-1.6, 0.6):
            _cube("Car", (x, -0.3, 2.05), (0.62, 0.3, 0.24), accent, bevel=0.06)
    elif shape == "stones":
        import math as _m
        for i in range(10):
            a = i * _m.pi / 5
            x, y = 3.1 * _m.cos(a), 3.1 * _m.sin(a) + 0.3
            _cube("Stone", (x, y, 1.15), (0.42, 0.3, 1.15), main, bevel=0.05)
            if i % 2 == 0:
                _cube("Lintel", (x, y, 2.5), (0.85, 0.34, 0.22), accent)
        _cylinder("Altar", (0, 0.3, 0.3), 0.95, 0.6, accent)
    elif shape == "columns":
        for x in (-3.6, -1.8, 0, 1.8, 3.6):
            _cylinder("Column", (x, -0.8, 1.9), 0.34, 3.8, main)
            _cylinder("ColumnB", (x, 1.6, 1.9), 0.34, 3.8, main)
        _cube("Roof", (0, 0.4, 4.05), (4.6, 1.7, 0.26), accent)
        _cone("Pediment", (0, -0.8, 4.75), 1.15, 1.05, main)
        _cube("Cella", (0, 0.45, 2.0), (3.2, 1.0, 1.85), accent)
        _cube("Steps", (0, 0.4, 0.3), (5.0, 2.2, 0.3), main)
    elif shape == "domes":
        _cube("Cathedral", (0, 0.6, 1.55), (2.7, 2.0, 1.55), accent, bevel=0.06)
        for x, y, h in ((0, 0.6, 2.6), (-1.9, -0.4, 1.8), (1.9, -0.4, 1.8),
                        (-1.9, 1.6, 1.6), (1.9, 1.6, 1.6)):
            _cylinder("Drum", (x, y, 3.1 + h * 0.18), 0.55, h * 0.4, accent)
            _cone("OnionDome", (x, y, 3.55 + h * 0.55), 0.78, h * 0.85, main)
            _sphere("DomeTip", (x, y, 4.05 + h * 0.95), 0.17, mat=accent)
        for x in (-1.4, 0, 1.4):
            _cube("Window", (x, -1.45, 1.55), (0.36, 0.06, 0.75), main)
    elif shape == "court":
        _cube("Court", (0, 0, 0.08), (5.4, 2.9, 0.1), main)
        _cube("Net", (0, 0, 1.25), (0.05, 2.9, 0.62), accent)
        for sy in (-2.9, 2.9):
            _cylinder("Post", (0, sy, 1.25), 0.08, 2.5, accent)
        _sphere("Ball", (1.8, -1.2, 2.0), 0.38, mat=accent)
        for x in (-2.8, 2.8):
            _cube("Line", (x, 0, 0.2), (0.08, 2.9, 0.03), accent)
    elif shape == "golf":
        for x, y in ((-3.2, -1.3), (0.2, 1.1), (3.4, -0.7)):
            _cylinder("Green", (x, y, 0.18), 1.25, 0.12, main)
            _cylinder("Hole", (x + 0.45, y, 0.26), 0.2, 0.05, accent)
            _cylinder("FlagPole", (x + 0.45, y, 0.85), 0.035, 1.2, accent)
            _cone("Flag", (x + 0.72, y, 1.32), 0.3, 0.42, accent)
            _sphere("GolfBall", (x - 0.7, y - 0.35, 0.36), 0.16, mat=accent)
        _cube("Bridge", (0, -2.3, 0.45), (1.8, 0.5, 0.12), accent)
    elif shape == "gorilla":
        _sphere("Body", (0, 0.2, 1.5), 1.1, scale=(1.1, 0.85, 1.2), mat=main)
        _sphere("Belly", (0, -0.65, 1.3), 0.8, scale=(0.95, 0.5, 1.05), mat=accent)
        _sphere("Head", (0, -0.1, 2.95), 0.68, mat=main)
        _sphere("Face", (0, -0.68, 2.85), 0.48, scale=(1.05, 0.55, 1.05), mat=accent)
        for sx in (-1, 1):
            _cylinder("Arm", (sx * 1.35, -0.3, 1.45), 0.3, 2.0, main,
                      rotation=(0.25, sx * 0.35, 0))
            _sphere("Fist", (sx * 1.62, -0.55, 0.42), 0.38, mat=main)
            _sphere("Foot", (sx * 0.65, -0.8, 0.26), 0.42,
                    scale=(1.0, 1.35, 0.55), mat=main)
    elif shape == "croc":
        _cube("Water", (0, 0, 0.02), (6.2, 3.4, 0.08), accent)
        _sphere("Body", (-0.4, 0, 0.62), 1.0, scale=(2.9, 0.9, 0.58), mat=main)
        _cube("Snout", (2.9, 0, 0.58), (1.1, 0.52, 0.26), main, bevel=0.1)
        for i in range(8):
            _cone("Tooth", (2.15 + i * 0.22, -0.45, 0.4), 0.06, 0.26, accent)
            _cone("BackSpike", (-2.6 + i * 0.55, 0, 1.15), 0.17, 0.42, accent)
        _cone("Tail", (-3.9, 0, 0.55), 0.55, 2.3, main, rotation=(0, 1.5708, 0))
        for sx in (-0.34, 0.34):
            _sphere("Eye", (1.95, sx, 1.05), 0.18, mat=accent)
    elif shape == "jelly":
        _cylinder("Sea", (0, 0, 0.0), 5.2, 0.12, accent)
        _sphere("Bell", (0, 0, 3.2), 1.5, scale=(1.15, 1.15, 0.85), mat=main)
        _sphere("BellGlow", (0, 0, 2.85), 1.1, scale=(1.15, 1.15, 0.7), mat=accent)
        import math as _m
        for i in range(9):
            a = i * _m.pi * 2 / 9
            x, y = 1.15 * _m.cos(a), 1.15 * _m.sin(a)
            _cylinder("Tentacle", (x, y, 1.55), 0.1, 1.9, accent)
            _sphere("TentacleTip", (x, y, 0.58), 0.15, mat=main)
        for x, y in ((-3.2, -1.8), (3.3, -1.4)):
            _sphere("Bubble", (x, y, 1.5), 0.3, mat=accent)
    elif shape == "lagoon":
        _cylinder("Lagoon", (0, 0, 0.04), 5.6, 0.14, main)
        for x, y in ((-3.4, -1.6), (-1.2, 2.1), (2.0, -2.3), (3.6, 1.6), (0.3, -0.5)):
            _cone("Coral", (x, y, 0.75), 0.55, 1.5, accent)
            _sphere("CoralTop", (x, y, 1.58), 0.38, mat=accent)
        for x in (-4.8, 4.9):
            _cylinder("PalmTrunk", (x, 2.5, 1.3), 0.16, 2.6, accent)
            _sphere("PalmTop", (x, 2.5, 2.85), 0.85, scale=(1.35, 1.35, 0.55), mat=main)
    else:  # forest
        for i, (x, y, h) in enumerate(((-4.4, 1.6, 4.6), (-2.2, 2.4, 5.4),
                                       (0.2, 1.8, 5.0), (2.6, 2.5, 5.6),
                                       (4.6, 1.4, 4.4), (-3.2, -1.8, 3.8),
                                       (3.4, -1.9, 4.0))):
            _cylinder("Trunk", (x, y, h / 2), 0.2, h, accent)
            _sphere("Canopy", (x, y, h + 0.65), 1.0,
                    scale=(1.2, 1.2, 1.0), mat=main)
        _cube("Path", (0, -2.4, 0.05), (0.85, 3.0, 0.06), accent)
        for i in range(8):
            _sphere("FallenLeaf", (-3.8 + i * 1.05, -3.6 + (i % 3) * 0.7, 0.2),
                    0.3, scale=(1.1, 0.8, 0.3), mat=main if i % 2 else accent)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (7.5, -9.5, 5.2), (64, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v24(kind):
    return lambda: _tpl_v24(kind)


# v25 quick templates (real geometry + light + camera + world).
_V25_TPL = {
    'MACHU_PICCHU': ((0.55, 0.68, 0.48), (0.72, 0.66, 0.54), 'terraces'),
    'NEUSCHWANSTEIN': ((0.92, 0.9, 0.86), (0.42, 0.52, 0.72), 'castle2'),
    'ANGKOR_WAT': ((0.68, 0.62, 0.52), (0.42, 0.66, 0.52), 'temple3'),
    'CHICHEN_ITZA': ((0.86, 0.78, 0.62), (0.62, 0.52, 0.38), 'pyramid2'),
    'PISA_TOWER': ((0.92, 0.9, 0.84), (0.55, 0.72, 0.55), 'lean_tower'),
    'ARC_TRIOMPHE': ((0.88, 0.82, 0.7), (0.79, 0.66, 0.42), 'arch'),
    'ICE_HOCKEY': ((0.88, 0.94, 0.98), (0.85, 0.32, 0.3), 'court_ice'),
    'BOXING_RING': ((0.36, 0.42, 0.68), (0.88, 0.32, 0.3), 'ring'),
    'CLIMBING_WALL': ((0.72, 0.68, 0.62), (0.95, 0.55, 0.3), 'climb'),
    'LASER_TAG': ((0.16, 0.18, 0.3), (0.35, 0.95, 0.85), 'arena'),
    'STAND_MIXER': ((0.88, 0.36, 0.38), (0.92, 0.92, 0.94), 'mixer'),
    'SMART_RING': ((0.79, 0.66, 0.42), (0.35, 0.85, 0.9), 'ring_product'),
}


def _tpl_v25(kind):
    main_c, accent_c, shape = _V25_TPL[kind]
    main = _material("Forge V25 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V25 Accent " + kind, accent_c, 0.25, 0.42)
    ground = _material("Forge V25 Ground " + kind, (0.34, 0.40, 0.36),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape in ("terraces", "acropolis"):
        for i in range(4):
            _cube("Terrace", (0, 0.6 + i * 0.4, 0.5 + i * 0.85),
                  (4.6 - i * 0.7, 1.9 - i * 0.25, 0.45), main)
            _cube("TerraceTop", (0, 0.6 + i * 0.4, 0.98 + i * 0.85),
                  (4.6 - i * 0.7, 1.9 - i * 0.25, 0.08), accent)
        for x in (-2.4, -1.2, 0, 1.2, 2.4):
            _cylinder("Column", (x, 1.0, 4.6), 0.22, 1.8, accent)
        _cube("Roof", (0, 1.0, 5.65), (3.4, 1.2, 0.22), main)
    elif shape in ("castle2", "palace", "cathedral"):
        _cube("Keep", (0, 0.7, 2.2), (2.4, 1.6, 2.2), main, bevel=0.06)
        for x in (-2.9, 2.9):
            _cylinder("Tower", (x, 0.7, 2.7), 0.85, 5.4, accent)
            _cone("TowerRoof", (x, 0.7, 6.1), 1.05, 1.6, main)
        _cone("MainRoof", (0, 0.7, 5.2), 2.2, 1.7, accent)
        for x in (-1.5, 0, 1.5):
            _cube("Window", (x, -0.95, 2.6), (0.42, 0.08, 1.0), accent)
        _cube("Door", (0, -0.95, 0.95), (0.7, 0.08, 0.95), accent)
    elif shape in ("temple3", "gate"):
        for x in (-3.2, -1.6, 0, 1.6, 3.2):
            _cylinder("Column", (x, -0.6, 2.2), 0.34, 4.4, main)
            _cube("Capital", (x, -0.6, 4.55), (0.55, 0.55, 0.18), accent)
        _cube("Lintel", (0, -0.6, 4.95), (4.4, 0.8, 0.35), accent)
        _cone("Pediment", (0, -0.6, 5.75), 1.5, 1.1, main)
        _cube("Cella", (0, 1.5, 1.9), (3.0, 1.0, 1.9), main)
        _cube("Steps", (0, 0.2, 0.25), (4.8, 2.4, 0.25), accent)
    elif shape == "pyramid2":
        for i in range(5):
            _cube("Step", (0, 0.5, 0.5 + i * 0.9),
                  (4.4 - i * 0.75, 3.4 - i * 0.55, 0.45), main)
        _cube("Temple", (0, 0.5, 5.15), (1.1, 0.9, 0.55), accent)
        _cube("Stair", (0, -2.2, 1.6), (0.8, 1.6, 1.6), accent)
        for x in (-3.4, 3.4):
            _cylinder("Pillar", (x, -1.8, 1.4), 0.3, 2.8, accent)
            _sphere("PillarTop", (x, -1.8, 3.0), 0.42, mat=main)
    elif shape == "lean_tower":
        for i in range(6):
            _cylinder("Tier", (i * 0.16, 0.4, 0.8 + i * 1.05), 1.25, 1.0,
                      main if i % 2 else accent)
        _cylinder("Belfry", (1.05, 0.4, 7.3), 0.9, 1.1, accent)
        _cone("Roof", (1.05, 0.4, 8.25), 1.0, 0.9, main)
        _cube("Cathedral", (-3.2, 0.8, 1.5), (1.8, 1.4, 1.5), accent)
    elif shape in ("arch", "mosque2"):
        for x in (-2.2, 2.2):
            _cube("Pier", (x, 0.5, 2.2), (1.1, 1.3, 2.2), main, bevel=0.05)
        _cube("ArchTop", (0, 0.5, 5.0), (3.4, 1.3, 0.9), main)
        _cube("Attic", (0, 0.5, 6.15), (3.6, 1.4, 0.35), accent)
        _sphere("Dome", (0, 0.5, 6.9), 1.1, scale=(1.2, 1.0, 0.9), mat=accent)
        for x in (-4.2, 4.2):
            _cylinder("Minaret", (x, 0.5, 3.4), 0.32, 6.8, accent)
            _cone("MinaretTop", (x, 0.5, 7.4), 0.5, 1.3, main)
    elif shape == "bridge2":
        _cube("Water", (0, 0, 0.05), (6.2, 3.4, 0.08), accent)
        _cube("Deck", (0, 0, 2.1), (5.8, 1.15, 0.22), main)
        for x in (-4.2, 0, 4.2):
            _cube("Pier", (x, 0, 1.0), (0.8, 1.5, 1.0), main)
        for x in (-2.6, 2.6):
            _cube("ArchHouse", (x, 0, 3.1), (1.5, 1.0, 0.85), accent)
            _cone("HouseRoof", (x, 0, 4.35), 1.2, 0.8, main)
        _sphere("Boat", (0, -2.6, 0.45), 0.8, scale=(2.2, 0.8, 0.55), mat=main)
    elif shape in ("court_ice", "court_net", "court_goal", "baseball",
                   "rugby", "ring", "arena"):
        _cube("Court", (0, 0, 0.12), (5.6, 3.2, 0.14), main)
        _cube("CenterLine", (0, 0, 0.28), (0.08, 3.2, 0.03), accent)
        _cylinder("CenterCircle", (0, 0, 0.28), 1.05, 0.05, accent)
        for x in (-5.2, 5.2):
            _cube("Goal", (x, 0, 0.85), (0.14, 1.5, 0.85), accent)
            _cube("GoalBar", (x, 0, 1.72), (0.14, 1.5, 0.1), accent)
        for x, y in ((-2.8, -1.6), (2.8, 1.6), (-1.2, 1.9), (1.6, -2.0)):
            _sphere("Player", (x, y, 0.95), 0.42,
                    scale=(0.75, 0.75, 1.55), mat=accent)
            _sphere("PlayerHead", (x, y, 1.85), 0.3, mat=main)
        _sphere("Ball", (0.9, -0.8, 0.55), 0.34, mat=accent)
    elif shape == "climb":
        _cube("Wall", (0, 1.2, 2.9), (4.4, 0.5, 2.9), main, bevel=0.08)
        for i in range(14):
            _sphere("Hold", (-3.6 + (i % 7) * 1.2, 0.62,
                             0.9 + (i // 7) * 2.2 + (i % 3) * 0.5),
                    0.24, mat=accent)
        _cube("Mat", (0, -1.4, 0.16), (4.6, 1.9, 0.16), accent)
        _sphere("Climber", (0.8, 0.25, 3.1), 0.45,
                scale=(0.8, 0.7, 1.5), mat=accent)
    elif shape in ("mixer", "lock", "doorbell"):
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cube("Body", (0, 0, 2.3), (1.65, 1.25, 1.65), main, bevel=0.18)
        _sphere("Bowl", (0, -0.4, 1.55), 1.15, scale=(1.15, 1.0, 0.75),
                mat=accent)
        _cylinder("Arm", (0, 0.5, 4.35), 0.5, 2.6, accent,
                  rotation=(1.5708, 0, 0))
        _sphere("Knob", (1.35, -1.32, 2.9), 0.42, mat=accent)
        _cylinder("Button", (0, -1.32, 2.2), 0.38, 0.22, accent,
                  rotation=(1.5708, 0, 0))
    else:  # ring_product and fallback product
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cylinder("RingBand", (0, 0, 2.7), 1.55, 0.85, main,
                  rotation=(1.5708, 0, 0))
        _sphere("Gem", (0, -0.2, 4.55), 0.62, mat=accent)
        _cube("Case", (0, 1.3, 1.15), (2.0, 0.8, 0.5), accent, bevel=0.1)
        for x in (-2.8, 2.8):
            _sphere("Sparkle", (x, -1.4, 2.2), 0.34, mat=accent)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (8.5, -11.0, 6.2), (62, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v25(kind):
    return lambda: _tpl_v25(kind)


# v26 quick templates (real geometry + light + camera + world).
_V26_TPL = {
    'ALHAMBRA': ((0.88, 0.68, 0.52), (0.42, 0.66, 0.58), 'palace'),
    'BLUE_MOSQUE': ((0.82, 0.84, 0.88), (0.35, 0.58, 0.88), 'mosque2'),
    'RIALTO_BRIDGE': ((0.9, 0.86, 0.78), (0.35, 0.65, 0.82), 'bridge2'),
    'NOTRE_DAME': ((0.86, 0.82, 0.74), (0.52, 0.58, 0.72), 'cathedral'),
    'BRANDENBURG_GATE': ((0.88, 0.84, 0.72), (0.55, 0.68, 0.55), 'gate'),
    'ACROPOLIS': ((0.9, 0.86, 0.76), (0.62, 0.68, 0.55), 'acropolis'),
    'BADMINTON_COURT': ((0.38, 0.72, 0.52), (0.95, 0.95, 0.94), 'court_net'),
    'HANDBALL_COURT': ((0.85, 0.68, 0.45), (0.35, 0.55, 0.9), 'court_goal'),
    'BASEBALL_FIELD': ((0.42, 0.72, 0.42), (0.88, 0.72, 0.52), 'baseball'),
    'RUGBY_FIELD': ((0.36, 0.68, 0.4), (0.95, 0.95, 0.94), 'rugby'),
    'SMART_LOCK': ((0.24, 0.26, 0.32), (0.35, 0.85, 0.9), 'lock'),
    'VIDEO_DOORBELL': ((0.3, 0.32, 0.4), (0.95, 0.75, 0.35), 'doorbell'),
}


def _tpl_v26(kind):
    main_c, accent_c, shape = _V26_TPL[kind]
    main = _material("Forge V26 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V26 Accent " + kind, accent_c, 0.25, 0.42)
    ground = _material("Forge V26 Ground " + kind, (0.34, 0.40, 0.36),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape in ("terraces", "acropolis"):
        for i in range(4):
            _cube("Terrace", (0, 0.6 + i * 0.4, 0.5 + i * 0.85),
                  (4.6 - i * 0.7, 1.9 - i * 0.25, 0.45), main)
            _cube("TerraceTop", (0, 0.6 + i * 0.4, 0.98 + i * 0.85),
                  (4.6 - i * 0.7, 1.9 - i * 0.25, 0.08), accent)
        for x in (-2.4, -1.2, 0, 1.2, 2.4):
            _cylinder("Column", (x, 1.0, 4.6), 0.22, 1.8, accent)
        _cube("Roof", (0, 1.0, 5.65), (3.4, 1.2, 0.22), main)
    elif shape in ("castle2", "palace", "cathedral"):
        _cube("Keep", (0, 0.7, 2.2), (2.4, 1.6, 2.2), main, bevel=0.06)
        for x in (-2.9, 2.9):
            _cylinder("Tower", (x, 0.7, 2.7), 0.85, 5.4, accent)
            _cone("TowerRoof", (x, 0.7, 6.1), 1.05, 1.6, main)
        _cone("MainRoof", (0, 0.7, 5.2), 2.2, 1.7, accent)
        for x in (-1.5, 0, 1.5):
            _cube("Window", (x, -0.95, 2.6), (0.42, 0.08, 1.0), accent)
        _cube("Door", (0, -0.95, 0.95), (0.7, 0.08, 0.95), accent)
    elif shape in ("temple3", "gate"):
        for x in (-3.2, -1.6, 0, 1.6, 3.2):
            _cylinder("Column", (x, -0.6, 2.2), 0.34, 4.4, main)
            _cube("Capital", (x, -0.6, 4.55), (0.55, 0.55, 0.18), accent)
        _cube("Lintel", (0, -0.6, 4.95), (4.4, 0.8, 0.35), accent)
        _cone("Pediment", (0, -0.6, 5.75), 1.5, 1.1, main)
        _cube("Cella", (0, 1.5, 1.9), (3.0, 1.0, 1.9), main)
        _cube("Steps", (0, 0.2, 0.25), (4.8, 2.4, 0.25), accent)
    elif shape == "pyramid2":
        for i in range(5):
            _cube("Step", (0, 0.5, 0.5 + i * 0.9),
                  (4.4 - i * 0.75, 3.4 - i * 0.55, 0.45), main)
        _cube("Temple", (0, 0.5, 5.15), (1.1, 0.9, 0.55), accent)
        _cube("Stair", (0, -2.2, 1.6), (0.8, 1.6, 1.6), accent)
        for x in (-3.4, 3.4):
            _cylinder("Pillar", (x, -1.8, 1.4), 0.3, 2.8, accent)
            _sphere("PillarTop", (x, -1.8, 3.0), 0.42, mat=main)
    elif shape == "lean_tower":
        for i in range(6):
            _cylinder("Tier", (i * 0.16, 0.4, 0.8 + i * 1.05), 1.25, 1.0,
                      main if i % 2 else accent)
        _cylinder("Belfry", (1.05, 0.4, 7.3), 0.9, 1.1, accent)
        _cone("Roof", (1.05, 0.4, 8.25), 1.0, 0.9, main)
        _cube("Cathedral", (-3.2, 0.8, 1.5), (1.8, 1.4, 1.5), accent)
    elif shape in ("arch", "mosque2"):
        for x in (-2.2, 2.2):
            _cube("Pier", (x, 0.5, 2.2), (1.1, 1.3, 2.2), main, bevel=0.05)
        _cube("ArchTop", (0, 0.5, 5.0), (3.4, 1.3, 0.9), main)
        _cube("Attic", (0, 0.5, 6.15), (3.6, 1.4, 0.35), accent)
        _sphere("Dome", (0, 0.5, 6.9), 1.1, scale=(1.2, 1.0, 0.9), mat=accent)
        for x in (-4.2, 4.2):
            _cylinder("Minaret", (x, 0.5, 3.4), 0.32, 6.8, accent)
            _cone("MinaretTop", (x, 0.5, 7.4), 0.5, 1.3, main)
    elif shape == "bridge2":
        _cube("Water", (0, 0, 0.05), (6.2, 3.4, 0.08), accent)
        _cube("Deck", (0, 0, 2.1), (5.8, 1.15, 0.22), main)
        for x in (-4.2, 0, 4.2):
            _cube("Pier", (x, 0, 1.0), (0.8, 1.5, 1.0), main)
        for x in (-2.6, 2.6):
            _cube("ArchHouse", (x, 0, 3.1), (1.5, 1.0, 0.85), accent)
            _cone("HouseRoof", (x, 0, 4.35), 1.2, 0.8, main)
        _sphere("Boat", (0, -2.6, 0.45), 0.8, scale=(2.2, 0.8, 0.55), mat=main)
    elif shape in ("court_ice", "court_net", "court_goal", "baseball",
                   "rugby", "ring", "arena"):
        _cube("Court", (0, 0, 0.12), (5.6, 3.2, 0.14), main)
        _cube("CenterLine", (0, 0, 0.28), (0.08, 3.2, 0.03), accent)
        _cylinder("CenterCircle", (0, 0, 0.28), 1.05, 0.05, accent)
        for x in (-5.2, 5.2):
            _cube("Goal", (x, 0, 0.85), (0.14, 1.5, 0.85), accent)
            _cube("GoalBar", (x, 0, 1.72), (0.14, 1.5, 0.1), accent)
        for x, y in ((-2.8, -1.6), (2.8, 1.6), (-1.2, 1.9), (1.6, -2.0)):
            _sphere("Player", (x, y, 0.95), 0.42,
                    scale=(0.75, 0.75, 1.55), mat=accent)
            _sphere("PlayerHead", (x, y, 1.85), 0.3, mat=main)
        _sphere("Ball", (0.9, -0.8, 0.55), 0.34, mat=accent)
    elif shape == "climb":
        _cube("Wall", (0, 1.2, 2.9), (4.4, 0.5, 2.9), main, bevel=0.08)
        for i in range(14):
            _sphere("Hold", (-3.6 + (i % 7) * 1.2, 0.62,
                             0.9 + (i // 7) * 2.2 + (i % 3) * 0.5),
                    0.24, mat=accent)
        _cube("Mat", (0, -1.4, 0.16), (4.6, 1.9, 0.16), accent)
        _sphere("Climber", (0.8, 0.25, 3.1), 0.45,
                scale=(0.8, 0.7, 1.5), mat=accent)
    elif shape in ("mixer", "lock", "doorbell"):
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cube("Body", (0, 0, 2.3), (1.65, 1.25, 1.65), main, bevel=0.18)
        _sphere("Bowl", (0, -0.4, 1.55), 1.15, scale=(1.15, 1.0, 0.75),
                mat=accent)
        _cylinder("Arm", (0, 0.5, 4.35), 0.5, 2.6, accent,
                  rotation=(1.5708, 0, 0))
        _sphere("Knob", (1.35, -1.32, 2.9), 0.42, mat=accent)
        _cylinder("Button", (0, -1.32, 2.2), 0.38, 0.22, accent,
                  rotation=(1.5708, 0, 0))
    else:  # ring_product and fallback product
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cylinder("RingBand", (0, 0, 2.7), 1.55, 0.85, main,
                  rotation=(1.5708, 0, 0))
        _sphere("Gem", (0, -0.2, 4.55), 0.62, mat=accent)
        _cube("Case", (0, 1.3, 1.15), (2.0, 0.8, 0.5), accent, bevel=0.1)
        for x in (-2.8, 2.8):
            _sphere("Sparkle", (x, -1.4, 2.2), 0.34, mat=accent)
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (8.5, -11.0, 6.2), (62, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v26(kind):
    return lambda: _tpl_v26(kind)


# v27 quick templates (real geometry + light + camera + world).
_V27_TPL = {
    'HAGIA_SOPHIA': ((0.88, 0.8, 0.7), (0.55, 0.62, 0.75), 'dome'),
    'SAGRADA_FAMILIA': ((0.9, 0.84, 0.72), (0.75, 0.55, 0.4), 'spires'),
    'BURJ_AL_ARAB': ((0.92, 0.94, 0.96), (0.35, 0.65, 0.9), 'sail'),
    'TOWER_BRIDGE': ((0.75, 0.82, 0.88), (0.4, 0.65, 0.85), 'bridge'),
    'ITSUKUSHIMA_GATE': ((0.9, 0.45, 0.3), (0.35, 0.65, 0.85), 'torii'),
    'CHATEAU_CHENONCEAU': ((0.9, 0.86, 0.78), (0.5, 0.65, 0.75), 'chateau'),
    'FENCING_PISTE': ((0.45, 0.6, 0.75), (0.95, 0.95, 0.94), 'court'),
    'SQUASH_COURT': ((0.88, 0.8, 0.65), (0.85, 0.4, 0.35), 'court'),
    'CRICKET_FIELD': ((0.4, 0.72, 0.42), (0.9, 0.85, 0.7), 'court'),
    'SKI_JUMP': ((0.92, 0.95, 0.98), (0.4, 0.65, 0.9), 'ski'),
    'RICE_COOKER': ((0.92, 0.92, 0.94), (0.35, 0.6, 0.9), 'product'),
    'WIRELESS_EARBUDS': ((0.94, 0.94, 0.96), (0.45, 0.7, 0.95), 'product'),
}


def _tpl_v27(kind):
    main_c, accent_c, shape = _V27_TPL[kind]
    main = _material("Forge V27 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V27 Accent " + kind, accent_c, 0.25, 0.42)
    ground = _material("Forge V27 Ground " + kind, (0.34, 0.40, 0.36),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape == "dome":
        _cube("Hall", (0, 0.6, 1.9), (3.9, 2.9, 1.9), main, bevel=0.07)
        _sphere("Dome", (0, 0.6, 4.15), 1.65, scale=(1.15, 1.0, 0.95),
                mat=accent)
        _cone("Finial", (0, 0.6, 6.05), 0.32, 1.1, accent)
        for x in (-3.4, 3.4):
            _cylinder("Minaret", (x, 0.6, 3.3), 0.30, 6.6, main)
            _cone("MinaretTop", (x, 0.6, 7.25), 0.48, 1.35, accent)
        for x in (-1.8, 0, 1.8):
            _cube("Window", (x, -0.95, 2.2), (0.62, 0.08, 1.25), accent)
    elif shape == "spires":
        _cube("Nave", (0, 0.8, 1.7), (4.4, 2.4, 1.7), main, bevel=0.06)
        for i, x in enumerate((-2.7, -1.35, 0, 1.35, 2.7)):
            h = 6.4 + (1.8 if i == 2 else 0.8 if i in (1, 3) else 0)
            _cylinder("Spire", (x, -0.9, h / 2), 0.58, h, main)
            _cone("SpireTop", (x, -0.9, h + 0.85), 0.48, 1.7, accent)
            _sphere("SpireBall", (x, -0.9, h + 1.85), 0.24, mat=accent)
    elif shape == "sail":
        _cube("Island", (0, 0, 0.28), (3.9, 3.9, 0.28), ground)
        for i in range(7):
            t = i / 6.0
            _cube("SailSlice", (0, 1.15 - 1.7 * t, 1.0 + i * 0.95),
                  (1.9 - 1.05 * t, 0.34, 0.58), accent, bevel=0.05)
            _cube("GlassSlice", (0, 0.72 - 1.7 * t, 1.0 + i * 0.95),
                  (1.65 - 0.9 * t, 0.28, 0.52), main, bevel=0.04)
        _cylinder("Helipad", (0, -1.55, 6.4), 0.85, 0.16, ground)
        _cube("Bridge", (0, -3.3, 0.42), (1.3, 2.6, 0.24), main)
    elif shape == "bridge":
        _cube("Water", (0, 0, 0.05), (6.2, 3.4, 0.08), accent)
        _cube("Deck", (0, 0, 2.1), (5.8, 1.15, 0.22), main)
        for x in (-2.5, 2.5):
            _cube("Tower", (x, 0, 3.6), (1.25, 1.45, 3.6), main, bevel=0.06)
            _cone("TowerRoof", (x, 0, 6.15), 1.05, 1.5, accent)
            _sphere("Pinnacle", (x, 0, 7.15), 0.26, mat=accent)
        _cube("Walkway", (0, 0, 5.55), (3.8, 0.9, 0.65), accent)
        _sphere("Boat", (0, -2.6, 0.45), 0.8, scale=(2.2, 0.8, 0.55),
                mat=main)
    elif shape == "torii":
        _cube("Water", (0, 0, 0.05), (6.4, 4.4, 0.08), accent)
        for x in (-1.7, 1.7):
            _cylinder("Pillar", (x, 0.3, 2.5), 0.36, 5.0, main)
            _cylinder("Base", (x, 0.3, 0.3), 0.52, 0.6, ground)
        _cube("TopBeam", (0, 0.3, 5.35), (5.6, 0.62, 0.62), main)
        _cube("TopBeam2", (0, 0.3, 5.95), (6.1, 0.68, 0.42), ground)
        _cube("MidBeam", (0, 0.3, 4.05), (4.3, 0.45, 0.45), main)
        _cube("Plaque", (0, 0.3, 4.7), (0.62, 0.36, 0.85), accent)
        _cone("Mountain", (-4.2, 2.8, 1.9), 2.3, 3.8, accent)
        _cone("Mountain2", (4.3, 2.9, 1.6), 2.0, 3.2, accent)
    elif shape == "chateau":
        _cube("Water", (0, 0, 0.05), (6.4, 4.2, 0.08), accent)
        _cube("BridgeBase", (0.7, 0.2, 1.15), (4.6, 1.7, 1.15), main)
        _cube("Gallery", (0.7, 0.2, 2.75), (4.6, 1.55, 0.95), ground)
        _cone("GalleryRoof", (0.7, 0.2, 4.15), 1.55, 1.15, accent)
        _cube("Keep", (-3.1, 0.9, 2.3), (2.0, 2.1, 2.3), main, bevel=0.06)
        _cone("KeepRoof", (-3.1, 0.9, 5.15), 1.55, 1.35, accent)
        for x, y in ((-4.1, -0.1), (-2.1, -0.1), (-4.1, 1.9), (-2.1, 1.9)):
            _cylinder("Turret", (x, y, 2.8), 0.46, 5.6, ground)
            _cone("TurretTop", (x, y, 6.25), 0.62, 1.35, accent)
        for i in range(5):
            _cube("Window", (-1.1 + i * 0.9, -0.62, 2.8), (0.48, 0.08, 0.8),
                  accent)
    elif shape == "court":
        _cube("Court", (0, 0, 0.12), (5.6, 3.2, 0.14), main)
        _cube("CenterLine", (0, 0, 0.28), (0.08, 3.2, 0.03), accent)
        _cylinder("CenterCircle", (0, 0, 0.28), 1.05, 0.05, accent)
        for x in (-5.2, 5.2):
            _cube("Goal", (x, 0, 0.85), (0.14, 1.5, 0.85), accent)
            _cube("GoalBar", (x, 0, 1.72), (0.14, 1.5, 0.1), accent)
        for x, y in ((-2.8, -1.6), (2.8, 1.6), (-1.2, 1.9), (1.6, -2.0)):
            _sphere("Player", (x, y, 0.95), 0.42, scale=(0.75, 0.75, 1.55),
                    mat=accent)
            _sphere("PlayerHead", (x, y, 1.85), 0.3, mat=main)
        _sphere("Ball", (0.9, -0.8, 0.55), 0.34, mat=accent)
    elif shape == "ski":
        _cube("Slope", (0, 1.1, 2.5), (2.9, 3.6, 0.4), main)
        _cube("Tower", (0, 4.1, 3.6), (2.1, 1.5, 3.6), ground)
        _cube("Landing", (0, -3.1, 0.28), (4.2, 3.4, 0.28), main)
        _sphere("Skier", (0, -0.5, 3.35), 0.42, scale=(0.8, 0.8, 1.5),
                mat=accent)
        _sphere("SkierHead", (0, -0.8, 4.25), 0.3, mat=main)
        for x in (-3.4, 3.4):
            _cone("Pine", (x, -1.8, 1.7), 0.95, 3.4, accent)
            _cone("Pine2", (x, 1.6, 1.4), 0.8, 2.8, accent)
    elif shape == "terraces":
        for i in range(5):
            _cube("Tier", (0, 0.4, 0.45 + i * 0.72),
                  (5.4 - i * 0.85, 4.4 - i * 0.7, 0.36),
                  main if i % 2 else accent, bevel=0.04)
        _cylinder("Stupa", (0, 0.4, 4.55), 0.95, 1.15, main)
        _cone("StupaTop", (0, 0.4, 5.65), 0.48, 1.1, accent)
        for i in range(8):
            a = i * 0.7854
            _sphere("Bell", (2.35 * math.cos(a), 0.4 + 1.9 * math.sin(a),
                             2.75), 0.42, scale=(1, 1, 1.3), mat=ground)
    elif shape == "island":
        _cone("Island", (0, 0.4, 1.9), 3.9, 3.8, accent)
        _cube("Water", (0, 0, 0.05), (6.4, 4.6, 0.08), accent)
        for i in range(3):
            _cylinder("Ring", (0, 0.4, 1.9 + i * 1.05), 3.0 - i * 0.75,
                      1.05, main if i % 2 else ground)
        _cube("Abbey", (0, 0.4, 5.85), (2.1, 1.8, 1.15), ground)
        _cone("AbbeyRoof", (0, 0.4, 7.35), 1.35, 1.25, main)
        _cylinder("Spire", (0, 0.4, 8.65), 0.28, 1.9, accent)
        _sphere("SpireBall", (0, 0.4, 9.8), 0.24, mat=accent)
    elif shape == "mosque":
        _cube("Courtyard", (0, -0.7, 0.18), (6.2, 3.9, 0.18), ground)
        _cube("Hall", (0, 1.2, 1.85), (4.9, 2.5, 1.85), main, bevel=0.06)
        _sphere("Dome", (0, 1.2, 4.35), 1.55, scale=(1.1, 1.0, 0.95),
                mat=ground)
        _cone("Finial", (0, 1.2, 6.15), 0.28, 1.0, accent)
        for x in (-1.9, 1.9):
            _sphere("SideDome", (x, 1.2, 3.85), 1.0, mat=ground)
        for x, y in ((-3.3, -1.2), (3.3, -1.2), (-3.3, 2.6), (3.3, 2.6)):
            _cylinder("Minaret", (x, y, 3.7), 0.28, 7.4, main)
            _cone("MinaretTop", (x, y, 8.05), 0.46, 1.3, accent)
    elif shape == "temple":
        _cube("Lake", (0, 0, 0.06), (6.4, 4.8, 0.08), accent)
        _cube("Causeway", (0, -2.7, 0.5), (1.4, 3.2, 0.3), ground)
        _cube("Base", (0, 0.6, 0.8), (3.7, 3.1, 0.8), ground)
        _cube("Temple", (0, 0.6, 2.55), (2.9, 2.4, 1.75), main, bevel=0.06)
        _sphere("Dome", (0, 0.6, 4.55), 1.25, scale=(1.05, 1.0, 0.9),
                mat=accent)
        _cone("Finial", (0, 0.6, 6.05), 0.32, 1.1, accent)
        for x, y in ((-1.7, -0.7), (1.7, -0.7), (-1.7, 1.9), (1.7, 1.9)):
            _cylinder("Tower", (x, y, 2.6), 0.42, 3.2, main)
            _sphere("TowerDome", (x, y, 4.55), 0.56, mat=accent)
    elif shape == "mountain":
        _cube("Table", (0, 0.9, 3.1), (6.4, 3.1, 1.85), main, bevel=0.2)
        _cube("TableTop", (0, 0.9, 5.2), (6.6, 3.3, 0.32), accent)
        _cone("PeakL", (-4.3, 1.1, 2.3), 1.9, 4.6, accent)
        _cone("PeakR", (4.4, 1.0, 1.95), 1.7, 3.9, accent)
        _cube("City", (0, -2.3, 0.55), (5.9, 1.9, 0.55), ground)
        for i in range(7):
            h = 0.8 + (i % 3) * 0.45
            _cube("Building", (-2.7 + i * 0.9, -2.3, 1.1 + h / 2),
                  (0.62, 0.75, h), accent if i % 2 else main)
        _cube("CableCar", (1.5, -0.8, 3.9), (0.8, 0.7, 0.75), accent)
        for i in range(4):
            _sphere("Cloud", (-3.3 + i * 2.2, 0.8, 6.05), 0.85,
                    scale=(1.5, 0.85, 0.45), mat=ground)
    elif shape == "falls":
        for x in (-3.6, 3.6):
            _cube("Cliff", (x, 1.1, 2.5), (3.1, 4.2, 2.5), main, bevel=0.15)
        _cube("Falls", (0, 1.5, 2.9), (4.3, 0.4, 2.9), ground)
        for i in range(5):
            _cube("FallStripe", (-1.7 + i * 0.85, 1.25, 2.9),
                  (0.42, 0.12, 2.75), accent)
        _cube("Deck", (0, -0.7, 4.9), (7.4, 1.15, 0.28), ground)
        _cube("Train", (-1.6, -0.7, 5.55), (2.9, 0.85, 0.72), accent,
              bevel=0.1)
        for i in range(5):
            _sphere("Mist", (-2.2 + i * 1.1, 0.4, 0.95), 0.55, mat=ground)
        _cube("River", (0, -2.5, 0.22), (3.2, 3.4, 0.22), accent)
    elif shape == "rowing":
        _cube("Water", (0, 0, 0.14), (6.4, 4.4, 0.16), accent)
        for i in range(4):
            _cube("Lane", (0, -1.8 + i * 1.2, 0.34), (6.4, 0.09, 0.05),
                  ground)
        for lane, y in enumerate((-0.9, 0.9)):
            _sphere("Shell", (0, y, 0.55), 0.5, scale=(5.2, 0.75, 0.6),
                    mat=accent if lane else main)
            for i in range(4):
                _sphere("Rower", (-1.65 + i * 1.1, y, 1.05), 0.34,
                        scale=(0.8, 0.8, 1.35), mat=ground)
        _cube("Dock", (0, 2.75, 0.42), (5.6, 0.8, 0.42), ground)
    else:  # product
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cube("Body", (0, 0, 2.3), (1.65, 1.25, 1.65), main, bevel=0.18)
        _sphere("Detail", (0, -0.4, 1.55), 1.15, scale=(1.15, 1.0, 0.75),
                mat=accent)
        _cylinder("Arm", (0, 0.5, 4.35), 0.5, 2.6, accent,
                  rotation=(1.5708, 0, 0))
        _sphere("Knob", (1.35, -1.32, 2.9), 0.42, mat=accent)
        _cylinder("Button", (0, -1.32, 2.2), 0.38, 0.22, accent,
                  rotation=(1.5708, 0, 0))
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (8.5, -11.0, 6.2), (62, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v27(kind):
    return lambda: _tpl_v27(kind)

import math as _tpl_math  # noqa: F401 (stage has no math)
math = _tpl_math
# v28 quick templates (real geometry + light + camera + world).
_V28_TPL = {
    'BOROBUDUR': ((0.62, 0.64, 0.62), (0.45, 0.7, 0.48), 'terraces'),
    'MONT_SAINT_MICHEL': ((0.85, 0.82, 0.75), (0.5, 0.65, 0.85), 'island'),
    'SHEIKH_ZAYED_MOSQUE': ((0.95, 0.94, 0.9), (0.79, 0.66, 0.42), 'mosque'),
    'GOLDEN_TEMPLE': ((0.95, 0.78, 0.35), (0.4, 0.7, 0.85), 'temple'),
    'TABLE_MOUNTAIN': ((0.62, 0.68, 0.6), (0.5, 0.72, 0.9), 'mountain'),
    'VICTORIA_FALLS_BRIDGE': ((0.55, 0.62, 0.58), (0.65, 0.88, 0.95), 'falls'),
    'CURLING_RINK': ((0.9, 0.95, 0.98), (0.85, 0.35, 0.35), 'court'),
    'LACROSSE_FIELD': ((0.4, 0.72, 0.42), (0.95, 0.95, 0.94), 'court'),
    'BEACH_SOCCER': ((0.92, 0.82, 0.58), (0.4, 0.75, 0.92), 'court'),
    'ROWING_COURSE': ((0.38, 0.7, 0.88), (0.92, 0.92, 0.94), 'rowing'),
    'WAFFLE_MAKER': ((0.92, 0.9, 0.88), (0.95, 0.65, 0.35), 'product'),
    'MASSAGE_CHAIR': ((0.35, 0.38, 0.45), (0.79, 0.66, 0.42), 'product'),
}


def _tpl_v28(kind):
    main_c, accent_c, shape = _V28_TPL[kind]
    main = _material("Forge V28 " + kind, main_c, 0.05, 0.72)
    accent = _material("Forge V28 Accent " + kind, accent_c, 0.25, 0.42)
    ground = _material("Forge V28 Ground " + kind, (0.34, 0.40, 0.36),
                       0.0, 0.95)
    _cube("Ground", (0, 0, -0.06), (6.5, 4.6, 0.06), ground)
    if shape == "dome":
        _cube("Hall", (0, 0.6, 1.9), (3.9, 2.9, 1.9), main, bevel=0.07)
        _sphere("Dome", (0, 0.6, 4.15), 1.65, scale=(1.15, 1.0, 0.95),
                mat=accent)
        _cone("Finial", (0, 0.6, 6.05), 0.32, 1.1, accent)
        for x in (-3.4, 3.4):
            _cylinder("Minaret", (x, 0.6, 3.3), 0.30, 6.6, main)
            _cone("MinaretTop", (x, 0.6, 7.25), 0.48, 1.35, accent)
        for x in (-1.8, 0, 1.8):
            _cube("Window", (x, -0.95, 2.2), (0.62, 0.08, 1.25), accent)
    elif shape == "spires":
        _cube("Nave", (0, 0.8, 1.7), (4.4, 2.4, 1.7), main, bevel=0.06)
        for i, x in enumerate((-2.7, -1.35, 0, 1.35, 2.7)):
            h = 6.4 + (1.8 if i == 2 else 0.8 if i in (1, 3) else 0)
            _cylinder("Spire", (x, -0.9, h / 2), 0.58, h, main)
            _cone("SpireTop", (x, -0.9, h + 0.85), 0.48, 1.7, accent)
            _sphere("SpireBall", (x, -0.9, h + 1.85), 0.24, mat=accent)
    elif shape == "sail":
        _cube("Island", (0, 0, 0.28), (3.9, 3.9, 0.28), ground)
        for i in range(7):
            t = i / 6.0
            _cube("SailSlice", (0, 1.15 - 1.7 * t, 1.0 + i * 0.95),
                  (1.9 - 1.05 * t, 0.34, 0.58), accent, bevel=0.05)
            _cube("GlassSlice", (0, 0.72 - 1.7 * t, 1.0 + i * 0.95),
                  (1.65 - 0.9 * t, 0.28, 0.52), main, bevel=0.04)
        _cylinder("Helipad", (0, -1.55, 6.4), 0.85, 0.16, ground)
        _cube("Bridge", (0, -3.3, 0.42), (1.3, 2.6, 0.24), main)
    elif shape == "bridge":
        _cube("Water", (0, 0, 0.05), (6.2, 3.4, 0.08), accent)
        _cube("Deck", (0, 0, 2.1), (5.8, 1.15, 0.22), main)
        for x in (-2.5, 2.5):
            _cube("Tower", (x, 0, 3.6), (1.25, 1.45, 3.6), main, bevel=0.06)
            _cone("TowerRoof", (x, 0, 6.15), 1.05, 1.5, accent)
            _sphere("Pinnacle", (x, 0, 7.15), 0.26, mat=accent)
        _cube("Walkway", (0, 0, 5.55), (3.8, 0.9, 0.65), accent)
        _sphere("Boat", (0, -2.6, 0.45), 0.8, scale=(2.2, 0.8, 0.55),
                mat=main)
    elif shape == "torii":
        _cube("Water", (0, 0, 0.05), (6.4, 4.4, 0.08), accent)
        for x in (-1.7, 1.7):
            _cylinder("Pillar", (x, 0.3, 2.5), 0.36, 5.0, main)
            _cylinder("Base", (x, 0.3, 0.3), 0.52, 0.6, ground)
        _cube("TopBeam", (0, 0.3, 5.35), (5.6, 0.62, 0.62), main)
        _cube("TopBeam2", (0, 0.3, 5.95), (6.1, 0.68, 0.42), ground)
        _cube("MidBeam", (0, 0.3, 4.05), (4.3, 0.45, 0.45), main)
        _cube("Plaque", (0, 0.3, 4.7), (0.62, 0.36, 0.85), accent)
        _cone("Mountain", (-4.2, 2.8, 1.9), 2.3, 3.8, accent)
        _cone("Mountain2", (4.3, 2.9, 1.6), 2.0, 3.2, accent)
    elif shape == "chateau":
        _cube("Water", (0, 0, 0.05), (6.4, 4.2, 0.08), accent)
        _cube("BridgeBase", (0.7, 0.2, 1.15), (4.6, 1.7, 1.15), main)
        _cube("Gallery", (0.7, 0.2, 2.75), (4.6, 1.55, 0.95), ground)
        _cone("GalleryRoof", (0.7, 0.2, 4.15), 1.55, 1.15, accent)
        _cube("Keep", (-3.1, 0.9, 2.3), (2.0, 2.1, 2.3), main, bevel=0.06)
        _cone("KeepRoof", (-3.1, 0.9, 5.15), 1.55, 1.35, accent)
        for x, y in ((-4.1, -0.1), (-2.1, -0.1), (-4.1, 1.9), (-2.1, 1.9)):
            _cylinder("Turret", (x, y, 2.8), 0.46, 5.6, ground)
            _cone("TurretTop", (x, y, 6.25), 0.62, 1.35, accent)
        for i in range(5):
            _cube("Window", (-1.1 + i * 0.9, -0.62, 2.8), (0.48, 0.08, 0.8),
                  accent)
    elif shape == "court":
        _cube("Court", (0, 0, 0.12), (5.6, 3.2, 0.14), main)
        _cube("CenterLine", (0, 0, 0.28), (0.08, 3.2, 0.03), accent)
        _cylinder("CenterCircle", (0, 0, 0.28), 1.05, 0.05, accent)
        for x in (-5.2, 5.2):
            _cube("Goal", (x, 0, 0.85), (0.14, 1.5, 0.85), accent)
            _cube("GoalBar", (x, 0, 1.72), (0.14, 1.5, 0.1), accent)
        for x, y in ((-2.8, -1.6), (2.8, 1.6), (-1.2, 1.9), (1.6, -2.0)):
            _sphere("Player", (x, y, 0.95), 0.42, scale=(0.75, 0.75, 1.55),
                    mat=accent)
            _sphere("PlayerHead", (x, y, 1.85), 0.3, mat=main)
        _sphere("Ball", (0.9, -0.8, 0.55), 0.34, mat=accent)
    elif shape == "ski":
        _cube("Slope", (0, 1.1, 2.5), (2.9, 3.6, 0.4), main)
        _cube("Tower", (0, 4.1, 3.6), (2.1, 1.5, 3.6), ground)
        _cube("Landing", (0, -3.1, 0.28), (4.2, 3.4, 0.28), main)
        _sphere("Skier", (0, -0.5, 3.35), 0.42, scale=(0.8, 0.8, 1.5),
                mat=accent)
        _sphere("SkierHead", (0, -0.8, 4.25), 0.3, mat=main)
        for x in (-3.4, 3.4):
            _cone("Pine", (x, -1.8, 1.7), 0.95, 3.4, accent)
            _cone("Pine2", (x, 1.6, 1.4), 0.8, 2.8, accent)
    elif shape == "terraces":
        for i in range(5):
            _cube("Tier", (0, 0.4, 0.45 + i * 0.72),
                  (5.4 - i * 0.85, 4.4 - i * 0.7, 0.36),
                  main if i % 2 else accent, bevel=0.04)
        _cylinder("Stupa", (0, 0.4, 4.55), 0.95, 1.15, main)
        _cone("StupaTop", (0, 0.4, 5.65), 0.48, 1.1, accent)
        for i in range(8):
            a = i * 0.7854
            _sphere("Bell", (2.35 * math.cos(a), 0.4 + 1.9 * math.sin(a),
                             2.75), 0.42, scale=(1, 1, 1.3), mat=ground)
    elif shape == "island":
        _cone("Island", (0, 0.4, 1.9), 3.9, 3.8, accent)
        _cube("Water", (0, 0, 0.05), (6.4, 4.6, 0.08), accent)
        for i in range(3):
            _cylinder("Ring", (0, 0.4, 1.9 + i * 1.05), 3.0 - i * 0.75,
                      1.05, main if i % 2 else ground)
        _cube("Abbey", (0, 0.4, 5.85), (2.1, 1.8, 1.15), ground)
        _cone("AbbeyRoof", (0, 0.4, 7.35), 1.35, 1.25, main)
        _cylinder("Spire", (0, 0.4, 8.65), 0.28, 1.9, accent)
        _sphere("SpireBall", (0, 0.4, 9.8), 0.24, mat=accent)
    elif shape == "mosque":
        _cube("Courtyard", (0, -0.7, 0.18), (6.2, 3.9, 0.18), ground)
        _cube("Hall", (0, 1.2, 1.85), (4.9, 2.5, 1.85), main, bevel=0.06)
        _sphere("Dome", (0, 1.2, 4.35), 1.55, scale=(1.1, 1.0, 0.95),
                mat=ground)
        _cone("Finial", (0, 1.2, 6.15), 0.28, 1.0, accent)
        for x in (-1.9, 1.9):
            _sphere("SideDome", (x, 1.2, 3.85), 1.0, mat=ground)
        for x, y in ((-3.3, -1.2), (3.3, -1.2), (-3.3, 2.6), (3.3, 2.6)):
            _cylinder("Minaret", (x, y, 3.7), 0.28, 7.4, main)
            _cone("MinaretTop", (x, y, 8.05), 0.46, 1.3, accent)
    elif shape == "temple":
        _cube("Lake", (0, 0, 0.06), (6.4, 4.8, 0.08), accent)
        _cube("Causeway", (0, -2.7, 0.5), (1.4, 3.2, 0.3), ground)
        _cube("Base", (0, 0.6, 0.8), (3.7, 3.1, 0.8), ground)
        _cube("Temple", (0, 0.6, 2.55), (2.9, 2.4, 1.75), main, bevel=0.06)
        _sphere("Dome", (0, 0.6, 4.55), 1.25, scale=(1.05, 1.0, 0.9),
                mat=accent)
        _cone("Finial", (0, 0.6, 6.05), 0.32, 1.1, accent)
        for x, y in ((-1.7, -0.7), (1.7, -0.7), (-1.7, 1.9), (1.7, 1.9)):
            _cylinder("Tower", (x, y, 2.6), 0.42, 3.2, main)
            _sphere("TowerDome", (x, y, 4.55), 0.56, mat=accent)
    elif shape == "mountain":
        _cube("Table", (0, 0.9, 3.1), (6.4, 3.1, 1.85), main, bevel=0.2)
        _cube("TableTop", (0, 0.9, 5.2), (6.6, 3.3, 0.32), accent)
        _cone("PeakL", (-4.3, 1.1, 2.3), 1.9, 4.6, accent)
        _cone("PeakR", (4.4, 1.0, 1.95), 1.7, 3.9, accent)
        _cube("City", (0, -2.3, 0.55), (5.9, 1.9, 0.55), ground)
        for i in range(7):
            h = 0.8 + (i % 3) * 0.45
            _cube("Building", (-2.7 + i * 0.9, -2.3, 1.1 + h / 2),
                  (0.62, 0.75, h), accent if i % 2 else main)
        _cube("CableCar", (1.5, -0.8, 3.9), (0.8, 0.7, 0.75), accent)
        for i in range(4):
            _sphere("Cloud", (-3.3 + i * 2.2, 0.8, 6.05), 0.85,
                    scale=(1.5, 0.85, 0.45), mat=ground)
    elif shape == "falls":
        for x in (-3.6, 3.6):
            _cube("Cliff", (x, 1.1, 2.5), (3.1, 4.2, 2.5), main, bevel=0.15)
        _cube("Falls", (0, 1.5, 2.9), (4.3, 0.4, 2.9), ground)
        for i in range(5):
            _cube("FallStripe", (-1.7 + i * 0.85, 1.25, 2.9),
                  (0.42, 0.12, 2.75), accent)
        _cube("Deck", (0, -0.7, 4.9), (7.4, 1.15, 0.28), ground)
        _cube("Train", (-1.6, -0.7, 5.55), (2.9, 0.85, 0.72), accent,
              bevel=0.1)
        for i in range(5):
            _sphere("Mist", (-2.2 + i * 1.1, 0.4, 0.95), 0.55, mat=ground)
        _cube("River", (0, -2.5, 0.22), (3.2, 3.4, 0.22), accent)
    elif shape == "rowing":
        _cube("Water", (0, 0, 0.14), (6.4, 4.4, 0.16), accent)
        for i in range(4):
            _cube("Lane", (0, -1.8 + i * 1.2, 0.34), (6.4, 0.09, 0.05),
                  ground)
        for lane, y in enumerate((-0.9, 0.9)):
            _sphere("Shell", (0, y, 0.55), 0.5, scale=(5.2, 0.75, 0.6),
                    mat=accent if lane else main)
            for i in range(4):
                _sphere("Rower", (-1.65 + i * 1.1, y, 1.05), 0.34,
                        scale=(0.8, 0.8, 1.35), mat=ground)
        _cube("Dock", (0, 2.75, 0.42), (5.6, 0.8, 0.42), ground)
    else:  # product
        _cylinder("Pedestal", (0, 0, 0.35), 2.3, 0.7, ground)
        _cube("Body", (0, 0, 2.3), (1.65, 1.25, 1.65), main, bevel=0.18)
        _sphere("Detail", (0, -0.4, 1.55), 1.15, scale=(1.15, 1.0, 0.75),
                mat=accent)
        _cylinder("Arm", (0, 0.5, 4.35), 0.5, 2.6, accent,
                  rotation=(1.5708, 0, 0))
        _sphere("Knob", (1.35, -1.32, 2.9), 0.42, mat=accent)
        _cylinder("Button", (0, -1.32, 2.2), 0.38, 0.22, accent,
                  rotation=(1.5708, 0, 0))
    _light("Sun", 'SUN', (6, -4, 9), 3.9, color=(1, 0.95, 0.86),
           rotation=(0.9, 0.25, 0.7))
    _light("Fill", 'AREA', (-4.5, -4, 4.5), 340,
           color=(0.88, 0.94, 1.0), size=4)
    _camera("ForgeCam", (8.5, -11.0, 6.2), (62, 0, 38))
    _world((0.42, 0.62, 0.88), 0.88)


def _make_tpl_v28(kind):
    return lambda: _tpl_v28(kind)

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
    # v20 Arabic templates
    'CAIRO_TOWER': ("برج القاهرة", _tpl_cairo_tower),
    'LIBRARY': ("مكتبة الإسكندرية", _tpl_library),
    'MARKET': ("خان الخليلي", _tpl_market),
    'BRIDGE': ("كوبري قصر النيل", _tpl_bridge),
    'MAZE': ("متاهة لعبة", _tpl_maze),
    'KART': ("سباق كارت", _tpl_kart),
    'OWL': ("بومة ليلية", _tpl_owl),
    'FOX': ("ثعلب", _tpl_fox),
    'TURTLE': ("سلحفاة بحرية", _tpl_turtle),
    'SPACE_ROCKET': ("صاروخ فضائي", _tpl_space_rocket),
    'TRUCK': ("شاحنة توصيل", _tpl_truck),
    'BUS': ("أتوبيس مدرسي", _tpl_bus),
    # v21 Arabic templates
    'ABU_SIMBEL': ("أبو سمبل", _tpl_abu_simbel),
    'QAITBAY': ("قلعة قايتباي", _tpl_qaitbay),
    'PETRA': ("خزنة البتراء", _tpl_petra),
    'BURJ_KHALIFA': ("برج خليفة", _tpl_burj_khalifa),
    'HOME_CINEMA': ("سينما منزلية", _tpl_home_cinema),
    'FLOWER_SHOP': ("محل ورد", _tpl_flower_shop),
    'FOOTBALL': ("استاد كرة قدم", _tpl_football),
    'CHESS': ("رقعة شطرنج", _tpl_chess),
    'DRONE': ("درون تصوير", _tpl_drone),
    'CAMEL': ("جمل صحراوي", _tpl_camel),
    'LAVENDER': ("حقل لافندر", _tpl_lavender),
    'GLACIER': ("نهر جليدي", _tpl_glacier),
    # v22 Arabic templates
    'HATSHEPSUT': ("معبد حتشبسوت", _tpl_hatshepsut),
    'KARNAK': ("معابد الكرنك", _tpl_karnak),
    'EIFFEL': ("برج إيفل", _tpl_eiffel),
    'PHARMACY': ("صيدلية", _tpl_pharmacy),
    'PHOTO_STUDIO': ("استوديو تصوير", _tpl_photo_studio),
    'FERRIS_WHEEL': ("عجلة ملاهي", _tpl_ferris_wheel),
    'TENNIS_COURT': ("ملعب تنس", _tpl_tennis_court),
    'GIRAFFE': ("زرافة", _tpl_giraffe),
    'PANDA': ("باندا", _tpl_panda),
    'FLAMINGO': ("فلامنجو", _tpl_flamingo),
    'CHERRY_BLOSSOM': ("أزهار كرز", _tpl_cherry_blossom),
    'AMBULANCE': ("سيارة إسعاف", _tpl_ambulance),
    # v23 templates
    'LUXOR_TEMPLE': ("معبد الأقصر", _make_tpl_v23("LUXOR_TEMPLE")),
    'SPHINX': ("أبو الهول", _make_tpl_v23("SPHINX")),
    'COLOSSEUM': ("الكولوسيوم", _make_tpl_v23("COLOSSEUM")),
    'BIG_BEN': ("ساعة بيج بن", _make_tpl_v23("BIG_BEN")),
    'SYDNEY_OPERA': ("دار أوبرا سيدني", _make_tpl_v23("SYDNEY_OPERA")),
    'RESTAURANT': ("مطعم راقٍ", _make_tpl_v23("RESTAURANT")),
    'HOTEL_LOBBY': ("بهو فندق", _make_tpl_v23("HOTEL_LOBBY")),
    'BASKETBALL': ("ملعب سلة", _make_tpl_v23("BASKETBALL")),
    'KANGAROO': ("كنغر", _make_tpl_v23("KANGAROO")),
    'DOLPHIN': ("دولفين", _make_tpl_v23("DOLPHIN")),
    'AURORA_LAKE': ("بحيرة شفق", _make_tpl_v23("AURORA_LAKE")),
    'REDWOOD': ("غابة سيكويا", _make_tpl_v23("REDWOOD")),
    # v24 templates
    'STATUE_LIBERTY': ("تمثال الحرية", _make_tpl_v24("STATUE_LIBERTY")), 
    'GOLDEN_GATE': ("جسر البوابة الذهبية", _make_tpl_v24("GOLDEN_GATE")), 
    'STONEHENGE': ("ستونهنج", _make_tpl_v24("STONEHENGE")), 
    'PARTHENON': ("البارثينون", _make_tpl_v24("PARTHENON")), 
    'SAINT_BASIL': ("كاتدرائية باسيل", _make_tpl_v24("SAINT_BASIL")), 
    'VOLLEYBALL': ("ملعب طائرة", _make_tpl_v24("VOLLEYBALL")), 
    'MINI_GOLF': ("جولف مصغر", _make_tpl_v24("MINI_GOLF")), 
    'GORILLA': ("غوريلا", _make_tpl_v24("GORILLA")), 
    'CROCODILE': ("تمساح", _make_tpl_v24("CROCODILE")), 
    'JELLYFISH': ("قنديل بحر", _make_tpl_v24("JELLYFISH")), 
    'CORAL_LAGOON': ("بحيرة مرجانية", _make_tpl_v24("CORAL_LAGOON")), 
    'AUTUMN_FOREST': ("غابة خريفية", _make_tpl_v24("AUTUMN_FOREST")),
    # v25 templates
    'MACHU_PICCHU': ('ماتشو بيتشو', _make_tpl_v25('MACHU_PICCHU')),
    'NEUSCHWANSTEIN': ('قلعة نويشفانشتاين', _make_tpl_v25('NEUSCHWANSTEIN')),
    'ANGKOR_WAT': ('معبد أنغكور', _make_tpl_v25('ANGKOR_WAT')),
    'CHICHEN_ITZA': ('هرم تشيتشن إيتزا', _make_tpl_v25('CHICHEN_ITZA')),
    'PISA_TOWER': ('برج بيزا المائل', _make_tpl_v25('PISA_TOWER')),
    'ARC_TRIOMPHE': ('قوس النصر', _make_tpl_v25('ARC_TRIOMPHE')),
    'ICE_HOCKEY': ('هوكي جليد', _make_tpl_v25('ICE_HOCKEY')),
    'BOXING_RING': ('حلبة ملاكمة', _make_tpl_v25('BOXING_RING')),
    'CLIMBING_WALL': ('جدار تسلق', _make_tpl_v25('CLIMBING_WALL')),
    'LASER_TAG': ('ساحة ليزر', _make_tpl_v25('LASER_TAG')),
    'STAND_MIXER': ('عجانة مطبخ', _make_tpl_v25('STAND_MIXER')),
    'SMART_RING': ('خاتم ذكي', _make_tpl_v25('SMART_RING')),
    # v26 templates
    'ALHAMBRA': ('قصر الحمراء', _make_tpl_v26('ALHAMBRA')),
    'BLUE_MOSQUE': ('المسجد الأزرق', _make_tpl_v26('BLUE_MOSQUE')),
    'RIALTO_BRIDGE': ('جسر ريالتو', _make_tpl_v26('RIALTO_BRIDGE')),
    'NOTRE_DAME': ('كاتدرائية نوتردام', _make_tpl_v26('NOTRE_DAME')),
    'BRANDENBURG_GATE': ('بوابة براندنبورغ', _make_tpl_v26('BRANDENBURG_GATE')),
    'ACROPOLIS': ('أكروبوليس أثينا', _make_tpl_v26('ACROPOLIS')),
    'BADMINTON_COURT': ('ملعب ريشة طائرة', _make_tpl_v26('BADMINTON_COURT')),
    'HANDBALL_COURT': ('ملعب كرة يد', _make_tpl_v26('HANDBALL_COURT')),
    'BASEBALL_FIELD': ('ملعب بيسبول', _make_tpl_v26('BASEBALL_FIELD')),
    'RUGBY_FIELD': ('ملعب رجبي', _make_tpl_v26('RUGBY_FIELD')),
    'SMART_LOCK': ('قفل ذكي', _make_tpl_v26('SMART_LOCK')),
    'VIDEO_DOORBELL': ('جرس باب ذكي', _make_tpl_v26('VIDEO_DOORBELL')),    # v27 templates
    'HAGIA_SOPHIA': ('آيا صوفيا', _make_tpl_v27('HAGIA_SOPHIA')),
    'SAGRADA_FAMILIA': ('ساغرادا فاميليا', _make_tpl_v27('SAGRADA_FAMILIA')),
    'BURJ_AL_ARAB': ('برج العرب', _make_tpl_v27('BURJ_AL_ARAB')),
    'TOWER_BRIDGE': ('جسر البرج', _make_tpl_v27('TOWER_BRIDGE')),
    'ITSUKUSHIMA_GATE': ('بوابة إيتسوكوشيما', _make_tpl_v27('ITSUKUSHIMA_GATE')),
    'CHATEAU_CHENONCEAU': ('قصر شينونسو', _make_tpl_v27('CHATEAU_CHENONCEAU')),
    'FENCING_PISTE': ('ميدان مبارزة', _make_tpl_v27('FENCING_PISTE')),
    'SQUASH_COURT': ('ملعب اسكواش', _make_tpl_v27('SQUASH_COURT')),
    'CRICKET_FIELD': ('ملعب كريكت', _make_tpl_v27('CRICKET_FIELD')),
    'SKI_JUMP': ('قفز تزلجي', _make_tpl_v27('SKI_JUMP')),
    'RICE_COOKER': ('طباخة أرز', _make_tpl_v27('RICE_COOKER')),
    'WIRELESS_EARBUDS': ('سماعات لاسلكية', _make_tpl_v27('WIRELESS_EARBUDS')),    # v28 templates
    'BOROBUDUR': ('بوروبودور', _make_tpl_v28('BOROBUDUR')),
    'MONT_SAINT_MICHEL': ('مون سان ميشيل', _make_tpl_v28('MONT_SAINT_MICHEL')),
    'SHEIKH_ZAYED_MOSQUE': ('مسجد الشيخ زايد', _make_tpl_v28('SHEIKH_ZAYED_MOSQUE')),
    'GOLDEN_TEMPLE': ('المعبد الذهبي', _make_tpl_v28('GOLDEN_TEMPLE')),
    'TABLE_MOUNTAIN': ('جبل الطاولة', _make_tpl_v28('TABLE_MOUNTAIN')),
    'VICTORIA_FALLS_BRIDGE': ('جسر شلالات فيكتوريا', _make_tpl_v28('VICTORIA_FALLS_BRIDGE')),
    'CURLING_RINK': ('حلبة كيرلنج', _make_tpl_v28('CURLING_RINK')),
    'LACROSSE_FIELD': ('ملعب لاكروس', _make_tpl_v28('LACROSSE_FIELD')),
    'BEACH_SOCCER': ('كرة قدم شاطئية', _make_tpl_v28('BEACH_SOCCER')),
    'ROWING_COURSE': ('مضمار تجديف', _make_tpl_v28('ROWING_COURSE')),
    'WAFFLE_MAKER': ('صانعة وافل', _make_tpl_v28('WAFFLE_MAKER')),
    'MASSAGE_CHAIR': ('كرسي تدليك', _make_tpl_v28('MASSAGE_CHAIR')),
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
    # v20 materials
    'LAPIS': ("لازورد", lambda: _material(
        "Lapis", (0.10, 0.24, 0.72), 0.10, 0.22)),
    'JADE': ("يشم", lambda: _material(
        "Jade", (0.18, 0.62, 0.44), 0.08, 0.28)),
    'OPAL': ("أوبال", lambda: _material(
        "Opal", (0.88, 0.92, 0.96), 0.18, 0.18)),
    'TOPAZ': ("توباز", lambda: _material(
        "Topaz", (0.96, 0.72, 0.28), 0.15, 0.16)),
    'BASALT': ("بازلت", lambda: _material(
        "Basalt", (0.16, 0.16, 0.18), 0.0, 0.92)),
    'GRANITE': ("جرانيت", lambda: _material(
        "Granite", (0.55, 0.54, 0.56), 0.05, 0.55)),
    'TERRAZZO': ("تيرازو", lambda: _material(
        "Terrazzo", (0.86, 0.82, 0.76), 0.0, 0.42)),
    'CORK': ("فلين", lambda: _material(
        "Cork", (0.78, 0.62, 0.42), 0.0, 0.95)),
    'RATTAN': ("راتان", lambda: _material(
        "Rattan", (0.82, 0.68, 0.44), 0.0, 0.85)),
    'SUEDE': ("شمواه", lambda: _material(
        "Suede", (0.62, 0.46, 0.34), 0.0, 1.0)),
    'GLASS_SMOKE': ("زجاج مدخن", lambda: _material(
        "Glass Smoke", (0.30, 0.34, 0.40), 0.0, 0.08, alpha=0.55)),
    'GLASS_GOLD': ("زجاج ذهبي", lambda: _material(
        "Glass Gold", (0.96, 0.80, 0.42), 0.10, 0.10, alpha=0.55)),
    'NEON_GREEN': ("نيون أخضر", lambda: _material(
        "Neon Green", (0.30, 1.0, 0.45), 0.0, 0.4,
        emission=(0.22, 1.0, 0.38), emission_strength=3.0)),
    'GLOW_BLUE': ("توهج أزرق", lambda: _material(
        "Glow Blue", (0.45, 0.75, 1.0), 0.1, 0.4,
        emission=(0.30, 0.65, 1.0), emission_strength=2.2)),
    'ICE_CRYSTAL': ("كريستال ثلجي", lambda: _material(
        "Ice Crystal", (0.78, 0.92, 1.0), 0.05, 0.12, alpha=0.72)),
    'SAND_GOLD': ("رمل ذهبي", lambda: _material(
        "Sand Gold", (0.92, 0.76, 0.48), 0.35, 0.65)),
    # v21 materials
    'MOONSTONE': ("حجر قمر", lambda: _material(
        "Moonstone", (0.88, 0.90, 0.96), 0.25, 0.20)),
    'AQUAMARINE': ("أكوامارين", lambda: _material(
        "Aquamarine", (0.45, 0.85, 0.88), 0.12, 0.15)),
    'PERIDOT': ("زبرجد", lambda: _material(
        "Peridot", (0.62, 0.85, 0.35), 0.12, 0.16)),
    'ONYX': ("عقيق أسود", lambda: _material(
        "Onyx", (0.09, 0.09, 0.11), 0.20, 0.22)),
    'CARRARA': ("رخام كارارا", lambda: _material(
        "Carrara Marble", (0.95, 0.94, 0.92), 0.0, 0.22)),
    'SLATE': ("حجر أردواز", lambda: _material(
        "Slate Stone", (0.36, 0.42, 0.50), 0.05, 0.82)),
    'TEAK': ("خشب ساج", lambda: _material(
        "Teak Wood", (0.62, 0.45, 0.28), 0.0, 0.66)),
    'EBONY': ("خشب أبنوس", lambda: _material(
        "Ebony Wood", (0.16, 0.12, 0.10), 0.0, 0.52)),
    'NUBUCK': ("جلد نوبوك", lambda: _material(
        "Nubuck Leather", (0.72, 0.58, 0.44), 0.0, 0.97)),
    'METAL_PURPLE': ("معدن بنفسجي", lambda: _material(
        "Purple Metal", (0.55, 0.38, 0.88), 0.95, 0.30)),
    'METAL_TEAL': ("معدن فيروزي", lambda: _material(
        "Teal Metal", (0.18, 0.68, 0.70), 0.95, 0.30)),
    'GLASS_PINK': ("زجاج وردي", lambda: _material(
        "Pink Glass", (0.96, 0.65, 0.78), 0.0, 0.08, alpha=0.48)),
    'GLASS_TEAL': ("زجاج فيروزي", lambda: _material(
        "Teal Glass", (0.30, 0.82, 0.82), 0.0, 0.08, alpha=0.48)),
    'NEON_LIME': ("نيون ليموني", lambda: _material(
        "Neon Lime", (0.68, 1.0, 0.35), 0.0, 0.4,
        emission=(0.58, 0.98, 0.25), emission_strength=3.0)),
    'GLOW_PINK': ("توهج وردي", lambda: _material(
        "Glow Pink", (1.0, 0.62, 0.80), 0.0, 0.55,
        emission=(1.0, 0.52, 0.72), emission_strength=2.2)),
    'NILE_CLAY': ("طين النيل", lambda: _material(
        "Nile Clay", (0.52, 0.38, 0.28), 0.0, 0.94)),
    # v22 materials
    'LABRADORITE': ("لابرادوريت", lambda: _material(
        "Labradorite", (0.32, 0.42, 0.58), 0.35, 0.22)),
    'MORGANITE': ("مورغانيت", lambda: _material(
        "Morganite", (0.97, 0.76, 0.72), 0.12, 0.16)),
    'MALACHITE': ("ملاكيت", lambda: _material(
        "Malachite", (0.16, 0.58, 0.38), 0.10, 0.30)),
    'ZELLIGE_TEAL': ("زليج فيروزي", lambda: _material(
        "Zellige Teal", (0.16, 0.62, 0.64), 0.05, 0.24)),
    'PAPYRUS': ("بردي", lambda: _material(
        "Papyrus", (0.90, 0.82, 0.62), 0.0, 0.94)),
    'VELVET_TEAL': ("مخمل فيروزي", lambda: _material(
        "Velvet Teal", (0.12, 0.48, 0.52), 0.0, 0.98)),
    'SATIN_GOLD': ("ساتان ذهبي", lambda: _material(
        "Satin Gold", (0.92, 0.74, 0.42), 0.25, 0.38)),
    'METAL_PINK': ("معدن وردي", lambda: _material(
        "Pink Metal", (0.95, 0.55, 0.68), 0.95, 0.30)),
    'GLASS_VIOLET': ("زجاج بنفسجي", lambda: _material(
        "Violet Glass", (0.62, 0.48, 0.95), 0.0, 0.08, alpha=0.48)),
    'NEON_MAGENTA': ("نيون ماجنتا", lambda: _material(
        "Neon Magenta", (1.0, 0.30, 0.85), 0.0, 0.4,
        emission=(0.98, 0.22, 0.78), emission_strength=3.0)),
    'GLOW_AMBER': ("توهج كهرماني", lambda: _material(
        "Amber Glow", (1.0, 0.72, 0.32), 0.0, 0.55,
        emission=(1.0, 0.64, 0.24), emission_strength=2.2)),
    'CHERRY_WOOD': ("خشب كرز", lambda: _material(
        "Cherry Wood", (0.55, 0.30, 0.20), 0.0, 0.58)),
    'BIRCH_WOOD': ("خشب بتولا", lambda: _material(
        "Birch Wood", (0.88, 0.78, 0.60), 0.0, 0.66)),
    'TERRACOTTA_TILE': ("بلاط طيني", lambda: _material(
        "Terracotta Tile", (0.76, 0.44, 0.32), 0.0, 0.78)),
    'PEARL_PINK': ("لؤلؤ وردي", lambda: _material(
        "Pink Pearl", (0.97, 0.84, 0.86), 0.30, 0.20)),
    'SALT_CRYSTAL': ("كريستال ملحي", lambda: _material(
        "Salt Crystal", (0.96, 0.95, 0.92), 0.08, 0.30, alpha=0.9)),
    # v23 materials
    'AQUAMARINE2': ("أكوامارين عميق", lambda: _material(
        "Aquamarine2", (0.3, 0.88, 0.82), 0.1, 0.18)),
    'MOONSTONE2': ("حجر قمر وردي", lambda: _material(
        "Moonstone2", (0.96, 0.86, 0.88), 0.22, 0.24)),
    'OBSIDIAN': ("سبج أسود", lambda: _material(
        "Obsidian", (0.08, 0.08, 0.12), 0.25, 0.14)),
    'CARNELIAN': ("عقيق أحمر", lambda: _material(
        "Carnelian", (0.82, 0.3, 0.18), 0.1, 0.24)),
    'SAPPHIRE': ("ياقوت أزرق", lambda: _material(
        "Sapphire", (0.12, 0.28, 0.88), 0.18, 0.14)),
    'RUBY': ("ياقوت أحمر", lambda: _material(
        "Ruby", (0.86, 0.1, 0.24), 0.18, 0.14)),
    'BRONZE': ("برونز", lambda: _material(
        "Bronze", (0.62, 0.42, 0.24), 0.95, 0.36)),
    'TITANIUM': ("تيتانيوم", lambda: _material(
        "Titanium", (0.62, 0.64, 0.68), 1.0, 0.3)),
    'EBONY_WOOD': ("خشب أبنوس", lambda: _material(
        "Ebony_Wood", (0.16, 0.12, 0.1), 0.0, 0.62)),
    'MAPLE_WOOD': ("خشب قيقب", lambda: _material(
        "Maple_Wood", (0.88, 0.72, 0.5), 0.0, 0.64)),
    'DENIM': ("جينز", lambda: _material(
        "Denim", (0.22, 0.34, 0.62), 0.0, 0.96)),
    'LEATHER_TAN': ("جلد طبيعي", lambda: _material(
        "Leather_Tan", (0.66, 0.44, 0.28), 0.0, 0.72)),
    'GLASS_AMBER': ("زجاج كهرماني", lambda: _material(
        "Glass_Amber", (0.96, 0.68, 0.28), 0.05, 0.1, alpha=0.52)),
    'NEON_TEAL': ("نيون فيروزي", lambda: _material(
        "Neon_Teal", (0.2, 0.96, 0.88), 0.0, 0.4,
        emission=(0.2, 0.96, 0.88), emission_strength=2.4)),
    'GLOW_VIOLET': ("توهج بنفسجي", lambda: _material(
        "Glow_Violet", (0.72, 0.48, 1.0), 0.1, 0.45,
        emission=(0.72, 0.48, 1.0), emission_strength=2.4)),
    'AURORA_GLOW': ("توهج شفق", lambda: _material(
        "Aurora_Glow", (0.42, 0.96, 0.72), 0.1, 0.45,
        emission=(0.42, 0.96, 0.72), emission_strength=2.4)),
    # v24 materials
    'AMBER_GEM2': ("كهرمان ذهبي", lambda: _material(
        "Amber_Gem2", (0.96, 0.68, 0.28), 0.12, 0.2)),
    'JADE_DEEP2': ("يشم عميق", lambda: _material(
        "Jade_Deep2", (0.16, 0.58, 0.42), 0.1, 0.24)),
    'QUARTZ_ROSE2': ("كوارتز وردي", lambda: _material(
        "Quartz_Rose2", (0.96, 0.78, 0.82), 0.12, 0.18)),
    'ONYX_DEEP2': ("عقيق أسود عميق", lambda: _material(
        "Onyx_Deep2", (0.1, 0.1, 0.13), 0.25, 0.16)),
    'TURQUOISE_DEEP2': ("فيروز عميق", lambda: _material(
        "Turquoise_Deep2", (0.16, 0.68, 0.66), 0.08, 0.28)),
    'MARBLE_BLUE2': ("رخام أزرق", lambda: _material(
        "Marble_Blue2", (0.55, 0.68, 0.88), 0.0, 0.24)),
    'WALNUT_DEEP2': ("جوز داكن", lambda: _material(
        "Walnut_Deep2", (0.42, 0.28, 0.18), 0.0, 0.6)),
    'VELVET_EMERALD2': ("مخمل زمردي", lambda: _material(
        "Velvet_Emerald2", (0.14, 0.48, 0.36), 0.0, 0.98)),
    'SATIN_SKY2': ("ساتان سماوي", lambda: _material(
        "Satin_Sky2", (0.62, 0.82, 0.98), 0.18, 0.36)),
    'DENIM_LIGHT2': ("جينز فاتح", lambda: _material(
        "Denim_Light2", (0.45, 0.62, 0.88), 0.0, 0.96)),
    'BRONZE_ROSE2': ("برونز وردي", lambda: _material(
        "Bronze_Rose2", (0.88, 0.6, 0.46), 0.95, 0.3)),
    'MINT_METAL2': ("معدن نعناعي", lambda: _material(
        "Mint_Metal2", (0.55, 0.92, 0.76), 0.95, 0.28)),
    'GLASS_LILAC2': ("زجاج ليلكي", lambda: _material(
        "Glass_Lilac2", (0.82, 0.72, 0.98), 0.05, 0.1, alpha=0.52)),
    'NEON_LILAC2': ("نيون ليلكي", lambda: _material(
        "Neon_Lilac2", (0.82, 0.62, 1.0), 0.0, 0.4, emission=(0.82, 0.62, 1.0), emission_strength=2.4)),
    'NEON_AMBER2': ("نيون كهرماني", lambda: _material(
        "Neon_Amber2", (1.0, 0.72, 0.3), 0.0, 0.4, emission=(1.0, 0.72, 0.3), emission_strength=2.4)),
    'CERAMIC_SKY2': ("سيراميك سماوي", lambda: _material(
        "Ceramic_Sky2", (0.62, 0.82, 0.98), 0.0, 0.22)),
    # v25 materials
    'OPAL_WHITE2': ('أوبال أبيض', lambda: _material(
        'Opal_White', (0.95, 0.93, 0.9), 0.12, 0.2)),
    'LAPIS_ROYAL2': ('لازورد ملكي', lambda: _material(
        'Lapis_Royal', (0.16, 0.28, 0.72), 0.12, 0.2)),
    'GARNET_RED2': ('عقيق أحمر غامق', lambda: _material(
        'Garnet_Red', (0.62, 0.14, 0.22), 0.12, 0.2)),
    'PERIDOT_GREEN2': ('زبرجد أخضر', lambda: _material(
        'Peridot_Green', (0.62, 0.85, 0.35), 0.12, 0.2)),
    'MARBLE_GOLD_VEIN2': ('رخام بعروق ذهبية', lambda: _material(
        'Marble_Gold_Vein', (0.94, 0.91, 0.85), 0.0, 0.55)),
    'GRANITE_ROSE2': ('جرانيت وردي', lambda: _material(
        'Granite_Rose', (0.85, 0.62, 0.6), 0.0, 0.55)),
    'SANDSTONE_RED2': ('حجر رملي أحمر', lambda: _material(
        'Sandstone_Red', (0.82, 0.52, 0.38), 0.0, 0.55)),
    'EBONY_POLISHED2': ('خشب أبنوس', lambda: _material(
        'Ebony_Polished', (0.16, 0.12, 0.1), 0.0, 0.62)),
    'TEAK_WOOD2': ('خشب ساج', lambda: _material(
        'Teak_Wood', (0.72, 0.52, 0.32), 0.0, 0.62)),
    'VELVET_BURGUNDY2': ('مخمل عنابي', lambda: _material(
        'Velvet_Burgundy', (0.48, 0.14, 0.24), 0.0, 0.97)),
    'LINEN_SAND2': ('كتان رملي', lambda: _material(
        'Linen_Sand', (0.88, 0.8, 0.66), 0.0, 0.97)),
    'SATIN_EMERALD2': ('ساتان زمردي', lambda: _material(
        'Satin_Emerald', (0.16, 0.62, 0.45), 0.0, 0.97)),
    'METAL_TITANIUM2': ('تيتانيوم', lambda: _material(
        'Metal_Titanium', (0.62, 0.65, 0.7), 0.95, 0.3)),
    'METAL_CHAMPAGNE2': ('معدن شمبين', lambda: _material(
        'Metal_Champagne', (0.88, 0.74, 0.52), 0.95, 0.3)),
    'GLASS_AMBER_DEEP2': ('زجاج كهرماني', lambda: _material(
        'Glass_Amber_Deep', (0.96, 0.7, 0.32), 0.0, 0.08, alpha=0.48)),
    'GLASS_SMOKE_DARK2': ('زجاج مدخن', lambda: _material(
        'Glass_Smoke_Dark', (0.35, 0.38, 0.45), 0.0, 0.08, alpha=0.48)),
    # v26 materials
    'SAPPHIRE_DEEP2': ('ياقوت أزرق عميق', lambda: _material(
        'Sapphire_Deep', (0.14, 0.28, 0.82), 0.12, 0.2)),
    'EMERALD_BRIGHT2': ('زمرد مشرق', lambda: _material(
        'Emerald_Bright', (0.12, 0.78, 0.45), 0.12, 0.2)),
    'RUBY_BRIGHT2': ('ياقوت أحمر مشرق', lambda: _material(
        'Ruby_Bright', (0.85, 0.16, 0.28), 0.12, 0.2)),
    'TOPAZ_BLUE2': ('توباز أزرق', lambda: _material(
        'Topaz_Blue', (0.42, 0.78, 0.98), 0.12, 0.2)),
    'MARBLE_BLACK_GOLD2': ('رخام أسود ذهبي', lambda: _material(
        'Marble_Black_Gold', (0.14, 0.14, 0.17), 0.0, 0.55)),
    'BASALT_POLISHED2': ('بازلت مصقول', lambda: _material(
        'Basalt_Polished', (0.28, 0.29, 0.33), 0.0, 0.55)),
    'QUARTZITE_WHITE2': ('كوارتزيت أبيض', lambda: _material(
        'Quartzite_White', (0.92, 0.91, 0.88), 0.0, 0.55)),
    'CEDAR_WOOD2': ('خشب أرز', lambda: _material(
        'Cedar_Wood', (0.68, 0.45, 0.3), 0.0, 0.62)),
    'BIRCH_PALE2': ('خشب بتولا', lambda: _material(
        'Birch_Pale', (0.9, 0.82, 0.68), 0.0, 0.62)),
    'VELVET_SAPPHIRE2': ('مخمل ياقوتي', lambda: _material(
        'Velvet_Sapphire', (0.16, 0.28, 0.62), 0.0, 0.97)),
    'WOOL_GREY2': ('صوف رمادي', lambda: _material(
        'Wool_Grey', (0.62, 0.63, 0.66), 0.0, 0.97)),
    'SATIN_GOLD_BRIGHT2': ('ساتان ذهبي', lambda: _material(
        'Satin_Gold_Bright', (0.94, 0.78, 0.45), 0.0, 0.97)),
    'METAL_GUNMETAL2': ('معدن داكن', lambda: _material(
        'Metal_Gunmetal', (0.32, 0.35, 0.42), 0.95, 0.3)),
    'METAL_COPPER_BRIGHT2': ('نحاس مشرق', lambda: _material(
        'Metal_Copper_Bright', (0.92, 0.52, 0.32), 0.95, 0.3)),
    'GLASS_EMERALD2': ('زجاج زمردي', lambda: _material(
        'Glass_Emerald', (0.3, 0.85, 0.58), 0.0, 0.08, alpha=0.48)),
    'GLASS_RUBY2': ('زجاج ياقوتي', lambda: _material(
        'Glass_Ruby', (0.88, 0.3, 0.42), 0.0, 0.08, alpha=0.48)),    # v27 materials
    'AMETHYST_DEEP2': ('جمشت عميق', lambda: _material(
        'Amethyst_Deep', (0.55, 0.35, 0.9), 0.12, 0.2)),
    'CITRINE_BRIGHT2': ('سترين ذهبي', lambda: _material(
        'Citrine_Bright', (0.98, 0.75, 0.3), 0.12, 0.2)),
    'AQUAMARINE_CLEAR2': ('أكوامارين', lambda: _material(
        'Aquamarine_Clear', (0.45, 0.9, 0.85), 0.12, 0.2)),
    'GARNET_DEEP2': ('عقيق أحمر', lambda: _material(
        'Garnet_Deep', (0.65, 0.12, 0.2), 0.12, 0.2)),
    'MARBLE_FOREST2': ('رخام أخضر', lambda: _material(
        'Marble_Forest', (0.35, 0.6, 0.5), 0.0, 0.55)),
    'TRAVERTINE_CREAM2': ('ترافرتين', lambda: _material(
        'Travertine_Cream', (0.9, 0.84, 0.72), 0.0, 0.55)),
    'SLATE_BLUE2': ('أردواز أزرق', lambda: _material(
        'Slate_Blue', (0.4, 0.5, 0.62), 0.0, 0.55)),
    'WALNUT_WOOD2': ('خشب جوز', lambda: _material(
        'Walnut_Wood', (0.45, 0.3, 0.2), 0.0, 0.62)),
    'TEAK_GOLDEN2': ('خشب ساج', lambda: _material(
        'Teak_Golden', (0.7, 0.5, 0.3), 0.0, 0.62)),
    'VELVET_PINE2': ('مخمل زمردي', lambda: _material(
        'Velvet_Pine', (0.15, 0.5, 0.35), 0.0, 0.97)),
    'LINEN_DUNE2': ('كتان رملي', lambda: _material(
        'Linen_Dune', (0.9, 0.85, 0.72), 0.0, 0.97)),
    'SILK_ROSE2': ('حرير وردي', lambda: _material(
        'Silk_Rose', (0.95, 0.7, 0.75), 0.0, 0.97)),
    'METAL_BRONZE2': ('برونز', lambda: _material(
        'Metal_Bronze', (0.75, 0.5, 0.3), 0.95, 0.3)),
    'METAL_PEWTER2': ('بيوتر', lambda: _material(
        'Metal_Pewter', (0.7, 0.72, 0.75), 0.95, 0.3)),
    'GLASS_LAGOON2': ('زجاج مائي', lambda: _material(
        'Glass_Lagoon', (0.45, 0.9, 0.88), 0.0, 0.08, alpha=0.48)),
    'GLASS_AMETHYST2': ('زجاج بنفسجي', lambda: _material(
        'Glass_Amethyst', (0.68, 0.5, 0.95), 0.0, 0.08, alpha=0.48)),    # v28 materials
    'OPAL_MILK2': ('أوبال أبيض', lambda: _material(
        'Opal_Milk', (0.94, 0.92, 0.95), 0.12, 0.2)),
    'MOONSTONE_BLUE2': ('حجر قمر', lambda: _material(
        'Moonstone_Blue', (0.85, 0.88, 0.95), 0.12, 0.2)),
    'TURQUOISE_OCEAN2': ('فيروز عميق', lambda: _material(
        'Turquoise_Ocean', (0.2, 0.75, 0.72), 0.12, 0.2)),
    'CORAL_GEM2': ('مرجان', lambda: _material(
        'Coral_Gem', (0.97, 0.55, 0.45), 0.12, 0.2)),
    'MARBLE_SKY2': ('رخام أزرق', lambda: _material(
        'Marble_Sky', (0.45, 0.62, 0.85), 0.0, 0.55)),
    'GRANITE_BLUSH2': ('جرانيت وردي', lambda: _material(
        'Granite_Blush', (0.82, 0.68, 0.66), 0.0, 0.55)),
    'SANDSTONE_RUST2': ('حجر رملي أحمر', lambda: _material(
        'Sandstone_Rust', (0.82, 0.52, 0.4), 0.0, 0.55)),
    'MAHOGANY_WOOD2': ('خشب ماهوجني', lambda: _material(
        'Mahogany_Wood', (0.52, 0.28, 0.2), 0.0, 0.62)),
    'PINE_WOOD2': ('خشب صنوبر', lambda: _material(
        'Pine_Wood', (0.88, 0.74, 0.52), 0.0, 0.62)),
    'VELVET_RUBY2': ('مخمل ياقوتي', lambda: _material(
        'Velvet_Ruby', (0.62, 0.16, 0.28), 0.0, 0.97)),
    'CASHMERE_GREY2': ('كشمير رمادي', lambda: _material(
        'Cashmere_Grey', (0.78, 0.78, 0.8), 0.0, 0.97)),
    'SATIN_IVORY2': ('ساتان عاجي', lambda: _material(
        'Satin_Ivory', (0.96, 0.92, 0.84), 0.0, 0.97)),
    'METAL_BRASS2': ('نحاس أصفر', lambda: _material(
        'Metal_Brass', (0.85, 0.68, 0.35), 0.95, 0.3)),
    'METAL_NICKEL2': ('نيكل', lambda: _material(
        'Metal_Nickel', (0.8, 0.82, 0.85), 0.95, 0.3)),
    'GLASS_ROSE2': ('زجاج وردي', lambda: _material(
        'Glass_Rose', (0.97, 0.7, 0.78), 0.0, 0.08, alpha=0.48)),
    'GLASS_SEAFOAM2': ('زجاج نعناعي', lambda: _material(
        'Glass_Seafoam', (0.68, 0.97, 0.85), 0.0, 0.08, alpha=0.48)),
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



def _rig_nile_dawn():
    _light("NileSun", 'SUN', (7, -3, 4), 3.6, color=(1, 0.72, 0.48),
           rotation=(1.15, 0.25, 1.0))
    _light("NileFill", 'AREA', (-4, -4, 4), 300, color=(0.62, 0.80, 1.0),
           size=4)
    _world((0.96, 0.76, 0.58), 0.75)


def _rig_cairo_noon():
    _light("CairoSun", 'SUN', (4, -3, 12), 4.3, color=(1, 0.97, 0.90),
           rotation=(0.55, 0.2, 0.55))
    _light("SandBounce", 'AREA', (-4, -3, 3), 260,
           color=(1, 0.90, 0.74), size=4)
    _world((0.52, 0.72, 0.96), 0.95)


def _rig_alex_sea():
    _light("SeaSun", 'SUN', (6, -4, 9), 3.9, color=(0.92, 0.99, 1.0),
           rotation=(0.85, 0.25, 0.65))
    _light("SeaGlow", 'AREA', (-4, -4, 4), 380, color=(0.45, 0.85, 0.95),
           size=5)
    _world((0.42, 0.74, 0.94), 0.9)


def _rig_desert_dusk():
    _light("DuskSun", 'SUN', (7, -2, 2.5), 3.3, color=(1, 0.58, 0.34),
           rotation=(1.25, 0.3, 1.15))
    _light("DuskFill", 'AREA', (-4, -4, 4), 200, color=(0.55, 0.62, 0.95),
           size=4)
    _world((0.92, 0.62, 0.44), 0.7)


def _rig_market_lanterns():
    _light("LanternKey", 'POINT', (2.5, -2.5, 3.2), 520,
           color=(1, 0.76, 0.44), size=1)
    _light("LanternFill", 'POINT', (-2.8, -1.5, 2.8), 380,
           color=(1, 0.70, 0.40), size=1)
    _light("MarketRim", 'AREA', (0, 3.5, 4), 320, color=(1, 0.85, 0.62),
           size=3)
    _world((0.22, 0.16, 0.12), 0.65)


def _rig_mosque_gold():
    _light("MosqueSun", 'SUN', (6, -4, 8), 3.8, color=(1, 0.88, 0.66),
           rotation=(0.95, 0.25, 0.7))
    _light("GoldRim", 'AREA', (-4, 3, 5), 520, color=(1, 0.82, 0.52),
           size=3)
    _world((0.62, 0.70, 0.88), 0.8)


def _rig_reef_glow():
    _light("ReefSun", 'SUN', (4, -3, 11), 3.4, color=(0.65, 0.95, 1.0),
           rotation=(0.6, 0.2, 0.6))
    _light("CoralGlow", 'AREA', (-4, -3, 3.5), 460,
           color=(1, 0.62, 0.58), size=4)
    _world((0.10, 0.48, 0.68), 0.88)


def _rig_bamboo_mist():
    _light("BambooSun", 'SUN', (5, -4, 10), 3.2, color=(0.88, 1.0, 0.84),
           rotation=(0.8, 0.25, 0.6))
    _light("MistFill", 'AREA', (-4, -3, 4), 340, color=(0.78, 0.94, 0.82),
           size=5)
    _world((0.62, 0.82, 0.68), 0.82)


def _rig_ice_cave():
    _light("IceKey", 'AREA', (4, -4, 6), 640, color=(0.72, 0.90, 1.0),
           size=4)
    _light("IceRim", 'AREA', (-4, 3, 5), 520, color=(0.45, 0.75, 1.0),
           size=3.5)
    _world((0.16, 0.32, 0.52), 0.85)


def _rig_game_arcade():
    _light("ArcadePink", 'AREA', (-4, -3, 5), 620, color=(1, 0.35, 0.80),
           size=3)
    _light("ArcadeCyan", 'AREA', (4, -3, 5), 620, color=(0.25, 0.85, 1.0),
           size=3)
    _light("ArcadeTop", 'AREA', (0, 0, 7), 420, color=(0.85, 0.80, 1.0),
           size=4)
    _world((0.05, 0.04, 0.14), 0.75)



# v21 lighting rigs
def _rig_abu_simbel():
    _light("AbuSun", 'SUN', (7, -3, 6), 4.2, color=(1, 0.82, 0.52),
           rotation=(1.05, 0.3, 0.9))
    _light("AbuFill", 'AREA', (-4, -3.5, 4), 260, color=(1, 0.88, 0.70),
           size=4)
    _world((0.70, 0.60, 0.50), 0.75)


def _rig_qaitbay_sea():
    _light("QaitbaySun", 'SUN', (6, -4, 10), 3.9, color=(1, 0.96, 0.88),
           rotation=(0.85, 0.25, 0.65))
    _light("SeaBounce", 'AREA', (-4.5, -3.5, 4), 340,
           color=(0.65, 0.86, 1.0), size=5)
    _world((0.48, 0.68, 0.92), 0.9)


def _rig_dubai_night():
    _light("DubaiBlue", 'AREA', (4.5, -3.5, 5.5), 680,
           color=(0.55, 0.80, 1.0), size=3.5)
    _light("DubaiGold", 'AREA', (-4.5, -2.5, 4), 560,
           color=(1.0, 0.78, 0.42), size=3.5)
    _world((0.05, 0.08, 0.18), 0.8)


def _rig_cinema_home():
    _light("CinemaScreen", 'AREA', (0, 4.5, 4.5), 760,
           color=(0.55, 0.75, 1.0), size=4)
    _light("CinemaWarm", 'POINT', (3.5, -3, 2.4), 190,
           color=(1, 0.80, 0.55), size=1)
    _world((0.06, 0.07, 0.14), 0.65)


def _rig_flower_shop():
    _light("FlowerKey", 'AREA', (3.5, -4, 5.5), 820,
           color=(1, 0.94, 0.88), size=4.5)
    _light("FlowerFill", 'AREA', (-4.5, -2.5, 4), 360,
           color=(0.92, 0.98, 0.90), size=4)
    _world((0.80, 0.76, 0.72), 0.68)


def _rig_stadium_night():
    _light("StadiumL", 'SPOT', (6, -6, 9), 1900, color=(1, 0.98, 0.94),
           size=2, rotation=(0.65, 0.3, 0.6))
    _light("StadiumR", 'SPOT', (-6, -6, 9), 1900, color=(1, 0.98, 0.94),
           size=2, rotation=(0.65, -0.3, -0.6))
    _world((0.06, 0.09, 0.18), 0.8)


def _rig_bowling_neon():
    _light("BowlingCyan", 'AREA', (4.5, -3.5, 5), 620,
           color=(0.30, 0.85, 1.0), size=3.5)
    _light("BowlingPink", 'AREA', (-4.5, -2.5, 4), 560,
           color=(1.0, 0.42, 0.82), size=3.5)
    _world((0.07, 0.06, 0.16), 0.78)


def _rig_savanna_gold():
    _light("SavannaSun", 'SUN', (8, -3, 5), 4.0, color=(1, 0.76, 0.46),
           rotation=(1.1, 0.3, 1.0))
    _light("SavannaFill", 'AREA', (-4.5, -3.5, 4), 250,
           color=(1, 0.86, 0.66), size=4)
    _world((0.76, 0.60, 0.42), 0.82)


def _rig_lavender_dusk():
    _light("LavenderSun", 'SUN', (7, -2, 3.6), 3.4, color=(1, 0.68, 0.50),
           rotation=(1.2, 0.3, 1.1))
    _light("LavenderFill", 'AREA', (-4.5, -3.5, 4), 280,
           color=(0.72, 0.62, 0.98), size=4)
    _world((0.52, 0.44, 0.68), 0.75)


def _rig_glacier_day():
    _light("GlacierSun", 'SUN', (6, -4, 11), 3.7, color=(0.96, 0.98, 1.0),
           rotation=(0.75, 0.25, 0.6))
    _light("GlacierFill", 'AREA', (-5, -4, 5), 440,
           color=(0.80, 0.92, 1.0), size=6)
    _world((0.72, 0.84, 0.96), 0.95)


# v22 lighting rigs
def _rig_hatshepsut_dawn():
    _light("HatSun", 'SUN', (7, -2, 5), 4.0, color=(1, 0.78, 0.56),
           rotation=(1.05, 0.3, 0.9))
    _light("HatFill", 'AREA', (-4, -3.5, 4), 260, color=(0.82, 0.76, 0.95),
           size=4)
    _world((0.76, 0.62, 0.58), 0.72)


def _rig_paris_dusk():
    _light("ParisSun", 'SUN', (7, -2, 3.4), 3.2, color=(1, 0.70, 0.50),
           rotation=(1.15, 0.3, 1.0))
    _light("ParisLamp", 'POINT', (3.5, -3, 2.6), 300, color=(1, 0.82, 0.52),
           size=1)
    _world((0.42, 0.42, 0.66), 0.75)


def _rig_photo_studio():
    _light("StudioKey", 'AREA', (4.5, -3.5, 5.5), 950, size=4)
    _light("StudioFill", 'AREA', (-4.5, -3, 4.5), 650,
           color=(0.92, 0.96, 1.0), size=4)
    _world((0.08, 0.08, 0.11), 0.65)


def _rig_fair_night():
    _light("FairPink", 'AREA', (4.5, -3.5, 5.5), 680,
           color=(1.0, 0.62, 0.72), size=3.5)
    _light("FairBlue", 'AREA', (-4.5, -2.5, 4.5), 620,
           color=(0.45, 0.78, 1.0), size=3.5)
    _world((0.06, 0.08, 0.20), 0.82)


def _rig_cherry_spring():
    _light("CherrySun", 'SUN', (7, -4, 10), 3.7, color=(1, 0.92, 0.86),
           rotation=(0.85, 0.3, 0.65))
    _light("CherryFill", 'AREA', (-5, -4, 5), 360, color=(0.98, 0.86, 0.92),
           size=5)
    _world((0.80, 0.76, 0.82), 0.85)


def _rig_cactus_sunset():
    _light("CactusSun", 'SUN', (7, -2, 3.0), 3.8, color=(1, 0.62, 0.38),
           rotation=(1.2, 0.3, 1.1))
    _light("CactusFill", 'AREA', (-4.5, -3.5, 4), 240,
           color=(0.82, 0.68, 0.88), size=4)
    _world((0.78, 0.52, 0.42), 0.78)


def _rig_salt_mirror():
    _light("SaltSun", 'SUN', (6, -4, 12), 4.0, color=(1, 0.97, 0.92),
           rotation=(0.75, 0.25, 0.6))
    _light("SaltFill", 'AREA', (-5, -4, 4), 420, color=(0.88, 0.94, 1.0),
           size=6)
    _world((0.80, 0.84, 0.92), 0.95)


def _rig_tulip_sun():
    _light("TulipSun", 'SUN', (7, -4, 12), 4.0, color=(1, 0.94, 0.82),
           rotation=(0.8, 0.25, 0.65))
    _light("TulipFill", 'AREA', (-5, -4, 5), 340, size=5)
    _world((0.58, 0.72, 0.90), 0.92)


def _rig_olive_gold():
    _light("OliveSun", 'SUN', (8, -3, 7), 4.0, color=(1, 0.86, 0.58),
           rotation=(0.95, 0.3, 0.85))
    _light("OliveFill", 'AREA', (-5, -4, 4.5), 300,
           color=(0.92, 0.96, 0.82), size=5)
    _world((0.72, 0.66, 0.50), 0.85)


def _rig_clinic_soft():
    _light("ClinicKey", 'AREA', (0, -2, 7), 860, size=5.5)
    _light("ClinicFill", 'AREA', (4.5, -3, 4), 360,
           color=(0.88, 0.94, 1.0), size=4)
    _world((0.80, 0.84, 0.90), 0.68)



# v23 lighting rigs
def _rig_luxor_gold():
    _light("Luxor_GoldKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.8, 0.48), size=4)
    _light("Luxor_GoldFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.68, 0.44), 0.82)

def _rig_aurora_night():
    _light("Aurora_NightKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.45, 0.98, 0.72), size=4)
    _light("Aurora_NightFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.08, 0.2, 0.34), 0.82)

def _rig_volcano_dusk():
    _light("Volcano_DuskKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.52, 0.3), size=4)
    _light("Volcano_DuskFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.42, 0.3, 0.38), 0.82)

def _rig_fjord_day():
    _light("Fjord_DayKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 0.96, 1.0), size=4)
    _light("Fjord_DayFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.48, 0.7, 0.92), 0.82)

def _rig_restaurant_warm():
    _light("Restaurant_WarmKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.82, 0.58), size=4)
    _light("Restaurant_WarmFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.34, 0.24, 0.18), 0.82)

def _rig_hotel_elegant():
    _light("Hotel_ElegantKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.9, 0.72), size=4)
    _light("Hotel_ElegantFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.58, 0.54, 0.48), 0.82)

def _rig_arena_sun():
    _light("Arena_SunKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.94, 0.82), size=4)
    _light("Arena_SunFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.62, 0.74, 0.94), 0.82)

def _rig_savanna_noon():
    _light("Savanna_NoonKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(1, 0.92, 0.72), size=4)
    _light("Savanna_NoonFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.86, 0.76, 0.52), 0.82)

def _rig_ocean_deep():
    _light("Ocean_DeepKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.45, 0.85, 1.0), size=4)
    _light("Ocean_DeepFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.1, 0.34, 0.58), 0.82)

def _rig_redwood_shade():
    _light("Redwood_ShadeKey", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 1.0, 0.78), size=4)
    _light("Redwood_ShadeFill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.3, 0.5, 0.34), 0.82)

# v24 lighting rigs
def _rig_liberty_dawn():
    _light("liberty_dawn_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.62, 0.82, 0.78), size=4)
    _light("liberty_dawn_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.62, 0.82, 0.78), 0.82)

def _rig_golden_gate_fog():
    _light("golden_gate_fog_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.88, 0.62, 0.48), size=4)
    _light("golden_gate_fog_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.62, 0.48), 0.82)

def _rig_stonehenge_dusk():
    _light("stonehenge_dusk_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.62, 0.52), size=4)
    _light("stonehenge_dusk_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.62, 0.52), 0.82)

def _rig_parthenon_sun():
    _light("parthenon_sun_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.88, 0.8, 0.62), size=4)
    _light("parthenon_sun_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.8, 0.62), 0.82)

def _rig_basil_color():
    _light("basil_color_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.66, 0.82), size=4)
    _light("basil_color_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.66, 0.82), 0.82)

def _rig_dance_stage():
    _light("dance_stage_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.85, 0.55, 0.85), size=4)
    _light("dance_stage_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.85, 0.55, 0.85), 0.82)

def _rig_lagoon_glow():
    _light("lagoon_glow_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.42, 0.82, 0.88), size=4)
    _light("lagoon_glow_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.42, 0.82, 0.88), 0.82)

def _rig_misty_peaks():
    _light("misty_peaks_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.8, 0.9), size=4)
    _light("misty_peaks_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.8, 0.9), 0.82)

def _rig_autumn_gold():
    _light("autumn_gold_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.92, 0.68, 0.38), size=4)
    _light("autumn_gold_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.92, 0.68, 0.38), 0.82)

def _rig_starry_night():
    _light("starry_night_key", 'AREA', (4, -3.5, 5.5), 720,
           color=(0.35, 0.45, 0.85), size=4)
    _light("starry_night_fill", 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.35, 0.45, 0.85), 0.82)


# v25 lighting rigs
def _rig_machu_dawn():
    _light('machu_dawn_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.78, 0.82, 0.66), size=4)
    _light('machu_dawn_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.78, 0.82, 0.66), 0.82)

def _rig_castle_alpine():
    _light('castle_alpine_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.8, 0.94), size=4)
    _light('castle_alpine_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.8, 0.94), 0.82)

def _rig_angkor_jungle():
    _light('angkor_jungle_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.55, 0.78, 0.58), size=4)
    _light('angkor_jungle_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.55, 0.78, 0.58), 0.82)

def _rig_pyramid_sunset():
    _light('pyramid_sunset_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.94, 0.68, 0.45), size=4)
    _light('pyramid_sunset_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.94, 0.68, 0.45), 0.82)

def _rig_pisa_afternoon():
    _light('pisa_afternoon_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 0.86, 0.78), size=4)
    _light('pisa_afternoon_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.82, 0.86, 0.78), 0.82)

def _rig_paris_arch_gold():
    _light('paris_arch_gold_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.92, 0.78, 0.55), size=4)
    _light('paris_arch_gold_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.92, 0.78, 0.55), 0.82)

def _rig_ice_rink():
    _light('ice_rink_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 0.92, 0.98), size=4)
    _light('ice_rink_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.82, 0.92, 0.98), 0.82)

def _rig_boxing_spot():
    _light('boxing_spot_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.42, 0.48, 0.78), size=4)
    _light('boxing_spot_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.42, 0.48, 0.78), 0.82)

def _rig_laser_arena():
    _light('laser_arena_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.22, 0.3, 0.55), size=4)
    _light('laser_arena_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.22, 0.3, 0.55), 0.82)

def _rig_tea_room_warm():
    _light('tea_room_warm_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.88, 0.74, 0.58), size=4)
    _light('tea_room_warm_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.74, 0.58), 0.82)

# v26 lighting rigs
def _rig_alhambra_gold():
    _light('alhambra_gold_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.94, 0.76, 0.52), size=4)
    _light('alhambra_gold_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.94, 0.76, 0.52), 0.82)

def _rig_blue_mosque_dusk():
    _light('blue_mosque_dusk_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.55, 0.68, 0.92), size=4)
    _light('blue_mosque_dusk_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.55, 0.68, 0.92), 0.82)

def _rig_venice_canal():
    _light('venice_canal_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.62, 0.82, 0.88), size=4)
    _light('venice_canal_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.62, 0.82, 0.88), 0.82)

def _rig_notre_dame_grey():
    _light('notre_dame_grey_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.74, 0.8), size=4)
    _light('notre_dame_grey_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.74, 0.8), 0.82)

def _rig_berlin_gate_day():
    _light('berlin_gate_day_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.8, 0.86, 0.82), size=4)
    _light('berlin_gate_day_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.8, 0.86, 0.82), 0.82)

def _rig_acropolis_sun():
    _light('acropolis_sun_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.94, 0.86, 0.66), size=4)
    _light('acropolis_sun_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.94, 0.86, 0.66), 0.82)

def _rig_podcast_studio_light():
    _light('podcast_studio_light_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.66, 0.88), size=4)
    _light('podcast_studio_light_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.66, 0.88), 0.82)

def _rig_meditation_calm():
    _light('meditation_calm_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 0.84, 0.78), size=4)
    _light('meditation_calm_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.82, 0.84, 0.78), 0.82)

def _rig_geothermal_steam():
    _light('geothermal_steam_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.84, 0.9, 0.9), size=4)
    _light('geothermal_steam_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.84, 0.9, 0.9), 0.82)

def _rig_tidal_morning():
    _light('tidal_morning_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.88, 0.94), size=4)
    _light('tidal_morning_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.88, 0.94), 0.82)

# v27 lighting rigs
def _rig_hagia_dome():
    _light('hagia_dome_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.9, 0.8, 0.66), size=4)
    _light('hagia_dome_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.9, 0.8, 0.66), 0.82)

def _rig_sagrada_sun():
    _light('sagrada_sun_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.96, 0.82, 0.58), size=4)
    _light('sagrada_sun_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.96, 0.82, 0.58), 0.82)

def _rig_sail_tower_night():
    _light('sail_tower_night_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.45, 0.62, 0.92), size=4)
    _light('sail_tower_night_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.45, 0.62, 0.92), 0.82)

def _rig_tower_bridge_dusk():
    _light('tower_bridge_dusk_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.62, 0.72, 0.9), size=4)
    _light('tower_bridge_dusk_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.62, 0.72, 0.9), 0.82)

def _rig_torii_sunset():
    _light('torii_sunset_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.97, 0.62, 0.45), size=4)
    _light('torii_sunset_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.97, 0.62, 0.45), 0.82)

def _rig_chateau_garden():
    _light('chateau_garden_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.78, 0.88, 0.7), size=4)
    _light('chateau_garden_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.78, 0.88, 0.7), 0.82)

def _rig_fencing_hall():
    _light('fencing_hall_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.85, 0.9, 0.96), size=4)
    _light('fencing_hall_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.85, 0.9, 0.96), 0.82)

def _rig_ski_slope_day():
    _light('ski_slope_day_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.88, 0.94, 0.99), size=4)
    _light('ski_slope_day_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.94, 0.99), 0.82)

def _rig_mushroom_glow():
    _light('mushroom_glow_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.88, 0.66), size=4)
    _light('mushroom_glow_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.88, 0.66), 0.82)

def _rig_kelp_underwater():
    _light('kelp_underwater_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.42, 0.78, 0.82), size=4)
    _light('kelp_underwater_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.42, 0.78, 0.82), 0.82)

# v28 lighting rigs
def _rig_borobudur_dawn():
    _light('borobudur_dawn_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.94, 0.78, 0.6), size=4)
    _light('borobudur_dawn_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.94, 0.78, 0.6), 0.82)

def _rig_mont_tide():
    _light('mont_tide_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.72, 0.82, 0.94), size=4)
    _light('mont_tide_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.72, 0.82, 0.94), 0.82)

def _rig_zayed_white():
    _light('zayed_white_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.97, 0.94, 0.86), size=4)
    _light('zayed_white_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.97, 0.94, 0.86), 0.82)

def _rig_golden_temple_glow():
    _light('golden_temple_glow_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.98, 0.82, 0.48), size=4)
    _light('golden_temple_glow_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.98, 0.82, 0.48), 0.82)

def _rig_table_mountain_cloud():
    _light('table_mountain_cloud_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.88, 0.92, 0.96), size=4)
    _light('table_mountain_cloud_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.88, 0.92, 0.96), 0.82)

def _rig_falls_mist():
    _light('falls_mist_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.82, 0.92, 0.95), size=4)
    _light('falls_mist_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.82, 0.92, 0.95), 0.82)

def _rig_curling_ice():
    _light('curling_ice_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.9, 0.95, 0.99), size=4)
    _light('curling_ice_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.9, 0.95, 0.99), 0.82)

def _rig_beach_soccer_sun():
    _light('beach_soccer_sun_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.98, 0.88, 0.62), size=4)
    _light('beach_soccer_sun_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.98, 0.88, 0.62), 0.82)

def _rig_rowing_morning():
    _light('rowing_morning_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.85, 0.9, 0.95), size=4)
    _light('rowing_morning_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.85, 0.9, 0.95), 0.82)

def _rig_cloud_forest_mist():
    _light('cloud_forest_mist_key', 'AREA', (4, -3.5, 5.5), 720,
           color=(0.85, 0.92, 0.88), size=4)
    _light('cloud_forest_mist_fill', 'AREA', (-4.5, -2.5, 4), 320,
           color=(0.92, 0.95, 1.0), size=4)
    _world((0.85, 0.92, 0.88), 0.82)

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
    # v20 lighting
    'NILE_DAWN': ("فجر النيل", _rig_nile_dawn),
    'CAIRO_NOON': ("ظهر القاهرة", _rig_cairo_noon),
    'ALEX_SEA': ("بحر الإسكندرية", _rig_alex_sea),
    'DESERT_DUSK': ("غسق الصحراء", _rig_desert_dusk),
    'MARKET_LANTERNS': ("فوانيس السوق", _rig_market_lanterns),
    'MOSQUE_GOLD': ("ذهبي المسجد", _rig_mosque_gold),
    'REEF_GLOW': ("توهج الشعاب", _rig_reef_glow),
    'BAMBOO_MIST': ("ضباب الخيزران", _rig_bamboo_mist),
    'ICE_CAVE': ("كهف جليدي", _rig_ice_cave),
    'GAME_ARCADE': ("أركيد ألعاب", _rig_game_arcade),
    # v21 lighting
    'ABU_SIMBEL_SUN': ("شمس أبو سمبل", _rig_abu_simbel),
    'QAITBAY_SEA': ("بحر قايتباي", _rig_qaitbay_sea),
    'DUBAI_NIGHT': ("ليل دبي", _rig_dubai_night),
    'CINEMA_HOME': ("سينما منزلية", _rig_cinema_home),
    'FLOWER_SHOP': ("محل ورد", _rig_flower_shop),
    'STADIUM_NIGHT': ("استاد ليلي", _rig_stadium_night),
    'BOWLING_NEON': ("بولينج نيون", _rig_bowling_neon),
    'SAVANNA_GOLD': ("سافانا ذهبية", _rig_savanna_gold),
    'LAVENDER_DUSK': ("غسق اللافندر", _rig_lavender_dusk),
    'GLACIER_DAY': ("نهار جليدي", _rig_glacier_day),
    # v22 lighting
    'HATSHEPSUT_DAWN': ("فجر حتشبسوت", _rig_hatshepsut_dawn),
    'PARIS_DUSK': ("غسق باريس", _rig_paris_dusk),
    'PHOTO_STUDIO': ("استوديو تصوير", _rig_photo_studio),
    'FAIR_NIGHT': ("ليل الملاهي", _rig_fair_night),
    'CHERRY_SPRING': ("ربيع الكرز", _rig_cherry_spring),
    'CACTUS_SUNSET': ("غروب الصبار", _rig_cactus_sunset),
    'SALT_MIRROR': ("مرآة ملحية", _rig_salt_mirror),
    'TULIP_SUN': ("شمس التوليب", _rig_tulip_sun),
    'OLIVE_GOLD': ("ذهب الزيتون", _rig_olive_gold),
    'CLINIC_SOFT': ("عيادة هادئة", _rig_clinic_soft),
    # v23 lighting
    'LUXOR_GOLD': ("ذهب الأقصر", _rig_luxor_gold),
    'AURORA_NIGHT': ("ليل الشفق", _rig_aurora_night),
    'VOLCANO_DUSK': ("غسق البركان", _rig_volcano_dusk),
    'FJORD_DAY': ("نهار الفيورد", _rig_fjord_day),
    'RESTAURANT_WARM': ("دفء المطعم", _rig_restaurant_warm),
    'HOTEL_ELEGANT': ("أناقة الفندق", _rig_hotel_elegant),
    'ARENA_SUN': ("شمس الساحة", _rig_arena_sun),
    'SAVANNA_NOON': ("ظهر السافانا", _rig_savanna_noon),
    'OCEAN_DEEP': ("عمق المحيط", _rig_ocean_deep),
    'REDWOOD_SHADE': ("ظل السيكويا", _rig_redwood_shade),
    # v24 lighting
    'LIBERTY_DAWN': ("فجر الحرية", _rig_liberty_dawn),
    'GOLDEN_GATE_FOG': ("ضباب البوابة", _rig_golden_gate_fog),
    'STONEHENGE_DUSK': ("غسق ستونهنج", _rig_stonehenge_dusk),
    'PARTHENON_SUN': ("شمس البارثينون", _rig_parthenon_sun),
    'BASIL_COLOR': ("ألوان باسيل", _rig_basil_color),
    'DANCE_STAGE': ("مسرح رقص", _rig_dance_stage),
    'LAGOON_GLOW': ("توهج البحيرة", _rig_lagoon_glow),
    'MISTY_PEAKS': ("قمم ضبابية", _rig_misty_peaks),
    'AUTUMN_GOLD': ("ذهب الخريف", _rig_autumn_gold),
    'STARRY_NIGHT': ("ليل النجوم", _rig_starry_night),
    # v25 lighting
    'MACHU_DAWN': ('فجر ماتشو بيتشو', _rig_machu_dawn),
    'CASTLE_ALPINE': ('قلعة جبال الألب', _rig_castle_alpine),
    'ANGKOR_JUNGLE': ('غابة أنغكور', _rig_angkor_jungle),
    'PYRAMID_SUNSET': ('غروب الهرم المدرج', _rig_pyramid_sunset),
    'PISA_AFTERNOON': ('عصر بيزا', _rig_pisa_afternoon),
    'PARIS_ARCH_GOLD': ('ذهب قوس النصر', _rig_paris_arch_gold),
    'ICE_RINK': ('حلبة جليد', _rig_ice_rink),
    'BOXING_SPOT': ('بقعة ملاكمة', _rig_boxing_spot),
    'LASER_ARENA': ('ساحة ليزر نيون', _rig_laser_arena),
    'TEA_ROOM_WARM': ('دفء غرفة الشاي', _rig_tea_room_warm),
    # v26 lighting
    'ALHAMBRA_GOLD': ('ذهب الحمراء', _rig_alhambra_gold),
    'BLUE_MOSQUE_DUSK': ('غسق المسجد الأزرق', _rig_blue_mosque_dusk),
    'VENICE_CANAL': ('قناة البندقية', _rig_venice_canal),
    'NOTRE_DAME_GREY': ('رمادي نوتردام', _rig_notre_dame_grey),
    'BERLIN_GATE_DAY': ('نهار بوابة برلين', _rig_berlin_gate_day),
    'ACROPOLIS_SUN': ('شمس الأكروبوليس', _rig_acropolis_sun),
    'PODCAST_STUDIO_LIGHT': ('إضاءة بودكاست', _rig_podcast_studio_light),
    'MEDITATION_CALM': ('هدوء التأمل', _rig_meditation_calm),
    'GEOTHERMAL_STEAM': ('بخار حراري', _rig_geothermal_steam),
    'TIDAL_MORNING': ('صباح المد والجزر', _rig_tidal_morning),    # v27 lighting
    'HAGIA_DOME': ('قبة آيا صوفيا', _rig_hagia_dome),
    'SAGRADA_SUN': ('شمس ساغرادا', _rig_sagrada_sun),
    'SAIL_TOWER_NIGHT': ('ليل برج الشراع', _rig_sail_tower_night),
    'TOWER_BRIDGE_DUSK': ('غسق جسر البرج', _rig_tower_bridge_dusk),
    'TORII_SUNSET': ('غروب البوابة الحمراء', _rig_torii_sunset),
    'CHATEAU_GARDEN': ('حديقة القصر', _rig_chateau_garden),
    'FENCING_HALL': ('قاعة مبارزة', _rig_fencing_hall),
    'SKI_SLOPE_DAY': ('نهار منحدر تزلج', _rig_ski_slope_day),
    'MUSHROOM_GLOW': ('توهج الفطر', _rig_mushroom_glow),
    'KELP_UNDERWATER': ('أعماق الأعشاب', _rig_kelp_underwater),    # v28 lighting
    'BOROBUDUR_DAWN': ('فجر بوروبودور', _rig_borobudur_dawn),
    'MONT_TIDE': ('مد مون سان ميشيل', _rig_mont_tide),
    'ZAYED_WHITE': ('بياض مسجد زايد', _rig_zayed_white),
    'GOLDEN_TEMPLE_GLOW': ('توهج المعبد الذهبي', _rig_golden_temple_glow),
    'TABLE_MOUNTAIN_CLOUD': ('سحاب جبل الطاولة', _rig_table_mountain_cloud),
    'FALLS_MIST': ('ضباب الشلالات', _rig_falls_mist),
    'CURLING_ICE': ('جليد الكيرلنج', _rig_curling_ice),
    'BEACH_SOCCER_SUN': ('شمس شاطئية', _rig_beach_soccer_sun),
    'ROWING_MORNING': ('صباح التجديف', _rig_rowing_morning),
    'CLOUD_FOREST_MIST': ('ضباب غابة سحابية', _rig_cloud_forest_mist),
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


def _invoke_popup(context, operator, width):
    # v28: close any open popup (e.g. the home dialog) so
    # dialogs never stack on top of each other.
    try:
        bpy.ops.wm.popup_close()
    except Exception:
        pass
    """v28: navigation-only dialogs as popups — no English OK/Cancel."""
    wm = context.window_manager
    try:
        return wm.invoke_popup(operator, width=width)
    except Exception:
        return _invoke_dialog(context, operator, width)


def _draw_close_row(layout):
    row = layout.row(align=True)
    row.scale_y = 1.6
    try:
        row.operator("wm.popup_close", text=A("إغلاق"), icon="X")
    except Exception:
        row.label(text=A("اضغط خارج النافذة للإغلاق"))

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
        # v20 model actions
        ('ADD_ARMATURE', A("هيكل عظمي"), ""),
        ('ADD_BEZIER_CIRCLE', A("دائرة منحنى"), ""),
        ('ADD_NURBS', A("سطح نيربس"), ""),
        ('ADD_SPEAKER', A("سماعة"), ""),
        ('ADD_FORCE', A("قوة فيزيائية"), ""),
        ('MIRROR_XZ', A("مرآة مزدوجة"), ""),
        ('ARRAY_6', A("صف سداسي"), ""),
        ('BEVEL_BIG', A("حواف كبيرة"), ""),
        ('CAST_CUBE', A("تحويل لمكعب"), ""),
        ('SIMPLE_BEND', A("انحناء كبير"), ""),
        # v21 model actions / shapes
        ('ADD_METABALL', A("كرة ميتا"), ""),
        ('ADD_GREASE', A("قلم شحم"), ""),
        ('ADD_LIGHTPROBE', A("مسبار إضاءة"), ""),
        ('ADD_NURBS_PATH', A("مسار نيربس"), ""),
        ('ADD_NURBS_CIRCLE', A("دائرة نيربس"), ""),
        ('ADD_NURBS_CURVE', A("منحنى نيربس"), ""),
        # v22 shapes
        ('ADD_VOLUME', A("حجم ضبابي"), ""),
        ('ADD_POINTCLOUD', A("سحابة نقاط"), ""),
        ('ADD_LATTICE', A("شبكة تشويه"), ""),
        ('ADD_CURVES', A("شعر ومنحنيات"), ""),
        ('ADD_IMAGE', A("صورة مرجعية"), ""),
        ('ARRAY_RING', A("تكرار حلقي"), ""),
        ('BEVEL_SOFT', A("حواف ناعمة خفيفة"), ""),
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
            elif a == 'ADD_ARMATURE':
                bpy.ops.object.armature_add()
            elif a == 'ADD_BEZIER_CIRCLE':
                bpy.ops.curve.primitive_bezier_circle_add(radius=1.0)
            elif a == 'ADD_NURBS':
                bpy.ops.surface.primitive_nurbs_surface_surface_add()
            elif a == 'ADD_SPEAKER':
                bpy.ops.object.speaker_add(location=(2, -2, 2))
            elif a == 'ADD_FORCE':
                bpy.ops.object.effector_add(type='FORCE',
                                            location=(0, 0, 2.5))
            elif a == 'ADD_METABALL':
                bpy.ops.object.metaball_add(type='BALL', location=(0, 0, 1.2))
            elif a == 'ADD_GREASE':
                bpy.ops.object.grease_pencil_add(type='EMPTY')
            elif a == 'ADD_LIGHTPROBE':
                bpy.ops.object.lightprobe_add(type='SPHERE',
                                              location=(0, 0, 2.2))
            elif a == 'ADD_NURBS_PATH':
                bpy.ops.curve.primitive_nurbs_path_add()
            elif a == 'ADD_NURBS_CIRCLE':
                bpy.ops.curve.primitive_nurbs_circle_add(radius=1.0)
            elif a == 'ADD_NURBS_CURVE':
                bpy.ops.curve.primitive_nurbs_curve_add()
            elif a in {'ADD_VOLUME', 'ADD_POINTCLOUD', 'ADD_LATTICE',
                       'ADD_CURVES', 'ADD_IMAGE'}:
                _ops = {'ADD_VOLUME': 'object.volume_add',
                        'ADD_POINTCLOUD': 'object.pointcloud_add',
                        'ADD_LATTICE': 'object.lattice_add',
                        'ADD_CURVES': 'object.curves_empty_hair_add',
                        'ADD_IMAGE': 'object.empty_image_add'}
                try:
                    _mod, _fn = _ops[a].split('.', 1)
                    getattr(getattr(bpy.ops, _mod), _fn)()
                except Exception:
                    bpy.ops.mesh.primitive_cube_add()
            elif a in {'ARRAY_RING', 'BEVEL_SOFT'}:
                obj = _active(context)
                if obj is None or obj.type != 'MESH':
                    self.report({'WARNING'}, A("اختر مجسما أولا"))
                    return {'CANCELLED'}
                _object_mode(context)
                if a == 'ARRAY_RING':
                    mod = obj.modifiers.new("ForgeArrayRing", 'ARRAY')
                    step = max(0.2, obj.dimensions[0] * 1.35)
                    mod.count = 8
                    mod.use_relative_offset = False
                    mod.use_constant_offset = True
                    mod.constant_offset_displace = (step, 0, 0)
                else:
                    mod = obj.modifiers.new("ForgeBevelSoft", 'BEVEL')
                    mod.width = 0.015
                    mod.segments = 2
            elif a in {'MIRROR_XZ', 'ARRAY_6', 'BEVEL_BIG', 'CAST_CUBE',
                       'SIMPLE_BEND'}:
                obj = _active(context)
                if obj is None or obj.type != 'MESH':
                    self.report({'WARNING'}, A("اختر مجسما أولا"))
                    return {'CANCELLED'}
                _object_mode(context)
                kinds = {'MIRROR_XZ': 'MIRROR', 'ARRAY_6': 'ARRAY',
                         'BEVEL_BIG': 'BEVEL', 'CAST_CUBE': 'CAST',
                         'SIMPLE_BEND': 'SIMPLE_DEFORM'}
                mod = obj.modifiers.new(
                    "Forge" + a.title().replace("_", ""), kinds[a])
                if a == 'MIRROR_XZ':
                    mod.use_axis = (True, False, True)
                    mod.use_clip = True
                elif a == 'ARRAY_6':
                    step = max(0.2, obj.dimensions[0] * 1.35)
                    mod.count = 6
                    mod.use_relative_offset = False
                    mod.use_constant_offset = True
                    mod.constant_offset_displace = (step, 0, 0)
                elif a == 'BEVEL_BIG':
                    mod.width = 0.09
                    mod.segments = 4
                elif a == 'CAST_CUBE':
                    mod.cast_type = 'CUBOID'
                    mod.factor = 0.65
                elif a == 'SIMPLE_BEND':
                    mod.deform_method = 'BEND'
                    mod.angle = 1.35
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
    bl_description = A("صدّر بزر واحد: GLB وOBJ وDAE وBVH والمحدد ونسخة المشروع")
    kind: EnumProperty(items=[('GLB', "GLB", A("للألعاب والويب")),
                              ('OBJ', "OBJ", A("صيغة عامة")),
                              ('STL', "STL", A("للطباعة ثلاثية الأبعاد")),
                              ('FBX', "FBX", A("لمحركات الألعاب")),
                              ('PLY', "PLY", A("للمسح والطباعة")),
                              ('GLTF', "glTF", A("ملفات منفصلة للويب")),
                              ('USD', "USD", A("للواقع المعزز")),
                              ('ABC', "ABC", A("حركة للسينما")),
                              ('X3D', "X3D", A("صيغة ويب ثلاثية")),
                              ('DAE', "DAE", A("صيغة كولادا")),
                              ('BVH', "BVH", A("حركة هيكل عظمي")),
                              ('GLB_SELECTED', A("GLB للمحدد"),
                               A("المحدد فقط")),
                              ('OBJ_SELECTED', A("OBJ للمحدد"),
                               A("المحدد فقط")),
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
            elif self.kind == 'DAE':
                path = os.path.join(folder, base + ".dae")
                try:
                    bpy.ops.wm.collada_export(filepath=path)
                except Exception:
                    bpy.ops.export_scene.dae(filepath=path)
            elif self.kind == 'BVH':
                path = os.path.join(folder, base + ".bvh")
                try:
                    bpy.ops.export_anim.bvh(filepath=path)
                except Exception:
                    bpy.ops.wm.bvh_export(filepath=path)
            elif self.kind == 'GLB_SELECTED':
                path = os.path.join(folder, base + "-selected.glb")
                try:
                    bpy.ops.export_scene.gltf(filepath=path,
                                              export_format='GLB',
                                              use_selection=True)
                except TypeError:
                    bpy.ops.export_scene.gltf(filepath=path,
                                              export_format='GLB')
            elif self.kind == 'OBJ_SELECTED':
                path = os.path.join(folder, base + "-selected.obj")
                try:
                    bpy.ops.wm.obj_export(
                        filepath=path, export_selected_objects=True)
                except TypeError:
                    bpy.ops.wm.obj_export(filepath=path)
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
                                 ('PRINT', A("طباعة كبيرة"), ""),
                                 ('SQUARE', A("مربع"), ""),
                                 ('VERTICAL', A("عمودي كامل"), ""),
                                 ('WIDE', A("واسع"), ""),
                                 ('THUMBNAIL', A("مصغرة سريعة"), ""),
                                 ('WALLPAPER', A("خلفية هاتف"), ""),
                                 ('ULTRAWIDE', A("فائق العرض"), ""),
                                 ('PORTRAIT', A("بورتريه"), ""),
                                 ('LANDSCAPE', A("أفقي"), "")],
                          default='BALANCED')

    def execute(self, context):
        import time
        scene = context.scene
        samples = {'DRAFT': 8, 'FAST': 16, 'BALANCED': 32, 'HIGH': 64,
                   'ULTRA': 128, 'POSTER': 192, 'CINEMA': 96,
                   'PRINT': 160, 'SQUARE': 64, 'VERTICAL': 64,
                   'WIDE': 64, 'THUMBNAIL': 16, 'WALLPAPER': 96,
                   'ULTRAWIDE': 96, 'PORTRAIT': 80,
                   'LANDSCAPE': 80}[self.quality]
        percent = {'DRAFT': 35, 'FAST': 50, 'BALANCED': 75, 'HIGH': 100,
                   'ULTRA': 100, 'POSTER': 125, 'CINEMA': 100,
                   'PRINT': 150, 'SQUARE': 100, 'VERTICAL': 100,
                   'WIDE': 100, 'THUMBNAIL': 100, 'WALLPAPER': 100,
                   'ULTRAWIDE': 100, 'PORTRAIT': 100,
                   'LANDSCAPE': 100}[self.quality]
        resolution = {'SQUARE': (1080, 1080), 'VERTICAL': (1080, 1920),
                      'WIDE': (1920, 1080), 'THUMBNAIL': (640, 360),
                      'WALLPAPER': (1440, 2560),
                      'ULTRAWIDE': (2560, 1080),
                      'PORTRAIT': (1200, 1500),
                      'LANDSCAPE': (1600, 1200)}.get(self.quality)
        if resolution is not None:
            scene.render.resolution_x, scene.render.resolution_y = resolution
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
     ("419 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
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
    ("مشاهد عربية جديدة",
     ("مشاهد عربية: معبد مصري وفلوكة النيل",
      "مخبز وورشة وفصل ومزرعة ومحطة فضاء",
      "تنين وفيل وكلب وبطريق وعربة طعام",
      "ابحث بالعربي عن أي مشهد واضغط الزر الكبير")),
    ("خامات وإضاءة إضافية",
     ("خامات بلاتين وجمشت وحرير وحمم بركانية",
      "إضاءة شمس مصرية وشفق قطبي وفضاء أزرق",
      "جرّب خامة ثم إضاءة ثم كاميرا قبل الرندر",
      "كلها بنقرة واحدة من لوحات Forge 3D")),
    ("حركات ونمذجة إضافية",
     ("تدحرج وقفز ودوران وإعصار ومسح كاميرا",
      "مرآة مزدوجة وشبكة مكررة وقماش واقعي",
      "شغّل الحركة من زر التشغيل الكبير",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم إضافي",
     ("تماثل وفوكسل وقناع ومجموعات وجوه",
      "تلوين مخطط وشرائط ومنقط ودائري",
      "ألوان رملي وسماوي وعشبي وشوكولاتة",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر إضافي",
     ("تصدير ABC لحركة السينما وX3D للويب",
      "رندر سينمائي ورندر طباعة كبيرة",
      "اختر كاميرا جاهزة قبل التصوير النهائي",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("نصائح الهاتف",
     ("كل الأزرار ضخمة ومصممة للمس",
      "ابحث بالعربي بدل التنقل في القوائم",
      "الحفظ التلقائي يحمي عملك دائمًا",
      "وضع الأداء الخفيف يطيل عمر البطارية")),
    ("مشاهد وقوالب v20",
     ("126 مشهدًا: برج القاهرة وخان الخليلي وكوبري قصر النيل",
      "28 قالبًا عربيًا سريعًا من لوحة القوالب",
      "بومة وثعلب وسلحفاة وأتوبيس مدرسي بنقرة",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة v20",
     ("92 خامة: لازورد ويشم وأوبال وتيرازو وفلين",
      "إضاءة فجر النيل وفوانيس السوق وتوهج الشعاب",
      "جرّب خامة ثم إضاءة ثم كاميرا درون",
      "كلها بأزرار ضخمة من لوحات Forge 3D")),
    ("حركات ونمذجة v20",
     ("قفز النينجا ورقصة الروبوت وإطلاق الصاروخ",
      "مرآة مزدوجة وصف سداسي وحواف كبيرة",
      "هيكل عظمي وسماعة وقوة فيزيائية بنقرة",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v20",
     ("تماثل ثلاثي وفرشاة أكبر وأقوى بنقرة",
      "تلوين قطري وشبكي وحلزوني وتدرج غروب",
      "60 لون رسم جاهزًا من مرجاني لليلي",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v20",
     ("تصدير DAE وBVH وGLB للمحدد فقط",
      "رندر مربع وعمودي وخلفية هاتف وفائق العرض",
      "اختر كاميرا درون قبل التصوير النهائي",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("بحث عربي v20",
     ("684 أداة في البحث العربي",
      "اكتب برج القاهرة أو خامة لازورد أو رندر مربع",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس",
      "جرّب كلمة بسيطة لو لم تجد نتيجة")),
    ("مشاهد وقوالب v21",
     ("162 مشهدًا: أبو سمبل وقلعة قايتباي وبرج خليفة",
      "40 قالبًا عربيًا سريعًا من لوحة القوالب",
      "جمل وحصان وأسد وقرش وكمان بنقرة",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة v21",
     ("120 خامة: حجر قمر وأكوامارين وطين النيل",
      "إضاءة ليل دبي واستاد ليلي وغسق اللافندر",
      "جرّب خامة ثم إضاءة ثم كاميرا معلم",
      "كلها بأزرار ضخمة من لوحات Forge 3D")),
    ("حركات ونمذجة v21",
     ("مشية جمل وعدو حصان وسباحة قرش وتحليق درون",
      "تكرار حلقي وحواف ناعمة وتشويه شبكي",
      "رافعة كاميرا وحلزون كاميرا للتصوير",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v21",
     ("فرشاة دقيقة وجريئة وفوكسل أدق بنقرة",
      "تلوين معينات ونجوم وطوب وتدرج قوس قزح",
      "80 لون رسم جاهزًا من لافندر لجليدي",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v21",
     ("تصدير STL وFBX للمحدد فقط وglTF مضمّن",
      "رندر ريلز ويوتيوب 4K وملصق A3 وأيقونة",
      "اختر كاميرا مطاردة درون قبل التصوير",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("بحث عربي v21",
     ("892 أداة في البحث العربي",
      "اكتب أبو سمبل أو خامة حجر قمر أو رندر ريلز",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس",
      "جرّب كلمة بسيطة لو لم تجد نتيجة")),
    ("مشاهد وقوالب v22",
     ("199 مشهدًا: حتشبسوت والكرنك وبرج إيفل وتاج محل",
      "52 قالبًا عربيًا سريعًا من لوحة القوالب",
      "زرافة وباندا وفلامنجو وطاووس وإسعاف بنقرة",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة v22",
     ("152 خامة: لابرادوريت وزليج وبردي ومخمل",
      "إضاءة فجر حتشبسوت وغسق باريس وليل الملاهي",
      "80 خامة سريعة و46 إضاءة من لوحات Forge 3D",
      "جرّب خامة ثم إضاءة ثم كاميرا برج")),
    ("حركات ونمذجة v22",
     ("رعي زرافة ودحرجة باندا وفتح ذيل طاووس",
      "مرآة قطرية وتدوير 30 وهيكل سلكي عريض",
      "134 أداة نمذجة في البحث العربي",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v22",
     ("فرشاة متناهية الصغر وضخمة وقناع أوسع",
      "تلوين قلوب وأهلة وتدرج ذهبي وليلي",
      "104 ألوان رسم جاهزة من وردي كرز لليموني",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v22",
     ("تصدير GLB متحرك وSTL ثنائي وPLY بالألوان",
      "رندر قصة 4K وخلفية 4K وسينما 4K",
      "27 صيغة تصدير و36 جودة رندر بنقرة",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("MCP ومكتبات v22",
     ("فعّل MCP العام بنقرة وابعث الكود لوكيلك فقط",
      "مكتبة textures وموديلات واستيراد من الجهاز",
      "بحث Sketchfab وتنزيل بحسابك مع احترام الترخيص",
      "أوقف MCP فور الانتهاء فيبطل الرابط والتوكن")),
    ("بحث عربي v22",
     ("1134 أداة في البحث العربي",
      "اكتب حتشبسوت أو خامة زليج أو MCP أو مكتبات",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس",
      "جرّب كلمة بسيطة لو لم تجد نتيجة")),
    ("مشاهد وقوالب v23",
     ("419 مشهدًا: أبو الهول ومعبد الأقصر والكولوسيوم",
      "64 قالبًا عربيًا سريعًا من لوحة القوالب",
      "كنغر ودولفين وحوت وبوق وتشيلو بنقرة",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة v23",
     ("188 خامة: ياقوت وبرونز وتيتانيوم وجينز",
      "إضاءة ذهب الأقصر وليل الشفق وعمق المحيط",
      "96 خامة سريعة و56 إضاءة من لوحات Forge 3D",
      "جرّب خامة ثم إضاءة ثم كاميرا أبو الهول")),
    ("حركات ونمذجة v23",
     ("قفز كنغر وقفز دولفين ورقص الشفق",
      "مرآة سداسية وتدوير 15 وموجة قوية",
      "158 أداة نمذجة في البحث العربي",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v23",
     ("فرشاة أدق وضغط أقوى وقناع أنعم بنقرة",
      "تلوين مخالب ومراسي وجبال وتدرج شفق",
      "128 لون رسم جاهزًا من عقيقي لفيروزي",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v23",
     ("تصدير GLB للمحدد وOBJ بالألوان وUSD متحرك",
      "رندر بانر 4K وعمودي 4K ومربع 4K",
      "35 صيغة تصدير و46 جودة رندر بنقرة",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("تحكم الوكيل v23",
     ("34 أداة: إحصاءات ومجموعات وفيزياء وجسيمات",
      "كاميرا متحركة ومفاتيح حركة من الوكيل",
      "فعّل بنقرة وابعث الكود لوكيلك فقط",
      "أوقف التحكم فور الانتهاء فيبطل الرابط والتوكن")),
    ("مكتبات v23",
     ("72 خامة إجرائية ببحث وصفحات ومعاينة أوضح",
      "419 موديلًا جاهزًا واستيراد من الجهاز",
      "ابحث بالعربي عن الخامة أو الموديل",
      "طبّق الخامة على المجسّم المحدد فورًا")),
    ("سكتش فاب v23",
     ("ابحث بالعربي: سيارة أو روبوت أو شجرة",
      "فلاتر ترخيص وقابل للتنزيل فقط",
      "الترخيص وعدد الوجوه يظهران بالعربية",
      "التنزيل بحسابك وتوكنك أنت فقط")),
    ("فيزياء وجسيمات",
     ("جسم صلب نشط أو سلبي بنقرة واحدة",
      "مطر وشرر وغبار وثلج كجسيمات جاهزة",
      "شغّل الحركة لرؤية السقوط والتفاعل",
      "احفظ نسخة قبل تجربة الفيزياء الثقيلة")),
    ("كاميرا متحركة",
     ("مسار دائري أو دفع أو رافعة بمفاتيح جاهزة",
      "اختر نصف القطر والارتفاع وعدد الإطارات",
      "شغّل الحركة لمعاينة مسار الكاميرا",
      "ممتازة لعرض المنتجات والمعالم")),
    ("صفحات وبحث أسرع",
     ("المكتبات والمشاهد الجديدة بصفحات واضحة",
      "أزرار السابق والتالي أسفل كل حوار",
      "بحث عربي في 2326 أداة بنقرة",
      "جرّب كلمة بسيطة لو لم تجد نتيجة")),
    ("بحث عربي v23",
     ("2326 أداة في البحث العربي",
      "اكتب أبو الهول أو خامة ياقوت أو تحكم الوكيل",
      "اكتب فيزياء أو جسيمات أو سكتش فاب",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ("مشاهد وقوالب v24",
     ("419 مشهدًا: تمثال الحرية والبوابة الذهبية",
      "76 قالبًا عربيًا سريعًا من لوحة القوالب",
      "غوريلا وتمساح وقنديل بحر بنقرة",
      "المشهد يضاف دون مسح عملك الحالي")),
    ("خامات وإضاءة v24",
     ("212 خامة: كهرمان ويشم وكوارتز وردي",
      "إضاءة فجر الحرية وضباب البوابة وليل النجوم",
      "112 خامة سريعة و66 إضاءة من لوحات Forge 3D",
      "جرّب خامة ثم إضاءة ثم كاميرا الحرية")),
    ("حركات ونمذجة v24",
     ("نبض قنديل ورفرفة فراشة وضرب صدر غوريلا",
      "مرآة رباعية وصف من ستة عشر وتدوير 270",
      "174 أداة نمذجة في البحث العربي",
      "ابحث بالعربي عن اسم الحركة أو الأداة")),
    ("نحت ورسم v24",
     ("فرشاة حريرية وصخرية وقناع حافة ناعمة",
      "تلوين فراشات ومفاتيح وكرات أرضية",
      "144 لون رسم جاهزًا من كهرماني لليلكي",
      "ابدأ بفرشاة كبيرة ثم صغّرها للتفاصيل")),
    ("تصدير ورندر v24",
     ("تصدير GLB بلا حركة وSTL محدد نصي",
      "رندر قصة 8K ويوتيوب 12K وملصق A1",
      "41 صيغة تصدير و54 جودة رندر بنقرة",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("تحكم الوكيل v24",
     ("40 أداة: تأطير ولون عالم وإضاءة وكاميرا",
      "قائمة خامات ومسح مشهد من الوكيل",
      "فعّل بنقرة وابعث الكود لوكيلك فقط",
      "أوقف التحكم فور الانتهاء فيبطل الرابط والتوكن")),
    ("مكتبات v24",
     ("96 خامة إجرائية ببحث وصفحات ومعاينة أوضح",
      "419 موديلًا جاهزًا واستيراد من الجهاز",
      "ابحث بالعربي عن الخامة أو الموديل",
      "طبّق الخامة على المجسّم المحدد فورًا")),
    ("سكتش فاب v24",
     ("ابحث بالعربي: سيارة أو روبوت أو شجرة",
      "فلاتر ترخيص وقابل للتنزيل فقط",
      "الترخيص وعدد الوجوه يظهران بالعربية",
      "التنزيل بحسابك وتوكنك أنت فقط")),
    ("فيزياء وجسيمات v24",
     ("جسم صلب نشط أو سلبي بنقرة واحدة",
      "مطر وشرر وغبار وثلج كجسيمات جاهزة",
      "شغّل الحركة لرؤية السقوط والتفاعل",
      "احفظ نسخة قبل تجربة الفيزياء الثقيلة")),
    ("كاميرا متحركة v24",
     ("مسار دائري أو دفع أو رافعة بمفاتيح جاهزة",
      "اختر نصف القطر والارتفاع وعدد الإطارات",
      "شغّل الحركة لمعاينة مسار الكاميرا",
      "ممتازة لعرض المنتجات والمعالم")),
    ("صفحات وبحث أسرع v24",
     ("المكتبات والمشاهد الجديدة بصفحات واضحة",
      "أزرار السابق والتالي أسفل كل حوار",
      "بحث عربي في 2326 أداة بنقرة",
      "جرّب كلمة بسيطة لو لم تجد نتيجة")),
    ("بحث عربي v24",
     ("2326 أداة في البحث العربي",
      "اكتب تمثال الحرية أو خامة كهرمان أو تحكم الوكيل",
      "اكتب فيزياء أو جسيمات أو سكتش فاب",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ('مشاهد v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'ماتشو بيتشو وقلعة نويشفانشتاين وقوس النصر',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('خامات v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'أوبال ولازورد وتيتانيوم ونيون بنفسجي',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('إضاءة v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'فجر ماتشو وتوهج كهف الكريستال',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('كاميرات v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'مدرجات واسعة وبورتريه حيوان ومنتج قريب',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('حركات v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'تربص نمر وقفزة غزال وتحليق نسر',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نمذجة v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'مرآة كل المحاور وصف عشرين وتقسيم سداسي',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نحت v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'فرشاة مخملية وقناع ربعي وتماثل ستة عشر',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رسم v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'خطوط نمر ولوتس وتدرج لازورد',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تصدير v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'محدد بلا حركة وثنائي محدد وألوان محددة',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رندر v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      'قصة 12K ويوتيوب 16K وملصق A0',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تحكم الوكيل v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      '46 أداة وإعادة تسمية وإطار وإخفاء',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مكتبات v25',
     ('419 مشهدًا و88 قالبًا عربيًا سريعًا',
      '120 خامة و419 موديلًا ومعاينة وبحث',
      '128 خامة سريعة و76 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مشاهد v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'قصر الحمراء والمسجد الأزرق والأكروبوليس',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('خامات v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'ياقوت وزمرد وتيتانيوم داكن ونيون ليموني',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('إضاءة v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'ذهب الحمراء وغسق المسجد الأزرق',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('كاميرات v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'فناء الحمراء ومآذن من أسفل وماسة بيسبول',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('حركات v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'تأرجح قرد وقفز ضفدع وطنين نحلة',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نمذجة v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'شبكة ستة في ستة وصف أربعة وعشرين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نحت v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'فرشاة ريشية وقناع عشري وتماثل أربعة وعشرين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رسم v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'خطوط نحلة ونقط دعسوقة وتدرج زمرد',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تصدير v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'glTF محدد وDAE محدد وBVH محدد',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رندر v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'هاتف 8K وخلفية 8K وبورتريه 8K',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تحكم الوكيل v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '52 أداة وحذف محدد وإعدادات رندر وتوسيط',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مكتبات v26',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '144 خامة و419 موديلًا ومعاينة وبحث',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مشاهد v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'آيا صوفيا وساغرادا فاميليا وبرج العرب',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('خامات v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'جمشت وأكوامارين وبرونز ونيون سماوي',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('إضاءة v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'قبة آيا صوفيا وغروب البوابة الحمراء',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('كاميرات v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'منظر القبة وأبراج ساغرادا وعين حيوان',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('حركات v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'تدحرج قنفذ وانقضاض يعسوب ودوران مروحة',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نمذجة v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'شبكة سبعة في سبعة وصف ثمانية وعشرين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نحت v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'فرشاة سحابية وقناع خمسي وتماثل اثنين وثلاثين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رسم v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'خطوط قنفذ ونقط فطر وتدرج جمشت',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تصدير v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'GLB مضمّن للمحدد وUSD نصي وDAE متحرك',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رندر v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'هاتف 12K وخلفية 12K وبورتريه 12K',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تحكم الوكيل v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '58 أداة وقائمة خامات وتوسيط على الأرض',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مكتبات v27',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '168 خامة و419 موديلًا ومعاينة وبحث',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مشاهد v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'بوروبودور ومون سان ميشيل ومسجد الشيخ زايد',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('خامات v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'أوبال وفيروز ونحاس أصفر ونيون بنفسجي',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('إضاءة v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'فجر بوروبودور وتوهج المعبد الذهبي',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('كاميرات v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'قمة بوروبودور وقباب زايد ومرآة أمامية',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('حركات v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'انزلاق ثعلب الماء وتسلق كسلان وانفجار فشار',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نمذجة v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'شبكة ثمانية في ثمانية وصف اثنين وثلاثين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('نحت v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'فرشاة نسيم وقناع ثمني وتماثل ثمانية وأربعين',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رسم v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'أشواك شيهم وشرائط مدرع وتدرج فيروز',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تصدير v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'glTF مضمّن للمحدد وX3D متحرك وUSD نصي',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('رندر v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      'هاتف 16K وخلفية 16K وبورتريه 16K',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('تحكم الوكيل v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '64 أداة ودمج محدد وتكبير الكل',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
    ('مكتبات v28',
     ('419 مشهدًا و124 قالبًا عربيًا سريعًا',
      '192 خامة و419 موديلًا ومعاينة وبحث',
      '176 خامة سريعة و106 إضاءة من لوحات Forge 3D',
      'بحث عربي في 2326 أداة بنقرة')),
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
        return _invoke_popup(context, self, 560)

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
        layout.separator()
        _draw_close_row(layout)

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
                ('SCREW', "دوران لولبي"), ('WAVE', "موجة"),
                ('ADD_ARMATURE', "هيكل عظمي"),
                ('ADD_BEZIER_CIRCLE', "دائرة منحنى"),
                ('ADD_NURBS', "سطح نيربس"), ('ADD_SPEAKER', "سماعة"),
                ('ADD_FORCE', "قوة فيزيائية"),
                ('ADD_VOLUME', "حجم ضبابي"), ('ADD_POINTCLOUD', "سحابة نقاط"),
                ('ADD_LATTICE', "شبكة تشويه"), ('ADD_CURVES', "شعر ومنحنيات"),
                ('ADD_IMAGE', "صورة مرجعية"),
                ('MIRROR_XZ', "مرآة مزدوجة"), ('ARRAY_6', "صف سداسي"),
                ('BEVEL_BIG', "حواف كبيرة"),
                ('CAST_CUBE', "تحويل لمكعب"),
                ('SIMPLE_BEND', "انحناء كبير")):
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
                        text=A("تصدير DAE")).kind = 'DAE'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير BVH للحركة")).kind = 'BVH'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير GLB للمحدد فقط")).kind = 'GLB_SELECTED'
        layout.operator("forge3d.export_one_tap",
                        text=A("تصدير OBJ للمحدد فقط")).kind = 'OBJ_SELECTED'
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
                               ('PRINT', "تصوير طباعة كبيرة"),
                               ('SQUARE', "تصوير مربع"),
                               ('VERTICAL', "تصوير عمودي"),
                               ('WIDE', "تصوير واسع"),
                               ('THUMBNAIL', "تصوير مصغرة"),
                               ('WALLPAPER', "خلفية هاتف"),
                               ('ULTRAWIDE', "فائق العرض"),
                               ('PORTRAIT', "تصوير بورتريه"),
                               ('LANDSCAPE', "تصوير أفقي")):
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
