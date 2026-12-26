# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D v28 — phone layer (internal engine build).

One startup module that turns the stock engine into a phone-first app without
replacing any engine functionality:

* Deep calm-dark theme with a single champagne-gold accent (every widget
  colour family, 3D viewport, outliner, node/image editors, properties).
* Touch-first interface: UI scale derived from the real display (published
  by ForgeActivity as FORGE3D_UI_SCALE), thick lines, big header buttons,
  a "Forge" sidebar tab with large one-tap actions, a simplified Forge menu
  in the top bar and a pie menu (Alt+Q) with the actions a phone user needs.
* Trackpad/gesture keymap entries (rotate / pan / zoom) so GHOST touch
  gestures land on the standard view operators.
* Performance presets (Lite / Balanced / Quality) sized from device RAM
  (FORGE3D_RAM_MB): memory cache, texture clamp, anisotropy, GPU
  subdivision, undo depth, Eevee samples and simplify limits.
* Autosave of a session copy plus crash recovery: ForgeActivity sets
  FORGE3D_PREVIOUS_CRASH when the previous process died without onDestroy,
  and the last session copy is then restored automatically.
* First-run setup dialog (scale, preset, autosave interval) persisted to
  ``forge3d_phone.json`` in the user config directory. Every later launch
  re-applies the saved choices, so the phone profile survives updates.

Everything is defensive: each section is isolated, unknown theme attributes
are skipped, and a failure here never blocks Forge 3D startup.
"""

import json
import os
import time

import bpy
from bpy.app.handlers import persistent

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


# --------------------------------------------------------------------------
# Constants / config
# --------------------------------------------------------------------------

GOLD = (0.79, 0.66, 0.42, 1.0)
GOLD_DIM = (0.55, 0.45, 0.29, 1.0)
INK = (0.06, 0.06, 0.07, 1.0)
TEXT = (0.95, 0.95, 0.96, 1.0)
TEXT_DIM = (0.72, 0.72, 0.75, 1.0)
SURFACE = (0.11, 0.11, 0.13, 1.0)
SURFACE_2 = (0.16, 0.16, 0.18, 1.0)
SURFACE_3 = (0.20, 0.20, 0.23, 1.0)
BACKDROP = (0.08, 0.08, 0.10, 1.0)

APP_NAME = "Forge 3D"
APP_VERSION = "28"
TOUCH_SCALE_Y = 2.6       # huge touch targets everywhere in Studio panels
TOUCH_SCALE_Y_SOFT = 2.4
PRESET_LABELS_AR = {"LITE": "خفيف", "BALANCED": "متوازن",
                    "QUALITY": "جودة عالية", "AUTO": "تلقائي"}

bl_info = {
    "name": "Forge 3D — " + A("طبقة الهاتف") + " v28",
    "author": "Forge 3D",
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("v28: ثيم داكن ذهبي وأزرار لمس ضخمة و419 مشهدًا "
                     "و2326 أداة بحث عربي ودروس عربية للهاتف"),
}


def _preset_ar(name):
    return PRESET_LABELS_AR.get(str(name).upper(), str(name))


CONFIG_NAME = "forge3d_phone.json"
SESSION_NAME = "forge3d_session.blend"

DEFAULT_CONFIG = {
    "first_run_done": True,
    "ui_scale": 0.0,            # 0 = derive from display density
    "preset": "AUTO",           # AUTO | LITE | BALANCED | QUALITY
    "autosave_minutes": 3,
    "restore_mode": "CRASH",    # CRASH | ALWAYS | NEVER
    "apply_on_startup": True,
    "battery_saver": False,
    "tutorial_done": False,
    "last_export": "",
}

PRESETS = {
    "LITE": {
        "memory_cache_limit": 256,
        "gl_texture_limit": "CLAMP_512",
        "anisotropic_filter": "FILTER_2",
        "use_gpu_subdivision": False,
        "undo_steps": 16,
        "taa_render_samples": 16,
        "taa_samples": 8,
        "use_simplify": True,
        "simplify_subdivision": 1,
        "simplify_texture_limit": "CLAMP_512",
        "resolution_percentage": 50,
    },
    "BALANCED": {
        "memory_cache_limit": 512,
        "gl_texture_limit": "CLAMP_1024",
        "anisotropic_filter": "FILTER_4",
        "use_gpu_subdivision": False,
        "undo_steps": 32,
        "taa_render_samples": 32,
        "taa_samples": 16,
        "use_simplify": True,
        "simplify_subdivision": 2,
        "simplify_texture_limit": "CLAMP_1024",
        "resolution_percentage": 75,
    },
    "QUALITY": {
        "memory_cache_limit": 1024,
        "gl_texture_limit": "CLAMP_2048",
        "anisotropic_filter": "FILTER_8",
        "use_gpu_subdivision": True,
        "undo_steps": 64,
        "taa_render_samples": 64,
        "taa_samples": 32,
        "use_simplify": False,
        "simplify_subdivision": 3,
        "simplify_texture_limit": "CLAMP_2048",
        "resolution_percentage": 100,
    },
}

_config = dict(DEFAULT_CONFIG)
_first_load_done = False
_addon_keymaps = []


def _config_dir():
    try:
        return bpy.utils.user_resource("CONFIG", create=True)
    except Exception:
        return os.path.expanduser("~")


def _config_path():
    return os.path.join(_config_dir(), CONFIG_NAME)


def _session_path():
    return os.path.join(_config_dir(), SESSION_NAME)


def load_config():
    global _config
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(_config_path(), "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            cfg.update({k: v for k, v in stored.items() if k in DEFAULT_CONFIG})
    except Exception:
        pass
    _config = cfg
    return cfg


def save_config():
    try:
        with open(_config_path(), "w", encoding="utf-8") as fh:
            json.dump(_config, fh, indent=2, sort_keys=True)
    except Exception as exc:
        print(APP_NAME + ": cannot save phone config:", exc)


def _env_float(name, default=0.0):
    try:
        return float(os.environ.get(name, "") or default)
    except Exception:
        return default


def resolved_ui_scale():
    """Config wins; otherwise the display-derived scale from the Activity."""
    scale = float(_config.get("ui_scale") or 0.0)
    if scale <= 0.0:
        scale = _env_float("FORGE3D_UI_SCALE", 1.35)
    return max(1.0, min(2.0, scale))


def resolved_preset():
    preset = str(_config.get("preset") or "AUTO").upper()
    if preset in PRESETS:
        return preset
    ram_mb = _env_float("FORGE3D_RAM_MB", 0.0)
    if os.environ.get("FORGE3D_LOW_RAM") == "1" or (0 < ram_mb < 4096):
        return "LITE"
    if ram_mb >= 8192:
        return "QUALITY"
    return "BALANCED"


# --------------------------------------------------------------------------
# Defensive setters (theme attribute names differ across engine versions)
# --------------------------------------------------------------------------

def _set(obj, attr, value):
    if obj is None or not hasattr(obj, attr):
        return False
    try:
        setattr(obj, attr, value)
        return True
    except Exception:
        return False


def _set_color(obj, attr, rgba):
    if _set(obj, attr, rgba):
        return True
    return _set(obj, attr, rgba[:3])


def _wcol(ui, name, inner=None, inner_sel=None, text=None, text_sel=None,
          outline=None):
    widget = getattr(ui, name, None)
    if widget is None:
        return
    if inner is not None:
        _set_color(widget, "inner", inner)
    if inner_sel is not None:
        _set_color(widget, "inner_sel", inner_sel)
    if text is not None:
        _set_color(widget, "text", text)
    if text_sel is not None:
        _set_color(widget, "text_sel", text_sel)
    if outline is not None:
        _set_color(widget, "outline", outline)
    _set(widget, "roundness", 0.45)
    _set(widget, "shaded", False)


# --------------------------------------------------------------------------
# Theme / preferences / performance
# --------------------------------------------------------------------------

def apply_theme():
    prefs = bpy.context.preferences
    if not prefs.themes:
        return
    theme = prefs.themes[0]
    ui = theme.user_interface

    _wcol(ui, "wcol_regular", SURFACE, SURFACE_3, TEXT, TEXT, BACKDROP)
    _wcol(ui, "wcol_tool", SURFACE_2, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_toolbar_item", SURFACE_2, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_radio", SURFACE, GOLD, TEXT_DIM, INK, BACKDROP)
    _wcol(ui, "wcol_text", BACKDROP, SURFACE_3, TEXT, TEXT, GOLD_DIM)
    _wcol(ui, "wcol_option", SURFACE, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_toggle", SURFACE, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_num", SURFACE, SURFACE_3, TEXT, TEXT, BACKDROP)
    _wcol(ui, "wcol_numslider", SURFACE, GOLD_DIM, TEXT, TEXT, BACKDROP)
    _wcol(ui, "wcol_box", (0.09, 0.09, 0.11, 0.92), SURFACE_2, TEXT, TEXT)
    _wcol(ui, "wcol_menu_back", (0.08, 0.08, 0.10, 0.98), None, TEXT, TEXT)
    _wcol(ui, "wcol_menu_item", (0.0, 0.0, 0.0, 0.0), GOLD, TEXT, INK)
    _wcol(ui, "wcol_pulldown", SURFACE_2, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_progress", SURFACE, GOLD, TEXT, INK, BACKDROP)
    _wcol(ui, "wcol_list_item", (0.09, 0.09, 0.11, 1.0), GOLD_DIM,
          TEXT, TEXT)
    _wcol(ui, "wcol_state", SURFACE, GOLD, TEXT, INK, BACKDROP)
    _set_color(ui, "menu_shadow_fac", (0.0, 0.0, 0.0, 0.6))
    _set(ui, "menu_shadow_width", 12)
    _set_color(ui, "icon_theme", TEXT)
    _set_color(ui, "icon_collection", GOLD)
    _set_color(ui, "icon_object", TEXT_DIM)
    _set_color(ui, "icon_object_data", GOLD_DIM)
    _set_color(ui, "icon_modifier", TEXT_DIM)
    _set_color(ui, "icon_shading", GOLD)

    # 3D viewport: quiet backdrop, gold selection, readable grid.
    view3d = getattr(theme, "view_3d", None)
    if view3d is not None:
        _set_color(view3d, "space", BACKDROP)
        space = getattr(view3d, "space", None)
        if space is not None:
            _set_color(space, "back", BACKDROP)
            _set_color(space, "title", TEXT)
            _set_color(space, "text", TEXT)
            _set_color(space, "text_hi", GOLD)
            _set_color(space, "header", SURFACE)
            _set_color(space, "header_text", TEXT)
            _set_color(space, "button", SURFACE_2)
            _set_color(space, "button_title", TEXT)
            _set_color(space, "button_text", TEXT)
            _set_color(space, "button_text_hi", GOLD)
            _set_color(space, "tab_active", GOLD_DIM)
            _set_color(space, "tab_inactive", SURFACE)
            _set_color(space, "tab_back", BACKDROP)
            _set_color(space, "tab_outline", BACKDROP)
        _set_color(view3d, "grid", (0.28, 0.28, 0.31, 1.0))
        _set_color(view3d, "wire", (0.45, 0.45, 0.48, 1.0))
        _set_color(view3d, "wire_edit", GOLD_DIM)
        _set_color(view3d, "object_selected", GOLD)
        _set_color(view3d, "object_active", GOLD)
        _set_color(view3d, "vertex", TEXT)
        _set_color(view3d, "vertex_select", GOLD)
        _set_color(view3d, "edge_select", GOLD)
        _set_color(view3d, "face_select", (0.79, 0.66, 0.42, 0.35))
        _set_color(view3d, "lamp", GOLD)
        _set_color(view3d, "camera", TEXT_DIM)
        _set_color(view3d, "empty", TEXT_DIM)
        _set_color(view3d, "bundle_solid", GOLD_DIM)
        _set_color(view3d, "transform", GOLD)

    for area_name in ("properties", "outliner", "node_editor",
                      "image_editor", "dopesheet_editor", "graph_editor",
                      "nla_editor", "sequence_editor", "text_editor",
                      "console", "info", "file_browser", "preferences",
                      "topbar", "statusbar"):
        area = getattr(theme, area_name, None)
        space = getattr(area, "space", None) if area is not None else None
        if space is None:
            continue
        _set_color(space, "back", BACKDROP)
        _set_color(space, "title", TEXT)
        _set_color(space, "text", TEXT)
        _set_color(space, "text_hi", GOLD)
        _set_color(space, "header", SURFACE)
        _set_color(space, "header_text", TEXT)
        _set_color(space, "button", SURFACE_2)
        _set_color(space, "button_title", TEXT)
        _set_color(space, "button_text", TEXT)
        _set_color(space, "button_text_hi", GOLD)
        _set_color(space, "tab_active", GOLD_DIM)
        _set_color(space, "tab_inactive", SURFACE)
        _set_color(space, "tab_back", BACKDROP)
        _set_color(space, "tab_outline", BACKDROP)


def apply_preferences():
    prefs = bpy.context.preferences
    view = prefs.view
    _set(view, "ui_scale", resolved_ui_scale())
    _set(view, "ui_line_width", "THICK")
    _set(view, "show_splash", False)
    _set(view, "show_tooltips", True)
    _set(view, "show_developer_ui", False)
    _set(view, "open_recent_files", True)
    _set(view, "use_save_prompt", True)
    _set(view, "show_statusbar_memory", True)
    _set(view, "show_statusbar_vram", True)
    _set(view, "render_display_type", "WINDOW")
    _set(view, "color_picker_type", "CIRCLE_HSV")
    _set(view, "use_auto_perspective", True)

    inputs = prefs.inputs
    _set(inputs, "use_mouse_emulate_3_button", True)
    _set(inputs, "use_zoom_to_mouse", True)
    _set(inputs, "use_rotate_around_active", True)
    _set(inputs, "view_rotate_method", "TURNTABLE")
    _set(inputs, "view_zoom_method", "DOLLY")
    _set(inputs, "view_zoom_axis", "VERTICAL")
    _set(inputs, "drag_threshold_mouse", 12)
    _set(inputs, "drag_threshold_tablet", 12)
    _set(inputs, "move_threshold", 12)

    edit = prefs.edit
    _set(edit, "use_global_undo", True)
    _set(edit, "use_auto_save_temporary_files", True)
    minutes = int(_config.get("autosave_minutes") or 3)
    _set(edit, "auto_save_time", max(1, min(60, minutes)))
    _set(edit, "use_enter_edit_mode", True)
    _set(edit, "object_align", "WORLD")
    _set(edit, "use_negative_frames", False)

    filepaths = prefs.filepaths
    _set(filepaths, "use_relative_paths", True)
    _set(filepaths, "save_version", 1)
    _set(filepaths, "use_auto_save_temporary_files", True)


def apply_preset(name=None, scene=None):
    preset_name = (name or resolved_preset()).upper()
    values = PRESETS.get(preset_name, PRESETS["BALANCED"])
    prefs = bpy.context.preferences
    system = prefs.system
    _set(system, "memory_cache_limit", values["memory_cache_limit"])
    _set(system, "gl_texture_limit", values["gl_texture_limit"])
    _set(system, "anisotropic_filter", values["anisotropic_filter"])
    _set(system, "use_gpu_subdivision", values["use_gpu_subdivision"])
    _set(system, "texture_time_out", 60)
    _set(system, "vbo_time_out", 120)
    _set(prefs.edit, "undo_steps", values["undo_steps"])
    _set(prefs.edit, "undo_memory_limit", 128 if preset_name == "LITE" else 256)

    scene = scene or bpy.context.scene
    if scene is not None:
        render = scene.render
        _set(render, "engine", "BLENDER_EEVEE_NEXT")
        _set(render, "resolution_percentage", values["resolution_percentage"])
        _set(render, "use_simplify", values["use_simplify"])
        _set(render, "simplify_subdivision", values["simplify_subdivision"])
        _set(render, "simplify_texture_limit",
             values["simplify_texture_limit"])
        _set(render, "use_persistent_data", False)
        eevee = getattr(scene, "eevee", None)
        if eevee is not None:
            _set(eevee, "taa_render_samples", values["taa_render_samples"])
            _set(eevee, "taa_samples", values["taa_samples"])
            _set(eevee, "use_shadow_jitter_viewport", False)
            _set(eevee, "shadow_ray_count", 1)
            _set(eevee, "shadow_step_count", 4)
            _set(eevee, "use_volumetric_lights", preset_name == "QUALITY")
            _set(eevee, "volumetric_tile_size", "4")
        display = getattr(scene, "display", None)
        shading = getattr(display, "shading", None) if display else None
        if shading is not None:
            _set(shading, "light", "STUDIO")
            _set(shading, "color_type", "MATERIAL")
            _set(shading, "show_cavity", preset_name != "LITE")
            _set(shading, "cavity_type", "BOTH")
            _set(shading, "show_object_outline", True)
    if _config.get("battery_saver"):
        apply_battery_saver(scene)
    return preset_name


def apply_battery_saver(scene=None):
    """Cut GPU load hard: few samples, no shadow jitter, simplify on."""
    scene = scene or bpy.context.scene
    if scene is None:
        return
    _set(scene.render, "use_simplify", True)
    _set(scene.render, "simplify_subdivision", 0)
    _set(scene.render, "resolution_percentage", 50)
    eevee = getattr(scene, "eevee", None)
    if eevee is not None:
        _set(eevee, "taa_render_samples", 8)
        _set(eevee, "taa_samples", 4)
        _set(eevee, "use_shadow_jitter_viewport", False)
        if hasattr(eevee, "use_shadows"):
            _set(eevee, "use_shadows", False)


def apply_scene_defaults():
    """Only for a fresh startup file; never rewrite a user's opened file."""
    scene = bpy.context.scene
    if scene is None or bpy.data.filepath:
        return
    render = scene.render
    _set(render, "resolution_x", 1080)
    _set(render, "resolution_y", 1080)
    _set(render, "fps", 30)
    _set(scene.unit_settings, "system", "METRIC")
    _set(scene.unit_settings, "length_unit", "METERS")
    world = scene.world
    if world is not None:
        _set_color(world, "color", (0.05, 0.05, 0.06, 1.0))
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                _set(space, "show_gizmo", True)
                _set(space, "show_region_ui", True)
                _set(space, "show_region_toolbar", True)
                _set(space, "show_region_tool_header", True)
                _set(space, "clip_start", 0.05)
                _set(space, "clip_end", 1000.0)
                _set(space, "lens", 50.0)
                overlay = getattr(space, "overlay", None)
                if overlay is not None:
                    _set(overlay, "show_overlays", True)
                    _set(overlay, "show_floor", True)
                    _set(overlay, "show_axis_x", True)
                    _set(overlay, "show_axis_y", True)
                    _set(overlay, "show_text", True)
                    _set(overlay, "show_stats", True)


def apply_phone_profile(scene_defaults=False):
    load_config()
    if not _config.get("apply_on_startup", True) and _config.get(
            "first_run_done"):
        return
    for step in (apply_theme, apply_preferences, apply_preset):
        try:
            step()
        except Exception as exc:
            print(APP_NAME + ": %s skipped: %s" % (step.__name__, exc))
    if scene_defaults:
        try:
            apply_scene_defaults()
        except Exception as exc:
            print(APP_NAME + ": scene defaults skipped:", exc)


# --------------------------------------------------------------------------
# Session autosave / restore
# --------------------------------------------------------------------------

def save_session_copy():
    path = _session_path()
    try:
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, compress=True)
    except TypeError:
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    meta = {"saved_at": int(time.time()), "source": bpy.data.filepath or ""}
    try:
        with open(path + ".json", "w", encoding="utf-8") as fh:
            json.dump(meta, fh)
    except Exception:
        pass
    return path


def session_info():
    path = _session_path()
    if not os.path.isfile(path):
        return None
    info = {"path": path, "saved_at": int(os.path.getmtime(path)),
            "source": ""}
    try:
        with open(path + ".json", "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            info.update(stored)
    except Exception:
        pass
    return info


def _recent_registry_path():
    folder = bpy.utils.user_resource("CONFIG", path="forge3d", create=True)
    return os.path.join(folder, "recent_projects.json")


def _load_recents():
    try:
        with open(_recent_registry_path(), encoding="utf-8") as fh:
            items = json.load(fh)
        return [x for x in items if isinstance(x, str) and os.path.isfile(x)]
    except Exception:
        return []


def _remember_recent(path):
    if not path:
        return
    items = [x for x in _load_recents() if x != path]
    items.insert(0, path)
    try:
        with open(_recent_registry_path(), "w", encoding="utf-8") as fh:
            json.dump(items[:20], fh, ensure_ascii=False)
    except Exception:
        pass


def _scan_recents(limit=8):
    found = list(_load_recents())
    for root in ("~/Download/Forge3D", "~/Download", "~/Documents/Forge3D",
                 "~/Documents", "~/Forge3D"):
        folder = os.path.expanduser(root)
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if name.lower().endswith(".blend"):
                path = os.path.join(folder, name)
                if path not in found:
                    found.append(path)
    found.sort(key=lambda x: os.path.getmtime(x) if os.path.isfile(x) else 0,
               reverse=True)
    return found[:limit]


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


def _share_path(path):
    """Prepare sharing: copy the file path so any app can receive it."""
    try:
        bpy.context.window_manager.clipboard = path
    except Exception:
        pass
    _config["last_export"] = path
    save_config()
    return path


def _autosave_timer():
    minutes = max(1, int(_config.get("autosave_minutes") or 3))
    try:
        if bpy.data.is_dirty or not bpy.data.filepath:
            if len(bpy.data.objects) > 0:
                save_session_copy()
    except Exception as exc:
        print(APP_NAME + ": session autosave skipped:", exc)
    return minutes * 60.0


def _restore_session_deferred():
    info = session_info()
    if info:
        try:
            bpy.ops.wm.open_mainfile(filepath=info["path"])
            print(APP_NAME + ": restored session copy from", info["saved_at"])
        except Exception as exc:
            print(APP_NAME + ": session restore failed:", exc)
    return None


def maybe_restore_session():
    if os.environ.get("BLENDER_ANDROID_OPEN_FILE"):
        return  # a .blend from the file manager wins over the session copy
    if bpy.data.filepath:
        return
    mode = str(_config.get("restore_mode") or "CRASH").upper()
    crashed = os.environ.get("FORGE3D_PREVIOUS_CRASH") == "1"
    if mode == "NEVER" or (mode == "CRASH" and not crashed):
        return
    if session_info() is None:
        return
    if not bpy.app.timers.is_registered(_restore_session_deferred):
        bpy.app.timers.register(_restore_session_deferred,
                                first_interval=1.0, persistent=True)


# --------------------------------------------------------------------------
# Operators
# --------------------------------------------------------------------------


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
    """v28: navigation-only dialogs as popups — no English OK/Cancel
    footer; tap outside (or the Arabic close button) dismisses."""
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

class FORGE3D_OT_apply_preset(bpy.types.Operator):
    bl_idname = "forge3d.apply_preset"
    bl_label = A("وضع أداء الهاتف")
    bl_description = A("اختر وضع الأداء المناسب لهاتفك: خفيف أو متوازن أو جودة عالية")
    bl_options = {"REGISTER"}

    preset: bpy.props.EnumProperty(
        name=A("وضع الأداء"),
        items=[("LITE", A("خفيف"), A("أقل استهلاك للذاكرة والبطارية")),
               ("BALANCED", A("متوازن"), A("الموصى به لمعظم الهواتف")),
               ("QUALITY", A("جودة عالية"), A("للهواتف القوية والأجهزة اللوحية")),
               ("AUTO", A("تلقائي"), A("يختار حسب ذاكرة الجهاز"))],
        default="AUTO")

    def execute(self, context):
        _config["preset"] = self.preset
        save_config()
        applied = apply_preset(None if self.preset == "AUTO" else self.preset)
        self.report({"INFO"}, A("وضع أداء Forge 3D") + ": " + A(_preset_ar(applied)))
        return {"FINISHED"}


class FORGE3D_OT_first_run(bpy.types.Operator):
    bl_idname = "forge3d.first_run_setup"
    bl_label = A("إعداد الهاتف")
    bl_description = A("اضبط حجم الواجهة والأداء والحفظ التلقائي على هاتفك")
    bl_options = {"REGISTER"}

    ui_scale: bpy.props.FloatProperty(
        name=A("حجم الواجهة"), default=1.35, min=1.0, max=2.0, step=5)
    preset: bpy.props.EnumProperty(
        name=A("الأداء والبطارية"),
        items=[("AUTO", A("تلقائي حسب الذاكرة"), ""),
               ("LITE", A("خفيف"), ""), ("BALANCED", A("متوازن"), ""),
               ("QUALITY", A("جودة عالية"), "")],
        default="AUTO")
    autosave_minutes: bpy.props.IntProperty(
        name=A("الحفظ التلقائي كل دقائق"), default=3, min=1, max=30)
    restore_mode: bpy.props.EnumProperty(
        name=A("استعادة الجلسة"),
        items=[("CRASH", A("بعد الإغلاق المفاجئ"), ""),
               ("ALWAYS", A("عند كل تشغيل"), ""),
               ("NEVER", A("أبدا"), "")],
        default="CRASH")

    def invoke(self, context, event):
        self.ui_scale = resolved_ui_scale()
        self.preset = str(_config.get("preset") or "AUTO").upper()
        if self.preset not in ("AUTO", "LITE", "BALANCED", "QUALITY"):
            self.preset = "AUTO"
        self.autosave_minutes = int(_config.get("autosave_minutes") or 3)
        mode = str(_config.get("restore_mode") or "CRASH").upper()
        self.restore_mode = mode if mode in ("CRASH", "ALWAYS", "NEVER") \
            else "CRASH"
        return _invoke_dialog(context, self, 540)

    def draw(self, context):
        layout = self.layout
        layout.label(text=APP_NAME + "  v" + APP_VERSION, icon="MESH_CUBE")
        layout.label(text=A("تطبيق ثلاثي الأبعاد كامل مصمم للمس على هاتفك"))
        layout.label(text=A("كل الإعدادات قابلة للتعديل لاحقًا من تبويب Forge 3D"))
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        col.prop(self, "ui_scale")
        col.prop(self, "preset")
        col.prop(self, "autosave_minutes")
        col.prop(self, "restore_mode")
        layout.separator()
        layout.label(text=A("إصبع واحد للتدوير وإصبعان للتحريك والتكبير"))
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        col.operator("forge3d.studio_tutorial",
                     text=A("ابدأ الدرس التفاعلي بالعربية"), icon="HELP")

    def execute(self, context):
        _config.update({
            "first_run_done": True,
            "ui_scale": round(float(self.ui_scale), 2),
            "preset": self.preset,
            "autosave_minutes": int(self.autosave_minutes),
            "restore_mode": self.restore_mode,
            "apply_on_startup": True,
        })
        save_config()
        apply_phone_profile(scene_defaults=True)
        self.report({"INFO"}, A("تم حفظ إعدادات Forge 3D"))
        return {"FINISHED"}


class FORGE3D_OT_save_session(bpy.types.Operator):
    bl_idname = "forge3d.save_session"
    bl_label = A("حفظ نسخة الجلسة")
    bl_description = A("احفظ نسخة من جلستك الحالية لاستعادتها لاحقًا")
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            path = save_session_copy()
        except Exception as exc:
            self.report({"ERROR"}, A("فشل حفظ الجلسة") + ": %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, A("تم حفظ نسخة الجلسة") + ": %s" % path)
        return {"FINISHED"}


class FORGE3D_OT_restore_session(bpy.types.Operator):
    bl_idname = "forge3d.restore_session"
    bl_label = A("استعادة الجلسة")
    bl_description = A("استعد آخر نسخة جلسة محفوظة")
    bl_options = {"REGISTER"}

    def execute(self, context):
        info = session_info()
        if not info:
            self.report({"WARNING"}, A("لا توجد نسخة جلسة محفوظة بعد"))
            return {"CANCELLED"}
        bpy.ops.wm.open_mainfile(filepath=info["path"])
        return {"FINISHED"}


class FORGE3D_OT_quick_add(bpy.types.Operator):
    bl_idname = "forge3d.quick_add"
    bl_label = A("إضافة سريعة")
    bl_description = A("أضف شكلًا أو إضاءة أو كاميرا بنقرة واحدة")
    bl_options = {"REGISTER", "UNDO"}

    kind: bpy.props.EnumProperty(
        name=A("العنصر"),
        items=[("CUBE", A("مكعب"), ""), ("SPHERE", A("كرة"), ""),
               ("CYLINDER", A("أسطوانة"), ""), ("CONE", A("مخروط"), ""),
               ("PLANE", A("سطح"), ""), ("TORUS", A("حلقة"), ""),
               ("LIGHT", A("إضاءة"), ""), ("CAMERA", A("كاميرا"), ""),
               ("EMPTY", A("عنصر فارغ"), ""), ("TEXT", A("نص ثلاثي"), ""),
               ("ICO", A("كرة شبكية"), ""), ("MONKEY", A("قرد تجريبي"), ""),
               ("CIRCLE", A("دائرة"), ""), ("GRID", A("شبكة أرضية"), ""),
               ("CURVE", A("منحنى"), ""), ("ARMATURE", A("هيكل عظمي"), ""),
               ("SUN", A("شمس"), ""), ("SPOT", A("كشاف"), ""),
               ("AREA_LIGHT", A("إضاءة مسطحة"), ""),
               ("POINT_LIGHT", A("إضاءة نقطة"), ""),
               ("SPEAKER", A("مكبر صوت"), ""),
               ("FORCE_FIELD", A("مجال قوة"), ""),
               ("METABALL", A("كرة ميتا"), ""),
               ("GREASE", A("قلم شحم"), ""),
               ("LIGHTPROBE", A("مسبار إضاءة"), ""),
               ("NURBS_PATH", A("مسار نيربس"), ""),
               ("NURBS_CIRCLE", A("دائرة نيربس"), ""),
               ("NURBS_CURVE", A("منحنى نيربس"), "")],
        default="CUBE")

    def execute(self, context):
        add = bpy.ops.mesh
        actions = {
            "CUBE": lambda: add.primitive_cube_add(size=2.0),
            "SPHERE": lambda: add.primitive_uv_sphere_add(
                segments=32, ring_count=16, radius=1.0),
            "CYLINDER": lambda: add.primitive_cylinder_add(
                vertices=32, radius=1.0, depth=2.0),
            "CONE": lambda: add.primitive_cone_add(
                vertices=32, radius1=1.0, depth=2.0),
            "PLANE": lambda: add.primitive_plane_add(size=4.0),
            "TORUS": lambda: add.primitive_torus_add(
                major_segments=36, minor_segments=12),
            "LIGHT": lambda: bpy.ops.object.light_add(type="POINT"),
            "CAMERA": lambda: bpy.ops.object.camera_add(),
            "EMPTY": lambda: bpy.ops.object.empty_add(type="PLAIN_AXES"),
            "TEXT": lambda: bpy.ops.object.text_add(),
            "ICO": lambda: bpy.ops.mesh.primitive_ico_sphere_add(
                subdivisions=2, radius=1.0),
            "MONKEY": lambda: bpy.ops.mesh.primitive_monkey_add(),
            "CIRCLE": lambda: bpy.ops.mesh.primitive_circle_add(
                radius=1.0, fill_type="NGON"),
            "GRID": lambda: bpy.ops.mesh.primitive_grid_add(size=4.0),
            "CURVE": lambda: bpy.ops.curve.primitive_bezier_curve_add(),
            "ARMATURE": lambda: bpy.ops.object.armature_add(),
            "SUN": lambda: bpy.ops.object.light_add(type="SUN"),
            "SPOT": lambda: bpy.ops.object.light_add(type="SPOT"),
            "AREA_LIGHT": lambda: bpy.ops.object.light_add(type="AREA"),
            "POINT_LIGHT": lambda: bpy.ops.object.light_add(type="POINT"),
            "SPEAKER": lambda: bpy.ops.object.speaker_add(),
            "FORCE_FIELD": lambda: bpy.ops.object.effector_add(
                type="FORCE"),
            "METABALL": lambda: bpy.ops.object.metaball_add(
                type="BALL", location=(0, 0, 1.2)),
            "GREASE": lambda: bpy.ops.object.grease_pencil_add(type="EMPTY"),
            "LIGHTPROBE": lambda: bpy.ops.object.lightprobe_add(
                type="SPHERE", location=(0, 0, 2.2)),
            "NURBS_PATH": lambda: bpy.ops.curve.primitive_nurbs_path_add(),
            "NURBS_CIRCLE": lambda: bpy.ops.curve.primitive_nurbs_circle_add(
                radius=1.0),
            "NURBS_CURVE": lambda: bpy.ops.curve.primitive_nurbs_curve_add(),
        }
        try:
            actions[self.kind]()
        except Exception as exc:
            self.report({"ERROR"}, A("فشلت الإضافة") + ": %s" % exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_shading(bpy.types.Operator):
    bl_idname = "forge3d.shading"
    bl_label = A("طريقة العرض")
    bl_description = A("بدّل طريقة عرض المشهد: سلكي أو مصمت أو خامات أو معاينة نهائية")
    bl_options = {"REGISTER"}

    mode: bpy.props.EnumProperty(
        name=A("طريقة العرض"),
        items=[("WIREFRAME", A("سلكي"), ""), ("SOLID", A("مصمت"), ""),
               ("MATERIAL", A("خامات"), ""), ("RENDERED", A("معاينة نهائية"), "")],
        default="SOLID")

    def execute(self, context):
        space = context.space_data
        if space is None or space.type != "VIEW_3D":
            for area in context.screen.areas:
                if area.type == "VIEW_3D":
                    space = area.spaces.active
                    break
        if space is not None:
            space.shading.type = self.mode
        return {"FINISHED"}



TUTORIAL_STEPS = (
    ("مرحبا بك في Forge 3D",
     ("هذا تطبيق ثلاثي الأبعاد كامل على هاتفك",
      "إصبع واحد يدور حول المشهد",
      "إصبعان يحركان المشهد ويكبران ويصغران",
      "اضغط زر التجربة بالأسفل لإضافة مكعب")),
    ("أضف وابن مشهدك",
     ("ابدأ من قالب جاهز أو من أشكال بسيطة",
      "المكعب والكرة والأسطوانة أساس كل مجسم",
      "انسخ العنصر وكرره لبناء أشكال أكبر",
      "التراجع ينقذك من أي خطأ في أي وقت")),
    ("الخامات والإضاءة",
     ("اختر مجسما ثم طبق خامة بلمسة واحدة",
      "الذهبي والزجاج والنيون جاهزة فورا",
      "إضاءة ثلاث نقاط تناسب معظم المشاهد",
      "جرب طريقة عرض الخامات لرؤية النتيجة")),
    ("النحت والتحرير",
     ("اختر مجسما شبكيا ثم أداة نحت واسحب",
      "التنعيم يخفي الحواف الحادة",
      "السحب يحرك أجزاء المجسم بحرية",
      "ابدأ بفرشاة كبيرة ثم صغرها للتفاصيل")),
    ("الحفظ والاستعادة",
     ("احفظ مشروعك كثيرا من زر الحفظ",
      "نسخة الجلسة تحفظ تلقائيا كل بضع دقائق",
      "المشاريع الحديثة تظهر في لوحة الهاتف",
      "استعادة الحفظ التلقائي تنقذك بعد الإغلاق المفاجئ")),
    ("الرندر والتصدير والمشاركة",
     ("الرندر يحول مشهدك إلى صورة نهائية",
      "صدر بصيغة GLB للألعاب والويب",
      "زر المشاركة ينسخ مسار الملف لأي تطبيق",
      "وضع توفير البطارية يطيل وقت العمل")),
    ("جديد في هذا الإصدار",
     ("419 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "خامات وإضاءة وحركات جاهزة أكثر من قبل",
      "ابحث بالعربي عن أي أداة واضغط الزر الكبير",
      "كل الأزرار كبيرة ومصممة للمس على الهاتف")),
    ("تصدير ورندر احترافي",
     ("STL للطباعة وFBX لمحركات الألعاب",
      "الرندر الفائق لأعلى جودة ممكنة",
      "اختر كاميرا جاهزة قبل التصوير النهائي",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("مشاهد جديدة سابقة",
     ("مشاهد عربية: أهرامات ومسجد وبيت شجرة",
      "منطاد ومروحية وغواصة ودراجة وجيتار وبيانو",
      "ديناصور وقطة لطيفة وحوض سمك متحرك",
      "كل مشهد بخامات وإضاءة وكاميرا جاهزة")),
    ("نمذجة ونحت أقوى",
     ("أدوات جديدة: تضاريس وموج محيط وتفكيك",
      "فرش نحت جديدة: كشط متعدد وحدود مرنة",
      "ارفع وأنزل ومدّد وسطّح المجسّم بنقرة",
      "ابحث بالعربي عن أي أداة جديدة")),
    ("رسم وحركات جديدة",
     ("تلوين متدرج ومربعات وعكس ألوان",
      "ألوان جديدة: مرجاني وليموني وتركوازي",
      "حركات: صعود حلزوني ونبض قلب وركوب موجة",
      "كاميرات وإضاءة وخامات أكثر من قبل")),
    ("صيغ ورندر جديد",
     ("تصدير PLY وglTF منفصل وUSD",
      "رندر مسودة سريعة للمعاينة",
      "رندر ملصق كبير بأعلى دقة",
      "أزرار لمس أضخم في كل اللوحات")),
    ("مشاهد عربية إضافية",
     ("419 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "معبد مصري وفلوكة النيل ومخبز وورشة",
      "تنين وفيل وكلب وبطريق وطقم طبول",
      "ابحث بالعربي عن المشهد واضغط الزر الكبير")),
    ("خامات إضافية",
     ("بلاتين وذهبي أسود وجمشت وفيروز",
      "بلوط وجوز وكتان وحرير وردي",
      "زجاج أحمر وبنفسجي ونيون أزرق وأحمر",
      "حمم بركانية وتوهج جليدي بنقرة واحدة")),
    ("إضاءة وكاميرات إضافية",
     ("شمس مصرية وغسق النيل وشفق قطبي",
      "إضاءة مخبز وورشة وفضاء أزرق ونار تنين",
      "كاميرات بطولية وعمودية للقصص وأيزومترية",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("حركات إضافية",
     ("تدحرج أمامي وجانبي وقفز ودوران",
      "مسار ثمانية ومتعرج وسقوط وارتداد",
      "إعصار دوار وطفو مع دوران ونبض ودوران",
      "مسح الكاميرا وصعودها لتصوير سينمائي")),
    ("نمذجة إضافية",
     ("مرآة مزدوجة وشبكة مكررة بصفوف وأعمدة",
      "قماش واقعي وجسم لين وهيكل جلدي",
      "ظهور تدريجي وقناع إخفاء وتفاصيل متعددة",
      "نقل سريع لليمين واليسار والأمام والخلف")),
    ("نحت إضافي",
     ("تماثل يمين وشمال أثناء النحت",
      "تفاصيل ديناميكية وإعادة شبكة فوكسل",
      "مسح القناع وعكسه ومجموعات الوجوه",
      "غمر التفاصيل وإعادة ضبط الفرشاة")),
    ("رسم إضافي",
     ("تلوين مخطط وشرائط ومنقط ودائري",
      "تلوين لونين وتلوين عشوائي مرح",
      "ألوان رملي وسماوي وعشبي وشوكولاتة",
      "لوّن بنقرة ثم أكمل بفرشاة الرسم")),
    ("تصدير ورندر إضافي",
     ("تصدير ABC لحركة السينما وX3D للويب",
      "رندر سينمائي وطباعة كبيرة وسوشيال",
      "رندر قصة عمودية لهاتفك بنقرة",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("مشاهد v20 الجديدة",
     ("126 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "برج القاهرة ومكتبة الإسكندرية وخان الخليلي",
      "كوبري قصر النيل ودار الأوبرا وقلعة القاهرة",
      "ابحث بالعربي عن المشهد واضغط الزر الكبير")),
    ("خامات v20",
     ("92 خامة: لازورد ويشم وأوبال وتوباز",
      "تيرازو وفلين وراتان وشمواه بنقرة",
      "زجاج مدخن وذهبي ونيون أخضر وتوهج أزرق",
      "كريستال ثلجي ورمل ذهبي للمشاهد المصرية")),
    ("إضاءة v20",
     ("فجر النيل وظهر القاهرة وبحر الإسكندرية",
      "غسق الصحراء وفوانيس السوق وذهبي المسجد",
      "توهج الشعاب وضباب الخيزران وكهف جليدي",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("كاميرات v20",
     ("كاميرا درون دائرية وعلوية بنقرة",
      "سيلفي ومنتج 45 وعمارة وداخلي واسع",
      "متابعة لعبة وسباق منخفض وتحت الماء",
      "مصغرة وإزاحة ميل وبورتريه جانبي")),
    ("حركات v20",
     ("قفز النينجا ورقصة الروبوت وطفو البالون",
      "إطلاق صاروخ ودوران ركوب ورفرفة فراشة",
      "انقضاض قطة وخبط فيل ورفرفة تنين",
      "دوران سريع للكاميرا وإمالتها سينمائيًا")),
    ("نمذجة v20",
     ("مرآة مزدوجة وصف سداسي وحواف كبيرة",
      "تحويل لمكعب وأسطوانة وانحناء كبير",
      "تدوير وتكبير وتصغير وتمديد بنقرة",
      "هيكل عظمي وسماعة وقوة فيزيائية")),
    ("نحت v20",
     ("تماثل أمام وخلف وفوق وتحت وثلاثي كامل",
      "فرشاة أكبر وأصغر وأقوى وأخف بنقرة",
      "قناع كامل ومجموعات وجوه بالزاوية",
      "إعادة شبكة رباعية وتوسيط المجسّم")),
    ("رسم v20",
     ("تلوين قطري وشبكي وهدف دائري وحلزوني",
      "تدرج أفقي وأمامي وتدرج غروب ملون",
      "مربعات كبيرة وموجي ونقط شبكية",
      "60 لون رسم من مرجاني فاتح لليلي")),
    ("تصدير v20",
     ("تصدير DAE لصيغة كولادا بنقرة",
      "تصدير BVH لحركة الهيكل العظمي",
      "تصدير GLB وOBJ للمحدد فقط",
      "احفظ نسخة من مشروعك قبل التصدير دائمًا")),
    ("رندر v20",
     ("رندر مربع وعمودي كامل وواسع بنقرة",
      "مصغرة سريعة وخلفية هاتف وفائق العرض",
      "بورتريه وأفقي بأبعاد جاهزة للنشر",
      "اختر كاميرا درون قبل التصوير النهائي")),
    ("قوالب عربية v20",
     ("28 قالبًا عربيًا سريعًا بنقرة واحدة",
      "برج القاهرة ومكتبة وخان وكوبري ومتاهة",
      "بومة وثعلب وسلحفاة وشاحنة وأتوبيس",
      "القالب يبني مشهدًا كاملًا ثم عدّله براحتك")),
    ("بحث عربي v20",
     ("684 أداة في البحث العربي",
      "اكتب برج القاهرة أو خامة لازورد",
      "اكتب كاميرا درون أو رندر مربع أو درس",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ("مشاهد v21 الجديدة",
     ("162 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "أبو سمبل وقلعة قايتباي وسد أسوان والبتراء",
      "برج خليفة وسينما منزلية ومحل ورد ومقهى كتب",
      "ابحث بالعربي عن المشهد واضغط الزر الكبير")),
    ("خامات v21",
     ("120 خامة: حجر قمر وأكوامارين وزبرجد وعقيق",
      "رخام كارارا وخشب ساج وأبنوس وجلد نوبوك",
      "معدن بنفسجي وفيروزي وزجاج وردي وفيروزي",
      "نيون ليموني وتوهج وردي وطين النيل بنقرة")),
    ("إضاءة v21",
     ("شمس أبو سمبل وبحر قايتباي وملح سيوة",
      "ليل دبي وسينما منزلية ومحل ورد ومقهى كتب",
      "استاد ليلي وبولينج نيون وقاعدة قمرية",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("كاميرات v21",
     ("معلم من أسفل وواجهة مستقيمة بنقرة",
      "استاد من أعلى وشطرنج من أعلى ومنظور صالة",
      "منتج ماكرو ومطاردة درون ومستوى عين الحيوان",
      "صفوف حقل ومدرجات واسعة وشعار أمامي")),
    ("حركات v21",
     ("مشية جمل وعدو حصان وزئير أسد وسباحة قرش",
      "تحليق درون وتجول مكنسة وركل كرة ونقلة شطرنج",
      "ضربة بولينج ورقصة نافورة ورفرفة علم",
      "رافعة كاميرا وحلزون كاميرا لتصوير سينمائي")),
    ("نمذجة v21",
     ("حواف ناعمة خفيفة وعميقة وقشرة سميكة",
      "تكرار حلقي وشبكي واسع وتسطيح أمامي",
      "تدوير ربع دورة ورفع وإنزال كبير بنقرة",
      "تشويه شبكي ناعم وربط تحكم وتشويه سطحي")),
    ("نحت v21",
     ("فرشاة دقيقة وجريئة وفرشاة تفاصيل بنقرة",
      "إيقاف كل التماثل وقناع نصف قوة",
      "توسيع وتصغير مجموعة الوجوه وإظهار الكل",
      "فوكسل أدق وأخشن وتفاصيل ثابتة أثناء النحت")),
    ("رسم v21",
     ("تلوين معينات وصليب وإطار ومتعرج ونجوم",
      "تلوين طوب وتمويه وتدرج قوس قزح ملون",
      "تدرج محيط وتدرج غابة بنقرة واحدة",
      "80 لون رسم من لافندر غامق لأحمر سينما")),
    ("تصدير v21",
     ("تصدير STL وFBX للمحدد فقط بنقرة",
      "تصدير PLY وUSD للمحدد فقط",
      "تصدير glTF مضمّن في ملف واحد",
      "تصدير OBJ متحرك لكل إطار من الحركة")),
    ("رندر v21",
     ("رندر ريلز ويوتيوب 4K وملصق A3 بنقرة",
      "أيقونة 512 وبانر ومربع 4K بأبعاد جاهزة",
      "سينما 2K وهاتف 2K للنشر مباشرة",
      "اختر كاميرا مطاردة درون قبل التصوير")),
    ("قوالب عربية v21",
     ("40 قالبًا عربيًا سريعًا بنقرة واحدة",
      "أبو سمبل وقايتباي وبتراء وبرج خليفة",
      "سينما ومحل ورد واستاد وشطرنج ودرون",
      "القالب يبني مشهدًا كاملًا ثم عدّله براحتك")),
    ("بحث عربي v21",
     ("892 أداة في البحث العربي",
      "اكتب أبو سمبل أو خامة حجر قمر",
      "اكتب مشية جمل أو رندر ريلز أو درس",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ("مشاهد v22 الجديدة",
     ("199 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "حتشبسوت والكرنك وبرج إيفل وتاج محل وسور الصين",
      "صيدلية وعيادة واستوديو تصوير ومغسلة ومحل حيوانات",
      "زرافة وباندا وكوالا وفلامنجو وطاووس وإسعاف")),
    ("خامات v22",
     ("152 خامة: لابرادوريت ومورغانيت وتنزانيت",
      "زليج فيروزي ومشربية وبردي ومخمل فيروزي",
      "نيون ماجنتا وتوهج كهرماني وكريستال ملحي",
      "طبّق أي خامة بنقرة من البحث العربي")),
    ("إضاءة v22",
     ("فجر حتشبسوت وذهب الكرنك وغسق باريس",
      "استوديو تصوير احترافي وليل الملاهي",
      "ربيع الكرز وغروب الصبار ومرآة ملحية",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("كاميرات v22",
     ("مدرجات من أسفل وبوابة معبد أمامية",
      "برج من أسفل وقبة في المنتصف وقمة السور",
      "بورتريه حيوان ومروحة ذيل وصفوف حقل",
      "شعار مائل لتصوير احترافي بنقرة")),
    ("حركات v22",
     ("رعي زرافة ودحرجة باندا وتسلق كوالا",
      "توازن فلامنجو وفتح ذيل طاووس واندفاع إسعاف",
      "إرسال تنس وضربة جولف وقلبة تزلج",
      "تساقط بتلات وصعود بخار وظهور شعار")),
    ("نمذجة v22",
     ("حواف دقيقة وقشرة رقيقة وصف من ثمانية",
      "مرآة قطرية وتدوير 30 و60 ونصف دورة",
      "هيكل عريض وتبسيط للنصف وشبكة مكعبة",
      "انحناء قوي والتواء قوي ومحيط هادئ")),
    ("نحت v22",
     ("فرشاة متناهية الصغر وفرشاة ضخمة بنقرة",
      "توسيع وتصغير وتنعيم قناع النحت",
      "فوكسل متوسط وتفاصيل نسبية وتماثل شعاعي",
      "مضاعفة التفاصيل أو نصفها أثناء النحت")),
    ("رسم v22",
     ("تلوين قلوب وأهلة وأوراق وحلقات",
      "مربعات دقيقة وخطوط دقيقة وموجات كبيرة",
      "تدرج شمسي وسماوي ووردي وذهبي وليلي",
      "104 ألوان رسم من وردي كرز لأحمر إسعاف")),
    ("تصدير v22",
     ("تصدير GLB وFBX وUSD متحرك بنقرة",
      "تصدير STL ثنائي وPLY بالألوان",
      "تصدير OBJ للمحدد مع UV وglTF للمحدد",
      "27 صيغة تصدير جاهزة من البحث العربي")),
    ("رندر v22",
     ("رندر قصة 4K وخلفية 4K وأيقونة 1024",
      "بورتريه 4K وأفقي 4K وسينما 4K",
      "مربع HD وبانر عريض وخلفية هاتف",
      "36 جودة رندر بأبعاد جاهزة للنشر")),
    ("MCP عام v22",
     ("فعّل MCP بنقرة واحدة من شاشة البداية",
      "يظهر رابط عام مؤقت وتوكن قوي وكود اتصال",
      "ابعث الكود لوكيلك فقط ولا تنشره أبدًا",
      "أوقف الاتصال فور الانتهاء فيبطل الرابط والتوكن")),
    ("مكتبات v22",
     ("مكتبة textures إجرائية بنقرة واحدة",
      "مكتبة موديلات 199 مشهدًا وموديلًا جاهزًا",
      "استورد GLB وOBJ وFBX من جهازك مباشرة",
      "طبّق الخامة على المجسّم المحدد فورًا")),
    ("سكتش فاب v22",
     ("ابحث في Sketchfab من داخل البرنامج",
      "التنزيل بحسابك وتوكنك أنت فقط",
      "احترم ترخيص كل موديل واذكر صاحبه",
      "لا يُحفظ التوكن في الكود ولا يُشارك")),
    ("بحث عربي v22",
     ("1134 أداة في البحث العربي",
      "اكتب حتشبسوت أو خامة زليج أو MCP",
      "اكتب رعي زرافة أو رندر قصة أو مكتبات",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ("مشاهد v23 الجديدة",
     ("419 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "أبو الهول ومعبد الأقصر والكولوسيوم وبيج بن",
      "حضانة وعيادة ومطعم وبهو فندق ومنتجع صحي",
      "كنغر وفرس نهر ووحيد قرن ودولفين وحوت")),
    ("خامات v23",
     ("188 خامة: ياقوت أزرق وأحمر وعقيق وسبج",
      "برونز وتيتانيوم وأبنوس وقيقب وجينز",
      "زجاج كهرماني ونيون فيروزي وتوهج شفق",
      "طبّق أي خامة بنقرة من البحث العربي")),
    ("إضاءة v23",
     ("ذهب الأقصر وليل الشفق وغسق البركان",
      "نهار الفيورد ودفء المطعم وأناقة الفندق",
      "شمس الساحة وظهر السافانا وعمق المحيط",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("كاميرات v23",
     ("أبو الهول من أسفل وبوابة معبد الأقصر",
      "ساعة بيج بن وأشرعة الأوبرا وملعب السلة",
      "بورتريه كنغر وقفز دولفين وبحيرة الشفق",
      "شعار مخلب ومرساة وجبل لتصوير احترافي")),
    ("حركات v23",
     ("قفز كنغر وقفز دولفين وسباحة حوت",
      "رش ماء فرس نهر وشحن وحيد قرن",
      "عزف بوق وتشيلو ورقص الشفق القطبي",
      "تساقط زهور المرج واندفاع الحمم")),
    ("نمذجة v23",
     ("حواف متناهية وقشرة سميكة وصف من عشرة",
      "مرآة سداسية وتدوير 15 و45 و135",
      "هيكل أسمك وتبسيط للربع وشبكة سداسية",
      "انحناء فائق والتواء فائق ومحيط عاصف")),
    ("نحت v23",
     ("فرشاة أدق وفرشاة عملاقة بنقرة",
      "ضغط أقوى وتنعيم أعمق وتسوية أسرع",
      "فوكسل أنعم وتفاصيل أدق وتماثل رباعي",
      "مضاعفة تفاصيل أكثر أثناء النحت")),
    ("رسم v23",
     ("تلوين مخالب ومراسي وجبال وموجات دقيقة",
      "مربعات قطرية وخطوط عمودية ونقط دقيقة",
      "تدرج شفق وبركان ومرج وخوخي ومائي",
      "128 لون رسم من عقيقي لفيروزي عميق")),
    ("تصدير v23",
     ("تصدير GLB للمحدد وOBJ بالألوان بنقرة",
      "تصدير FBX بلا حركة وUSD متحرك وSTL للألوان",
      "تصدير PLY ثنائي وglTF مضمّن للمحدد",
      "35 صيغة تصدير جاهزة من البحث العربي")),
    ("رندر v23",
     ("رندر بانر 4K وعمودي 4K ومربع 4K",
      "رندر غلاف ورندر بطاقة ورندر ملصق B2",
      "رندر قصة HD وأفقي HD وسينما 2K",
      "46 جودة رندر بأبعاد جاهزة للنشر")),
    ("تحكم الوكيل v23",
     ("34 أداة تحكم: إحصاءات وتحديد ومجموعات",
      "فيزياء وجسيمات ومفاتيح حركة وكاميرا متحركة",
      "فعّل بنقرة وابعث الكود لوكيلك فقط",
      "أوقف الاتصال فور الانتهاء فيبطل الرابط والتوكن")),
    ("مكتبات v23",
     ("72 خامة إجرائية ببحث وصفحات ومعاينة أوضح",
      "مكتبة موديلات 419 مشهدًا وموديلًا جاهزًا",
      "استورد GLB وOBJ وFBX من جهازك مباشرة",
      "طبّق الخامة على المجسّم المحدد فورًا")),
    ("سكتش فاب v23",
     ("ابحث بالعربي: سيارة أو منزل أو روبوت",
      "فلاتر ترخيص وقابل للتنزيل فقط",
      "الترخيص وعدد الوجوه بالعربية قبل التنزيل",
      "التنزيل بحسابك وتوكنك أنت فقط")),
    ("فيزياء وجسيمات v23",
     ("جسم صلب أو قماش أو تصادم بنقرة",
      "مطر وشرر وغبار وثلج من البحث العربي",
      "شغّل الحركة لرؤية السقوط والتفاعل",
      "احفظ نسخة قبل الفيزياء الثقيلة")),
    ("كاميرا متحركة v23",
     ("مسار دائري أو دفع أو رافعة بمفاتيح جاهزة",
      "من تحكم الوكيل أو دروس البحث العربي",
      "شغّل الحركة لمعاينة مسار الكاميرا",
      "ممتازة لعرض المنتجات والمعالم")),
    ("بحث عربي v23",
     ("2326 أداة في البحث العربي",
      "اكتب أبو الهول أو خامة ياقوت أو تحكم الوكيل",
      "اكتب فيزياء أو جسيمات أو سكتش فاب",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ("مشاهد v24 الجديدة",
     ("419 مشهدًا وموديلًا جاهزًا بنقرة واحدة",
      "تمثال الحرية والبوابة الذهبية وستونهنج",
      "البارثينون وكاتدرائية باسيل وجبل راشمور",
      "غوريلا وتمساح وحصان بحر وقنديل بحر")),
    ("خامات v24",
     ("212 خامة: كهرمان ويشم وكوارتز وردي",
      "عقيق أسود وفيروز ورخام أزرق وجوز داكن",
      "مخمل زمردي وساتان سماوي ونيون ليلكي",
      "طبّق أي خامة بنقرة من البحث العربي")),
    ("إضاءة v24",
     ("فجر الحرية وضباب البوابة وغسق ستونهنج",
      "شمس البارثينون وألوان باسيل ومسرح رقص",
      "توهج البحيرة وقمم ضبابية وليل النجوم",
      "جرّب إضاءة ثم كاميرا قبل الرندر")),
    ("كاميرات v24",
     ("الحرية من أسفل وجسر جانبي ووجوه أمامية",
      "دائرة الحجارة ومحور البارثينون وقباب من أسفل",
      "شبكة طائرة وأخضر الجولف وهدف السهام",
      "وجه الحيوان وآلة قريبة وبحيرة واسعة")),
    ("حركات v24",
     ("ضرب صدر غوريلا وعضة تمساح ونبض قنديل",
      "انزلاق قيثارة وضخ أكورديون وعزف بانجو",
      "تلويح حرية وتأرجح جسر وضربة طائرة",
      "رفرفة فراشة ووميض نجوم")),
    ("نمذجة v24",
     ("حواف نانوية وسماكة فائقة وصف ستة عشر",
      "شبكة أربعة في أربعة ومرآة رباعية",
      "توسيع وتضييق وتدوير 270 ونقل أمامي",
      "هيكل فائق وتبسيط للثمن وتقسيم خماسي")),
    ("نحت v24",
     ("فرشاة حريرية وفرشاة صخرية بنقرة",
      "قناع حافة ناعمة وحادة ومجموعات خامة",
      "فوكسل متناهي وتفاصيل دقيقة حية",
      "تماثل شعاعي اثنا عشر وتفاصيل رباعية")),
    ("رسم v24",
     ("تلوين فراشات ومفاتيح وكرات أرضية",
      "موجات فائقة ومربعات متناهية وخطوط قطرية",
      "تدرج بحيرة مرجانية وتدرج خريف",
      "144 لون رسم من كهرماني لليلكي")),
    ("تصدير v24",
     ("تصدير GLB وFBX وUSD بلا حركة بنقرة",
      "تصدير STL محدد نصي وOBJ بلا UV",
      "تصدير PLY نصي من البحث العربي",
      "41 صيغة تصدير جاهزة من البحث العربي")),
    ("رندر v24",
     ("رندر قصة 8K وريلز 8K ويوتيوب 12K",
      "رندر ملصق A1 وأيقونة 4096 وبانر 8K",
      "رندر مربع 12K وسينما 12K",
      "54 جودة رندر بأبعاد جاهزة للنشر")),
    ("تحكم الوكيل v24",
     ("40 أداة تحكم: تأطير ولون عالم وإضاءة",
      "كاميرا وقائمة خامات ومسح مشهد",
      "فعّل بنقرة وابعث الكود لوكيلك فقط",
      "أوقف الاتصال فور الانتهاء فيبطل الرابط والتوكن")),
    ("مكتبات v24",
     ("96 خامة إجرائية ببحث وصفحات ومعاينة أوضح",
      "مكتبة موديلات 419 مشهدًا وموديلًا جاهزًا",
      "استورد GLB وOBJ وFBX من جهازك مباشرة",
      "طبّق الخامة على المجسّم المحدد فورًا")),
    ("سكتش فاب v24",
     ("ابحث بالعربي: سيارة أو منزل أو روبوت",
      "فلاتر ترخيص وقابل للتنزيل فقط",
      "الترخيص وعدد الوجوه بالعربية قبل التنزيل",
      "التنزيل بحسابك وتوكنك أنت فقط")),
    ("فيزياء وجسيمات v24",
     ("جسم صلب أو قماش أو تصادم بنقرة",
      "مطر وشرر وغبار وثلج من البحث العربي",
      "شغّل الحركة لرؤية السقوط والتفاعل",
      "احفظ نسخة قبل الفيزياء الثقيلة")),
    ("كاميرا متحركة v24",
     ("مسار دائري أو دفع أو رافعة بمفاتيح جاهزة",
      "من تحكم الوكيل أو دروس البحث العربي",
      "شغّل الحركة لمعاينة مسار الكاميرا",
      "ممتازة لعرض المنتجات والمعالم")),
    ("بحث عربي v24",
     ("2326 أداة في البحث العربي",
      "اكتب تمثال الحرية أو خامة كهرمان أو تحكم الوكيل",
      "اكتب فيزياء أو جسيمات أو سكتش فاب",
      "النتائج تظهر بأزرار ضخمة جاهزة للمس")),
    ('مشاهد v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ماتشو بيتشو وقلعة نويشفانشتاين وقوس النصر',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('خامات v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'أوبال ولازورد وتيتانيوم ونيون بنفسجي',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('إضاءة v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فجر ماتشو وتوهج كهف الكريستال',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرات v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مدرجات واسعة وبورتريه حيوان ومنتج قريب',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('حركات v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'تربص نمر وقفزة غزال وتحليق نسر',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('نمذجة v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مرآة كل المحاور وصف عشرين وتقسيم سداسي',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('نحت v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فرشاة مخملية وقناع ربعي وتماثل ستة عشر',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('رسم v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'خطوط نمر ولوتس وتدرج لازورد',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('تصدير v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'محدد بلا حركة وثنائي محدد وألوان محددة',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('رندر v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'قصة 12K ويوتيوب 16K وملصق A0',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('تحكم الوكيل v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '46 أداة وإعادة تسمية وإطار وإخفاء',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('مكتبات v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '120 خامة و419 موديلًا ومعاينة وبحث',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('سكتش فاب v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'بحث عربي وترتيب بالوجوه وفلاتر ترخيص',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('فيزياء وجسيمات v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'جسم صلب وقماش وغبار جسيمات',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرا متحركة v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مسار دائري ومفاتيح حركة وتأطير محدد',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('بحث عربي v25',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ابحث بالعربي عن أي أداة جديدة',
      '236 خامة و140 إضاءة و118 كاميرا و140 حركة',
      '2326 أداة في البحث العربي')),
    ('مشاهد v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'قصر الحمراء والمسجد الأزرق والأكروبوليس',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('خامات v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ياقوت وزمرد وتيتانيوم داكن ونيون ليموني',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('إضاءة v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ذهب الحمراء وغسق المسجد الأزرق',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرات v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فناء الحمراء ومآذن من أسفل وماسة بيسبول',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('حركات v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'تأرجح قرد وقفز ضفدع وطنين نحلة',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('نمذجة v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'شبكة ستة في ستة وصف أربعة وعشرين',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('نحت v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فرشاة ريشية وقناع عشري وتماثل أربعة وعشرين',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('رسم v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'خطوط نحلة ونقط دعسوقة وتدرج زمرد',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('تصدير v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'glTF محدد وDAE محدد وBVH محدد',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('رندر v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'هاتف 8K وخلفية 8K وبورتريه 8K',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('تحكم الوكيل v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '52 أداة وحذف محدد وإعدادات رندر وتوسيط',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('مكتبات v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '144 خامة و419 موديلًا ومعاينة وبحث',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('سكتش فاب v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'بحث عربي وتصنيفات جديدة وفلاتر ترخيص',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('فيزياء وجسيمات v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'تصادم وقماش وفقاعات جسيمات',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرا متحركة v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مسار دائري ومفاتيح حركة وقائمة إضاءة وكاميرات',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('بحث عربي v26',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ابحث بالعربي عن أي أداة جديدة',
      '260 خامة و154 إضاءة و130 كاميرا و154 حركة',
      '2326 أداة في البحث العربي')),
    ('مشاهد v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'آيا صوفيا وساغرادا فاميليا وبرج العرب',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('خامات v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'جمشت وأكوامارين وبرونز ونيون سماوي',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('إضاءة v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'قبة آيا صوفيا وغروب البوابة الحمراء',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرات v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'منظر القبة وأبراج ساغرادا وعين حيوان',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('حركات v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'تدحرج قنفذ وانقضاض يعسوب ودوران مروحة',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('نمذجة v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'شبكة سبعة في سبعة وصف ثمانية وعشرين',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('نحت v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فرشاة سحابية وقناع خمسي وتماثل اثنين وثلاثين',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('رسم v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'خطوط قنفذ ونقط فطر وتدرج جمشت',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('تصدير v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'GLB مضمّن للمحدد وUSD نصي وDAE متحرك',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('رندر v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'هاتف 12K وخلفية 12K وبورتريه 12K',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('تحكم الوكيل v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '58 أداة وقائمة خامات وتوسيط على الأرض',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('مكتبات v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '168 خامة و419 موديلًا ومعاينة وبحث',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('سكتش فاب v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'بحث عربي وتصنيفات قنافذ وسناجب ونخيل',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('فيزياء وجسيمات v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فيزياء لينة وجسيمات أوراق وتصادم',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرا متحركة v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مسار دائري ومفاتيح حركة وقائمة خامات',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('بحث عربي v27',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ابحث بالعربي عن أي أداة جديدة',
      '284 خامة و168 إضاءة و142 كاميرا و168 حركة',
      '2326 أداة في البحث العربي')),
    ('مشاهد v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'بوروبودور ومون سان ميشيل ومسجد الشيخ زايد',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('خامات v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'أوبال وفيروز ونحاس أصفر ونيون بنفسجي',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('إضاءة v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فجر بوروبودور وتوهج المعبد الذهبي',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرات v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'قمة بوروبودور وقباب زايد ومرآة أمامية',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('حركات v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'انزلاق ثعلب الماء وتسلق كسلان وانفجار فشار',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('نمذجة v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'شبكة ثمانية في ثمانية وصف اثنين وثلاثين',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('نحت v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فرشاة نسيم وقناع ثمني وتماثل ثمانية وأربعين',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('رسم v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'أشواك شيهم وشرائط مدرع وتدرج فيروز',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('تصدير v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'glTF مضمّن للمحدد وX3D متحرك وUSD نصي',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('رندر v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'هاتف 16K وخلفية 16K وبورتريه 16K',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('تحكم الوكيل v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '64 أداة ودمج محدد وتكبير الكل',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('مكتبات v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      '192 خامة و419 موديلًا ومعاينة وبحث',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('سكتش فاب v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'بحث عربي وتصنيفات شلالات ومرايا وبوصلات',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('فيزياء وجسيمات v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'فيزياء رياح وجسيمات بتلات وتصادم',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('كاميرا متحركة v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'مسار دائري ومفاتيح حركة وقوالب الوكيل',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
    ('بحث عربي v28',
     ('419 مشهدًا وموديلًا جاهزًا بنقرة واحدة',
      'ابحث بالعربي عن أي أداة جديدة',
      '308 خامة و182 إضاءة و154 كاميرا و182 حركة',
      '2326 أداة في البحث العربي')),
)


class FORGE3D_OT_studio_tutorial(bpy.types.Operator):
    bl_idname = "forge3d.studio_tutorial"
    bl_label = A("درس تفاعلي بالعربية")
    bl_description = A("درس تفاعلي بالعربية خطوة بخطوة على هاتفك")
    bl_options = {"REGISTER"}

    step: bpy.props.EnumProperty(
        name=A("خطوة الدرس"),
        items=[(str(i), A(title), "") for i, (title, _l) in
               enumerate(TUTORIAL_STEPS)],
        default="0")

    def invoke(self, context, event):
        return _invoke_popup(context, self, 560)

    def draw(self, context):
        layout = self.layout
        idx = int(self.step)
        title, lines = TUTORIAL_STEPS[idx]
        layout.label(text=APP_NAME + "  v" + APP_VERSION, icon="MESH_CUBE")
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
        if idx == 0:
            col.operator("forge3d.quick_add", text=A("جرّب الآن أضف مكعبا"),
                         icon="MESH_CUBE").kind = "CUBE"
        elif idx == 1:
            col.operator("forge3d.quick_add", text=A("جرّب الآن أضف كرة"),
                         icon="MESH_UVSPHERE").kind = "SPHERE"
        elif idx == 2:
            col.operator("forge3d.shading", text=A("جرّب الآن عرض الخامات"),
                         icon="SHADING_TEXTURE").mode = "MATERIAL"
        elif idx == 4:
            col.operator("forge3d.save_session",
                         text=A("جرّب الآن احفظ نسخة الجلسة"),
                         icon="FILE_TICK")
        elif idx in (5, 7):
            col.operator("forge3d.studio_render",
                         text=A("جرّب الآن صوّر المشهد"),
                         icon="RENDER_STILL")
        elif idx == 6:
            col.operator("forge3d.quick_add",
                         text=A("جرّب الآن أضف كرة شبكية"),
                         icon="MESH_ICOSPHERE").kind = "ICO"
        else:
            col.operator("view3d.view_all", text=A("جرّب الآن وسّط المشهد"),
                         icon="FULLSCREEN_ENTER")
        layout.separator()
        _draw_close_row(layout)

    def execute(self, context):
        _config["tutorial_done"] = True
        save_config()
        self.report({"INFO"}, A("أحسنت أكملت الدرس التفاعلي"))
        return {"FINISHED"}


class FORGE3D_OT_studio_save(bpy.types.Operator):
    bl_idname = "forge3d.studio_save"
    bl_label = A("حفظ المشروع")
    bl_description = A("احفظ مشروعك أو نسخة احتياطية منه")
    bl_options = {"REGISTER"}

    mode: bpy.props.EnumProperty(
        name=A("نوع الحفظ"),
        items=[("SAVE", A("حفظ"), ""), ("SAVE_AS", A("حفظ باسم جديد"), ""),
               ("COPY", A("حفظ نسخة احتياطية"), ""),
               ("SESSION", A("حفظ نسخة الجلسة"), "")],
        default="SAVE")

    def execute(self, context):
        try:
            if self.mode == "SAVE_AS" or not bpy.data.filepath:
                return bpy.ops.wm.save_as_mainfile("INVOKE_DEFAULT")
            if self.mode == "COPY":
                base = os.path.splitext(os.path.basename(
                    bpy.data.filepath))[0] or "forge3d-scene"
                path = os.path.join(_export_dir(), base + "-copy.blend")
                bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
                _share_path(path)
                self.report({"INFO"}, A("تم حفظ النسخة الاحتياطية") +
                            ": " + path)
            elif self.mode == "SESSION":
                path = save_session_copy()
                self.report({"INFO"}, A("تم حفظ نسخة الجلسة") + ": " + path)
            else:
                bpy.ops.wm.save_mainfile()
                _remember_recent(bpy.data.filepath)
                self.report({"INFO"}, A("تم حفظ المشروع"))
        except Exception as exc:
            self.report({"ERROR"}, A("فشل الحفظ") + ": %s" % exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_studio_restore(bpy.types.Operator):
    bl_idname = "forge3d.studio_restore"
    bl_label = A("استعادة المشروع")
    bl_description = A("استعد مشروعك من نسخة الجلسة أو الحفظ التلقائي")
    bl_options = {"REGISTER"}

    mode: bpy.props.EnumProperty(
        name=A("مصدر الاستعادة"),
        items=[("SESSION", A("نسخة الجلسة"), ""),
               ("AUTOSAVE", A("الحفظ التلقائي"), "")],
        default="SESSION")

    def execute(self, context):
        try:
            if self.mode == "AUTOSAVE":
                bpy.ops.wm.recover_last_session()
                self.report({"INFO"}, A("تمت استعادة الحفظ التلقائي"))
            else:
                info = session_info()
                if not info:
                    self.report({"WARNING"},
                                A("لا توجد نسخة جلسة محفوظة بعد"))
                    return {"CANCELLED"}
                bpy.ops.wm.open_mainfile(filepath=info["path"])
                self.report({"INFO"}, A("تمت استعادة نسخة الجلسة"))
        except Exception as exc:
            self.report({"ERROR"}, A("فشلت الاستعادة") + ": %s" % exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_studio_open_recent(bpy.types.Operator):
    bl_idname = "forge3d.studio_open_recent"
    bl_label = A("فتح مشروع حديث")
    bl_description = A("افتح واحدًا من مشاريعك الحديثة")
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")

    def execute(self, context):
        if not os.path.isfile(self.filepath):
            self.report({"WARNING"}, A("الملف غير موجود"))
            return {"CANCELLED"}
        _remember_recent(self.filepath)
        bpy.ops.wm.open_mainfile(filepath=self.filepath)
        return {"FINISHED"}


class FORGE3D_OT_studio_export(bpy.types.Operator):
    bl_idname = "forge3d.studio_export"
    bl_label = A("تصدير المشروع")
    bl_description = A("صدّر مشروعك: GLB وOBJ وDAE وBVH والمحدد ونسخة المشروع")
    bl_options = {"REGISTER"}

    kind: bpy.props.EnumProperty(
        name=A("صيغة التصدير"),
        items=[("GLB", "GLB", A("للألعاب والويب")),
               ("OBJ", "OBJ", A("صيغة عامة")),
               ("STL", "STL", A("للطباعة ثلاثية الأبعاد")),
               ("FBX", "FBX", A("لمحركات الألعاب")),
               ("PLY", "PLY", A("للمسح والطباعة")),
               ("GLTF", "glTF", A("ملفات منفصلة للويب")),
               ("USD", "USD", A("للواقع المعزز")),
               ("ABC", "ABC", A("حركة للسينما")),
               ("X3D", "X3D", A("صيغة ويب ثلاثية")),
               ("DAE", "DAE", A("صيغة كولادا")),
               ("BVH", "BVH", A("حركة هيكل عظمي")),
               ("GLB_SELECTED", A("GLB للمحدد"), A("المحدد فقط")),
               ("OBJ_SELECTED", A("OBJ للمحدد"), A("المحدد فقط")),
               ("BLEND", A("نسخة المشروع"), A("ملف قابل للتحرير"))],
        default="GLB")

    def execute(self, context):
        base = os.path.splitext(os.path.basename(bpy.data.filepath))[0] \
            or "forge3d-scene"
        folder = _export_dir()
        try:
            if self.kind == "GLB":
                path = os.path.join(folder, base + ".glb")
                bpy.ops.export_scene.gltf(filepath=path,
                                          export_format="GLB")
            elif self.kind == "OBJ":
                path = os.path.join(folder, base + ".obj")
                bpy.ops.wm.obj_export(filepath=path)
            elif self.kind == "STL":
                path = os.path.join(folder, base + ".stl")
                bpy.ops.wm.stl_export(filepath=path)
            elif self.kind == "FBX":
                path = os.path.join(folder, base + ".fbx")
                bpy.ops.export_scene.fbx(filepath=path)
            elif self.kind == "PLY":
                path = os.path.join(folder, base + ".ply")
                bpy.ops.wm.ply_export(filepath=path)
            elif self.kind == "GLTF":
                path = os.path.join(folder, base + ".gltf")
                bpy.ops.export_scene.gltf(filepath=path,
                                          export_format="GLTF_SEPARATE")
            elif self.kind == "USD":
                path = os.path.join(folder, base + ".usdc")
                bpy.ops.wm.usd_export(filepath=path)
            elif self.kind == "ABC":
                path = os.path.join(folder, base + ".abc")
                bpy.ops.wm.alembic_export(filepath=path)
            elif self.kind == "X3D":
                path = os.path.join(folder, base + ".x3d")
                try:
                    bpy.ops.export_scene.x3d(filepath=path)
                except Exception:
                    bpy.ops.wm.x3d_export(filepath=path)
            elif self.kind == "DAE":
                path = os.path.join(folder, base + ".dae")
                try:
                    bpy.ops.wm.collada_export(filepath=path)
                except Exception:
                    bpy.ops.export_scene.dae(filepath=path)
            elif self.kind == "BVH":
                path = os.path.join(folder, base + ".bvh")
                try:
                    bpy.ops.export_anim.bvh(filepath=path)
                except Exception:
                    bpy.ops.wm.bvh_export(filepath=path)
            elif self.kind == "GLB_SELECTED":
                path = os.path.join(folder, base + "-selected.glb")
                try:
                    bpy.ops.export_scene.gltf(filepath=path,
                                              export_format="GLB",
                                              use_selection=True)
                except TypeError:
                    bpy.ops.export_scene.gltf(filepath=path,
                                              export_format="GLB")
            elif self.kind == "OBJ_SELECTED":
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
            self.report({"ERROR"}, A("فشل التصدير") + ": %s" % exc)
            return {"CANCELLED"}
        _share_path(path)
        self.report({"INFO"}, A("تم التصدير ونسخ المسار للمشاركة") +
                    ": " + path)
        return {"FINISHED"}


class FORGE3D_OT_studio_render(bpy.types.Operator):
    bl_idname = "forge3d.studio_render"
    bl_label = A("تصوير المشهد")
    bl_description = A("صوّر المشهد صورة نهائية بجودة تختارها")
    bl_options = {"REGISTER"}

    quality: bpy.props.EnumProperty(
        name=A("جودة التصوير"),
        items=[("DRAFT", A("مسودة"), ""), ("FAST", A("سريع"), ""),
               ("BALANCED", A("متوازن"), ""), ("HIGH", A("عالية"), ""),
               ("ULTRA", A("فائقة"), ""), ("POSTER", A("ملصق كبير"), ""),
               ("CINEMA", A("سينمائي"), ""), ("PRINT", A("طباعة كبيرة"), ""),
               ("SOCIAL", A("سوشيال سريع"), ""),
               ("STORY", A("قصة عمودية"), ""),
               ("SQUARE", A("مربع"), ""),
               ("VERTICAL", A("عمودي كامل"), ""),
               ("WIDE", A("واسع"), ""),
               ("THUMBNAIL", A("مصغرة سريعة"), ""),
               ("WALLPAPER", A("خلفية هاتف"), ""),
               ("ULTRAWIDE", A("فائق العرض"), ""),
               ("PORTRAIT", A("بورتريه"), ""),
               ("LANDSCAPE", A("أفقي"), "")],
        default="BALANCED")

    def execute(self, context):
        scene = context.scene
        samples = {"DRAFT": 8, "FAST": 16, "BALANCED": 32, "HIGH": 64,
                   "ULTRA": 128, "POSTER": 192, "CINEMA": 96,
                   "PRINT": 160, "SOCIAL": 40, "STORY": 48,
                   "SQUARE": 64, "VERTICAL": 64, "WIDE": 64,
                   "THUMBNAIL": 16, "WALLPAPER": 96, "ULTRAWIDE": 96,
                   "PORTRAIT": 80, "LANDSCAPE": 80}[self.quality]
        percent = {"DRAFT": 35, "FAST": 50, "BALANCED": 75, "HIGH": 100,
                   "ULTRA": 100, "POSTER": 125, "CINEMA": 100,
                   "PRINT": 150, "SOCIAL": 85, "STORY": 75,
                   "SQUARE": 100, "VERTICAL": 100, "WIDE": 100,
                   "THUMBNAIL": 100, "WALLPAPER": 100, "ULTRAWIDE": 100,
                   "PORTRAIT": 100, "LANDSCAPE": 100}[self.quality]
        resolution = {"SQUARE": (1080, 1080), "VERTICAL": (1080, 1920),
                      "WIDE": (1920, 1080), "THUMBNAIL": (640, 360),
                      "WALLPAPER": (1440, 2560),
                      "ULTRAWIDE": (2560, 1080),
                      "PORTRAIT": (1200, 1500),
                      "LANDSCAPE": (1600, 1200)}.get(self.quality)
        if resolution is not None:
            _set(scene.render, "resolution_x", resolution[0])
            _set(scene.render, "resolution_y", resolution[1])
        if _config.get("battery_saver"):
            samples, percent = 8, 50
        eevee = getattr(scene, "eevee", None)
        if eevee is not None:
            _set(eevee, "taa_render_samples", samples)
        _set(scene.render, "resolution_percentage", percent)
        _set(scene.render, "filepath",
             os.path.join(_export_dir(),
                          "forge3d-render-%d.png" % int(time.time())))
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as exc:
            self.report({"ERROR"}, A("فشل التصوير") + ": %s" % exc)
            return {"CANCELLED"}
        _share_path(scene.render.filepath)
        self.report({"INFO"}, A("تم تصوير المشهد ونسخ المسار للمشاركة") +
                    ": " + scene.render.filepath)
        return {"FINISHED"}


class FORGE3D_OT_studio_share(bpy.types.Operator):
    bl_idname = "forge3d.studio_share"
    bl_label = A("مشاركة المشروع")
    bl_description = A("انسخ مسار ملف المشروع لمشاركته في أي تطبيق")
    bl_options = {"REGISTER"}

    def execute(self, context):
        path = _config.get("last_export") or bpy.data.filepath
        if not path or not os.path.isfile(path):
            self.report({"WARNING"},
                        A("احفظ أو صدّر المشروع أولا ثم شاركه"))
            return {"CANCELLED"}
        _share_path(path)
        self.report({"INFO"},
                    A("تم نسخ مسار الملف الصقه في أي تطبيق للمشاركة") +
                    ": " + path)
        return {"FINISHED"}


class FORGE3D_OT_studio_battery(bpy.types.Operator):
    bl_idname = "forge3d.studio_battery"
    bl_label = A("توفير البطارية")
    bl_description = A("قلّل الجودة مؤقتًا لتوفير البطارية وإطالة وقت العمل")
    bl_options = {"REGISTER"}

    def execute(self, context):
        enabled = not bool(_config.get("battery_saver"))
        _config["battery_saver"] = enabled
        save_config()
        if enabled:
            apply_battery_saver(context.scene)
            self.report({"INFO"},
                        A("توفير البطارية يعمل جودة أخف وعمر أطول"))
        else:
            apply_preset()
            self.report({"INFO"}, A("أوقف توفير البطارية عادت الجودة الكاملة"))
        return {"FINISHED"}


# --------------------------------------------------------------------------
# Simplified menus / panels / header
# --------------------------------------------------------------------------

class VIEW3D_MT_forge_pie(bpy.types.Menu):
    bl_label = A("قائمة سريعة")

    def draw(self, context):
        pie = self.layout.menu_pie()
        pie.operator("forge3d.quick_add", text=A("مكعب"),
                     icon="MESH_CUBE").kind = "CUBE"
        pie.operator("object.duplicate_move", text=A("نسخ"),
                     icon="DUPLICATE")
        pie.operator("object.delete", text=A("حذف"), icon="TRASH")
        pie.operator("ed.undo", text=A("تراجع"), icon="LOOP_BACK")
        pie.operator("wm.save_mainfile", text=A("حفظ"), icon="FILE_TICK")
        pie.operator("view3d.view_all", text=A("توسيط الكل"),
                     icon="FULLSCREEN_ENTER")
        pie.operator("forge3d.shading", text=A("معاينة نهائية"),
                     icon="SHADING_RENDERED").mode = "RENDERED"
        pie.operator("render.render", text=A("تصوير"), icon="RENDER_STILL")


class TOPBAR_MT_forge(bpy.types.Menu):
    bl_label = APP_NAME

    def draw(self, context):
        layout = self.layout
        layout.scale_y = 1.8
        layout.label(text=APP_NAME + "  v" + APP_VERSION, icon="MESH_CUBE")
        layout.operator("forge3d.studio_tutorial",
                        text=A("درس تفاعلي بالعربية"), icon="HELP")
        layout.operator("forge3d.first_run_setup",
                        text=A("إعداد الهاتف"), icon="PREFERENCES")
        layout.separator()
        layout.label(text=A("الأداء والبطارية"))
        for preset in ("LITE", "BALANCED", "QUALITY", "AUTO"):
            layout.operator("forge3d.apply_preset",
                            text=A(_preset_ar(preset))).preset = preset
        layout.operator("forge3d.studio_battery",
                        text=A("توفير البطارية"), icon="LIGHT_SUN",
                        depress=bool(_config.get("battery_saver")))
        layout.separator()
        layout.label(text=A("الحفظ والاستعادة"))
        layout.operator("forge3d.studio_save", text=A("حفظ المشروع"),
                        icon="FILE_TICK").mode = "SAVE"
        layout.operator("forge3d.save_session", icon="FILE_TICK")
        layout.operator("forge3d.restore_session", icon="FILE_REFRESH")
        layout.operator("forge3d.studio_restore",
                        text=A("استعادة الحفظ التلقائي"),
                        icon="RECOVER_LAST").mode = "AUTOSAVE"
        layout.separator()
        layout.label(text=A("التصوير والتصدير والمشاركة"))
        layout.operator("forge3d.studio_render", text=A("تصوير المشهد"),
                        icon="RENDER_STILL")
        layout.operator("forge3d.studio_export", text=A("تصدير GLB"),
                        icon="EXPORT").kind = "GLB"
        layout.operator("forge3d.studio_export",
                        text=A("تصدير FBX للألعاب"),
                        icon="EXPORT").kind = "FBX"
        layout.operator("forge3d.studio_render",
                        text=A("تصوير فائق الجودة"),
                        icon="RENDER_STILL").quality = "ULTRA"
        layout.operator("forge3d.studio_export",
                        text=A("تصدير DAE"),
                        icon="EXPORT").kind = "DAE"
        layout.operator("forge3d.studio_export",
                        text=A("تصدير GLB للمحدد فقط"),
                        icon="EXPORT").kind = "GLB_SELECTED"
        layout.operator("forge3d.studio_render",
                        text=A("تصوير مربع"),
                        icon="RENDER_STILL").quality = "SQUARE"
        layout.operator("forge3d.studio_render",
                        text=A("تصوير خلفية هاتف"),
                        icon="RENDER_STILL").quality = "WALLPAPER"
        layout.operator("forge3d.studio_share", text=A("مشاركة المشروع"),
                        icon="URL")
        layout.separator()
        layout.label(text=A("إضافة سريعة"))
        for kind, label, icon in (
                ("CUBE", "مكعب", "MESH_CUBE"),
                ("SPHERE", "كرة", "MESH_UVSPHERE"),
                ("CYLINDER", "أسطوانة", "MESH_CYLINDER"),
                ("LIGHT", "إضاءة", "LIGHT_POINT"),
                ("CAMERA", "كاميرا", "CAMERA_DATA"),
                ("ICO", "كرة شبكية", "MESH_ICOSPHERE"),
                ("TEXT", "نص ثلاثي", "FONT_DATA")):
            layout.operator("forge3d.quick_add", text=A(label),
                            icon=icon).kind = kind


def _draw_topbar_forge(self, context):
    self.layout.menu("TOPBAR_MT_forge", text=APP_NAME)


def _draw_header_quick(self, context):
    layout = self.layout
    row = layout.row(align=True)
    row.scale_x = 1.6
    row.scale_y = 1.6
    row.operator("ed.undo", text="", icon="LOOP_BACK")
    row.operator("ed.redo", text="", icon="LOOP_FORWARDS")
    row.operator("wm.save_mainfile", text="", icon="FILE_TICK")
    row.operator("wm.call_menu_pie", text=APP_NAME,
                 icon="MESH_CUBE").name = "VIEW3D_MT_forge_pie"


class VIEW3D_PT_forge_quick(bpy.types.Panel):
    bl_label = A("10 إجراءات سريعة")
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"
    bl_order = 20
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = TOUCH_SCALE_Y
        for kind, label, icon in (
                ("CUBE", "مكعب", "MESH_CUBE"),
                ("SPHERE", "كرة", "MESH_UVSPHERE"),
                ("CYLINDER", "أسطوانة", "MESH_CYLINDER"),
                ("PLANE", "سطح", "MESH_PLANE"),
                ("LIGHT", "إضاءة", "LIGHT_POINT"),
                ("CAMERA", "كاميرا", "CAMERA_DATA"),
                ("ICO", "كرة شبكية", "MESH_ICOSPHERE"),
                ("TEXT", "نص", "FONT_DATA"),
                ("SUN", "شمس", "LIGHT_SUN"),
                ("SPOT", "كشاف", "LIGHT_SPOT")):
            grid.operator("forge3d.quick_add", text=A(label),
                          icon=icon).kind = kind
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("object.duplicate_move", text=A("نسخ"),
                     icon="DUPLICATE")
        row.operator("object.delete", text=A("حذف"), icon="TRASH")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("ed.undo", text=A("تراجع"), icon="LOOP_BACK")
        row.operator("ed.redo", text=A("إعادة"), icon="LOOP_FORWARDS")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.studio_save", text=A("حفظ"), icon="FILE_TICK")
        row.operator("wm.open_mainfile", text=A("فتح"), icon="FILE_FOLDER")
        layout.separator()
        layout.label(text=A("طريقة العرض"))
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y_SOFT
        for mode, label in (("WIREFRAME", "سلكي"), ("SOLID", "مصمت"),
                            ("MATERIAL", "خامات"),
                            ("RENDERED", "معاينة")):
            row.operator("forge3d.shading", text=A(label)).mode = mode
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("view3d.view_all", text=A("توسيط الكل"),
                     icon="FULLSCREEN_ENTER")
        row.operator("forge3d.studio_render", text=A("تصوير"),
                     icon="RENDER_STILL")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.studio_tutorial", text=A("الدرس التفاعلي"),
                     icon="HELP")
        row.operator("forge3d.studio_share", text=A("مشاركة"), icon="URL")


class VIEW3D_PT_forge_phone(bpy.types.Panel):
    bl_label = A("11 الهاتف والأداء والحفظ")
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"
    bl_order = 21
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        ram_mb = _env_float("FORGE3D_RAM_MB", 0.0)
        if ram_mb:
            layout.label(text=A("رام الجهاز") + ": %.1f GB" % (ram_mb / 1024.0),
                         icon="MEMORY")
        layout.label(text=A("وضع الأداء") + ": " + A(_preset_ar(
            resolved_preset())), icon="MODIFIER")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y_SOFT
        for preset, label in (("LITE", "خفيف"), ("BALANCED", "متوازن"),
                              ("QUALITY", "جودة"), ("AUTO", "تلقائي")):
            row.operator("forge3d.apply_preset",
                         text=A(label)).preset = preset
        layout.separator()
        info = session_info()
        if info:
            age_min = max(0, int((time.time() - info["saved_at"]) / 60))
            layout.label(text=A("نسخة الجلسة منذ") + " %d " % age_min +
                         A("دقيقة"), icon="FILE_TICK")
        else:
            layout.label(text=A("لا نسخة جلسة بعد"), icon="FILE_TICK")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y_SOFT
        row.operator("forge3d.save_session", text=A("حفظ الجلسة"))
        row.operator("forge3d.restore_session", text=A("استعادة"))
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.studio_battery",
                     text=A("توفير البطارية"), icon="LIGHT_SUN",
                     depress=bool(_config.get("battery_saver")))
        row.operator("forge3d.studio_restore",
                     text=A("استعادة الحفظ التلقائي"),
                     icon="RECOVER_LAST").mode = "AUTOSAVE"
        layout.separator()
        layout.label(text=A("مشاريع حديثة"))
        recents = _scan_recents(limit=5)
        if not recents:
            layout.label(text=A("لا مشاريع حديثة بعد احفظ مشروعك وسيظهر هنا"))
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        for path in recents:
            op = col.operator(
                "forge3d.studio_open_recent",
                text=os.path.splitext(os.path.basename(path))[0],
                icon="FILE_BLEND")
            op.filepath = path
        layout.separator()
        layout.label(text=A("التصدير والتصوير والمشاركة"))
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = TOUCH_SCALE_Y
        for kind, label in (("GLB", "تصدير GLB"), ("OBJ", "تصدير OBJ"),
                            ("STL", "تصدير STL للطباعة"),
                            ("FBX", "تصدير FBX للألعاب"),
                            ("PLY", "تصدير PLY"),
                            ("GLTF", "تصدير glTF منفصل"),
                            ("USD", "تصدير USD"),
                            ("BLEND", "نسخة المشروع")):
            grid.operator("forge3d.studio_export",
                          text=A(label)).kind = kind
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.studio_render", text=A("تصوير المشهد"),
                     icon="RENDER_STILL")
        row.operator("forge3d.studio_share", text=A("مشاركة"), icon="URL")
        row = layout.row(align=True)
        row.scale_y = TOUCH_SCALE_Y
        row.operator("forge3d.studio_render",
                     text=A("تصوير سريع"),
                     icon="RENDER_STILL").quality = "FAST"
        row.operator("forge3d.studio_render",
                     text=A("تصوير فائق"),
                     icon="RENDER_STILL").quality = "ULTRA"
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = TOUCH_SCALE_Y
        col.operator("forge3d.studio_tutorial",
                     text=A("درس تفاعلي بالعربية"), icon="HELP")
        col.operator("forge3d.first_run_setup", text=A("إعداد الهاتف"),
                     icon="PREFERENCES")
        layout.separator()
        layout.label(text=A("إصبع للتدوير وإصبعان للتحريك والتكبير"))
        layout.label(text=A("قائمة سريعة من زر Forge 3D بالأعلى"))


_CLASSES = (
    FORGE3D_OT_apply_preset,
    FORGE3D_OT_first_run,
    FORGE3D_OT_save_session,
    FORGE3D_OT_restore_session,
    FORGE3D_OT_quick_add,
    FORGE3D_OT_shading,
    FORGE3D_OT_studio_tutorial,
    FORGE3D_OT_studio_save,
    FORGE3D_OT_studio_restore,
    FORGE3D_OT_studio_open_recent,
    FORGE3D_OT_studio_export,
    FORGE3D_OT_studio_render,
    FORGE3D_OT_studio_share,
    FORGE3D_OT_studio_battery,
    VIEW3D_MT_forge_pie,
    TOPBAR_MT_forge,
    VIEW3D_PT_forge_quick,
    VIEW3D_PT_forge_phone,
)


# --------------------------------------------------------------------------
# Keymaps (gestures + pie shortcut)
# --------------------------------------------------------------------------

def _register_keymaps():
    wm = bpy.context.window_manager
    if wm is None or wm.keyconfigs.addon is None:
        return
    keyconfig = wm.keyconfigs.addon
    keymap = keyconfig.keymaps.new(name="3D View", space_type="VIEW_3D")
    items = keymap.keymap_items
    # GHOST translates touch into these trackpad events; bind them to the
    # standard view operators explicitly so gestures work even if the
    # active keyconfig preset dropped them.
    for idname, event_type in (("view3d.rotate", "MOUSEROTATE"),
                               ("view3d.move", "TRACKPADPAN"),
                               ("view3d.zoom", "TRACKPADZOOM")):
        try:
            items.new(idname, type=event_type, value="ANY")
        except Exception:
            pass
    try:
        item = items.new("wm.call_menu_pie", type="Q", value="PRESS",
                         alt=True)
        item.properties.name = "VIEW3D_MT_forge_pie"
    except Exception:
        pass
    _addon_keymaps.append((keyconfig, keymap))


def _unregister_keymaps():
    for keyconfig, keymap in _addon_keymaps:
        try:
            keyconfig.keymaps.remove(keymap)
        except Exception:
            pass
    _addon_keymaps.clear()


# --------------------------------------------------------------------------
# Startup wiring
# --------------------------------------------------------------------------

def _first_run_deferred():
    if not _config.get("first_run_done") or \
            os.environ.get("FORGE3D_FIRST_RUN") == "1":
        try:
            bpy.ops.forge3d.first_run_setup("INVOKE_DEFAULT")
        except Exception as exc:
            print(APP_NAME + ": first-run dialog skipped:", exc)
    return None


@persistent
def _on_save_post(_filepath):
    _remember_recent(bpy.data.filepath)


@persistent
def _on_load(_filepath):
    global _first_load_done
    first = not _first_load_done
    _first_load_done = True
    apply_phone_profile(scene_defaults=first)
    if first:
        maybe_restore_session()
        if not bpy.app.timers.is_registered(_first_run_deferred):
            bpy.app.timers.register(_first_run_deferred,
                                    first_interval=1.5, persistent=True)


def register():
    load_config()
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            print(APP_NAME + ": cannot register %s: %s" % (cls.__name__, exc))
    try:
        bpy.types.TOPBAR_MT_editor_menus.append(_draw_topbar_forge)
    except Exception:
        pass
    try:
        bpy.types.VIEW3D_HT_header.append(_draw_header_quick)
    except Exception:
        pass
    try:
        _register_keymaps()
    except Exception as exc:
        print(APP_NAME + ": keymaps skipped:", exc)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if _on_save_post not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(_on_save_post)
    apply_phone_profile(scene_defaults=True)
    minutes = max(1, int(_config.get("autosave_minutes") or 3))
    if not bpy.app.timers.is_registered(_autosave_timer):
        bpy.app.timers.register(_autosave_timer,
                                first_interval=minutes * 60.0,
                                persistent=True)
    print(APP_NAME + " v" + APP_VERSION + ": scale %.2f, preset %s, autosave %d min"
          % (resolved_ui_scale(), resolved_preset(), minutes))


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if _on_save_post in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.remove(_on_save_post)
    for timer in (_autosave_timer, _first_run_deferred,
                  _restore_session_deferred):
        try:
            if bpy.app.timers.is_registered(timer):
                bpy.app.timers.unregister(timer)
        except Exception:
            pass
    try:
        bpy.types.TOPBAR_MT_editor_menus.remove(_draw_topbar_forge)
    except Exception:
        pass
    try:
        bpy.types.VIEW3D_HT_header.remove(_draw_header_quick)
    except Exception:
        pass
    _unregister_keymaps()
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
