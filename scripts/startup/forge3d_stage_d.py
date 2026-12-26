# Forge 3D Studio v14 — Stage D phone pack
# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D Studio v14: قوالب وخامات وإضاءة ونحت لمسي وتصدير بزر واحد للهاتف.

This module is defensive by design: every operator reports instead of
raising, so a failure here can never block Studio startup on the phone.
Every visible label is Arabic (pre-shaped by A()); no other product name
appears in the interface. Internal API identifiers stay unchanged.
"""

import json
import os

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator, Panel

# --- Arabic shaping: Blender UI font has no bidi/shaping, so pre-shape ---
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


APP_NAME = "Forge 3D Studio"
APP_VERSION = "14"
TOUCH_SCALE_Y = 2.2
TOUCH_SCALE_Y_SOFT = 2.0

bl_info = {
    "name": APP_NAME + " — " + A("حزمة الهاتف"),
    "author": APP_NAME,
    "version": (14, 0, 0),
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


TEMPLATES = {
    'PRODUCT': ("منتج استوديو", _tpl_product),
    'ROOM': ("غرفة", _tpl_room),
    'ISLAND': ("جزيرة", _tpl_island),
    'CHARACTER': ("شخصية", _tpl_character),
    'CAR': ("سيارة", _tpl_car),
    'LOGO': ("شعار نصي", _tpl_logo),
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


LIGHTING = {
    'THREE_POINT': ("إضاءة ثلاث نقاط", _rig_three_point),
    'SUNSET': ("غروب", _rig_sunset),
    'SOFTBOX': ("إضاءة ناعمة", _rig_softbox),
    'NEON': ("نيون ليلي", _rig_neon),
}


# ---------------------------------------------------------------- operators

class FORGE3D_OT_template(Operator):
    bl_idname = "forge3d.template"
    bl_label = A("قالب مشهد")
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
}


class FORGE3D_OT_sculpt(Operator):
    bl_idname = "forge3d.sculpt_tool"
    bl_label = A("أداة نحت")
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


class FORGE3D_OT_battery(Operator):
    """Battery saver: cuts Eevee samples/shadows/subdiv, restores on toggle."""
    bl_idname = "forge3d.battery_saver"
    bl_label = A("توفير البطارية")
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
    kind: EnumProperty(items=[('GLB', "GLB", A("للألعاب والويب")),
                              ('OBJ', "OBJ", A("صيغة عامة")),
                              ('STL', "STL", A("للطباعة ثلاثية الأبعاد")),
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
    bl_options = {'REGISTER'}
    quality: EnumProperty(items=[('FAST', A("سريع"), ""),
                                 ('BALANCED', A("متوازن"), ""),
                                 ('HIGH', A("جودة عالية"), "")],
                          default='BALANCED')

    def execute(self, context):
        import time
        scene = context.scene
        samples = {'FAST': 16, 'BALANCED': 32, 'HIGH': 64}[self.quality]
        percent = {'FAST': 50, 'BALANCED': 75, 'HIGH': 100}[self.quality]
        if scene.get("forge_battery_saver"):
            samples, percent = 8, 50
        eevee = getattr(scene, "eevee", None)
        if eevee is not None:
            eevee.taa_render_samples = samples
        scene.render.resolution_percentage = percent
        scene.render.filepath = os.path.join(
            _export_dir(), "forge3d-studio-%d.png" % int(time.time()))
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
    filepath: StringProperty(subtype='FILE_PATH')

    def execute(self, context):
        if not os.path.isfile(self.filepath):
            self.report({'WARNING'}, A("الملف غير موجود"))
            return {'CANCELLED'}
        _remember(self.filepath)
        bpy.ops.wm.open_mainfile(filepath=self.filepath)
        return {'FINISHED'}


TUTORIAL_STEPS = (
    ("مرحبا بك في الاستوديو",
     ("إصبع واحد يدور حول المشهد",
      "إصبعان يحركان المشهد ويكبران ويصغران",
      "ابدأ من قالب جاهز ثم عدّل براحتك",
      "جرّب زر القالب بالأسفل الآن")),
    ("القوالب والخامات",
     ("القوالب تبني مشهدا كاملا بلمسة واحدة",
      "اختر مجسما ثم طبق خامة ذهبية أو زجاجية",
      "الإضاءة الجاهزة تناسب المنتجات والغرف",
      "جرّب قالب منتج الاستوديو الآن")),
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
)


class FORGE3D_OT_help(Operator):
    bl_idname = "forge3d.help_ar"
    bl_label = A("درس تفاعلي بالعربية")
    bl_options = {'REGISTER'}
    step: EnumProperty(
        name=A("خطوة الدرس"),
        items=[(str(i), A(title), "")
               for i, (title, _l) in enumerate(TUTORIAL_STEPS)],
        default='0')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=560)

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
                         text=A("جرّب الآن قالب منتج الاستوديو"),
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
    bl_category = "Forge"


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
                ('EDIT', "تحرير"), ('OBJECT', "مجسم")):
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
                ('WIREFRAME', "سلكي"), ('XRAY', "عرض شفاف")):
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
                        text=A("حفظ نسخة المشروع")).kind = 'BLEND'
        layout.separator()
        layout.operator("forge3d.stage_render", text=A("تصوير المشهد"),
                        icon='RENDER_STILL')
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
