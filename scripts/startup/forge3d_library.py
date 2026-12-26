# Forge 3D v28 — libraries: procedural textures/materials, ready
# models (419), device import (glTF/GLB/OBJ/FBX/STL/PLY) and Sketchfab
# search + download with the user's own account token (session-only,
# never stored in code), respecting licenses and attribution.
# Part of Forge 3D Studio (GPL; see PROGRESS-AR.md).
import json
import os
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile

import bpy
from bpy.props import EnumProperty, StringProperty, BoolProperty, IntProperty
from bpy.types import Operator, Panel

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


bl_info = {
    "name": "Forge 3D — المكتبات",
    "author": "Forge 3D",
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("مكتبات خامات ومواد وموديلات جاهزة واستيراد من الجهاز "
                     "وبحث وتنزيل سكتش فاب بحساب المستخدم"),
}

_SKETCHFAB = {"results": [], "query": "", "error": "", "status": ""}
_TEXTURE_QUERY = {"text": ""}
_MODEL_QUERY = {"text": ""}


def _invoke_popup(context, operator, width):
    # v28: close any open popup (e.g. the home dialog) so
    # dialogs never stack on top of each other.
    try:
        bpy.ops.wm.popup_close()
    except Exception:
        pass
    try:
        return context.window_manager.invoke_popup(operator, width=width)
    except Exception:
        return context.window_manager.invoke_props_dialog(
            operator, width=width)


def _draw_close_row(layout):
    row = layout.row(align=True)
    row.scale_y = 1.6
    try:
        row.operator("wm.popup_close", text=A("إغلاق"), icon="X")
    except Exception:
        row.label(text=A("اضغط خارج النافذة للإغلاق"))


def _op_exists(idname):
    try:
        mod, name = idname.split(".", 1)
        return hasattr(getattr(bpy.ops, mod), name)
    except Exception:
        return False


def _call_op(idname, *args, **kwargs):
    if not _op_exists(idname):
        return False
    try:
        mod, name = idname.split(".", 1)
        result = getattr(getattr(bpy.ops, mod), name)(*args, **kwargs)
        return "FINISHED" in result if result else True
    except Exception as exc:
        print("Forge Library: op %s skipped: %s" % (idname, exc))
        return False


# ------------------------------------------------------------- textures
# (key, arabic, kind, color_a, color_b, scale, roughness, metallic)
TEXTURES = [
    ("MARBLE_WHITE", "رخام أبيض بعروق", "wave", (0.94, 0.93, 0.90), (0.72, 0.72, 0.76), 3.0, 0.18, 0.0),
    ("MARBLE_BLACK", "رخام أسود ذهبي", "wave", (0.10, 0.10, 0.12), (0.79, 0.66, 0.42), 4.0, 0.16, 0.15),
    ("GRANITE", "جرانيت منقط", "noise", (0.55, 0.55, 0.58), (0.30, 0.30, 0.34), 26.0, 0.32, 0.0),
    ("SANDSTONE", "حجر رملي", "noise", (0.86, 0.74, 0.54), (0.72, 0.58, 0.40), 9.0, 0.92, 0.0),
    ("BASALT", "بازلت بركاني", "voronoi", (0.20, 0.20, 0.22), (0.34, 0.33, 0.36), 7.0, 0.85, 0.0),
    ("SLATE", "أردواز طبقي", "wave", (0.32, 0.36, 0.42), (0.48, 0.52, 0.58), 6.0, 0.7, 0.0),
    ("TRAVERTINE", "ترافرتين", "wave", (0.90, 0.84, 0.96), (0.78, 0.70, 0.56), 8.0, 0.55, 0.0),
    ("OAK_WOOD", "خشب بلوط", "wave", (0.72, 0.54, 0.34), (0.52, 0.36, 0.20), 5.0, 0.72, 0.0),
    ("WALNUT", "خشب جوز داكن", "wave", (0.42, 0.30, 0.20), (0.28, 0.19, 0.12), 5.0, 0.65, 0.0),
    ("PINE_WOOD", "خشب صنوبر فاتح", "wave", (0.88, 0.72, 0.48), (0.72, 0.54, 0.32), 6.0, 0.78, 0.0),
    ("BAMBOO", "خيزران", "wave", (0.82, 0.72, 0.46), (0.64, 0.54, 0.30), 10.0, 0.6, 0.0),
    ("CORK", "فلين طبيعي", "voronoi", (0.80, 0.64, 0.42), (0.62, 0.46, 0.28), 18.0, 0.95, 0.0),
    ("CONCRETE", "خرسانة ناعمة", "noise", (0.68, 0.68, 0.70), (0.54, 0.54, 0.56), 7.0, 0.9, 0.0),
    ("CONCRETE_RAW", "خرسانة خام", "noise", (0.58, 0.57, 0.55), (0.40, 0.39, 0.38), 4.0, 1.0, 0.0),
    ("BRICK_RED", "طوب أحمر", "brick", (0.68, 0.34, 0.26), (0.55, 0.26, 0.20), 4.0, 0.92, 0.0),
    ("BRICK_WHITE", "طوب أبيض", "brick", (0.92, 0.90, 0.86), (0.80, 0.78, 0.96), 4.0, 0.88, 0.0),
    ("STONE_WALL", "جدار حجر", "brick", (0.62, 0.58, 0.52), (0.46, 0.42, 0.38), 3.0, 0.95, 0.0),
    ("ZELIGE", "زليج فيروزي", "checker", (0.16, 0.62, 0.66), (0.10, 0.42, 0.52), 8.0, 0.22, 0.0),
    ("MOSAIC_GOLD", "فسيفساء ذهبية", "checker", (0.82, 0.68, 0.40), (0.62, 0.48, 0.24), 12.0, 0.3, 0.7),
    ("CERAMIC_BLUE", "سيراميك أزرق", "checker", (0.30, 0.52, 0.86), (0.90, 0.93, 0.96), 6.0, 0.18, 0.0),
    ("TERRAZZO", "تيرازو ملون", "voronoi", (0.90, 0.88, 0.84), (0.55, 0.48, 0.42), 14.0, 0.35, 0.0),
    ("GOLD_BRUSHED", "ذهب مصقول", "wave", (0.85, 0.68, 0.38), (0.70, 0.54, 0.28), 22.0, 0.28, 1.0),
    ("COPPER", "نحاس لامع", "noise", (0.78, 0.46, 0.30), (0.62, 0.34, 0.22), 12.0, 0.3, 1.0),
    ("BRONZE", "برونز عتيق", "noise", (0.55, 0.42, 0.26), (0.38, 0.30, 0.18), 10.0, 0.42, 1.0),
    ("STEEL_BRUSHED", "ستانلس مصقول", "wave", (0.78, 0.80, 0.84), (0.60, 0.62, 0.66), 30.0, 0.32, 1.0),
    ("IRON_RUST", "حديد صدئ", "noise", (0.48, 0.30, 0.20), (0.30, 0.20, 0.14), 8.0, 0.9, 0.4),
    ("CARBON", "كربون فايبر", "checker", (0.12, 0.12, 0.14), (0.24, 0.24, 0.28), 24.0, 0.35, 0.3),
    ("LEATHER_BLACK", "جلد أسود", "voronoi", (0.14, 0.13, 0.13), (0.22, 0.20, 0.20), 16.0, 0.62, 0.0),
    ("LEATHER_TAN", "جلد بني فاتح", "voronoi", (0.68, 0.46, 0.28), (0.54, 0.36, 0.20), 16.0, 0.66, 0.0),
    ("VELVET_RED", "مخمل عنابي", "noise", (0.48, 0.12, 0.20), (0.34, 0.08, 0.14), 20.0, 1.0, 0.0),
    ("VELVET_TEAL", "مخمل زمردي", "noise", (0.10, 0.42, 0.40), (0.06, 0.30, 0.28), 20.0, 1.0, 0.0),
    ("LINEN", "كتان طبيعي", "checker", (0.88, 0.82, 0.70), (0.78, 0.71, 0.58), 36.0, 0.95, 0.0),
    ("DENIM", "جينز أزرق", "checker", (0.24, 0.36, 0.62), (0.16, 0.26, 0.48), 30.0, 0.9, 0.0),
    ("SILK_GOLD", "حرير ذهبي", "wave", (0.90, 0.76, 0.48), (0.76, 0.60, 0.32), 7.0, 0.38, 0.1),
    ("FUR_GREY", "فراء رمادي", "noise", (0.62, 0.62, 0.66), (0.44, 0.44, 0.48), 42.0, 1.0, 0.0),
    ("SAND_DUNE", "رمل كثبان", "wave", (0.92, 0.80, 0.56), (0.80, 0.66, 0.42), 5.0, 1.0, 0.0),
    ("GRASS", "عشب أخضر", "noise", (0.36, 0.62, 0.34), (0.24, 0.48, 0.24), 34.0, 1.0, 0.0),
    ("MOSS", "طحلب رطب", "voronoi", (0.30, 0.52, 0.28), (0.18, 0.38, 0.18), 12.0, 0.95, 0.0),
    ("BARK", "لحاء شجر", "wave", (0.40, 0.30, 0.20), (0.26, 0.19, 0.12), 9.0, 1.0, 0.0),
    ("ICE", "جليد أزرق", "voronoi", (0.78, 0.90, 0.98), (0.52, 0.74, 0.92), 6.0, 0.12, 0.0),
    ("LAVA", "حمم بركانية", "voronoi", (0.16, 0.12, 0.12), (1.0, 0.42, 0.12), 5.0, 0.8, 0.0),
    ("GALAXY", "مجرة نجوم", "noise", (0.08, 0.10, 0.26), (0.42, 0.30, 0.96), 3.0, 0.5, 0.0),
    ("NEON_GRID", "شبكة نيون", "checker", (0.06, 0.06, 0.14), (0.20, 0.85, 0.95), 10.0, 0.4, 0.0),
    ("PAPER", "ورق قديم", "noise", (0.92, 0.86, 0.70), (0.80, 0.72, 0.54), 6.0, 0.95, 0.0),
    ("PAPYRUS", "بردي مصري", "wave", (0.88, 0.78, 0.54), (0.74, 0.62, 0.38), 12.0, 0.92, 0.0),
    ("HONEYCOMB", "خلية نحل", "voronoi", (0.96, 0.74, 0.28), (0.82, 0.56, 0.16), 9.0, 0.45, 0.0),
    ("SNAKE_SKIN", "جلد ثعبان", "voronoi", (0.42, 0.52, 0.34), (0.26, 0.36, 0.20), 11.0, 0.5, 0.05),
    ("PEARL", "لؤلؤ وردي", "wave", (0.96, 0.90, 0.88), (0.88, 0.78, 0.80), 4.0, 0.15, 0.1),
    # v23 textures (+24)
    ("MARBLE_GREEN", "رخام أخضر", "wave", (0.38, 0.6, 0.5), (0.22, 0.42, 0.36), 4.0, 0.2, 0.0),
    ("MARBLE_ROSE", "رخام وردي", "wave", (0.95, 0.8, 0.78), (0.82, 0.62, 0.62), 4.0, 0.2, 0.0),
    ("LIMESTONE", "حجر جيري", "noise", (0.9, 0.86, 0.74), (0.78, 0.72, 0.6), 7.0, 0.88, 0.0),
    ("MAHOGANY", "خشب ماهوجني", "wave", (0.52, 0.28, 0.18), (0.36, 0.18, 0.12), 5.0, 0.58, 0.0),
    ("ASH_WOOD", "خشب دردار", "wave", (0.84, 0.74, 0.56), (0.66, 0.54, 0.38), 6.0, 0.68, 0.0),
    ("CANE", "قش منسوج", "checker", (0.86, 0.74, 0.5), (0.68, 0.55, 0.34), 18.0, 0.9, 0.0),
    ("BOUCLE", "بوكليه كريمي", "noise", (0.95, 0.91, 0.83), (0.84, 0.79, 0.7), 28.0, 0.99, 0.0),
    ("VELVET_NAVY", "مخمل كحلي", "noise", (0.14, 0.2, 0.45), (0.08, 0.13, 0.32), 20.0, 0.98, 0.0),
    ("SATIN_ROSE", "ساتان وردي", "wave", (0.97, 0.74, 0.8), (0.86, 0.58, 0.66), 7.0, 0.36, 0.1),
    ("AQUA_GEM_TEX", "جوهرة مائية", "voronoi", (0.3, 0.85, 0.88), (0.12, 0.55, 0.96), 8.0, 0.16, 0.1),
    ("FLUORITE_TEX", "فلوريت", "voronoi", (0.55, 0.85, 0.96), (0.55, 0.45, 0.88), 7.0, 0.2, 0.05),
    ("SODALITE_TEX", "سوداليت", "noise", (0.18, 0.3, 0.68), (0.1, 0.18, 0.45), 9.0, 0.28, 0.0),
    ("CERAMIC_SAGE", "سيراميك أخضر هادئ", "checker", (0.66, 0.78, 0.66), (0.9, 0.93, 0.88), 7.0, 0.22, 0.0),
    ("CERAMIC_TERRA", "سيراميك طيني", "brick", (0.84, 0.54, 0.4), (0.68, 0.42, 0.3), 5.0, 0.34, 0.0),
    ("STEEL_BLUE", "فولاذ أزرق", "wave", (0.42, 0.54, 0.96), (0.28, 0.4, 0.58), 26.0, 0.34, 1.0),
    ("IRON_BLACK", "حديد أسود", "noise", (0.14, 0.14, 0.16), (0.24, 0.24, 0.27), 14.0, 0.46, 0.85),
    ("PEARL_GOLD_TEX", "لؤلؤ ذهبي", "wave", (0.97, 0.91, 0.76), (0.9, 0.78, 0.52), 4.0, 0.18, 0.35),
    ("MOTHER_PEARL", "صدف لؤلؤي", "wave", (0.95, 0.93, 0.91), (0.84, 0.88, 0.94), 5.0, 0.16, 0.3),
    ("AURORA_TEX", "شفق قطبي", "wave", (0.06, 0.16, 0.32), (0.35, 0.95, 0.7), 3.0, 0.45, 0.0),
    ("VOLCANO_TEX", "صخر بركاني", "voronoi", (0.18, 0.14, 0.14), (0.96, 0.42, 0.14), 6.0, 0.85, 0.0),
    ("MEADOW_TEX", "مرج زهور", "noise", (0.46, 0.72, 0.4), (0.95, 0.62, 0.7), 22.0, 0.95, 0.0),
    ("SNOW_TEX", "ثلج ناعم", "noise", (0.97, 0.98, 1.0), (0.82, 0.88, 0.96), 10.0, 0.65, 0.0),
    ("OCEAN_TEX", "موج محيط", "wave", (0.12, 0.45, 0.78), (0.45, 0.85, 0.92), 4.0, 0.18, 0.0),
    ("DESERT_TEX", "كثبان ذهبية", "wave", (0.93, 0.79, 0.55), (0.8, 0.64, 0.42), 5.0, 0.96, 0.0),
    # v24 procedural textures (+24 = 96)
    ("AMBER_TEX", "كهرمان ذهبي", "voronoi", (0.97, 0.72, 0.32), (0.82, 0.48, 0.16), 7.0, 0.2, 0.1),
    ("JADE_TEX", "يشم أخضر", "wave", (0.2, 0.66, 0.48), (0.1, 0.42, 0.32), 5.0, 0.24, 0.05),
    ("QUARTZ_ROSE_TEX", "كوارتز وردي", "voronoi", (0.98, 0.84, 0.86), (0.9, 0.66, 0.96), 8.0, 0.18, 0.05),
    ("ONYX_TEX", "عقيق أسود", "wave", (0.12, 0.12, 0.16), (0.3, 0.3, 0.38), 4.0, 0.16, 0.2),
    ("TURQUOISE_TEX", "فيروز حجري", "voronoi", (0.36, 0.88, 0.82), (0.16, 0.62, 0.66), 9.0, 0.3, 0.0),
    ("MARBLE_BLUE_TEX", "رخام أزرق", "wave", (0.62, 0.76, 0.95), (0.38, 0.52, 0.82), 4.0, 0.22, 0.0),
    ("WALNUT_TEX", "جوز داكن", "wave", (0.46, 0.3, 0.19), (0.3, 0.18, 0.11), 5.0, 0.6, 0.0),
    ("VELVET_EMERALD_TEX", "مخمل زمردي", "noise", (0.16, 0.52, 0.39), (0.08, 0.34, 0.26), 20.0, 0.98, 0.0),
    ("SATIN_SKY_TEX", "ساتان سماوي", "wave", (0.7, 0.88, 0.99), (0.48, 0.72, 0.94), 7.0, 0.36, 0.1),
    ("DENIM_LIGHT_TEX", "جينز فاتح", "checker", (0.52, 0.68, 0.92), (0.36, 0.52, 0.82), 24.0, 0.96, 0.0),
    ("BRONZE_ROSE_TEX", "برونز وردي", "noise", (0.9, 0.63, 0.49), (0.72, 0.46, 0.36), 14.0, 0.3, 1.0),
    ("MINT_METAL_TEX", "معدن نعناعي", "wave", (0.6, 0.95, 0.8), (0.38, 0.78, 0.62), 18.0, 0.28, 1.0),
    ("GLASS_LILAC_TEX", "زجاج ليلكي", "voronoi", (0.86, 0.76, 0.99), (0.66, 0.54, 0.92), 8.0, 0.1, 0.05),
    ("NEON_LILAC_TEX", "نيون ليلكي", "checker", (0.86, 0.66, 1.0), (0.3, 0.18, 0.62), 10.0, 0.42, 0.0),
    ("NEON_AMBER_TEX", "نيون كهرماني", "checker", (1.0, 0.76, 0.34), (0.62, 0.34, 0.08), 10.0, 0.42, 0.0),
    ("CERAMIC_SKY_TEX", "سيراميك سماوي", "checker", (0.7, 0.88, 0.99), (0.94, 0.97, 1.0), 7.0, 0.22, 0.0),
    ("LAGOON_TEX", "بحيرة مرجانية", "wave", (0.36, 0.84, 0.9), (0.98, 0.6, 0.52), 5.0, 0.2, 0.0),
    ("AUTUMN_TEX", "غابة خريفية", "noise", (0.9, 0.6, 0.3), (0.96, 0.78, 0.4), 18.0, 0.92, 0.0),
    ("STARRY_TEX", "صحراء نجوم", "noise", (0.14, 0.18, 0.42), (0.95, 0.82, 0.55), 16.0, 0.7, 0.0),
    ("CORAL_TEX", "شعاب مرجانية", "voronoi", (0.99, 0.62, 0.54), (0.92, 0.4, 0.42), 11.0, 0.55, 0.0),
    ("MIST_TEX", "ضباب جبلي", "wave", (0.78, 0.85, 0.93), (0.52, 0.62, 0.76), 3.0, 0.85, 0.0),
    ("SUNSET_TEX", "غروب شاطئ", "wave", (0.99, 0.68, 0.44), (0.92, 0.42, 0.42), 4.0, 0.55, 0.0),
    ("BUTTERFLY_TEX", "أجنحة فراشة", "voronoi", (0.9, 0.62, 0.95), (0.55, 0.45, 0.95), 9.0, 0.45, 0.15),
    ("GLOBE_TEX", "كرة أرضية", "noise", (0.38, 0.68, 0.95), (0.45, 0.85, 0.55), 6.0, 0.4, 0.0),
    # v25 procedural textures (+24 = 120)
    ('OPAL_TEX', 'أوبال أبيض', 'voronoi', (0.96, 0.94, 0.92), (0.82, 0.85, 0.95), 6.0, 0.18, 0.1),
    ('LAPIS_TEX', 'لازورد ملكي', 'noise', (0.18, 0.3, 0.78), (0.1, 0.18, 0.52), 9.0, 0.24, 0.05),
    ('GARNET_TEX', 'عقيق أحمر', 'voronoi', (0.68, 0.2, 0.3), (0.42, 0.1, 0.18), 8.0, 0.2, 0.05),
    ('PERIDOT_TEX', 'زبرجد أخضر', 'voronoi', (0.68, 0.9, 0.42), (0.42, 0.72, 0.25), 8.0, 0.2, 0.05),
    ('EBONY_TEX', 'خشب أبنوس', 'wave', (0.18, 0.14, 0.12), (0.08, 0.06, 0.05), 6.0, 0.55, 0.0),
    ('TEAK_TEX', 'خشب ساج', 'wave', (0.76, 0.56, 0.36), (0.56, 0.38, 0.22), 5.0, 0.62, 0.0),
    ('BURGUNDY_VELVET_TEX', 'مخمل عنابي', 'noise', (0.52, 0.18, 0.3), (0.34, 0.1, 0.2), 20.0, 0.98, 0.0),
    ('TITANIUM_TEX', 'تيتانيوم مصقول', 'wave', (0.68, 0.71, 0.76), (0.48, 0.51, 0.58), 26.0, 0.3, 1.0),
    ('CHAMPAGNE_METAL_TEX', 'معدن شمبين', 'wave', (0.92, 0.8, 0.58), (0.76, 0.62, 0.4), 20.0, 0.28, 1.0),
    ('AMBER_GLASS_TEX', 'زجاج كهرماني', 'voronoi', (0.97, 0.74, 0.38), (0.85, 0.52, 0.18), 7.0, 0.12, 0.05),
    ('NEON_VIOLET_TEX', 'نيون بنفسجي', 'checker', (0.78, 0.5, 1.0), (0.34, 0.2, 0.68), 10.0, 0.42, 0.0),
    ('NEON_CYAN_TEX', 'نيون سماوي', 'checker', (0.3, 0.94, 0.99), (0.1, 0.45, 0.68), 10.0, 0.42, 0.0),
    ('COBALT_CERAMIC_TEX', 'سيراميك كوبالت', 'checker', (0.24, 0.42, 0.9), (0.92, 0.95, 0.99), 7.0, 0.22, 0.0),
    ('MUSTARD_CERAMIC_TEX', 'سيراميك خردلي', 'brick', (0.92, 0.72, 0.32), (0.76, 0.55, 0.2), 5.0, 0.3, 0.0),
    ('LOTUS_TEX', 'بركة لوتس', 'wave', (0.38, 0.72, 0.78), (0.97, 0.66, 0.82), 5.0, 0.25, 0.0),
    ('MAPLE_TEX', 'غابة قيقب', 'noise', (0.94, 0.52, 0.3), (0.97, 0.74, 0.38), 18.0, 0.92, 0.0),
    ('CLIFF_TEX', 'منحدر ساحلي', 'noise', (0.76, 0.72, 0.66), (0.52, 0.5, 0.46), 8.0, 0.9, 0.0),
    ('BASALT_TEX', 'أعمدة بازلتية', 'voronoi', (0.32, 0.32, 0.36), (0.18, 0.18, 0.22), 7.0, 0.8, 0.0),
    ('CRYSTAL_TEX', 'كريستال بنفسجي', 'voronoi', (0.78, 0.68, 0.99), (0.52, 0.42, 0.88), 9.0, 0.16, 0.1),
    ('TIGER_TEX', 'خطوط نمر', 'wave', (0.96, 0.62, 0.3), (0.22, 0.18, 0.16), 9.0, 0.7, 0.0),
    ('ICE_RINK_TEX', 'جليد حلبة', 'wave', (0.9, 0.96, 0.99), (0.68, 0.85, 0.96), 4.0, 0.14, 0.0),
    ('TERRACE_TEX', 'مدرجات خضراء', 'brick', (0.48, 0.72, 0.42), (0.34, 0.58, 0.32), 4.0, 0.9, 0.0),
    ('CASTLE_STONE_TEX', 'حجر قلعة', 'brick', (0.88, 0.86, 0.8), (0.7, 0.68, 0.62), 4.0, 0.85, 0.0),
    ('ARCH_GOLD_TEX', 'ذهب قوس النصر', 'noise', (0.92, 0.8, 0.58), (0.79, 0.66, 0.42), 10.0, 0.35, 0.7),
    # v26 procedural textures (+24 = 144)
    ('SAPPHIRE_TEX', 'ياقوت أزرق', 'voronoi', (0.18, 0.34, 0.9), (0.1, 0.2, 0.62), 8.0, 0.18, 0.05),
    ('EMERALD_TEX', 'زمرد مشرق', 'voronoi', (0.16, 0.84, 0.52), (0.08, 0.55, 0.34), 8.0, 0.18, 0.05),
    ('RUBY_TEX', 'ياقوت أحمر', 'voronoi', (0.9, 0.22, 0.34), (0.62, 0.12, 0.22), 8.0, 0.18, 0.05),
    ('TOPAZ_TEX', 'توباز أزرق', 'voronoi', (0.48, 0.82, 0.99), (0.28, 0.62, 0.9), 8.0, 0.18, 0.05),
    ('CEDAR_TEX', 'خشب أرز', 'wave', (0.72, 0.5, 0.34), (0.52, 0.34, 0.2), 5.0, 0.64, 0.0),
    ('BIRCH_TEX', 'خشب بتولا', 'wave', (0.92, 0.86, 0.74), (0.76, 0.68, 0.52), 6.0, 0.7, 0.0),
    ('SAPPHIRE_VELVET_TEX', 'مخمل ياقوتي', 'noise', (0.18, 0.3, 0.68), (0.1, 0.18, 0.45), 20.0, 0.98, 0.0),
    ('GUNMETAL_TEX', 'معدن داكن', 'wave', (0.38, 0.41, 0.48), (0.22, 0.24, 0.3), 24.0, 0.36, 1.0),
    ('COPPER_BRIGHT_TEX', 'نحاس مشرق', 'noise', (0.96, 0.58, 0.36), (0.78, 0.4, 0.24), 12.0, 0.28, 1.0),
    ('EMERALD_GLASS_TEX', 'زجاج زمردي', 'voronoi', (0.36, 0.9, 0.62), (0.16, 0.65, 0.42), 7.0, 0.12, 0.05),
    ('NEON_LIME_TEX', 'نيون ليموني', 'checker', (0.74, 1.0, 0.42), (0.35, 0.65, 0.15), 10.0, 0.42, 0.0),
    ('NEON_MAGENTA_TEX', 'نيون ماجنتا', 'checker', (1.0, 0.42, 0.92), (0.68, 0.18, 0.58), 10.0, 0.42, 0.0),
    ('TEAL_CERAMIC_TEX', 'سيراميك فيروزي', 'checker', (0.24, 0.74, 0.74), (0.9, 0.96, 0.96), 7.0, 0.22, 0.0),
    ('CORAL_CERAMIC_TEX', 'سيراميك مرجاني', 'brick', (0.97, 0.6, 0.5), (0.85, 0.42, 0.36), 5.0, 0.3, 0.0),
    ('GEOTHERMAL_TEX', 'ينابيع حرارية', 'wave', (0.55, 0.9, 0.92), (0.92, 0.86, 0.74), 5.0, 0.3, 0.0),
    ('TIDAL_TEX', 'برك مد وجزر', 'noise', (0.42, 0.78, 0.92), (0.65, 0.62, 0.55), 10.0, 0.45, 0.0),
    ('SWAMP_TEX', 'مستنقع سرو', 'noise', (0.42, 0.62, 0.48), (0.26, 0.45, 0.38), 12.0, 0.9, 0.0),
    ('WILDFLOWER_TEX', 'زهور برية', 'noise', (0.55, 0.82, 0.48), (0.97, 0.66, 0.82), 22.0, 0.95, 0.0),
    ('ROCK_ARCH_TEX', 'قوس صخري', 'wave', (0.9, 0.65, 0.48), (0.72, 0.48, 0.32), 6.0, 0.9, 0.0),
    ('BEE_TEX', 'خطوط نحلة', 'wave', (0.99, 0.82, 0.34), (0.24, 0.22, 0.2), 10.0, 0.6, 0.0),
    ('LADYBUG_TEX', 'نقط دعسوقة', 'voronoi', (0.92, 0.34, 0.34), (0.22, 0.2, 0.22), 9.0, 0.4, 0.0),
    ('ALHAMBRA_TEX', 'زخارف الحمراء', 'checker', (0.9, 0.72, 0.55), (0.45, 0.7, 0.62), 9.0, 0.5, 0.1),
    ('BLUE_TILE_TEX', 'بلاط أزرق', 'checker', (0.35, 0.6, 0.92), (0.9, 0.94, 0.99), 8.0, 0.22, 0.0),
    ('CANAL_TEX', 'قناة البندقية', 'wave', (0.38, 0.7, 0.88), (0.62, 0.88, 0.92), 4.0, 0.18, 0.0),    # v27 procedural textures (+24 = 168)
    ('AMETHYST_DEEP_TEX', 'جمشت عميق', 'voronoi', (0.55, 0.35, 0.9), (0.341, 0.217, 0.558), 4.0, 0.2, 0.12),
    ('CITRINE_BRIGHT_TEX', 'سترين ذهبي', 'wave', (0.98, 0.75, 0.3), (0.608, 0.465, 0.186), 6.0, 0.2, 0.12),
    ('AQUAMARINE_CLEAR_TEX', 'أكوامارين', 'noise', (0.45, 0.9, 0.85), (0.279, 0.558, 0.527), 8.0, 0.2, 0.12),
    ('GARNET_DEEP_TEX', 'عقيق أحمر', 'checker', (0.65, 0.12, 0.2), (0.403, 0.074, 0.124), 10.0, 0.2, 0.12),
    ('MARBLE_FOREST_TEX', 'رخام أخضر', 'brick', (0.35, 0.6, 0.5), (0.217, 0.372, 0.31), 12.0, 0.55, 0.0),
    ('TRAVERTINE_CREAM_TEX', 'ترافرتين', 'voronoi', (0.9, 0.84, 0.72), (0.558, 0.521, 0.446), 14.0, 0.55, 0.0),
    ('SLATE_BLUE_TEX', 'أردواز أزرق', 'wave', (0.4, 0.5, 0.62), (0.248, 0.31, 0.384), 4.0, 0.55, 0.0),
    ('WALNUT_WOOD_TEX', 'خشب جوز', 'noise', (0.45, 0.3, 0.2), (0.279, 0.186, 0.124), 6.0, 0.62, 0.0),
    ('TEAK_GOLDEN_TEX', 'خشب ساج', 'checker', (0.7, 0.5, 0.3), (0.434, 0.31, 0.186), 8.0, 0.62, 0.0),
    ('VELVET_PINE_TEX', 'مخمل زمردي', 'brick', (0.15, 0.5, 0.35), (0.093, 0.31, 0.217), 10.0, 0.97, 0.0),
    ('LINEN_DUNE_TEX', 'كتان رملي', 'voronoi', (0.9, 0.85, 0.72), (0.558, 0.527, 0.446), 12.0, 0.97, 0.0),
    ('SILK_ROSE_TEX', 'حرير وردي', 'wave', (0.95, 0.7, 0.75), (0.589, 0.434, 0.465), 14.0, 0.97, 0.0),
    ('METAL_BRONZE_TEX', 'برونز', 'noise', (0.75, 0.5, 0.3), (0.465, 0.31, 0.186), 4.0, 0.3, 0.95),
    ('METAL_PEWTER_TEX', 'بيوتر', 'checker', (0.7, 0.72, 0.75), (0.434, 0.446, 0.465), 6.0, 0.3, 0.95),
    ('GLASS_LAGOON_TEX', 'زجاج مائي', 'brick', (0.45, 0.9, 0.88), (0.279, 0.558, 0.546), 8.0, 0.08, 0.0),
    ('GLASS_AMETHYST_TEX', 'زجاج بنفسجي', 'voronoi', (0.68, 0.5, 0.95), (0.422, 0.31, 0.589), 10.0, 0.08, 0.0),
    ('NEON_CYAN_BRIGHT_TEX', 'نيون سماوي مشرق', 'wave', (0.35, 0.95, 1.0), (0.217, 0.589, 0.62), 12.0, 0.4, 0.0),
    ('NEON_TANGERINE_TEX', 'نيون برتقالي', 'noise', (1.0, 0.55, 0.25), (0.62, 0.341, 0.155), 14.0, 0.4, 0.0),
    ('GLOW_SEAFOAM_TEX', 'توهج نعناعي', 'checker', (0.62, 1.0, 0.85), (0.384, 0.62, 0.527), 4.0, 0.55, 0.0),
    ('GLOW_APRICOT_TEX', 'توهج خوخي', 'brick', (1.0, 0.8, 0.62), (0.62, 0.496, 0.384), 6.0, 0.55, 0.0),
    ('CERAMIC_INDIGO_TEX', 'سيراميك نيلي', 'voronoi', (0.3, 0.35, 0.78), (0.186, 0.217, 0.484), 8.0, 0.24, 0.0),
    ('CERAMIC_EUCALYPTUS_TEX', 'سيراميك مريمية', 'wave', (0.62, 0.75, 0.62), (0.384, 0.465, 0.384), 10.0, 0.24, 0.0),
    ('TERRAZZO_BLUE_TEX', 'تيرازو أزرق', 'noise', (0.72, 0.82, 0.92), (0.446, 0.508, 0.57), 12.0, 0.55, 0.0),
    ('PEARL_BLUSH_TEX', 'لؤلؤ وردي', 'checker', (0.96, 0.82, 0.85), (0.595, 0.508, 0.527), 14.0, 0.2, 0.12),    # v28 procedural textures (+24 = 192)
    ('OPAL_MILK_TEX', 'أوبال أبيض', 'voronoi', (0.94, 0.92, 0.95), (0.583, 0.57, 0.589), 4.0, 0.2, 0.12),
    ('MOONSTONE_BLUE_TEX', 'حجر قمر', 'wave', (0.85, 0.88, 0.95), (0.527, 0.546, 0.589), 6.0, 0.2, 0.12),
    ('TURQUOISE_OCEAN_TEX', 'فيروز عميق', 'noise', (0.2, 0.75, 0.72), (0.124, 0.465, 0.446), 8.0, 0.2, 0.12),
    ('CORAL_GEM_TEX', 'مرجان', 'checker', (0.97, 0.55, 0.45), (0.601, 0.341, 0.279), 10.0, 0.2, 0.12),
    ('MARBLE_SKY_TEX', 'رخام أزرق', 'brick', (0.45, 0.62, 0.85), (0.279, 0.384, 0.527), 12.0, 0.55, 0.0),
    ('GRANITE_BLUSH_TEX', 'جرانيت وردي', 'voronoi', (0.82, 0.68, 0.66), (0.508, 0.422, 0.409), 14.0, 0.55, 0.0),
    ('SANDSTONE_RUST_TEX', 'حجر رملي أحمر', 'wave', (0.82, 0.52, 0.4), (0.508, 0.322, 0.248), 4.0, 0.55, 0.0),
    ('MAHOGANY_WOOD_TEX', 'خشب ماهوجني', 'noise', (0.52, 0.28, 0.2), (0.322, 0.174, 0.124), 6.0, 0.62, 0.0),
    ('PINE_WOOD_TEX', 'خشب صنوبر', 'checker', (0.88, 0.74, 0.52), (0.546, 0.459, 0.322), 8.0, 0.62, 0.0),
    ('VELVET_RUBY_TEX', 'مخمل ياقوتي', 'brick', (0.62, 0.16, 0.28), (0.384, 0.099, 0.174), 10.0, 0.97, 0.0),
    ('CASHMERE_GREY_TEX', 'كشمير رمادي', 'voronoi', (0.78, 0.78, 0.8), (0.484, 0.484, 0.496), 12.0, 0.97, 0.0),
    ('SATIN_IVORY_TEX', 'ساتان عاجي', 'wave', (0.96, 0.92, 0.84), (0.595, 0.57, 0.521), 14.0, 0.97, 0.0),
    ('METAL_BRASS_TEX', 'نحاس أصفر', 'noise', (0.85, 0.68, 0.35), (0.527, 0.422, 0.217), 4.0, 0.3, 0.95),
    ('METAL_NICKEL_TEX', 'نيكل', 'checker', (0.8, 0.82, 0.85), (0.496, 0.508, 0.527), 6.0, 0.3, 0.95),
    ('GLASS_ROSE_TEX', 'زجاج وردي', 'brick', (0.97, 0.7, 0.78), (0.601, 0.434, 0.484), 8.0, 0.08, 0.0),
    ('GLASS_SEAFOAM_TEX', 'زجاج نعناعي', 'voronoi', (0.68, 0.97, 0.85), (0.422, 0.601, 0.527), 10.0, 0.08, 0.0),
    ('NEON_ULTRAVIOLET_TEX', 'نيون بنفسجي مشرق', 'wave', (0.72, 0.45, 1.0), (0.446, 0.279, 0.62), 12.0, 0.4, 0.0),
    ('NEON_LEMON_TEX', 'نيون أصفر', 'noise', (1.0, 0.92, 0.35), (0.62, 0.57, 0.217), 14.0, 0.4, 0.0),
    ('GLOW_AZURE_TEX', 'توهج سماوي', 'checker', (0.62, 0.85, 1.0), (0.384, 0.527, 0.62), 4.0, 0.55, 0.0),
    ('GLOW_SALMON_TEX', 'توهج مرجاني', 'brick', (1.0, 0.62, 0.52), (0.62, 0.384, 0.322), 6.0, 0.55, 0.0),
    ('CERAMIC_OCHRE_TEX', 'سيراميك خردلي', 'voronoi', (0.92, 0.72, 0.32), (0.57, 0.446, 0.198), 8.0, 0.24, 0.0),
    ('CERAMIC_LILAC_TEX', 'سيراميك ليلكي', 'wave', (0.82, 0.72, 0.95), (0.508, 0.446, 0.589), 10.0, 0.24, 0.0),
    ('TERRAZZO_GREEN_TEX', 'تيرازو أخضر', 'noise', (0.75, 0.88, 0.78), (0.465, 0.546, 0.484), 12.0, 0.55, 0.0),
    ('PEARL_CHAMPAGNE_TEX', 'لؤلؤ ذهبي', 'checker', (0.97, 0.88, 0.68), (0.601, 0.546, 0.422), 14.0, 0.2, 0.12),
]


def _texture_material(entry):
    key, arabic, kind, col_a, col_b, scale, rough, metal = entry
    name = "ForgeTex_" + key
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    nodes, links = tree.nodes, tree.links
    for node in list(nodes):
        nodes.remove(node)
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    texcoord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    node_types = {"checker": "ShaderNodeTexChecker",
                  "noise": "ShaderNodeTexNoise",
                  "voronoi": "ShaderNodeTexVoronoi",
                  "wave": "ShaderNodeTexWave",
                  "brick": "ShaderNodeTexBrick"}
    tex = nodes.new(node_types.get(kind, "ShaderNodeTexNoise"))
    if "Scale" in tex.inputs:
        tex.inputs["Scale"].default_value = 5.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*col_a, 1.0)
    ramp.color_ramp.elements[1].color = (*col_b, 1.0)
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    links.new(texcoord.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    fac = None
    for sock in ("Fac", "Color", "Distance"):
        if sock in tex.outputs:
            fac = tex.outputs[sock]
            break
    if fac is not None:
        links.new(fac, ramp.inputs["Fac"])
        links.new(fac, bump.inputs["Height"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if key in ("LAVA", "NEON_GRID", "GALAXY", "AURORA_TEX", "VOLCANO_TEX",
               "NEON_LILAC_TEX", "NEON_AMBER_TEX", "STARRY_TEX", "NEON_VIOLET_TEX", "NEON_CYAN_TEX", "NEON_LIME_TEX", "NEON_MAGENTA_TEX"):
        ekey = ("Emission Color" if "Emission Color" in bsdf.inputs
                else "Emission")
        if ekey in bsdf.inputs:
            links.new(ramp.outputs["Color"], bsdf.inputs[ekey])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def apply_texture(key):
    entry = next((e for e in TEXTURES if e[0] == key), None)
    if entry is None:
        raise ValueError("unknown texture: %s" % key)
    obj = bpy.context.active_object
    if obj is None or not hasattr(obj.data, "materials"):
        # nothing selected: drop a preview sphere with the texture
        if not _call_op("mesh.primitive_uv_sphere_add", radius=1.1,
                        location=(0, 0, 1.2)):
            raise RuntimeError("no active object for texture")
        obj = bpy.context.active_object
    mat = _texture_material(entry)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return mat.name


# ------------------------------------------------------------- models
# Ready-model catalog mirrors forge3d_scenes (419). The full Arabic
# names live in the scenes script; here keys + a compact Arabic index
# for the newest models, the rest display by key.
_MODEL_AR = {
    "CAR": "سيارة", "HOUSE": "منزل", "CASTLE": "قلعة", "ROBOT": "روبوت",
    "DRAGON": "تنين", "PYRAMID": "هرم", "HATSHEPSUT": "معبد حتشبسوت",
    "KARNAK": "معابد الكرنك", "EIFFEL": "برج إيفل", "TAJ_MAHAL": "تاج محل",
    "GREAT_WALL": "سور الصين", "PHARMACY": "صيدلية",
    "DENTAL_CLINIC": "عيادة أسنان", "PHOTO_STUDIO": "استوديو تصوير",
    "LAUNDRY": "مغسلة عصرية", "PET_SHOP": "محل حيوانات",
    "TENNIS_COURT": "ملعب تنس", "GOLF_COURSE": "ملعب جولف",
    "SKATE_PARK": "حديقة تزلج", "FERRIS_WHEEL": "عجلة ملاهي",
    "AIR_CONDITIONER": "مكيف هواء", "WASHING_MACHINE": "غسالة ملابس",
    "MICROWAVE": "ميكروويف", "ELECTRIC_BIKE": "دراجة كهربائية",
    "GAMING_CHAIR": "كرسي ألعاب", "DRAWING_TABLET": "تابلت رسم",
    "GIRAFFE": "زرافة", "PANDA": "باندا", "KOALA": "كوالا",
    "FLAMINGO": "فلامنجو", "PEACOCK": "طاووس", "AMBULANCE": "سيارة إسعاف",
    "SAXOPHONE": "ساكسفون", "CHERRY_BLOSSOM": "أزهار كرز",
    "CACTUS_DESERT": "صحراء صبار", "HOT_SPRING": "ينابيع ساخنة",
    "SALT_FLATS": "مسطحات ملحية", "PINE_FOREST": "غابة صنوبر",
    "TULIP_FIELD": "حقل توليب", "OLIVE_GROVE": "بستان زيتون",
    "LOGO_CUP": "شعار كوب قهوة", "LOGO_GEAR": "شعار ترس",
    "LOGO_HOME": "شعار منزل",
    "NURSERY": "حضانة أطفال",
    "GENERAL_CLINIC": "عيادة عامة",
    "RESTAURANT": "مطعم راقٍ",
    "HOTEL_LOBBY": "بهو فندق",
    "COWORKING": "مساحة عمل مشتركة",
    "SPA": "منتجع صحي",
    "LUXOR_TEMPLE": "معبد الأقصر",
    "SPHINX": "أبو الهول",
    "COLOSSEUM": "الكولوسيوم",
    "BIG_BEN": "ساعة بيج بن",
    "SYDNEY_OPERA": "دار أوبرا سيدني",
    "MOUNT_FUJI": "جبل فوجي",
    "BASKETBALL_COURT": "ملعب كرة سلة",
    "PLATFORM_TOWER": "برج منصات",
    "ARCHERY_RANGE": "ميدان رماية",
    "BILLIARDS": "صالة بلياردو",
    "AIR_PURIFIER": "منقي هواء",
    "ROBOT_ARM": "ذراع روبوت",
    "VR_HEADSET": "نظارة واقع افتراضي",
    "SMART_SPEAKER": "سماعة ذكية",
    "ELECTRIC_KETTLE": "غلاية كهربائية",
    "HAIR_DRYER": "مجفف شعر",
    "LOGO_PAW": "شعار مخلب",
    "LOGO_ANCHOR": "شعار مرساة",
    "LOGO_MOUNTAIN": "شعار جبل",
    "KANGAROO": "كنغر",
    "HIPPO": "فرس نهر",
    "RHINO": "وحيد قرن",
    "ZEBRA": "حمار وحشي",
    "DOLPHIN": "دولفين",
    "WHALE": "حوت أزرق",
    "TRUMPET": "بوق نحاسي",
    "CELLO": "تشيلو",
    "BAOBAB_SAVANNA": "سافانا باوباب",
    "AURORA_LAKE": "بحيرة شفق قطبي",
    "VOLCANIC_ISLAND": "جزيرة بركانية",
    "FJORD": "مضيق فيورد",
    "FLOWER_MEADOW": "مرج زهور",
    "REDWOOD_FOREST": "غابة سيكويا",
    "FISH_ROOM": "غرفة أحواض سمك",
    "DANCE_STUDIO": "استوديو رقص",
    "RECORDING_STUDIO": "استوديو تسجيل",
    "STORAGE_CELLAR": "قبو تخزين",
    "ATTIC_ROOM": "غرفة علّية",
    "STATUE_LIBERTY": "تمثال الحرية",
    "GOLDEN_GATE": "جسر البوابة الذهبية",
    "MOUNT_RUSHMORE": "جبل راشمور",
    "STONEHENGE": "ستونهنج",
    "PARTHENON": "البارثينون",
    "SAINT_BASIL": "كاتدرائية باسيل",
    "VOLLEYBALL_COURT": "ملعب كرة طائرة",
    "MINI_GOLF": "جولف مصغر",
    "DARTS_ROOM": "غرفة سهام",
    "TABLE_TENNIS": "تنس طاولة",
    "COFFEE_GRINDER": "مطحنة قهوة",
    "TOASTER": "محمصة خبز",
    "BLENDER_JUICER": "خلاط عصير",
    "SEWING_MACHINE": "ماكينة خياطة",
    "ELECTRIC_TOOTHBRUSH": "فرشاة أسنان كهربائية",
    "MASSAGE_GUN": "مسدس تدليك",
    "LOGO_BUTTERFLY": "شعار فراشة",
    "LOGO_KEY": "شعار مفتاح",
    "LOGO_GLOBE": "شعار كرة أرضية",
    "GORILLA": "غوريلا",
    "CROCODILE": "تمساح",
    "SEAHORSE": "حصان بحر",
    "JELLYFISH": "قنديل بحر",
    "HARP": "قيثارة",
    "ACCORDION": "أكورديون",
    "BANJO": "بانجو",
    "CORAL_LAGOON": "بحيرة مرجانية",
    "MISTY_MOUNTAINS": "جبال ضبابية",
    "SUNSET_BEACH": "شاطئ غروب",
    "AUTUMN_FOREST": "غابة خريفية",
    "STARRY_DESERT": "صحراء نجوم",
    "SNOW_PEAKS": "قمم ثلجية",
    # v25 models
    'TEA_ROOM': 'غرفة شاي',
    'PRAYER_ROOM': 'غرفة صلاة',
    'WARDROBE_ROOM': 'غرفة ملابس',
    'SERVER_ROOM': 'غرفة خوادم',
    'SUN_ROOM': 'غرفة شمسية',
    'MACHU_PICCHU': 'ماتشو بيتشو',
    'NEUSCHWANSTEIN': 'قلعة نويشفانشتاين',
    'ANGKOR_WAT': 'معبد أنغكور',
    'CHICHEN_ITZA': 'هرم تشيتشن إيتزا',
    'PISA_TOWER': 'برج بيزا المائل',
    'ARC_TRIOMPHE': 'قوس النصر',
    'ICE_HOCKEY': 'هوكي جليد',
    'BOXING_RING': 'حلبة ملاكمة',
    'CLIMBING_WALL': 'جدار تسلق',
    'LASER_TAG': 'ساحة ليزر',
    'STAND_MIXER': 'عجانة مطبخ',
    'SMART_RING': 'خاتم ذكي',
    'GAMING_MOUSE': 'فأرة ألعاب',
    'MECH_KEYBOARD': 'لوحة مفاتيح ميكانيكية',
    'PROJECTOR': 'بروجكتور محمول',
    'SPORT_BOTTLE': 'زجاجة ماء رياضية',
    'LOGO_FOX': 'شعار ثعلب',
    'LOGO_WING': 'شعار جناح',
    'LOGO_FLAME': 'شعار لهب',
    'TIGER': 'نمر',
    'BEAR': 'دب بني',
    'WOLF': 'ذئب',
    'DEER': 'غزال',
    'RABBIT': 'أرنب',
    'SNAKE': 'ثعبان',
    'EAGLE': 'نسر',
    'LOTUS_POND': 'بركة لوتس',
    'MAPLE_FOREST': 'غابة قيقب',
    'COASTAL_CLIFFS': 'منحدرات ساحلية',
    'BASALT_COLUMNS': 'أعمدة بازلتية',
    'CRYSTAL_CAVE': 'كهف كريستال',
    # v26 models
    'PODCAST_STUDIO': 'استوديو بودكاست',
    'GUEST_ROOM': 'غرفة ضيوف',
    'PANTRY': 'مخزن مطبخ',
    'BALCONY_GARDEN': 'شرفة حديقة',
    'MEDITATION_ROOM': 'غرفة تأمل',
    'ALHAMBRA': 'قصر الحمراء',
    'BLUE_MOSQUE': 'المسجد الأزرق',
    'RIALTO_BRIDGE': 'جسر ريالتو',
    'NOTRE_DAME': 'كاتدرائية نوتردام',
    'BRANDENBURG_GATE': 'بوابة براندنبورغ',
    'ACROPOLIS': 'أكروبوليس أثينا',
    'BADMINTON_COURT': 'ملعب ريشة طائرة',
    'HANDBALL_COURT': 'ملعب كرة يد',
    'BASEBALL_FIELD': 'ملعب بيسبول',
    'RUGBY_FIELD': 'ملعب رجبي',
    'SMART_LOCK': 'قفل ذكي',
    'VIDEO_DOORBELL': 'جرس باب ذكي',
    'AIR_HUMIDIFIER': 'مرطب هواء',
    'STEAM_IRON': 'مكواة بخار',
    'HAND_VACUUM': 'مكنسة يدوية',
    'ELECTRIC_GRILL': 'شواية كهربائية',
    'LOGO_TREE': 'شعار شجرة',
    'LOGO_SUN': 'شعار شمس',
    'LOGO_CHAT': 'شعار محادثة',
    'MONKEY': 'قرد',
    'PARROT': 'ببغاء',
    'FROG': 'ضفدع',
    'SPIDER': 'عنكبوت',
    'BEE': 'نحلة',
    'LADYBUG': 'دعسوقة',
    'SNAIL': 'حلزون',
    'GEOTHERMAL_FIELD': 'حقل حراري',
    'TIDAL_POOLS': 'برك مد وجزر',
    'CYPRESS_SWAMP': 'مستنقع سرو',
    'WILDFLOWER_HILL': 'تل زهور برية',
    'ROCK_ARCH': 'قوس صخري',    # v27 models
    'CRAFT_ROOM': 'غرفة حرف يدوية',
    'READING_NOOK': 'ركن قراءة',
    'PET_ROOM': 'غرفة حيوانات أليفة',
    'PLANT_ROOM': 'غرفة نباتات داخلية',
    'HOME_OFFICE_NOOK': 'ركن مكتب منزلي',
    'HAGIA_SOPHIA': 'آيا صوفيا',
    'SAGRADA_FAMILIA': 'ساغرادا فاميليا',
    'BURJ_AL_ARAB': 'برج العرب',
    'TOWER_BRIDGE': 'جسر البرج',
    'ITSUKUSHIMA_GATE': 'بوابة إيتسوكوشيما',
    'CHATEAU_CHENONCEAU': 'قصر شينونسو',
    'FENCING_PISTE': 'ميدان مبارزة',
    'SQUASH_COURT': 'ملعب اسكواش',
    'CRICKET_FIELD': 'ملعب كريكت',
    'SKI_JUMP': 'قفز تزلجي',
    'RICE_COOKER': 'طباخة أرز',
    'FITNESS_BAND': 'سوار لياقة',
    'WIRELESS_EARBUDS': 'سماعات لاسلكية',
    'PORTABLE_SPEAKER': 'مكبر صوت محمول',
    'DESK_FAN': 'مروحة مكتب',
    'ELECTRIC_SHAVER': 'ماكينة حلاقة كهربائية',
    'LOGO_PALM': 'شعار نخلة',
    'LOGO_PYRAMID': 'شعار هرم',
    'LOGO_FALCON': 'شعار صقر',
    'HEDGEHOG': 'قنفذ',
    'SQUIRREL': 'سنجاب',
    'RACCOON': 'راكون',
    'DRAGONFLY': 'يعسوب',
    'CHAMELEON': 'حرباء',
    'PLATYPUS': 'خلد الماء',
    'AXOLOTL': 'أكسولوتل',
    'MUSHROOM_FOREST': 'غابة فطر',
    'KELP_FOREST': 'غابة أعشاب بحرية',
    'GLACIER_LAKE': 'بحيرة جليدية',
    'CANYON_RIVER': 'نهر أخدود',
    'FROZEN_LAKE': 'بحيرة متجمدة',    # v28 models
    'SEWING_ROOM': 'غرفة خياطة',
    'BOARD_GAME_ROOM': 'غرفة ألعاب لوحية',
    'INDOOR_POOL': 'مسبح داخلي',
    'PILATES_STUDIO': 'استوديو بيلاتس',
    'ASTRONOMY_ROOM': 'غرفة فلك',
    'BOROBUDUR': 'بوروبودور',
    'MONT_SAINT_MICHEL': 'مون سان ميشيل',
    'SHEIKH_ZAYED_MOSQUE': 'مسجد الشيخ زايد',
    'GOLDEN_TEMPLE': 'المعبد الذهبي',
    'TABLE_MOUNTAIN': 'جبل الطاولة',
    'VICTORIA_FALLS_BRIDGE': 'جسر شلالات فيكتوريا',
    'CURLING_RINK': 'حلبة كيرلنج',
    'LACROSSE_FIELD': 'ملعب لاكروس',
    'BEACH_SOCCER': 'كرة قدم شاطئية',
    'ROWING_COURSE': 'مضمار تجديف',
    'SLOW_COOKER': 'طباخة بطيئة',
    'WAFFLE_MAKER': 'صانعة وافل',
    'POPCORN_MAKER': 'صانعة فشار',
    'ELECTRIC_BLANKET': 'بطانية كهربائية',
    'MASSAGE_CHAIR': 'كرسي تدليك',
    'SMART_MIRROR': 'مرآة ذكية',
    'LOGO_CAMEL': 'شعار جمل',
    'LOGO_LOTUS': 'شعار لوتس',
    'LOGO_COMPASS': 'شعار بوصلة',
    'OTTER': 'ثعلب الماء',
    'BEAVER': 'قندس',
    'PORCUPINE': 'شيهم',
    'ARMADILLO': 'مدرع',
    'SLOTH': 'كسلان',
    'MEERKAT': 'سرقاط',
    'FENNEC_FOX': 'ثعلب الفنك',
    'CLOUD_FOREST': 'غابة سحابية',
    'TERRACED_VINEYARD': 'كرم مدرج',
    'SALT_MARSH': 'مستنقع ملحي',
    'ALPINE_MEADOW': 'مرج ألبي',
    'BLACK_SAND_BEACH': 'شاطئ رمل أسود',
}


def model_kinds():
    try:
        props = bpy.ops.forge3d.scene.get_rna_type().properties["kind"]
        return [i.identifier for i in props.enum_items]
    except Exception:
        return sorted(_MODEL_AR)


# ------------------------------------------------------------- import
def import_model_file(path):
    ext = os.path.splitext(str(path))[1].lower()
    before = len(bpy.data.objects)
    ok = False
    if ext in (".gltf", ".glb"):
        ok = _call_op("import_scene.gltf", filepath=path)
    elif ext == ".obj":
        ok = (_call_op("wm.obj_import", filepath=path)
              or _call_op("import_scene.obj", filepath=path))
    elif ext == ".fbx":
        ok = _call_op("import_scene.fbx", filepath=path)
    elif ext == ".stl":
        ok = (_call_op("wm.stl_import", filepath=path)
              or _call_op("import_mesh.stl", filepath=path))
    elif ext == ".ply":
        ok = (_call_op("wm.ply_import", filepath=path)
              or _call_op("import_mesh.ply", filepath=path))
    else:
        raise ValueError("unsupported format: %s" % ext)
    if not ok:
        raise RuntimeError("import failed for %s" % path)
    return len(bpy.data.objects) - before


class FORGE3D_OT_import_model(Operator):
    bl_idname = "forge3d.import_model"
    bl_label = A("استيراد موديل من الجهاز")
    bl_description = A("استورد glTF أو GLB أو OBJ أو FBX أو STL أو PLY من جهازك")
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(
        default="*.gltf;*.glb;*.obj;*.fbx;*.stl;*.ply",
        options={"HIDDEN"})

    def invoke(self, context, event):
        try:
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        except Exception:
            return self.execute(context)

    def execute(self, context):
        if not self.filepath:
            self.report({"WARNING"}, A("اختر ملف موديل أولًا"))
            return {"CANCELLED"}
        try:
            added = import_model_file(self.filepath)
        except Exception as exc:
            self.report({"WARNING"}, A("فشل الاستيراد") + ": %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, A("استُورد الموديل") + " (+%d)" % added)
        return {"FINISHED"}


# ------------------------------------------------------------- Sketchfab
# v23: Arabic Sketchfab search translation + license labels/filters.
_AR_QUERY = {
    "سيارة": "car", "سيارات": "cars", "منزل": "house", "منازل": "houses",
    "بيت": "house", "روبوت": "robot", "روبوتات": "robots", "شجرة": "tree",
    "أشجار": "trees", "قطة": "cat", "كلب": "dog", "حصان": "horse",
    "تنين": "dragon", "سفينة": "ship", "طائرة": "airplane", "قطار": "train",
    "كرسي": "chair", "طاولة": "table", "مصباح": "lamp", "هاتف": "phone",
    "دراجة": "bicycle", "مدينة": "city", "قلعة": "castle", "معبد": "temple",
    "هرم": "pyramid", "جسر": "bridge", "برج": "tower", "شخصية": "character",
    "سلاح": "weapon", "سيف": "sword", "درع": "shield", "خوذة": "helmet",
    "حيوان": "animal", "طائر": "bird", "سمكة": "fish", "زهرة": "flower",
    "جبل": "mountain", "غابة": "forest", "بحر": "ocean", "فضاء": "space",
    "صاروخ": "rocket", "كوكب": "planet", "لعبة": "game", "غرفة": "room",
    "مطبخ": "kitchen", "حمام": "bathroom", "حديقة": "garden",
    "مكتب": "office", "مدرسة": "school", "مستشفى": "hospital",
    "جيتار": "guitar", "بيانو": "piano", "كاميرا": "camera",
    "ساعة": "watch", "حقيبة": "bag", "حذاء": "shoe", "نظارة": "glasses",
    'نمر': 'tiger',
    'دب': 'bear',
    'ذئب': 'wolf',
    'غزال': 'deer',
    'أرنب': 'rabbit',
    'ثعبان': 'snake',
    'نسر': 'eagle',
    'قوس': 'arch',
    'خوادم': 'server',
    'ملاكمة': 'boxing',
    'تسلق': 'climbing',
    'عجانة': 'mixer',
    'خاتم': 'ring',
    'قرد': 'monkey',
    'ببغاء': 'parrot',
    'ضفدع': 'frog',
    'عنكبوت': 'spider',
    'نحلة': 'bee',
    'حلزون': 'snail',
    'قصر': 'palace',
    'مسجد': 'mosque',
    'كاتدرائية': 'cathedral',
    'بوابة': 'gate',
    'قفل': 'lock',
    'شواية': 'grill',    'قنفذ': 'hedgehog',
    'سنجاب': 'squirrel',
    'راكون': 'raccoon',
    'يعسوب': 'dragonfly',
    'حرباء': 'chameleon',
    'فطر': 'mushroom',
    'نخلة': 'palm',
    'صقر': 'falcon',
    'مروحة': 'fan',
    'سماعات': 'earbuds',
    'مكبر': 'speaker',
    'مبارزة': 'fencing',
    'اسكواش': 'squash',
    'كريكت': 'cricket',
    'تزلج': 'skiing',    'قندس': 'beaver',
    'شيهم': 'porcupine',
    'مدرع': 'armadillo',
    'كسلان': 'sloth',
    'سرقاط': 'meerkat',
    'فنك': 'fennec',
    'وافل': 'waffle',
    'فشار': 'popcorn',
    'مرآة': 'mirror',
    'بوصلة': 'compass',
    'كيرلنج': 'curling',
    'تجديف': 'rowing',
    'شلال': 'waterfall',
    'كرم': 'vineyard',
    'مرج': 'meadow',
}
_LICENSE_AR = {
    "cc0": "ملك عام — استخدام حر", "cc-by": "نسب العمل لصاحبه",
    "cc-by-sa": "نسب + مشاركة بالمثل", "cc-by-nc": "نسب + غير تجاري",
    "cc-by-nc-sa": "نسب + غير تجاري + مشاركة بالمثل",
    "cc-by-nd": "نسب + بلا تعديل",
    "cc-by-nc-nd": "نسب + غير تجاري + بلا تعديل",
    "free": "مجاني", "editorial": "تحريري فقط",
    "cc-attribution": "نسب العمل لصاحبه",
    "cc-attribution-sharealike": "نسب + مشاركة بالمثل",
    "cc-attribution-noncommercial": "نسب + غير تجاري",
    "cc-attribution-noderivs": "نسب + بلا تعديل",
    "cc0-1.0": "ملك عام — استخدام حر",
}
def translate_query(query):
    words = str(query or "").strip().split()
    if not words:
        return "car"
    return " ".join(_AR_QUERY.get(w, w) for w in words)
def license_arabic(slug):
    key = str(slug or "").strip().lower().replace(" ", "-")
    return _LICENSE_AR.get(key, "ترخيص: " + str(slug or "غير مذكور"))


def sketchfab_search(query, token="", license_filter="ALL",
                     downloadable_only=True, sort="RELEVANCE"):
    """Public Sketchfab search for downloadable models. Works without
    a token for search; download needs the user's own token."""
    q = urllib.parse.quote(translate_query(query))
    url = ("https://api.sketchfab.com/v3/search?type=models"
           + ("&downloadable=true" if downloadable_only else "")
           + "&count=48&q=" + q)
    headers = {"User-Agent": "Forge3D-Studio"}
    if token:
        headers["Authorization"] = "Token " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = []
    for item in data.get("results", []):
        license_info = item.get("license") or {}
        user = item.get("user") or {}
        results.append({
            "uid": item.get("uid", ""),
            "name": item.get("name", ""),
            "author": user.get("displayName") or user.get("username", ""),
            "license": license_info.get("slug")
                       or license_info.get("label", ""),
            "isDownloadable": bool(item.get("isDownloadable")),
            "faceCount": item.get("faceCount", 0),
            "viewerUrl": item.get("viewerUrl", ""),
        })
    if downloadable_only:
        results = [r for r in results if r["isDownloadable"]]
    wanted = str(license_filter or "ALL").lower()
    aliases = {"cc-by": ("cc-by", "cc-attribution"),
               "cc0": ("cc0", "cc0-1.0")}
    if wanted not in ("all", ""):
        ok = aliases.get(wanted, (wanted,))
        results = [r for r in results
                   if str(r["license"]).lower().replace(" ", "-") in ok]
    if sort == "FACES_ASC":
        results.sort(key=lambda r: int(r.get("faceCount") or 0))
    elif sort == "FACES_DESC":
        results.sort(key=lambda r: -int(r.get("faceCount") or 0))
    elif sort == "NAME":
        results.sort(key=lambda r: str(r.get("name", "")).lower())
    return results


def sketchfab_download(uid, token):
    """Download a downloadable model with the USER's own Sketchfab
    token, then import its glTF. Token is session-only, never stored
    in code, never printed."""
    if not token:
        raise ValueError("Sketchfab token required (your own account)")
    url = "https://api.sketchfab.com/v3/models/%s/download" % uid
    req = urllib.request.Request(url, headers={
        "User-Agent": "Forge3D-Studio",
        "Authorization": "Token " + token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        info = json.loads(resp.read().decode("utf-8"))
    gltf = info.get("gltf") or {}
    download_url = gltf.get("url", "")
    if not download_url:
        raise RuntimeError("Sketchfab returned no glTF download url")
    folder = tempfile.mkdtemp(prefix="forge3d-sketchfab-")
    archive = os.path.join(folder, "model.zip")
    req2 = urllib.request.Request(download_url, headers={
        "User-Agent": "Forge3D-Studio"})
    with urllib.request.urlopen(req2, timeout=120) as resp, \
            open(archive, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(folder)
    target = None
    for root, _dirs, files in os.walk(folder):
        for name in files:
            if name.lower().endswith((".gltf", ".glb")):
                target = os.path.join(root, name)
                break
        if target:
            break
    if not target:
        raise RuntimeError("downloaded archive has no glTF/GLB")
    return import_model_file(target)


class FORGE3D_OT_texture_apply(Operator):
    bl_idname = "forge3d.texture_apply"
    bl_label = A("تطبيق خامة")
    bl_description = A("طبّق هذه الخامة الإجرائية على المجسّم النشط بنقرة")
    bl_options = {"REGISTER", "UNDO"}

    kind: StringProperty()

    def execute(self, context):
        try:
            name = apply_texture(self.kind)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, A("طُبّقت الخامة") + ": " + name)
        return {"FINISHED"}


class FORGE3D_OT_sketchfab_search(Operator):
    bl_idname = "forge3d.sketchfab_search"
    bl_label = A("بحث سكتش فاب")
    bl_description = A("ابحث في موديلات سكتش فاب القابلة للتنزيل")
    bl_options = {"REGISTER"}

    query: StringProperty(name=A("كلمة البحث"), default="سيارة")
    license_filter: EnumProperty(items=[
        ("ALL", A("كل التراخيص"), ""), ("cc0", A("ملك عام حر"), ""),
        ("cc-by", A("نسب العمل لصاحبه"), ""),
        ("cc-by-sa", A("نسب ومشاركة بالمثل"), ""),
        ("cc-by-nc", A("غير تجاري"), ""),
        ("cc-by-nd", A("بلا تعديل"), "")], default="ALL")
    sort: EnumProperty(items=[
        ("RELEVANCE", A("الأقرب للبحث"), ""),
        ("FACES_ASC", A("وجوه أقل أولًا"), ""),
        ("FACES_DESC", A("وجوه أكثر أولًا"), ""),
        ("NAME", A("حسب الاسم"), "")], default="RELEVANCE")
    downloadable_only: BoolProperty(name=A("قابل للتنزيل فقط"),
                                    default=True)

    def execute(self, context):
        try:
            _SKETCHFAB["results"] = sketchfab_search(
                self.query, license_filter=self.license_filter,
                downloadable_only=self.downloadable_only,
                sort=self.sort)
            _SKETCHFAB["query"] = self.query + " ← " + translate_query(self.query)
            _SKETCHFAB["error"] = ""
            _SKETCHFAB["status"] = "ok"
        except Exception as exc:
            _SKETCHFAB["results"] = []
            _SKETCHFAB["error"] = str(exc)[:160]
            _SKETCHFAB["status"] = "error"
            self.report({"WARNING"}, A("فشل بحث سكتش فاب"))
            return {"CANCELLED"}
        self.report({"INFO"}, A("نتائج سكتش فاب") + ": %d"
                    % len(_SKETCHFAB["results"]))
        return {"FINISHED"}


class FORGE3D_OT_sketchfab_download(Operator):
    bl_idname = "forge3d.sketchfab_download"
    bl_label = A("تنزيل من سكتش فاب")
    bl_description = A("نزّل الموديل بحسابك وتوكنك أنت مع احترام ترخيصه ونسبه")
    bl_options = {"REGISTER", "UNDO"}

    uid: StringProperty()
    model_name: StringProperty()
    author: StringProperty()
    license_slug: StringProperty()

    def execute(self, context):
        token = ""
        try:
            token = context.scene.forge_sketchfab_token or ""
        except Exception:
            token = ""
        if not token:
            self.report({"WARNING"},
                        A("أدخل توكن سكتش فاب الخاص بك أولًا"))
            return {"CANCELLED"}
        try:
            added = sketchfab_download(self.uid, token)
        except Exception as exc:
            self.report({"WARNING"}, A("فشل التنزيل") + ": %s" % exc)
            return {"CANCELLED"}
        self.report({"INFO"}, A("نُزّل واستُورد") + " (+%d) — " % added
                    + A("صاحب الموديل") + ": " + self.author
                    + " (" + self.license_slug + ")")
        return {"FINISHED"}


# ------------------------------------------------------------- library UI
class FORGE3D_OT_library_home(Operator):
    """مكتبات الخامات والموديلات وسكتش فاب"""
    bl_idname = "forge3d.library_home"
    bl_label = A("المكتبات — خامات وموديلات")
    bl_description = A("خامات إجرائية وموديلات جاهزة واستيراد وسكتش فاب")
    bl_options = {"REGISTER"}

    section: EnumProperty(items=[
        ("TEXTURES", A("خامات ومواد"), ""),
        ("MODELS", A("موديلات جاهزة"), ""),
        ("IMPORT", A("استيراد من الجهاز"), ""),
        ("SKETCHFAB", A("سكتش فاب"), ""),
    ], default="TEXTURES")
    page: IntProperty(default=0, min=0, max=40)
    query: StringProperty(name=A("بحث"), default="")

    def invoke(self, context, event):
        return _invoke_popup(context, self, 760)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("مكتبات Forge 3D"), icon="MATERIAL")
        row = layout.row(align=True)
        row.scale_y = 1.9
        for key, label in (("TEXTURES", "خامات"), ("MODELS", "موديلات"),
                           ("IMPORT", "استيراد"),
                           ("SKETCHFAB", A("سكتش فاب"))):
            op = row.operator("forge3d.library_home", text=A(label))
            op.section = key
        layout.separator()
        if self.section == "TEXTURES":
            self._draw_textures(layout)
        elif self.section == "MODELS":
            self._draw_models(layout)
        elif self.section == "IMPORT":
            self._draw_import(layout)
        else:
            self._draw_sketchfab(layout)
        _draw_close_row(layout)

    def _page_row(self, layout, section, page, pages):
        row = layout.row(align=True)
        row.scale_y = 1.55
        if page > 0:
            op = row.operator("forge3d.library_home", text=A("السابق"))
            op.section = section; op.page = page - 1; op.query = self.query
        row.label(text=A("صفحة") + " %d / %d" % (page + 1, pages))
        if page + 1 < pages:
            op = row.operator("forge3d.library_home", text=A("التالي"))
            op.section = section; op.page = page + 1; op.query = self.query

    def _draw_textures(self, layout):
        layout.label(text=A("خامات ومواد إجرائية") + " (%d) — "
                     % len(TEXTURES) + A("طبّق بنقرة"))
        layout.label(text=A("معاينة أوضح: الاسم ونوع النقش واللمعة تحت كل صف"))
        layout.prop(self, "query", text=A("ابحث عن خامة"))
        items = [e for e in TEXTURES
                 if not self.query or self.query in e[1]
                 or self.query.lower() in e[0].lower()]
        per = 18
        pages = max(1, (len(items) + per - 1) // per)
        page = min(self.page, pages - 1)
        kind_ar = {"wave": "موجي", "noise": "منقط", "voronoi": "خلوي",
                   "checker": "مربعات", "brick": "طوبي"}
        for i in range(page * per, min(len(items), (page + 1) * per), 3):
            row = layout.row(align=True)
            row.scale_y = 1.75
            for entry in items[i:i + 3]:
                op = row.operator("forge3d.texture_apply",
                                  text=A(entry[1]))
                op.kind = entry[0]
            info = layout.row(align=True)
            for entry in items[i:i + 3]:
                info.label(text=A(kind_ar.get(entry[2], entry[2]))
                           + " • " + A("لمعة") + " %d%%"
                           % int((1.0 - entry[6]) * 100))
        self._page_row(layout, "TEXTURES", page, pages)

    def _draw_models(self, layout):
        kinds = model_kinds()
        layout.label(text=A("موديلات ومشاهد جاهزة") + " (%d) — "
                     % len(kinds) + A("ابنِ بنقرة"))
        layout.prop(self, "query", text=A("ابحث عن موديل"))
        items = [k for k in kinds
                 if not self.query or self.query in _MODEL_AR.get(k, "")
                 or self.query.lower() in k.lower()]
        per = 18
        pages = max(1, (len(items) + per - 1) // per)
        page = min(self.page, pages - 1)
        shown = items[page * per:(page + 1) * per]
        for i in range(0, len(shown), 3):
            row = layout.row(align=True)
            row.scale_y = 1.75
            for kind in shown[i:i + 3]:
                label = _MODEL_AR.get(kind, kind.replace("_", " ").title())
                op = row.operator("forge3d.scene", text=A(label))
                op.kind = kind
        self._page_row(layout, "MODELS", page, pages)

    def _draw_import(self, layout):
        layout.label(text=A("استيراد موديل من جهازك"), icon="IMPORT")
        layout.label(text="glTF / GLB / OBJ / FBX / STL / PLY")
        row = layout.row(align=True)
        row.scale_y = 2.4
        row.operator("forge3d.import_model",
                     text=A("اختر ملف موديل من الجهاز"), icon="FILE_FOLDER")
        layout.label(text=A("يُستورد مباشرة إلى المشهد الحالي"))

    def _draw_sketchfab(self, layout):
        layout.label(text=A("سكتش فاب — موديلات قابلة للتنزيل"),
                     icon="WORLD")
        layout.label(text=A("البحث عام، والتنزيل بحسابك وتوكنك أنت"))
        layout.label(text=A("احترم ترخيص كل موديل وانسبه لصاحبه"))
        try:
            layout.prop(bpy.context.scene, "forge_sketchfab_token",
                        text=A("توكن سكتش فاب الخاص بك"))
        except Exception:
            pass
        layout.label(text=A("التوكن للجلسة فقط ولا يُحفظ في الكود"))
        layout.prop(self, "query", text=A("ابحث بالعربي أو الإنجليزي"))
        srow = layout.row(align=True)
        srow.scale_y = 1.8
        op = srow.operator("forge3d.sketchfab_search",
                           text=A("ابحث الآن"), icon="VIEWZOOM")
        op.query = self.query or "سيارة"
        op.license_filter = "ALL"; op.downloadable_only = True
        frow = layout.row(align=True)
        frow.scale_y = 1.55
        for lic, label in (("ALL", "كل التراخيص"), ("cc0", "ملك عام"),
                           ("cc-by", "نسب لصاحبه"),
                           ("cc-by-sa", "مشاركة بالمثل"),
                           ("cc-by-nd", "بلا تعديل"),
                           ("cc-by-nc", "غير تجاري")):
            op = frow.operator("forge3d.sketchfab_search", text=A(label))
            op.query = self.query or "سيارة"
            op.license_filter = lic; op.downloadable_only = True
        row = layout.row(align=True)
        row.scale_y = 1.8
        for query, label in (("سيارة", "سيارات"), ("منزل", "منازل"),
                             ("روبوت", "روبوتات"), ("شجرة", "أشجار")):
            op = row.operator("forge3d.sketchfab_search", text=A(label))
            op.query = query
        row2 = layout.row(align=True)
        row2.scale_y = 1.8
        for query, label in (("قرد", "قرود"), ("قصر", "قصور"),
                             ("مسجد", "مساجد"), ("نحلة", "نحل")):
            op = row2.operator("forge3d.sketchfab_search", text=A(label))
            op.query = query
        row3 = layout.row(align=True)
        row3.scale_y = 1.8
        for query, label in (('قنفذ', 'قنافذ'), ('سنجاب', 'سناجب'), ('نخلة', 'نخيل'), ('صقر', 'صقور')):
            op = row3.operator("forge3d.sketchfab_search", text=A(label))
            op.query = query
        row4 = layout.row(align=True)
        row4.scale_y = 1.8
        for query, label in (('شلال', 'شلالات'), ('مرآة', 'مرايا'), ('بوصلة', 'بوصلات'), ('كسلان', 'كسلان')):
            op = row4.operator("forge3d.sketchfab_search", text=A(label))
            op.query = query
        srow2 = layout.row(align=True)
        srow2.scale_y = 1.55
        for sort, label in (("FACES_ASC", "وجوه أقل"),
                            ("FACES_DESC", "وجوه أكثر"),
                            ("NAME", "حسب الاسم")):
            op = srow2.operator("forge3d.sketchfab_search", text=A(label))
            op.query = self.query or "سيارة"
            op.sort = sort
        if _SKETCHFAB["status"] == "error":
            layout.label(text=A("فشل البحث") + ": " + _SKETCHFAB["error"],
                         icon="ERROR")
        results = _SKETCHFAB["results"]
        if results:
            layout.label(text=A("نتائج") + " «" + _SKETCHFAB["query"]
                         + "» (%d)" % len(results))
            for item in results[:6]:
                box = layout.box()
                box.label(text=item["name"][:56])
                box.label(text=A("صاحب الموديل") + ": "
                          + item["author"][:40] + " — "
                          + A("الترخيص") + ": "
                          + A(license_arabic(item["license"]))
                          + " • " + A("قابل للتنزيل")
                          + " • %d " % int(item.get("faceCount") or 0)
                          + A("وجه"))
                row = box.row(align=True)
                row.scale_y = 1.8
                op = row.operator("forge3d.sketchfab_download",
                                  text=A("تنزيل بتوكني"), icon="IMPORT")
                op.uid = item["uid"]
                op.model_name = item["name"]
                op.author = item["author"]
                op.license_slug = item["license"]
        else:
            layout.label(text=A("اختر تصنيفًا للبحث أو ابحث من الأدوات"))

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_PT_library(Panel):
    bl_idname = "FORGE3D_PT_library"
    bl_label = A("9 المكتبات")
    bl_options = {"DEFAULT_CLOSED"}
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"
    bl_order = 9

    def draw(self, context):
        layout = self.layout
        layout.scale_y = 2.2
        for section, label, icon in (
                ("TEXTURES", "خامات ومواد", "MATERIAL"),
                ("MODELS", "موديلات جاهزة", "OBJECT_DATA"),
                ("IMPORT", "استيراد من الجهاز", "IMPORT"),
                ("SKETCHFAB", A("سكتش فاب"), "WORLD")):
            op = layout.operator("forge3d.library_home", text=A(label),
                                 icon=icon)
            op.section = section


_CLASSES = (FORGE3D_OT_import_model, FORGE3D_OT_texture_apply,
            FORGE3D_OT_sketchfab_search, FORGE3D_OT_sketchfab_download,
            FORGE3D_OT_library_home,
            FORGE3D_PT_library)


def register():
    try:
        bpy.types.Scene.forge_sketchfab_token = StringProperty(
            name=A("توكن سكتش فاب"), subtype="PASSWORD",
            options={"SKIP_SAVE"})
    except Exception:
        pass
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            try:
                bpy.utils.unregister_class(cls)
                bpy.utils.register_class(cls)
            except Exception:
                print("Forge Library: cannot register %s: %s"
                      % (cls.__name__, exc))
    print("Forge 3D Library v28: %d textures, models, import, Sketchfab"
          % len(TEXTURES))


def unregister():
    try:
        del bpy.types.Scene.forge_sketchfab_token
    except Exception:
        pass
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
