# Forge 3D Studio v14 — واجهة عربية كاملة، هاتف أولًا، ثيم داكن ذهبي
# SPDX-License-Identifier: GPL-3.0-or-later
"""واجهة هاتف كاملة: أزرار لمس ضخمة، شريط أدوات كبير، شاشة بداية
Forge 3D Studio فيها المشاهد الـ16 مصنفة وبحث الأدوات العربي،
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
    "name": "Forge 3D Studio",
    "author": "Forge 3D",
    "version": (14, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "Forge 3D Studio: ﺔﻴﺒﻫﺫ ﺔﺴﻤﻠﺑ ﺉﺩﺎﻫ ﻦﻛﺍﺩ ﻢﻴﺛ ،ﻲﺑﺮﻋ ﺕﺍﻭﺩﺃ ﺚﺤﺑﻭ ﺓﺰﻫﺎﺟ ﺪﻫﺎﺸﻣ ،ﺔﻤﺨﺿ ﺲﻤﻟ ﺭﺍﺭﺯﺃ ،ﻒﺗﺎﻬﻠﻟ ﺔﻠﻣﺎﻛ ﺔﻴﺑﺮﻋ ﺔﻬﺟﺍﻭ.",
}

GOLD = (0.79, 0.66, 0.42)
_done = {"reshaped": False, "home_shown": False, "maximized": False,
         "bottom_strip": False}



# --- Arabic shaping: خط الواجهة بلا تشكيل/اتجاه عربي، فنشكّل مسبقًا ---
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
    """تشكيل وعكس النص العربي لخط واجهة لا يدعم الاتجاه العربي."""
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


# ------------------------------------------------- v14 calm dark gold theme
_DARK = (0.055, 0.055, 0.065, 1.0)       # خلفية داكنة هادئة
_PANEL = (0.085, 0.085, 0.10, 1.0)       # أسطح اللوحات
_BTN = (0.13, 0.13, 0.15, 1.0)           # أزرار لمس
_BTN_HI = (0.20, 0.185, 0.14, 1.0)       # زر مضغوط/محدد (ذهبي خافت)
_GOLD_RGBA = (*GOLD, 1.0)
_TEXT = (0.92, 0.90, 0.86, 1.0)
_MUTED = (0.62, 0.60, 0.57, 1.0)


def _theme_set(obj, attr, value):
    """Set a theme colour only when the attribute really exists."""
    if obj is None or not hasattr(obj, attr):
        return
    try:
        setattr(obj, attr, value)
    except Exception:
        pass


def apply_forge_theme():
    """Forge 3D Studio identity: calm dark surfaces, one gold accent.

    Every attribute is hasattr-guarded, so a theme layout change in
    another build can never break startup; missing pieces are skipped.
    """
    try:
        theme = bpy.context.preferences.themes[0]
    except Exception:
        return
    ui = getattr(theme, "user_interface", None)
    for widget in ("wcol_regular", "wcol_tool", "wcol_toolbar_item",
                   "wcol_radio", "wcol_num", "wcol_text", "wcol_option",
                   "wcol_toggle", "wcol_box", "wcol_menu", "wcol_pulldown",
                   "wcol_menu_back", "wcol_pie_menu", "wcol_state"):
        wcol = getattr(ui, widget, None) if ui is not None else None
        if wcol is None:
            continue
        _theme_set(wcol, "inner", _BTN)
        _theme_set(wcol, "inner_sel", _BTN_HI)
        _theme_set(wcol, "outline", (0.02, 0.02, 0.025, 1.0))
        _theme_set(wcol, "item", _GOLD_RGBA)
        _theme_set(wcol, "text", _TEXT)
        _theme_set(wcol, "text_sel", _GOLD_RGBA)
        _theme_set(wcol, "show_shaded", False)
    _theme_set(ui, "panel_header", _PANEL)
    _theme_set(ui, "panel_back", _DARK)
    _theme_set(ui, "panel_sub_back", _PANEL)
    _theme_set(ui, "editor_outline", _GOLD_RGBA)
    _theme_set(ui, "editor_border", (0.02, 0.02, 0.025, 1.0))
    _theme_set(ui, "icon_collection", _GOLD_RGBA)
    _theme_set(ui, "icon_object", _GOLD_RGBA)
    _theme_set(ui, "icon_object_data", _GOLD_RGBA)
    # Editor spaces: viewport, top bar and side regions share the look.
    for space_name in ("view_3d", "topbar", "properties", "outliner",
                       "dopesheet_editor", "file_browser", "preferences",
                       "image_editor", "node_editor", "text_editor",
                       "console", "info", "statusbar"):
        space = getattr(getattr(theme, space_name, None), "space", None)
        if space is None:
            continue
        _theme_set(space, "back", _DARK)
        _theme_set(space, "header", _PANEL)
        _theme_set(space, "header_text", _TEXT)
        _theme_set(space, "header_text_hi", _GOLD_RGBA)
        _theme_set(space, "button", _BTN)
        _theme_set(space, "button_title", _PANEL)
        _theme_set(space, "button_text", _TEXT)
        _theme_set(space, "button_text_hi", _GOLD_RGBA)
        _theme_set(space, "navigation_bar", _PANEL)
        _theme_set(space, "execution_buts", _PANEL)
        _theme_set(space, "tab_active", _BTN_HI)
        _theme_set(space, "tab_inactive", _DARK)
        _theme_set(space, "tab_back", _DARK)
        _theme_set(space, "tab_outline", _GOLD_RGBA)
    view3d = getattr(theme, "view_3d", None)
    _theme_set(view3d, "grid", (0.16, 0.15, 0.13, 1.0))
    _theme_set(view3d, "object_selected", _GOLD_RGBA)
    _theme_set(view3d, "object_active", _GOLD_RGBA)
    _theme_set(view3d, "vertex_select", _GOLD_RGBA)
    _theme_set(view3d, "edge_select", _GOLD_RGBA)
    _theme_set(view3d, "face_select", (*GOLD, 0.45))
    _theme_set(view3d, "text_grease_pencil", _TEXT)
    print("Forge 3D Studio v14: dark gold theme applied", flush=True)


# ------------------------------------------------------------------ prefs
def apply_big_ui():
    prefs = bpy.context.preferences
    view = prefs.view
    _set(view, "ui_scale", 1.5)
    _set(view, "ui_line_width", "THICK")
    _set(view, "show_splash", False)
    _set(view, "show_tooltips", True)
    # Bigger fonts everywhere (widget text, labels, titles, tooltips).
    try:
        style = prefs.ui_styles[0]
        for group, points in (("widget", 16), ("widget_label", 16),
                              ("panel_title", 18), ("tooltip", 15)):
            item = getattr(style, group, None)
            if item is not None:
                _set(item, "points", points)
                _set(item, "shadow", 0)
    except Exception as exc:
        print("Forge 3D Studio: font scale skipped:", exc)
    try:
        apply_forge_theme()
    except Exception as exc:
        print("Forge 3D Studio: theme skipped:", exc)


# ------------------------------------------------------------- workspaces
_KEEP = ("Layout", "Modeling", "Sculpting", "Shading", "Animation",
         "Rendering")


_WORKSPACE_NAMES = (
    ("Layout", "Forge 3D Studio"),
    ("Modeling", A("نمذجة")),
    ("Sculpting", A("نحت")),
    ("Shading", A("خامات وإضاءة")),
    ("Animation", A("حركة")),
    ("Rendering", A("تصوير")),
    ("UV Editing", A("تحرير الخرائط")),
    ("Texture Paint", A("تلوين")),
    ("Geometry Nodes", A("عقد هندسية")),
    ("Scripting", A("برمجة")),
    ("Compositing", A("تركيب")),
)


def tidy_workspaces():
    """Arabic workspace names; the main one carries the studio name."""
    try:
        taken = {ws.name for ws in bpy.data.workspaces}
        for old, new in _WORKSPACE_NAMES:
            ws = bpy.data.workspaces.get(old)
            if ws is None or new in taken:
                continue
            try:
                taken.discard(ws.name)
                ws.name = new
                taken.add(ws.name)
            except Exception:
                pass
    except Exception as exc:
        print("Forge 3D Studio: workspaces skipped:", exc)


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
        print("Forge 3D Studio: area_close %s skipped: %s" % (drop_type, exc))
        return False



def _phone_layout():
    """شريط سفلي حقيقي without fullscreen maximize.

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
                    print("Forge 3D Studio v14: timeline -> bottom strip",
                          area.width, area.height, flush=True)
                except Exception as exc:
                    print("Forge 3D Studio v14: strip convert skipped:",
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
                print("Forge 3D Studio v14: joined desktop area, areas:",
                      [(a.type, a.width, a.height)
                       for a in bpy.context.screen.areas], flush=True)
            except Exception as exc:
                print("Forge 3D Studio v14: area_join skipped:", exc,
                      flush=True)
                break
        areas = bpy.context.screen.areas
        ok = len(areas) <= 2 and all(a.type == "VIEW_3D" for a in areas)
        print("Forge 3D Studio v14: phone layout ok:", ok,
              [(a.type, a.width, a.height) for a in areas], flush=True)
        if ok:
            _done["bottom_strip"] = True
            _done["maximized"] = True
        return ok
    except Exception as exc:
        print("Forge 3D Studio v14: phone layout skipped:", exc, flush=True)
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
    # إخفاء شريط الحالة العام (Memory/VRAM/version strip).
    _set(screen, "show_statusbar", False)
    print("Forge 3D Studio v14: areas before maximize:",
          [(a.type, a.width, a.height) for a in screen.areas], flush=True)
    # تكبير منفذ العرض ثلاثي الأبعاد بمشغّل ملء المنطقة الداخلي
    # (Focus/Maximize). This HIDES Outliner/Properties/Timeline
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
                print("Forge 3D Studio v14: viewport maximized, areas now:",
                      [a.type for a in bpy.context.screen.areas], flush=True)
                _ensure_bottom_strip()
            except Exception as exc:
                print("Forge 3D Studio v14: maximize skipped:", exc, flush=True)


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
        print("Forge 3D Studio: starter scene skipped:", exc)


# ---------------------------------------------------------------- operators
class FORGE3D_OT_studio_search(Operator):
    """ابحث عن أي أداة بالعربية وافتحها بنقرة واحدة"""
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
    """شاشة بداية Forge 3D Studio: مشاهد 16 وبحث وأشكال بأزرار ضخمة"""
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
        row.scale_y = 1.6
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        _btn(row, "forge3d.scenes_home", "المشاهد", "SCENE_DATA")
        _btn(row, "wm.open_mainfile", "فتح مشروع", "FILE_FOLDER")
        _btn(row, "forge3d.help_ar", "تعليمات", "HELP")
        layout.separator()
        # Section tabs (redraws the dialog with the chosen section).
        try:
            tabs = layout.row(align=True)
            tabs.scale_y = 1.5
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
        layout.separator()
        layout.label(text=A("Forge 3D Studio — واجهة عربية كاملة للهاتف"))

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_mode(Operator):
    bl_idname = "forge3d.studio_mode"
    bl_label = A("وضع العمل")
    mode: bpy.props.EnumProperty(items=[
        ("OBJECT", A("مجسّم"), ""), ("EDIT", A("تحرير"), ""),
        ("SCULPT", A("نحت"), "")])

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
        ("SPIN", A("دوران"), ""), ("BOUNCE", A("نطاط"), ""),
        ("FLOAT", A("طفو"), "")])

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
            print("Forge 3D Studio v14: animation preset", self.kind,
                  "on", obj.name, flush=True)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_toggle_desktop(Operator):
    """إظهار قوائم سطح المكتب أو الرجوع لواجهة الهاتف"""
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
    # الشريط العلوي: 12 زرًا (added «مشاهد» + «بحث», dropped تحرير/نسخ).
    # Short labels (بداية/أضف/حرّك/دوّر/كبّر) at full scale_x = 1.0:
    # emulator-verified readable with «حفظ» complete at the edge.
    # Every button is _btn-guarded; stage-D actions fall back to core
    # operators so the bar still works without the sibling scripts.
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.7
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
    # زر رجوع أوضح — when desktop areas are shown the same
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
    row.scale_y = 1.6
    row.scale_x = 1.0
    _btn(row, "forge3d.home", "بداية", "HOME")
    _btn(row, "forge3d.scenes_home", "مشاهد", "SCENE_DATA")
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
    """يستبدل شريط الأدوات الإنجليزي الأصلي بالشريطين العربيين
    (العلوي والسفلي) بأزرار لمس ضخمة."""
    bl_space_type = "VIEW_3D"
    bl_region_type = "TOOL_HEADER"

    def draw(self, context):
        _draw_phone_bar(self, context)


def _ensure_bottom_strip():
    """Split a short strip area under the maximized viewport.

    الآلية الداخلية: screen.area_split على منفذ العرض المكبّر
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
            print("Forge 3D Studio v14: bottom strip skipped, areas:",
                  [(a.type, a.height) for a in screen.areas], flush=True)
            return False
        main = view3d_areas[0]
        print("Forge 3D Studio v14: regions:",
              [(r.type, r.width, r.height) for r in main.regions],
              flush=True)
        win = bpy.context.window
        with bpy.context.temp_override(window=win, screen=screen,
                                       area=main):
            bpy.ops.screen.area_split(direction="HORIZONTAL",
                                      factor=0.13)
        areas = [a for a in bpy.context.screen.areas
                 if a.type == "VIEW_3D"]
        print("Forge 3D Studio v14: after split:",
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
            space.shading.single_color = (0.055, 0.05, 0.04)
        except Exception:
            pass
        mspace = main.spaces.active
        _set(mspace, "show_region_ui", True)
        _set(mspace, "show_region_tool_header", True)
        for region in main.regions:
            if region.type == "UI":
                _set(region, "active_panel_category", "Forge")
        _done["bottom_strip"] = True
        print("Forge 3D Studio v14: bottom strip ready, strip height:",
              strip.height, flush=True)
        return True
    except Exception as exc:
        print("Forge 3D Studio v14: bottom strip skipped:", exc, flush=True)
        return False



_strip_tries = {"n": 0}


def _bottom_strip_retry():
    """إعادة التشكيل تعمل while areas are still 4 (maximize placeholders),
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
                space.shading.single_color = (0.055, 0.05, 0.04)
                print("Forge 3D Studio v14: strip reconfigured",
                      strip.width, strip.height, flush=True)
            except Exception as exc:
                print("Forge 3D Studio v14: strip reconfig skipped:",
                      exc, flush=True)
            print("Forge 3D Studio v14: bottom strip ready on try",
                  _strip_tries["n"], flush=True)
            return None
    except Exception as exc:
        print("Forge 3D Studio v14: strip retry skipped:", exc, flush=True)
    if _strip_tries["n"] < 8:
        return 2.0
    return None


# ------------------------------------------- v14 desktop-tab guard (Item)
# Diagnosis: Item/Animation/Tool/View tabs come from add-ons that
# register AFTER this script (e.g. VIEW3D_PT_active_spline and
# VIEW3D_PT_context_properties, both category "Item"), so a one-shot
# unregister at register() time misses them and the Item tab returns.
# Fix: a repeating timer sweeps again and again until the tabs stay
# gone, then slows down; it also re-arms on every file load.
_DESKTOP_CATEGORIES = frozenset(("Item", "Tool", "View", "Animation"))
# Late-registered panels removed by name even if a build files them
# under another category.
_LATE_DESKTOP_PANELS = frozenset((
    "VIEW3D_PT_active_spline",
    "VIEW3D_PT_context_properties",
))
_hidden_panel_ids = set()   # classes already unregistered by us
_panel_guard = {"tries": 0, "clean": 0}


def _is_forge_panel(cls):
    """True for our own panels: the guard must never remove them."""
    try:
        name = cls.__name__
        module = getattr(cls, "__module__", "") or ""
        category = getattr(cls, "bl_category", "") or ""
        idname = getattr(cls, "bl_idname", "") or ""
        return (name.startswith("FORGE3D_")
                or "forge" in module.lower()
                or category == "Forge"
                or idname.startswith("forge3d."))
    except Exception:
        return True   # unknown -> keep it, never break the UI


def _is_registered(cls):
    """True only if the class is really registered right now.

    Unregistered Python subclasses linger in Panel.__subclasses__(),
    so without this check every sweep would retry dead classes.
    """
    try:
        return getattr(bpy.types, cls.__name__, None) is cls
    except Exception:
        return False


def _all_panel_classes():
    seen, stack, out = set(), list(Panel.__subclasses__()), []
    while stack:
        cls = stack.pop()
        if id(cls) in seen:
            continue
        seen.add(id(cls))
        out.append(cls)
        try:
            stack.extend(cls.__subclasses__())
        except Exception:
            pass
    return out


def _hide_desktop_panels():
    """Unregister desktop N-panel tabs Item/Tool/View/Animation.

    Safe by construction: Forge panels are skipped, only classes
    that are actually registered are unregistered (children first),
    each failure is isolated, and already-removed classes are not
    retried unless an add-on registers them again. Returns how many
    panels this sweep removed.
    """
    targets = []
    for cls in _all_panel_classes():
        try:
            if id(cls) in _hidden_panel_ids and not _is_registered(cls):
                continue
            if _is_forge_panel(cls):
                continue
            if (getattr(cls, "bl_space_type", "") != "VIEW_3D"
                    or getattr(cls, "bl_region_type", "") != "UI"):
                continue
            if (getattr(cls, "bl_category", "") in _DESKTOP_CATEGORIES
                    or cls.__name__ in _LATE_DESKTOP_PANELS):
                if _is_registered(cls):
                    targets.append(cls)
        except Exception:
            continue
    # Children (with a parent panel) first, so parents unregister clean.
    targets.sort(key=lambda c: 0 if getattr(c, "bl_parent_id", "") else 1)
    removed = []
    for cls in targets:
        try:
            bpy.utils.unregister_class(cls)
            _hidden_panel_ids.add(id(cls))
            removed.append(cls.__name__)
        except Exception:
            pass
    if removed:
        print("Forge 3D Studio v14: desktop tabs hidden, removed",
              len(removed), "panels:", removed, flush=True)
        _activate_forge_category()
    return len(removed)


def _activate_forge_category():
    """Point every viewport sidebar at the Forge tab."""
    try:
        screen = bpy.context.screen
        if screen is None:
            return
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for region in area.regions:
                if region.type == "UI":
                    _set(region, "active_panel_category", "Forge")
    except Exception:
        pass


def _panel_guard_tick():
    """Repeating sweep for late-registered desktop panels.

    Fast (every 2s) while add-ons are still registering, then a slow
    15s watch for a few minutes in case an add-on is enabled later;
    stops after that so it never costs anything during modelling.
    Returning a float reschedules the timer; None stops it.
    """
    _panel_guard["tries"] += 1
    try:
        removed = _hide_desktop_panels()
    except Exception as exc:
        print("Forge 3D Studio v14: panel guard skipped:", exc,
              flush=True)
        removed = 0
    if removed:
        _panel_guard["clean"] = 0
    else:
        _panel_guard["clean"] += 1
    tries = _panel_guard["tries"]
    if tries < 30:            # first ~60s: catch late registration
        return 2.0
    if tries < 50:            # then slow watch (~5 more minutes)
        return 15.0
    print("Forge 3D Studio v14: panel guard done after", tries,
          "sweeps, clean streak", _panel_guard["clean"], flush=True)
    return None


def _arm_panel_guard(reset=True):
    """Start (or restart) the repeating desktop-tab guard timer."""
    if reset:
        _panel_guard["tries"] = 0
        _panel_guard["clean"] = 0
    try:
        if not bpy.app.timers.is_registered(_panel_guard_tick):
            bpy.app.timers.register(_panel_guard_tick,
                                    first_interval=0.5, persistent=True)
    except Exception as exc:
        print("Forge 3D Studio v14: panel guard arm skipped:", exc,
              flush=True)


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
        col.scale_y = 2.5
        col.operator("forge3d.home", text=A("شاشة البداية والقوالب"),
                     icon="HOME")
        # v7: scenes library + Arabic tool search, one tap from here.
        row = layout.row(align=True)
        row.scale_y = 2.5
        _btn(row, "forge3d.scenes_home", "مشاهد جاهزة", "SCENE_DATA")
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        # Guarded helpers: shapes fall back to core primitives and
        # classic templates simply vanish if stage-D is absent.
        _draw_shapes(layout, columns=2, scale_y=2.4)
        layout.label(text=A("قوالب مشاهد"), icon="SCENE_DATA")
        if _draw_classic_templates(layout, columns=2, scale_y=2.4) == 0:
            layout.label(text=A("المشاهد الجاهزة من زر مشاهد بالأعلى"),
                         icon="INFO")


class FORGE3D_PT_studio_edit(_StudioPanel):
    bl_label = A("2 تحرير ونحت")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 1

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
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
        grid.scale_y = 2.2
        for kind, label in (("DRAW", "رسم"), ("CLAY", "طين"),
                            ("SMOOTH", "تنعيم"), ("GRAB", "سحب"),
                            ("PINCH", "ضغط"), ("CREASE", "تجعيد"),
                            ("FLATTEN", "تسطيح"), ("SCRAPE", "كشط")):
            grid.operator("forge3d.sculpt_tool", text=A(label)).kind = kind
        layout.label(text=A("نمذجة مبسطة"), icon="MODIFIER")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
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
        grid.scale_y = 2.2
        for kind, label in (("GOLD", "ذهبي"), ("CHROME", "كروم"),
                            ("MARBLE", "رخام"), ("WOOD", "خشب"),
                            ("GLASS", "زجاج"), ("NEON", "نيون"),
                            ("CLAY", "طين"), ("MATTE_BLACK", "أسود مطفي")):
            grid.operator("forge3d.material", text=A(label)).kind = kind
        layout.label(text=A("إضاءة جاهزة"), icon="LIGHT_SUN")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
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
        col.scale_y = 2.5
        col.operator("forge3d.shortcut", text=A("حفظ المشروع"),
                     icon="FILE_TICK").action = "SAVE"
        col.operator("wm.open_mainfile", text=A("فتح مشروع"),
                     icon="FILE_FOLDER")
        col.operator("render.render", text=A("تصوير"),
                     icon="RENDER_STILL")
        layout.label(text=A("تصدير بنقرة"), icon="EXPORT")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for fmt, label in (("GLB", "GLB"), ("OBJ", "OBJ"),
                           ("BLEND", "مشروع")):
            try:
                grid.operator("forge3d.export_one_tap",
                              text=A(label)).kind = fmt
            except Exception:
                pass
        col = layout.column(align=True)
        col.scale_y = 2.0
        layout.label(text=A("حركات جاهزة"), icon="PLAY")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.2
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
        data["ui_scale"] = 1.5
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
    except Exception as exc:
        print("Forge 3D Studio: phone config mark skipped:", exc)


def _deferred():
    _mark_phone_setup_done()
    try:
        print("Forge 3D Studio step: apply_big_ui()", flush=True)
        apply_big_ui()
    except Exception as exc:
        print("Forge 3D Studio: big UI skipped:", exc)
    # Close splash / Quick Setup if it is up, then save prefs so the
    # desktop quick-setup never returns on this device.
    for op in ("splash_close",):
        try:
            getattr(bpy.ops.wm, op)()
        except Exception:
            pass
    try:
        _hide_desktop_panels()
        _arm_panel_guard()  # v14: keep sweeping for late Item panels
    except Exception as exc:
        print("Forge 3D Studio v14: late panel hide skipped:", exc)
    try:
        print("Forge 3D Studio step: tidy_workspaces()", flush=True)
        tidy_workspaces()
        print("Forge 3D Studio step: reshape_screen()", flush=True)
        reshape_screen()
        print("Forge 3D Studio step: starter_scene()", flush=True)
        starter_scene()
        _done["reshaped"] = True
    except Exception as exc:
        print("Forge 3D Studio: reshape skipped:", exc)
    try:
        bpy.ops.wm.save_userpref()
    except Exception as exc:
        print("Forge 3D Studio: save_userpref skipped:", exc)
    if not bpy.app.timers.is_registered(_bottom_strip_retry):
        bpy.app.timers.register(_bottom_strip_retry, first_interval=1.0,
                                persistent=True)
    if not bpy.app.timers.is_registered(_activate_forge_tab):
        bpy.app.timers.register(_activate_forge_tab, first_interval=3.0,
                                persistent=True)
    if not _done["home_shown"] and os.environ.get("FORGE3D_NO_HOME") != "1":
        _done["home_shown"] = True
        # إصلاح اختبار: invoking the dialog in the same tick as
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
                        print("Forge 3D Studio v14: Forge tab active",
                              flush=True)
                    except Exception as exc:
                        print("Forge 3D Studio v14: tab activate skipped:",
                              exc, flush=True)
    except Exception as exc:
        print("Forge 3D Studio v14: tab timer skipped:", exc, flush=True)
    # Retry: the region is rebuilt after screen_full_area and after
    # late desktop panels are unregistered by the guard.
    if _forge_tab_tries["n"] < 8:
        return 2.0
    return None


def _show_home():
    try:
        screen = bpy.context.screen
        view3d = _main_view3d(screen)
        print("Forge 3D Studio step: home (deferred), areas:",
              [a.type for a in screen.areas], flush=True)
        if view3d is not None:
            with bpy.context.temp_override(window=bpy.context.window,
                                           screen=screen, area=view3d):
                bpy.ops.forge3d.home("INVOKE_DEFAULT")
        else:
            bpy.ops.forge3d.home("INVOKE_DEFAULT")
        print("Forge 3D Studio: home dialog invoked", flush=True)
    except Exception as exc:
        print("Forge 3D Studio: home skipped:", exc, flush=True)
    return None


@persistent
def _on_load(_filepath):
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    _arm_panel_guard()  # add-ons may re-register Item tabs per file


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            print("Forge 3D Studio: cannot register %s: %s"
                  % (cls.__name__, exc))
    # استبدال شريط الأدوات الإنجليزي الأصلي (خيارات + أيقونات وضع صغيرة
    # icons) with our Arabic phone bar; fall back to appending.
    try:
        bpy.utils.unregister_class(bpy.types.VIEW3D_HT_tool_header)
        bpy.utils.register_class(FORGE3D_HT_phone_bar)
        print("Forge 3D Studio v14: English tool header replaced",
              flush=True)
    except Exception as exc:
        print("Forge 3D Studio v14: header replace skipped:", exc,
              flush=True)
        try:
            bpy.types.VIEW3D_HT_tool_header.append(_draw_phone_bar)
        except Exception as exc2:
            print("Forge 3D Studio: toolbar skipped:", exc2)
    try:
        _hide_desktop_panels()
        _arm_panel_guard()
    except Exception as exc:
        print("Forge 3D Studio v14: hide desktop panels skipped:", exc,
              flush=True)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    apply_big_ui()
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    print("Forge 3D Studio v14: واجهة عربية كاملة، شريطان لمسيان، "
          "تبويبات سطح المكتب مخفية بحارس متكرر")


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    try:
        if bpy.app.timers.is_registered(_panel_guard_tick):
            bpy.app.timers.unregister(_panel_guard_tick)
    except Exception:
        pass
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
