# Forge 3D Studio v5 — phone-first workspace, desktop areas hidden
# SPDX-License-Identifier: GPL-3.0-or-later
"""واجهة هاتف كاملة: أزرار لمس ضخمة، شريط أدوات كبير، شاشة بداية
Forge Studio، قوالب وموديلات بنقرة، بلا قوائم سطح مكتب صغيرة.

Defensive: every step is isolated; a failure never blocks startup.
Loads after forge3d_phone.py / forge3d_stage_d.py (alphabetical) and
reuses their operators (forge3d.template / material / lighting /
model_action / sculpt_tool / shortcut / export_one_tap ...).
"""

import os

import bpy
from bpy.app.handlers import persistent
from bpy.types import Operator, Panel

bl_info = {
    "name": "Forge 3D Studio (phone-first UI)",
    "author": "Forge 3D",
    "version": (5, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "Phone-first workspace: huge touch toolbar, home "
                   "screen, one-tap templates/models, calm dark gold.",
}

GOLD = (0.79, 0.66, 0.42)
_done = {"reshaped": False, "home_shown": False, "maximized": False}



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
    print("Forge Studio v5: areas before maximize:",
          [(a.type, a.width, a.height) for a in screen.areas], flush=True)
    # v5: maximize the 3D viewport with Blender's own fullscreen-area
    # operator (Focus/Maximize). This HIDES Outliner/Properties/Timeline
    # without closing or deleting any area (closing crashed in v4).
    # Fully reversible from the big toolbar "قوائم" button.
    if not _done["maximized"] and len(screen.areas) > 1:
        view3d = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
        if view3d is not None:
            try:
                win = bpy.context.window
                with bpy.context.temp_override(window=win, screen=screen,
                                               area=view3d):
                    bpy.ops.screen.screen_full_area(use_hide_panels=False)
                _done["maximized"] = True
                print("Forge Studio v5: viewport maximized, areas now:",
                      [a.type for a in bpy.context.screen.areas], flush=True)
            except Exception as exc:
                print("Forge Studio v5: maximize skipped:", exc, flush=True)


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
class FORGE3D_OT_home(Operator):
    """شاشة بداية Forge Studio بأزرار ضخمة"""
    bl_idname = "forge3d.home"
    bl_label = "Forge Studio Home"
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=640)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("Forge 3D Studio — صمّم من هاتفك"),
                     icon="MESH_CUBE")
        layout.label(text=A("اختر قالبًا جاهزًا أو أضف شكلًا وابدأ فورًا"))
        layout.separator()
        layout.label(text=A("قوالب مشاهد جاهزة — نقرة واحدة"), icon="SCENE_DATA")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.2
        for kind, label, icon in (
                ("PRODUCT", "منتج", "PACKAGE"),
                ("ROOM", "غرفة", "HOME"),
                ("ISLAND", "جزيرة", "WORLD"),
                ("CHARACTER", "شخصية", "ARMATURE_DATA"),
                ("CAR", "سيارة", "AUTO"),
                ("LOGO", "شعار", "FONT_DATA")):
            grid.operator("forge3d.template", text=A(label),
                          icon=icon).kind = kind
        layout.separator()
        layout.label(text=A("أضف شكلًا"), icon="ADD")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.2
        for action, label, icon in (
                ("ADD_CUBE", "مكعب", "MESH_CUBE"),
                ("ADD_SPHERE", "كرة", "MESH_UVSPHERE"),
                ("ADD_CYLINDER", "أسطوانة", "MESH_CYLINDER"),
                ("ADD_CONE", "مخروط", "MESH_CONE"),
                ("ADD_TORUS", "حلقة", "MESH_TORUS"),
                ("ADD_PLANE", "سطح", "MESH_PLANE")):
            grid.operator("forge3d.model_action", text=A(label),
                          icon=icon).action = action
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 2.4
        row.operator("wm.open_mainfile", text=A("فتح مشروع"),
                     icon="FILE_FOLDER")
        row.operator("forge3d.help_ar", text=A("تعليمات عربية"),
                     icon="HELP")

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_mode(Operator):
    bl_idname = "forge3d.studio_mode"
    bl_label = "Work Mode"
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


class FORGE3D_OT_toggle_desktop(Operator):
    """إظهار/إخفاء قوائم سطح المكتب (Outliner/Properties/Timeline)"""
    bl_idname = "forge3d.toggle_desktop"
    bl_label = "Toggle Desktop Areas"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            bpy.ops.screen.screen_full_area(use_hide_panels=False)
            screen = context.screen
            if screen is not None and hasattr(screen, "show_statusbar"):
                screen.show_statusbar = len(screen.areas) > 1
            _done["maximized"] = len(context.screen.areas) <= 1
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


# ------------------------------------------------------------- big toolbar
def _draw_big_toolbar(self, context):
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.35
    row.scale_x = 0.80
    row.operator("forge3d.home", text=A("الرئيسية"), icon="HOME")
    row.operator("forge3d.model_action", text=A("إضافة"),
                 icon="ADD").action = "ADD_CUBE"
    row.operator("transform.translate", text=A("تحريك"), icon="ORIENTATION_GLOBAL")
    row.operator("transform.rotate", text=A("تدوير"), icon="DRIVER_ROTATIONAL_DIFFERENCE")
    row.operator("transform.resize", text=A("تكبير"), icon="FULLSCREEN_ENTER")
    row.operator("forge3d.studio_mode", text=A("تحرير"),
                 icon="EDITMODE_HLT").mode = "EDIT"
    row.operator("forge3d.studio_mode", text=A("نحت"),
                 icon="SCULPTMODE_HLT").mode = "SCULPT"
    row.operator("forge3d.shortcut", text=A("نسخ"),
                 icon="DUPLICATE").action = "DUPLICATE"
    row.operator("forge3d.shortcut", text=A("حذف"),
                 icon="TRASH").action = "DELETE"
    row.operator("ed.undo", text="", icon="LOOP_BACK")
    row.operator("forge3d.toggle_desktop", text=A("قوائم"),
                 icon="FULLSCREEN_EXIT")
    row.operator("forge3d.shortcut", text=A("حفظ"),
                 icon="FILE_TICK").action = "SAVE"


# ------------------------------------------------------------------ panels
class _StudioPanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"


class FORGE3D_PT_studio_create(_StudioPanel):
    bl_label = "1 Create"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.3
        col.operator("forge3d.home", text=A("شاشة البداية والقوالب"),
                     icon="HOME")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for action, label, icon in (
                ("ADD_CUBE", "مكعب", "MESH_CUBE"),
                ("ADD_SPHERE", "كرة", "MESH_UVSPHERE"),
                ("ADD_CYLINDER", "أسطوانة", "MESH_CYLINDER"),
                ("ADD_CONE", "مخروط", "MESH_CONE"),
                ("ADD_TORUS", "حلقة", "MESH_TORUS"),
                ("ADD_PLANE", "سطح", "MESH_PLANE")):
            grid.operator("forge3d.model_action", text=A(label),
                          icon=icon).action = action
        layout.label(text=A("قوالب مشاهد"), icon="SCENE_DATA")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for kind, label, icon in (
                ("PRODUCT", "منتج", "PACKAGE"), ("ROOM", "غرفة", "HOME"),
                ("ISLAND", "جزيرة", "WORLD"),
                ("CHARACTER", "شخصية", "ARMATURE_DATA"),
                ("CAR", "سيارة", "AUTO"), ("LOGO", "شعار", "FONT_DATA")):
            grid.operator("forge3d.template", text=A(label),
                          icon=icon).kind = kind


class FORGE3D_PT_studio_edit(_StudioPanel):
    bl_label = "2 Edit & Sculpt"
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
    bl_label = "3 Look"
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
    bl_label = "4 Finish"
    bl_order = 3

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.3
        col.operator("forge3d.shortcut", text=A("حفظ المشروع"),
                     icon="FILE_TICK").action = "SAVE"
        col.operator("wm.open_mainfile", text=A("فتح مشروع"),
                     icon="FILE_FOLDER")
        col.operator("render.render", text=A("تصوير Render"),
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
        col.operator("forge3d.help_ar", text=A("تعليمات عربية"), icon="HELP")


_CLASSES = (FORGE3D_OT_home, FORGE3D_OT_mode, FORGE3D_OT_toggle_desktop, FORGE3D_PT_studio_create,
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
    """v6: open the Forge sidebar tab by default (not Item/Transform)."""
    _forge_tab_tries["n"] += 1
    try:
        for area in bpy.context.screen.areas:
            if area.type != "VIEW_3D":
                continue
            for region in area.regions:
                if region.type == "UI":
                    try:
                        region.active_panel_category = "Forge"
                        print("Forge Studio v6: Forge tab active",
                              flush=True)
                    except Exception as exc:
                        print("Forge Studio v6: tab activate skipped:",
                              exc, flush=True)
    except Exception as exc:
        print("Forge Studio v6: tab timer skipped:", exc, flush=True)
    # Retry a few times: the region is rebuilt after screen_full_area.
    if _forge_tab_tries["n"] < 4:
        return 2.0
    return None


def _show_home():
    try:
        screen = bpy.context.screen
        view3d = next((a for a in screen.areas if a.type == "VIEW_3D"),
                      None)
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
    try:
        bpy.types.VIEW3D_HT_tool_header.append(_draw_big_toolbar)
    except Exception as exc:
        print("Forge Studio: toolbar skipped:", exc)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    apply_big_ui()
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    print("Forge 3D Studio v5: phone-first UI loaded, desktop areas hidden")


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    try:
        bpy.types.VIEW3D_HT_tool_header.remove(_draw_big_toolbar)
    except Exception:
        pass
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
