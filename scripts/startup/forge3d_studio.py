# Forge 3D Studio v13 — phone-first workspace, scenes + search integrated
# SPDX-License-Identifier: GPL-3.0-or-later
"""واجهة هاتف كاملة: أزرار لمس ضخمة، شريط أدوات كبير، شاشة بداية
Forge Studio فيها المشاهد الـ16 مصنفة وبحث الأدوات العربي،
بلا قوائم سطح مكتب صغيرة وبلا ازدحام (أقسام بتبويبات داخل الحوار).

Defensive: every step is isolated; a failure never blocks startup.
Loads after forge3d_phone.py / forge3d_stage_d.py (alphabetical) and
reuses their operators (forge3d.template / material / lighting /
model_action / sculpt_tool / shortcut / export_one_tap ...), plus the
v6 siblings when present: forge3d.scene (forge3d_scenes.py, 16 scenes)
and forge3d.tool_search (forge3d_tools.py, Arabic tool search). Every
use of those two is hasattr/try-guarded: without them the home screen
falls back to the classic templates/shapes and never breaks.
"""

import os

import bpy
from bpy.app.handlers import persistent
from bpy.types import Header, Operator, Panel

bl_info = {
    "name": "Forge 3D Studio (phone-first UI)",
    "author": "Forge 3D",
    "version": (9, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "Phone-first workspace: huge touch toolbar with "
                   "scenes + Arabic tool search, home screen with the "
                   "16 categorized scenes/models, calm dark gold.",
}

GOLD = (0.79, 0.66, 0.42)
_done = {"reshaped": False, "home_shown": False, "maximized": False,
         "bottom_strip": False}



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

def _set(obj, attr, value):
    if obj is None or not hasattr(obj, attr):
        return False
    try:
        setattr(obj, attr, value)
        return True
    except Exception:
        return False


# ------------------------------------------- v7 guarded sibling operators
def _op_exists(idname):
    """True only if bpy.ops.<idname> really exists (hasattr-guarded).

    Same approach as forge3d_tools.py: sibling scripts (scenes/tools/
    stage-D) may be absent, and a missing operator must never break
    drawing the home screen or the toolbar.
    """
    try:
        node = bpy.ops
        for part in idname.split("."):
            if not hasattr(node, part):
                return False
            node = getattr(node, part)
        return callable(node)
    except Exception:
        return False


def _btn(layout, idname, text, icon=None):
    """Draw a big Arabic button only if its operator exists.

    Returns the operator properties (so callers can set .kind/.action)
    or None when the operator is missing / drawing failed. An unknown
    icon name retries without an icon instead of raising.
    """
    if not _op_exists(idname):
        return None
    try:
        if icon:
            return layout.operator(idname, text=A(text), icon=icon)
        return layout.operator(idname, text=A(text))
    except Exception:
        try:
            return layout.operator(idname, text=A(text))
        except Exception:
            return None


def _set_prop(props, attr, value):
    if props is None:
        return False
    try:
        setattr(props, attr, value)
        return True
    except Exception:
        return False


# The 16 v6 scenes (forge3d_scenes.py SCENES): kind, Arabic label, icon,
# grouped exactly as that file categorizes them (مشاهد/موديلات/طبيعة).
_SCENE_GROUPS = (
    ("مشاهد", (
        ("LIVING_ROOM", "غرفة معيشة", "HOME"),
        ("OFFICE", "مكتب عمل", "CAMERA_DATA"),
        ("KITCHEN", "مطبخ", "MATERIAL"),
        ("CITY", "مدينة صغيرة", "WORLD"),
        ("CASTLE", "قلعة", "MESH_CONE"),
        ("HOUSE", "بيت ريفي", "HOME"),
    )),
    ("موديلات", (
        ("CHARACTER", "شخصية بسيطة", "ARMATURE_DATA"),
        ("CAR", "سيارة", "AUTO"),
        ("ROBOT", "روبوت", "MODIFIER"),
        ("AIRPLANE", "طائرة", "RENDER_STILL"),
        ("HEADPHONES", "سماعات", "MESH_UVSPHERE"),
        ("LOGO", "شعار ثلاثي", "FONT_DATA"),
        # v9: bottle last so the Android Ctrl/Alt touch overlay
        # (bottom-left) no longer covers it in the home grid.
        ("BOTTLE", "زجاجة عطر", "MESH_CYLINDER"),
    )),
    ("طبيعة", (
        ("LAKE_FOREST", "بحيرة وغابة", "WORLD"),
        ("MOUNTAINS", "جبال وبحيرة", "MESH_CONE"),
        ("GARDEN", "حديقة وشجرة", "MESH_UVSPHERE"),
    )),
)

# Classic quick templates (stage D) and primitive shapes, kept as the
# fallback / secondary tabs so nothing from v6 home is lost.
_CLASSIC_TEMPLATES = (
    ("PRODUCT", "منتج", "PACKAGE"),
    ("ROOM", "غرفة", "HOME"),
    ("ISLAND", "جزيرة", "WORLD"),
    ("CHARACTER", "شخصية", "ARMATURE_DATA"),
    ("CAR", "سيارة", "AUTO"),
    ("LOGO", "شعار", "FONT_DATA"),
)
_SHAPES = (
    ("ADD_CUBE", "مكعب", "MESH_CUBE", "mesh.primitive_cube_add"),
    ("ADD_SPHERE", "كرة", "MESH_UVSPHERE",
     "mesh.primitive_uv_sphere_add"),
    ("ADD_CYLINDER", "أسطوانة", "MESH_CYLINDER",
     "mesh.primitive_cylinder_add"),
    ("ADD_CONE", "مخروط", "MESH_CONE", "mesh.primitive_cone_add"),
    ("ADD_TORUS", "حلقة", "MESH_TORUS", "mesh.primitive_torus_add"),
    ("ADD_PLANE", "سطح", "MESH_PLANE", "mesh.primitive_plane_add"),
)


def _draw_scenes(layout, columns=4, scale_y=1.5):
    """Categorized 16-scene grid; returns how many buttons were drawn.

    Returns 0 (drawing nothing) when forge3d.scene is absent, so the
    caller can show the classic fallback instead of dead buttons.
    4 columns keep the dialog short enough for a phone (5 button rows:
    2 مشاهد + 2 موديلات + 1 طبيعة) while staying wide for touch.
    """
    if not _op_exists("forge3d.scene"):
        return 0
    drawn = 0
    for category, scenes in _SCENE_GROUPS:
        try:
            layout.label(text=A(category), icon="SCENE_DATA")
        except Exception:
            layout.label(text=A(category))
        grid = layout.grid_flow(row_major=True, columns=columns,
                                align=True)
        grid.scale_y = scale_y
        for kind, label, icon in scenes:
            props = _btn(grid, "forge3d.scene", label, icon)
            if props is not None and _set_prop(props, "kind", kind):
                drawn += 1
    return drawn


def _draw_classic_templates(layout, columns=3, scale_y=2.2):
    """Old one-tap templates; 0 drawn when forge3d.template is absent."""
    if not _op_exists("forge3d.template"):
        return 0
    grid = layout.grid_flow(row_major=True, columns=columns, align=True)
    grid.scale_y = scale_y
    drawn = 0
    for kind, label, icon in _CLASSIC_TEMPLATES:
        props = _btn(grid, "forge3d.template", label, icon)
        if props is not None and _set_prop(props, "kind", kind):
            drawn += 1
    return drawn


def _draw_shapes(layout, columns=3, scale_y=2.2):
    """Primitive shapes via stage-D, else core mesh operators."""
    grid = layout.grid_flow(row_major=True, columns=columns, align=True)
    grid.scale_y = scale_y
    drawn = 0
    for action, label, icon, fallback in _SHAPES:
        props = _btn(grid, "forge3d.model_action", label, icon)
        if props is not None:
            if _set_prop(props, "action", action):
                drawn += 1
        elif _btn(grid, fallback, label, icon) is not None:
            drawn += 1
    return drawn


# ------------------------------------------------------------------ prefs
def apply_big_ui():
    prefs = bpy.context.preferences
    view = prefs.view
    _set(view, "ui_scale", 1.45)
    _set(view, "ui_line_width", "THICK")
    _set(view, "show_splash", False)
    _set(view, "show_tooltips", True)
    # Bigger fonts everywhere (widget text, labels, titles, tooltips).
    try:
        style = prefs.ui_styles[0]
        for group, points in (("widget", 15), ("widget_label", 15),
                              ("panel_title", 17), ("tooltip", 14)):
            item = getattr(style, group, None)
            if item is not None:
                _set(item, "points", points)
                _set(item, "shadow", 0)
    except Exception as exc:
        print("Forge Studio: font scale skipped:", exc)


# ------------------------------------------------------------- workspaces
_KEEP = ("Layout", "Modeling", "Sculpting", "Shading", "Animation",
         "Rendering")


def tidy_workspaces():
    try:
        layout = bpy.data.workspaces.get("Layout")
        if layout is not None:
            layout.name = "Forge Studio"
    except Exception as exc:
        print("Forge Studio: workspaces skipped:", exc)


# ------------------------------------------------------------ screen shape
def _close_area(screen, drop_type):
    """Close an area so the viewport grows (area_join fails on T-junctions)."""
    drop = next((a for a in screen.areas if a.type == drop_type), None)
    if drop is None:
        return False
    try:
        win = bpy.context.window
        with bpy.context.temp_override(window=win, screen=screen, area=drop):
            bpy.ops.screen.area_close()
        return True
    except Exception as exc:
        print("Forge Studio: area_close %s skipped: %s" % (drop_type, exc))
        return False



def _phone_layout():
    """v13: real bottom bar without fullscreen maximize.

    area_split poll fails inside a maximized (fullscreen) area, so
    instead: convert the bottom DOPESHEET/TIMELINE area into the
    VIEW_3D bottom strip, and join PROPERTIES/OUTLINER into the main
    viewport. Result: viewport + bottom touch bar, full width.
    Returns True when only those two areas remain."""
    try:
        screen = bpy.context.screen
        if screen is None:
            return False
        main = _main_view3d(screen)
        if main is None:
            return False
        # Bottom strip from timeline/dopesheet area.
        for area in list(screen.areas):
            if area.type in ("DOPESHEET_EDITOR", "TIMELINE"):
                try:
                    area.type = "VIEW_3D"
                    space = area.spaces.active
                    _set(space, "show_region_ui", False)
                    _set(space, "show_region_toolbar", False)
                    _set(space, "show_region_header", False)
                    _set(space, "show_region_tool_header", True)
                    _set(space, "show_gizmo", False)
                    _set(space, "show_gizmo_navigate", False)
                    _set(space, "show_gizmo_tool", False)
                    overlay = getattr(space, "overlay", None)
                    _set(overlay, "show_overlays", False)
                    print("Forge Studio v13: timeline -> bottom strip",
                          area.width, area.height, flush=True)
                except Exception as exc:
                    print("Forge Studio v13: strip convert skipped:",
                          exc, flush=True)
        # Join desktop columns into the main viewport, one at a time.
        for _ in range(4):
            screen = bpy.context.screen
            main = _main_view3d(screen)
            drop = next((a for a in screen.areas
                         if a.type in ("PROPERTIES", "OUTLINER", "INFO")),
                        None)
            if drop is None or main is None:
                break
            try:
                win = bpy.context.window
                region = next((r for r in main.regions
                               if r.type == "WINDOW"), None)
                with bpy.context.temp_override(window=win, screen=screen,
                                               area=main, region=region):
                    # area_join keeps the SOURCE area (v11 evidence:
                    # source=drop kept Properties, removed viewport).
                    bpy.ops.screen.area_join(
                        source_xy=(main.x + main.width // 2,
                                   main.y + main.height // 2),
                        target_xy=(drop.x + drop.width // 2,
                                   drop.y + drop.height // 2))
                print("Forge Studio v13: joined desktop area, areas:",
                      [(a.type, a.width, a.height)
                       for a in bpy.context.screen.areas], flush=True)
            except Exception as exc:
                print("Forge Studio v13: area_join skipped:", exc,
                      flush=True)
                break
        areas = bpy.context.screen.areas
        ok = len(areas) <= 2 and all(a.type == "VIEW_3D" for a in areas)
        print("Forge Studio v13: phone layout ok:", ok,
              [(a.type, a.width, a.height) for a in areas], flush=True)
        if ok:
            _done["bottom_strip"] = True
            _done["maximized"] = True
        return ok
    except Exception as exc:
        print("Forge Studio v13: phone layout skipped:", exc, flush=True)
        return False


def reshape_screen():
    screen = bpy.context.screen
    if screen is None:
        return
    # Phone layout: viewport + one properties column. Drop the timeline
    # and outliner (desktop clutter); Forge panels live in the N-panel.
    # Areas are kept (closing them crashed on the emulator build);
    # desktop clutter is hidden via region flags below instead.
    for area in screen.areas:
        space = area.spaces.active
        if area.type == "VIEW_3D":
            _set(space, "show_region_toolbar", False)   # tiny desktop tools
            _set(space, "show_region_header", False)    # mode/menu header
            _set(space, "show_region_tool_header", True)  # our big toolbar
            _set(space, "show_region_ui", True)         # Forge panels, big touch
            for region in area.regions:
                if region.type == "UI":
                    _set(region, "active_panel_category", "Forge")
            _set(space, "show_gizmo", True)
            _set(space, "show_gizmo_navigate", True)
            _set(space, "show_gizmo_tool", True)
            try:
                space.shading.type = "MATERIAL"
                space.shading.use_scene_lights = True
                space.shading.use_scene_world = True
            except Exception:
                pass
            overlay = getattr(space, "overlay", None)
            _set(overlay, "show_stats", False)
            _set(overlay, "show_text", False)
            _set(overlay, "show_floor", True)
            _set(overlay, "show_axis_x", True)
            _set(overlay, "show_axis_y", True)
            _set(overlay, "show_cursor", False)
        elif area.type in ("PROPERTIES", "OUTLINER", "DOPESHEET_EDITOR",
                           "TIMELINE", "INFO"):
            _set(space, "show_region_header", False)
    # v5: hide the global status bar (Memory/VRAM/version strip).
    _set(screen, "show_statusbar", False)
    print("Forge Studio v13: areas before maximize:",
          [(a.type, a.width, a.height) for a in screen.areas], flush=True)
    # v5: maximize the 3D viewport with Blender's own fullscreen-area
    # operator (Focus/Maximize). This HIDES Outliner/Properties/Timeline
    # without closing or deleting any area (closing crashed in v4).
    # Fully reversible from the big toolbar "قوائم" button.
    if not _done["maximized"] and _phone_layout():
        return
    if not _done["maximized"] and len(screen.areas) > 1:
        view3d = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
        if view3d is not None:
            try:
                win = bpy.context.window
                with bpy.context.temp_override(window=win, screen=screen,
                                               area=view3d):
                    bpy.ops.screen.screen_full_area(use_hide_panels=False)
                _done["maximized"] = True
                print("Forge Studio v13: viewport maximized, areas now:",
                      [a.type for a in bpy.context.screen.areas], flush=True)
                _ensure_bottom_strip()
            except Exception as exc:
                print("Forge Studio v13: maximize skipped:", exc, flush=True)


# ------------------------------------------------------------- starter scene
def starter_scene():
    """Only for the untouched default file: a calm gold hero scene."""
    if bpy.data.filepath:
        return
    names = {o.name for o in bpy.data.objects}
    if names != {"Cube", "Camera", "Light"}:
        return
    try:
        cube = bpy.data.objects["Cube"]
        cube.name = "Forge Cube"
        cube.scale = (1.0, 1.0, 1.0)
        cube.rotation_euler = (0.0, 0.0, 0.6)
        bevel = cube.modifiers.new("ForgeBevel", "BEVEL")
        bevel.width = 0.08
        bevel.segments = 4
        mat = bpy.data.materials.new("Forge Gold")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*GOLD, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.55
            bsdf.inputs["Roughness"].default_value = 0.35
        cube.data.materials.append(mat)
        # Dark ground disc + soft area light for an elegant first frame.
        bpy.ops.mesh.primitive_circle_add(radius=4, fill_type="NGON",
                                          location=(0, 0, -1.02))
        ground = bpy.context.active_object
        ground.name = "Forge Ground"
        gmat = bpy.data.materials.new("Forge Ground Mat")
        gmat.use_nodes = True
        gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
        if gbsdf is not None:
            gbsdf.inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1)
            gbsdf.inputs["Roughness"].default_value = 0.9
        ground.data.materials.append(gmat)
        light = bpy.data.objects["Light"]
        light.data.type = "AREA"
        light.data.energy = 800
        light.data.size = 4
        light.location = (4, -3, 6)
        world = bpy.context.scene.world
        if world is not None:
            world.use_nodes = True
            bg = world.node_tree.nodes.get("Background")
            if bg is not None:
                bg.inputs[0].default_value = (0.02, 0.02, 0.025, 1)
                bg.inputs[1].default_value = 0.6
        for obj in bpy.data.objects:
            obj.select_set(False)
        bpy.context.view_layer.objects.active = cube
        cube.select_set(True)
    except Exception as exc:
        print("Forge Studio: starter scene skipped:", exc)


# ---------------------------------------------------------------- operators
class FORGE3D_OT_studio_search(Operator):
    """بحث أدوات عربي (يفتح forge3d.tool_search إن وُجد)"""
    bl_idname = "forge3d.studio_search"
    bl_label = A("بحث أدوات")
    bl_options = {"REGISTER"}

    def execute(self, context):
        # Wrapper so the toolbar/home «بحث» button always exists and
        # never crashes when forge3d_tools.py is not installed.
        if not _op_exists("forge3d.tool_search"):
            self.report({"WARNING"},
                        A("بحث الأدوات غير متاح في هذه النسخة"))
            return {"CANCELLED"}
        try:
            bpy.ops.forge3d.tool_search("INVOKE_DEFAULT")
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_scenes_home(Operator):
    """مشاهد وموديلات جاهزة — 16 مشهدًا مصنفًا بأزرار ضخمة"""
    bl_idname = "forge3d.scenes_home"
    bl_label = A("المشاهد الجاهزة")
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=760)

    def draw(self, context):
        layout = self.layout
        try:
            layout.label(text=A("مشاهد وموديلات جاهزة — نقرة واحدة"),
                         icon="SCENE_DATA")
        except Exception:
            layout.label(text=A("مشاهد وموديلات جاهزة — نقرة واحدة"))
        layout.label(text=A("يُضاف المشهد دون مسح عملك الحالي"))
        layout.separator()
        if _draw_scenes(layout, columns=4, scale_y=2.1) == 0:
            layout.label(text=A("مكتبة المشاهد غير متاحة في هذه النسخة"),
                         icon="INFO")
            layout.label(text=A("قوالب سريعة بديلة"))
            if _draw_classic_templates(layout) == 0:
                layout.label(text=A("أضف شكلًا وابدأ"))
                _draw_shapes(layout)
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 1.7
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        _btn(row, "forge3d.home", "شاشة البداية", "HOME")

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_home(Operator):
    """شاشة بداية Forge Studio: مشاهد 16 وبحث وأشكال بأزرار ضخمة"""
    bl_idname = "forge3d.home"
    bl_label = A("شاشة البداية")
    bl_options = {"REGISTER"}
    # Tabbed sections keep the dialog short on a phone: scenes first
    # (the v7 default), shapes and classic templates one tap away
    # instead of one very tall scrolling dialog.
    section: bpy.props.EnumProperty(
        items=[
            ("SCENES", A("مشاهد جاهزة"), ""),
            ("SHAPES", A("أشكال"), ""),
            ("CLASSIC", A("قوالب سريعة"), ""),
        ],
        default="SCENES")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=760)

    def draw(self, context):
        layout = self.layout
        try:
            layout.label(text=A("Forge 3D Studio — صمّم من هاتفك"),
                         icon="MESH_CUBE")
        except Exception:
            layout.label(text=A("Forge 3D Studio — صمّم من هاتفك"))
        layout.label(text=A("اختر مشهدًا جاهزًا أو ابحث عن أداة وابدأ فورًا"))
        # Quick actions: search + scenes + open + help, all guarded.
        # Heights trimmed after emulator test: at 2.3/2.0/2.1 the
        # nature category + OK fell below the phone screen fold.
        row = layout.row(align=True)
        row.scale_y = 1.45
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        _btn(row, "forge3d.scenes_home", "المشاهد", "SCENE_DATA")
        _btn(row, "wm.open_mainfile", "فتح مشروع", "FILE_FOLDER")
        _btn(row, "forge3d.help_ar", "تعليمات", "HELP")
        layout.separator()
        # Section tabs (redraws the dialog with the chosen section).
        try:
            tabs = layout.row(align=True)
            tabs.scale_y = 1.35
            tabs.prop(self, "section", expand=True)
        except Exception:
            pass
        section = getattr(self, "section", "SCENES")
        if section not in ("SCENES", "SHAPES", "CLASSIC"):
            section = "SCENES"
        layout.separator()
        if section == "SHAPES":
            layout.label(text=A("أضف شكلًا"), icon="ADD")
            _draw_shapes(layout, columns=3, scale_y=2.3)
        elif section == "CLASSIC":
            layout.label(text=A("قوالب سريعة — نقرة واحدة"),
                         icon="SCENE_DATA")
            if _draw_classic_templates(layout, columns=3,
                                       scale_y=2.3) == 0:
                layout.label(text=A("القوالب السريعة غير متاحة هنا"),
                             icon="INFO")
                _draw_shapes(layout, columns=3, scale_y=2.3)
        else:
            layout.label(text=A("مشاهد وموديلات جاهزة"),
                         icon="SCENE_DATA")
            if _draw_scenes(layout, columns=4, scale_y=1.18) == 0:
                # No scenes script: classic templates take its place
                # so the first screen is never empty or broken.
                layout.label(
                    text=A("مكتبة المشاهد غير متاحة — قوالب سريعة بديلة"),
                    icon="INFO")
                if _draw_classic_templates(layout, columns=3,
                                           scale_y=2.3) == 0:
                    _draw_shapes(layout, columns=3, scale_y=2.3)

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_mode(Operator):
    bl_idname = "forge3d.studio_mode"
    bl_label = A("وضع العمل")
    mode: bpy.props.EnumProperty(items=[
        ("OBJECT", "مجسّم", ""), ("EDIT", "تحرير", ""),
        ("SCULPT", "نحت", "")])

    def execute(self, context):
        try:
            bpy.ops.object.mode_set(mode=self.mode)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}



class FORGE3D_OT_animate_preset(Operator):
    """حركة جاهزة بنقرة: دوران أو نطاط للمجسّم المحدد"""
    bl_idname = "forge3d.animate_preset"
    bl_label = A("حركة جاهزة")
    kind: bpy.props.EnumProperty(items=[
        ("SPIN", "دوران", ""), ("BOUNCE", "نطاط", ""),
        ("FLOAT", "طفو", "")])

    def execute(self, context):
        obj = context.active_object
        if obj is None:
            self.report({"WARNING"}, A("اختر مجسّمًا أولًا"))
            return {"CANCELLED"}
        try:
            scene = context.scene
            scene.frame_start = 1
            scene.frame_end = 96
            if obj.animation_data is None:
                obj.animation_data_create()
            base_z = obj.location.z
            base_rot = obj.rotation_euler.z
            if self.kind == "SPIN":
                obj.rotation_euler.z = base_rot
                obj.keyframe_insert("rotation_euler", frame=1)
                obj.rotation_euler.z = base_rot + 6.283185307179586
                obj.keyframe_insert("rotation_euler", frame=96)
            else:
                amp = 0.8 if self.kind == "BOUNCE" else 0.35
                for frame, dz in ((1, 0.0), (24, amp), (48, 0.0),
                                  (72, amp), (96, 0.0)):
                    obj.location.z = base_z + dz
                    obj.keyframe_insert("location", frame=frame)
            obj.location.z = base_z
            obj.rotation_euler.z = base_rot
            scene.frame_set(1)
            print("Forge Studio v13: animation preset", self.kind,
                  "on", obj.name, flush=True)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_toggle_desktop(Operator):
    """إظهار/إخفاء قوائم سطح المكتب (Outliner/Properties/Timeline)"""
    bl_idname = "forge3d.toggle_desktop"
    bl_label = A("قوائم / رجوع")
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            screen = context.screen
            main = _main_view3d(screen) if screen else None
            if main is not None:
                with bpy.context.temp_override(
                        window=context.window, screen=screen, area=main):
                    bpy.ops.screen.screen_full_area(
                        use_hide_panels=False)
            else:
                bpy.ops.screen.screen_full_area(use_hide_panels=False)
            screen = context.screen
            if screen is not None and hasattr(screen, "show_statusbar"):
                screen.show_statusbar = len(screen.areas) > 2
            _done["maximized"] = len(context.screen.areas) <= 2
            if len(context.screen.areas) == 1:
                # Back to the phone layout: restore the bottom strip.
                if not bpy.app.timers.is_registered(
                        _ensure_bottom_strip):
                    bpy.app.timers.register(_ensure_bottom_strip,
                                            first_interval=0.8,
                                            persistent=True)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


# ------------------------------------------------------------- big toolbar
def _draw_big_toolbar(self, context):
    # v7: 12 buttons (added «مشاهد» + «بحث», dropped تحرير/نسخ).
    # Short labels (بداية/أضف/حرّك/دوّر/كبّر) at full scale_x = 1.0:
    # emulator-verified readable with «حفظ» complete at the edge.
    # Every button is _btn-guarded; stage-D actions fall back to core
    # operators so the bar still works without the sibling scripts.
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.5
    row.scale_x = 1.0
    _btn(row, "forge3d.home", "بداية", "HOME")
    _btn(row, "forge3d.scenes_home", "مشاهد", "SCENE_DATA")
    _btn(row, "forge3d.studio_search", "بحث", "VIEWZOOM")
    props = _btn(row, "forge3d.model_action", "أضف", "ADD")
    if props is not None:
        _set_prop(props, "action", "ADD_CUBE")
    else:
        _btn(row, "mesh.primitive_cube_add", "أضف", "ADD")
    _btn(row, "transform.translate", "حرّك", "ORIENTATION_GLOBAL")
    _btn(row, "transform.rotate", "دوّر",
         "DRIVER_ROTATIONAL_DIFFERENCE")
    _btn(row, "transform.resize", "كبّر", "FULLSCREEN_ENTER")
    props = _btn(row, "forge3d.studio_mode", "نحت", "SCULPTMODE_HLT")
    _set_prop(props, "mode", "SCULPT")
    props = _btn(row, "forge3d.shortcut", "حذف", "TRASH")
    if props is not None:
        _set_prop(props, "action", "DELETE")
    else:
        _btn(row, "object.delete", "حذف", "TRASH")
    try:
        row.operator("ed.undo", text="", icon="LOOP_BACK")
    except Exception:
        _btn(row, "ed.undo", "تراجع", "LOOP_BACK")
    # v9: clearer way back — when desktop areas are shown the same
    # button reads «رجوع» (back to the phone layout), else «قوائم».
    try:
        desktop_shown = len(context.screen.areas) > 2
    except Exception:
        desktop_shown = False
    _btn(row, "forge3d.toggle_desktop",
         "رجوع" if desktop_shown else "قوائم", "FULLSCREEN_EXIT")
    # «حفظ» stays last and always present (core fallback included).
    props = _btn(row, "forge3d.shortcut", "حفظ", "FILE_TICK")
    if props is not None:
        _set_prop(props, "action", "SAVE")
    else:
        _btn(row, "wm.save_as_mainfile", "حفظ", "FILE_TICK")


# ------------------------------------------------------- v9 bottom bar
def _main_view3d(screen):
    """Largest VIEW_3D area (the viewport, never the bottom strip)."""
    areas = [a for a in screen.areas if a.type == "VIEW_3D"]
    return max(areas, key=lambda a: a.width * a.height) if areas else None


def _draw_bottom_bar(self, context):
    """Big touch bottom bar: drawn in the tool-header of the short
    bottom strip area created by _ensure_bottom_strip()."""
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.25
    row.scale_x = 1.0
    _btn(row, "forge3d.scenes_home", "مشاهد", "SCENE_DATA")
    _btn(row, "forge3d.studio_search", "بحث", "VIEWZOOM")
    props = _btn(row, "forge3d.model_action", "أضف", "ADD")
    if props is not None:
        _set_prop(props, "action", "ADD_CUBE")
    else:
        _btn(row, "mesh.primitive_cube_add", "أضف", "ADD")
    _btn(row, "transform.translate", "حرّك", "ORIENTATION_GLOBAL")
    _btn(row, "transform.rotate", "دوّر",
         "DRIVER_ROTATIONAL_DIFFERENCE")
    _btn(row, "transform.resize", "كبّر", "FULLSCREEN_ENTER")
    props = _btn(row, "forge3d.studio_mode", "نحت", "SCULPTMODE_HLT")
    _set_prop(props, "mode", "SCULPT")
    props = _btn(row, "forge3d.shortcut", "حفظ", "FILE_TICK")
    if props is not None:
        _set_prop(props, "action", "SAVE")
    else:
        _btn(row, "wm.save_as_mainfile", "حفظ", "FILE_TICK")
    props = _btn(row, "forge3d.quick_export", "تصدير", "EXPORT")
    if props is not None:
        _set_prop(props, "kind", "GLB")
    else:
        _btn(row, "render.render", "تصوير", "RENDER_STILL")
    try:
        desktop_shown = len(context.screen.areas) > 2
    except Exception:
        desktop_shown = False
    _btn(row, "forge3d.toggle_desktop",
         "رجوع" if desktop_shown else "قوائم", "FULLSCREEN_EXIT")


def _draw_phone_bar(self, context):
    """One header draw for both bars: short area = bottom strip."""
    try:
        height = context.area.height if context.area else 9999
    except Exception:
        height = 9999
    if height < 240:
        _draw_bottom_bar(self, context)
    else:
        _draw_big_toolbar(self, context)


class FORGE3D_HT_phone_bar(Header):
    """Replaces Blender's English tool header (Options/mode icons)
    with the Arabic phone bars (top + bottom strip)."""
    bl_space_type = "VIEW_3D"
    bl_region_type = "TOOL_HEADER"

    def draw(self, context):
        _draw_phone_bar(self, context)


def _ensure_bottom_strip():
    """Split a short strip area under the maximized viewport.

    Real Blender mechanism: screen.area_split on the maximized
    viewport; the strip is a VIEW_3D area whose only visible region
    is its tool-header, which draws the big bottom touch bar.
    Returns True when the strip exists afterwards.
    """
    try:
        screen = bpy.context.screen
        if screen is None:
            return False
        view3d_areas = [a for a in screen.areas if a.type == "VIEW_3D"]
        strip = next((a for a in view3d_areas if a.height < 240), None)
        if strip is not None and len(screen.areas) == 2:
            return True
        if len(screen.areas) != 1 or not view3d_areas:
            print("Forge Studio v13: bottom strip skipped, areas:",
                  [(a.type, a.height) for a in screen.areas], flush=True)
            return False
        main = view3d_areas[0]
        print("Forge Studio v13: regions:",
              [(r.type, r.width, r.height) for r in main.regions],
              flush=True)
        win = bpy.context.window
        with bpy.context.temp_override(window=win, screen=screen,
                                       area=main):
            bpy.ops.screen.area_split(direction="HORIZONTAL",
                                      factor=0.13)
        areas = [a for a in bpy.context.screen.areas
                 if a.type == "VIEW_3D"]
        print("Forge Studio v13: after split:",
              [(a.type, a.width, a.height, a.y)
               for a in bpy.context.screen.areas], flush=True)
        if len(areas) < 2:
            return False
        strip = min(areas, key=lambda a: a.height)
        main = max(areas, key=lambda a: a.height)
        space = strip.spaces.active
        _set(space, "show_region_ui", False)
        _set(space, "show_region_toolbar", False)
        _set(space, "show_region_header", False)
        _set(space, "show_region_tool_header", True)
        _set(space, "show_gizmo", False)
        _set(space, "show_gizmo_navigate", False)
        _set(space, "show_gizmo_tool", False)
        overlay = getattr(space, "overlay", None)
        _set(overlay, "show_overlays", False)
        try:
            space.shading.type = "SOLID"
            space.shading.light = "FLAT"
            space.shading.color_type = "SINGLE"
            space.shading.single_color = (0.06, 0.06, 0.07)
        except Exception:
            pass
        mspace = main.spaces.active
        _set(mspace, "show_region_ui", True)
        _set(mspace, "show_region_tool_header", True)
        for region in main.regions:
            if region.type == "UI":
                _set(region, "active_panel_category", "Forge")
        _done["bottom_strip"] = True
        print("Forge Studio v13: bottom strip ready, strip height:",
              strip.height, flush=True)
        return True
    except Exception as exc:
        print("Forge Studio v13: bottom strip skipped:", exc, flush=True)
        return False



_strip_tries = {"n": 0}


def _bottom_strip_retry():
    """v13: reshape runs while areas are still 4 (maximize placeholders),
    so the strip split is retried until the single maximized VIEW_3D
    settles; then area_split creates the real bottom touch bar."""
    _strip_tries["n"] += 1
    try:
        if _ensure_bottom_strip():
            try:
                screen = bpy.context.screen
                strip = min((a for a in screen.areas
                             if a.type == "VIEW_3D"),
                            key=lambda a: a.height)
                space = strip.spaces.active
                _set(space, "show_region_ui", False)
                _set(space, "show_region_toolbar", False)
                _set(space, "show_region_header", False)
                _set(space, "show_region_tool_header", True)
                _set(space, "show_gizmo", False)
                _set(space, "show_gizmo_navigate", False)
                _set(space, "show_gizmo_tool", False)
                overlay = getattr(space, "overlay", None)
                _set(overlay, "show_overlays", False)
                space.shading.type = "SOLID"
                space.shading.light = "FLAT"
                space.shading.color_type = "SINGLE"
                space.shading.single_color = (0.05, 0.05, 0.06)
                print("Forge Studio v13: strip reconfigured",
                      strip.width, strip.height, flush=True)
            except Exception as exc:
                print("Forge Studio v13: strip reconfig skipped:",
                      exc, flush=True)
            print("Forge Studio v13: bottom strip ready on try",
                  _strip_tries["n"], flush=True)
            return None
    except Exception as exc:
        print("Forge Studio v13: strip retry skipped:", exc, flush=True)
    if _strip_tries["n"] < 8:
        return 2.0
    return None


def _hide_desktop_panels():
    """Unregister core N-panel categories Item/Tool/View/Animation.

    Only VIEW_3D UI-region panels in those English categories are
    removed (children first); every Forge panel stays. Guarded per
    class so one failure never blocks startup. Desktop areas can
    still be shown with «قوائم»; these tabs return on next launch
    only if this step is removed.
    """
    targets = []
    seen = set()
    stack = list(Panel.__subclasses__())
    while stack:
        cls = stack.pop()
        if id(cls) in seen:
            continue
        seen.add(id(cls))
        stack.extend(cls.__subclasses__())
        try:
            if (getattr(cls, "bl_space_type", "") == "VIEW_3D"
                    and getattr(cls, "bl_region_type", "") == "UI"
                    and getattr(cls, "bl_category", "")
                    in ("Item", "Tool", "View", "Animation")):
                targets.append(cls)
        except Exception:
            pass
    targets.sort(key=lambda c: 0 if getattr(c, "bl_parent_id", "")
                 else 1)
    removed = []
    for cls in targets:
        try:
            bpy.utils.unregister_class(cls)
            removed.append(cls.__name__)
        except Exception:
            pass
    print("Forge Studio v13: desktop N-panel tabs hidden, removed",
          len(removed), "panels:", removed, flush=True)
    try:
        cats = sorted({getattr(c, "bl_category", "?") for c in targets})
        print("Forge Studio v13: removed categories:", cats, flush=True)
        remain = {}
        stack = list(Panel.__subclasses__())
        seen2 = set()
        while stack:
            c = stack.pop()
            if id(c) in seen2:
                continue
            seen2.add(id(c)); stack.extend(c.__subclasses__())
            if (getattr(c, "bl_space_type", "") == "VIEW_3D"
                    and getattr(c, "bl_region_type", "") == "UI"):
                remain.setdefault(getattr(c, "bl_category", "?"),
                                  []).append(c.__name__)
        print("Forge Studio v13: remaining UI categories:",
              {k: v[:6] for k, v in sorted(remain.items())}, flush=True)
    except Exception:
        pass
    return len(removed)


# ------------------------------------------------------------------ panels
class _StudioPanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"


class FORGE3D_PT_studio_create(_StudioPanel):
    bl_label = A("1 إنشاء")
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.3
        col.operator("forge3d.home", text=A("شاشة البداية والقوالب"),
                     icon="HOME")
        # v7: scenes library + Arabic tool search, one tap from here.
        row = layout.row(align=True)
        row.scale_y = 2.3
        _btn(row, "forge3d.scenes_home", "مشاهد جاهزة", "SCENE_DATA")
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        # Guarded helpers: shapes fall back to core primitives and
        # classic templates simply vanish if stage-D is absent.
        _draw_shapes(layout, columns=2, scale_y=2.2)
        layout.label(text=A("قوالب مشاهد"), icon="SCENE_DATA")
        if _draw_classic_templates(layout, columns=2, scale_y=2.2) == 0:
            layout.label(text=A("المشاهد الجاهزة من زر مشاهد بالأعلى"),
                         icon="INFO")


class FORGE3D_PT_studio_edit(_StudioPanel):
    bl_label = A("2 تحرير ونحت")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 1

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        grid.operator("forge3d.studio_mode", text=A("مجسّم"),
                      icon="OBJECT_DATAMODE").mode = "OBJECT"
        grid.operator("forge3d.studio_mode", text=A("تحرير"),
                      icon="EDITMODE_HLT").mode = "EDIT"
        grid.operator("forge3d.studio_mode", text=A("نحت"),
                      icon="SCULPTMODE_HLT").mode = "SCULPT"
        grid.operator("forge3d.shortcut", text=A("توسيط"),
                      icon="FULLSCREEN_ENTER").action = "FRAME_ALL"
        layout.label(text=A("أدوات نحت لمسية"), icon="BRUSH_DATA")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.0
        for kind, label in (("DRAW", "رسم"), ("CLAY", "طين"),
                            ("SMOOTH", "تنعيم"), ("GRAB", "سحب"),
                            ("PINCH", "ضغط"), ("CREASE", "تجعيد"),
                            ("FLATTEN", "تسطيح"), ("SCRAPE", "كشط")):
            grid.operator("forge3d.sculpt_tool", text=A(label)).kind = kind
        layout.label(text=A("نمذجة مبسطة"), icon="MODIFIER")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.0
        for action, label in (("SUBDIVIDE", "تقسيم"), ("MIRROR", "مرآة"),
                              ("ARRAY", "تكرار"), ("SOLIDIFY", "سماكة"),
                              ("BEVEL", "حواف ناعمة"), ("SMOOTH", "تنعيم")):
            grid.operator("forge3d.model_action", text=A(label)).action = action


class FORGE3D_PT_studio_look(_StudioPanel):
    bl_label = A("3 خامات وإضاءة")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 2

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("خامة بنقرة"), icon="MATERIAL")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.0
        for kind, label in (("GOLD", "ذهبي"), ("CHROME", "كروم"),
                            ("MARBLE", "رخام"), ("WOOD", "خشب"),
                            ("GLASS", "زجاج"), ("NEON", "نيون"),
                            ("CLAY", "طين"), ("MATTE_BLACK", "أسود مطفي")):
            grid.operator("forge3d.material", text=A(label)).kind = kind
        layout.label(text=A("إضاءة جاهزة"), icon="LIGHT_SUN")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.0
        for kind, label in (("THREE_POINT", "استوديو"), ("SUNSET", "غروب"),
                            ("SOFTBOX", "سوفت بوكس"), ("NEON", "نيون ليلي")):
            grid.operator("forge3d.lighting", text=A(label)).kind = kind
        row = layout.row(align=True)
        row.scale_y = 2.0
        for mode, label in (("SOLID", "مصمت"), ("MATERIAL", "خامات"),
                            ("RENDERED", "معاينة")):
            row.operator("forge3d.shading", text=A(label)).mode = mode


class FORGE3D_PT_studio_finish(_StudioPanel):
    bl_label = A("4 حفظ وتصدير")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 3

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.3
        col.operator("forge3d.shortcut", text=A("حفظ المشروع"),
                     icon="FILE_TICK").action = "SAVE"
        col.operator("wm.open_mainfile", text=A("فتح مشروع"),
                     icon="FILE_FOLDER")
        col.operator("render.render", text=A("تصوير"),
                     icon="RENDER_STILL")
        layout.label(text=A("تصدير بنقرة"), icon="EXPORT")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.0
        for fmt, label in (("GLB", "GLB"), ("OBJ", "OBJ"),
                           ("BLEND", ".blend")):
            try:
                grid.operator("forge3d.export_one_tap",
                              text=A(label)).kind = fmt
            except Exception:
                pass
        col = layout.column(align=True)
        col.scale_y = 2.0
        layout.label(text=A("حركات جاهزة"), icon="PLAY")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.0
        for kind, label in (("SPIN", "دوران"), ("BOUNCE", "نطاط"),
                            ("FLOAT", "طفو")):
            try:
                grid.operator("forge3d.animate_preset",
                              text=A(label)).kind = kind
            except Exception:
                pass
        col.operator("forge3d.help_ar", text=A("تعليمات عربية"), icon="HELP")


_CLASSES = (FORGE3D_OT_studio_search, FORGE3D_OT_scenes_home,
            FORGE3D_OT_home, FORGE3D_OT_mode, FORGE3D_OT_animate_preset,
            FORGE3D_OT_toggle_desktop, FORGE3D_PT_studio_create,
            FORGE3D_PT_studio_edit, FORGE3D_PT_studio_look,
            FORGE3D_PT_studio_finish)


# ------------------------------------------------------------------ startup
def _mark_phone_setup_done():
    """Studio home replaces the old Phone Setup dialog."""
    try:
        import json
        folder = bpy.utils.user_resource("CONFIG", create=True)
        path = os.path.join(folder, "forge3d_phone.json")
        data = {}
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            pass
        data["first_run_done"] = True
        data["ui_scale"] = 1.45
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
    except Exception as exc:
        print("Forge Studio: phone config mark skipped:", exc)


def _deferred():
    _mark_phone_setup_done()
    try:
        print("Forge Studio step: apply_big_ui()", flush=True)
        apply_big_ui()
    except Exception as exc:
        print("Forge Studio: big UI skipped:", exc)
    # Close splash / Quick Setup if it is up, then save prefs so the
    # desktop quick-setup never returns on this device.
    for op in ("splash_close",):
        try:
            getattr(bpy.ops.wm, op)()
        except Exception:
            pass
    try:
        _hide_desktop_panels()  # v13: catch Item panels registered late
    except Exception as exc:
        print("Forge Studio v13: late panel hide skipped:", exc)
    try:
        print("Forge Studio step: tidy_workspaces()", flush=True)
        tidy_workspaces()
        print("Forge Studio step: reshape_screen()", flush=True)
        reshape_screen()
        print("Forge Studio step: starter_scene()", flush=True)
        starter_scene()
        _done["reshaped"] = True
    except Exception as exc:
        print("Forge Studio: reshape skipped:", exc)
    try:
        bpy.ops.wm.save_userpref()
    except Exception as exc:
        print("Forge Studio: save_userpref skipped:", exc)
    if not bpy.app.timers.is_registered(_bottom_strip_retry):
        bpy.app.timers.register(_bottom_strip_retry, first_interval=1.0,
                                persistent=True)
    if not bpy.app.timers.is_registered(_activate_forge_tab):
        bpy.app.timers.register(_activate_forge_tab, first_interval=3.0,
                                persistent=True)
    if not _done["home_shown"] and os.environ.get("FORGE3D_NO_HOME") != "1":
        _done["home_shown"] = True
        # v5 test fix: invoking the dialog in the same tick as
        # screen_full_area() left it invisible on the emulator (timer
        # context area is the EMPTY placeholder). Show it from a later
        # timer with an explicit VIEW_3D override.
        if not bpy.app.timers.is_registered(_show_home):
            bpy.app.timers.register(_show_home, first_interval=2.5,
                                    persistent=True)
    return None


_forge_tab_tries = {"n": 0}


def _activate_forge_tab():
    """Open the Forge sidebar tab by default (not Item/Transform)."""
    _forge_tab_tries["n"] += 1
    try:
        for area in bpy.context.screen.areas:
            if area.type != "VIEW_3D":
                continue
            for region in area.regions:
                if region.type == "UI":
                    try:
                        region.active_panel_category = "Forge"
                        print("Forge Studio v13: Forge tab active",
                              flush=True)
                    except Exception as exc:
                        print("Forge Studio v13: tab activate skipped:",
                              exc, flush=True)
    except Exception as exc:
        print("Forge Studio v13: tab timer skipped:", exc, flush=True)
    # Retry a few times: the region is rebuilt after screen_full_area.
    if _forge_tab_tries["n"] < 4:
        return 2.0
    return None


def _show_home():
    try:
        screen = bpy.context.screen
        view3d = _main_view3d(screen)
        print("Forge Studio step: home (deferred), areas:",
              [a.type for a in screen.areas], flush=True)
        if view3d is not None:
            with bpy.context.temp_override(window=bpy.context.window,
                                           screen=screen, area=view3d):
                bpy.ops.forge3d.home("INVOKE_DEFAULT")
        else:
            bpy.ops.forge3d.home("INVOKE_DEFAULT")
        print("Forge Studio: home dialog invoked", flush=True)
    except Exception as exc:
        print("Forge Studio: home skipped:", exc, flush=True)
    return None


@persistent
def _on_load(_filepath):
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            print("Forge Studio: cannot register %s: %s"
                  % (cls.__name__, exc))
    # v9: replace Blender's English tool header (Options + tiny mode
    # icons) with our Arabic phone bar; fall back to appending.
    try:
        bpy.utils.unregister_class(bpy.types.VIEW3D_HT_tool_header)
        bpy.utils.register_class(FORGE3D_HT_phone_bar)
        print("Forge Studio v13: English tool header replaced",
              flush=True)
    except Exception as exc:
        print("Forge Studio v13: header replace skipped:", exc,
              flush=True)
        try:
            bpy.types.VIEW3D_HT_tool_header.append(_draw_phone_bar)
        except Exception as exc2:
            print("Forge Studio: toolbar skipped:", exc2)
    try:
        _hide_desktop_panels()
    except Exception as exc:
        print("Forge Studio v13: hide desktop panels skipped:", exc,
              flush=True)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    apply_big_ui()
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    print("Forge 3D Studio v13: Arabic panels, bottom touch bar, "
          "desktop tabs hidden")


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    try:
        bpy.types.VIEW3D_HT_tool_header.remove(_draw_phone_bar)
    except Exception:
        pass
    try:
        bpy.utils.unregister_class(FORGE3D_HT_phone_bar)
    except Exception:
        pass
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
