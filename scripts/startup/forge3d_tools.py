# Forge 3D v20 — touch modeling/sculpt/paint, presets, Arabic search
# SPDX-License-Identifier: GPL-3.0-or-later
"""أدوات لمس مبسطة وبحث عربي وأداء — ملف مستقل جاهز للدمج.

Standalone add-on script for Forge 3D (phone build):
  * Arabic tool search (dialog + live panel field, Egyptian synonyms)
  * Simplified phone modeling, sculpting and vertex painting with
    huge touch buttons
  * One-tap material, lighting, camera and animation presets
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
import math
import os
import re
import time
import unicodedata

import bpy
from bpy.props import (EnumProperty, FloatProperty, IntProperty,
                       StringProperty)
from bpy.types import Operator, Panel

bl_info = {
    "name": "Forge 3D — أدوات اللمس والبحث العربي v20",
    "author": "Forge 3D",
    "version": (20, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "v20: بحث عربي 684 أداة، 126 مشهدًا، خامات وإضاءة "
                   "وكاميرات وحركات ونمذجة ونحت ورسم وتصدير ورندر "
                   "ودروس عربية بأزرار لمس ضخمة.",
}

GOLD = (0.79, 0.66, 0.42)
_state = {"autosave": True, "interval": 120, "perf": "BALANCED",
          "brush_size": 90, "brush_strength": 0.5, "last_save": "",
          "paint_color": "RED"}


# --- Arabic shaping: the phone UI font has no bidi/shaping, so pre-shape ---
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
    """Shape+reverse Arabic runs for the non-bidi phone UI font."""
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
        try:  # unknown icon in this build: keep the labelled button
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


# ------------------------------------------- v18 one-tap preset catalogs
# Single source of truth: each dict below feeds its operator EnumProperty,
# its panel buttons and the Arabic search catalog, so kind values can
# never drift between the selection list, the buttons and the handler.
# kind -> (Arabic label, color, metallic, roughness, emission,
#          emission_strength, alpha)
MATERIAL_PRESETS = {
    "ROSE_GOLD": ("ذهبي وردي", (0.92, 0.62, 0.52), 0.95, 0.28, None, 0, 1),
    "SILVER": ("فضي", (0.86, 0.88, 0.91), 1.0, 0.22, None, 0, 1),
    "COPPER": ("نحاسي", (0.82, 0.48, 0.32), 0.95, 0.32, None, 0, 1),
    "BRONZE": ("برونزي", (0.62, 0.44, 0.26), 0.9, 0.42, None, 0, 1),
    "CHROME": ("كروم لامع", (0.92, 0.93, 0.95), 1.0, 0.07, None, 0, 1),
    "MATTE_BLACK": ("أسود مطفي", (0.07, 0.07, 0.08), 0.1, 0.85, None, 0, 1),
    "PEARL_WHITE": ("أبيض لؤلؤي", (0.95, 0.93, 0.90), 0.25, 0.32, None, 0, 1),
    "MARBLE": ("رخام أبيض", (0.93, 0.92, 0.90), 0.0, 0.28, None, 0, 1),
    "STONE_GREY": ("حجر رمادي", (0.52, 0.52, 0.54), 0.0, 0.95, None, 0, 1),
    "LIGHT_WOOD": ("خشب فاتح", (0.72, 0.54, 0.36), 0.0, 0.72, None, 0, 1),
    "DARK_WOOD": ("خشب داكن", (0.34, 0.23, 0.14), 0.0, 0.68, None, 0, 1),
    "LEATHER_BROWN": ("جلد بني", (0.45, 0.29, 0.18), 0.0, 0.62, None, 0, 1),
    "FABRIC_SAGE": ("قماش أخضر هادئ", (0.45, 0.58, 0.47), 0.0, 0.98,
                    None, 0, 1),
    "PLASTIC_RED": ("بلاستيك أحمر", (0.84, 0.26, 0.28), 0.0, 0.42, None, 0, 1),
    "PLASTIC_BLUE": ("بلاستيك أزرق", (0.24, 0.48, 0.88), 0.0, 0.42,
                     None, 0, 1),
    "PLASTIC_GREEN": ("بلاستيك أخضر", (0.30, 0.72, 0.42), 0.0, 0.42,
                      None, 0, 1),
    "PLASTIC_YELLOW": ("بلاستيك أصفر", (0.97, 0.78, 0.30), 0.0, 0.45,
                       None, 0, 1),
    "RUBBER": ("مطاط", (0.10, 0.10, 0.11), 0.0, 0.98, None, 0, 1),
    "CARBON": ("كربون", (0.13, 0.13, 0.15), 0.55, 0.38, None, 0, 1),
    "CERAMIC": ("سيراميك", (0.96, 0.95, 0.93), 0.0, 0.18, None, 0, 1),
    "GLASS_CLEAR": ("زجاج شفاف", (0.78, 0.90, 0.96), 0.0, 0.06, None, 0, 0.32),
    "GLASS_BLUE": ("زجاج أزرق", (0.35, 0.65, 0.95), 0.0, 0.08, None, 0, 0.45),
    "GLASS_AMBER": ("زجاج كهرماني", (0.90, 0.62, 0.28), 0.0, 0.08,
                    None, 0, 0.5),
    "NEON_CYAN": ("نيون سماوي", (0.15, 0.85, 1.0), 0.0, 0.4,
                  (0.10, 0.80, 1.0), 3.0, 1),
    "NEON_PINK": ("نيون وردي", (1.0, 0.32, 0.75), 0.0, 0.4,
                  (1.0, 0.24, 0.70), 3.0, 1),
    "NEON_GOLD": ("نيون ذهبي", GOLD, 0.4, 0.4, GOLD, 2.4, 1),
    "GLOW_WARM": ("توهج دافئ", (1.0, 0.88, 0.66), 0.0, 0.6,
                  (1.0, 0.84, 0.55), 1.8, 1),
    "GLOW_GREEN": ("توهج أخضر", (0.40, 0.95, 0.55), 0.0, 0.6,
                   (0.32, 0.92, 0.48), 2.2, 1),
    # v18 materials
    "TITANIUM": ("تيتانيوم", (0.62, 0.64, 0.68), 1.0, 0.34, None, 0, 1),
    "EMERALD": ("زمرد", (0.10, 0.62, 0.38), 0.15, 0.16, None, 0, 1),
    "RUBY": ("ياقوت أحمر", (0.72, 0.08, 0.18), 0.15, 0.14, None, 0, 1),
    "SAPPHIRE": ("ياقوت أزرق", (0.12, 0.28, 0.78), 0.15, 0.14, None, 0, 1),
    "OBSIDIAN": ("سبج أسود لامع", (0.05, 0.05, 0.07), 0.35, 0.12,
                 None, 0, 1),
    "SANDSTONE": ("حجر رملي", (0.82, 0.70, 0.52), 0.0, 0.92, None, 0, 1),
    "DENIM": ("قماش جينز", (0.22, 0.34, 0.58), 0.0, 0.96, None, 0, 1),
    "GLOW_PURPLE": ("توهج بنفسجي", (0.72, 0.42, 1.0), 0.0, 0.5,
                    (0.62, 0.32, 1.0), 2.4, 1),
    # v18 materials
    "CHAMPAGNE_GOLD": ("ذهبي شمبين", GOLD, 0.95, 0.24, None, 0, 1),
    "BRASS": ("نحاس أصفر", (0.78, 0.60, 0.28), 0.95, 0.34, None, 0, 1),
    "IVORY": ("عاجي", (0.96, 0.92, 0.84), 0.05, 0.42, None, 0, 1),
    "VELVET_RED": ("مخمل أحمر", (0.52, 0.12, 0.20), 0.0, 0.98, None, 0, 1),
    "SATIN_BLUE": ("ساتان أزرق", (0.20, 0.34, 0.72), 0.15, 0.38, None, 0, 1),
    "CONCRETE": ("خرسانة", (0.58, 0.58, 0.56), 0.0, 0.96, None, 0, 1),
    "BRICK": ("طوب أحمر", (0.62, 0.30, 0.22), 0.0, 0.92, None, 0, 1),
    "BAMBOO": ("خيزران", (0.82, 0.70, 0.42), 0.0, 0.68, None, 0, 1),
    "PORCELAIN_BLUE": ("بورسلين أزرق", (0.82, 0.88, 0.97), 0.0, 0.14,
                       None, 0, 1),
    "GLASS_GREEN": ("زجاج أخضر", (0.35, 0.85, 0.55), 0.0, 0.08, None, 0, 0.45),
    "NEON_ORANGE": ("نيون برتقالي", (1.0, 0.55, 0.15), 0.0, 0.4,
                    (1.0, 0.48, 0.10), 3.0, 1),
    # v19 materials
    "PLATINUM": ("بلاتين", (0.88, 0.89, 0.92), 1.0, 0.18, None, 0, 1),
    "BLACK_GOLD": ("ذهبي أسود", (0.28, 0.22, 0.14), 0.95, 0.30, None, 0, 1),
    "AMETHYST": ("جمشت بنفسجي", (0.52, 0.34, 0.82), 0.15, 0.15, None, 0, 1),
    "TURQUOISE_STONE": ("فيروز حجري", (0.24, 0.78, 0.72), 0.05, 0.35,
                        None, 0, 1),
    "CORAL_STONE": ("مرجان", (0.96, 0.52, 0.44), 0.0, 0.55, None, 0, 1),
    "OAK": ("بلوط", (0.62, 0.46, 0.30), 0.0, 0.70, None, 0, 1),
    "WALNUT": ("جوز داكن", (0.36, 0.24, 0.16), 0.0, 0.62, None, 0, 1),
    "LINEN": ("كتان", (0.90, 0.85, 0.74), 0.0, 0.98, None, 0, 1),
    "SILK_PINK": ("حرير وردي", (0.96, 0.72, 0.78), 0.10, 0.34, None, 0, 1),
    "DENIM_BLACK": ("جينز أسود", (0.12, 0.13, 0.17), 0.0, 0.96, None, 0, 1),
    "GLASS_RED": ("زجاج أحمر", (0.88, 0.30, 0.34), 0.0, 0.08, None, 0, 0.48),
    "GLASS_PURPLE": ("زجاج بنفسجي", (0.62, 0.44, 0.94), 0.0, 0.08,
                     None, 0, 0.48),
    "NEON_BLUE": ("نيون أزرق", (0.25, 0.55, 1.0), 0.0, 0.4,
                  (0.18, 0.48, 1.0), 3.0, 1),
    "NEON_RED": ("نيون أحمر", (1.0, 0.28, 0.30), 0.0, 0.4,
                 (1.0, 0.20, 0.24), 3.0, 1),
    "GLOW_ICE": ("توهج جليدي", (0.75, 0.92, 1.0), 0.0, 0.35,
                 (0.60, 0.88, 1.0), 1.9, 1),
    "LAVA": ("حمم بركانية", (0.96, 0.42, 0.16), 0.0, 0.75,
             (1.0, 0.38, 0.10), 2.6, 1),
    "HOLOGRAM": ("هولوغرام شفاف", (0.35, 0.85, 1.0), 0.1, 0.2,
                 (0.25, 0.75, 1.0), 1.6, 0.45),
}

# v20 materials (+28)
MATERIAL_PRESETS.update({
    "LAPIS": ("لازورد", (0.12, 0.26, 0.72), 0.15, 0.28, None, 0, 1),
    "JADE": ("يشم أخضر", (0.24, 0.68, 0.48), 0.10, 0.30, None, 0, 1),
    "OPAL": ("أوبال", (0.92, 0.90, 0.94), 0.30, 0.22, None, 0, 1),
    "TOPAZ": ("توباز", (0.96, 0.72, 0.30), 0.15, 0.16, None, 0, 1),
    "GARNET": ("عقيق أحمر", (0.58, 0.10, 0.20), 0.15, 0.18, None, 0, 1),
    "QUARTZ_ROSE": ("كوارتز وردي", (0.94, 0.74, 0.78), 0.10, 0.30, None, 0, 1),
    "BASALT": ("بازلت", (0.24, 0.24, 0.27), 0.05, 0.92, None, 0, 1),
    "GRANITE": ("جرانيت", (0.62, 0.60, 0.58), 0.05, 0.55, None, 0, 1),
    "TERRAZZO": ("تيرازو", (0.88, 0.84, 0.78), 0.0, 0.42, None, 0, 1),
    "CORK": ("فلين", (0.80, 0.64, 0.44), 0.0, 0.96, None, 0, 1),
    "RATTAN": ("راتان", (0.84, 0.70, 0.48), 0.0, 0.82, None, 0, 1),
    "SUEDE": ("شمواه", (0.62, 0.48, 0.38), 0.0, 0.99, None, 0, 1),
    "CANVAS_BEIGE": ("قماش كانفس", (0.90, 0.84, 0.72), 0.0, 0.97, None, 0, 1),
    "PLASTIC_PINK": ("بلاستيك وردي", (0.94, 0.55, 0.72), 0.0, 0.42, None, 0, 1),
    "PLASTIC_PURPLE": ("بلاستيك بنفسجي", (0.58, 0.40, 0.88), 0.0, 0.42, None, 0, 1),
    "PLASTIC_TEAL": ("بلاستيك فيروزي", (0.18, 0.68, 0.68), 0.0, 0.42, None, 0, 1),
    "METAL_BLUE": ("معدن أزرق", (0.24, 0.48, 0.88), 0.95, 0.30, None, 0, 1),
    "METAL_GREEN": ("معدن أخضر", (0.28, 0.68, 0.46), 0.95, 0.30, None, 0, 1),
    "METAL_RED": ("معدن أحمر", (0.82, 0.28, 0.30), 0.95, 0.30, None, 0, 1),
    "GLASS_SMOKE": ("زجاج دخاني", (0.42, 0.46, 0.52), 0.0, 0.08, None, 0, 0.45),
    "GLASS_GOLD": ("زجاج ذهبي", (0.94, 0.78, 0.42), 0.2, 0.08, None, 0, 0.5),
    "NEON_GREEN": ("نيون أخضر", (0.35, 1.0, 0.50), 0.0, 0.4,
                   (0.25, 0.95, 0.42), 3.0, 1),
    "NEON_YELLOW": ("نيون أصفر", (1.0, 0.88, 0.30), 0.0, 0.4,
                    (0.98, 0.82, 0.20), 2.8, 1),
    "GLOW_BLUE": ("توهج أزرق", (0.40, 0.68, 1.0), 0.0, 0.55,
                  (0.30, 0.60, 1.0), 2.2, 1),
    "GLOW_ORANGE": ("توهج برتقالي", (1.0, 0.62, 0.30), 0.0, 0.55,
                    (1.0, 0.54, 0.20), 2.2, 1),
    "ICE_CRYSTAL": ("كريستال جليدي", (0.78, 0.92, 0.98), 0.1, 0.12, None, 0, 0.72),
    "SAND_GOLD": ("رمل ذهبي", (0.90, 0.74, 0.46), 0.35, 0.78, None, 0, 1),
    "CHOCOLATE_MAT": ("خامة شوكولاتة", (0.38, 0.24, 0.16), 0.0, 0.58, None, 0, 1),
})

# kind -> (Arabic label, world (color, strength),
#          lights ((type, pos, target, energy, color, size), ...))
LIGHTING_PRESETS = {
    "STUDIO_SOFT": ("ناعمة احترافية", ((0.55, 0.62, 0.78), 0.55), (
        ("AREA", (4, -4, 6), (0, 0, 1), 750, (1, 0.97, 0.92), 5),
        ("AREA", (-4.5, -3, 4), (0, 0, 1), 320, (0.88, 0.93, 1.0), 4),
        ("AREA", (0, 5, 5), (0, 0, 1), 520, (1, 0.92, 0.78), 3.5))),
    "PRODUCT_CLEAN": ("منتج نظيفة", ((0.72, 0.76, 0.84), 0.65), (
        ("AREA", (3.5, -4.5, 5.5), (0, 0, 1), 850, (1, 0.98, 0.95), 4.5),
        ("AREA", (-4, -2.5, 3.5), (0, 0, 1), 380, (0.92, 0.95, 1.0), 4),
        ("AREA", (0, 4.5, 6), (0, 0, 1), 620, (1, 0.95, 0.85), 3))),
    "GOLDEN_HOUR": ("ساعة ذهبية", ((0.85, 0.62, 0.42), 0.7), (
        ("SUN", (8, -3, 4.5), (0, 0, 1), 3.8, (1, 0.72, 0.45), 3),
        ("AREA", (-4, -4, 3.5), (0, 0, 1), 260, (1, 0.85, 0.70), 4))),
    "SUNSET": ("غروب", ((0.72, 0.45, 0.38), 0.65), (
        ("SUN", (7, -2, 2.6), (0, 0, 1), 3.6, (1, 0.55, 0.32), 3),
        ("AREA", (-4.5, -3.5, 4), (0, 0, 1), 220, (0.85, 0.70, 0.85), 4))),
    "DAYLIGHT": ("نهار طبيعي", ((0.50, 0.68, 0.94), 0.9), (
        ("SUN", (7, -5, 11), (0, 0, 1), 3.7, (1, 0.97, 0.90), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 300, (0.88, 0.93, 1.0), 5))),
    "NATURE_SUNNY": ("طبيعة مشمسة", ((0.48, 0.70, 0.96), 0.95), (
        ("SUN", (9, -6, 13), (0, 0, 1), 4.0, (1, 0.97, 0.88), 3),
        ("AREA", (-6, -5, 6), (0, 0, 1), 340, (0.85, 0.95, 0.90), 6))),
    "WARM_HOME": ("دافئة منزلية", ((0.62, 0.54, 0.46), 0.55), (
        ("AREA", (3.5, -3.5, 5), (0, 0, 1), 680, (1, 0.88, 0.72), 4),
        ("POINT", (-3, 1.5, 2.6), (0, 0, 1), 260, (1, 0.80, 0.58), 1))),
    "COOL_TECH": ("تقنية باردة", ((0.16, 0.28, 0.48), 0.7), (
        ("AREA", (4, -4, 5.5), (0, 0, 1), 700, (0.72, 0.88, 1.0), 4),
        ("AREA", (-4.5, 2.5, 4), (0, 0, 1), 480, (0.30, 0.75, 1.0), 3))),
    "NIGHT_NEON": ("ليل نيون", ((0.04, 0.05, 0.12), 0.8), (
        ("AREA", (4.5, -3.5, 4.5), (0, 0, 1), 620, (0.20, 0.85, 1.0), 3.5),
        ("AREA", (-4.5, -2.5, 3.5), (0, 0, 1), 560, (1.0, 0.30, 0.75), 3.5),
        ("AREA", (0, 5, 5), (0, 0, 1), 420, (0.55, 0.45, 1.0), 3))),
    "DRAMATIC": ("درامية", ((0.05, 0.05, 0.07), 0.6), (
        ("SPOT", (4.5, -4.5, 7), (0, 0, 1), 1400, (1, 0.94, 0.85), 2),
        ("AREA", (-5, 3.5, 4.5), (0, 0, 1), 460, (1, 0.88, 0.70), 3))),
    "MOONLIGHT": ("ضوء قمر", ((0.10, 0.16, 0.32), 0.8), (
        ("SUN", (-6, -3, 10), (0, 0, 1), 2.4, (0.72, 0.84, 1.0), 3),
        ("POINT", (3, -3, 2.2), (0, 0, 1), 180, (1, 0.82, 0.60), 1))),
    "BACKLIT": ("خلفية متوهجة", ((0.08, 0.08, 0.11), 0.65), (
        ("AREA", (0, 5.5, 4.5), (0, 0, 1), 1100, (1, 0.88, 0.66), 4),
        ("AREA", (3.5, -4.5, 4), (0, 0, 1), 330, (0.90, 0.94, 1.0), 4))),
    # v18 lighting
    "DAWN": ("فجر وردي", ((0.82, 0.62, 0.62), 0.65), (
        ("SUN", (8, -2, 3.2), (0, 0, 1), 3.4, (1, 0.72, 0.62), 3),
        ("AREA", (-4, -4, 4), (0, 0, 1), 240, (0.85, 0.80, 0.95), 4))),
    "MIDDAY": ("ظهر صيفي", ((0.52, 0.70, 0.96), 0.95), (
        ("SUN", (3, -3, 13), (0, 0, 1), 4.2, (1, 0.98, 0.94), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 280, (0.88, 0.94, 1.0), 5))),
    "MUSEUM": ("متحف دافئ", ((0.16, 0.14, 0.12), 0.6), (
        ("SPOT", (2.5, -3.5, 7), (0, 0, 1), 1500, (1, 0.92, 0.80), 2),
        ("SPOT", (-3.5, 2.5, 6.5), (0, 0, 1), 900, (1, 0.88, 0.72), 2),
        ("AREA", (0, -5, 3), (0, 0, 1), 220, (0.95, 0.92, 0.88), 4))),
    "CINEMA": ("سينما ليلية", ((0.05, 0.07, 0.14), 0.7), (
        ("AREA", (4.5, -3, 4.5), (0, 0, 1), 640, (0.45, 0.75, 1.0), 3.5),
        ("AREA", (-4.5, 3, 5), (0, 0, 1), 780, (1.0, 0.62, 0.38), 3),
        ("POINT", (0, -4, 2.2), (0, 0, 1), 160, (0.90, 0.95, 1.0), 1))),
    "LUXURY_PRODUCT": ("منتج فاخر ذهبي", ((0.06, 0.06, 0.08), 0.65), (
        ("AREA", (3.5, -4.5, 5.5), (0, 0, 1), 900, (1, 0.97, 0.92), 4),
        ("AREA", (-4.5, 1.5, 4), (0, 0, 1), 620, (1, 0.84, 0.55), 3),
        ("AREA", (0, 5, 6), (0, 0, 1), 850, (1, 0.88, 0.62), 3))),
    "UNDERWATER": ("تحت الماء", ((0.08, 0.38, 0.55), 0.85), (
        ("SUN", (4, -3, 12), (0, 0, 1), 3.2, (0.55, 0.90, 1.0), 3),
        ("AREA", (-4, -4, 4), (0, 0, 1), 420, (0.30, 0.85, 0.95), 5),
        ("POINT", (3, 2, 2.5), (0, 0, 1), 200, (0.40, 0.95, 0.90), 1))),
    # v18 lighting
    "FOREST": ("غابة خضراء", ((0.30, 0.48, 0.34), 0.75), (
        ("SUN", (6, -4, 12), (0, 0, 1), 3.4, (0.85, 1.0, 0.82), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 300, (0.65, 0.90, 0.70), 5))),
    "DESERT_NOON": ("صحراء ظهرًا", ((0.72, 0.66, 0.50), 0.9), (
        ("SUN", (4, -3, 13), (0, 0, 1), 4.3, (1, 0.94, 0.80), 3),
        ("AREA", (-5, -4, 4), (0, 0, 1), 260, (1, 0.88, 0.70), 5))),
    "CITY_NIGHT": ("مدينة ليلية", ((0.05, 0.07, 0.16), 0.8), (
        ("AREA", (4.5, -3.5, 5), (0, 0, 1), 560, (0.55, 0.75, 1.0), 3.5),
        ("POINT", (-3.5, -2.5, 2.4), (0, 0, 1), 320, (1, 0.78, 0.45), 1),
        ("AREA", (0, 5, 5), (0, 0, 1), 420, (0.45, 0.60, 1.0), 3))),
    "STAGE_CONCERT": ("مسرح وحفل", ((0.06, 0.04, 0.12), 0.7), (
        ("SPOT", (4, -4.5, 7.5), (0, 0, 1), 1600, (0.65, 0.45, 1.0), 2),
        ("SPOT", (-4, -4.5, 7.5), (0, 0, 1), 1400, (0.25, 0.80, 1.0), 2),
        ("AREA", (0, -5, 3), (0, 0, 1), 300, (1, 0.92, 0.85), 4))),
    "AQUARIUM_GLOW": ("توهج حوض سمك", ((0.05, 0.28, 0.45), 0.85), (
        ("AREA", (0, -2, 7), (0, 0, 1), 760, (0.55, 0.90, 1.0), 5),
        ("POINT", (3.5, -3, 2.2), (0, 0, 1), 220, (0.35, 0.85, 0.95), 1))),
    "FIREPLACE": ("مدفأة دافئة", ((0.18, 0.12, 0.08), 0.6), (
        ("POINT", (2.8, -2.8, 1.4), (0, 0, 1), 520, (1, 0.58, 0.28), 1),
        ("AREA", (-4, -3.5, 4.5), (0, 0, 1), 300, (1, 0.85, 0.68), 4))),
    "SNOW_DAY": ("يوم ثلجي", ((0.78, 0.84, 0.95), 0.95), (
        ("SUN", (6, -4, 11), (0, 0, 1), 3.5, (0.95, 0.98, 1.0), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 380, (0.88, 0.94, 1.0), 6))),
    # v19 lighting
    "EGYPT_SUN": ("شمس مصرية", ((0.56, 0.68, 0.92), 0.92), (
        ("SUN", (8, -5, 12), (0, 0, 1), 4.1, (1, 0.94, 0.80), 3),
        ("AREA", (-5, -4, 4.5), (0, 0, 1), 280, (1, 0.90, 0.74), 5))),
    "NILE_DUSK": ("غسق النيل", ((0.30, 0.42, 0.66), 0.75), (
        ("SUN", (7, -2, 3.4), (0, 0, 1), 3.2, (1, 0.66, 0.42), 3),
        ("AREA", (-4.5, -3.5, 4), (0, 0, 1), 260, (0.55, 0.72, 0.95), 4))),
    "BAKERY_WARM": ("مخبز دافئ", ((0.62, 0.54, 0.44), 0.6), (
        ("AREA", (3.5, -3.5, 5), (0, 0, 1), 700, (1, 0.88, 0.70), 4),
        ("POINT", (-3, -2, 2.6), (0, 0, 1), 280, (1, 0.80, 0.56), 1))),
    "WORKSHOP_DAY": ("ورشة نهارية", ((0.58, 0.66, 0.80), 0.7), (
        ("AREA", (4, -4, 6), (0, 0, 1), 760, (1, 0.97, 0.92), 4.5),
        ("AREA", (-4.5, 2, 4.5), (0, 0, 1), 360, (0.88, 0.93, 1.0), 4))),
    "AURORA": ("شفق قطبي", ((0.05, 0.14, 0.22), 0.85), (
        ("AREA", (4, -3, 6.5), (0, 0, 1), 640, (0.35, 0.95, 0.62), 5),
        ("AREA", (-4.5, 2.5, 5.5), (0, 0, 1), 520, (0.45, 0.65, 1.0), 4),
        ("POINT", (0, -4, 2.2), (0, 0, 1), 170, (0.85, 0.92, 1.0), 1))),
    "SPACE_BLUE": ("فضاء أزرق", ((0.03, 0.05, 0.12), 0.8), (
        ("AREA", (4.5, -3.5, 5.5), (0, 0, 1), 700, (0.55, 0.78, 1.0), 4),
        ("AREA", (-4.5, 3, 4.5), (0, 0, 1), 520, (0.35, 0.55, 1.0), 3.5))),
    "GARDEN_SHADE": ("ظل حديقة", ((0.42, 0.60, 0.46), 0.8), (
        ("SUN", (6, -4, 11), (0, 0, 1), 3.3, (0.92, 1.0, 0.86), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 340, (0.70, 0.92, 0.74), 5))),
    "STREET_FOOD": ("عربة طعام ليلية", ((0.08, 0.09, 0.16), 0.75), (
        ("AREA", (3.5, -4.5, 5), (0, 0, 1), 720, (1, 0.86, 0.62), 4),
        ("POINT", (-3.5, -3, 2.6), (0, 0, 1), 320, (1, 0.72, 0.42), 1),
        ("AREA", (0, 5, 5), (0, 0, 1), 400, (0.45, 0.65, 1.0), 3))),
    "DRAGON_FIRE": ("نار تنين", ((0.12, 0.07, 0.06), 0.65), (
        ("POINT", (4.5, -3, 2.4), (0, 0, 1), 620, (1, 0.52, 0.22), 1),
        ("AREA", (-4.5, 2.5, 5), (0, 0, 1), 460, (0.45, 0.75, 0.60), 3.5))),
    "ICE_DAY": ("نهار جليدي", ((0.72, 0.82, 0.96), 0.95), (
        ("SUN", (6, -4, 11), (0, 0, 1), 3.6, (0.95, 0.98, 1.0), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 420, (0.82, 0.92, 1.0), 6))),
    "ROSE_GOLD_STUDIO": ("استوديو ذهبي وردي", ((0.14, 0.10, 0.11), 0.65), (
        ("AREA", (3.5, -4.5, 5.5), (0, 0, 1), 880, (1, 0.90, 0.82), 4),
        ("AREA", (-4.5, 1.5, 4), (0, 0, 1), 600, (1, 0.72, 0.60), 3),
        ("AREA", (0, 5, 6), (0, 0, 1), 800, (1, 0.84, 0.68), 3))),
}

# v20 lighting (+18)
LIGHTING_PRESETS.update({
    "NILE_DAWN": ("فجر النيل", ((0.72, 0.62, 0.66), 0.7), (
        ("SUN", (8, -2, 3.6), (0, 0, 1), 3.5, (1, 0.74, 0.58), 3),
        ("AREA", (-4.5, -3.5, 4), (0, 0, 1), 270, (0.62, 0.76, 0.96), 4))),
    "CAIRO_NOON": ("ظهر القاهرة", ((0.54, 0.70, 0.94), 0.95), (
        ("SUN", (4, -3, 13), (0, 0, 1), 4.3, (1, 0.96, 0.86), 3),
        ("AREA", (-5, -4, 4.5), (0, 0, 1), 290, (1, 0.90, 0.76), 5))),
    "ALEX_SEA": ("بحر إسكندرية", ((0.48, 0.70, 0.94), 0.92), (
        ("SUN", (7, -5, 11), (0, 0, 1), 3.8, (1, 0.96, 0.88), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 340, (0.70, 0.88, 1.0), 5))),
    "DESERT_DUSK": ("غسق الصحراء", ((0.66, 0.46, 0.40), 0.7), (
        ("SUN", (7, -2, 2.8), (0, 0, 1), 3.4, (1, 0.60, 0.36), 3),
        ("AREA", (-4.5, -3.5, 4), (0, 0, 1), 230, (0.82, 0.70, 0.88), 4))),
    "OASIS_SHADE": ("ظل واحة", ((0.44, 0.62, 0.52), 0.8), (
        ("SUN", (6, -4, 11), (0, 0, 1), 3.3, (0.94, 1.0, 0.88), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 350, (0.68, 0.92, 0.76), 5))),
    "MARKET_LANTERNS": ("فوانيس السوق", ((0.20, 0.14, 0.10), 0.65), (
        ("POINT", (3.2, -3, 2.8), (0, 0, 1), 520, (1, 0.74, 0.42), 1),
        ("POINT", (-3.2, -2.5, 2.6), (0, 0, 1), 420, (1, 0.68, 0.36), 1),
        ("AREA", (0, 4.5, 5), (0, 0, 1), 300, (0.55, 0.68, 0.95), 4))),
    "MOSQUE_GOLD": ("ذهبي مسجد", ((0.24, 0.20, 0.14), 0.65), (
        ("AREA", (3.8, -4, 5.5), (0, 0, 1), 820, (1, 0.88, 0.64), 4),
        ("AREA", (-4.2, 2, 4.5), (0, 0, 1), 480, (1, 0.80, 0.52), 3.5))),
    "TEMPLE_TORCH": ("مشاعل معبد", ((0.18, 0.12, 0.08), 0.62), (
        ("POINT", (3.6, -3, 2.4), (0, 0, 1), 600, (1, 0.62, 0.30), 1),
        ("POINT", (-3.6, -2.5, 2.4), (0, 0, 1), 500, (1, 0.58, 0.28), 1),
        ("AREA", (0, -5, 4), (0, 0, 1), 260, (0.95, 0.86, 0.72), 4))),
    "REEF_GLOW": ("توهج شعاب", ((0.06, 0.34, 0.52), 0.88), (
        ("AREA", (0, -2, 7), (0, 0, 1), 800, (0.55, 0.90, 1.0), 5),
        ("POINT", (3.5, -3, 2.4), (0, 0, 1), 260, (1, 0.62, 0.72), 1),
        ("POINT", (-3.5, -2.5, 2.2), (0, 0, 1), 220, (0.45, 0.95, 0.80), 1))),
    "CANYON_SUN": ("شمس الوادي", ((0.72, 0.58, 0.44), 0.88), (
        ("SUN", (5, -4, 12), (0, 0, 1), 4.2, (1, 0.88, 0.68), 3),
        ("AREA", (-5, -4, 4), (0, 0, 1), 300, (1, 0.78, 0.58), 5))),
    "BAMBOO_MIST": ("ضباب خيزران", ((0.58, 0.72, 0.64), 0.82), (
        ("SUN", (6, -4, 11), (0, 0, 1), 3.2, (0.92, 1.0, 0.88), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 380, (0.72, 0.92, 0.78), 6))),
    "SUNFLOWER_SUN": ("شمس عباد الشمس", ((0.62, 0.72, 0.88), 0.92), (
        ("SUN", (7, -4, 12), (0, 0, 1), 4.0, (1, 0.90, 0.66), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 320, (1, 0.92, 0.74), 5))),
    "ICE_CAVE_GLOW": ("توهج كهف جليدي", ((0.10, 0.24, 0.44), 0.88), (
        ("AREA", (0, -3, 6.5), (0, 0, 1), 720, (0.62, 0.88, 1.0), 5),
        ("POINT", (3.4, -2.5, 2.4), (0, 0, 1), 280, (0.55, 0.85, 1.0), 1),
        ("POINT", (-3.4, -2, 2.2), (0, 0, 1), 240, (0.72, 0.62, 1.0), 1))),
    "KART_DAY": ("نهار سباق", ((0.52, 0.70, 0.95), 0.94), (
        ("SUN", (8, -6, 13), (0, 0, 1), 4.1, (1, 0.97, 0.90), 3),
        ("AREA", (-5, -4, 5), (0, 0, 1), 320, (0.88, 0.94, 1.0), 5))),
    "GAME_ARCADE": ("أركيد ألعاب", ((0.07, 0.06, 0.16), 0.8), (
        ("AREA", (4.5, -3.5, 5), (0, 0, 1), 640, (0.30, 0.85, 1.0), 3.5),
        ("AREA", (-4.5, -2.5, 4), (0, 0, 1), 580, (1.0, 0.42, 0.82), 3.5),
        ("POINT", (0, -4.5, 2.4), (0, 0, 1), 220, (0.65, 0.95, 0.55), 1))),
    "MUSIC_STAGE": ("مسرح موسيقى", ((0.08, 0.06, 0.16), 0.72), (
        ("SPOT", (4, -4.5, 7.5), (0, 0, 1), 1500, (0.72, 0.48, 1.0), 2),
        ("SPOT", (-4, -4.5, 7.5), (0, 0, 1), 1350, (0.35, 0.80, 1.0), 2),
        ("AREA", (0, -5, 3), (0, 0, 1), 320, (1, 0.92, 0.84), 4))),
    "ART_GALLERY": ("معرض فن", ((0.72, 0.72, 0.74), 0.62), (
        ("AREA", (0, -2, 7), (0, 0, 1), 850, (1, 0.98, 0.94), 5),
        ("SPOT", (3, -4, 6.5), (0, 0, 1), 900, (1, 0.94, 0.84), 2),
        ("AREA", (-4.5, -3, 4), (0, 0, 1), 320, (0.94, 0.96, 1.0), 4))),
    "GYM_BRIGHT": ("صالة مشرقة", ((0.66, 0.72, 0.84), 0.7), (
        ("AREA", (0, -2, 7), (0, 0, 1), 900, (0.97, 0.99, 1.0), 5.5),
        ("AREA", (-4.5, -3, 4.5), (0, 0, 1), 420, (0.90, 0.95, 1.0), 4.5))),
})

# kind -> (Arabic label, direction from target, distance factor, lens, ortho)
CAMERA_PRESETS = {
    "FRONT": ("أمامية", (0, -1, 0.18), 3.4, 42, False),
    "THREE_QUARTER": ("ثلاثية الأرباع", (0.72, -0.85, 0.42), 3.4, 42, False),
    "SIDE": ("جانبية", (1, -0.12, 0.22), 3.4, 45, False),
    "TOP": ("علوية", (0.25, -0.35, 1), 3.6, 40, False),
    "LOW": ("زاوية منخفضة", (0.55, -1, -0.08), 3.2, 38, False),
    "CLOSEUP": ("قريبة", (0.45, -1, 0.30), 1.9, 58, False),
    "WIDE": ("واسعة", (0.65, -1, 0.55), 5.2, 30, False),
    "ISOMETRIC": ("أيزومترية", (1, -1, 0.82), 4.2, 50, True),
    "PRODUCT": ("منتج احترافية", (0.38, -1, 0.34), 2.9, 55, False),
    "CINEMATIC": ("سينمائية", (0.9, -1, 0.16), 3.8, 35, False),
    "PORTRAIT": ("بورتريه", (0.22, -1, 0.24), 2.4, 70, False),
    "BACK": ("خلفية", (-0.55, 1, 0.4), 3.4, 42, False),
    # v18 cameras
    "BIRD_EYE": ("عين الطائر", (0.35, -0.45, 1), 4.6, 38, False),
    "GROUND": ("زاوية أرضية", (0.65, -1, -0.28), 3.6, 36, False),
    "MACRO": ("ماكرو قريبة جدًا", (0.35, -1, 0.22), 1.45, 85, False),
    "PANORAMA": ("بانوراما واسعة", (0.55, -1, 0.38), 7.0, 24, False),
    # v18 cameras
    "HERO_LOW": ("بطولية منخفضة", (0.35, -1, -0.22), 3.0, 34, False),
    "TABLETOP": ("طاولة منتج", (0.55, -0.85, 0.75), 2.8, 50, False),
    "CORNER": ("ركن الغرفة", (1, -1, 0.55), 5.4, 32, False),
    "DIAGONAL_TOP": ("قطرية علوية", (0.9, -0.9, 0.9), 4.4, 42, False),
    "EYE_LEVEL": ("مستوى العين", (0.12, -1, 0.02), 3.2, 46, False),
    "TELEPHOTO": ("عدسة بعيدة", (0.30, -1, 0.25), 6.5, 95, False),
    "SHOULDER": ("فوق الكتف", (0.85, -0.55, 0.35), 2.6, 52, False),
    # v19 cameras
    "FRONT_LOW": ("أمامية منخفضة", (0.05, -1, -0.30), 3.3, 36, False),
    "BACK_THREE_QUARTER": ("خلفية ثلاثية", (-0.80, 0.85, 0.45), 3.6, 42,
                           False),
    "TOP_FRONT": ("علوية أمامية", (0.15, -0.75, 0.85), 3.8, 40, False),
    "SIDE_LOW": ("جانبية منخفضة", (1, -0.25, -0.18), 3.4, 38, False),
    "PRODUCT_TOP": ("منتج من أعلى", (0.45, -0.70, 0.95), 3.0, 50, False),
    "WIDE_LOW": ("واسعة منخفضة", (0.60, -1, -0.12), 5.6, 27, False),
    "CLOSE_SIDE": ("قريبة جانبية", (1, -0.45, 0.28), 2.0, 62, False),
    "ISO_BACK": ("أيزومترية خلفية", (-1, 1, 0.82), 4.2, 50, True),
    "HERO_FRONT": ("بطولية أمامية", (0.10, -1, -0.38), 3.1, 32, False),
    "STORY_VERTICAL": ("عمودية للقصص", (0.30, -1, 0.30), 4.4, 34, False),
    "DUTCH_TILT": ("زاوية مائلة سينمائية", (-0.75, -1, 0.30), 3.5, 36, False),
}

# v20 cameras (+14)
CAMERA_PRESETS.update({
    "DRONE_ORBIT": ("درون دائري", (0.85, -0.85, 0.85), 5.0, 32, False),
    "DRONE_TOP": ("درون علوي", (0.10, -0.25, 1), 5.4, 34, False),
    "SELFIE": ("سيلفي قريبة", (0.30, -1, 0.42), 1.65, 62, False),
    "PRODUCT_45": ("منتج 45 درجة", (0.72, -1, 0.52), 3.0, 52, False),
    "ARCHITECTURE": ("معمارية", (0.55, -1, 0.10), 6.2, 28, False),
    "INTERIOR_WIDE": ("داخلية واسعة", (0.85, -1, 0.38), 4.8, 24, False),
    "GAME_FOLLOW": ("متابعة لعبة", (0.35, 1, 0.55), 4.4, 40, False),
    "RACER_LOW": ("سباق منخفضة", (1, -0.55, -0.18), 3.8, 30, False),
    "UNDERWATER_CAM": ("تحت الماء", (0.65, -1, 0.05), 3.6, 34, False),
    "AERIAL_45": ("جوية 45 درجة", (0.70, -0.70, 0.72), 5.6, 36, False),
    "MINIATURE": ("مصغرة", (0.60, -0.85, 0.95), 3.4, 72, False),
    "TILT_SHIFT": ("إمالة مصغرة", (0.45, -1, 0.72), 4.0, 58, False),
    "PROFILE_LEFT": ("جانبية يسار", (-1, -0.12, 0.22), 3.4, 45, False),
    "LOW_FRONT_WIDE": ("واسعة أمامية منخفضة", (0.08, -1, -0.22), 5.8, 26, False),
})

# kind -> (Arabic label, icon)
ANIMATION_PRESETS = {
    "SPIN": ("دوران كامل", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "BOB": ("طفو صعود وهبوط", "ORIENTATION_GLOBAL"),
    "BOUNCE": ("قفز مرح", "MESH_UVSPHERE"),
    "SWAY": ("تأرجح", "MOD_WAVE"),
    "PULSE": ("نبض الحجم", "FULLSCREEN_ENTER"),
    "SLIDE_X": ("انزلاق جانبي", "ORIENTATION_GLOBAL"),
    "RISE": ("صعود ثم رجوع", "ADD"),
    "SHAKE": ("اهتزاز خفيف", "MOD_NOISE"),
    "ORBIT_CAMERA": ("دوران الكاميرا حول المجسّم", "CAMERA_DATA"),
    "ZOOM_CAMERA": ("تقريب الكاميرا", "VIEWZOOM"),
    # v18 animations
    "SPIN_REVERSE": ("دوران عكسي", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "FLIP": ("قفزة وشقلبة", "MOD_WAVE"),
    "PENDULUM": ("بندول", "ORIENTATION_GLOBAL"),
    "FLOAT_PULSE": ("طفو ونبض", "FULLSCREEN_ENTER"),
    "CIRCLE_SLIDE": ("انزلاق دائري", "ORIENTATION_GLOBAL"),
    "GROW_IN": ("ظهور تدريجي", "ADD"),
    # v18 animations
    "SPIRAL_UP": ("صعود حلزوني", "MOD_SCREW"),
    "WIGGLE": ("تمايل مرح", "MOD_WAVE"),
    "HEARTBEAT": ("نبض قلب", "FULLSCREEN_ENTER"),
    "SWING_Y": ("أرجوحة جانبية", "ORIENTATION_GLOBAL"),
    "ORBIT_OBJECT": ("مدار حول المركز", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "DIVE": ("غوص وصعود", "MOD_WAVE"),
    "WAVE_RIDE": ("ركوب موجة", "MOD_WAVE"),
    # v19 animations
    "ROLL_X": ("تدحرج أمامي", "MOD_WAVE"),
    "ROLL_Y": ("تدحرج جانبي", "MOD_WAVE"),
    "HOP_SPIN": ("قفز ودوران", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "FIGURE_EIGHT": ("مسار ثمانية", "ORIENTATION_GLOBAL"),
    "ZIGZAG": ("متعرج مرح", "MOD_WAVE"),
    "DROP_BOUNCE": ("سقوط وارتداد", "MESH_UVSPHERE"),
    "TORNADO": ("إعصار دوار", "MOD_SCREW"),
    "FLOAT_ROTATE": ("طفو مع دوران", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "PULSE_SPIN": ("نبض ودوران", "FULLSCREEN_ENTER"),
    "SLIDE_Y": ("انزلاق أمامي", "ORIENTATION_GLOBAL"),
    "CAMERA_PAN": ("مسح الكاميرا", "CAMERA_DATA"),
    "CAMERA_RISE": ("صعود الكاميرا", "CAMERA_DATA"),
    "TWIST_SPIN": ("التواء ودوران", "MOD_SIMPLEDEFORM"),
}

# v20 animations (+18)
ANIMATION_PRESETS.update({
    "NINJA_JUMP": ("قفز النينجا", "MOD_WAVE"),
    "ROBOT_DANCE": ("رقص روبوت", "MOD_WAVE"),
    "BALLOON_FLOAT": ("طفو منطاد", "ORIENTATION_GLOBAL"),
    "ROCKET_LAUNCH": ("إطلاق صاروخ", "ADD"),
    "SURF_SPIN": ("ركوب ودوران", "MOD_WAVE"),
    "BUTTERFLY_FLUTTER": ("رفرفة فراشة", "MOD_WAVE"),
    "CAT_POUNCE": ("انقضاض قطة", "MOD_WAVE"),
    "ELEPHANT_STOMP": ("دبدبة فيل", "MESH_UVSPHERE"),
    "DRAGON_FLAP": ("رفرفة تنين", "MOD_WAVE"),
    "CAMERA_ORBIT_FAST": ("دوران كاميرا سريع", "CAMERA_DATA"),
    "CAMERA_DOLLY_ZOOM": ("زوم سينمائي", "CAMERA_DATA"),
    "CAMERA_TILT": ("إمالة كاميرا", "CAMERA_DATA"),
    "SPIN_SLOW": ("دوران بطيء", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "SPIN_DOUBLE": ("دوران مزدوج", "DRIVER_ROTATIONAL_DIFFERENCE"),
    "BOUNCE_HIGH": ("قفز عالي", "MESH_UVSPHERE"),
    "SWAY_BIG": ("تأرجح كبير", "MOD_WAVE"),
    "PULSE_FAST": ("نبض سريع", "FULLSCREEN_ENTER"),
    "SLIDE_DIAGONAL": ("انزلاق قطري", "ORIENTATION_GLOBAL"),
})

# kind -> (Arabic label, color)
PAINT_COLORS = {
    "RED": ("أحمر", (0.86, 0.26, 0.28)),
    "ORANGE": ("برتقالي", (0.94, 0.52, 0.20)),
    "YELLOW": ("أصفر", (0.97, 0.80, 0.30)),
    "GREEN": ("أخضر", (0.34, 0.74, 0.42)),
    "TEAL": ("فيروزي", (0.16, 0.68, 0.70)),
    "BLUE": ("أزرق", (0.26, 0.50, 0.92)),
    "PURPLE": ("بنفسجي", (0.62, 0.44, 0.92)),
    "PINK": ("وردي", (0.95, 0.52, 0.72)),
    "BROWN": ("بني", (0.48, 0.32, 0.20)),
    "WHITE": ("أبيض", (0.96, 0.95, 0.93)),
    "GREY": ("رمادي", (0.55, 0.55, 0.57)),
    "BLACK": ("أسود", (0.08, 0.08, 0.09)),
    "GOLD": ("ذهبي", GOLD),
    "SKIN": ("لون بشرة", (0.87, 0.65, 0.50)),
    # v18 paint colors
    "SKY": ("سماوي", (0.45, 0.75, 0.98)),
    "MINT": ("نعناعي", (0.55, 0.92, 0.72)),
    "PEACH": ("خوخي", (0.98, 0.76, 0.60)),
    "LAVENDER": ("لافندر", (0.76, 0.68, 0.95)),
    "OLIVE": ("زيتوني", (0.52, 0.58, 0.30)),
    "AMBER": ("عنبري", (0.95, 0.65, 0.18)),
    # v18 paint colors
    "CORAL": ("مرجاني", (0.98, 0.52, 0.45)),
    "MAGENTA": ("أرجواني", (0.88, 0.28, 0.72)),
    "LIME": ("ليموني", (0.68, 0.92, 0.32)),
    "NAVY": ("كحلي", (0.12, 0.20, 0.48)),
    "CREAM": ("كريمي", (0.97, 0.92, 0.82)),
    "CHARCOAL": ("فحمي", (0.20, 0.20, 0.23)),
    "COPPER": ("نحاسي", (0.82, 0.48, 0.32)),
    # v19 paint colors
    "SAND": ("رملي", (0.90, 0.76, 0.52)),
    "SKY_BLUE": ("أزرق سماوي", (0.42, 0.70, 0.96)),
    "GRASS": ("أخضر عشبي", (0.36, 0.68, 0.36)),
    "ROSE": ("وردي غامق", (0.88, 0.36, 0.52)),
    "VIOLET": ("بنفسجي غامق", (0.48, 0.30, 0.82)),
    "PEACH_DARK": ("خوخي غامق", (0.96, 0.62, 0.44)),
    "MINT_DARK": ("نعناعي غامق", (0.28, 0.78, 0.58)),
    "GOLD_LIGHT": ("ذهبي فاتح", (0.95, 0.82, 0.52)),
    "SILVER_GREY": ("رمادي فضي", (0.74, 0.76, 0.80)),
    "CHOCOLATE": ("شوكولاتة", (0.38, 0.24, 0.16)),
    "CREAM_ROSE": ("كريمي وردي", (0.97, 0.88, 0.82)),
    "NIGHT_BLUE": ("أزرق ليلي", (0.10, 0.16, 0.38)),
    "TURQUOISE": ("تركوازي", (0.22, 0.82, 0.78)),
}

# v20 paint colors (+20)
PAINT_COLORS.update({
    "CORAL_LIGHT": ("مرجاني فاتح", (0.99, 0.68, 0.60)),
    "SUNSET_ORANGE": ("برتقالي غروب", (0.97, 0.58, 0.30)),
    "LEMON": ("ليموني فاتح", (0.98, 0.90, 0.42)),
    "APPLE_GREEN": ("أخضر تفاحي", (0.55, 0.85, 0.40)),
    "EMERALD_PAINT": ("زمردي", (0.16, 0.72, 0.48)),
    "AQUA": ("مائي", (0.35, 0.88, 0.88)),
    "ROYAL_BLUE": ("أزرق ملكي", (0.20, 0.36, 0.88)),
    "INDIGO": ("نيلي", (0.30, 0.26, 0.72)),
    "FUCHSIA": ("فوشيا", (0.92, 0.30, 0.72)),
    "BLUSH": ("وردي خجول", (0.97, 0.78, 0.80)),
    "MOCHA": ("موكا", (0.52, 0.38, 0.30)),
    "CARAMEL": ("كراميل", (0.85, 0.58, 0.34)),
    "HONEY": ("عسلي", (0.94, 0.70, 0.32)),
    "PISTACHIO": ("فستقي", (0.68, 0.84, 0.55)),
    "SAGE_PAINT": ("مريمية", (0.58, 0.70, 0.58)),
    "SLATE": ("أردوازي", (0.42, 0.50, 0.62)),
    "PEARL_PAINT": ("لؤلؤي", (0.95, 0.92, 0.88)),
    "BRONZE_PAINT": ("برونزي", (0.66, 0.48, 0.30)),
    "ROSE_GOLD_PAINT": ("ذهبي وردي", (0.92, 0.66, 0.56)),
    "MIDNIGHT": ("منتصف الليل", (0.10, 0.12, 0.30)),
})

# (action, Arabic label, icon, search keywords) — feeds the model
# operator EnumProperty, the modeling panel buttons and search.
MODEL_ACTIONS = [
    ("SUBDIVIDE", "تقسيم السطح", "MOD_SUBSURF", ("تقسيم", "قسم", "subdivide")),
    ("SUBDIVIDE_DOWN", "تقليل التقسيم", "MOD_SUBSURF",
     ("تقليل التقسيم", "خفف التقسيم")),
    ("SMOOTH", "تنعيم", "MOD_SMOOTH", ("تنعيم", "نعم", "smooth")),
    ("SHADE_FLAT", "تظليل مسطح", "MOD_SMOOTH", ("مسطح", "تظليل مسطح", "flat")),
    ("SCALE_UP", "تكبير 25٪", "ADD", ("كبر", "تكبير", "bigger")),
    ("SCALE_DOWN", "تصغير 20٪", "REMOVE", ("صغر", "تصغير", "smaller")),
    ("MIRROR", "مرآة يمين وشمال", "MOD_MIRROR", ("مراة", "انعكاس", "mirror")),
    ("MIRROR_Y", "مرآة أمام وخلف", "MOD_MIRROR", ("مراة امام", "مراة خلف")),
    ("BEVEL", "حواف ناعمة", "MOD_BEVEL", ("حواف", "نعم الحواف", "bevel")),
    ("ARRAY", "صف مكرر", "MOD_ARRAY", ("صف", "تكرار", "مصفوفة", "array")),
    ("SOLIDIFY", "سماكة", "MOD_SOLIDIFY", ("سماكة", "سمك", "solidify")),
    ("WIREFRAME", "هيكل سلكي", "MOD_WIREFRAME", ("سلكي", "هيكل", "wireframe")),
    ("DECIMATE", "تبسيط الشكل", "MOD_DECIM", ("تبسيط", "خفف", "decimate")),
    ("REMESH", "إعادة شبكة", "MOD_REMESH", ("اعادة شبكة", "remesh")),
    ("TRIANGULATE", "مثلثات", "MOD_TRIANGULATE", ("مثلثات", "triangulate")),
    ("BEND", "انحناء بسيط", "MOD_SIMPLEDEFORM", ("انحناء", "اثني", "bend")),
    ("TWIST", "التواء", "MOD_SIMPLEDEFORM", ("التواء", "الوي", "twist")),
    ("TAPER", "تضييق تدريجي", "MOD_SIMPLEDEFORM", ("تضييق", "taper")),
    ("JOIN", "تجميع", "OBJECT_DATAMODE", ("تجميع", "دمج", "join")),
    ("SEPARATE", "فصل الأجزاء", "MOD_EXPLODE", ("فصل", "separate")),
    ("ORIGIN_CENTER", "الأصل في المنتصف", "PIVOT_BOUNDBOX",
     ("اصل", "منتصف", "origin")),
    ("CENTER_SCENE", "نقل لمركز المشهد", "ORIENTATION_GLOBAL",
     ("مركز المشهد", "وسط", "center scene")),
    ("DROP_FLOOR", "إنزال على الأرض", "MOD_SOLIDIFY",
     ("ارض", "انزال", "drop floor")),
    ("ROTATE_15", "تدوير 15 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير سريع", "لف 15", "rotate")),
    ("APPLY_TRANSFORMS", "تطبيق التحويلات", "CHECKMARK",
     ("تطبيق التحويلات", "apply")),
    ("APPLY_MODIFIERS", "تثبيت المعدّلات", "CHECKMARK",
     ("تثبيت المعدلات", "apply modifiers")),
    # v18 model actions
    ("MIRROR_Z", "مرآة فوق وتحت", "MOD_MIRROR",
     ("مراة فوق", "مراة تحت", "mirror z")),
    ("ARRAY_Y", "صف أمامي مكرر", "MOD_ARRAY",
     ("صف امامي", "تكرار امامي", "array y")),
    ("ARRAY_Z", "صف عمودي مكرر", "MOD_ARRAY",
     ("صف عمودي", "برج مكرر", "array z")),
    ("SCREW", "دوران لولبي", "MOD_SCREW", ("لولبي", "برغي", "screw")),
    ("CAST_SPHERE", "تحويل كروي", "MOD_CAST", ("كروي", "كوره", "cast")),
    ("WAVE", "موجة", "MOD_WAVE", ("موجة", "موج", "wave")),
    ("EDGE_SPLIT", "حواف حادة", "MOD_EDGESPLIT",
     ("حواف حادة", "edge split")),
    ("WEIGHTED_NORMAL", "ظلال احترافية", "MOD_NORMALEDIT",
     ("ظلال احترافية", "weighted normal")),
    # v18 model actions
    ("DISPLACE", "تضاريس سطح", "MOD_DISPLACE",
     ("تضاريس", "نتوءات", "displace")),
    ("CORRECTIVE_SMOOTH", "تنعيم تصحيحي", "MOD_SMOOTH",
     ("تنعيم تصحيحي", "corrective smooth")),
    ("OCEAN", "موج محيط", "MOD_OCEAN", ("محيط", "موج بحر", "ocean")),
    ("EXPLODE", "تفكيك متحرك", "MOD_EXPLODE",
     ("تفكيك", "انفجار", "explode")),
    ("ROTATE_X_15", "تدوير أمامي 15 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير امامي", "لف امامي", "rotate x")),
    ("ROTATE_Y_15", "تدوير جانبي 15 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير جانبي", "لف جانبي", "rotate y")),
    ("MOVE_UP", "رفع لأعلى", "ADD", ("ارفع", "رفع", "move up")),
    ("MOVE_DOWN", "إنزال لأسفل", "REMOVE", ("انزل", "انزال بسيط", "move down")),
    ("STRETCH_X", "تمديد أفقي", "FULLSCREEN_ENTER",
     ("تمديد", "مط افقي", "stretch")),
    # v19 model actions
    ("MIRROR_XY", "مرآة مزدوجة", "MOD_MIRROR",
     ("مراة مزدوجة", "مرايتين", "mirror xy")),
    ("ARRAY_GRID", "شبكة مكررة", "MOD_ARRAY",
     ("شبكة مكررة", "صفوف واعمدة", "array grid")),
    ("BUILD_MOD", "ظهور تدريجي", "MOD_BUILD",
     ("ظهور تدريجي", "بناء متحرك", "build modifier")),
    ("CLOTH_MOD", "قماش واقعي", "MOD_CLOTH",
     ("قماش واقعي", "محاكاة قماش", "cloth")),
    ("SOFT_BODY", "جسم لين", "MOD_SOFT",
     ("جسم لين", "طراوة", "soft body")),
    ("SKIN_MOD", "هيكل جلدي", "MOD_SKIN",
     ("هيكل جلدي", "جلد", "skin modifier")),
    ("MASK_MOD", "قناع إخفاء", "MOD_MASK",
     ("قناع اخفاء", "اخفي جزء", "mask modifier")),
    ("LAPLACIAN_SMOOTH", "تنعيم لابلاس", "MOD_SMOOTH",
     ("تنعيم لابلاس", "laplacian smooth")),
    ("MULTIRES", "تفاصيل متعددة", "MOD_MULTIRES",
     ("تفاصيل متعددة", "multires")),
    ("ROTATE_Z_45", "تدوير 45 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير 45", "لف 45", "rotate 45")),
    ("MOVE_LEFT", "نقل لليسار", "ORIENTATION_GLOBAL",
     ("نقل لليسار", "حرك شمال", "move left")),
    ("MOVE_RIGHT", "نقل لليمين", "ORIENTATION_GLOBAL",
     ("نقل لليمين", "حرك يمين", "move right")),
    ("MOVE_FORWARD", "نقل للأمام", "ORIENTATION_GLOBAL",
     ("نقل للامام", "حرك قدام", "move forward")),
    ("MOVE_BACK", "نقل للخلف", "ORIENTATION_GLOBAL",
     ("نقل للخلف", "حرك ورا", "move back")),
    ("FLATTEN_Z", "تسطيح عمودي", "MOD_SOLIDIFY",
     ("تسطيح عمودي", "اضغط فوق", "flatten z")),
]

# v20 model actions (+24)
MODEL_ACTIONS.extend([
    ("MIRROR_XZ", "مرآة أفقية وعمودية", "MOD_MIRROR",
     ("مراة افقية عمودية", "mirror xz")),
    ("MIRROR_YZ", "مرآة أمامية وعمودية", "MOD_MIRROR",
     ("مراة امامية عمودية", "mirror yz")),
    ("ARRAY_6", "صف سداسي مكرر", "MOD_ARRAY",
     ("صف سداسي", "ست نسخ", "array 6")),
    ("BEVEL_BIG", "حواف كبيرة ناعمة", "MOD_BEVEL",
     ("حواف كبيرة", "bevel big")),
    ("SOLIDIFY_THICK", "سماكة كبيرة", "MOD_SOLIDIFY",
     ("سماكة كبيرة", "solidify thick")),
    ("DECIMATE_LIGHT", "تبسيط خفيف", "MOD_DECIM",
     ("تبسيط خفيف", "decimate light")),
    ("REMESH_FINE", "إعادة شبكة دقيقة", "MOD_REMESH",
     ("شبكة دقيقة", "remesh fine")),
    ("SUBDIVIDE_2", "تقسيم مضاعف", "MOD_SUBSURF",
     ("تقسيم مضاعف", "subdivide 2")),
    ("CAST_CUBE", "تحويل مكعبي", "MOD_CAST", ("مكعبي", "cast cube")),
    ("CAST_CYLINDER", "تحويل أسطواني", "MOD_CAST",
     ("اسطواني", "cast cylinder")),
    ("SIMPLE_STRETCH", "مط بسيط", "MOD_SIMPLEDEFORM",
     ("مط بسيط", "simple stretch")),
    ("SIMPLE_BEND_BIG", "انحناء كبير", "MOD_SIMPLEDEFORM",
     ("انحناء كبير", "bend big")),
    ("WAVE_BIG", "موجة كبيرة", "MOD_WAVE", ("موجة كبيرة", "wave big")),
    ("DISPLACE_STRONG", "تضاريس قوية", "MOD_DISPLACE",
     ("تضاريس قوية", "displace strong")),
    ("OCEAN_BIG", "محيط واسع", "MOD_OCEAN", ("محيط واسع", "ocean big")),
    ("WIREFRAME_THICK", "هيكل سلكي سميك", "MOD_WIREFRAME",
     ("سلكي سميك", "wireframe thick")),
    ("ROTATE_X_45", "تدوير أمامي 45 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير امامي 45", "rotate x 45")),
    ("ROTATE_Y_45", "تدوير جانبي 45 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير جانبي 45", "rotate y 45")),
    ("ROTATE_Z_90", "تدوير 90 درجة", "DRIVER_ROTATIONAL_DIFFERENCE",
     ("تدوير 90", "لف ربع", "rotate 90")),
    ("SCALE_150", "تكبير مرة ونصف", "ADD", ("تكبير مرة ونصف", "scale 150")),
    ("SCALE_50", "تصغير للنصف", "REMOVE", ("تصغير للنصف", "scale 50")),
    ("STRETCH_Y", "تمديد أمامي", "FULLSCREEN_ENTER",
     ("تمديد امامي", "stretch y")),
    ("STRETCH_Z", "تمديد عمودي", "FULLSCREEN_ENTER",
     ("تمديد عمودي", "stretch z")),
    ("FLATTEN_X", "تسطيح جانبي", "MOD_SOLIDIFY",
     ("تسطيح جانبي", "flatten x")),
])

# Scene kinds mirrored from the scene library so Arabic search can add
# any template; run_tool delegates to forge3d.scene with the same kind.
SCENE_CATALOG = [
    ("LIVING_ROOM", "غرفة معيشة"), ("OFFICE", "مكتب عمل"),
    ("KITCHEN", "مطبخ"), ("CITY", "مدينة صغيرة"), ("CASTLE", "قلعة"),
    ("HOUSE", "بيت ريفي"), ("CHARACTER", "شخصية بسيطة"), ("CAR", "سيارة"),
    ("ROBOT", "روبوت"), ("AIRPLANE", "طائرة"), ("BOTTLE", "زجاجة عطر"),
    ("HEADPHONES", "سماعات"), ("LOGO", "شعار ثلاثي"),
    ("LAKE_FOREST", "بحيرة وغابة"), ("MOUNTAINS", "جبال وبحيرة"),
    ("GARDEN", "حديقة وشجرة"),
    ("BEDROOM", "غرفة نوم"), ("BATHROOM", "حمام عصري"),
    ("KIDS_ROOM", "غرفة أطفال"), ("GAMING_ROOM", "غرفة ألعاب"),
    ("STUDIO_ROOM", "استوديو تصوير"), ("CAFE", "مقهى صغير"),
    ("GAME_LEVEL", "مرحلة لعبة منصات"), ("RACING_TRACK", "حلبة سباق"),
    ("SPACE_SHIP", "سفينة فضاء"), ("TREASURE_CHEST", "صندوق كنز"),
    ("DUNGEON", "زنزانة لعبة"), ("SOCCER_FIELD", "ملعب كرة قدم"),
    ("SMARTPHONE", "هاتف ذكي"), ("LAPTOP", "لابتوب"),
    ("SNEAKER", "حذاء رياضي"), ("WATCH", "ساعة ذكية"),
    ("CHAIR", "كرسي عصري"), ("DESK_LAMP", "مصباح مكتبي"),
    ("BACKPACK", "حقيبة ظهر"), ("COFFEE_CUP", "كوب قهوة"),
    ("LOGO_CROWN", "شعار تاج"), ("LOGO_LEAF", "شعار ورقة"),
    ("LOGO_ROCKET", "شعار صاروخ"), ("LOGO_PLAY", "شعار تشغيل"),
    ("LOGO_HEART", "شعار قلب"), ("LOGO_DIAMOND", "شعار ألماسة"),
    ("DESERT", "صحراء وواحة"), ("SNOW_FOREST", "غابة ثلجية"),
    ("BEACH", "شاطئ"), ("WATERFALL", "شلال"), ("VOLCANO", "بركان"),
    ("AUTUMN_PARK", "حديقة خريف"),
    ("TRAIN", "قطار"), ("BOAT", "قارب شراعي"), ("WINDMILL", "طاحونة هواء"),
    ("LIGHTHOUSE", "منارة"), ("BRIDGE", "جسر"), ("CAMP_TENT", "مخيم ليلي"),
    # v18 scenes
    ("HOME_LIBRARY", "مكتبة منزلية"), ("ROOFTOP_GARDEN", "حديقة سطح"),
    ("ARAB_MARKET", "سوق عربي"), ("SPORTS_CAR", "سيارة رياضية"),
    ("MOTORCYCLE", "دراجة نارية"), ("CAMERA_MODEL", "كاميرا احترافية"),
    ("SUITCASE", "حقيبة سفر"), ("PALM_OASIS", "واحة نخيل"),
    # v18 scenes
    ("PYRAMIDS_GIZA", "أهرامات الجيزة"), ("MOSQUE", "مسجد بقباب ومآذن"),
    ("TREEHOUSE", "بيت شجرة"), ("HOT_AIR_BALLOON", "منطاد هوائي"),
    ("HELICOPTER", "مروحية"), ("SUBMARINE", "غواصة صفراء"),
    ("BICYCLE", "دراجة هوائية"), ("GUITAR", "جيتار خشبي"),
    ("PIANO", "بيانو كبير"), ("DINOSAUR", "ديناصور"),
    # v19 scenes
    ("EGYPTIAN_TEMPLE", "معبد مصري"), ("NILE_FELUCCA", "فلوكة النيل"),
    ("BAKERY", "مخبز وحلويات"), ("WORKSHOP", "ورشة نجارة"),
    ("CLASSROOM", "فصل دراسي"), ("FARM", "مزرعة وحظيرة"),
    ("SPACE_STATION", "محطة فضاء"), ("PIRATE_SHIP", "سفينة قراصنة"),
    ("DRAGON", "تنين"), ("ELEPHANT", "فيل"), ("DOG", "كلب لطيف"),
    ("PENGUIN", "بطريق وشفق قطبي"), ("FOOD_TRUCK", "عربة طعام"),
    ("GREENHOUSE", "صوبة زجاجية"), ("TELESCOPE", "تلسكوب ونجوم"),
    ("DRUM_SET", "طقم طبول"),
    ("CAT", "قطة لطيفة"), ("AQUARIUM", "حوض سمك"),
]

# v20 scenes in search (+36, mirrors forge3d_scenes.py SCENES)
SCENE_CATALOG.extend([
    ("CAIRO_TOWER", "برج القاهرة"), ("ALEXANDRIA_LIBRARY", "مكتبة الإسكندرية"),
    ("CAIRO_CITADEL", "قلعة القاهرة"), ("KHAN_MARKET", "خان الخليلي"),
    ("NILE_BRIDGE", "كوبري قصر النيل"), ("OPERA_HOUSE", "دار الأوبرا"),
    ("DINING_ROOM", "غرفة طعام"), ("MUSIC_ROOM", "غرفة موسيقى"),
    ("ART_STUDIO", "مرسم فنان"), ("GYM_ROOM", "صالة رياضية"),
    ("MAZE_LEVEL", "متاهة لعبة"), ("TOWER_DEFENSE", "دفاع الأبراج"),
    ("KART_RACE", "سباق كارت"), ("ISLAND_GAME", "جزيرة مغامرات"),
    ("ESPRESSO_MACHINE", "ماكينة قهوة"), ("GAMING_CONSOLE", "جهاز ألعاب"),
    ("ELECTRIC_SCOOTER", "سكوتر كهربائي"), ("OFFICE_CHAIR", "كرسي مكتب"),
    ("FLOOR_LAMP", "مصباح أرضي"), ("SOFA", "كنبة عصرية"),
    ("OWL", "بومة ليلية"), ("FOX", "ثعلب"), ("TURTLE", "سلحفاة بحرية"),
    ("OCTOPUS", "أخطبوط لطيف"), ("BUTTERFLY", "فراشة ملونة"),
    ("ROCKET", "صاروخ فضائي"), ("TRUCK", "شاحنة توصيل"),
    ("BUS", "أتوبيس مدرسي"), ("CORAL_REEF", "شعاب مرجانية"),
    ("CANYON", "وادي صخري"), ("BAMBOO_FOREST", "غابة خيزران وباندا"),
    ("SUNFLOWER_FIELD", "حقل عباد الشمس"), ("ICE_CAVE", "كهف جليدي"),
    ("LOGO_STAR", "شعار نجمة"), ("LOGO_WAVE", "شعار موجة"),
    ("LOGO_BOLT", "شعار برق"),
])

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
    ("lighting_studio", "إضاءة احترافية", "LIGHT_AREA",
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
    ("export_stl", "تصدير STL للطباعة", "EXPORT",
     ("تصدير stl", "طباعة", "stl", "3d print")),
    ("export_fbx", "تصدير FBX للألعاب", "EXPORT",
     ("تصدير fbx", "fbx", "يونتي", "unity")),
    ("render", "رندر بزر واحد", "RENDER_STILL",
     ("رندر", "تصوير", "صورة", "render")),
    ("render_fast", "رندر سريع", "RENDER_STILL",
     ("رندر سريع", "تصوير سريع", "fast render")),
    ("render_ultra", "رندر فائق الجودة", "RENDER_STILL",
     ("رندر فائق", "جودة فائقة", "ultra render")),
    ("perf_light", "أداء خفيف / بطارية", "TIME",
     ("خفيف", "بطارية", "توفير", "performance", "battery")),
    ("perf_balanced", "أداء متوازن", "PREFERENCES",
     ("متوازن", "balanced")),
    ("perf_quality", "جودة عالية", "RENDER_STILL",
     ("جودة", "جوده عاليه", "quality")),
    ("export_ply", "تصدير PLY", "EXPORT",
     ("تصدير ply", "ply", "مسح ثلاثي")),
    ("export_gltf", "تصدير glTF منفصل", "EXPORT",
     ("تصدير gltf", "gltf", "ملفات منفصلة")),
    ("export_usd", "تصدير USD", "EXPORT",
     ("تصدير usd", "usd", "واقع معزز")),
    ("render_draft", "رندر مسودة سريعة", "RENDER_STILL",
     ("رندر مسودة", "معاينة سريعة", "draft render")),
    ("render_poster", "رندر ملصق كبير", "RENDER_STILL",
     ("رندر ملصق", "بوستر", "poster render")),
    ("paint_gradient", "تلوين متدرج", "COLOR",
     ("تدرج", "تلوين متدرج", "gradient")),
    ("paint_checker", "تلوين مربعات", "COLOR",
     ("مربعات", "شطرنج", "checker")),
    ("paint_invert", "عكس ألوان الرسم", "COLOR",
     ("عكس الالوان", "اعكس اللون", "invert paint")),
    ("tutorial_ar", "دروس عربية", "HELP",
     ("درس", "دروس", "تعليم", "شرح", "tutorial")),
    ("scenes_home", "كل المشاهد الجاهزة", "SCENE_DATA",
     ("مشاهد", "قوالب", "موديلات جاهزة", "scenes")),
]
# Register every preset / model action / scene template in search.
for _kind, _spec in MATERIAL_PRESETS.items():
    TOOL_CATALOG.append(("matpreset_" + _kind.lower(),
                         "خامة: " + _spec[0], "MATERIAL",
                         (_spec[0], "خامة", "لون", _kind.lower())))
for _kind, _spec in LIGHTING_PRESETS.items():
    TOOL_CATALOG.append(("lightpreset_" + _kind.lower(),
                         "إضاءة: " + _spec[0], "LIGHT_SUN",
                         (_spec[0], "اضاءة", "نور", _kind.lower())))
for _kind, _spec in CAMERA_PRESETS.items():
    TOOL_CATALOG.append(("campreset_" + _kind.lower(),
                         "كاميرا: " + _spec[0], "CAMERA_DATA",
                         (_spec[0], "كاميرا", "زاوية", _kind.lower())))
for _kind, _spec in ANIMATION_PRESETS.items():
    TOOL_CATALOG.append(("animpreset_" + _kind.lower(),
                         "حركة: " + _spec[0], _spec[1],
                         (_spec[0], "حركة", "تحريك", "انيميشن",
                          _kind.lower())))
for _kind, _spec in PAINT_COLORS.items():
    TOOL_CATALOG.append(("paintpreset_" + _kind.lower(),
                         "تلوين: " + _spec[0], "COLOR",
                         (_spec[0], "تلوين", "رسم", "لون", _kind.lower())))
for _action, _label, _icon, _kw in MODEL_ACTIONS:
    TOOL_CATALOG.append(("modelaction_" + _action.lower(), _label, _icon,
                         tuple(_kw) + (_label,)))
for _kind, _arabic in SCENE_CATALOG:
    TOOL_CATALOG.append(("scene_" + _kind.lower(), "قالب: " + _arabic,
                         "SCENE_DATA",
                         (_arabic, "قالب", "مشهد", "موديل", _kind.lower())))
TOOL_CATALOG.extend([
    ("paint_enter", "دخول وضع الرسم", "BRUSH_DATA",
     ("رسم", "تلوين", "paint", "vertex paint")),
    ("paint_fill", "تلوين المجسّم كاملًا", "COLOR",
     ("تلوين كامل", "املا لون", "fill color")),
    ("paint_clear", "مسح التلوين", "TRASH",
     ("مسح التلوين", "امسح اللون", "clear paint")),
    ("anim_play", "تشغيل الحركة", "PLAY", ("تشغيل", "العاب الحركة", "play")),
    ("anim_stop", "إيقاف الحركة", "PAUSE", ("ايقاف", "وقف الحركة", "stop")),
    # v19 paint patterns
    ("paint_stripes", "تلوين مخطط", "COLOR", ("مخطط", "خطوط", "stripes")),
    ("paint_bands", "تلوين شرائط", "COLOR", ("شرائط", "bands")),
    ("paint_spots", "تلوين منقط", "COLOR", ("منقط", "نقط", "spots")),
    ("paint_radial", "تلوين دائري", "COLOR", ("دائري", "حلقات", "radial")),
    ("paint_two_tone", "تلوين لونين", "COLOR", ("لونين", "two tone")),
    ("paint_noise", "تلوين عشوائي", "COLOR", ("عشوائي", "noise paint")),
    # v19 export / render
    ("export_abc", "تصدير ABC", "EXPORT",
     ("تصدير abc", "abc", "alembic", "حركة للسينما")),
    ("export_x3d", "تصدير X3D", "EXPORT", ("تصدير x3d", "x3d")),
    ("render_cinema", "رندر سينمائي", "RENDER_STILL",
     ("رندر سينمائي", "سينما", "cinema render")),
    ("render_print", "رندر طباعة كبيرة", "RENDER_STILL",
     ("رندر طباعة", "طباعة كبيرة", "print render")),
    # v19 lessons (open the Arabic tutorial at the matching step)
    ("lesson_scenes_v19", "درس: مشاهد أساسية", "HELP",
     ("درس مشاهد", "معبد وفلوكة وتنين")),
    ("lesson_materials_v19", "درس: خامات أساسية", "HELP",
     ("درس خامات", "بلاتين وحمم")),
    ("lesson_lighting_v19", "درس: إضاءة أساسية", "HELP",
     ("درس اضاءة", "شفق قطبي")),
    ("lesson_animation_v19", "درس: حركات أساسية", "HELP",
     ("درس حركات", "تدحرج واعصار")),
    ("lesson_modeling_v19", "درس: نمذجة أساسية", "HELP",
     ("درس نمذجة", "قماش وشبكة مكررة")),
    ("lesson_sculpt_v19", "درس: نحت أساسي", "HELP",
     ("درس نحت", "تماثل وفوكسل")),
    ("lesson_paint_v19", "درس: رسم أساسي", "HELP",
     ("درس رسم", "مخطط ومنقط")),
    ("lesson_export_v19", "درس: تصدير ورندر أساسي", "HELP",
     ("درس تصدير", "abc وسينمائي")),
    # v20 paint patterns
    ("paint_diagonal", "تلوين قطري", "COLOR", ("قطري", "diagonal paint")),
    ("paint_grid", "تلوين شبكي", "COLOR", ("شبكي", "شبكة الوان", "grid paint")),
    ("paint_target", "تلوين هدف دائري", "COLOR", ("هدف", "target paint")),
    ("paint_gradient_x", "تدرج أفقي", "COLOR", ("تدرج افقي", "gradient x")),
    ("paint_gradient_y", "تدرج أمامي", "COLOR", ("تدرج امامي", "gradient y")),
    ("paint_sunset_gradient", "تدرج غروب", "COLOR",
     ("تدرج غروب", "sunset gradient")),
    ("paint_checker_big", "مربعات كبيرة", "COLOR",
     ("مربعات كبيرة", "checker big")),
    ("paint_waves", "تلوين موجي", "COLOR", ("موجي", "waves paint")),
    ("paint_dots_grid", "نقط شبكية", "COLOR", ("نقط شبكية", "dots grid")),
    ("paint_spiral", "تلوين حلزوني", "COLOR", ("حلزوني", "spiral paint")),
    # v20 export / render
    ("export_dae", "تصدير DAE", "EXPORT",
     ("تصدير dae", "dae", "collada", "كولادا")),
    ("export_bvh", "تصدير BVH للحركة", "EXPORT",
     ("تصدير bvh", "bvh", "حركة هيكل")),
    ("export_glb_selected", "تصدير GLB للمحدد فقط", "EXPORT",
     ("glb للمحدد", "تصدير المحدد", "glb selected")),
    ("export_obj_selected", "تصدير OBJ للمحدد فقط", "EXPORT",
     ("obj للمحدد", "obj selected")),
    ("render_square", "رندر مربع", "RENDER_STILL",
     ("رندر مربع", "مربع انستجرام", "square render")),
    ("render_vertical", "رندر عمودي كامل", "RENDER_STILL",
     ("رندر عمودي", "ريلز", "vertical render")),
    ("render_wide", "رندر واسع", "RENDER_STILL",
     ("رندر واسع", "يوتيوب", "wide render")),
    ("render_thumbnail", "رندر مصغرة سريعة", "RENDER_STILL",
     ("رندر مصغرة", "thumbnail render")),
    ("render_wallpaper", "رندر خلفية هاتف", "RENDER_STILL",
     ("خلفية هاتف", "wallpaper render")),
    ("render_ultrawide", "رندر فائق العرض", "RENDER_STILL",
     ("فائق العرض", "ultrawide render")),
    ("render_portrait", "رندر بورتريه", "RENDER_STILL",
     ("رندر بورتريه", "portrait render")),
    ("render_landscape", "رندر أفقي", "RENDER_STILL",
     ("رندر افقي", "landscape render")),
    # v20 lessons
    ("lesson_scenes_v20", "درس: مشاهد v20", "HELP",
     ("درس مشاهد v20", "برج القاهرة وخان الخليلي")),
    ("lesson_materials_v20", "درس: خامات v20", "HELP",
     ("درس خامات v20", "لازورد ويشم واوبال")),
    ("lesson_lighting_v20", "درس: إضاءة v20", "HELP",
     ("درس اضاءة v20", "فجر النيل وفوانيس")),
    ("lesson_cameras_v20", "درس: كاميرات v20", "HELP",
     ("درس كاميرات", "درون وسيلفي")),
    ("lesson_animation_v20", "درس: حركات v20", "HELP",
     ("درس حركات v20", "نينجا وروبوت وصاروخ")),
    ("lesson_modeling_v20", "درس: نمذجة v20", "HELP",
     ("درس نمذجة v20", "مراة مزدوجة وصف سداسي")),
    ("lesson_sculpt_v20", "درس: نحت v20", "HELP",
     ("درس نحت v20", "تماثل ثلاثي وفرشاة")),
    ("lesson_paint_v20", "درس: رسم v20", "HELP",
     ("درس رسم v20", "قطري وشبكي وحلزوني")),
    ("lesson_export_v20", "درس: تصدير v20", "HELP",
     ("درس تصدير v20", "dae وbvh والمحدد")),
    ("lesson_render_v20", "درس: رندر v20", "HELP",
     ("درس رندر", "مربع وعمودي وخلفية")),
    ("lesson_templates_v20", "درس: قوالب عربية v20", "HELP",
     ("درس قوالب", "قوالب عربية جديدة")),
    ("lesson_search_v20", "درس: بحث عربي v20", "HELP",
     ("درس بحث", "ابحث بالعربي")),
])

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
        combined = set()
        for hay in haystacks:
            combined.update(hay.split())
        overlap_all = len(tokens & combined)
        if overlap_all >= 2:
            score = max(score, 70.0 + 10.0 * overlap_all)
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
def _add_modifier(obj, name, mod_type, attrs=None):
    """Add or update one named modifier; returns it or None."""
    try:
        mod = next((m for m in obj.modifiers
                    if m.name == name and m.type == mod_type), None)
        if mod is None:
            mod = obj.modifiers.new(name, mod_type)
        for attr, value in (attrs or {}).items():
            _set(mod, attr, value)
        return mod
    except Exception as exc:
        print("Forge Tools: modifier %s skipped: %s" % (mod_type, exc))
        return None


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
                    ok = True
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
        if action == "SUBDIVIDE_DOWN":
            mod = next((m for m in obj.modifiers
                        if m.type == "SUBSURF"), None)
            if mod is None:
                if report:
                    report({"INFO"}, A("لا يوجد تقسيم لتقليله"))
                return True
            mod.levels = max(0, mod.levels - 1)
            mod.render_levels = max(0, mod.render_levels - 1)
            return True
        if action == "SHADE_FLAT":
            _object_mode(context)
            return _call_op("object.shade_flat")
        if action == "MIRROR_Y":
            _object_mode(context)
            return _add_modifier(obj, "ForgeMirrorY", "MIRROR",
                                 {"use_axis": (False, True, False),
                                  "use_clip": True}) is not None
        if action == "BEVEL":
            _object_mode(context)
            size = max(0.01, min(getattr(obj, "dimensions", (1, 1, 1))) * 0.04)
            return _add_modifier(obj, "ForgeBevel", "BEVEL",
                                 {"width": size, "segments": 3}) is not None
        if action == "ARRAY":
            _object_mode(context)
            step = max(0.2, getattr(obj, "dimensions", (1, 1, 1))[0] * 1.35)
            return _add_modifier(
                obj, "ForgeArray", "ARRAY",
                {"count": 4, "use_relative_offset": False,
                 "use_constant_offset": True,
                 "constant_offset_displace": (step, 0, 0)}) is not None
        if action == "SOLIDIFY":
            _object_mode(context)
            return _add_modifier(obj, "ForgeSolidify", "SOLIDIFY",
                                 {"thickness": 0.06}) is not None
        if action == "WIREFRAME":
            _object_mode(context)
            return _add_modifier(obj, "ForgeWireframe", "WIREFRAME",
                                 {"thickness": 0.025}) is not None
        if action == "DECIMATE":
            _object_mode(context)
            return _add_modifier(obj, "ForgeDecimate", "DECIMATE",
                                 {"ratio": 0.55}) is not None
        if action == "REMESH":
            _object_mode(context)
            return _add_modifier(obj, "ForgeRemesh", "REMESH",
                                 {"mode": "VOXEL",
                                  "voxel_size": 0.09}) is not None
        if action == "TRIANGULATE":
            _object_mode(context)
            return _add_modifier(obj, "ForgeTriangulate",
                                 "TRIANGULATE") is not None
        if action in ("BEND", "TWIST", "TAPER"):
            _object_mode(context)
            attrs = {"deform_method": action,
                     "angle": 0.7 if action != "TAPER" else 0.0,
                     "factor": 0.45 if action == "TAPER" else 0.0}
            return _add_modifier(obj, "Forge" + action.title(),
                                 "SIMPLE_DEFORM", attrs) is not None
        if action == "MIRROR_Z":
            _object_mode(context)
            return _add_modifier(obj, "ForgeMirrorZ", "MIRROR",
                                 {"use_axis": (False, False, True),
                                  "use_clip": True}) is not None
        if action in ("ARRAY_Y", "ARRAY_Z"):
            _object_mode(context)
            axis = 1 if action == "ARRAY_Y" else 2
            step = max(0.2, getattr(obj, "dimensions", (1, 1, 1))[axis]
                       * 1.35)
            offset = [0.0, 0.0, 0.0]
            offset[axis] = step
            return _add_modifier(
                obj, "Forge" + action.title().replace("_", ""), "ARRAY",
                {"count": 4, "use_relative_offset": False,
                 "use_constant_offset": True,
                 "constant_offset_displace": tuple(offset)}) is not None
        if action == "SCREW":
            _object_mode(context)
            return _add_modifier(obj, "ForgeScrew", "SCREW",
                                 {"angle": 6.283185307179586,
                                  "screw_offset": 0.6,
                                  "iterations": 2}) is not None
        if action == "CAST_SPHERE":
            _object_mode(context)
            return _add_modifier(obj, "ForgeCast", "CAST",
                                 {"cast_type": "SPHERE",
                                  "factor": 0.65}) is not None
        if action == "WAVE":
            _object_mode(context)
            return _add_modifier(obj, "ForgeWave", "WAVE",
                                 {"height": 0.35, "width": 1.4,
                                  "narrowness": 1.6,
                                  "speed": 0.25}) is not None
        if action == "EDGE_SPLIT":
            _object_mode(context)
            return _add_modifier(obj, "ForgeEdgeSplit", "EDGE_SPLIT",
                                 {"split_angle": 0.5235987755982988}
                                 ) is not None
        if action == "WEIGHTED_NORMAL":
            _object_mode(context)
            return _add_modifier(obj, "ForgeWeightedNormal",
                                 "WEIGHTED_NORMAL",
                                 {"weight": 50}) is not None
        if action in ("DISPLACE", "CORRECTIVE_SMOOTH", "OCEAN", "EXPLODE"):
            _object_mode(context)
            kinds = {"DISPLACE": ("ForgeDisplace", "DISPLACE",
                                  {"strength": 0.18, "mid_level": 0.5}),
                     "CORRECTIVE_SMOOTH": ("ForgeCorrectiveSmooth",
                                           "CORRECTIVE_SMOOTH",
                                           {"factor": 0.7, "iterations": 8}),
                     "OCEAN": ("ForgeOcean", "OCEAN",
                               {"size": 1.2, "wave_scale": 0.6,
                                "depth": 60.0}),
                     "EXPLODE": ("ForgeExplode", "EXPLODE",
                                 {"protect": True})}
            name, mod_type, attrs = kinds[action]
            return _add_modifier(obj, name, mod_type, attrs) is not None
        if action in ("ROTATE_X_15", "ROTATE_Y_15", "MOVE_UP", "MOVE_DOWN",
                      "STRETCH_X", "FLATTEN_Z"):
            _object_mode(context)
            targets = _selected(context) or [obj]
            for target in targets:
                try:
                    if action == "ROTATE_X_15":
                        rot = list(target.rotation_euler)
                        rot[0] += math.radians(15)
                        target.rotation_euler = tuple(rot)
                    elif action == "ROTATE_Y_15":
                        rot = list(target.rotation_euler)
                        rot[1] += math.radians(15)
                        target.rotation_euler = tuple(rot)
                    elif action in ("MOVE_UP", "MOVE_DOWN"):
                        step = max(0.25, getattr(
                            target, "dimensions", (1, 1, 1))[2] * 0.35)
                        loc = list(target.location)
                        loc[2] += step if action == "MOVE_UP" else -step
                        target.location = tuple(loc)
                    elif action == "STRETCH_X":
                        scale = list(target.scale)
                        scale[0] *= 1.3
                        target.scale = tuple(scale)
                    else:  # FLATTEN_Z
                        scale = list(target.scale)
                        scale[2] *= 0.55
                        target.scale = tuple(scale)
                except Exception:
                    pass
            return True
        if action == "MIRROR_XY":
            _object_mode(context)
            return _add_modifier(obj, "ForgeMirrorXY", "MIRROR",
                                 {"use_axis": (True, True, False),
                                  "use_clip": True}) is not None
        if action == "ARRAY_GRID":
            _object_mode(context)
            dim = getattr(obj, "dimensions", (1, 1, 1))
            step_x = max(0.2, dim[0] * 1.35)
            step_y = max(0.2, dim[1] * 1.35)
            ok_x = _add_modifier(
                obj, "ForgeArrayGridX", "ARRAY",
                {"count": 3, "use_relative_offset": False,
                 "use_constant_offset": True,
                 "constant_offset_displace": (step_x, 0, 0)}) is not None
            ok_y = _add_modifier(
                obj, "ForgeArrayGridY", "ARRAY",
                {"count": 3, "use_relative_offset": False,
                 "use_constant_offset": True,
                 "constant_offset_displace": (0, step_y, 0)}) is not None
            return ok_x and ok_y
        if action in ("BUILD_MOD", "CLOTH_MOD", "SOFT_BODY", "SKIN_MOD",
                      "MASK_MOD", "LAPLACIAN_SMOOTH", "MULTIRES"):
            _object_mode(context)
            kinds = {"BUILD_MOD": ("ForgeBuild", "BUILD",
                                   {"frame_duration": 48}),
                     "CLOTH_MOD": ("ForgeCloth", "CLOTH", {}),
                     "SOFT_BODY": ("ForgeSoftBody", "SOFT_BODY", {}),
                     "SKIN_MOD": ("ForgeSkin", "SKIN", {}),
                     "MASK_MOD": ("ForgeMask", "MASK", {}),
                     "LAPLACIAN_SMOOTH": ("ForgeLaplacianSmooth",
                                          "LAPLACIANSMOOTH",
                                          {"iterations": 5}),
                     "MULTIRES": ("ForgeMultires", "MULTIRES", {})}
            name, mod_type, attrs = kinds[action]
            return _add_modifier(obj, name, mod_type, attrs) is not None
        if action in ("ROTATE_Z_45", "MOVE_LEFT", "MOVE_RIGHT",
                      "MOVE_FORWARD", "MOVE_BACK"):
            _object_mode(context)
            targets = _selected(context) or [obj]
            for target in targets:
                try:
                    if action == "ROTATE_Z_45":
                        rot = list(target.rotation_euler)
                        rot[2] += math.radians(45)
                        target.rotation_euler = tuple(rot)
                    else:
                        dim = getattr(target, "dimensions", (1, 1, 1))
                        step = max(0.3, max(dim) * 0.6)
                        loc = list(target.location)
                        if action == "MOVE_LEFT":
                            loc[0] -= step
                        elif action == "MOVE_RIGHT":
                            loc[0] += step
                        elif action == "MOVE_FORWARD":
                            loc[1] -= step
                        else:
                            loc[1] += step
                        target.location = tuple(loc)
                except Exception:
                    pass
            return True
        if action in ("MIRROR_XZ", "MIRROR_YZ", "ARRAY_6", "BEVEL_BIG",
                      "SOLIDIFY_THICK", "DECIMATE_LIGHT", "REMESH_FINE",
                      "SUBDIVIDE_2", "CAST_CUBE", "CAST_CYLINDER",
                      "SIMPLE_STRETCH", "SIMPLE_BEND_BIG", "WAVE_BIG",
                      "DISPLACE_STRONG", "OCEAN_BIG", "WIREFRAME_THICK"):
            _object_mode(context)
            dim = getattr(obj, "dimensions", (1, 1, 1))
            step = max(0.2, dim[0] * 1.35)
            kinds = {
                "MIRROR_XZ": ("ForgeMirrorXZ", "MIRROR",
                              {"use_axis": (True, False, True),
                               "use_clip": True}),
                "MIRROR_YZ": ("ForgeMirrorYZ", "MIRROR",
                              {"use_axis": (False, True, True),
                               "use_clip": True}),
                "ARRAY_6": ("ForgeArray6", "ARRAY",
                            {"count": 6, "use_relative_offset": False,
                             "use_constant_offset": True,
                             "constant_offset_displace": (step, 0, 0)}),
                "BEVEL_BIG": ("ForgeBevelBig", "BEVEL",
                              {"width": max(0.03, min(dim) * 0.10),
                               "segments": 4}),
                "SOLIDIFY_THICK": ("ForgeSolidifyThick", "SOLIDIFY",
                                   {"thickness": 0.16}),
                "DECIMATE_LIGHT": ("ForgeDecimateLight", "DECIMATE",
                                   {"ratio": 0.8}),
                "REMESH_FINE": ("ForgeRemeshFine", "REMESH",
                                {"mode": "VOXEL", "voxel_size": 0.045}),
                "SUBDIVIDE_2": ("ForgeSubdiv2", "SUBSURF",
                                {"levels": 2, "render_levels": 2}),
                "CAST_CUBE": ("ForgeCastCube", "CAST",
                              {"cast_type": "CUBOID", "factor": 0.65}),
                "CAST_CYLINDER": ("ForgeCastCylinder", "CAST",
                                  {"cast_type": "CYLINDER", "factor": 0.65}),
                "SIMPLE_STRETCH": ("ForgeStretch", "SIMPLE_DEFORM",
                                   {"deform_method": "STRETCH",
                                    "factor": 0.55}),
                "SIMPLE_BEND_BIG": ("ForgeBendBig", "SIMPLE_DEFORM",
                                    {"deform_method": "BEND", "angle": 1.35}),
                "WAVE_BIG": ("ForgeWaveBig", "WAVE",
                             {"height": 0.7, "width": 2.2,
                              "narrowness": 1.2, "speed": 0.35}),
                "DISPLACE_STRONG": ("ForgeDisplaceStrong", "DISPLACE",
                                    {"strength": 0.42, "mid_level": 0.5}),
                "OCEAN_BIG": ("ForgeOceanBig", "OCEAN",
                              {"size": 2.4, "wave_scale": 1.1,
                               "depth": 80.0}),
                "WIREFRAME_THICK": ("ForgeWireframeThick", "WIREFRAME",
                                    {"thickness": 0.06}),
            }
            name, mod_type, attrs = kinds[action]
            return _add_modifier(obj, name, mod_type, attrs) is not None
        if action in ("ROTATE_X_45", "ROTATE_Y_45", "ROTATE_Z_90",
                      "SCALE_150", "SCALE_50", "STRETCH_Y", "STRETCH_Z",
                      "FLATTEN_X"):
            _object_mode(context)
            targets = _selected(context) or [obj]
            for target in targets:
                try:
                    if action.startswith("ROTATE_"):
                        axis = "XYZ".index(action.split("_")[1])
                        rot = list(target.rotation_euler)
                        rot[axis] += math.radians(
                            90 if action == "ROTATE_Z_90" else 45)
                        target.rotation_euler = tuple(rot)
                    elif action in ("SCALE_150", "SCALE_50"):
                        factor = 1.5 if action == "SCALE_150" else 0.5
                        target.scale = tuple(v * factor
                                             for v in target.scale)
                    else:
                        scale = list(target.scale)
                        axis = {"STRETCH_Y": 1, "STRETCH_Z": 2,
                                "FLATTEN_X": 0}[action]
                        scale[axis] *= 0.55 if action == "FLATTEN_X" else 1.3
                        target.scale = tuple(scale)
                except Exception:
                    pass
            return True
        if action in ("CENTER_SCENE", "DROP_FLOOR"):
            _object_mode(context)
            loc = list(obj.location)
            if action == "CENTER_SCENE":
                loc[0] = 0.0
                loc[1] = 0.0
            # Lowest world-space bound-box corner sits on z=0.
            try:
                mw = obj.matrix_world
                min_z = min(mw[2][0] * c[0] + mw[2][1] * c[1] +
                            mw[2][2] * c[2] + mw[2][3]
                            for c in obj.bound_box)
                loc[2] -= min_z
            except Exception:
                loc[2] = getattr(obj, "dimensions", (0, 0, 0))[2] / 2
            obj.location = tuple(loc)
            return True
        if action == "ROTATE_15":
            _object_mode(context)
            targets = _selected(context) or [obj]
            for target in targets:
                try:
                    rot = list(target.rotation_euler)
                    rot[2] += math.radians(15)
                    target.rotation_euler = tuple(rot)
                except Exception:
                    pass
            return True
        if action == "APPLY_MODIFIERS":
            _object_mode(context)
            return _call_op("object.convert", target="MESH")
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
    "CREASE":  ("تجعيد", "builtin_brush.Crease",     "CREASE"),
    "BLOB":    ("كتلة",  "builtin_brush.Blob",        "BLOB"),
    "LAYER":   ("طبقة",  "builtin_brush.Layer",       "LAYER"),
    "SCRAPE":  ("كشط",   "builtin_brush.Scrape",      "SCRAPE"),
    "FILL":    ("ملء",   "builtin_brush.Fill",        "FILL"),
    "SNAKE_HOOK": ("خطاف سحب", "builtin_brush.Snake Hook", "SNAKE_HOOK"),
    "THUMB":   ("إبهام", "builtin_brush.Thumb",       "THUMB"),
    "POSE":    ("وضعية", "builtin_brush.Pose",        "POSE"),
    "NUDGE":   ("دفع",   "builtin_brush.Nudge",       "NUDGE"),
    "ROTATE":  ("تدوير نحت", "builtin_brush.Rotate", "ROTATE"),
    "ELASTIC": ("تشوه مرن", "builtin_brush.Elastic Deform",
                "ELASTIC_DEFORM"),
    "CLOTH":   ("قماش",  "builtin_brush.Cloth",       "CLOTH"),
    "MASK":    ("قناع حماية", "builtin_brush.Mask",  "MASK"),
    # v18 sculpt brushes
    "DRAW_SHARP": ("رسم حاد", "builtin_brush.Draw Sharp", "DRAW_SHARP"),
    "CLAY_THUMB": ("إبهام طين", "builtin_brush.Clay Thumb", "CLAY_THUMB"),
    "SLIDE_RELAX": ("إرخاء انزلاقي", "builtin_brush.Slide Relax",
                    "SLIDE_RELAX"),
    "SIMPLIFY": ("تبسيط نحت", "builtin_brush.Simplify", "SIMPLIFY"),
    # v18 sculpt brushes
    "MULTIPLANE_SCRAPE": ("كشط متعدد", "builtin_brush.Multiplane Scrape",
                          "MULTIPLANE_SCRAPE"),
    "BOUNDARY": ("حدود مرنة", "builtin_brush.Boundary", "BOUNDARY"),
    "PAINT_SCULPT": ("رسم على النحت", "builtin_brush.Paint", "PAINT"),
    "SMEAR": ("مسح لوني", "builtin_brush.Smear", "SMEAR"),
}

# Register every sculpt brush in Arabic search (existing keys kept).
for _kind, _spec in SCULPT_BRUSHES.items():
    _key = "sculpt_" + _kind.lower()
    if _key not in _TOOL_BY_KEY:
        _entry = (_key, "نحت: " + _spec[0], "BRUSH_DATA",
                  (_spec[0], "نحت", _kind.lower()))
        TOOL_CATALOG.append(_entry)
        _TOOL_BY_KEY[_key] = _entry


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


# v19 sculpt helper actions (symmetry/dyntopo/remesh/mask/face sets)
SCULPT_ACTIONS = [
    ("SYMMETRY_X", "تماثل يمين وشمال", "MOD_MIRROR",
     ("تماثل", "تناظر", "symmetry")),
    ("DYNTOPO", "تفاصيل ديناميكية", "MOD_MULTIRES",
     ("تفاصيل ديناميكية", "dyntopo")),
    ("VOXEL_REMESH", "إعادة شبكة فوكسل", "MOD_REMESH",
     ("فوكسل", "اعادة شبكة نحت", "voxel remesh")),
    ("MASK_CLEAR", "مسح قناع النحت", "BRUSH_DATA",
     ("مسح القناع", "mask clear")),
    ("MASK_INVERT", "عكس قناع النحت", "BRUSH_DATA",
     ("عكس القناع", "mask invert")),
    ("FACE_SETS", "مجموعات وجوه", "FACE_MAPS",
     ("مجموعات وجوه", "face sets")),
    ("DETAIL_FLOOD", "غمر التفاصيل", "MOD_MULTIRES",
     ("غمر التفاصيل", "detail flood")),
    ("BRUSH_RESET", "إعادة ضبط الفرشاة", "BRUSH_DATA",
     ("اعادة ضبط الفرشاة", "brush reset")),
    # v20 sculpt helper actions
    ("SYMMETRY_Y", "تماثل أمام وخلف", "MOD_MIRROR",
     ("تماثل امام", "symmetry y")),
    ("SYMMETRY_Z", "تماثل فوق وتحت", "MOD_MIRROR",
     ("تماثل فوق", "symmetry z")),
    ("MASK_FULL", "قناع كامل", "BRUSH_DATA", ("قناع كامل", "mask full")),
    ("FACE_SETS_ANGLE", "مجموعات وجوه بالزاوية", "FACE_MAPS",
     ("وجوه بالزاوية", "face sets angle")),
    ("REMESH_QUAD", "إعادة شبكة رباعية", "MOD_REMESH",
     ("شبكة رباعية", "quadriflow")),
    ("BRUSH_BIGGER", "فرشاة أكبر", "BRUSH_DATA",
     ("فرشاة اكبر", "brush bigger")),
    ("BRUSH_SMALLER", "فرشاة أصغر", "BRUSH_DATA",
     ("فرشاة اصغر", "brush smaller")),
    ("BRUSH_STRONGER", "فرشاة أقوى", "BRUSH_DATA",
     ("فرشاة اقوى", "brush stronger")),
    ("BRUSH_SOFTER", "فرشاة أخف", "BRUSH_DATA",
     ("فرشاة اخف", "brush softer")),
    ("DETAIL_SAMPLE", "قياس تفاصيل النحت", "MOD_MULTIRES",
     ("قياس التفاصيل", "detail sample")),
    ("CENTER_VIEW", "توسيط المجسّم", "FULLSCREEN_ENTER",
     ("توسيط المجسم", "center view")),
    ("UNDO_SCULPT", "تراجع النحت", "LOOP_BACK",
     ("تراجع النحت", "undo sculpt")),
    ("REDO_SCULPT", "إعادة النحت", "LOOP_FORWARDS",
     ("اعادة النحت", "redo sculpt")),
    ("SYMMETRY_ALL", "تماثل ثلاثي كامل", "MOD_MIRROR",
     ("تماثل ثلاثي", "symmetry all")),
]


def sculpt_action(context, action, report=None):
    """One-tap sculpt helpers; every core call is guarded."""
    obj = _need_mesh(context, report)
    if obj is None:
        return False
    try:
        if action == "BRUSH_RESET":
            _state["brush_size"] = 90
            _state["brush_strength"] = 0.5
            _set(context.scene, "forge3d_brush_size", 90)
            _set(context.scene, "forge3d_brush_strength", 0.5)
            apply_brush_settings(context)
            _save_config()
            if report:
                report({"INFO"}, A("أُعيد ضبط الفرشاة"))
            return True
        if getattr(obj, "mode", "OBJECT") != "SCULPT":
            _call_op("object.mode_set", mode="SCULPT")
        if action == "SYMMETRY_X":
            sculpt = context.tool_settings.sculpt
            current = bool(getattr(sculpt, "use_symmetry_x", False))
            ok = _set(sculpt, "use_symmetry_x", not current)
            if report:
                report({"INFO"}, A("التماثل يعمل") if not current
                       else A("أُوقف التماثل"))
            return ok
        if action == "DYNTOPO":
            return _call_op("sculpt.dynamic_topology_toggle")
        if action == "VOXEL_REMESH":
            _object_mode(context)
            ok = _call_op("object.voxel_remesh")
            _call_op("object.mode_set", mode="SCULPT")
            return ok
        if action == "MASK_CLEAR":
            return _call_op("paint.mask_flood_fill", mode="VALUE",
                            value=0.0)
        if action == "MASK_INVERT":
            return _call_op("paint.mask_flood_fill", mode="INVERT")
        if action == "FACE_SETS":
            return _call_op("sculpt.face_sets_create",
                            mode="LOOSE_PARTS")
        if action == "DETAIL_FLOOD":
            return _call_op("sculpt.detail_flood_fill")
        if action in ("SYMMETRY_Y", "SYMMETRY_Z", "SYMMETRY_ALL"):
            sculpt = context.tool_settings.sculpt
            axes = {"SYMMETRY_Y": ("use_symmetry_y",),
                    "SYMMETRY_Z": ("use_symmetry_z",),
                    "SYMMETRY_ALL": ("use_symmetry_x", "use_symmetry_y",
                                     "use_symmetry_z")}[action]
            ok = True
            for attr in axes:
                current = bool(getattr(sculpt, attr, False))
                ok = _set(sculpt, attr, not current) and ok
            if report:
                report({"INFO"}, A("بدّل التماثل"))
            return ok
        if action == "MASK_FULL":
            return _call_op("paint.mask_flood_fill", mode="VALUE", value=1.0)
        if action == "FACE_SETS_ANGLE":
            return _call_op("sculpt.face_sets_create", mode="FACE_SETS") or \
                _call_op("sculpt.face_sets_create", mode="LOOSE_PARTS")
        if action == "REMESH_QUAD":
            _object_mode(context)
            ok = _call_op("object.quadriflow_remesh") or \
                _call_op("object.voxel_remesh")
            _call_op("object.mode_set", mode="SCULPT")
            return ok
        if action in ("BRUSH_BIGGER", "BRUSH_SMALLER", "BRUSH_STRONGER",
                      "BRUSH_SOFTER"):
            if action == "BRUSH_BIGGER":
                _state["brush_size"] = min(400, int(_state["brush_size"]) + 25)
            elif action == "BRUSH_SMALLER":
                _state["brush_size"] = max(10, int(_state["brush_size"]) - 25)
            elif action == "BRUSH_STRONGER":
                _state["brush_strength"] = min(
                    1.0, float(_state["brush_strength"]) + 0.15)
            else:
                _state["brush_strength"] = max(
                    0.05, float(_state["brush_strength"]) - 0.15)
            _set(context.scene, "forge3d_brush_size",
                 int(_state["brush_size"]))
            _set(context.scene, "forge3d_brush_strength",
                 float(_state["brush_strength"]))
            apply_brush_settings(context)
            _save_config()
            if report:
                report({"INFO"}, A("حجم الفرشاة") + ": %d" %
                       int(_state["brush_size"]))
            return True
        if action == "DETAIL_SAMPLE":
            return _call_op("sculpt.sample_detail_size") or \
                _call_op("sculpt.detail_flood_fill")
        if action == "CENTER_VIEW":
            return _view_op(context, "view3d.view_selected") or \
                _view_op(context, "view3d.view_all")
        if action == "UNDO_SCULPT":
            return _call_op("ed.undo")
        if action == "REDO_SCULPT":
            return _call_op("ed.redo")
    except Exception as exc:
        print("Forge Tools: sculpt_action %s skipped: %s" % (action, exc))
        if report:
            report({"WARNING"}, str(exc))
    return False


# Register sculpt helper actions in Arabic search.
for _action, _label, _icon, _kw in SCULPT_ACTIONS:
    _entry = ("sculptaction_" + _action.lower(), "نحت: " + _label, _icon,
              tuple(_kw) + (_label,))
    if _entry[0] not in _TOOL_BY_KEY:
        TOOL_CATALOG.append(_entry)
        _TOOL_BY_KEY[_entry[0]] = _entry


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
    """One-tap export in 13 formats/variants. Returns path or ''."""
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
        elif kind == "STL":
            path = _unique_path(folder, base, ".stl")
            ok = _call_op("wm.stl_export", filepath=path) or \
                _call_op("export_mesh.stl", filepath=path)
        elif kind == "FBX":
            path = _unique_path(folder, base, ".fbx")
            ok = _call_op("export_scene.fbx", filepath=path)
        elif kind == "PLY":
            path = _unique_path(folder, base, ".ply")
            ok = _call_op("wm.ply_export", filepath=path) or \
                _call_op("export_mesh.ply", filepath=path)
        elif kind == "GLTF":
            path = _unique_path(folder, base, ".gltf")
            ok = _call_op("export_scene.gltf", filepath=path,
                          export_format="GLTF_SEPARATE")
        elif kind == "ABC":
            path = _unique_path(folder, base, ".abc")
            ok = _call_op("wm.alembic_export", filepath=path)
        elif kind == "X3D":
            path = _unique_path(folder, base, ".x3d")
            ok = _call_op("export_scene.x3d", filepath=path) or \
                _call_op("wm.x3d_export", filepath=path)
        elif kind == "DAE":
            path = _unique_path(folder, base, ".dae")
            ok = _call_op("wm.collada_export", filepath=path) or \
                _call_op("export_scene.dae", filepath=path)
        elif kind == "BVH":
            path = _unique_path(folder, base, ".bvh")
            ok = _call_op("export_anim.bvh", filepath=path) or \
                _call_op("wm.bvh_export", filepath=path)
        elif kind == "GLB_SELECTED":
            path = _unique_path(folder, base + "-selected", ".glb")
            ok = _call_op("export_scene.gltf", filepath=path,
                          export_format="GLB", use_selection=True) or \
                _call_op("export_scene.gltf", filepath=path,
                         export_format="GLB")
        elif kind == "OBJ_SELECTED":
            path = _unique_path(folder, base + "-selected", ".obj")
            ok = _call_op("wm.obj_export", filepath=path,
                          export_selected_objects=True) or \
                _call_op("wm.obj_export", filepath=path)
        elif kind == "USD":
            path = _unique_path(folder, base, ".usdc")
            ok = _call_op("wm.usd_export", filepath=path)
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


RENDER_QUALITIES = {
    "DRAFT": ("مسودة", 8, 35),
    "FAST": ("سريع", 16, 50),
    "BALANCED": ("متوازن", 32, 75),
    "HIGH": ("جودة عالية", 64, 100),
    "ULTRA": ("فائقة", 128, 100),
    "POSTER": ("ملصق كبير", 192, 125),
    # v19 render qualities
    "CINEMA": ("سينمائي", 96, 100),
    "PRINT": ("طباعة كبيرة", 160, 150),
    "SOCIAL": ("سوشيال سريع", 40, 85),
    "STORY": ("قصة عمودية", 48, 75),
    # v20 render qualities (label, samples, percent, res_x, res_y)
    "SQUARE": ("مربع", 64, 100, 1080, 1080),
    "VERTICAL": ("عمودي كامل", 64, 100, 1080, 1920),
    "WIDE": ("واسع", 64, 100, 1920, 1080),
    "THUMBNAIL": ("مصغرة سريعة", 16, 100, 640, 360),
    "WALLPAPER": ("خلفية هاتف", 96, 100, 1440, 2560),
    "ULTRAWIDE": ("فائق العرض", 96, 100, 2560, 1080),
    "PORTRAIT": ("بورتريه", 80, 100, 1200, 1500),
    "LANDSCAPE": ("أفقي", 80, 100, 1600, 1200),
}


def quick_render(context, report=None, quality="BALANCED"):
    """One-tap render at a chosen quality (samples + resolution %)."""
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
        _spec = RENDER_QUALITIES.get(quality, RENDER_QUALITIES["BALANCED"])
        _label, samples, percent = _spec[0], _spec[1], _spec[2]
        if len(_spec) >= 5:
            _set(scene.render, "resolution_x", _spec[3])
            _set(scene.render, "resolution_y", _spec[4])
        eevee = getattr(scene, "eevee", None)
        _set(eevee, "taa_render_samples", samples)
        _set(scene.render, "resolution_percentage", percent)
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
                     emission=None, emission_strength=3.0, alpha=1.0):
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
                bsdf.inputs["Emission Strength"].default_value = \
                    emission_strength
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 1.0:
        try:
            mat.surface_render_method = "DITHERED"
        except Exception:
            pass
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


# ------------------------------------------------ preset appliers
def _aim_euler(pos, target):
    """Euler (XYZ) aiming a camera/light -Z axis at target."""
    dx, dy, dz = (target[0] - pos[0], target[1] - pos[1],
                  target[2] - pos[2])
    return (math.atan2(math.hypot(dx, dy), -dz), 0.0,
            math.atan2(-dx, dy))


def _target_center(context):
    """Centre + radius of the selection (or active object, or origin)."""
    objs = [o for o in _selected(context)
            if getattr(o, "type", "") in ("MESH", "FONT", "CURVE")]
    if not objs and _active(context) is not None:
        objs = [_active(context)]
    if not objs:
        return (0.0, 0.0, 1.0), 2.0
    xs, ys, zs = [], [], []
    for obj in objs:
        try:
            loc, dim = obj.location, obj.dimensions
            xs += [loc[0] - dim[0] / 2, loc[0] + dim[0] / 2]
            ys += [loc[1] - dim[1] / 2, loc[1] + dim[1] / 2]
            zs += [loc[2] - dim[2] / 2, loc[2] + dim[2] / 2]
        except Exception:
            pass
    if not xs:
        return (0.0, 0.0, 1.0), 2.0
    center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
              (min(zs) + max(zs)) / 2)
    radius = max(0.6, max(max(xs) - min(xs), max(ys) - min(ys),
                          max(zs) - min(zs)) / 2)
    return center, radius


def apply_material_preset(context, kind, report=None):
    spec = MATERIAL_PRESETS.get(kind)
    if spec is None:
        return False
    label, color, metallic, roughness, emission, strength, alpha = spec
    if _active(context) is None:
        if report:
            report({"WARNING"}, A("اختر مجسّمًا أولًا"))
        return False
    ok = _simple_material(context, "Forge " + label, color, metallic,
                          roughness, emission=emission,
                          emission_strength=strength, alpha=alpha)
    if ok and report:
        report({"INFO"}, A("طُبّقت خامة") + ": " + A(label))
    return ok


def apply_lighting_preset(context, kind, report=None):
    """Add a ready lighting rig + world; never deletes existing lights."""
    spec = LIGHTING_PRESETS.get(kind)
    if spec is None:
        return False
    label, world, lights = spec
    _object_mode(context)
    made = 0
    for ltype, pos, target, energy, color, size in lights:
        try:
            data = bpy.data.lights.new(A("إضاءة") + " " + A(label), ltype)
            data.energy = energy
            data.color = color
            if ltype == "AREA":
                data.shape = "RECTANGLE"
                data.size = size
                data.size_y = size * 0.65
            elif ltype == "SUN":
                data.angle = 0.6
            elif ltype == "SPOT":
                data.spot_size = 0.85
                data.spot_blend = 0.45
            obj = bpy.data.objects.new(A("إضاءة") + " " + A(label), data)
            obj.location = pos
            obj.rotation_euler = _aim_euler(pos, target)
            context.scene.collection.objects.link(obj)
            made += 1
        except Exception as exc:
            print("Forge Tools: lighting preset light skipped:", exc)
    try:
        scene = context.scene
        if scene.world is None:
            scene.world = bpy.data.worlds.new(A("عالم المشهد"))
        scene.world.use_nodes = True
        bg = scene.world.node_tree.nodes.get("Background")
        if bg is not None:
            bg.inputs[0].default_value = (*world[0], 1.0)
            bg.inputs[1].default_value = world[1]
    except Exception as exc:
        print("Forge Tools: lighting preset world skipped:", exc)
    if made and report:
        report({"INFO"}, A("طُبّقت إضاءة") + ": " + A(label))
    return made > 0


def apply_camera_preset(context, kind, report=None):
    """Create/aim a ready camera around the selection, one tap."""
    spec = CAMERA_PRESETS.get(kind)
    if spec is None:
        return False
    label, direction, factor, lens, ortho = spec
    center, radius = _target_center(context)
    norm = math.sqrt(sum(v * v for v in direction)) or 1.0
    dist = max(2.2, radius * factor)
    pos = tuple(center[i] + direction[i] / norm * dist for i in range(3))
    try:
        data = bpy.data.cameras.new(A("كاميرا") + " " + A(label))
        data.lens = lens
        data.type = "ORTHO" if ortho else "PERSP"
        if ortho:
            data.ortho_scale = max(2.0, radius * 3.2)
        obj = bpy.data.objects.new(A("كاميرا") + " " + A(label), data)
        obj.location = pos
        obj.rotation_euler = _aim_euler(pos, center)
        context.scene.collection.objects.link(obj)
        context.scene.camera = obj
        for other in bpy.data.objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
    except Exception as exc:
        print("Forge Tools: camera preset skipped:", exc)
        if report:
            report({"WARNING"}, A("تعذّر إنشاء الكاميرا"))
        return False
    if report:
        report({"INFO"}, A("كاميرا جاهزة") + ": " + A(label))
    return True


def _keyframe(obj, path, frame, index=-1):
    try:
        if index >= 0:
            obj.keyframe_insert(data_path=path, index=index, frame=frame)
        else:
            obj.keyframe_insert(data_path=path, frame=frame)
        return True
    except Exception:
        return False


def _set_interpolation(obj, mode="BEZIER"):
    """Best-effort keyframe interpolation across action API versions."""
    try:
        action = obj.animation_data.action
        fcurves = getattr(action, "fcurves", None)
        if fcurves is None:
            layer = action.layers[0]
            strip = layer.strips[0]
            fcurves = strip.channelbag.fcurves
        for curve in fcurves:
            for point in curve.keyframe_points:
                point.interpolation = mode
    except Exception:
        pass


def apply_animation_preset(context, kind, report=None):
    """Ready 4-second animation on the active object (or camera)."""
    spec = ANIMATION_PRESETS.get(kind)
    if spec is None:
        return False
    label = spec[0]
    scene = context.scene
    frames = 96
    try:
        scene.frame_start = 1
        scene.frame_end = frames + 1
        scene.render.fps = 24
    except Exception:
        pass
    if kind in ("ORBIT_CAMERA", "ZOOM_CAMERA", "CAMERA_PAN",
                "CAMERA_RISE", "CAMERA_ORBIT_FAST", "CAMERA_DOLLY_ZOOM",
                "CAMERA_TILT"):
        cam = getattr(scene, "camera", None)
        if cam is None:
            if not apply_camera_preset(context, "THREE_QUARTER"):
                return False
            cam = scene.camera
        center, radius = _target_center(context)
        start = tuple(cam.location)
        if kind == "CAMERA_TILT":
            for frame, tilt in ((1, -0.22), (frames // 2 + 1, 0.22),
                                (frames + 1, -0.22)):
                cam.location = start
                rot = list(_aim_euler(start, center))
                rot[2] += tilt
                cam.rotation_euler = tuple(rot)
                _keyframe(cam, "location", frame)
                _keyframe(cam, "rotation_euler", frame)
            cam.location = start
            _set_interpolation(cam, "BEZIER")
        elif kind in ("CAMERA_PAN", "CAMERA_RISE"):
            if kind == "CAMERA_PAN":
                end = (start[0] + radius * 2.2, start[1], start[2])
            else:
                end = (start[0], start[1], start[2] + radius * 1.8)
            for frame, pos in ((1, start), (frames + 1, end)):
                cam.location = pos
                cam.rotation_euler = _aim_euler(pos, center)
                _keyframe(cam, "location", frame)
                _keyframe(cam, "rotation_euler", frame)
            cam.location = start
            _set_interpolation(cam, "BEZIER")
        elif kind in ("ZOOM_CAMERA", "CAMERA_DOLLY_ZOOM"):
            near = tuple(center[i] + (start[i] - center[i]) * 0.45
                         for i in range(3))
            for frame, pos in ((1, start), (frames + 1, near)):
                cam.location = pos
                cam.rotation_euler = _aim_euler(pos, center)
                _keyframe(cam, "location", frame)
                _keyframe(cam, "rotation_euler", frame)
        else:
            dist = max(2.4, radius * 3.4)
            height = center[2] + radius * 1.1
            turns = 2 if kind == "CAMERA_ORBIT_FAST" else 1
            for step in range(9):
                angle = -math.pi / 2 + step * math.pi / 4 * turns
                pos = (center[0] + dist * math.cos(angle),
                       center[1] + dist * math.sin(angle), height)
                frame = 1 + step * frames // 8
                cam.location = pos
                cam.rotation_euler = _aim_euler(pos, center)
                _keyframe(cam, "location", frame)
                _keyframe(cam, "rotation_euler", frame)
        cam.location = start
        _set_interpolation(cam, "LINEAR" if kind in (
            "ORBIT_CAMERA", "CAMERA_ORBIT_FAST") else "BEZIER")
    else:
        obj = _active(context)
        if obj is None:
            if report:
                report({"WARNING"}, A("اختر مجسّمًا أولًا"))
            return False
        _object_mode(context)
        try:
            if getattr(obj, "rotation_mode", "XYZ") == "QUATERNION":
                obj.rotation_euler = obj.rotation_quaternion.to_euler()
                obj.rotation_mode = "XYZ"
        except Exception:
            pass
        loc = tuple(obj.location)
        rot = tuple(obj.rotation_euler)
        scale = tuple(obj.scale)
        size = max(0.35, max(getattr(obj, "dimensions", (1, 1, 1))) * 0.35)

        def pose(frame, dloc=(0, 0, 0), drot=(0, 0, 0), sfactor=1.0):
            obj.location = tuple(loc[i] + dloc[i] for i in range(3))
            obj.rotation_euler = tuple(rot[i] + drot[i] for i in range(3))
            obj.scale = tuple(v * sfactor for v in scale)
            _keyframe(obj, "location", frame)
            _keyframe(obj, "rotation_euler", frame)
            _keyframe(obj, "scale", frame)

        if kind == "SPIN":
            pose(1)
            pose(frames + 1, drot=(0, 0, 2 * math.pi))
            _set_interpolation(obj, "LINEAR")
        elif kind == "SPIN_REVERSE":
            pose(1)
            pose(frames + 1, drot=(0, 0, -2 * math.pi))
            _set_interpolation(obj, "LINEAR")
        elif kind == "FLIP":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, 0, size * 1.6),
                 drot=(math.pi, 0, 0))
            pose(frames + 1, drot=(2 * math.pi, 0, 0))
        elif kind == "PENDULUM":
            pose(1, drot=(-0.45, 0, 0))
            pose(frames // 2 + 1, drot=(0.45, 0, 0))
            pose(frames + 1, drot=(-0.45, 0, 0))
        elif kind == "FLOAT_PULSE":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, 0, size * 0.8), sfactor=1.16)
            pose(frames + 1)
        elif kind == "CIRCLE_SLIDE":
            for step in range(9):
                angle = step * math.pi / 4
                pose(1 + step * frames // 8,
                     dloc=(size * 1.3 * math.sin(angle),
                           size * 1.3 * (1 - math.cos(angle)), 0))
            _set_interpolation(obj, "LINEAR")
        elif kind == "GROW_IN":
            pose(1, sfactor=0.15)
            pose(frames * 3 // 4 + 1, sfactor=1.08)
            pose(frames + 1)
        elif kind == "SPIRAL_UP":
            for step in range(9):
                angle = step * math.pi / 2
                pose(1 + step * frames // 8,
                     dloc=(size * 0.8 * math.cos(angle),
                           size * 0.8 * math.sin(angle),
                           size * 1.8 * step / 8),
                     drot=(0, 0, angle))
            pose(frames + 1)
        elif kind == "WIGGLE":
            for step in range(9):
                sign = 1 if step % 2 else -1
                pose(1 + step * frames // 8,
                     drot=(0.14 * sign, 0, 0.20 * sign),
                     sfactor=1.0 + 0.05 * sign)
            pose(frames + 1)
        elif kind == "HEARTBEAT":
            for frame, sf in ((1, 1.0), (13, 1.22), (25, 1.0), (37, 1.16),
                              (49, 1.0), (73, 1.22), (85, 1.0), (97, 1.0)):
                pose(frame, sfactor=sf)
        elif kind == "SWING_Y":
            pose(1, dloc=(-size * 1.2, 0, size * 0.7), drot=(0, -0.35, 0))
            pose(frames // 2 + 1, dloc=(size * 1.2, 0, size * 0.7),
                 drot=(0, 0.35, 0))
            pose(frames + 1, dloc=(-size * 1.2, 0, size * 0.7),
                 drot=(0, -0.35, 0))
        elif kind == "ORBIT_OBJECT":
            for step in range(9):
                angle = step * math.pi / 4
                pose(1 + step * frames // 8,
                     dloc=(size * 1.7 * math.sin(angle),
                           size * 1.7 * (1 - math.cos(angle)),
                           size * 0.35 * math.sin(angle * 2)),
                     drot=(0, 0, angle))
            _set_interpolation(obj, "LINEAR")
        elif kind == "DIVE":
            pose(1, dloc=(0, 0, size * 1.4), drot=(0.5, 0, 0))
            pose(frames // 2 + 1, dloc=(size * 0.8, 0, -size * 0.2),
                 drot=(-0.45, 0, 0))
            pose(frames + 1, dloc=(0, 0, size * 1.4), drot=(0.5, 0, 0))
        elif kind == "WAVE_RIDE":
            for step in range(9):
                phase = step * math.pi / 4
                pose(1 + step * frames // 8,
                     dloc=(size * 1.5 * math.sin(phase), 0,
                           size * 0.65 * abs(math.sin(phase))),
                     drot=(0, 0.30 * math.cos(phase), 0))
        elif kind == "TWIST_SPIN":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, 0, size * 0.9),
                 drot=(0.6, 0.6, math.pi), sfactor=0.85)
            pose(frames + 1, drot=(0, 0, 2 * math.pi))
            _set_interpolation(obj, "LINEAR")
        elif kind == "ROLL_X":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, -size * 2.2, 0),
                 drot=(-math.pi, 0, 0))
            pose(frames + 1, dloc=(0, -size * 4.4, 0),
                 drot=(-2 * math.pi, 0, 0))
            _set_interpolation(obj, "LINEAR")
        elif kind == "ROLL_Y":
            pose(1)
            pose(frames // 2 + 1, dloc=(size * 2.2, 0, 0),
                 drot=(0, math.pi, 0))
            pose(frames + 1, dloc=(size * 4.4, 0, 0),
                 drot=(0, 2 * math.pi, 0))
            _set_interpolation(obj, "LINEAR")
        elif kind == "HOP_SPIN":
            pose(1)
            pose(frames // 4 + 1, dloc=(0, 0, size * 1.3),
                 drot=(0, 0, math.pi / 2))
            pose(frames // 2 + 1, drot=(0, 0, math.pi))
            pose(3 * frames // 4 + 1, dloc=(0, 0, size * 1.3),
                 drot=(0, 0, 3 * math.pi / 2))
            pose(frames + 1, drot=(0, 0, 2 * math.pi))
        elif kind == "FIGURE_EIGHT":
            for step in range(17):
                phase = step * math.pi / 8
                pose(1 + step * frames // 16,
                     dloc=(size * 1.6 * math.sin(phase),
                           size * 0.9 * math.sin(phase * 2),
                           size * 0.35 * abs(math.sin(phase))))
            _set_interpolation(obj, "LINEAR")
        elif kind == "ZIGZAG":
            for step in range(9):
                pose(1 + step * frames // 8,
                     dloc=(size * (step - 4) * 0.55,
                           size * (0.8 if step % 2 else -0.8), 0),
                     drot=(0, 0, 0.18 if step % 2 else -0.18))
        elif kind == "DROP_BOUNCE":
            for frame, dz, sf in ((1, size * 2.6, 1.0), (25, 0, 0.82),
                                  (41, size * 1.1, 1.0), (57, 0, 0.88),
                                  (73, size * 0.45, 1.0), (97, 0, 0.95)):
                pose(frame, dloc=(0, 0, dz), sfactor=sf)
        elif kind == "TORNADO":
            for step in range(13):
                angle = step * math.pi / 2
                pose(1 + step * frames // 12,
                     dloc=(size * 0.55 * math.cos(angle),
                           size * 0.55 * math.sin(angle),
                           size * 1.5 * math.sin(step * math.pi / 12)),
                     drot=(0, 0, angle), sfactor=1.0 + 0.12 * math.sin(
                         step * math.pi / 12))
            _set_interpolation(obj, "LINEAR")
        elif kind == "FLOAT_ROTATE":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, 0, size * 0.9),
                 drot=(0.25, 0, math.pi))
            pose(frames + 1, drot=(0, 0, 2 * math.pi))
        elif kind == "PULSE_SPIN":
            pose(1)
            pose(frames // 2 + 1, drot=(0, 0, math.pi), sfactor=1.28)
            pose(frames + 1, drot=(0, 0, 2 * math.pi))
        elif kind == "SLIDE_Y":
            pose(1, dloc=(0, -size * 1.6, 0))
            pose(frames // 2 + 1, dloc=(0, size * 1.6, 0))
            pose(frames + 1, dloc=(0, -size * 1.6, 0))
        elif kind == "NINJA_JUMP":
            pose(1)
            pose(frames // 4 + 1, dloc=(size * 1.4, 0, size * 1.7),
                 drot=(0, 0, math.pi))
            pose(frames // 2 + 1, dloc=(size * 2.8, 0, 0),
                 drot=(0, 0, 2 * math.pi))
            pose(3 * frames // 4 + 1, dloc=(size * 1.4, 0, size * 1.7),
                 drot=(0, 0, 3 * math.pi))
            pose(frames + 1, drot=(0, 0, 4 * math.pi))
        elif kind == "ROBOT_DANCE":
            for step in range(13):
                sign = 1 if step % 2 else -1
                pose(1 + step * frames // 12,
                     dloc=(size * 0.35 * sign, 0, size * 0.22),
                     drot=(0.12 * sign, 0, 0.30 * sign))
            pose(frames + 1)
        elif kind == "BALLOON_FLOAT":
            for step in range(9):
                phase = step * math.pi / 4
                pose(1 + step * frames // 8,
                     dloc=(size * 0.7 * math.sin(phase), 0,
                           size * (0.9 + 0.55 * math.sin(phase))),
                     drot=(0.10 * math.sin(phase), 0,
                           0.14 * math.cos(phase)))
        elif kind == "ROCKET_LAUNCH":
            pose(1, dloc=(0, 0, -size * 0.2), sfactor=0.96)
            pose(frames // 6 + 1, sfactor=1.0)
            pose(frames // 2 + 1, dloc=(size * 0.4, 0, size * 2.6),
                 drot=(0.18, 0, 0))
            pose(frames + 1, dloc=(size * 1.1, 0, size * 5.2),
                 drot=(0.35, 0, 0), sfactor=0.82)
        elif kind == "SURF_SPIN":
            for step in range(13):
                phase = step * math.pi / 6
                pose(1 + step * frames // 12,
                     dloc=(size * 1.5 * math.sin(phase), 0,
                           size * 0.55 * abs(math.sin(phase))),
                     drot=(0.25 * math.cos(phase), 0, phase))
            _set_interpolation(obj, "LINEAR")
        elif kind == "BUTTERFLY_FLUTTER":
            for step in range(17):
                phase = step * math.pi / 4
                pose(1 + step * frames // 16,
                     dloc=(size * 0.9 * math.sin(phase * 0.5),
                           size * 0.5 * math.cos(phase * 0.5),
                           size * (0.8 + 0.35 * abs(math.sin(phase)))),
                     drot=(0.30 * math.sin(phase), 0,
                           0.22 * math.cos(phase * 0.5)))
        elif kind == "CAT_POUNCE":
            pose(1, dloc=(0, size * 1.2, 0), drot=(0.35, 0, 0), sfactor=0.92)
            pose(frames // 3 + 1, dloc=(0, size * 0.7, size * 0.25),
                 drot=(0.2, 0, 0), sfactor=0.9)
            pose(frames // 2 + 1, dloc=(0, -size * 1.5, size * 1.25),
                 drot=(-0.45, 0, 0))
            pose(3 * frames // 4 + 1, dloc=(0, -size * 2.2, 0),
                 drot=(-0.1, 0, 0), sfactor=0.94)
            pose(frames + 1)
        elif kind == "ELEPHANT_STOMP":
            for frame, dz, sf in ((1, 0, 1.0), (13, size * 0.4, 1.04),
                                  (25, 0, 0.9), (37, size * 0.4, 1.04),
                                  (49, 0, 0.9), (73, size * 0.4, 1.04),
                                  (97, 0, 1.0)):
                pose(frame, dloc=(0, 0, dz), sfactor=sf)
        elif kind == "DRAGON_FLAP":
            for step in range(13):
                phase = step * math.pi / 3
                pose(1 + step * frames // 12,
                     dloc=(size * 0.8 * math.sin(phase * 0.5), 0,
                           size * (1.0 + 0.5 * abs(math.sin(phase)))),
                     drot=(0.28 * math.sin(phase), 0,
                           0.35 * math.sin(phase * 0.5)))
        elif kind == "SPIN_SLOW":
            pose(1)
            pose(frames + 1, drot=(0, 0, math.pi))
            _set_interpolation(obj, "LINEAR")
        elif kind == "SPIN_DOUBLE":
            pose(1)
            pose(frames + 1, drot=(0, 0, 4 * math.pi))
            _set_interpolation(obj, "LINEAR")
        elif kind == "BOUNCE_HIGH":
            for frame, dz, sf in ((1, 0, 0.85), (25, size * 2.3, 1.02),
                                  (49, 0, 0.85), (73, size * 2.3, 1.02),
                                  (97, 0, 0.85)):
                pose(frame, dloc=(0, 0, dz), sfactor=sf)
        elif kind == "SWAY_BIG":
            pose(1, drot=(0, 0, -0.62))
            pose(frames // 2 + 1, drot=(0, 0, 0.62))
            pose(frames + 1, drot=(0, 0, -0.62))
        elif kind == "PULSE_FAST":
            for frame in range(1, frames + 2, 12):
                pose(frame, sfactor=1.24 if (frame // 12) % 2 else 1.0)
            pose(frames + 1)
        elif kind == "SLIDE_DIAGONAL":
            pose(1, dloc=(-size * 1.5, size * 1.5, 0))
            pose(frames // 2 + 1, dloc=(size * 1.5, -size * 1.5,
                                         size * 0.5))
            pose(frames + 1, dloc=(-size * 1.5, size * 1.5, 0))
        elif kind == "BOB":
            pose(1)
            pose(frames // 2 + 1, dloc=(0, 0, size * 0.7))
            pose(frames + 1)
        elif kind == "BOUNCE":
            for frame, dz, sf in ((1, 0, 0.88), (25, size * 1.15, 1.0),
                                  (49, 0, 0.88), (73, size * 1.15, 1.0),
                                  (97, 0, 0.88)):
                pose(frame, dloc=(0, 0, dz), sfactor=sf)
        elif kind == "SWAY":
            pose(1, drot=(0, 0, -0.28))
            pose(frames // 2 + 1, drot=(0, 0, 0.28))
            pose(frames + 1, drot=(0, 0, -0.28))
        elif kind == "PULSE":
            pose(1)
            pose(frames // 2 + 1, sfactor=1.22)
            pose(frames + 1)
        elif kind == "SLIDE_X":
            pose(1, dloc=(-size * 1.6, 0, 0))
            pose(frames // 2 + 1, dloc=(size * 1.6, 0, 0))
            pose(frames + 1, dloc=(-size * 1.6, 0, 0))
        elif kind == "RISE":
            pose(1)
            pose(frames * 3 // 4 + 1, dloc=(0, 0, size * 2.2),
                 drot=(0, 0, math.pi))
            pose(frames + 1)
        elif kind == "SHAKE":
            for step in range(13):
                offset = size * 0.14 * (1 if step % 2 else -1)
                pose(1 + step * 8, dloc=(offset, 0, 0),
                     drot=(0, 0, 0.05 * (1 if step % 2 else -1)))
            pose(frames + 1)
        obj.location, obj.rotation_euler, obj.scale = loc, rot, scale
    try:
        scene.frame_set(1)
    except Exception:
        pass
    if report:
        report({"INFO"}, A("حركة جاهزة") + ": " + A(label) + " — " +
               A("اضغط تشغيل"))
    return True


def apply_paint_color(context, kind, report=None):
    """One-tap vertex-colour fill + set paint brushes to the colour."""
    spec = PAINT_COLORS.get(kind)
    if spec is None:
        return False
    label, color = spec
    obj = _need_mesh(context, report)
    if obj is None:
        return False
    _state["paint_color"] = kind
    ok = False
    try:
        mesh = obj.data
        layer = None
        attrs = getattr(mesh, "color_attributes", None)
        if attrs is not None:
            layer = attrs.get("ForgePaint") or attrs.new(
                name="ForgePaint", type="FLOAT_COLOR", domain="CORNER")
            attrs.active_color = layer
            for item in layer.data:
                item.color = (*color, 1.0)
            ok = True
        elif getattr(mesh, "vertex_colors", None) is not None:
            layer = mesh.vertex_colors.get("ForgePaint") or \
                mesh.vertex_colors.new(name="ForgePaint")
            for item in layer.data:
                item.color = (*color, 1.0)
            ok = True
    except Exception as exc:
        print("Forge Tools: paint fill skipped:", exc)
    # Point every paint brush at the same colour for hand painting.
    try:
        settings = context.tool_settings
        for group in ("image_paint", "vertex_paint", "sculpt"):
            brush = getattr(getattr(settings, group, None), "brush", None)
            _set(brush, "color", color)
    except Exception:
        pass
    _call_op("object.mode_set", mode="VERTEX_PAINT")
    if ok and report:
        report({"INFO"}, A("لُوّن المجسّم") + ": " + A(label))
    return ok


def paint_action(context, action, report=None):
    if action == "ENTER_PAINT":
        if _need_mesh(context, report) is None:
            return False
        return _call_op("object.mode_set", mode="VERTEX_PAINT")
    if action == "FILL_COLOR":
        return apply_paint_color(
            context, _state.get("paint_color", "RED"), report)
    if action in ("GRADIENT", "CHECKER", "INVERT", "STRIPES", "BANDS",
                  "SPOTS", "RADIAL", "TWO_TONE", "NOISE", "DIAGONAL",
                  "GRID", "TARGET", "GRADIENT_X", "GRADIENT_Y",
                  "SUNSET_GRADIENT", "CHECKER_BIG", "WAVES", "DOTS_GRID",
                  "SPIRAL"):
        obj = _need_mesh(context, report)
        if obj is None:
            return False
        base = PAINT_COLORS.get(_state.get("paint_color", "RED"),
                                PAINT_COLORS["RED"])[1]
        try:
            mesh = obj.data
            attrs = getattr(mesh, "color_attributes", None)
            if attrs is None:
                if report:
                    report({"WARNING"}, A("الرسم غير متاح لهذا المجسّم"))
                return False
            layer = attrs.get("ForgePaint") or attrs.new(
                name="ForgePaint", type="FLOAT_COLOR", domain="CORNER")
            attrs.active_color = layer
            verts = list(getattr(mesh, "vertices", []) or [])
            zs = [v.co[2] for v in verts] or [0.0, 1.0]
            z_lo, z_hi = min(zs), max(zs)
            span = (z_hi - z_lo) or 1.0
            xs = [v.co[0] for v in verts] or [0.0, 1.0]
            ys = [v.co[1] for v in verts] or [0.0, 1.0]
            x_lo, x_span = min(xs), (max(xs) - min(xs)) or 1.0
            y_lo, y_span = min(ys), (max(ys) - min(ys)) or 1.0
            cream = (0.96, 0.93, 0.86)
            # Corner-domain data follows loops; map loop -> vertex.
            loops = list(getattr(mesh, "loops", []) or [])
            for i, item in enumerate(layer.data):
                old = tuple(item.color) if hasattr(item, "color") else base
                if action == "INVERT":
                    item.color = (1.0 - old[0], 1.0 - old[1],
                                  1.0 - old[2], 1.0)
                elif action == "CHECKER":
                    vi = loops[i].vertex_index if i < len(loops) else i
                    on = (vi // 3) % 2 == 0
                    item.color = (*base, 1.0) if on else (0.96, 0.95, 0.93, 1.0)
                elif action in ("STRIPES", "BANDS", "SPOTS", "RADIAL",
                                "TWO_TONE", "NOISE", "DIAGONAL", "GRID",
                                "TARGET", "CHECKER_BIG", "WAVES",
                                "DOTS_GRID", "SPIRAL"):
                    vi = loops[i].vertex_index if i < len(loops) else 0
                    co = verts[vi].co if vi < len(verts) else (0, 0, 0)
                    tx = (co[0] - x_lo) / x_span
                    ty = (co[1] - y_lo) / y_span
                    tz = (co[2] - z_lo) / span
                    if action == "STRIPES":
                        on = int(tx * 8) % 2 == 0
                    elif action == "BANDS":
                        on = int(tz * 8) % 2 == 0
                    elif action == "SPOTS":
                        on = (int(tx * 6) + int(ty * 6)) % 3 == 0
                    elif action == "RADIAL":
                        dist = math.hypot(tx - 0.5, ty - 0.5)
                        on = int(dist * 10) % 2 == 0
                    elif action == "TWO_TONE":
                        on = tz >= 0.5
                    elif action == "DIAGONAL":
                        on = int((tx + tz) * 7) % 2 == 0
                    elif action == "GRID":
                        on = (int(tx * 8) % 2 == 0) or (int(tz * 8) % 2 == 0)
                    elif action == "TARGET":
                        dist = math.hypot(tx - 0.5, tz - 0.5)
                        on = int(dist * 9) % 2 == 0
                    elif action == "CHECKER_BIG":
                        on = (int(tx * 3) + int(tz * 3)) % 2 == 0
                    elif action == "WAVES":
                        on = math.sin((tx * 5 + tz * 2) * math.pi) > 0
                    elif action == "DOTS_GRID":
                        on = (int(tx * 7) % 2 == 0 and int(ty * 7) % 2 == 0)
                    elif action == "SPIRAL":
                        ang = math.atan2(ty - 0.5, tx - 0.5)
                        dist = math.hypot(tx - 0.5, ty - 0.5)
                        on = int((ang / math.pi + dist * 6)) % 2 == 0
                    else:  # NOISE: deterministic hash speckle
                        on = (vi * 2654435761 % 97) < 42
                    item.color = (*base, 1.0) if on else (*cream, 1.0)
                else:  # gradients: base colour -> warm white / sunset
                    vi = loops[i].vertex_index if i < len(loops) else 0
                    co = verts[vi].co if vi < len(verts) else (0, 0, 0)
                    if action == "GRADIENT_X":
                        t = (co[0] - x_lo) / x_span
                    elif action == "GRADIENT_Y":
                        t = (co[1] - y_lo) / y_span
                    else:
                        t = (co[2] - z_lo) / span
                    t = max(0.0, min(1.0, t))
                    if action == "SUNSET_GRADIENT":
                        low, mid, high = ((0.30, 0.20, 0.55),
                                          (0.96, 0.52, 0.30),
                                          (0.99, 0.84, 0.42))
                        if t < 0.5:
                            f = t * 2
                            item.color = tuple(
                                low[c] + (mid[c] - low[c]) * f
                                for c in range(3)) + (1.0,)
                        else:
                            f = (t - 0.5) * 2
                            item.color = tuple(
                                mid[c] + (high[c] - mid[c]) * f
                                for c in range(3)) + (1.0,)
                    else:
                        item.color = tuple(base[c] + (0.97 - base[c]) * t
                                           for c in range(3)) + (1.0,)
        except Exception as exc:
            print("Forge Tools: paint pattern skipped:", exc)
            if report:
                report({"WARNING"}, str(exc))
            return False
        _call_op("object.mode_set", mode="VERTEX_PAINT")
        if report:
            labels = {"GRADIENT": "تلوين متدرج", "CHECKER": "تلوين مربعات",
                      "INVERT": "عكس ألوان الرسم", "STRIPES": "تلوين مخطط",
                      "BANDS": "تلوين شرائط", "SPOTS": "تلوين منقط",
                      "RADIAL": "تلوين دائري", "TWO_TONE": "تلوين لونين",
                      "NOISE": "تلوين عشوائي", "DIAGONAL": "تلوين قطري",
                      "GRID": "تلوين شبكي", "TARGET": "تلوين هدف دائري",
                      "GRADIENT_X": "تدرج أفقي", "GRADIENT_Y": "تدرج أمامي",
                      "SUNSET_GRADIENT": "تدرج غروب",
                      "CHECKER_BIG": "مربعات كبيرة", "WAVES": "تلوين موجي",
                      "DOTS_GRID": "نقط شبكية", "SPIRAL": "تلوين حلزوني"}
            report({"INFO"}, A(labels[action]))
        return True
    if action == "CLEAR_PAINT":
        obj = _need_mesh(context, report)
        if obj is None:
            return False
        _object_mode(context)
        try:
            attrs = getattr(obj.data, "color_attributes", None)
            layer = attrs.get("ForgePaint") if attrs is not None else None
            if layer is not None:
                attrs.remove(layer)
                if report:
                    report({"INFO"}, A("مُسح التلوين"))
                return True
        except Exception as exc:
            print("Forge Tools: clear paint skipped:", exc)
        if report:
            report({"WARNING"}, A("لا يوجد تلوين لمسحه"))
        return False
    return False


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
        # Generated catalog keys: kind suffix matches the preset
        # dicts / model actions / scene library exactly.
        if key.startswith("matpreset_"):
            return apply_material_preset(
                context, key[len("matpreset_"):].upper(), report)
        if key.startswith("lightpreset_"):
            return apply_lighting_preset(
                context, key[len("lightpreset_"):].upper(), report)
        if key.startswith("campreset_"):
            return apply_camera_preset(
                context, key[len("campreset_"):].upper(), report)
        if key.startswith("animpreset_"):
            return apply_animation_preset(
                context, key[len("animpreset_"):].upper(), report)
        if key.startswith("paintpreset_"):
            return apply_paint_color(
                context, key[len("paintpreset_"):].upper(), report)
        if key.startswith("modelaction_"):
            return model_action(
                context, key[len("modelaction_"):].upper(), report)
        if key.startswith("scene_"):
            return _call_op("forge3d.scene",
                            kind=key[len("scene_"):].upper())
        if key == "paint_enter":
            return paint_action(context, "ENTER_PAINT", report)
        if key == "paint_fill":
            return paint_action(context, "FILL_COLOR", report)
        if key == "paint_clear":
            return paint_action(context, "CLEAR_PAINT", report)
        if key == "anim_play":
            return _call_op("screen.animation_play")
        if key == "anim_stop":
            return _call_op("screen.animation_cancel", restore_frame=False)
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
        if key.startswith("sculptaction_"):
            return sculpt_action(
                context, key[len("sculptaction_"):].upper(), report)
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
        if key == "export_stl":
            return bool(quick_export(context, "STL", report))
        if key == "export_fbx":
            return bool(quick_export(context, "FBX", report))
        if key == "export_ply":
            return bool(quick_export(context, "PLY", report))
        if key == "export_gltf":
            return bool(quick_export(context, "GLTF", report))
        if key == "export_usd":
            return bool(quick_export(context, "USD", report))
        if key == "render_draft":
            return bool(quick_render(context, report, "DRAFT"))
        if key == "render_poster":
            return bool(quick_render(context, report, "POSTER"))
        if key == "paint_gradient":
            return paint_action(context, "GRADIENT", report)
        if key == "paint_checker":
            return paint_action(context, "CHECKER", report)
        if key == "paint_invert":
            return paint_action(context, "INVERT", report)
        if key in ("paint_stripes", "paint_bands", "paint_spots",
                   "paint_radial", "paint_two_tone", "paint_noise",
                   "paint_diagonal", "paint_grid", "paint_target",
                   "paint_gradient_x", "paint_gradient_y",
                   "paint_sunset_gradient", "paint_checker_big",
                   "paint_waves", "paint_dots_grid", "paint_spiral"):
            return paint_action(
                context, key[len("paint_"):].upper(), report)
        if key == "export_abc":
            return bool(quick_export(context, "ABC", report))
        if key == "export_x3d":
            return bool(quick_export(context, "X3D", report))
        if key == "render_cinema":
            return bool(quick_render(context, report, "CINEMA"))
        if key == "render_print":
            return bool(quick_render(context, report, "PRINT"))
        if key in ("export_dae", "export_bvh", "export_glb_selected",
                   "export_obj_selected"):
            return bool(quick_export(
                context, key[len("export_"):].upper(), report))
        if key in ("render_square", "render_vertical", "render_wide",
                   "render_thumbnail", "render_wallpaper",
                   "render_ultrawide", "render_portrait",
                   "render_landscape"):
            return bool(quick_render(
                context, report, key[len("render_"):].upper()))
        if key.startswith("lesson_"):
            steps = {"lesson_scenes_v19": "12",
                     "lesson_materials_v19": "13",
                     "lesson_lighting_v19": "14",
                     "lesson_animation_v19": "15",
                     "lesson_modeling_v19": "16",
                     "lesson_sculpt_v19": "17",
                     "lesson_paint_v19": "18",
                     "lesson_export_v19": "19",
                     "lesson_scenes_v20": "20",
                     "lesson_materials_v20": "21",
                     "lesson_lighting_v20": "22",
                     "lesson_cameras_v20": "23",
                     "lesson_animation_v20": "24",
                     "lesson_modeling_v20": "25",
                     "lesson_sculpt_v20": "26",
                     "lesson_paint_v20": "27",
                     "lesson_export_v20": "28",
                     "lesson_render_v20": "29",
                     "lesson_templates_v20": "30",
                     "lesson_search_v20": "31"}
            step = steps.get(key, "0")
            return _call_op("forge3d.studio_tutorial", "INVOKE_DEFAULT",
                            step=step) or _call_op(
                                "forge3d.help_ar", "INVOKE_DEFAULT",
                                step=step)
        if key == "tutorial_ar":
            return _call_op("forge3d.studio_tutorial", "INVOKE_DEFAULT") or \
                _call_op("forge3d.help_ar", "INVOKE_DEFAULT")
        if key == "scenes_home":
            return _call_op("forge3d.scenes_home", "INVOKE_DEFAULT")
        if key == "render":
            return bool(quick_render(context, report))
        if key == "render_fast":
            return bool(quick_render(context, report, "FAST"))
        if key == "render_ultra":
            return bool(quick_render(context, report, "ULTRA"))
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

class FORGE3D_OT_tool_run(Operator):
    """تنفيذ أداة من كتالوج البحث العربي"""
    bl_idname = "forge3d.tool_run"
    bl_label = A("تشغيل أداة")
    bl_description = A("نفّذ أداة من كتالوج البحث العربي")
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
    bl_description = A("ابحث عن أي أداة بالعربية واضغط زرها الكبير")
    bl_options = {"REGISTER"}
    query: StringProperty(name=A("ابحث"), default="")

    def invoke(self, context, event):
        try:
            self.query = getattr(context.scene,
                                 "forge3d_tool_query", "") or ""
        except Exception:
            pass
        return _invoke_dialog(context, self, 720)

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
        grid.scale_y = 2.65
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
    bl_description = A("أدوات نمذجة مبسطة للهاتف بأزرار ضخمة")
    bl_options = {"REGISTER", "UNDO"}
    action: EnumProperty(items=[(a, A(label), "")
                                for a, label, _icon, _kw in MODEL_ACTIONS])

    def execute(self, context):
        ok = model_action(context, self.action, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_sculpt_brush(Operator):
    """فرشاة نحت لمسية كبيرة"""
    bl_idname = "forge3d.sculpt_brush"
    bl_label = A("فرشاة نحت")
    bl_description = A("فرشاة نحت لمسية كبيرة على المجسّم المحدد")
    bl_options = {"REGISTER"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in SCULPT_BRUSHES.items()])

    def execute(self, context):
        ok = sculpt_brush(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_sculpt_action(Operator):
    """مساعدات نحت: تماثل وتفاصيل وفوكسل وقناع ومجموعات وجوه"""
    bl_idname = "forge3d.sculpt_action"
    bl_label = A("مساعد نحت")
    bl_description = A("تماثل وتفاصيل ديناميكية وفوكسل وقناع ومجموعات وجوه بنقرة")
    bl_options = {"REGISTER", "UNDO"}
    action: EnumProperty(items=[(a, A(label), "")
                                for a, label, _icon, _kw in SCULPT_ACTIONS])

    def execute(self, context):
        ok = sculpt_action(context, self.action, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_brush_adjust(Operator):
    """تكبير/تصغير فرشاة النحت وقوتها بأزرار ضخمة"""
    bl_idname = "forge3d.brush_adjust"
    bl_label = A("ضبط الفرشاة")
    bl_description = A("كبّر أو صغّر فرشاة النحت واضبط قوتها")
    bl_options = {"REGISTER"}
    action: EnumProperty(items=[
        ("BIGGER", A("فرشاة أكبر"), ""), ("SMALLER", A("فرشاة أصغر"), ""),
        ("STRONGER", A("قوة أعلى"), ""), ("SOFTER", A("قوة أقل"), "")])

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
    bl_description = A("اختر درجة الأداء والبطارية المناسبة لهاتفك")
    bl_options = {"REGISTER"}
    mode: EnumProperty(items=[(k, A(v["label"]), "")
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
    bl_description = A("شغّل أو أوقف الحفظ التلقائي لجلسة العمل")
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
    bl_description = A("اختر كل كم دقيقة يُحفظ مشروعك تلقائيًا")
    bl_options = {"REGISTER"}
    minutes: EnumProperty(items=[("1", A("دقيقة"), ""),
                                 ("2", A("دقيقتان"), ""),
                                 ("5", A("5 دقائق"), "")])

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
    bl_description = A("احفظ نسخة جلسة الآن لاستعادتها لاحقًا")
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
    bl_description = A("استعد آخر جلسة محفوظة تلقائيًا")
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return _invoke_dialog(context, self, 640)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("استعادة آخر جلسة محفوظة؟"), icon="RECOVER_LAST")
        layout.label(text=A("سيُفتح ملف الحفظ التلقائي بدل المشهد الحالي"))
        if _state.get("last_save"):
            layout.label(text=A("آخر حفظ") + ": " + _state["last_save"])
        row = layout.row(align=True)
        row.scale_y = 2.2
        row.label(text=A("اضغط تأكيد للاستعادة أو إلغاء للرجوع"))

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
    """تصدير بثلاث عشرة صيغة بزر واحد"""
    bl_idname = "forge3d.quick_export"
    bl_label = A("تصدير سريع")
    bl_description = A("صدّر المشهد: GLB وOBJ وSTL وFBX وPLY وglTF وUSD وABC وX3D وDAE وBVH والمحدد فقط")
    bl_options = {"REGISTER"}
    kind: EnumProperty(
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
               ("OBJ_SELECTED", A("OBJ للمحدد"), A("المحدد فقط"))])

    def execute(self, context):
        path = quick_export(context, self.kind, self.report)
        return {"FINISHED"} if path else {"CANCELLED"}


class FORGE3D_OT_quick_render(Operator):
    """رندر بزر واحد بجودة تختارها: سريع حتى فائق"""
    bl_idname = "forge3d.quick_render"
    bl_label = A("تصوير سريع")
    bl_description = A("صوّر المشهد صورة نهائية بجودة سريعة أو متوازنة أو عالية أو فائقة")
    bl_options = {"REGISTER"}
    quality: EnumProperty(
        name=A("جودة التصوير"),
        items=[(k, A(v[0]), "") for k, v in RENDER_QUALITIES.items()],
        default="BALANCED")

    def execute(self, context):
        path = quick_render(context, self.report, self.quality)
        return {"FINISHED"} if path else {"CANCELLED"}


class FORGE3D_OT_material_preset(Operator):
    """تطبيق خامة جاهزة على المجسّم المحدد بنقرة واحدة"""
    bl_idname = "forge3d.material_preset"
    bl_label = A("خامة جاهزة")
    bl_description = A("طبّق خامة جاهزة على المجسّم المحدد بنقرة واحدة")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in MATERIAL_PRESETS.items()])

    def execute(self, context):
        ok = apply_material_preset(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_lighting_preset(Operator):
    """إضافة إضاءة جاهزة كاملة بنقرة واحدة"""
    bl_idname = "forge3d.lighting_preset"
    bl_label = A("إضاءة جاهزة")
    bl_description = A("أضف إضاءة جاهزة كاملة بنقرة واحدة")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in LIGHTING_PRESETS.items()])

    def execute(self, context):
        ok = apply_lighting_preset(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_camera_preset(Operator):
    """كاميرا جاهزة بزاوية مضبوطة حول المجسّم بنقرة واحدة"""
    bl_idname = "forge3d.camera_preset"
    bl_label = A("كاميرا جاهزة")
    bl_description = A("ضع كاميرا بزاوية جاهزة حول المجسّم بنقرة واحدة")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in CAMERA_PRESETS.items()])

    def execute(self, context):
        ok = apply_camera_preset(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_animation_preset(Operator):
    """حركة جاهزة للمجسّم أو الكاميرا بنقرة واحدة"""
    bl_idname = "forge3d.animation_preset"
    bl_label = A("حركة جاهزة")
    bl_description = A("أضف حركة جاهزة للمجسّم أو الكاميرا بنقرة واحدة")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in ANIMATION_PRESETS.items()])

    def execute(self, context):
        ok = apply_animation_preset(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_animation_play(Operator):
    """تشغيل أو إيقاف الحركة"""
    bl_idname = "forge3d.animation_play"
    bl_label = A("تشغيل الحركة")
    bl_description = A("شغّل الحركة أو أوقفها")
    bl_options = {"REGISTER"}
    action: EnumProperty(items=[("PLAY", A("تشغيل"), ""),
                                ("STOP", A("إيقاف"), "")])

    def execute(self, context):
        if self.action == "PLAY":
            ok = _call_op("screen.animation_play")
        else:
            ok = _call_op("screen.animation_cancel", restore_frame=False)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_paint_color(Operator):
    """تلوين المجسّم كاملًا بلون جاهز والدخول لوضع الرسم"""
    bl_idname = "forge3d.paint_color"
    bl_label = A("لون رسم")
    bl_description = A("لوّن المجسّم كاملًا بلون جاهز وادخل وضع الرسم")
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[(k, A(v[0]), "")
                              for k, v in PAINT_COLORS.items()])

    def execute(self, context):
        ok = apply_paint_color(context, self.kind, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FORGE3D_OT_paint_action(Operator):
    """رسم مبسط: دخول وضع الرسم، تلوين كامل ومتدرج ومربعات وعكس ومسح"""
    bl_idname = "forge3d.paint_action"
    bl_label = A("أداة رسم")
    bl_description = A("رسم مبسط: تلوين كامل ومتدرج ومربعات وعكس الألوان ومسح التلوين")
    bl_options = {"REGISTER", "UNDO"}
    action: EnumProperty(items=[
        ("ENTER_PAINT", A("دخول وضع الرسم"), ""),
        ("FILL_COLOR", A("تلوين المجسّم كاملًا"), ""),
        ("GRADIENT", A("تلوين متدرج"), ""),
        ("CHECKER", A("تلوين مربعات"), ""),
        ("INVERT", A("عكس ألوان الرسم"), ""),
        ("STRIPES", A("تلوين مخطط"), ""), ("BANDS", A("تلوين شرائط"), ""),
        ("SPOTS", A("تلوين منقط"), ""), ("RADIAL", A("تلوين دائري"), ""),
        ("TWO_TONE", A("تلوين لونين"), ""), ("NOISE", A("تلوين عشوائي"), ""),
        ("DIAGONAL", A("تلوين قطري"), ""), ("GRID", A("تلوين شبكي"), ""),
        ("TARGET", A("تلوين هدف دائري"), ""),
        ("GRADIENT_X", A("تدرج أفقي"), ""),
        ("GRADIENT_Y", A("تدرج أمامي"), ""),
        ("SUNSET_GRADIENT", A("تدرج غروب"), ""),
        ("CHECKER_BIG", A("مربعات كبيرة"), ""),
        ("WAVES", A("تلوين موجي"), ""), ("DOTS_GRID", A("نقط شبكية"), ""),
        ("SPIRAL", A("تلوين حلزوني"), ""),
        ("CLEAR_PAINT", A("مسح التلوين"), "")])

    def execute(self, context):
        ok = paint_action(context, self.action, self.report)
        return {"FINISHED"} if ok else {"CANCELLED"}


# ------------------------------------------------------------------ panels
class _ToolsPanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"


class FORGE3D_PT_tools_search(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_search"
    bl_label = A("6 بحث الأدوات")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 5

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 2.65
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
                grid.scale_y = 2.65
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
        grid.scale_y = 2.65
        for action, label, icon, _kw in MODEL_ACTIONS:
            props = _btn(grid, "forge3d.model_tool", label, icon)
            if props is not None:
                props.action = action
        layout.label(text=A("تحريك وتدوير"), icon="ORIENTATION_GLOBAL")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.65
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
        grid.scale_y = 2.65
        for kind in SCULPT_BRUSHES:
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
        layout.label(text=A("مساعدات نحت جديدة"), icon="MOD_MIRROR")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.55
        for action, label, icon, _kw in SCULPT_ACTIONS:
            props = _btn(grid, "forge3d.sculpt_action", label, icon)
            if props is not None:
                props.action = action
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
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
        grid.scale_y = 2.65
        for key in ("undo", "redo"):
            _key, label, icon, _kw = _TOOL_BY_KEY[key]
            props = _btn(grid, "forge3d.tool_run", label, icon)
            if props is not None:
                props.tool_id = key
        col = layout.column(align=True)
        col.scale_y = 2.65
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
        grid.scale_y = 2.65
        _btn(grid, "forge3d.session_save", "حفظ الجلسة الآن", "FILE_TICK")
        _btn(grid, "forge3d.session_restore", "استعادة الجلسة",
             "RECOVER_LAST")
        if _state.get("last_save"):
            layout.label(text=A("آخر حفظ تلقائي") + ": " +
                         _state["last_save"], icon="TIME")
        layout.label(text=A("تصدير ورندر بزر واحد"), icon="EXPORT")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, label in (("GLB", "تصدير GLB"), ("OBJ", "تصدير OBJ"),
                            ("STL", "تصدير STL للطباعة"),
                            ("FBX", "تصدير FBX للألعاب"),
                            ("PLY", "تصدير PLY"),
                            ("GLTF", "تصدير glTF منفصل"),
                            ("USD", "تصدير USD"),
                            ("ABC", "تصدير ABC للسينما"),
                            ("X3D", "تصدير X3D"),
                            ("DAE", "تصدير DAE"),
                            ("BVH", "تصدير BVH للحركة"),
                            ("GLB_SELECTED", "GLB للمحدد فقط"),
                            ("OBJ_SELECTED", "OBJ للمحدد فقط")):
            props = _btn(grid, "forge3d.quick_export", label, "EXPORT")
            if props is not None:
                props.kind = kind
        layout.label(text=A("رندر بجودة تختارها"), icon="RENDER_STILL")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for quality, spec in RENDER_QUALITIES.items():
            props = _btn(grid, "forge3d.quick_render",
                         "رندر " + spec[0], "RENDER_STILL")
            if props is not None:
                props.quality = quality
        layout.label(text=A("الأداء والبطارية"), icon="PREFERENCES")
        grid = layout.grid_flow(row_major=True, columns=3, align=True)
        grid.scale_y = 2.65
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


class FORGE3D_PT_tools_presets(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_presets"
    bl_label = A("10 خامات وإضاءة جاهزة")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 9

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("خامة بنقرة على المجسّم المحدد"),
                     icon="MATERIAL")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, spec in MATERIAL_PRESETS.items():
            props = _btn(grid, "forge3d.material_preset", spec[0],
                         "MATERIAL")
            if props is not None:
                props.kind = kind
        layout.label(text=A("إضاءة كاملة بنقرة"), icon="LIGHT_SUN")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, spec in LIGHTING_PRESETS.items():
            props = _btn(grid, "forge3d.lighting_preset", spec[0],
                         "LIGHT_SUN")
            if props is not None:
                props.kind = kind


class FORGE3D_PT_tools_camera_anim(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_camera_anim"
    bl_label = A("11 كاميرات وحركات جاهزة")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 10

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("كاميرا بزاوية جاهزة حول المجسّم"),
                     icon="CAMERA_DATA")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, spec in CAMERA_PRESETS.items():
            props = _btn(grid, "forge3d.camera_preset", spec[0],
                         "CAMERA_DATA")
            if props is not None:
                props.kind = kind
        layout.label(text=A("حركة جاهزة للمجسّم المحدد"), icon="PLAY")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, spec in ANIMATION_PRESETS.items():
            props = _btn(grid, "forge3d.animation_preset", spec[0],
                         spec[1])
            if props is not None:
                props.kind = kind
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for action, label, icon in (("PLAY", "تشغيل الحركة", "PLAY"),
                                    ("STOP", "إيقاف الحركة", "PAUSE")):
            props = _btn(grid, "forge3d.animation_play", label, icon)
            if props is not None:
                props.action = action


class FORGE3D_PT_tools_paint(_ToolsPanel):
    bl_idname = "FORGE3D_PT_tools_paint"
    bl_label = A("12 رسم وتلوين مبسط")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 11

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("لون بنقرة: يلوّن المجسّم ويدخل وضع الرسم"),
                     icon="COLOR")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for kind, spec in PAINT_COLORS.items():
            props = _btn(grid, "forge3d.paint_color", spec[0], "COLOR")
            if props is not None:
                props.kind = kind
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.65
        for action, label, icon in (
                ("ENTER_PAINT", "دخول وضع الرسم", "BRUSH_DATA"),
                ("FILL_COLOR", "تلوين المجسّم كاملًا", "COLOR"),
                ("GRADIENT", "تلوين متدرج", "COLOR"),
                ("CHECKER", "تلوين مربعات", "COLOR"),
                ("INVERT", "عكس ألوان الرسم", "COLOR"),
                ("STRIPES", "تلوين مخطط", "COLOR"),
                ("BANDS", "تلوين شرائط", "COLOR"),
                ("SPOTS", "تلوين منقط", "COLOR"),
                ("RADIAL", "تلوين دائري", "COLOR"),
                ("TWO_TONE", "تلوين لونين", "COLOR"),
                ("NOISE", "تلوين عشوائي", "COLOR"),
                ("DIAGONAL", "تلوين قطري", "COLOR"),
                ("GRID", "تلوين شبكي", "COLOR"),
                ("TARGET", "تلوين هدف دائري", "COLOR"),
                ("GRADIENT_X", "تدرج أفقي", "COLOR"),
                ("GRADIENT_Y", "تدرج أمامي", "COLOR"),
                ("SUNSET_GRADIENT", "تدرج غروب", "COLOR"),
                ("CHECKER_BIG", "مربعات كبيرة", "COLOR"),
                ("WAVES", "تلوين موجي", "COLOR"),
                ("DOTS_GRID", "نقط شبكية", "COLOR"),
                ("SPIRAL", "تلوين حلزوني", "COLOR"),
                ("CLEAR_PAINT", "مسح التلوين", "TRASH")):
            props = _btn(grid, "forge3d.paint_action", label, icon)
            if props is not None:
                props.action = action


_CLASSES = (
    FORGE3D_OT_tool_run, FORGE3D_OT_tool_search, FORGE3D_OT_model_tool,
    FORGE3D_OT_sculpt_brush, FORGE3D_OT_sculpt_action,
    FORGE3D_OT_brush_adjust,
    FORGE3D_OT_perf_mode, FORGE3D_OT_autosave_toggle,
    FORGE3D_OT_autosave_interval, FORGE3D_OT_session_save,
    FORGE3D_OT_session_restore, FORGE3D_OT_quick_export,
    FORGE3D_OT_quick_render,
    FORGE3D_OT_material_preset, FORGE3D_OT_lighting_preset,
    FORGE3D_OT_camera_preset, FORGE3D_OT_animation_preset,
    FORGE3D_OT_animation_play, FORGE3D_OT_paint_color,
    FORGE3D_OT_paint_action,
    FORGE3D_PT_tools_search, FORGE3D_PT_tools_model,
    FORGE3D_PT_tools_sculpt, FORGE3D_PT_tools_finish,
    FORGE3D_PT_tools_presets, FORGE3D_PT_tools_camera_anim,
    FORGE3D_PT_tools_paint,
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
            name=A("بحث الأدوات"), default="",
            description=A("ابحث عن أداة بالعربي")),
        "forge3d_brush_size": IntProperty(
            name=A("حجم الفرشاة"), default=int(_state["brush_size"]),
            min=10, max=400, update=_on_brush_size),
        "forge3d_brush_strength": FloatProperty(
            name=A("قوة الفرشاة"),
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
    print("Forge 3D v20 tools: Arabic search + touch tools + presets loaded "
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
