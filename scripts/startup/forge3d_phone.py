# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D phone layer for the Blender Android build.

One startup module that turns stock Blender into a phone-first app without
replacing any Blender functionality:

* Deep calm-dark theme with a single champagne-gold accent (every widget
  colour family, 3D viewport, outliner, node/image editors, properties).
* Touch-first interface: UI scale derived from the real display (published
  by BlenderActivity as FORGE3D_UI_SCALE), thick lines, big header buttons,
  a "Forge" sidebar tab with large one-tap actions, a simplified Forge menu
  in the top bar and a pie menu (Alt+Q) with the actions a phone user needs.
* Trackpad/gesture keymap entries (rotate / pan / zoom) so GHOST touch
  gestures land on the standard view operators.
* Performance presets (Lite / Balanced / Quality) sized from device RAM
  (FORGE3D_RAM_MB): memory cache, texture clamp, anisotropy, GPU
  subdivision, undo depth, Eevee samples and simplify limits.
* Autosave of a session copy plus crash recovery: BlenderActivity sets
  FORGE3D_PREVIOUS_CRASH when the previous process died without onDestroy,
  and the last session copy is then restored automatically.
* First-run setup dialog (scale, preset, autosave interval) persisted to
  ``forge3d_phone.json`` in the user config directory. Every later launch
  re-applies the saved choices, so the phone profile survives updates.

Everything is defensive: each section is isolated, unknown theme attributes
are skipped, and a failure here never blocks Blender startup.
"""

import json
import os
import time

import bpy
from bpy.app.handlers import persistent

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

CONFIG_NAME = "forge3d_phone.json"
SESSION_NAME = "forge3d_session.blend"

DEFAULT_CONFIG = {
    "first_run_done": True,
    "ui_scale": 0.0,            # 0 = derive from display density
    "preset": "AUTO",           # AUTO | LITE | BALANCED | QUALITY
    "autosave_minutes": 3,
    "restore_mode": "CRASH",    # CRASH | ALWAYS | NEVER
    "apply_on_startup": True,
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
        print("Forge 3D: cannot save phone config:", exc)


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
# Defensive setters (theme attribute names differ across Blender versions)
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
    return preset_name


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
            print("Forge 3D: %s skipped: %s" % (step.__name__, exc))
    if scene_defaults:
        try:
            apply_scene_defaults()
        except Exception as exc:
            print("Forge 3D: scene defaults skipped:", exc)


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


def _autosave_timer():
    minutes = max(1, int(_config.get("autosave_minutes") or 3))
    try:
        if bpy.data.is_dirty or not bpy.data.filepath:
            if len(bpy.data.objects) > 0:
                save_session_copy()
    except Exception as exc:
        print("Forge 3D: session autosave skipped:", exc)
    return minutes * 60.0


def _restore_session_deferred():
    info = session_info()
    if info:
        try:
            bpy.ops.wm.open_mainfile(filepath=info["path"])
            print("Forge 3D: restored session copy from", info["saved_at"])
        except Exception as exc:
            print("Forge 3D: session restore failed:", exc)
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

class FORGE3D_OT_apply_preset(bpy.types.Operator):
    bl_idname = "forge3d.apply_preset"
    bl_label = A("وضع أداء الهاتف")
    bl_options = {"REGISTER"}

    preset: bpy.props.EnumProperty(
        items=[("LITE", "Lite", "Smallest memory and GPU load"),
               ("BALANCED", "Balanced", "Recommended for most phones"),
               ("QUALITY", "Quality", "For flagship phones and tablets"),
               ("AUTO", "Auto", "Pick from device RAM")],
        default="AUTO")

    def execute(self, context):
        _config["preset"] = self.preset
        save_config()
        applied = apply_preset(None if self.preset == "AUTO" else self.preset)
        self.report({"INFO"}, "Forge 3D preset: %s" % applied.title())
        return {"FINISHED"}


class FORGE3D_OT_first_run(bpy.types.Operator):
    bl_idname = "forge3d.first_run_setup"
    bl_label = A("إعداد الهاتف")
    bl_options = {"REGISTER"}

    ui_scale: bpy.props.FloatProperty(
        name="Interface Scale", default=1.35, min=1.0, max=2.0, step=5)
    preset: bpy.props.EnumProperty(
        name="Performance",
        items=[("AUTO", "Auto (from RAM)", ""),
               ("LITE", "Lite", ""), ("BALANCED", "Balanced", ""),
               ("QUALITY", "Quality", "")],
        default="AUTO")
    autosave_minutes: bpy.props.IntProperty(
        name="Autosave Every (minutes)", default=3, min=1, max=30)
    restore_mode: bpy.props.EnumProperty(
        name="Restore Session",
        items=[("CRASH", "After a crash", ""),
               ("ALWAYS", "Every launch", ""),
               ("NEVER", "Never", "")],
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
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        layout = self.layout
        layout.label(text="Welcome to Forge 3D", icon="MESH_CUBE")
        layout.label(text="Tuned for touch. Everything stays editable later")
        layout.label(text="from the Forge tab in the 3D View sidebar.")
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.5
        col.prop(self, "ui_scale")
        col.prop(self, "preset")
        col.prop(self, "autosave_minutes")
        col.prop(self, "restore_mode")
        layout.separator()
        layout.label(text="Gestures: 1 finger orbit - 2 fingers pan/zoom")
        layout.label(text="Alt+Q opens the Forge quick pie menu.")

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
        self.report({"INFO"}, "Forge 3D phone setup saved")
        return {"FINISHED"}


class FORGE3D_OT_save_session(bpy.types.Operator):
    bl_idname = "forge3d.save_session"
    bl_label = A("حفظ نسخة الجلسة")
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            path = save_session_copy()
        except Exception as exc:
            self.report({"ERROR"}, "Session save failed: %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, "Session copy saved: %s" % path)
        return {"FINISHED"}


class FORGE3D_OT_restore_session(bpy.types.Operator):
    bl_idname = "forge3d.restore_session"
    bl_label = A("استعادة الجلسة")
    bl_options = {"REGISTER"}

    def execute(self, context):
        info = session_info()
        if not info:
            self.report({"WARNING"}, "No Forge 3D session copy yet")
            return {"CANCELLED"}
        bpy.ops.wm.open_mainfile(filepath=info["path"])
        return {"FINISHED"}


class FORGE3D_OT_quick_add(bpy.types.Operator):
    bl_idname = "forge3d.quick_add"
    bl_label = A("إضافة سريعة")
    bl_options = {"REGISTER", "UNDO"}

    kind: bpy.props.EnumProperty(
        items=[("CUBE", "Cube", ""), ("SPHERE", "Sphere", ""),
               ("CYLINDER", "Cylinder", ""), ("CONE", "Cone", ""),
               ("PLANE", "Plane", ""), ("TORUS", "Torus", ""),
               ("LIGHT", "Light", ""), ("CAMERA", "Camera", ""),
               ("EMPTY", "Empty", ""), ("TEXT", "Text", "")],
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
        }
        try:
            actions[self.kind]()
        except Exception as exc:
            self.report({"ERROR"}, "Add failed: %s" % exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_shading(bpy.types.Operator):
    bl_idname = "forge3d.shading"
    bl_label = A("طريقة العرض")
    bl_options = {"REGISTER"}

    mode: bpy.props.EnumProperty(
        items=[("WIREFRAME", "Wireframe", ""), ("SOLID", "Solid", ""),
               ("MATERIAL", "Material", ""), ("RENDERED", "Rendered", "")],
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


# --------------------------------------------------------------------------
# Simplified menus / panels / header
# --------------------------------------------------------------------------

class VIEW3D_MT_forge_pie(bpy.types.Menu):
    bl_label = A("قائمة سريعة")

    def draw(self, context):
        pie = self.layout.menu_pie()
        pie.operator("forge3d.quick_add", text="Add Cube",
                     icon="MESH_CUBE").kind = "CUBE"
        pie.operator("object.duplicate_move", text=A("نسخ"),
                     icon="DUPLICATE")
        pie.operator("object.delete", text=A("حذف"), icon="TRASH")
        pie.operator("ed.undo", text=A("تراجع"), icon="LOOP_BACK")
        pie.operator("wm.save_mainfile", text=A("حفظ"), icon="FILE_TICK")
        pie.operator("view3d.view_all", text=A("توسيط الكل"),
                     icon="FULLSCREEN_ENTER")
        pie.operator("forge3d.shading", text="Rendered",
                     icon="SHADING_RENDERED").mode = "RENDERED"
        pie.operator("render.render", text=A("تصوير"), icon="RENDER_STILL")


class TOPBAR_MT_forge(bpy.types.Menu):
    bl_label = "Forge"

    def draw(self, context):
        layout = self.layout
        layout.operator("forge3d.first_run_setup",
                        text=A("إعداد الهاتف"), icon="PREFERENCES")
        layout.separator()
        layout.label(text="Performance")
        for preset, label in (("LITE", "Lite"), ("BALANCED", "Balanced"),
                              ("QUALITY", "Quality"), ("AUTO", "Auto")):
            layout.operator("forge3d.apply_preset", text=label).preset = preset
        layout.separator()
        layout.label(text="Session")
        layout.operator("forge3d.save_session", icon="FILE_TICK")
        layout.operator("forge3d.restore_session", icon="FILE_REFRESH")
        layout.operator("wm.recover_last_session",
                        text="Recover Blender Autosave", icon="RECOVER_LAST")
        layout.separator()
        layout.label(text="Quick Add")
        for kind, label, icon in (
                ("CUBE", "Cube", "MESH_CUBE"),
                ("SPHERE", "Sphere", "MESH_UVSPHERE"),
                ("CYLINDER", "Cylinder", "MESH_CYLINDER"),
                ("LIGHT", "Light", "LIGHT_POINT"),
                ("CAMERA", "Camera", "CAMERA_DATA")):
            layout.operator("forge3d.quick_add", text=label,
                            icon=icon).kind = kind


def _draw_topbar_forge(self, context):
    self.layout.menu("TOPBAR_MT_forge", text="Forge")


def _draw_header_quick(self, context):
    layout = self.layout
    row = layout.row(align=True)
    row.scale_x = 1.25
    row.operator("ed.undo", text="", icon="LOOP_BACK")
    row.operator("ed.redo", text="", icon="LOOP_FORWARDS")
    row.operator("wm.save_mainfile", text="", icon="FILE_TICK")
    row.operator("wm.call_menu_pie", text="Forge",
                 icon="MESH_CUBE").name = "VIEW3D_MT_forge_pie"


class VIEW3D_PT_forge_quick(bpy.types.Panel):
    bl_label = A("10 إجراءات سريعة")
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"
    bl_order = 20
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 1.7
        for kind, label, icon in (
                ("CUBE", "مكعب", "MESH_CUBE"),
                ("SPHERE", "كرة", "MESH_UVSPHERE"),
                ("CYLINDER", "أسطوانة", "MESH_CYLINDER"),
                ("PLANE", "سطح", "MESH_PLANE"),
                ("LIGHT", "إضاءة", "LIGHT_POINT"),
                ("CAMERA", "كاميرا", "CAMERA_DATA")):
            grid.operator("forge3d.quick_add", text=A(label),
                          icon=icon).kind = kind
        row = layout.row(align=True)
        row.scale_y = 1.7
        row.operator("object.duplicate_move", text="Duplicate",
                     icon="DUPLICATE")
        row.operator("object.delete", text="Delete", icon="TRASH")
        row = layout.row(align=True)
        row.scale_y = 1.7
        row.operator("ed.undo", text="Undo", icon="LOOP_BACK")
        row.operator("ed.redo", text=A("إعادة"), icon="LOOP_FORWARDS")
        row = layout.row(align=True)
        row.scale_y = 1.7
        row.operator("wm.save_mainfile", text="Save", icon="FILE_TICK")
        row.operator("wm.open_mainfile", text=A("فتح"), icon="FILE_FOLDER")
        layout.separator()
        layout.label(text=A("طريقة العرض"))
        row = layout.row(align=True)
        row.scale_y = 1.5
        for mode, label in (("WIREFRAME", "سلكي"), ("SOLID", "مصمت"),
                            ("MATERIAL", "خامات"),
                            ("RENDERED", "معاينة")):
            row.operator("forge3d.shading", text=A(label)).mode = mode
        row = layout.row(align=True)
        row.scale_y = 1.7
        row.operator("view3d.view_all", text="Frame All",
                     icon="FULLSCREEN_ENTER")
        row.operator("render.render", text="Render", icon="RENDER_STILL")


class VIEW3D_PT_forge_phone(bpy.types.Panel):
    bl_label = A("11 الهاتف والأداء")
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"
    bl_order = 21
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        ram_mb = _env_float("FORGE3D_RAM_MB", 0.0)
        if ram_mb:
            layout.label(text=A("رام الجهاز") + ": %.1f GB" % (ram_mb / 1024.0),
                         icon="MEMORY")
        layout.label(text=A("وضع الأداء") + ": %s"
                     % resolved_preset().title(),
                     icon="MODIFIER")
        row = layout.row(align=True)
        row.scale_y = 1.5
        for preset, label in (("LITE", "خفيف"), ("BALANCED", "متوازن"),
                              ("QUALITY", "جودة"), ("AUTO", "تلقائي")):
            row.operator("forge3d.apply_preset",
                         text=A(label)).preset = preset
        layout.separator()
        info = session_info()
        if info:
            age_min = max(0, int((time.time() - info["saved_at"]) / 60))
            layout.label(text=A("نسخة الجلسة") + ": %d min" % age_min,
                         icon="FILE_TICK")
        else:
            layout.label(text=A("لا نسخة جلسة بعد"), icon="FILE_TICK")
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("forge3d.save_session", text=A("حفظ الجلسة"))
        row.operator("forge3d.restore_session", text=A("استعادة"))
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.5
        col.operator("forge3d.first_run_setup", text="Phone Setup...",
                     icon="PREFERENCES")
        layout.separator()
        layout.label(text=A("إصبع للتدوير وإصبعان للتحريك والتكبير"))
        layout.label(text=A("قائمة سريعة من زر بداية بالأعلى"))


_CLASSES = (
    FORGE3D_OT_apply_preset,
    FORGE3D_OT_first_run,
    FORGE3D_OT_save_session,
    FORGE3D_OT_restore_session,
    FORGE3D_OT_quick_add,
    FORGE3D_OT_shading,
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
            print("Forge 3D: first-run dialog skipped:", exc)
    return None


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
            print("Forge 3D: cannot register %s: %s" % (cls.__name__, exc))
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
        print("Forge 3D: keymaps skipped:", exc)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    apply_phone_profile(scene_defaults=True)
    minutes = max(1, int(_config.get("autosave_minutes") or 3))
    if not bpy.app.timers.is_registered(_autosave_timer):
        bpy.app.timers.register(_autosave_timer,
                                first_interval=minutes * 60.0,
                                persistent=True)
    print("Forge 3D phone layer: scale %.2f, preset %s, autosave %d min"
          % (resolved_ui_scale(), resolved_preset(), minutes))


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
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
