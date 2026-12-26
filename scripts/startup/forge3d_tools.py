# Forge 3D Tools v6 — touch tools, Arabic tool search, performance tiers
# SPDX-License-Identifier: GPL-3.0-or-later
"""أدوات لمس مبسطة وبحث عربي وأداء — ملف مستقل جاهز للدمج.

Standalone add-on script for Forge 3D (Blender 5.3 phone build):
  * Arabic tool search (dialog + live panel field, Egyptian synonyms)
  * Simplified phone modeling with huge touch buttons
  * Large sculpt brushes with big size/strength sliders and +/- buttons
  * Undo/redo, autosave + session restore, one-tap GLB/OBJ export,
    one-tap light render
  * Performance/battery tiers: light / balanced / quality

Defensive by design: every step is isolated in try/except, startup is
never blocked, and operators from the sibling scripts
(forge3d_phone.py / forge3d_stage_d.py / forge3d_studio.py) are only
used after a hasattr check — each has an internal fallback, so this
file also works completely on its own.
"""

import difflib
import json
import os
import re
import time
import unicodedata

import bpy
from bpy.props import (EnumProperty, FloatProperty, IntProperty,
                       StringProperty)
from bpy.types import Operator, Panel

bl_info = {
    "name": "Forge 3D Tools (touch + Arabic search + performance)",
    "author": "Forge 3D",
    "version": (6, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "Huge touch modeling/sculpt tools, Arabic tool "
                   "search, autosave/session restore, one-tap "
                   "export/render, performance tiers.",
}

GOLD = (0.79, 0.66, 0.42)
_state = {"autosave": True, "interval": 120, "perf": "BALANCED",
          "brush_size": 90, "brush_strength": 0.5, "last_save": ""}


# --- Arabic shaping: Blender UI font has no bidi/shaping, so pre-shape ---
# (same approach as forge3d_studio.py A(); duplicated so this file is
# standalone and can be merged in any load order)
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
    if not text or not any("\u0600" <= c <= "\u06ff" for c in text):
        return text
    parts = []
    for token in text.split(" "):
        if any("\u0600" <= c <= "\u06ff" for c in token):
            parts.append(_shape_word(token))
        else:
            parts.append(token)
    return " ".join(reversed(parts))


# ---------------------------------------------------------------- helpers
def _set(obj, attr, value):
    if obj is None or not hasattr(obj, attr):
        return False
    try:
        setattr(obj, attr, value)
        return True
    except Exception:
        return False


def _op_exists(idname):
    """True only if bpy.ops.<idname> really exists (hasattr-guarded)."""
    try:
        node = bpy.ops
        for part in idname.split("."):
            if not hasattr(node, part):
                return False
            node = getattr(node, part)
        return callable(node)
    except Exception:
        return False


def _call_op(idname, *args, **kwargs):
    """Call an operator if it exists; return True on success."""
    if not _op_exists(idname):
        return False
    try:
        node = bpy.ops
        for part in idname.split("."):
            node = getattr(node, part)
        node(*args, **kwargs)
        return True
    except Exception as exc:
        print("Forge Tools: op %s skipped: %s" % (idname, exc))
        return False


def _active(context):
    try:
        return context.view_layer.objects.active
    except Exception:
        return getattr(context, "active_object", None)


def _selected(context):
    try:
        return list(context.selected_objects)
    except Exception:
        return []


def _object_mode(context):
    obj = _active(context)
    if obj is not None and getattr(obj, "mode", "OBJECT") != "OBJECT":
        _call_op("object.mode_set", mode="OBJECT")


def _btn(layout, idname, text, icon=None):
    """Draw a button only if the operator exists; return its props."""
    if not _op_exists(idname):
        return None
    try:
        if icon:
            return layout.operator(idname, text=A(text), icon=icon)
        return layout.operator(idname, text=A(text))
    except Exception:
        return None


# ---------------------------------------------------------- config/session
def _config_dir():
    try:
        return bpy.utils.user_resource("CONFIG", create=True)
    except Exception:
        return os.path.expanduser("~")


def _config_path():
    return os.path.join(_config_dir(), "forge3d_tools.json")


def _autosave_path():
    folder = os.path.join(_config_dir(), "forge3d_autosave")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        return os.path.join(_config_dir(), "forge3d-autosave.blend")
    return os.path.join(folder, "forge3d-autosave.blend")


def _save_config():
    try:
        with open(_config_path(), "w", encoding="utf-8") as fh:
            json.dump(_state, fh, indent=2, sort_keys=True)
    except Exception as exc:
        print("Forge Tools: config save skipped:", exc)


def _load_config():
    try:
        with open(_config_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        for key in _state:
            if key in data:
                _state[key] = data[key]
    except Exception:
        pass  # first run / unreadable config: keep defaults


def _export_dir():
    for candidate in ("~/Download/Forge3D", "~/Documents/Forge3D",
                      "~/Forge3D"):
        path = os.path.expanduser(candidate)
        try:
            os.makedirs(path, exist_ok=True)
            if os.access(path, os.W_OK):
                return path
        except Exception:
            continue
    try:
        return bpy.app.tempdir
    except Exception:
        return os.path.expanduser("~")


def _unique_path(folder, base, ext):
    path = os.path.join(folder, base + ext)
    if os.path.exists(path):
        path = os.path.join(
            folder, "%s-%s%s" % (base, time.strftime("%H%M%S"), ext))
    return path


# ------------------------------------------------------------- tool catalog
# key -> (Arabic label, icon, keywords). Keywords include Egyptian
# synonyms and English so search works however the user types it.
TOOL_CATALOG = [
    ("add_cube", "إضافة مكعب", "MESH_CUBE",
     ("مكعب", "اضافة مكعب", "زود مكعب", "cube", "box")),
    ("add_sphere", "إضافة كرة", "MESH_UVSPHERE",
     ("كرة", "كوره", "اضافة كرة", "sphere", "ball")),
    ("add_cylinder", "إضافة أسطوانة", "MESH_CYLINDER",
     ("اسطوانة", "اسطوانه", "cylinder")),
    ("add_cone", "إضافة مخروط", "MESH_CONE",
     ("مخروط", "cone")),
    ("add_torus", "إضافة حلقة", "MESH_TORUS",
     ("حلقة", "حلقه", "دونات", "torus", "donut")),
    ("add_plane", "إضافة سطح", "MESH_PLANE",
     ("سطح", "ارضية", "plane", "floor")),
    ("add_text", "إضافة نص", "FONT_DATA",
     ("نص", "كتابة", "حروف", "text", "font")),
    ("add_camera", "إضافة كاميرا", "CAMERA_DATA",
     ("كاميرا", "camera")),
    ("add_light", "إضافة إضاءة", "LIGHT_SUN",
     ("اضاءة", "نور", "لمبة", "light", "lamp")),
    ("delete", "حذف المحدد", "TRASH",
     ("حذف", "امسح", "شيل", "delete", "remove")),
    ("duplicate", "نسخ المحدد", "DUPLICATE",
     ("نسخ", "انسخ", "كرر", "duplicate", "copy")),
    ("undo", "تراجع", "LOOP_BACK",
     ("تراجع", "ارجع", "undo")),
    ("redo", "إعادة", "LOOP_FORWARDS",
     ("اعادة", "اعد", "redo")),
    ("move", "تحريك", "ORIENTATION_GLOBAL",
     ("تحريك", "حرك", "نقل", "move", "translate")),
    ("rotate", "تدوير", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير", "لف", "دور", "rotate")),
    ("scale", "تكبير وتصغير", "FULLSCREEN_ENTER",
     ("تكبير", "تصغير", "حجم", "scale", "resize")),
    ("scale_up", "تكبير 25٪", "ADD",
     ("كبر", "تكبير سريع", "bigger")),
    ("scale_down", "تصغير 20٪", "REMOVE",
     ("صغر", "تصغير سريع", "smaller")),
    ("subdivide", "تقسيم السطح", "MOD_SUBSURF",
     ("تقسيم", "قسم", "subdivide", "subsurf")),
    ("smooth", "تنعيم", "MOD_SMOOTH",
     ("تنعيم", "نعم", "smooth")),
    ("mirror", "مرآة", "MOD_MIRROR",
     ("مراة", "مرايا", "انعكاس", "mirror")),
    ("join", "تجميع في مجسّم واحد", "OBJECT_DATAMODE",
     ("تجميع", "اجمع", "دمج", "join", "merge")),
    ("separate", "فصل الأجزاء", "MOD_EXPLODE",
     ("فصل", "افصل", "separate", "split")),
    ("origin_center", "الأصل في المنتصف", "PIVOT_BOUNDBOX",
     ("اصل", "الاصل في المنتصف", "منتصف", "origin", "center")),
    ("apply_transforms", "تطبيق التحويلات", "CHECKMARK",
     ("تطبيق التحويلات", "ثبت التحويل", "apply")),
    ("edit_mode", "وضع التحرير", "EDITMODE_HLT",
     ("تحرير", "عدل النقاط", "edit mode")),
    ("object_mode", "وضع المجسّم", "OBJECT_DATAMODE",
     ("مجسم", "وضع المجسم", "object mode")),
    ("sculpt_clay", "نحت: طين", "BRUSH_DATA",
     ("نحت", "طين", "clay", "sculpt")),
    ("sculpt_smooth", "نحت: تنعيم", "BRUSH_DATA",
     ("نحت تنعيم", "نعم بالنحت", "sculpt smooth")),
    ("sculpt_inflate", "نحت: نفخ", "BRUSH_DATA",
     ("نفخ", "انفخ", "inflate")),
    ("sculpt_pinch", "نحت: قرص", "BRUSH_DATA",
     ("قرص", "اقرص", "ضغط", "pinch")),
    ("sculpt_flatten", "نحت: تسطيح", "BRUSH_DATA",
     ("تسطيح", "سطح بالنحت", "flatten")),
    ("material_gold", "خامة ذهبية", "MATERIAL",
     ("خامة", "ذهبي", "لون ذهبي", "gold", "material")),
    ("material_chrome", "خامة كروم", "MATERIAL",
     ("كروم", "فضي", "معدن", "chrome")),
    ("material_glass", "خامة زجاج", "MATERIAL",
     ("زجاج", "شفاف", "glass")),
    ("material_neon", "خامة نيون", "MATERIAL",
     ("نيون", "مضيء", "neon")),
    ("lighting_studio", "إضاءة استوديو", "LIGHT_AREA",
     ("اضاءة استوديو", "نور استوديو", "studio light")),
    ("lighting_sunset", "إضاءة غروب", "LIGHT_SUN",
     ("غروب", "شمس", "sunset")),
    ("camera_view", "منظر الكاميرا", "CAMERA_DATA",
     ("منظر الكاميرا", "شوف الكاميرا", "camera view")),
    ("frame_all", "عرض الكل", "FULLSCREEN_ENTER",
     ("عرض الكل", "وسط الشاشة", "frame all")),
    ("hide", "إخفاء المحدد", "HIDE_ON",
     ("اخفاء", "خبي", "hide")),
    ("show_all", "إظهار الكل", "HIDE_OFF",
     ("اظهار الكل", "بين الكل", "show all")),
    ("select_all", "تحديد الكل", "RESTRICT_SELECT_OFF",
     ("تحديد الكل", "حدد الكل", "select all")),
    ("save", "حفظ المشروع", "FILE_TICK",
     ("حفظ", "احفظ", "save")),
    ("autosave_toggle", "الحفظ التلقائي", "TIME",
     ("حفظ تلقائي", "autosave")),
    ("session_restore", "استعادة الجلسة", "RECOVER_LAST",
     ("استعادة", "استرجاع", "جلسة", "restore", "session")),
    ("export_glb", "تصدير GLB", "EXPORT",
     ("تصدير", "صدر", "glb", "gltf", "export")),
    ("export_obj", "تصدير OBJ", "EXPORT",
     ("تصدير obj", "obj")),
    ("render", "رندر بزر واحد", "RENDER_STILL",
     ("رندر", "تصوير", "صورة", "render")),
    ("perf_light", "أداء خفيف / بطارية", "TIME",
     ("خفيف", "بطارية", "توفير", "performance", "battery")),
    ("perf_balanced", "أداء متوازن", "PREFERENCES",
     ("متوازن", "balanced")),
    ("perf_quality", "جودة عالية", "RENDER_STILL",
     ("جودة", "جوده عاليه", "quality")),
]
_TOOL_BY_KEY = {entry[0]: entry for entry in TOOL_CATALOG}


def _normalize(text):
    """Normalize Arabic/English for forgiving search matching."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = re.sub(r"[\u064b-\u0652\u0640]", "", text)  # diacritics/tatweel
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"),
                     ("ى", "ي"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    text = re.sub(r"[^0-9a-z\u0600-\u06ff ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def search_tools(query, limit=24):
    """Return catalog entries matching an Arabic/English query.

    Empty query returns the whole catalog (popular tools first).
    Matching: exact keyword > substring > token overlap > fuzzy.
    Pure function — no bpy context needed, unit-testable with a stub.
    """
    query_n = _normalize(query)
    if not query_n:
        return list(TOOL_CATALOG[:limit])
    tokens = set(query_n.split())
    scored = []
    for index, entry in enumerate(TOOL_CATALOG):
        _key, label, _icon, keywords = entry
        haystacks = [_normalize(label)] + [_normalize(k) for k in keywords]
        score = 0.0
        for hay in haystacks:
            if not hay:
                continue
            if hay == query_n:
                score = max(score, 100.0)
            elif query_n in hay or hay in query_n:
                score = max(score, 80.0 - abs(len(hay) - len(query_n)))
            else:
                overlap = len(tokens & set(hay.split()))
                if overlap:
                    score = max(score, 50.0 + 10.0 * overlap)
                ratio = difflib.SequenceMatcher(None, query_n, hay).ratio()
                if ratio >= 0.62:
                    score = max(score, 40.0 * ratio)
        if score > 0:
            scored.append((-score, index, entry))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [entry for _score, _index, entry in scored[:limit]]


# ------------------------------------------------------- performance tiers
PERF_TIERS = {
    # samples / shadows / shadow size / simplify / subdiv / res % / cycles
    "LIGHT":    {"label": "خفيف",   "samples": 8,  "shadows": False,
                 "shadow_size": "512",  "simplify": True,  "subdiv": 0,
                 "res_pct": 50,  "cycles_samples": 16},
    "BALANCED": {"label": "متوازن", "samples": 32, "shadows": True,
                 "shadow_size": "1024", "simplify": True,  "subdiv": 1,
                 "res_pct": 75,  "cycles_samples": 64},
    "QUALITY":  {"label": "جودة",   "samples": 64, "shadows": True,
                 "shadow_size": "2048", "simplify": False, "subdiv": 6,
                 "res_pct": 100, "cycles_samples": 128},
}


def apply_perf_mode(scene, mode):
    """Apply a performance tier; return dict of what actually changed."""
    tier = PERF_TIERS.get(mode, PERF_TIERS["BALANCED"])
    applied = {}
    if scene is None:
        return applied
    eevee = getattr(scene, "eevee", None)
    for attr, value in (("taa_render_samples", tier["samples"]),
                        ("taa_samples", max(4, tier["samples"] // 2)),
                        ("use_shadows", tier["shadows"]),
                        ("shadow_cube_size", tier["shadow_size"]),
                        ("use_bloom", mode == "QUALITY")):
        if _set(eevee, attr, value):
            applied["eevee." + attr] = value
    render = getattr(scene, "render", None)
    for attr, value in (("use_simplify", tier["simplify"]),
                        ("simplify_subdivision", tier["subdiv"]),
                        ("resolution_percentage", tier["res_pct"])):
        if _set(render, attr, value):
            applied["render." + attr] = value
    cycles = getattr(scene, "cycles", None)
    for attr, value in (("samples", tier["cycles_samples"]),
                        ("use_denoising", mode != "LIGHT")):
        if _set(cycles, attr, value):
            applied["cycles." + attr] = value
    try:
        scene["forge3d_perf_mode"] = mode
    except Exception:
        pass
    _state["perf"] = mode
    return applied


# ------------------------------------------------------------- modeling ops
def _need_mesh(context, report):
    obj = _active(context)
    if obj is None or getattr(obj, "type", None) != "MESH":
        if report is not None:
            report({"WARNING"}, A("اختر مجسّمًا أولًا"))
        return None
    return obj


def model_action(context, action, report=None):
    """Simplified phone modeling. Returns True on success."""
    try:
        if action in ("SCALE_UP", "SCALE_DOWN"):
            factor = 1.25 if action == "SCALE_UP" else 0.8
            targets = _selected(context) or (
                [_active(context)] if _active(context) else [])
            if not targets:
                if report:
                    report({"WARNING"}, A("اختر مجسّمًا أولًا"))
                return False
            _object_mode(context)
            for obj in targets:
                try:
                    obj.scale = tuple(s * factor for s in obj.scale)
                except Exception:
                    pass
            return True
        if action == "JOIN":
            if len(_selected(context)) < 2:
                if report:
                    report({"WARNING"}, A("حدّد مجسّمين أو أكثر للتجميع"))
                return False
            _object_mode(context)
            return _call_op("object.join")
        if action == "SEPARATE":
            obj = _need_mesh(context, report)
            if obj is None:
                return False
            if getattr(obj, "mode", "OBJECT") != "EDIT":
                _call_op("object.mode_set", mode="EDIT")
            ok = _call_op("mesh.separate", type="LOOSE")
            _object_mode(context)
            return ok
        obj = _need_mesh(context, report)
        if obj is None:
            return False
        if action == "SUBDIVIDE":
            if getattr(obj, "mode", "OBJECT") == "EDIT":
                return _call_op("mesh.subdivide", number_cuts=1)
            mod = next((m for m in obj.modifiers
                        if m.type == "SUBSURF"), None)
            if mod is None:
                mod = obj.modifiers.new("ForgeSubdiv", "SUBSURF")
                mod.levels = 1
                mod.render_levels = 2
            else:
                mod.levels = min(3, mod.levels + 1)
                mod.render_levels = min(3, mod.render_levels + 1)
            return True
        if action == "SMOOTH":
            if getattr(obj, "mode", "OBJECT") == "EDIT":
                return _call_op("mesh.vertices_smooth", factor=0.5)
            ok = _call_op("object.shade_smooth")
            if not any(m.type == "SMOOTH" for m in obj.modifiers):
                try:
                    mod = obj.modifiers.new("ForgeSmooth", "SMOOTH")
                    mod.factor = 0.5
                    mod.iterations = 2
                except Exception:
                    pass
            return ok
        if action == "MIRROR":
            _object_mode(context)
            if any(m.type == "MIRROR" for m in obj.modifiers):
                if report:
                    report({"INFO"}, A("المرآة موجودة بالفعل"))
                return True
            mod = obj.modifiers.new("ForgeMirror", "MIRROR")
            _set(mod, "use_axis", (True, False, False))
            _set(mod, "use_clip", True)
            return True
        if action == "ORIGIN_CENTER":
            _object_mode(context)
            return _call_op("object.origin_set", type="ORIGIN_GEOMETRY",
                            center="BOUNDS")
        if action == "APPLY_TRANSFORMS":
            _object_mode(context)
            return _call_op("object.transform_apply", location=True,
                            rotation=True, scale=True)
    except Exception as exc:
        print("Forge Tools: model_action %s skipped: %s" % (action, exc))
        if report:
            report({"WARNING"}, str(exc))
    return False


# --------------------------------------------------------------- sculpt ops
# kind -> (Arabic label, builtin tool id, brush sculpt_tool enum)
SCULPT_BRUSHES = {
    "CLAY":    ("طين",   "builtin_brush.Clay Strips", "CLAY_STRIPS"),
    "SMOOTH":  ("تنعيم", "builtin_brush.Smooth",      "SMOOTH"),
    "INFLATE": ("نفخ",   "builtin_brush.Inflate",     "INFLATE"),
    "PINCH":   ("قرص",   "builtin_brush.Pinch",       "PINCH"),
    "FLATTEN": ("تسطيح", "builtin_brush.Flatten",     "FLATTEN"),
    "DRAW":    ("رسم",   "builtin_brush.Draw",        "DRAW"),
    "GRAB":    ("سحب",   "builtin_brush.Grab",        "GRAB"),
}


def apply_brush_settings(context):
    """Push stored size/strength onto the active sculpt brush."""
    try:
        sculpt = context.tool_settings.sculpt
        brush = getattr(sculpt, "brush", None)
        unified = getattr(sculpt, "unified_paint_settings", None)
        _set(unified, "use_unified_size", True)
        _set(unified, "use_unified_strength", True)
        _set(unified, "size", int(_state["brush_size"]))
        _set(unified, "strength", float(_state["brush_strength"]))
        _set(brush, "size", int(_state["brush_size"]))
        _set(brush, "strength", float(_state["brush_strength"]))
        return brush is not None
    except Exception as exc:
        print("Forge Tools: brush settings skipped:", exc)
        return False


def sculpt_brush(context, kind, report=None):
    obj = _need_mesh(context, report)
    if obj is None:
        return False
    _label, tool_id, brush_enum = SCULPT_BRUSHES.get(
        kind, SCULPT_BRUSHES["CLAY"])
    try:
        if getattr(obj, "mode", "OBJECT") != "SCULPT":
            _call_op("object.mode_set", mode="SCULPT")
        # Prefer the sibling script's operator when it knows this brush.
        delegated = False
        if kind in ("CLAY", "SMOOTH", "PINCH", "FLATTEN", "DRAW", "GRAB"):
            delegated = _call_op("forge3d.sculpt_tool", kind=kind)
        if not delegated:
            if not _call_op("wm.tool_set_by_id", name=tool_id):
                try:
                    brush = context.tool_settings.sculpt.brush
                    _set(brush, "sculpt_tool", brush_enum)
                except Exception:
                    pass
        apply_brush_settings(context)
        return True
    except Exception as exc:
        print("Forge Tools: sculpt_brush skipped:", exc)
        if report:
            report({"WARNING"}, str(exc))
        return False


# ------------------------------------------------------- autosave / session
def save_session_copy(context=None):
    """Save an autosave copy + session metadata. Never blocks/raises."""
    try:
        path = _autosave_path()
        ok = _call_op("wm.save_as_mainfile", filepath=path, copy=True)
        if not ok:
            ok = _call_op("wm.save_mainfile", filepath=path, copy=True)
        _state["last_save"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _state["session_file"] = getattr(bpy.data, "filepath", "") or ""
        _state["autosave_file"] = path if ok else ""
        _save_config()
        return path if ok else ""
    except Exception as exc:
        print("Forge Tools: autosave skipped:", exc)
        return ""


def _autosave_tick():
    """Timer callback: reschedule itself while autosave is on."""
    try:
        if not _state.get("autosave"):
            return None
        save_session_copy()
    except Exception as exc:
        print("Forge Tools: autosave tick skipped:", exc)
    return max(30, int(_state.get("interval", 120)))


def _start_autosave_timer():
    try:
        timers = bpy.app.timers
        if timers.is_registered(_autosave_tick):
            timers.unregister(_autosave_tick)
        if _state.get("autosave"):
            timers.register(_autosave_tick,
                            first_interval=max(
                                30, int(_state.get("interval", 120))),
                            persistent=True)
    except Exception as exc:
        print("Forge Tools: autosave timer skipped:", exc)


def _stop_autosave_timer():
    try:
        if bpy.app.timers.is_registered(_autosave_tick):
            bpy.app.timers.unregister(_autosave_tick)
    except Exception:
        pass


# ------------------------------------------------------------ export/render
def quick_export(context, kind, report=None):
    """One-tap GLB/OBJ export. Returns the written path or ''."""
    try:
        _object_mode(context)
        base = os.path.splitext(
            os.path.basename(getattr(bpy.data, "filepath", "") or ""))[0] \
            or "forge3d-scene"
        folder = _export_dir()
        if kind == "GLB":
            path = _unique_path(folder, base, ".glb")
            ok = _call_op("export_scene.gltf", filepath=path,
                          export_format="GLB")
        else:
            path = _unique_path(folder, base, ".obj")
            ok = _call_op("wm.obj_export", filepath=path) or \
                _call_op("export_scene.obj", filepath=path)
        if ok and report:
            report({"INFO"}, A("تم التصدير") + ": " + path)
        elif report:
            report({"WARNING"}, A("التصدير غير متاح في هذه النسخة"))
        return path if ok else ""
    except Exception as exc:
        print("Forge Tools: export skipped:", exc)
        if report:
            report({"WARNING"}, str(exc))
        return ""


def quick_render(context, report=None):
    """One-tap phone-light render (Eevee, tier resolution/samples)."""
    try:
        scene = context.scene
        if getattr(scene, "camera", None) is None:
            if _call_op("object.camera_add", location=(6, -6, 4),
                        rotation=(1.1, 0.0, 0.785)):
                _set(scene, "camera", _active(context))
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if _set(scene.render, "engine", engine):
                break
        apply_perf_mode(scene, _state.get("perf", "BALANCED"))
        _set(getattr(scene.render, "image_settings", None),
             "file_format", "PNG")
        path = _unique_path(_export_dir(), "forge3d-render", ".png")
        _set(scene.render, "filepath", path)
        ok = _call_op("render.render", write_still=True)
        if ok and report:
            report({"INFO"}, A("تم الرندر") + ": " + path)
        elif report:
            report({"WARNING"}, A("الرندر غير متاح الآن"))
        return path if ok else ""
    except Exception as exc:
        print("Forge Tools: render skipped:", exc)
        if report:
            report({"WARNING"}, str(exc))
        return ""


def _simple_material(context, name, color, metallic, roughness,
                     emission=None):
    """Fallback material when forge3d.material (stage D) is absent."""
    obj = _active(context)
    if obj is None or getattr(obj, "type", None) not in (
            "MESH", "FONT", "CURVE"):
        return False
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission is not None:
            for socket in ("Emission Color", "Emission"):
                if socket in bsdf.inputs:
                    bsdf.inputs[socket].default_value = (*emission, 1.0)
                    break
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 3.0
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return True


def _simple_lighting(context, kind):
    """Fallback lighting rig when forge3d.lighting (stage D) is absent."""
    _object_mode(context)
    if kind == "SUNSET":
        ok = _call_op("object.light_add", type="SUN",
                      location=(6, -2, 3), rotation=(1.1, 0.3, 1.2))
        light = _active(context)
        if light is not None and hasattr(light, "data"):
            _set(light.data, "energy", 3.5)
            _set(light.data, "color", (1.0, 0.55, 0.3))
        return ok
    ok = _call_op("object.light_add", type="AREA", location=(3, -3, 4),
                  rotation=(1.1, 0.0, 0.785))
    light = _active(context)
    if light is not None and hasattr(light, "data"):
        _set(light.data, "energy", 600)
        _set(light.data, "size", 3)
    return ok


def _view_op(context, idname, **kwargs):
    """Run a view3d operator with a VIEW_3D area override if possible."""
    try:
        screen = context.screen
        area = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
        region = next((r for r in area.regions if r.type == "WINDOW"),
                      None) if area else None
        if area is not None and region is not None:
            with context.temp_override(area=area, region=region):
                return _call_op(idname, **kwargs)
    except Exception:
        pass
    return _call_op(idname, **kwargs)


# ------------------------------------------------------------ tool runners
def _add_primitive(context, action, fallback_idname, **kwargs):
    """Prefer stage-D forge3d.model_action, else the core operator."""
    if _call_op("forge3d.model_action", action=action):
        return True
    return _call_op(fallback_idname, **kwargs)


def _shortcut(context, action, fallback):
    if _call_op("forge3d.shortcut", action=action):
        return True
    return fallback()


def _material(context, kind, name, color, metallic, roughness,
              emission=None):
    if _call_op("forge3d.material", kind=kind):
        return True
    return _simple_material(context, name, color, metallic, roughness,
                            emission)


def _transform(context, idname, report):
    ok = _view_op(context, idname)
    if not ok and report:
        report({"INFO"}, A("استخدم أسهم التحريك الظاهرة على المجسّم"))
    return ok


def run_tool(context, key, report=None):
    """Execute a catalog tool by key. Every branch is failure-isolated."""
    try:
        if key == "add_cube":
            return _add_primitive(context, "ADD_CUBE",
                                  "mesh.primitive_cube_add")
        if key == "add_sphere":
            ok = _add_primitive(context, "ADD_SPHERE",
                                "mesh.primitive_uv_sphere_add")
            _call_op("object.shade_smooth")
            return ok
        if key == "add_cylinder":
            ok = _add_primitive(context, "ADD_CYLINDER",
                                "mesh.primitive_cylinder_add")
            _call_op("object.shade_smooth")
            return ok
        if key == "add_cone":
            return _add_primitive(context, "ADD_CONE",
                                  "mesh.primitive_cone_add")
        if key == "add_torus":
            return _add_primitive(context, "ADD_TORUS",
                                  "mesh.primitive_torus_add")
        if key == "add_plane":
            return _add_primitive(context, "ADD_PLANE",
                                  "mesh.primitive_plane_add")
        if key == "add_text":
            return _call_op("object.text_add")
        if key == "add_camera":
            return _call_op("object.camera_add", location=(6, -6, 4),
                            rotation=(1.1, 0.0, 0.785))
        if key == "add_light":
            return _call_op("object.light_add", type="AREA",
                            location=(3, -3, 4), rotation=(1.1, 0.0, 0.785))
        if key == "delete":
            return _shortcut(context, "DELETE", lambda: (
                _object_mode(context),
                _call_op("object.delete", use_global=False))[1])
        if key == "duplicate":
            return _shortcut(context, "DUPLICATE", lambda: (
                _object_mode(context),
                _call_op("object.duplicate_move"))[1])
        if key == "undo":
            return _call_op("ed.undo")
        if key == "redo":
            return _call_op("ed.redo")
        if key == "move":
            return _transform(context, "transform.translate", report)
        if key == "rotate":
            return _transform(context, "transform.rotate", report)
        if key == "scale":
            return _transform(context, "transform.resize", report)
        if key in ("scale_up", "scale_down", "subdivide", "smooth",
                   "mirror", "join", "separate", "origin_center",
                   "apply_transforms"):
            return model_action(context, key.upper(), report)
        if key == "edit_mode":
            return _call_op("object.mode_set", mode="EDIT")
        if key == "object_mode":
            _object_mode(context)
            return True
        if key.startswith("sculpt_"):
            return sculpt_brush(context, key[len("sculpt_"):].upper(),
                                report)
        if key == "material_gold":
            return _material(context, "GOLD", "Forge Gold", GOLD, 0.9, 0.3)
        if key == "material_chrome":
            return _material(context, "CHROME", "Forge Chrome",
                             (0.9, 0.9, 0.92), 1.0, 0.08)
        if key == "material_glass":
            return _material(context, "GLASS", "Forge Glass",
                             (0.75, 0.88, 0.95), 0.0, 0.05)
        if key == "material_neon":
            return _material(context, "NEON", "Forge Neon",
                             (0.1, 0.8, 1.0), 0.0, 0.4,
                             emission=(0.1, 0.8, 1.0))
        if key == "lighting_studio":
            return _call_op("forge3d.lighting", kind="THREE_POINT") or \
                _simple_lighting(context, "STUDIO")
        if key == "lighting_sunset":
            return _call_op("forge3d.lighting", kind="SUNSET") or \
                _simple_lighting(context, "SUNSET")
        if key == "camera_view":
            return _shortcut(context, "CAMERA", lambda: _view_op(
                context, "view3d.view_camera"))
        if key == "frame_all":
            return _shortcut(context, "FRAME_ALL", lambda: _view_op(
                context, "view3d.view_all"))
        if key == "hide":
            return _shortcut(context, "HIDE", lambda: _call_op(
                "object.hide_view_set", unselected=False))
        if key == "show_all":
            return _shortcut(context, "SHOW_ALL", lambda: _call_op(
                "object.hide_view_clear"))
        if key == "select_all":
            return _shortcut(context, "SELECT_ALL", lambda: _call_op(
                "object.select_all", action="SELECT"))
        if key == "save":
            if getattr(bpy.data, "filepath", ""):
                return _call_op("wm.save_mainfile")
            return _call_op("wm.save_as_mainfile", "INVOKE_DEFAULT")
        if key == "autosave_toggle":
            return _call_op("forge3d.autosave_toggle")
        if key == "session_restore":
            return _call_op("forge3d.session_restore", "INVOKE_DEFAULT")
        if key == "export_glb":
            return bool(quick_export(context, "GLB", report))
        if key == "export_obj":
            return bool(quick_export(context, "OBJ", report))
        if key == "render":
            return bool(quick_render(context, report))
        if key.startswith("perf_"):
            mode = key[len("perf_"):].upper()
            apply_perf_mode(context.scene, mode)
            _save_config()
            if report:
                report({"INFO"}, A("وضع الأداء") + ": " +
                       A(PERF_TIERS[mode]["label"]))
            return True
    except Exception as exc:
        print("Forge Tools: run_tool %s skipped: %s" % (key, exc))
        if report:
            report({"WARNING"}, str(exc))
    return False


# ---------------------------------------------------------------- operators
class FORGE3D_OT_tool_run(Operator):
    """تنفيذ أداة من كتالوج البحث العربي"""
    bl_idname = "forge3d.tool_run"
    bl_label = A("تشغيل أداة")
    bl_options = {"REGISTER", "UNDO"}
    tool_id: StringProperty(default="add_cube")

    def execute(self, context):
        if self.tool_id not in _TOOL_BY_KEY:
            self.report({"WARNING"}, A("أداة غير معروفة"))
            return {"CANCELLED"}
        ok = run_tool(context, self.tool_id, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_tool_search(Operator):
    """بحث أدوات عربي: اكتب اسم الأداة واضغط الزر الكبير"""
    bl_idname = "forge3d.tool_search"
    bl_label = A("بحث أدوات")
    bl_options = {"REGISTER"}
    query: StringProperty(name="Search", default="")

    def invoke(self, context, event):
        try:
            self.query = getattr(context.scene,
                                 "forge3d_tool_query", "") or ""
        except Exception:
            pass
        return context.window_manager.invoke_props_dialog(self, width=720)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("ابحث عن أداة بالعربي"), icon="VIEWZOOM")
        row = layout.row(align=True)
        row.scale_y = 2.2
        row.prop(self, "query", text="", icon="VIEWZOOM")
        results = search_tools(self.query, limit=18)
        if not results:
            layout.label(text=A("لا نتائج — جرّب: مكعب، نحت، حذف، رندر"),
                         icon="INFO")
            return
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for key, label, icon, _keywords in results:
            props = _btn(grid, "forge3d.tool_run", label, icon)
            if props is not None:
                props.tool_id = key

    def execute(self, context):
        # OK only closes the dialog: result buttons already ran their
        # tool, and re-running the best match here would double-apply.
        try:
            _set(context.scene, "forge3d_tool_query", self.query)
        except Exception:
            pass
        return {"FINISHED"}


class FORGE3D_OT_model_tool(Operator):
    """أدوات نمذجة مبسطة للهاتف"""
    bl_idname = "forge3d.model_tool"
    bl_label = A("أداة نمذجة")
    bl_options = {"REGISTER", "UNDO"}
    action: EnumProperty(items=[
        ("SUBDIVIDE", "تقسيم", ""), ("SMOOTH", "تنعيم", ""),
        ("SCALE_UP", "تكبير", ""), ("SCALE_DOWN", "تصغير", ""),
        ("MIRROR", "مرآة", ""), ("JOIN", "تجميع", ""),
        ("SEPARATE", "فصل", ""), ("ORIGIN_CENTER", "الأصل في المنتصف", ""),
        ("APPLY_TRANSFORMS", "تطبيق التحويلات", "")])

    def execute(self, context):
        ok = model_action(context, self.action, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_sculpt_brush(Operator):
    """فرشاة نحت لمسية كبيرة"""
    bl_idname = "forge3d.sculpt_brush"
    bl_label = A("فرشاة نحت")
    bl_options = {"REGISTER"}
    kind: EnumProperty(items=[(k, v[0], "")
                              for k, v in SCULPT_BRUSHES.items()])

    def execute(self, context):
        ok = sculpt_brush(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_brush_adjust(Operator):
    """تكبير/تصغير فرشاة النحت وقوتها بأزرار ضخمة"""
    bl_idname = "forge3d.brush_adjust"
    bl_label = A("ضبط الفرشاة")
    bl_options = {"REGISTER"}
    action: EnumProperty(items=[
        ("BIGGER", "فرشاة أكبر", ""), ("SMALLER", "فرشاة أصغر", ""),
        ("STRONGER", "قوة أعلى", ""), ("SOFTER", "قوة أقل", "")])

    def execute(self, context):
        try:
            if self.action == "BIGGER":
                _state["brush_size"] = min(400, _state["brush_size"] + 20)
            elif self.action == "SMALLER":
                _state["brush_size"] = max(10, _state["brush_size"] - 20)
            elif self.action == "STRONGER":
                _state["brush_strength"] = min(
                    1.0, round(_state["brush_strength"] + 0.1, 2))
            else:
                _state["brush_strength"] = max(
                    0.05, round(_state["brush_strength"] - 0.1, 2))
            scene = context.scene
            _set(scene, "forge3d_brush_size", int(_state["brush_size"]))
            _set(scene, "forge3d_brush_strength",
                 float(_state["brush_strength"]))
            apply_brush_settings(context)
            _save_config()
            self.report({"INFO"}, "%s %d / %s %.1f" % (
                A("حجم الفرشاة"), _state["brush_size"],
                A("القوة"), _state["brush_strength"]))
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_perf_mode(Operator):
    """درجة أداء/بطارية: خفيف، متوازن، جودة"""
    bl_idname = "forge3d.perf_mode"
    bl_label = A("وضع الأداء")
    bl_options = {"REGISTER"}
    mode: EnumProperty(items=[(k, v["label"], "")
                              for k, v in PERF_TIERS.items()])

    def execute(self, context):
        try:
            apply_perf_mode(context.scene, self.mode)
            _save_config()
            self.report({"INFO"}, A("وضع الأداء") + ": " +
                        A(PERF_TIERS[self.mode]["label"]))
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_autosave_toggle(Operator):
    """تشغيل/إيقاف الحفظ التلقائي واستعادة الجلسة"""
    bl_idname = "forge3d.autosave_toggle"
    bl_label = A("الحفظ التلقائي")
    bl_options = {"REGISTER"}

    def execute(self, context):
        _state["autosave"] = not _state.get("autosave", True)
        _start_autosave_timer()
        _save_config()
        self.report({"INFO"}, A("الحفظ التلقائي يعمل")
                    if _state["autosave"] else A("أُوقف الحفظ التلقائي"))
        return {"FINISHED"}


class FORGE3D_OT_autosave_interval(Operator):
    """فاصل الحفظ التلقائي بالدقائق"""
    bl_idname = "forge3d.autosave_interval"
    bl_label = A("فترة الحفظ التلقائي")
    bl_options = {"REGISTER"}
    minutes: EnumProperty(items=[("1", "دقيقة", ""), ("2", "دقيقتان", ""),
                                 ("5", "5 دقائق", "")])

    def execute(self, context):
        _state["interval"] = int(self.minutes) * 60
        _state["autosave"] = True
        _start_autosave_timer()
        _save_config()
        self.report({"INFO"}, A("حفظ تلقائي كل") + " " +
                    self.minutes + " " + A("دقيقة"))
        return {"FINISHED"}


class FORGE3D_OT_session_save(Operator):
    """حفظ نسخة جلسة الآن لاستعادتها لاحقًا"""
    bl_idname = "forge3d.session_save"
    bl_label = A("حفظ الجلسة الآن")
    bl_options = {"REGISTER"}

    def execute(self, context):
        path = save_session_copy(context)
        if path:
            self.report({"INFO"}, A("حُفظت الجلسة") + ": " + path)
            return {"FINISHED"}
        self.report({"WARNING"}, A("تعذّر حفظ الجلسة"))
        return {"CANCELLED"}


class FORGE3D_OT_session_restore(Operator):
    """استعادة آخر جلسة محفوظة تلقائيًا"""
    bl_idname = "forge3d.session_restore"
    bl_label = A("استعادة الجلسة")
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=640)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("استعادة آخر جلسة محفوظة؟"), icon="RECOVER_LAST")
        layout.label(text=A("سيُفتح ملف الحفظ التلقائي بدل المشهد الحالي"))
        if _state.get("last_save"):
            layout.label(text=A("آخر حفظ") + ": " + _state["last_save"])
        row = layout.row(align=True)
        row.scale_y = 2.2
        row.label(text=A("اضغط OK للاستعادة أو إلغاء للرجوع"))

    def execute(self, context):
        path = _autosave_path()
        if not os.path.exists(path):
            self.report({"WARNING"}, A("لا توجد جلسة محفوظة بعد"))
            return {"CANCELLED"}
        ok = _call_op("wm.open_mainfile", filepath=path)
        if not ok:
            self.report({"WARNING"}, A("تعذّرت استعادة الجلسة"))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_quick_export(Operator):
    """تصدير GLB/OBJ بزر واحد"""
    bl_idname = "forge3d.quick_export"
    bl_label = A("تصدير سريع")
    bl_options = {"REGISTER"}
    kind: EnumProperty(items=[("GLB", "GLB", ""), ("OBJ", "OBJ", "")])

    def execute(self, context):
        path = quick_export(context, self.kind, self.report)
        return {"FINISHED"} if path else {"CANCELLED"}


class FORGE3D_OT_quick_render(Operator):
    """رندر بزر واحد بإعدادات هاتف خفيفة"""
    bl_idname = "forge3d.quick_render"
    bl_label = A("تصوير سريع")
    bl_options = {"REGISTER"}

    def execute(self, context):
        path = quick_render(context, self.report)
        return {"FINISHED"} if path else {"CANCELLED"}


# ------------------------------------------------------------------ panels
class _ToolsPanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge"


class FORGE3D_PT_tools_search(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_search"
    bl_label = A("6 بحث الأدوات")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 5

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.3
        _btn(col, "forge3d.tool_search", "بحث أدوات بالعربي", "VIEWZOOM")
        scene = context.scene
        if hasattr(scene, "forge3d_tool_query"):
            row = layout.row(align=True)
            row.scale_y = 2.0
            row.prop(scene, "forge3d_tool_query", text="",
                     icon="VIEWZOOM")
            query = scene.forge3d_tool_query or ""
            if query.strip():
                results = search_tools(query, limit=8)
                if not results:
                    layout.label(text=A("لا نتائج — جرّب كلمة أبسط"),
                                 icon="INFO")
                grid = layout.grid_flow(row_major=True, columns=2,
                                        align=True)
                grid.scale_y = 2.2
                for key, label, icon, _kw in results:
                    props = _btn(grid, "forge3d.tool_run", label, icon)
                    if props is not None:
                        props.tool_id = key
        layout.label(text=A("أدوات سريعة"), icon="TOOL_SETTINGS")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.0
        for key in ("add_cube", "add_sphere", "duplicate", "delete",
                    "undo", "redo"):
            _key, label, icon, _kw = _TOOL_BY_KEY[key]
            props = _btn(grid, "forge3d.tool_run", label, icon)
            if props is not None:
                props.tool_id = key


class FORGE3D_PT_tools_model(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_model"
    bl_label = A("7 أدوات النمذجة")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 6

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.3
        for action, label, icon in (
                ("SUBDIVIDE", "تقسيم السطح", "MOD_SUBSURF"),
                ("SMOOTH", "تنعيم", "MOD_SMOOTH"),
                ("SCALE_UP", "تكبير 25٪", "ADD"),
                ("SCALE_DOWN", "تصغير 20٪", "REMOVE"),
                ("MIRROR", "مرآة", "MOD_MIRROR"),
                ("JOIN", "تجميع", "OBJECT_DATAMODE"),
                ("SEPARATE", "فصل الأجزاء", "MOD_EXPLODE"),
                ("ORIGIN_CENTER", "الأصل في المنتصف", "PIVOT_BOUNDBOX"),
                ("APPLY_TRANSFORMS", "تطبيق التحويلات", "CHECKMARK")):
            props = _btn(grid, "forge3d.model_tool", label, icon)
            if props is not None:
                props.action = action
        layout.label(text=A("تحريك وتدوير"), icon="ORIENTATION_GLOBAL")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.2
        for key in ("move", "rotate", "scale"):
            _key, label, icon, _kw = _TOOL_BY_KEY[key]
            props = _btn(grid, "forge3d.tool_run", label, icon)
            if props is not None:
                props.tool_id = key


class FORGE3D_PT_tools_sculpt(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_sculpt"
    bl_label = A("8 فرش النحت")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 7

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for kind in ("CLAY", "SMOOTH", "INFLATE", "PINCH", "FLATTEN",
                     "GRAB"):
            props = _btn(grid, "forge3d.sculpt_brush",
                         SCULPT_BRUSHES[kind][0], "BRUSH_DATA")
            if props is not None:
                props.kind = kind
        scene = context.scene
        if hasattr(scene, "forge3d_brush_size"):
            col = layout.column(align=True)
            col.scale_y = 2.2
            col.prop(scene, "forge3d_brush_size",
                     text=A("حجم الفرشاة"), slider=True)
            col.prop(scene, "forge3d_brush_strength",
                     text=A("قوة الفرشاة"), slider=True)
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for action, label in (("BIGGER", "فرشاة أكبر +"),
                              ("SMALLER", "فرشاة أصغر −"),
                              ("STRONGER", "قوة أعلى +"),
                              ("SOFTER", "قوة أقل −")):
            props = _btn(grid, "forge3d.brush_adjust", label)
            if props is not None:
                props.action = action


class FORGE3D_PT_tools_finish(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_finish"
    bl_label = A("9 حفظ وتصدير وأداء")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 8

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        for key in ("undo", "redo"):
            _key, label, icon, _kw = _TOOL_BY_KEY[key]
            props = _btn(grid, "forge3d.tool_run", label, icon)
            if props is not None:
                props.tool_id = key
        col = layout.column(align=True)
        col.scale_y = 2.3
        props = _btn(col, "forge3d.tool_run", "حفظ المشروع", "FILE_TICK")
        if props is not None:
            props.tool_id = "save"
        state = "يعمل" if _state.get("autosave") else "متوقف"
        _btn(col, "forge3d.autosave_toggle",
             "الحفظ التلقائي: " + state, "TIME")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.0
        for minutes, label in (("1", "كل دقيقة"), ("2", "كل دقيقتين"),
                               ("5", "كل 5 دقائق")):
            props = _btn(grid, "forge3d.autosave_interval", label)
            if props is not None:
                props.minutes = minutes
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.2
        _btn(grid, "forge3d.session_save", "حفظ الجلسة الآن", "FILE_TICK")
        _btn(grid, "forge3d.session_restore", "استعادة الجلسة",
             "RECOVER_LAST")
        if _state.get("last_save"):
            layout.label(text=A("آخر حفظ تلقائي") + ": " +
                         _state["last_save"], icon="TIME")
        layout.label(text=A("تصدير ورندر بزر واحد"), icon="EXPORT")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.3
        for kind, label in (("GLB", "تصدير GLB"), ("OBJ", "تصدير OBJ")):
            props = _btn(grid, "forge3d.quick_export", label, "EXPORT")
            if props is not None:
                props.kind = kind
        col = layout.column(align=True)
        col.scale_y = 2.4
        _btn(col, "forge3d.quick_render", "رندر بزر واحد", "RENDER_STILL")
        layout.label(text=A("الأداء والبطارية"), icon="PREFERENCES")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.3
        for mode in ("LIGHT", "BALANCED", "QUALITY"):
            label = PERF_TIERS[mode]["label"]
            if _state.get("perf") == mode:
                label = "✓ " + label
            props = _btn(grid, "forge3d.perf_mode", label)
            if props is not None:
                props.mode = mode
        tier = PERF_TIERS.get(_state.get("perf", "BALANCED"),
                              PERF_TIERS["BALANCED"])
        layout.label(text=A("عينات الرندر") + ": %d — " % tier["samples"] +
                     A("دقة") + " %d%%" % tier["res_pct"], icon="INFO")


_CLASSES = (
    FORGE3D_OT_tool_run, FORGE3D_OT_tool_search, FORGE3D_OT_model_tool,
    FORGE3D_OT_sculpt_brush, FORGE3D_OT_brush_adjust,
    FORGE3D_OT_perf_mode, FORGE3D_OT_autosave_toggle,
    FORGE3D_OT_autosave_interval, FORGE3D_OT_session_save,
    FORGE3D_OT_session_restore, FORGE3D_OT_quick_export,
    FORGE3D_OT_quick_render,
    FORGE3D_PT_tools_search, FORGE3D_PT_tools_model,
    FORGE3D_PT_tools_sculpt, FORGE3D_PT_tools_finish,
)


# ------------------------------------------------------------ scene props
def _on_brush_size(self, context):
    try:
        _state["brush_size"] = int(self.forge3d_brush_size)
        apply_brush_settings(context)
    except Exception:
        pass


def _on_brush_strength(self, context):
    try:
        _state["brush_strength"] = float(self.forge3d_brush_strength)
        apply_brush_settings(context)
    except Exception:
        pass


def _register_scene_props():
    scene_type = bpy.types.Scene
    props = {
        "forge3d_tool_query": StringProperty(
            name="Tool Search", default="",
            description="ابحث عن أداة بالعربي"),
        "forge3d_brush_size": IntProperty(
            name="Brush Size", default=int(_state["brush_size"]),
            min=10, max=400, update=_on_brush_size),
        "forge3d_brush_strength": FloatProperty(
            name="Brush Strength",
            default=float(_state["brush_strength"]),
            min=0.05, max=1.0, update=_on_brush_strength),
    }
    for name, prop in props.items():
        try:
            if not hasattr(scene_type, name):
                setattr(scene_type, name, prop)
        except Exception as exc:
            print("Forge Tools: scene prop %s skipped: %s" % (name, exc))


def _unregister_scene_props():
    for name in ("forge3d_tool_query", "forge3d_brush_size",
                 "forge3d_brush_strength"):
        try:
            if hasattr(bpy.types.Scene, name):
                delattr(bpy.types.Scene, name)
        except Exception:
            pass


def _deferred_perf():
    try:
        apply_perf_mode(bpy.context.scene, _state.get("perf", "BALANCED"))
    except Exception as exc:
        print("Forge Tools: deferred perf skipped:", exc)
    return None


# ------------------------------------------------------------------ startup
def register():
    """Never raises: each step is isolated so startup cannot block."""
    _load_config()
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            print("Forge Tools: cannot register %s: %s"
                  % (cls.__name__, exc))
    try:
        _register_scene_props()
    except Exception as exc:
        print("Forge Tools: scene props skipped:", exc)
    try:
        _start_autosave_timer()
    except Exception as exc:
        print("Forge Tools: autosave start skipped:", exc)
    try:
        if not bpy.app.timers.is_registered(_deferred_perf):
            bpy.app.timers.register(_deferred_perf, first_interval=2.0,
                                    persistent=True)
    except Exception as exc:
        print("Forge Tools: deferred perf timer skipped:", exc)
    print("Forge 3D Tools v6: Arabic search + touch tools + perf loaded "
          "(%d tools in catalog)" % len(TOOL_CATALOG))


def unregister():
    _stop_autosave_timer()
    try:
        if bpy.app.timers.is_registered(_deferred_perf):
            bpy.app.timers.unregister(_deferred_perf)
    except Exception:
        pass
    _unregister_scene_props()
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
