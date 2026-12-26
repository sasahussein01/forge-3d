# Forge 3D v28 — واجهة عربية كاملة، هاتف أولًا، ثيم داكن ذهبي
# SPDX-License-Identifier: GPL-3.0-or-later
"""واجهة هاتف كاملة: أزرار لمس ضخمة، شريط أدوات كبير، شاشة بداية
Forge 3D فيها 419 مشهدًا وموديلًا مصنفًا وبحث أدوات عربي 2326 أداة،
بلا قوائم سطح مكتب صغيرة وبلا ازدحام (أقسام بتبويبات داخل الحوار).

Defensive: every step is isolated; a failure never blocks startup.
Loads after forge3d_phone.py / forge3d_stage_d.py (alphabetical) and
reuses their operators (forge3d.template / material / lighting /
model_action / sculpt_tool / shortcut / export_one_tap ...), plus the
siblings when present: forge3d.scene (forge3d_scenes.py, 239 scenes)
and forge3d.tool_search (forge3d_tools.py, Arabic tool search). Every
use of those two is hasattr/try-guarded: without them the home screen
falls back to the classic templates/shapes and never breaks.
"""

import os

import bpy
from bpy.app.handlers import persistent
from bpy.types import Header, Operator, Panel

bl_info = {
    "name": "Forge 3D",
    "author": "Forge 3D",
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": "Forge 3D: ﺔﻴﺒﻫﺫ ﺔﺴﻤﻠﺑ ﺉﺩﺎﻫ ﻦﻛﺍﺩ ﻢﻴﺛ ،ﻲﺑﺮﻋ ﺕﺍﻭﺩﺃ ﺚﺤﺑﻭ ﺓﺰﻫﺎﺟ ﺪﻫﺎﺸﻣ ،ﺔﻤﺨﺿ ﺲﻤﻟ ﺭﺍﺭﺯﺃ ،ﻒﺗﺎﻬﻠﻟ ﺔﻠﻣﺎﻛ ﺔﻴﺑﺮﻋ ﺔﻬﺟﺍﻭ.",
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


def _icon_btn(layout, idname, icon):
    """Icon-only button (v18 bars): no label to clip or ellipsize.

    The Arabic tooltip comes from the operator's bl_description, so
    icon-only buttons must point at our FORGE3D_OT_touch_* wrappers
    (core transform/undo operators only carry English tooltips).
    Returns props or None; never retries text="" without an icon,
    which would leave an invisible button.
    """
    if not _op_exists(idname):
        return None
    try:
        return layout.operator(idname, text="", icon=icon)
    except Exception:
        return None


def _icon_or_label(layout, wrapper, label, icon, fallback=None):
    """Icon-only wrapper button, else a labelled fallback button."""
    if _icon_btn(layout, wrapper, icon) is not None:
        return True
    return _btn(layout, fallback or wrapper, label, icon) is not None


def _btn_text(layout, idname, text):
    """v22 bar button: text only, no icon, padded with spaces — the
    header text layout mis-measures the initial Arabic letter width
    and clips it (بداية→داية, بحث→حث); padding absorbs the clip."""
    return _btn(layout, idname, "  " + text + "  ", None)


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
    ("PYRAMID", "أهرامات", "MESH_CONE"),
    ("ROCKET", "صاروخ", "RENDER_STILL"),
    ("SNOWMAN", "رجل ثلج", "MESH_UVSPHERE"),
    ("DESK_SET", "مكتب صغير", "CAMERA_DATA"),
    ("PYRAMIDS", "أهرامات", "MESH_CONE"),
    ("BALLOON", "منطاد", "MESH_UVSPHERE"),
    ("TEMPLE", "معبد مصري", "HOME"),
    ("FELUCCA", "فلوكة النيل", "WORLD"),
    ("DRAGON", "تنين", "MESH_CONE"),
    ("PENGUIN", "بطريق", "WORLD"),
    # v20 Arabic templates
    ("CAIRO_TOWER", "برج القاهرة", "HOME"),
    ("LIBRARY", "مكتبة الإسكندرية", "HOME"),
    ("MARKET", "خان الخليلي", "HOME"),
    ("BRIDGE", "كوبري قصر النيل", "WORLD"),
    ("MAZE", "متاهة لعبة", "MESH_CUBE"),
    ("KART", "سباق كارت", "AUTO"),
    ("OWL", "بومة ليلية", "MESH_UVSPHERE"),
    ("FOX", "ثعلب", "MESH_UVSPHERE"),
    ("TURTLE", "سلحفاة بحرية", "MESH_UVSPHERE"),
    ("SPACE_ROCKET", "صاروخ فضائي", "RENDER_STILL"),
    ("TRUCK", "شاحنة توصيل", "AUTO"),
    ("BUS", "أتوبيس مدرسي", "AUTO"),
    # v21 Arabic templates
    ("ABU_SIMBEL", "أبو سمبل", "HOME"),
    ("QAITBAY", "قلعة قايتباي", "HOME"),
    ("PETRA", "خزنة البتراء", "HOME"),
    ("BURJ_KHALIFA", "برج خليفة", "HOME"),
    ("HOME_CINEMA", "سينما منزلية", "CAMERA_DATA"),
    ("FLOWER_SHOP", "محل ورد", "HOME"),
    ("FOOTBALL", "استاد كرة قدم", "WORLD"),
    ("CHESS", "رقعة شطرنج", "MESH_CUBE"),
    ("DRONE", "درون تصوير", "CAMERA_DATA"),
    ("CAMEL", "جمل صحراوي", "MESH_UVSPHERE"),
    ("LAVENDER", "حقل لافندر", "MESH_UVSPHERE"),
    ("GLACIER", "نهر جليدي", "MESH_CONE"),
    # v22 Arabic templates
    ("HATSHEPSUT", "معبد حتشبسوت", "HOME"),
    ("KARNAK", "معابد الكرنك", "HOME"),
    ("EIFFEL", "برج إيفل", "HOME"),
    ("PHARMACY", "صيدلية", "HOME"),
    ("PHOTO_STUDIO", "استوديو تصوير", "CAMERA_DATA"),
    ("FERRIS_WHEEL", "عجلة ملاهي", "WORLD"),
    ("TENNIS_COURT", "ملعب تنس", "WORLD"),
    ("GIRAFFE", "زرافة", "MESH_UVSPHERE"),
    ("PANDA", "باندا", "MESH_UVSPHERE"),
    ("FLAMINGO", "فلامنجو", "MESH_UVSPHERE"),
    ("CHERRY_BLOSSOM", "أزهار كرز", "WORLD"),
    ("AMBULANCE", "سيارة إسعاف", "AUTO"),
    # v23 Arabic templates
    ("LUXOR_TEMPLE", "معبد الأقصر", "HOME"),
    ("SPHINX", "أبو الهول", "HOME"),
    ("COLOSSEUM", "الكولوسيوم", "HOME"),
    ("BIG_BEN", "ساعة بيج بن", "HOME"),
    ("SYDNEY_OPERA", "دار أوبرا سيدني", "HOME"),
    ("RESTAURANT", "مطعم راقٍ", "HOME"),
    ("HOTEL_LOBBY", "بهو فندق", "HOME"),
    ("BASKETBALL", "ملعب سلة", "WORLD"),
    ("KANGAROO", "كنغر", "MESH_UVSPHERE"),
    ("DOLPHIN", "دولفين", "MESH_UVSPHERE"),
    ("AURORA_LAKE", "بحيرة شفق", "WORLD"),
    ("REDWOOD", "غابة سيكويا", "WORLD"),
    # v24 Arabic templates
    ("STATUE_LIBERTY", "تمثال الحرية", "HOME"),
    ("GOLDEN_GATE", "جسر البوابة الذهبية", "WORLD"),
    ("STONEHENGE", "ستونهنج", "HOME"),
    ("PARTHENON", "البارثينون", "HOME"),
    ("SAINT_BASIL", "كاتدرائية باسيل", "HOME"),
    ("VOLLEYBALL", "ملعب طائرة", "WORLD"),
    ("MINI_GOLF", "جولف مصغر", "WORLD"),
    ("GORILLA", "غوريلا", "MESH_UVSPHERE"),
    ("CROCODILE", "تمساح", "MESH_UVSPHERE"),
    ("JELLYFISH", "قنديل بحر", "MESH_UVSPHERE"),
    ("CORAL_LAGOON", "بحيرة مرجانية", "WORLD"),
    ("AUTUMN_FOREST", "غابة خريفية", "WORLD"),
    # v25 Arabic templates
    ('MACHU_PICCHU', 'ماتشو بيتشو', 'HOME'),
    ('NEUSCHWANSTEIN', 'قلعة نويشفانشتاين', 'HOME'),
    ('ANGKOR_WAT', 'معبد أنغكور', 'HOME'),
    ('CHICHEN_ITZA', 'هرم تشيتشن إيتزا', 'HOME'),
    ('PISA_TOWER', 'برج بيزا المائل', 'HOME'),
    ('ARC_TRIOMPHE', 'قوس النصر', 'HOME'),
    ('ICE_HOCKEY', 'هوكي جليد', 'WORLD'),
    ('BOXING_RING', 'حلبة ملاكمة', 'WORLD'),
    ('CLIMBING_WALL', 'جدار تسلق', 'WORLD'),
    ('LASER_TAG', 'ساحة ليزر', 'WORLD'),
    ('STAND_MIXER', 'عجانة مطبخ', 'HOME'),
    ('SMART_RING', 'خاتم ذكي', 'HOME'),
    # v26 Arabic templates
    ('ALHAMBRA', 'قصر الحمراء', 'HOME'),
    ('BLUE_MOSQUE', 'المسجد الأزرق', 'HOME'),
    ('RIALTO_BRIDGE', 'جسر ريالتو', 'HOME'),
    ('NOTRE_DAME', 'كاتدرائية نوتردام', 'HOME'),
    ('BRANDENBURG_GATE', 'بوابة براندنبورغ', 'HOME'),
    ('ACROPOLIS', 'أكروبوليس أثينا', 'HOME'),
    ('BADMINTON_COURT', 'ملعب ريشة طائرة', 'WORLD'),
    ('HANDBALL_COURT', 'ملعب كرة يد', 'WORLD'),
    ('BASEBALL_FIELD', 'ملعب بيسبول', 'WORLD'),
    ('RUGBY_FIELD', 'ملعب رجبي', 'WORLD'),
    ('SMART_LOCK', 'قفل ذكي', 'HOME'),
    ('VIDEO_DOORBELL', 'جرس باب ذكي', 'HOME'),    # v27 Arabic templates
    ('HAGIA_SOPHIA', 'آيا صوفيا', 'HOME'),
    ('SAGRADA_FAMILIA', 'ساغرادا فاميليا', 'HOME'),
    ('BURJ_AL_ARAB', 'برج العرب', 'HOME'),
    ('TOWER_BRIDGE', 'جسر البرج', 'HOME'),
    ('ITSUKUSHIMA_GATE', 'بوابة إيتسوكوشيما', 'HOME'),
    ('CHATEAU_CHENONCEAU', 'قصر شينونسو', 'HOME'),
    ('FENCING_PISTE', 'ميدان مبارزة', 'WORLD'),
    ('SQUASH_COURT', 'ملعب اسكواش', 'WORLD'),
    ('CRICKET_FIELD', 'ملعب كريكت', 'WORLD'),
    ('SKI_JUMP', 'قفز تزلجي', 'WORLD'),
    ('RICE_COOKER', 'طباخة أرز', 'HOME'),
    ('WIRELESS_EARBUDS', 'سماعات لاسلكية', 'HOME'),    # v28 Arabic templates
    ('BOROBUDUR', 'بوروبودور', 'HOME'),
    ('MONT_SAINT_MICHEL', 'مون سان ميشيل', 'HOME'),
    ('SHEIKH_ZAYED_MOSQUE', 'مسجد الشيخ زايد', 'HOME'),
    ('GOLDEN_TEMPLE', 'المعبد الذهبي', 'HOME'),
    ('TABLE_MOUNTAIN', 'جبل الطاولة', 'HOME'),
    ('VICTORIA_FALLS_BRIDGE', 'جسر شلالات فيكتوريا', 'HOME'),
    ('CURLING_RINK', 'حلبة كيرلنج', 'WORLD'),
    ('LACROSSE_FIELD', 'ملعب لاكروس', 'WORLD'),
    ('BEACH_SOCCER', 'كرة قدم شاطئية', 'WORLD'),
    ('ROWING_COURSE', 'مضمار تجديف', 'WORLD'),
    ('WAFFLE_MAKER', 'صانعة وافل', 'HOME'),
    ('MASSAGE_CHAIR', 'كرسي تدليك', 'HOME'),
)
# v28 library additions, shown in the home «جديد» tab (36 scenes).
_NEW_SCENES = (
    ('SEWING_ROOM', 'غرفة خياطة', 'HOME'),
    ('BOARD_GAME_ROOM', 'غرفة ألعاب لوحية', 'HOME'),
    ('INDOOR_POOL', 'مسبح داخلي', 'HOME'),
    ('PILATES_STUDIO', 'استوديو بيلاتس', 'HOME'),
    ('ASTRONOMY_ROOM', 'غرفة فلك', 'HOME'),
    ('BOROBUDUR', 'بوروبودور', 'HOME'),
    ('MONT_SAINT_MICHEL', 'مون سان ميشيل', 'HOME'),
    ('SHEIKH_ZAYED_MOSQUE', 'مسجد الشيخ زايد', 'HOME'),
    ('GOLDEN_TEMPLE', 'المعبد الذهبي', 'HOME'),
    ('TABLE_MOUNTAIN', 'جبل الطاولة', 'HOME'),
    ('VICTORIA_FALLS_BRIDGE', 'جسر شلالات فيكتوريا', 'HOME'),
    ('CURLING_RINK', 'حلبة كيرلنج', 'WORLD'),
    ('LACROSSE_FIELD', 'ملعب لاكروس', 'WORLD'),
    ('BEACH_SOCCER', 'كرة قدم شاطئية', 'WORLD'),
    ('ROWING_COURSE', 'مضمار تجديف', 'WORLD'),
    ('SLOW_COOKER', 'طباخة بطيئة', 'HOME'),
    ('WAFFLE_MAKER', 'صانعة وافل', 'HOME'),
    ('POPCORN_MAKER', 'صانعة فشار', 'HOME'),
    ('ELECTRIC_BLANKET', 'بطانية كهربائية', 'HOME'),
    ('MASSAGE_CHAIR', 'كرسي تدليك', 'HOME'),
    ('SMART_MIRROR', 'مرآة ذكية', 'HOME'),
    ('LOGO_CAMEL', 'شعار جمل', 'FONT_DATA'),
    ('LOGO_LOTUS', 'شعار لوتس', 'FONT_DATA'),
    ('LOGO_COMPASS', 'شعار بوصلة', 'FONT_DATA'),
    ('OTTER', 'ثعلب الماء', 'MESH_UVSPHERE'),
    ('BEAVER', 'قندس', 'MESH_UVSPHERE'),
    ('PORCUPINE', 'شيهم', 'MESH_UVSPHERE'),
    ('ARMADILLO', 'مدرع', 'MESH_UVSPHERE'),
    ('SLOTH', 'كسلان', 'MESH_UVSPHERE'),
    ('MEERKAT', 'سرقاط', 'MESH_UVSPHERE'),
    ('FENNEC_FOX', 'ثعلب الفنك', 'MESH_UVSPHERE'),
    ('CLOUD_FOREST', 'غابة سحابية', 'WORLD'),
    ('TERRACED_VINEYARD', 'كرم مدرج', 'WORLD'),
    ('SALT_MARSH', 'مستنقع ملحي', 'WORLD'),
    ('ALPINE_MEADOW', 'مرج ألبي', 'WORLD'),
    ('BLACK_SAND_BEACH', 'شاطئ رمل أسود', 'WORLD'),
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
    ("ADD_ICO", "كرة شبكية", "MESH_ICOSPHERE",
     "mesh.primitive_ico_sphere_add"),
    ("ADD_MONKEY", "قرد تجريبي", "MESH_MONKEY",
     "mesh.primitive_monkey_add"),
    ("ADD_TEXT", "نص ثلاثي", "FONT_DATA", "object.text_add"),
    ("ADD_LIGHT", "إضاءة", "LIGHT_AREA", "object.light_add"),
    ("ADD_CIRCLE", "دائرة", "MESH_CIRCLE", "mesh.primitive_circle_add"),
    ("ADD_GRID", "شبكة أرضية", "MESH_GRID", "mesh.primitive_grid_add"),
    ("ADD_CURVE", "منحنى", "CURVE_BEZCURVE",
     "curve.primitive_bezier_curve_add"),
    ("ADD_EMPTY", "عنصر فارغ", "EMPTY_AXIS", "object.empty_add"),
    # v20 shapes
    ("ADD_ARMATURE", "هيكل عظمي", "ARMATURE_DATA", "object.armature_add"),
    ("ADD_BEZIER_CIRCLE", "دائرة منحنى", "CURVE_BEZCURVE",
     "curve.primitive_bezier_circle_add"),
    ("ADD_NURBS", "سطح نيربس", "SURFACE_DATA",
     "surface.primitive_nurbs_surface_surface_add"),
    ("ADD_SPEAKER", "سماعة", "SPEAKER", "object.speaker_add"),
    ("ADD_FORCE", "قوة فيزيائية", "FORCE_FORCE", "object.effector_add"),
    ("ADD_CAMERA", "كاميرا", "CAMERA_DATA", "object.camera_add"),
    # v21 shapes
    ("ADD_METABALL", "كرة ميتا", "MESH_UVSPHERE", "object.metaball_add"),
    ("ADD_GREASE", "قلم شحم", "BRUSH_DATA", "object.grease_pencil_add"),
    ("ADD_LIGHTPROBE", "مسبار إضاءة", "LIGHT_SUN",
     "object.lightprobe_add"),
    ("ADD_NURBS_PATH", "مسار نيربس", "CURVE_BEZCURVE",
     "curve.primitive_nurbs_path_add"),
    ("ADD_NURBS_CIRCLE", "دائرة نيربس", "CURVE_BEZCURVE",
     "curve.primitive_nurbs_circle_add"),
    ("ADD_NURBS_CURVE", "منحنى نيربس", "CURVE_BEZCURVE",
     "curve.primitive_nurbs_curve_add"),
    # v22 shapes
    ("ADD_VOLUME", "حجم ضبابي", "VOLUME_DATA", "object.volume_add"),
    ("ADD_POINTCLOUD", "سحابة نقاط", "POINTCLOUD_DATA",
     "object.pointcloud_add"),
    ("ADD_LATTICE", "شبكة تشويه", "LATTICE_DATA", "object.lattice_add"),
    ("ADD_CURVES", "شعر ومنحنيات", "CURVES_DATA",
     "object.curves_empty_hair_add"),
    ("ADD_IMAGE", "صورة مرجعية", "IMAGE_DATA", "object.empty_image_add"),
    ("ADD_SOUND", "مصدر صوت", "SPEAKER", "object.speaker_add"),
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


def _draw_new_scenes(layout, columns=3, scale_y=2.15, page=0, per=20):
    """v28 additions grid (paginated); 0 when forge3d.scene absent."""
    if not _op_exists("forge3d.scene"):
        return 0
    grid = layout.grid_flow(row_major=True, columns=columns, align=True)
    grid.scale_y = scale_y
    drawn = 0
    for kind, label, icon in _NEW_SCENES[page * per:(page + 1) * per]:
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


# ------------------------------------------------- v18 calm dark gold theme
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
    """Forge 3D identity: calm dark surfaces, one gold accent.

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
    print("Forge 3D v28: dark gold theme applied", flush=True)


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
        print("Forge 3D: font scale skipped:", exc)
    try:
        apply_forge_theme()
    except Exception as exc:
        print("Forge 3D: theme skipped:", exc)


# ------------------------------------------------------------- workspaces
_KEEP = ("Layout", "Modeling", "Sculpting", "Shading", "Animation",
         "Rendering")


_WORKSPACE_NAMES = (
    ("Forge 3D Studio", "Forge 3D"),   # legacy v16 workspace name
    ("Layout", "Forge 3D"),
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
    """Arabic workspace names; the main one is simply Forge 3D."""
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
        print("Forge 3D: workspaces skipped:", exc)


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
        print("Forge 3D: area_close %s skipped: %s" % (drop_type, exc))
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
                    print("Forge 3D v28: timeline -> bottom strip",
                          area.width, area.height, flush=True)
                except Exception as exc:
                    print("Forge 3D v28: strip convert skipped:",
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
                print("Forge 3D v28: joined desktop area, areas:",
                      [(a.type, a.width, a.height)
                       for a in bpy.context.screen.areas], flush=True)
            except Exception as exc:
                print("Forge 3D v28: area_join skipped:", exc,
                      flush=True)
                break
        areas = bpy.context.screen.areas
        ok = len(areas) <= 2 and all(a.type == "VIEW_3D" for a in areas)
        print("Forge 3D v28: phone layout ok:", ok,
              [(a.type, a.width, a.height) for a in areas], flush=True)
        if ok:
            _done["bottom_strip"] = True
            _done["maximized"] = True
        return ok
    except Exception as exc:
        print("Forge 3D v28: phone layout skipped:", exc, flush=True)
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
                    _set(region, "active_panel_category", _target_category())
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
    print("Forge 3D v28: areas before maximize:",
          [(a.type, a.width, a.height) for a in screen.areas], flush=True)
    # تكبير منفذ العرض ثلاثي الأبعاد بمشغّل ملء المنطقة الداخلي
    # (Focus/Maximize). This HIDES Outliner/Properties/Timeline
    # without closing or deleting any area (closing crashed in v4).
    # Fully reversible from the big toolbar "قوائم" button.
    if not _done["maximized"] and _phone_layout():
        _schedule_tab_rebuild("phone layout settled")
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
                print("Forge 3D v28: viewport maximized, areas now:",
                      [a.type for a in bpy.context.screen.areas], flush=True)
                _ensure_bottom_strip()
                _schedule_tab_rebuild("viewport maximized")
            except Exception as exc:
                print("Forge 3D v28: maximize skipped:", exc, flush=True)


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
        print("Forge 3D: starter scene skipped:", exc)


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

class FORGE3D_OT_studio_search(Operator):
    """ابحث عن أي أداة بالعربية وافتحها بنقرة واحدة"""
    bl_idname = "forge3d.studio_search"
    bl_label = A("بحث أدوات")
    bl_description = A("ابحث عن أي أداة بالعربية وافتحها بنقرة واحدة")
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
    """مشاهد وموديلات جاهزة — 419 مشهدًا مصنفًا بأزرار ضخمة"""
    bl_idname = "forge3d.scenes_home"
    bl_label = A("المشاهد الجاهزة")
    bl_description = A("419 مشهدًا وموديلًا جاهزًا بأزرار لمس ضخمة")
    bl_options = {"REGISTER"}
    page: bpy.props.IntProperty(default=0, min=0, max=10)

    def invoke(self, context, event):
        return _invoke_popup(context, self, 760)

    def draw(self, context):
        layout = self.layout
        try:
            layout.label(text=A("419 مشهدًا وموديلًا جاهزًا — نقرة واحدة"),
                         icon="SCENE_DATA")
        except Exception:
            layout.label(text=A("419 مشهدًا وموديلًا جاهزًا — نقرة واحدة"))
        layout.label(text=A("يُضاف المشهد دون مسح عملك الحالي"))
        layout.separator()
        layout.label(text=A("جديد في هذا الإصدار"), icon="ADD")
        page = min(getattr(self, "page", 0), 2)
        if page < 2:
            _draw_new_scenes(layout, columns=4, scale_y=1.55, page=page)
        elif _draw_scenes(layout, columns=4, scale_y=1.05) == 0:
            layout.label(text=A("مكتبة المشاهد غير متاحة في هذه النسخة"),
                         icon="INFO")
            layout.label(text=A("قوالب سريعة بديلة"))
            if _draw_classic_templates(layout) == 0:
                layout.label(text=A("أضف شكلًا وابدأ"))
                _draw_shapes(layout)
        layout.separator()
        pager = layout.row(align=True)
        pager.scale_y = 1.55
        if page > 0:
            props = _btn(pager, "forge3d.scenes_home", "السابق", "BACK")
            if props is not None:
                _set_prop(props, "page", page - 1)
        pager.label(text=A("صفحة") + " %d / 3" % (page + 1))
        if page < 2:
            props = _btn(pager, "forge3d.scenes_home", "التالي", "FORWARD")
            if props is not None:
                _set_prop(props, "page", page + 1)
        row = layout.row(align=True)
        row.scale_y = 1.55
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        _btn(row, "forge3d.home", "شاشة البداية", "HOME")
        _draw_close_row(layout)

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_home(Operator):
    """شاشة بداية Forge 3D: 419 مشهدًا وبحث وأشكال بأزرار ضخمة"""
    bl_idname = "forge3d.home"
    bl_label = A("شاشة البداية")
    bl_description = A("شاشة بداية Forge 3D: مشاهد وقوالب وأشكال بأزرار ضخمة")
    bl_options = {"REGISTER"}
    # Tabbed sections keep the dialog short on a phone: scenes first
    # (the v7 default), shapes and classic templates one tap away
    # instead of one very tall scrolling dialog.
    section: bpy.props.EnumProperty(
        items=[
            ("SCENES", A("مشاهد جاهزة"), ""),
            ("NEW", A("جديد"), ""),
            ("SHAPES", A("أشكال"), ""),
            ("CLASSIC", A("قوالب سريعة"), ""),
        ],
        default="NEW")
    page: bpy.props.IntProperty(default=0, min=0, max=10)

    def invoke(self, context, event):
        return _invoke_popup(context, self, 760)

    def draw(self, context):
        layout = self.layout
        try:
            layout.label(text=A("Forge 3D v28 — صمّم من هاتفك"),
                         icon="MESH_CUBE")
        except Exception:
            layout.label(text=A("Forge 3D v28 — صمّم من هاتفك"))
        layout.label(text=A("419 مشهدًا وموديلًا جاهزًا — اختر أو ابحث وابدأ فورًا"))
        # Quick actions: search + scenes + open + help, all guarded.
        # Heights trimmed after emulator test: at 2.3/2.0/2.1 the
        # nature category + OK fell below the phone screen fold.
        row = layout.row(align=True)
        row.scale_y = 1.30
        _btn(row, "forge3d.studio_search", "بحث أدوات", "VIEWZOOM")
        _btn(row, "forge3d.scenes_home", "المشاهد", "SCENE_DATA")
        _btn(row, "wm.open_mainfile", "فتح مشروع", "FILE_FOLDER")
        _btn(row, "forge3d.help_ar", "تعليمات", "HELP")
        row2 = layout.row(align=True)
        row2.scale_y = 1.30
        _btn(row2, "forge3d.mcp_home", "تحكم الوكيل", "WORLD")
        _btn(row2, "forge3d.library_home", "مكتبات", "MATERIAL")
        _btn(row2, "forge3d.library_home", "سكتش فاب", "WORLD")
        layout.separator()
        # Section tabs (redraws the dialog with the chosen section).
        try:
            tabs = layout.row(align=True)
            tabs.scale_y = 1.20
            tabs.prop(self, "section", expand=True)
        except Exception:
            pass
        section = getattr(self, "section", "SCENES")
        if section not in ("SCENES", "NEW", "SHAPES", "CLASSIC"):
            section = "SCENES"
        layout.separator()
        if section == "NEW":
            layout.label(text=A("جديد في هذا الإصدار — نقرة واحدة"),
                         icon="ADD")
            page = min(getattr(self, "page", 0), 1)
            if _draw_new_scenes(layout, columns=4, scale_y=1.45,
                                page=page) == 0:
                layout.label(text=A("مكتبة المشاهد غير متاحة — قوالب سريعة بديلة"),
                             icon="INFO")
                if _draw_classic_templates(layout, columns=3,
                                           scale_y=2.3) == 0:
                    _draw_shapes(layout, columns=3, scale_y=2.3)
            pager = layout.row(align=True)
            pager.scale_y = 1.45
            if page > 0:
                props = _btn(pager, "forge3d.home", "السابق", "BACK")
                if props is not None:
                    _set_prop(props, "section", "NEW")
                    _set_prop(props, "page", page - 1)
            pager.label(text=A("صفحة") + " %d / 2" % (page + 1))
            if page < 1:
                props = _btn(pager, "forge3d.home", "التالي", "FORWARD")
                if props is not None:
                    _set_prop(props, "section", "NEW")
                    _set_prop(props, "page", page + 1)
        elif section == "SHAPES":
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
            if _draw_scenes(layout, columns=4, scale_y=1.05) == 0:
                # No scenes script: classic templates take its place
                # so the first screen is never empty or broken.
                layout.label(
                    text=A("مكتبة المشاهد غير متاحة — قوالب سريعة بديلة"),
                    icon="INFO")
                if _draw_classic_templates(layout, columns=3,
                                           scale_y=2.3) == 0:
                    _draw_shapes(layout, columns=3, scale_y=2.3)
        layout.separator()
        _draw_close_row(layout)
        # v15: footer line removed; it was clipped below the
        # phone fold in the v14 emulator screenshots.

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_OT_mode(Operator):
    bl_idname = "forge3d.studio_mode"
    bl_label = A("وضع العمل")
    bl_description = A("بدّل وضع العمل: مجسّم أو تحرير أو نحت أو تلوين")
    mode: bpy.props.EnumProperty(items=[
        ("OBJECT", A("مجسّم"), ""), ("EDIT", A("تحرير"), ""),
        ("SCULPT", A("نحت"), ""), ("VERTEX_PAINT", A("تلوين"), "")])

    def execute(self, context):
        try:
            bpy.ops.object.mode_set(mode=self.mode)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}



# v18 icon-only touch wrappers: the bars keep only 5 labelled
# buttons each at scale_x=1.0 (v15 scale_x=0.75 squeezed labels
# into ellipses); add/move/rotate/scale/undo are icon-only and
# these wrappers give them Arabic tooltips (bl_description, shaped
# with A() like every other label) instead of the core operators'
# English ones. Each delegates to exactly what the labelled v15
# button invoked, guarded so a failure reports instead of raising.
class FORGE3D_OT_touch_add(Operator):
    bl_idname = "forge3d.touch_add"
    bl_label = A("أضف")
    bl_description = A("أضف مكعبًا جديدًا إلى المشهد")
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            if _op_exists("forge3d.model_action"):
                bpy.ops.forge3d.model_action(action="ADD_CUBE")
            else:
                bpy.ops.mesh.primitive_cube_add()
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class _TouchTransform(Operator):
    """Base for move/rotate/scale: starts the core modal transform.

    INVOKE_DEFAULT inside execute registers the transform's modal
    handler on the window; this wrapper finishing does not cancel
    it, so dragging afterwards behaves like the direct button did.
    """
    bl_options = {"REGISTER"}
    _core_op = ""

    def execute(self, context):
        try:
            getattr(bpy.ops.transform, self._core_op)("INVOKE_DEFAULT")
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_touch_move(_TouchTransform):
    bl_idname = "forge3d.touch_move"
    bl_label = A("حرّك")
    bl_description = A("حرّك المجسّم المحدد")
    _core_op = "translate"


class FORGE3D_OT_touch_rotate(_TouchTransform):
    bl_idname = "forge3d.touch_rotate"
    bl_label = A("دوّر")
    bl_description = A("دوّر المجسّم المحدد")
    _core_op = "rotate"


class FORGE3D_OT_touch_scale(_TouchTransform):
    bl_idname = "forge3d.touch_scale"
    bl_label = A("كبّر")
    bl_description = A("كبّر أو صغّر المجسّم المحدد")
    _core_op = "resize"


class FORGE3D_OT_touch_undo(Operator):
    bl_idname = "forge3d.touch_undo"
    bl_label = A("تراجع")
    bl_description = A("تراجع عن آخر خطوة")
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            bpy.ops.ed.undo()
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_animate_preset(Operator):
    """حركة جاهزة بنقرة: دوران وقفز وطفو وتأرجح ونبض وشقلبة وبندول"""
    bl_idname = "forge3d.animate_preset"
    bl_label = A("حركة جاهزة")
    bl_description = A("أضف حركة جاهزة للمجسّم المحدد بنقرة واحدة")
    kind: bpy.props.EnumProperty(items=[
        ("SPIN", A("دوران"), ""), ("BOUNCE", A("نطاط"), ""),
        ("FLOAT", A("طفو"), ""), ("SWAY", A("تأرجح"), ""),
        ("PULSE", A("نبض"), ""), ("SLIDE", A("انزلاق"), ""),
        ("RISE", A("صعود ودوران"), ""),
        ("SPIN_REVERSE", A("دوران عكسي"), ""),
        ("FLIP", A("قفزة وشقلبة"), ""), ("PENDULUM", A("بندول"), ""),
        ("CIRCLE", A("انزلاق دائري"), ""), ("GROW", A("ظهور تدريجي"), ""),
        ("SPIRAL", A("صعود حلزوني"), ""), ("WIGGLE", A("تمايل مرح"), ""),
        ("HEARTBEAT", A("نبض قلب"), ""), ("SWING", A("أرجوحة جانبية"), ""),
        ("ORBIT", A("مدار حول المركز"), ""), ("DIVE", A("غوص وصعود"), ""),
        ("WAVE_RIDE", A("ركوب موجة"), ""), ("TWIST", A("التواء ودوران"), ""),
        ("NINJA_JUMP", A("قفز النينجا"), ""),
        ("ROBOT_DANCE", A("رقصة الروبوت"), ""),
        ("ROCKET_LAUNCH", A("إطلاق صاروخ"), ""),
        ("BUTTERFLY", A("رفرفة فراشة"), ""),
        ("CAT_POUNCE", A("انقضاض قطة"), ""),
        ("SPIN_DOUBLE", A("دوران مزدوج"), ""),
        ("BOUNCE_HIGH", A("نطاط عالٍ"), ""),
        ("SLIDE_DIAGONAL", A("انزلاق قطري"), ""),
        ("CAMEL_WALK", A("مشية جمل"), ""),
        ("HORSE_GALLOP", A("عدو حصان"), ""),
        ("SHARK_SWIM", A("سباحة قرش"), ""),
        ("DRONE_HOVER", A("تحليق درون"), ""),
        ("BALL_KICK", A("ركل كرة"), ""),
        ("CHESS_MOVE", A("نقلة شطرنج"), ""),
        ("FLAG_WAVE", A("رفرفة علم"), ""),
        ("BOUNCE_SOFT", A("قفز ناعم"), "")])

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
            base_loc = tuple(obj.location)
            base_rot = tuple(obj.rotation_euler)
            base_scale = tuple(obj.scale)

            def pose(frame, dloc=(0, 0, 0), drot=(0, 0, 0), sf=1.0):
                obj.location = tuple(base_loc[i] + dloc[i]
                                     for i in range(3))
                obj.rotation_euler = tuple(base_rot[i] + drot[i]
                                           for i in range(3))
                obj.scale = tuple(v * sf for v in base_scale)
                obj.keyframe_insert("location", frame=frame)
                obj.keyframe_insert("rotation_euler", frame=frame)
                obj.keyframe_insert("scale", frame=frame)

            if self.kind == "SPIN":
                pose(1)
                pose(96, drot=(0, 0, 6.283185307179586))
            elif self.kind == "SPIN_REVERSE":
                pose(1)
                pose(96, drot=(0, 0, -6.283185307179586))
            elif self.kind == "FLIP":
                pose(1)
                pose(48, dloc=(0, 0, 1.3), drot=(3.141592653589793, 0, 0))
                pose(96, drot=(6.283185307179586, 0, 0))
            elif self.kind == "PENDULUM":
                pose(1, drot=(-0.45, 0, 0))
                pose(48, drot=(0.45, 0, 0))
                pose(96, drot=(-0.45, 0, 0))
            elif self.kind == "CIRCLE":
                import math as _math
                for step in range(9):
                    angle = step * _math.pi / 4
                    pose(1 + step * 12,
                         dloc=(0.9 * _math.sin(angle),
                               0.9 * (1 - _math.cos(angle)), 0))
            elif self.kind in ("SPIRAL", "WIGGLE", "HEARTBEAT", "SWING",
                               "ORBIT", "DIVE", "WAVE_RIDE", "TWIST"):
                import math as _m
                for step in range(17):
                    phase = step * _m.pi / 8
                    frame = 1 + step * 6
                    if self.kind == "SPIRAL":
                        pose(frame, dloc=(0.7 * _m.cos(phase * 2),
                                          0.7 * _m.sin(phase * 2),
                                          1.5 * step / 16),
                             drot=(0, 0, phase * 2))
                    elif self.kind == "WIGGLE":
                        sign = 1 if step % 2 else -1
                        pose(frame, drot=(0.14 * sign, 0, 0.20 * sign),
                             sf=1.0 + 0.05 * sign)
                    elif self.kind == "HEARTBEAT":
                        pose(frame, sf=1.0 + 0.22 * abs(_m.sin(phase * 2)))
                    elif self.kind == "SWING":
                        pose(frame, dloc=(1.1 * _m.sin(phase), 0,
                                          0.55 * abs(_m.sin(phase))),
                             drot=(0, 0.35 * _m.cos(phase), 0))
                    elif self.kind == "ORBIT":
                        pose(frame, dloc=(1.4 * _m.sin(phase),
                                          1.4 * (1 - _m.cos(phase)),
                                          0.3 * _m.sin(phase * 2)),
                             drot=(0, 0, phase))
                    elif self.kind == "DIVE":
                        pose(frame, dloc=(0.7 * _m.sin(phase), 0,
                                          1.15 * _m.cos(phase)),
                             drot=(0.5 * _m.cos(phase), 0, 0))
                    elif self.kind == "WAVE_RIDE":
                        pose(frame, dloc=(1.3 * _m.sin(phase), 0,
                                          0.55 * abs(_m.sin(phase))),
                             drot=(0, 0.30 * _m.cos(phase), 0))
                    else:  # TWIST
                        pose(frame, dloc=(0, 0, 0.8 * abs(_m.sin(phase))),
                             drot=(0.5 * _m.sin(phase),
                                   0.5 * _m.sin(phase), phase),
                             sf=1.0 - 0.15 * abs(_m.sin(phase)))
                pose(96)
            elif self.kind == "NINJA_JUMP":
                import math as _nm
                pose(1)
                pose(24, dloc=(1.4, 0, 1.7), drot=(0, 0, _nm.pi))
                pose(48, dloc=(2.8, 0, 0), drot=(0, 0, 2 * _nm.pi))
                pose(72, dloc=(1.4, 0, 1.7), drot=(0, 0, 3 * _nm.pi))
                pose(96, drot=(0, 0, 4 * _nm.pi))
            elif self.kind == "ROBOT_DANCE":
                for step in range(13):
                    sign = 1 if step % 2 else -1
                    pose(1 + step * 8,
                         dloc=(0.35 * sign, 0, 0.22),
                         drot=(0.12 * sign, 0, 0.30 * sign))
                pose(96)
            elif self.kind == "ROCKET_LAUNCH":
                pose(1, dloc=(0, 0, -0.2), sf=0.96)
                pose(16)
                pose(48, dloc=(0.4, 0, 2.6), drot=(0.18, 0, 0))
                pose(96, dloc=(1.1, 0, 5.2), drot=(0.35, 0, 0), sf=0.82)
            elif self.kind in ("BUTTERFLY", "CAT_POUNCE"):
                import math as _bm
                if self.kind == "BUTTERFLY":
                    for step in range(17):
                        phase = step * _bm.pi / 4
                        pose(1 + step * 6,
                             dloc=(0.9 * _bm.sin(phase * 0.5),
                                   0.5 * _bm.cos(phase * 0.5),
                                   0.8 + 0.35 * abs(_bm.sin(phase))),
                             drot=(0.30 * _bm.sin(phase), 0,
                                   0.22 * _bm.cos(phase * 0.5)))
                else:
                    pose(1, dloc=(0, 1.2, 0), drot=(0.35, 0, 0), sf=0.92)
                    pose(32, dloc=(0, 0.7, 0.25), drot=(0.2, 0, 0),
                         sf=0.9)
                    pose(48, dloc=(0, -1.5, 1.25), drot=(-0.45, 0, 0))
                    pose(72, dloc=(0, -2.2, 0), drot=(-0.1, 0, 0),
                         sf=0.94)
                    pose(96)
            elif self.kind == "SPIN_DOUBLE":
                pose(1)
                pose(96, drot=(0, 0, 12.566370614359172))
            elif self.kind == "BOUNCE_HIGH":
                for frame, dz, sf in ((1, 0, 0.85), (24, 2.3, 1.02),
                                      (48, 0, 0.85), (72, 2.3, 1.02),
                                      (96, 0, 0.85)):
                    pose(frame, dloc=(0, 0, dz), sf=sf)
            elif self.kind in ("CAMEL_WALK", "HORSE_GALLOP", "SHARK_SWIM",
                               "DRONE_HOVER", "FLAG_WAVE"):
                import math as _vm
                for step in range(17):
                    phase = step * _vm.pi / 4
                    frame = 1 + step * 6
                    if self.kind == "CAMEL_WALK":
                        pose(frame, dloc=(1.8 * step / 16, 0,
                                          0.18 * abs(_vm.sin(phase))),
                             drot=(0, 0.10 * _vm.sin(phase),
                                   0.06 * _vm.cos(phase)))
                    elif self.kind == "HORSE_GALLOP":
                        pose(frame, dloc=(2.6 * step / 16, 0,
                                          0.45 * abs(_vm.sin(phase))),
                             drot=(0, 0.22 * _vm.sin(phase), 0))
                    elif self.kind == "SHARK_SWIM":
                        pose(frame, dloc=(1.6 * _vm.sin(phase * 0.5),
                                          0.55 * _vm.sin(phase),
                                          0.30 * _vm.cos(phase * 0.5)),
                             drot=(0, 0.18 * _vm.cos(phase),
                                   0.28 * _vm.sin(phase)))
                    elif self.kind == "DRONE_HOVER":
                        pose(frame, dloc=(0.45 * _vm.sin(phase * 0.5),
                                          0.45 * _vm.cos(phase * 0.5),
                                          0.9 + 0.22 * _vm.sin(phase)),
                             drot=(0.08 * _vm.sin(phase),
                                   0.08 * _vm.cos(phase), phase * 0.25))
                    else:  # FLAG_WAVE
                        pose(frame, dloc=(0, 0.25 * _vm.sin(phase), 0),
                             drot=(0.22 * _vm.sin(phase), 0,
                                   0.16 * _vm.cos(phase)))
                pose(96)
            elif self.kind == "BALL_KICK":
                pose(1)
                pose(16, dloc=(0.8, 0, 0.9), drot=(0, 1.5708, 0))
                pose(48, dloc=(2.8, 0, 2.2), drot=(0, 6.2832, 0))
                pose(72, dloc=(4.4, 0, 0.7), drot=(0, 10.9956, 0))
                pose(96, dloc=(5.2, 0, 0), drot=(0, 12.5664, 0))
            elif self.kind == "CHESS_MOVE":
                pose(1)
                pose(24, dloc=(0, 0, 0.9))
                pose(48, dloc=(1.2, -1.2, 0.9))
                pose(72, dloc=(1.2, -1.2, 0))
                pose(96, dloc=(1.2, -1.2, 0), sf=1.08)
            elif self.kind == "BOUNCE_SOFT":
                for frame, dz, sf in ((1, 0, 0.94), (24, 0.55, 1.0),
                                      (48, 0, 0.94), (72, 0.55, 1.0),
                                      (96, 0, 0.94)):
                    pose(frame, dloc=(0, 0, dz), sf=sf)
            elif self.kind == "SLIDE_DIAGONAL":
                pose(1, dloc=(-1.5, 1.5, 0))
                pose(48, dloc=(1.5, -1.5, 0.5))
                pose(96, dloc=(-1.5, 1.5, 0))
            elif self.kind == "GROW":
                pose(1, sf=0.15)
                pose(72, sf=1.08)
                pose(96)
            elif self.kind == "SWAY":
                pose(1, drot=(0, 0, -0.28))
                pose(48, drot=(0, 0, 0.28))
                pose(96, drot=(0, 0, -0.28))
            elif self.kind == "PULSE":
                pose(1)
                pose(48, sf=1.22)
                pose(96)
            elif self.kind == "SLIDE":
                pose(1, dloc=(-1.2, 0, 0))
                pose(48, dloc=(1.2, 0, 0))
                pose(96, dloc=(-1.2, 0, 0))
            elif self.kind == "RISE":
                pose(1)
                pose(72, dloc=(0, 0, 1.6), drot=(0, 0, 3.141592653589793))
                pose(96)
            else:
                amp = 0.8 if self.kind == "BOUNCE" else 0.35
                for frame, dz in ((1, 0.0), (24, amp), (48, 0.0),
                                  (72, amp), (96, 0.0)):
                    pose(frame, dloc=(0, 0, dz))
            obj.location = base_loc
            obj.rotation_euler = base_rot
            obj.scale = base_scale
            scene.frame_set(1)
            print("Forge 3D v28: animation preset", self.kind,
                  "on", obj.name, flush=True)
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORGE3D_OT_toggle_desktop(Operator):
    """إظهار قوائم سطح المكتب أو الرجوع لواجهة الهاتف"""
    bl_idname = "forge3d.toggle_desktop"
    bl_label = A("قوائم / رجوع")
    bl_description = A("أظهر قوائم سطح المكتب أو ارجع لواجهة الهاتف")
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
            if len(context.screen.areas) <= 2:
                _rearm_tab_rebuild("back to phone layout")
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
    # الشريط العلوي v18: scale_x=1.0 من جديد، لكن 5 أزرار موسومة
    # فقط (بداية/مشاهد/بحث/قوائم/حفظ) + 4 أيقونات بتلميح عربي
    # (أضف/حرّك/دوّر/كبّر عبر مشغّلات forge3d.touch_*). دليل v15:
    # 9 موسومة بـscale_x=0.75 انضغطت تسمياتها لنقاط حذف، وقبلها
    # 12 موسومة بـ1.0 تجاوزت عرض منفذ العرض بجانب الشريط الجانبي
    # فقُصّت. الآن كل تسمية تأخذ عرضها الطبيعي الكامل بلا قص.
    # Every button is guarded; stage-D actions fall back to core
    # operators so the bar still works without the sibling scripts.
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.2
    row.scale_x = 1.05
    _btn_text(row, "forge3d.home", "الدار")
    _btn_text(row, "forge3d.scenes_home", "مشاهد")
    _btn_text(row, "forge3d.studio_search", "ابحث")
    _icon_or_label(row, "forge3d.touch_add", "أضف", "ADD",
                   "mesh.primitive_cube_add")
    _icon_or_label(row, "forge3d.touch_move", "حرّك",
                   "ORIENTATION_GLOBAL", "transform.translate")
    _icon_or_label(row, "forge3d.touch_rotate", "دوّر",
                   "DRIVER_ROTATIONAL_DIFFERENCE", "transform.rotate")
    _icon_or_label(row, "forge3d.touch_scale", "كبّر",
                   "FULLSCREEN_ENTER", "transform.resize")
    # زر رجوع أوضح — when desktop areas are shown the same
    # button reads «رجوع» (back to the phone layout), else «قوائم».
    try:
        desktop_shown = len(context.screen.areas) > 2
    except Exception:
        desktop_shown = False
    _btn_text(row, "forge3d.toggle_desktop",
              "رجوع" if desktop_shown else "قوائم")
    # «حفظ» stays last and always present (core fallback included).
    props = _btn_text(row, "forge3d.shortcut", "حفظ")
    if props is not None:
        _set_prop(props, "action", "SAVE")
    else:
        _btn_text(row, "wm.save_as_mainfile", "حفظ")


# ------------------------------------------------------- v9 bottom bar
def _main_view3d(screen):
    """Largest VIEW_3D area (the viewport, never the bottom strip)."""
    areas = [a for a in screen.areas if a.type == "VIEW_3D"]
    return max(areas, key=lambda a: a.width * a.height) if areas else None


def _draw_bottom_bar(self, context):
    """Big touch bottom bar: drawn in the tool-header of the short
    bottom strip area created by _ensure_bottom_strip().

    v18: scale_x=1.0 again, 5 labelled buttons (بداية/أضف/نحت/
    حذف/حفظ) + 4 icon-only with Arabic tooltips (حرّك/دوّر/كبّر/
    تراجع via forge3d.touch_*). v15 evidence: 8 labelled at
    scale_x=0.75 ellipsized worse than v14 clipping, so labels now
    get their full natural width and transforms go icon-only.
    مشاهد/بحث/قوائم live in the top bar, so nothing is lost.
    """
    layout = self.layout
    row = layout.row(align=True)
    row.scale_y = 1.2
    row.scale_x = 1.05
    _btn_text(row, "forge3d.home", "بداية")
    props = _btn_text(row, "forge3d.model_action", "أضف")
    if props is not None:
        _set_prop(props, "action", "ADD_CUBE")
    else:
        _btn_text(row, "mesh.primitive_cube_add", "أضف")
    _icon_or_label(row, "forge3d.touch_move", "حرّك",
                   "ORIENTATION_GLOBAL", "transform.translate")
    _icon_or_label(row, "forge3d.touch_rotate", "دوّر",
                   "DRIVER_ROTATIONAL_DIFFERENCE", "transform.rotate")
    _icon_or_label(row, "forge3d.touch_scale", "كبّر",
                   "FULLSCREEN_ENTER", "transform.resize")
    props = _btn_text(row, "forge3d.studio_mode", "نحت")
    _set_prop(props, "mode", "SCULPT")
    props = _btn_text(row, "forge3d.shortcut", "حذف")
    if props is not None:
        _set_prop(props, "action", "DELETE")
    else:
        _btn_text(row, "object.delete", "حذف")
    props = _btn_text(row, "forge3d.shortcut", "حفظ")
    if props is not None:
        _set_prop(props, "action", "SAVE")
    else:
        _btn_text(row, "wm.save_as_mainfile", "حفظ")
    _icon_or_label(row, "forge3d.touch_undo", "تراجع",
                   "LOOP_BACK", "ed.undo")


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
            print("Forge 3D v28: bottom strip skipped, areas:",
                  [(a.type, a.height) for a in screen.areas], flush=True)
            return False
        main = view3d_areas[0]
        print("Forge 3D v28: regions:",
              [(r.type, r.width, r.height) for r in main.regions],
              flush=True)
        win = bpy.context.window
        with bpy.context.temp_override(window=win, screen=screen,
                                       area=main):
            bpy.ops.screen.area_split(direction="HORIZONTAL",
                                      factor=0.13)
        areas = [a for a in bpy.context.screen.areas
                 if a.type == "VIEW_3D"]
        print("Forge 3D v28: after split:",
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
                _set(region, "active_panel_category", _target_category())
        _done["bottom_strip"] = True
        print("Forge 3D v28: bottom strip ready, strip height:",
              strip.height, flush=True)
        return True
    except Exception as exc:
        print("Forge 3D v28: bottom strip skipped:", exc, flush=True)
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
                print("Forge 3D v28: strip reconfigured",
                      strip.width, strip.height, flush=True)
            except Exception as exc:
                print("Forge 3D v28: strip reconfig skipped:",
                      exc, flush=True)
            print("Forge 3D v28: bottom strip ready on try",
                  _strip_tries["n"], flush=True)
            return None
    except Exception as exc:
        print("Forge 3D v28: strip retry skipped:", exc, flush=True)
    if _strip_tries["n"] < 8:
        return 2.0
    return None


# ------------------------------------------- v18 desktop-tab guard (Item)
# v15 evidence (tested): sweep categories:{'Forge':20}
# desktop_remaining:[] active:['UNSUPPORTED','Forge'], yet the
# workspace screenshot still showed an Item tab beside Forge. So
# the Python inventory is clean and the stale tab lives only in
# the UI region's own tab memory, invisible to bpy. v16 therefore
# rebuilds that region after a clean sweep (see _tab_rebuild_tick:
# tag_redraw, show_region_ui off/on across timer ticks, then area
# recreation via area_split/join), because no Python check can
# confirm the tab is gone — only the screenshot can.
# v14 evidence: 86 panels removed, yet the Item tab stayed and
# region.active_panel_category is read-only. So at least one of:
# (a) a C-defined panel that never appears in Panel.__subclasses__()
#     and/or exposes no bl_category/bl_space_type to Python,
# (b) a panel re-registering after each sweep (add-on / mode change),
# (c) an empty-but-active category tab cached by the UI region.
# v15 therefore: inventories panels via BOTH Panel.__subclasses__()
# and dir(bpy.types), logs every remaining category + desktop panel
# name after EVERY sweep, unregisters by name through bpy.types,
# relocates repeat offenders into the Forge category
# (unregister -> bl_category -> register), tries direct bl_category /
# INSTANCED mutation on panels that refuse to unregister, and — only
# if a desktop tab is still stuck AND it is the active category (or
# no category is active) — merges the Forge panels into that stuck
# category so the one visible tab is ours. Forge panels are never
# removed; merged ones are remembered by name and stay protected.
_DESKTOP_CATEGORIES = frozenset(("item", "tool", "view", "animation"))
# Built-in desktop panels targeted by NAME even when a build hides
# their bl_category/bl_space_type (C panels) or files them elsewhere.
_KNOWN_DESKTOP_PANELS = frozenset((
    "VIEW3D_PT_transform", "VIEW3D_PT_context_properties",
    "VIEW3D_PT_collections", "VIEW3D_PT_active_spline",
    "VIEW3D_PT_annotation", "VIEW3D_PT_measure",
    "VIEW3D_PT_grease_pencil_layer", "VIEW3D_PT_view3d_properties",
    "VIEW3D_PT_view3d_cursor", "VIEW3D_PT_view3d_stereoscopy",
    "VIEW3D_PT_view3d_lock", "VIEW3D_PT_tools_active",
    "VIEW3D_PT_tools_brush_select", "VIEW3D_PT_tools_brush_settings",
    "VIEW3D_PT_sculpt_options", "VIEW3D_PT_sculpt_symmetry",
    "VIEW3D_PT_keyframes", "VIEW3D_PT_motion_paths",
))
_hidden_panel_ids = set()   # classes already unregistered by us
_removed_counts = {}        # name -> times removed (re-register check)
_relocated_names = set()    # desktop panels moved into Forge category
_merged_panel_names = set()  # Forge panels merged into a stuck tab
_failure_logged = set()     # names whose failure detail was printed
_mutated_names = set()      # direct-mutated panels: never "Forge" by attr
_merge_failed_names = set()  # Forge panels that refused to merge
_panel_guard = {"tries": 0, "clean": 0, "sweeps": 0, "stuck": 0,
                "remaining": 0, "merged_category": None}


_OUR_CATEGORIES = frozenset(("Forge 3D", "Forge"))  # v18 + legacy


def _target_category():
    """Category our panels live in now (Forge 3D, or the merged tab)."""
    return _panel_guard.get("merged_category") or "Forge 3D"


def _is_forge_panel(cls):
    """True for our own panels: the guard must never remove them."""
    try:
        name = cls.__name__
        module = getattr(cls, "__module__", "") or ""
        category = getattr(cls, "bl_category", "") or ""
        idname = getattr(cls, "bl_idname", "") or ""
        if name in _merged_panel_names:
            return True
        if name in _relocated_names and category in (
                _OUR_CATEGORIES | {_target_category()}):
            return True
        # A direct-mutated desktop panel reads bl_category="Forge"
        # in Python even if its PanelType never moved; do not let
        # that mask it from the guard or the inventory.
        if name in _KNOWN_DESKTOP_PANELS or name in _mutated_names:
            return False
        return (name.startswith("FORGE3D_")
                or "forge" in module.lower()
                or category in _OUR_CATEGORIES
                or idname.startswith("forge3d."))
    except Exception:
        return True   # unknown -> keep it, never break the UI


def _registered_obj(name):
    try:
        return getattr(bpy.types, name, None)
    except Exception:
        return None


def _is_registered(cls):
    """True only if this exact class object is registered now.

    Unregistered Python subclasses linger in Panel.__subclasses__(),
    and a C twin may occupy the same bpy.types name, so identity
    against bpy.types is the only trustworthy test.
    """
    try:
        return _registered_obj(cls.__name__) is cls
    except Exception:
        return False


def _all_panel_classes():
    """Every panel class: Python subclasses AND bpy.types entries.

    dir(bpy.types) forces C-defined panel types to materialize;
    those are invisible to Panel.__subclasses__() until accessed,
    which is the prime suspect for the surviving Item tab.
    """
    seen, out = set(), []
    stack = list(Panel.__subclasses__())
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
    try:
        names = dir(bpy.types)
    except Exception:
        names = []
    for name in names:
        try:
            cls = getattr(bpy.types, name, None)
            if (isinstance(cls, type) and cls is not Panel
                    and issubclass(cls, Panel) and id(cls) not in seen):
                seen.add(id(cls))
                out.append(cls)
        except Exception:
            continue
    return out


def _panel_info(cls):
    """(name, space, region, category) with safe string coercion."""
    def _s(attr):
        try:
            value = getattr(cls, attr, "") or ""
            return value if isinstance(value, str) else str(value)
        except Exception:
            return ""
    return cls.__name__, _s("bl_space_type"), _s("bl_region_type"), \
        _s("bl_category")


def _is_desktop_panel(cls):
    name, space, region, category = _panel_info(cls)
    if name in _KNOWN_DESKTOP_PANELS:
        return True
    return (space == "VIEW_3D" and region == "UI"
            and category.strip().casefold() in _DESKTOP_CATEGORIES)


def _inventory():
    """Registered VIEW_3D/UI categories + remaining desktop panels.

    Returns (categories dict, desktop [(name, category, cls)],
    unknown [names]) where unknown = registered VIEW3D_* panels
    with empty space/region/category (suspected C panels whose
    attributes Python cannot see).
    """
    categories, desktop, unknown = {}, [], []
    for cls in _all_panel_classes():
        try:
            if not _is_registered(cls):
                continue
            name, space, region, category = _panel_info(cls)
            if space == "VIEW_3D" and region == "UI":
                categories[category] = categories.get(category, 0) + 1
            elif name.startswith("VIEW3D_") and not (
                    space and region and category):
                unknown.append(name)
            if not _is_forge_panel(cls) and _is_desktop_panel(cls):
                desktop.append((name, category, cls))
        except Exception:
            continue
    desktop.sort(key=lambda item: (item[1], item[0]))
    return categories, desktop, sorted(set(unknown))


def _active_categories():
    """active_panel_category of every viewport sidebar, if readable."""
    active = []
    try:
        screen = bpy.context.screen
        if screen is None:
            return active
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for region in area.regions:
                if region.type == "UI":
                    try:
                        active.append(region.active_panel_category)
                    except Exception:
                        pass
    except Exception:
        pass
    return active


def _try_activate_category(category):
    """Set the sidebar tab; False when read-only (v14 evidence)."""
    ok = False
    try:
        screen = bpy.context.screen
        if screen is None:
            return False
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for region in area.regions:
                if region.type == "UI":
                    try:
                        region.active_panel_category = category
                        ok = True
                    except Exception:
                        pass
    except Exception:
        pass
    return ok


def _activate_forge_category():
    _try_activate_category(_target_category())


def _unregister_by_name(cls):
    """Unregister cls and any bpy.types twin occupying its name.

    Returns (gone, error_text): gone only when bpy.types no longer
    holds the name at all.
    """
    name = cls.__name__
    candidates, errors = [], []
    for cand in (cls, _registered_obj(name)):
        if cand is not None and all(cand is not c for c in candidates):
            if _is_registered(cand):
                candidates.append(cand)
    for cand in candidates:
        try:
            bpy.utils.unregister_class(cand)
            _hidden_panel_ids.add(id(cand))
        except Exception as exc:
            errors.append("%s: %s: %s"
                          % (name, type(exc).__name__, exc))
    return _registered_obj(name) is None, "; ".join(errors)


def _direct_mutate(cls, new_category):
    """Last resort for panels refusing unregister (likely C panels):
    mutate bl_category / bl_options in place and report read-back.
    PanelType may ignore this until re-register; the next sweep's
    inventory shows whether it took effect."""
    name = cls.__name__
    _mutated_names.add(name)
    notes = []
    try:
        cls.bl_category = new_category
        notes.append("bl_category now %r"
                     % (getattr(cls, "bl_category", None),))
    except Exception as exc:
        notes.append("bl_category set failed: %s: %s"
                     % (type(exc).__name__, exc))
    try:
        options = set(getattr(cls, "bl_options", ()) or ())
        cls.bl_options = options | {"INSTANCED", "DEFAULT_CLOSED"}
        notes.append("bl_options now %r"
                     % (getattr(cls, "bl_options", None),))
    except Exception as exc:
        notes.append("bl_options set failed: %s: %s"
                     % (type(exc).__name__, exc))
    if name not in _failure_logged:
        _failure_logged.add(name)
        print("Forge 3D v28: direct mutate", name, "->",
              new_category, "|", "; ".join(notes), flush=True)
    return notes


def _relocate_panel(cls, new_category):
    """Move a desktop panel into our category instead of removing it:
    unregister -> bl_category=new -> register (collapsed). Used for
    panels that keep re-registering after removal. Restores the
    original category if re-registering fails."""
    name, _space, _region, old_category = _panel_info(cls)
    gone, error = _unregister_by_name(cls)
    if not gone:
        _direct_mutate(cls, new_category)
        return False, error
    try:
        cls.bl_category = new_category
        try:
            options = set(getattr(cls, "bl_options", ()) or ())
            cls.bl_options = options | {"DEFAULT_CLOSED"}
        except Exception:
            pass
        bpy.utils.register_class(cls)
        _relocated_names.add(name)
        return True, ""
    except Exception as exc:
        try:
            cls.bl_category = old_category
            bpy.utils.register_class(cls)
        except Exception:
            pass
        return False, "%s relocate: %s: %s" % (
            name, type(exc).__name__, exc)


def _merge_forge_into(category):
    """Merge every Forge-category panel into a stuck desktop tab.

    Only called when that tab cannot be removed and is the active
    one (or none is active), so the single remaining tab holds our
    panels on top. Children unregister first, parents register
    first. Moved names are remembered so the guard protects them
    even though their category now reads Item/Tool/View/Animation.
    """
    panels = []
    for cls in _all_panel_classes():
        try:
            if not _is_registered(cls):
                continue
            name, space, region, cat = _panel_info(cls)
            # A direct-mutated desktop panel also reads category
            # "Forge"; never merge (or protect) it as one of ours.
            if name in _merge_failed_names:
                continue
            if (name in _KNOWN_DESKTOP_PANELS
                    or name in _mutated_names) \
                    and name not in _relocated_names:
                continue
            if space == "VIEW_3D" and region == "UI" \
                    and cat in _OUR_CATEGORIES:
                panels.append(cls)
        except Exception:
            continue
    if not panels:
        print("Forge 3D v28: merge into", category,
              "skipped, no Forge panels found", flush=True)
        return 0
    children = [c for c in panels if getattr(c, "bl_parent_id", "")]
    parents = [c for c in panels if not getattr(c, "bl_parent_id", "")]
    moved, unregistered = [], set()
    for cls in children + parents:      # unregister children first
        gone, error = _unregister_by_name(cls)
        if gone:
            unregistered.add(id(cls))
            _merged_panel_names.add(cls.__name__)
        else:
            _merge_failed_names.add(cls.__name__)
            print("Forge 3D v28: merge unregister failed",
                  cls.__name__, error, flush=True)
    for cls in parents + children:      # register parents first
        if id(cls) not in unregistered:
            continue
        try:
            cls.bl_category = category
            if cls.__name__.startswith("FORGE3D_PT_studio"):
                try:
                    cls.bl_order = -100 + int(
                        getattr(cls, "bl_order", 0) or 0)
                except Exception:
                    pass
            bpy.utils.register_class(cls)
            moved.append(cls.__name__)
        except Exception as exc:
            print("Forge 3D v28: merge register failed",
                  cls.__name__, type(exc).__name__, exc, flush=True)
            try:
                cls.bl_category = "Forge 3D"
                bpy.utils.register_class(cls)
            except Exception:
                pass
    if moved:
        _panel_guard["merged_category"] = category
        _try_activate_category(category)
        print("Forge 3D v28: Forge panels merged into stuck "
              "tab", repr(category), ":", moved, flush=True)
    return len(moved)


def _hide_desktop_panels():
    """One diagnostic sweep: remove/relocate desktop N-panel tabs.

    Logs after every sweep: all remaining VIEW_3D/UI categories,
    remaining Item/Tool/View/Animation panel names, active tab,
    removed/relocated/failed names, and suspected C panels.
    Returns how many panels this sweep removed or relocated.
    """
    _panel_guard["sweeps"] += 1
    sweep = _panel_guard["sweeps"]
    # Panels registered under Forge after a merge join the merged tab.
    merged = _panel_guard.get("merged_category")
    if merged:
        try:
            late = [cls for cls in _all_panel_classes()
                    if _is_registered(cls)
                    and cls.__name__ not in _merge_failed_names
                    and cls.__name__ not in _mutated_names
                    and cls.__name__ not in _KNOWN_DESKTOP_PANELS
                    and _panel_info(cls)[3] in _OUR_CATEGORIES
                    and _panel_info(cls)[1] == "VIEW_3D"
                    and _panel_info(cls)[2] == "UI"]
            if late:
                _merge_forge_into(merged)
        except Exception as exc:
            print("Forge 3D v28: late Forge merge skipped:",
                  exc, flush=True)
    _categories, desktop, _unknown = _inventory()
    targets = [cls for _name, _cat, cls in desktop]
    # Children (with a parent panel) first, so parents unregister clean.
    targets.sort(key=lambda c: 0 if getattr(c, "bl_parent_id", "") else 1)
    removed, relocated, failed = [], [], []
    for cls in targets:
        name = cls.__name__
        try:
            if _removed_counts.get(name, 0) >= 2:
                # Keeps coming back: relocate it collapsed into our
                # tab instead of fighting its add-on forever.
                ok, error = _relocate_panel(cls, _target_category())
                if ok:
                    relocated.append(name)
                else:
                    failed.append(name)
                    if name not in _failure_logged:
                        _failure_logged.add(name)
                        print("Forge 3D v28: relocate failed",
                              error, flush=True)
                continue
            gone, error = _unregister_by_name(cls)
            if gone:
                _removed_counts[name] = _removed_counts.get(name, 0) + 1
                removed.append(name)
            else:
                failed.append(name)
                if name not in _failure_logged:
                    print("Forge 3D v28: unregister failed",
                          error, flush=True)
                _direct_mutate(cls, _target_category())
        except Exception as exc:
            failed.append(name)
            print("Forge 3D v28: sweep target skipped", name,
                  type(exc).__name__, exc, flush=True)
    categories, desktop, unknown = _inventory()
    active = _active_categories()
    _panel_guard["remaining"] = len(desktop)
    print("Forge 3D v28: panel sweep", sweep,
          "categories:", categories,
          "desktop_remaining:",
          [(name, cat) for name, cat, _cls in desktop],
          "active:", active,
          "removed:", removed,
          "relocated:", relocated,
          "failed:", failed,
          "unknown_view3d_panels:", unknown[:40],
          "merged_into:", _panel_guard.get("merged_category"),
          flush=True)
    if removed or relocated:
        _activate_forge_category()
    # Stuck-tab escalation: desktop panels survive, or none survive
    # but the active tab is a desktop category we cannot switch away
    # from (read-only) — the empty cached tab from the v14 shots.
    active_desktop = [cat for cat in active
                      if isinstance(cat, str)
                      and cat.strip().casefold() in _DESKTOP_CATEGORIES]
    if desktop:
        _panel_guard["stuck"] += 1
    elif active_desktop and not _try_activate_category(
            _target_category()):
        _panel_guard["stuck"] += 1
    else:
        _panel_guard["stuck"] = 0
    if (_panel_guard["stuck"] >= 3
            and not _panel_guard.get("merged_category")):
        remaining_cats = [cat for _n, cat, _c in desktop if cat]
        stuck_cat = None
        for candidate in active_desktop + remaining_cats:
            if candidate.strip().casefold() in _DESKTOP_CATEGORIES:
                stuck_cat = candidate
                break
        # Merge only when the stuck tab is active or none is: if
        # Forge is already the active tab, merging could strand the
        # sidebar on an empty Forge category, so keep sweeping and
        # let the log carry the diagnosis instead.
        if stuck_cat and (active_desktop or not active):
            print("Forge 3D v28: stuck tab", repr(stuck_cat),
                  "after", _panel_guard["stuck"],
                  "sweeps; merging Forge panels into it", flush=True)
            _merge_forge_into(stuck_cat)
            _panel_guard["stuck"] = 0
        elif stuck_cat:
            print("Forge 3D v28: stuck tab", repr(stuck_cat),
                  "but active tab is", active,
                  "; merge withheld, guard keeps sweeping",
                  flush=True)
            _panel_guard["stuck"] = 0
    # v16: Python inventory clean != tab gone (v15 screenshot), so
    # a clean sweep arms the UI-region tab rebuild ladder. Panels
    # removed after a finished rebuild may leave a fresh stale
    # tab, so that re-arms the ladder (recreation cap still counts).
    desktop_cats = [cat for cat in categories
                    if cat.strip().casefold() in _DESKTOP_CATEGORIES]
    clean = (not desktop and not desktop_cats
             and not _panel_guard.get("merged_category"))
    if (removed or relocated) and _tab_rebuild["done"]:
        _rearm_tab_rebuild("panels removed after rebuild, sweep %d"
                           % sweep, schedule=clean)
    elif clean:
        _schedule_tab_rebuild("clean sweep %d categories=%s"
                              % (sweep, categories))
    return len(removed) + len(relocated)


def _panel_guard_tick():
    """Repeating sweep for late-registered desktop panels.

    Fast (every 2s) while add-ons are still registering or a tab is
    stuck, then a slow 15s watch; stops after that so it never
    costs anything during modelling. Returning a float reschedules
    the timer; None stops it.
    """
    _panel_guard["tries"] += 1
    try:
        removed = _hide_desktop_panels()
    except Exception as exc:
        print("Forge 3D v28: panel guard skipped:", exc,
              flush=True)
        removed = 0
    if removed or _panel_guard.get("remaining"):
        _panel_guard["clean"] = 0
    else:
        _panel_guard["clean"] += 1
    tries = _panel_guard["tries"]
    if tries < 40:            # first ~80s: catch late registration
        return 2.0
    if tries < 60:            # then slow watch (~5 more minutes)
        return 15.0
    categories, desktop, _unknown = _inventory()
    print("Forge 3D v28: panel guard done after", tries,
          "sweeps, clean streak", _panel_guard["clean"],
          "final categories:", categories,
          "desktop_remaining:",
          [(name, cat) for name, cat, _cls in desktop],
          "merged_into:", _panel_guard.get("merged_category"),
          flush=True)
    return None


def _arm_panel_guard(reset=True):
    """Start (or restart) the repeating desktop-tab guard timer.

    Merge/relocation memory is kept across file loads: panels that
    were merged into a stuck tab must stay protected.
    """
    if reset:
        _panel_guard["tries"] = 0
        _panel_guard["clean"] = 0
        _panel_guard["stuck"] = 0
    try:
        if not bpy.app.timers.is_registered(_panel_guard_tick):
            bpy.app.timers.register(_panel_guard_tick,
                                    first_interval=0.5, persistent=True)
    except Exception as exc:
        print("Forge 3D v28: panel guard arm skipped:", exc,
              flush=True)


# ------------------------------------- v18 UI-region tab rebuild (Item)
# Ladder after a clean sweep (no desktop panels/categories left in
# Python, no merged tab): the screenshot is the only detector for
# the stale Item tab, so every stage runs and logs what executed,
# ending with area recreation — a fresh ScrArea/region whose tab
# list can only be built from currently registered panels (Forge).
#   stage 0: area/region tag_redraw, wait a frame
#   stage 1: space.show_region_ui = False, wait (region really hides)
#   stage 2: show_region_ui = True + activate Forge + tag_redraw
#   stage 3: area_split the viewport, flip the new area's type away
#            and back (fresh space/regions, not the copied cache),
#            restore the phone space settings, area_join keeping
#            the NEW area (source is kept: v11 evidence) so the old
#            area with the stale tab memory is the one removed.
# Safety: only on the settled phone layout (1-2 VIEW_3D areas, big
# main viewport, desktop layout untouched), every step guarded,
# split/join failure retries a bounded number of times (a modal
# home dialog can make area ops poll-fail), a failed join after a
# successful split is retried as a pending join before anything
# else, and recreations are capped per file load.
_tab_rebuild = {"stage": 0, "defer": 0, "attempts": 0, "recreations": 0,
                "done": False, "scheduled": False, "pending_join": None,
                "join_tries": 0, "steps": []}
_TAB_REBUILD_MAX_RECREATIONS = 3


def _rebuild_log(step):
    _tab_rebuild["steps"].append(step)
    print("Forge 3D v28: tab rebuild:", step, flush=True)


def _schedule_tab_rebuild(reason):
    """Arm the ladder once; clean sweeps call this repeatedly."""
    if _tab_rebuild["done"] or _tab_rebuild["scheduled"]:
        return
    if _panel_guard.get("merged_category"):
        return   # the stuck tab IS our tab now; never rebuild it away
    try:
        if not bpy.app.timers.is_registered(_tab_rebuild_tick):
            bpy.app.timers.register(_tab_rebuild_tick,
                                    first_interval=0.6, persistent=True)
        _tab_rebuild["scheduled"] = True
        _rebuild_log("scheduled (%s)" % reason)
    except Exception as exc:
        print("Forge 3D v28: tab rebuild arm skipped:", exc,
              flush=True)


def _rearm_tab_rebuild(reason, schedule=True):
    """Reset the ladder (new stale tab may exist) and schedule it.

    Recreations keep counting toward the per-load cap so a panel
    that keeps re-registering cannot cause endless split/join.
    """
    if _tab_rebuild["scheduled"]:
        return
    _tab_rebuild.update(stage=0, defer=0, attempts=0, done=False,
                        pending_join=None, join_tries=0, steps=[])
    if schedule:
        _schedule_tab_rebuild(reason)
    else:
        _rebuild_log("re-armed, waiting for a clean sweep (%s)" % reason)


def _reset_tab_rebuild(reason):
    """Full reset per file load: new screen, new stale-tab chance."""
    _tab_rebuild.update(stage=0, defer=0, attempts=0, recreations=0,
                        done=False, pending_join=None, join_tries=0,
                        steps=[])
    _rebuild_log("reset (%s)" % reason)


def _tag_redraw_area(area):
    """tag_redraw the area and every region; returns regions hit."""
    hit = 0
    try:
        area.tag_redraw()
    except Exception:
        pass
    for region in list(getattr(area, "regions", ()) or ()):
        try:
            region.tag_redraw()
            hit += 1
        except Exception:
            pass
    return hit


def _settled_phone_layout():
    """(main, strip, reason): main only on the settled phone layout.

    Settled = 1 VIEW_3D area, or main + short bottom strip, with a
    main viewport big enough to split. Desktop layout (Properties/
    Outliner shown via «قوائم»), maximize placeholders and mid-
    reshape states all defer instead of being fought.
    """
    try:
        screen = bpy.context.screen
        if screen is None:
            return None, None, "no screen"
        areas = list(screen.areas)
        if not areas or len(areas) > 2 or any(
                a.type != "VIEW_3D" for a in areas):
            return None, None, "areas %s" % [a.type for a in areas]
        main = _main_view3d(screen)
        main_ptr = main.as_pointer() if main is not None else None
        strip = next((a for a in areas
                      if a.as_pointer() != main_ptr), None)
        if strip is not None and strip.height >= 240:
            return None, None, "second area is not the bottom strip"
        if main is None or main.width < 320 or main.height < 300:
            return None, None, "main viewport too small %sx%s" % (
                getattr(main, "width", 0), getattr(main, "height", 0))
        return main, strip, ""
    except Exception as exc:
        return None, None, "%s: %s" % (type(exc).__name__, exc)


_SPACE_ATTRS = ("show_gizmo", "show_gizmo_navigate", "show_gizmo_tool",
                "show_object_info", "show_annotation", "clip_start",
                "clip_end", "lens", "lock_camera")
_SHADING_ATTRS = ("type", "light", "color_type", "single_color",
                  "use_scene_lights", "use_scene_world", "show_cavity",
                  "show_shadows", "show_object_outline")
_OVERLAY_ATTRS = ("show_overlays", "show_floor", "show_axis_x",
                  "show_axis_y", "show_axis_z", "show_cursor",
                  "show_stats", "show_text", "show_outline_selected")


def _snapshot_space(space):
    """Phone space settings to restore on the recreated area."""
    snap = {}
    for group, attrs in (("space", _SPACE_ATTRS),
                         ("shading", _SHADING_ATTRS),
                         ("overlay", _OVERLAY_ATTRS)):
        obj = space if group == "space" else getattr(space, group, None)
        values = {}
        for attr in attrs:
            try:
                value = getattr(obj, attr)
                values[attr] = tuple(value) if hasattr(
                    value, "__len__") and not isinstance(
                        value, str) else value
            except Exception:
                pass
        snap[group] = values
    try:
        region_3d = space.region_3d
        snap["view"] = {
            "view_distance": region_3d.view_distance,
            "view_location": tuple(region_3d.view_location),
            "view_rotation": tuple(region_3d.view_rotation),
            "view_perspective": region_3d.view_perspective,
        }
    except Exception:
        snap["view"] = {}
    return snap


def _restore_space(space, snap):
    """Phone flags first, then the snapshot; all guarded."""
    _set(space, "show_region_ui", True)
    _set(space, "show_region_toolbar", False)
    _set(space, "show_region_header", False)
    _set(space, "show_region_tool_header", True)
    for group, values in snap.items():
        if group == "view":
            obj = getattr(space, "region_3d", None)
        elif group == "space":
            obj = space
        else:
            obj = getattr(space, group, None)
        for attr, value in values.items():
            _set(obj, attr, value)


def _area_center(area):
    return (area.x + area.width // 2, area.y + area.height // 2)


def _join_areas(screen, keep, drop):
    """area_join keeping `keep` (source is kept, v11 evidence)."""
    region = next((r for r in keep.regions if r.type == "WINDOW"), None)
    with bpy.context.temp_override(window=bpy.context.window,
                                   screen=screen, area=keep,
                                   region=region):
        result = bpy.ops.screen.area_join(source_xy=_area_center(keep),
                                          target_xy=_area_center(drop))
    return bool(result) and "FINISHED" in result


def _retry_pending_join():
    """Finish a split whose join failed; True when layout restored."""
    pending = _tab_rebuild.get("pending_join")
    if not pending:
        return True
    keep_ptr, drop_ptr, before_count = pending
    try:
        screen = bpy.context.screen
        areas = list(screen.areas) if screen else []
        keep = next((a for a in areas
                     if a.as_pointer() == keep_ptr), None)
        drop = next((a for a in areas
                     if a.as_pointer() == drop_ptr), None)
        if keep is None or drop is None:
            restored = len(areas) <= before_count
            _rebuild_log("pending join: area gone, areas=%s restored=%s"
                         % ([a.type for a in areas], restored))
            return restored
        ok = _join_areas(screen, keep, drop)
        areas = list(bpy.context.screen.areas)
        _rebuild_log("pending join retry ok=%s areas=%s"
                     % (ok, [(a.type, a.width, a.height) for a in areas]))
        return ok and len(areas) <= before_count
    except Exception as exc:
        _rebuild_log("pending join retry failed: %s: %s"
                     % (type(exc).__name__, exc))
        return False


def _recreate_main_area(main, strip):
    """Replace the main viewport area with a freshly created one.

    Returns True only when the layout is back to its prior shape
    with the new area as the main viewport. On split success but
    join failure, records a pending join for the timer to finish.
    """
    screen = bpy.context.screen
    before = list(screen.areas)
    before_ptrs = {a.as_pointer() for a in before}
    main_ptr = main.as_pointer()
    snap = _snapshot_space(main.spaces.active)
    region = next((r for r in main.regions if r.type == "WINDOW"), None)
    with bpy.context.temp_override(window=bpy.context.window,
                                   screen=screen, area=main,
                                   region=region):
        result = bpy.ops.screen.area_split(direction="VERTICAL",
                                           factor=0.5)
    if not result or "FINISHED" not in result:
        _rebuild_log("area_split not finished: %r" % (result,))
        return False
    areas = list(bpy.context.screen.areas)
    strip_ptr = strip.as_pointer() if strip is not None else None
    cand = [a for a in areas if a.as_pointer() != strip_ptr]
    new = next((a for a in cand
                if a.as_pointer() not in before_ptrs), None)
    old = next((a for a in cand if a.as_pointer() == main_ptr), None)
    if old is None and new is not None and len(cand) > 1:
        old = max((a for a in cand
                   if a.as_pointer() != new.as_pointer()),
                  key=lambda a: a.width * a.height)
    if new is None and old is not None and len(cand) > 1:
        new = max((a for a in cand
                   if a.as_pointer() != old.as_pointer()),
                  key=lambda a: a.width * a.height)
    _rebuild_log("area_split done, areas=%s new=%s old=%s" % (
        [(a.type, a.width, a.height) for a in areas],
        bool(new), bool(old)))
    if new is None or old is None:
        if len(areas) > len(before) and len(cand) >= 2:
            # Layout first: join the halves back either way.
            _tab_rebuild["pending_join"] = (
                cand[0].as_pointer(), cand[1].as_pointer(),
                len(before))
            _rebuild_log("split halves unidentified; pending join "
                         "recorded to restore layout")
        return False
    # Fresh space/regions on the new area: flipping its type away
    # and back drops the split-copied region data (and any copied
    # tab cache) instead of trusting the duplicate.
    flipped = False
    try:
        new.type = "PROPERTIES"
        new.type = "VIEW_3D"
        flipped = new.type == "VIEW_3D"
    except Exception as exc:
        _rebuild_log("new area type flip failed: %s: %s"
                     % (type(exc).__name__, exc))
    _rebuild_log("new area type flip PROPERTIES->VIEW_3D ok=%s" % flipped)
    if new.type != "VIEW_3D":
        # Roll back: keep the old viewport, join the broken half away.
        try:
            ok = _join_areas(screen, old, new)
        except Exception as exc:
            ok = False
            _rebuild_log("rollback join failed: %s: %s"
                         % (type(exc).__name__, exc))
        if not ok:
            _tab_rebuild["pending_join"] = (
                old.as_pointer(), new.as_pointer(), len(before))
        _rebuild_log("rollback join keeping old area ok=%s" % ok)
        return False
    _restore_space(new.spaces.active, snap)
    _tag_redraw_area(new)
    try:
        ok = _join_areas(screen, new, old)
    except Exception as exc:
        ok = False
        _rebuild_log("area_join failed: %s: %s"
                     % (type(exc).__name__, exc))
    areas = list(bpy.context.screen.areas)
    main_now = _main_view3d(bpy.context.screen)
    restored = len(areas) == len(before)
    kept_new = (main_now is not None
                and main_now.as_pointer() == new.as_pointer())
    _rebuild_log("area_join keeping new area ok=%s areas=%s "
                 "kept_new=%s active=%s" % (
                     ok, [(a.type, a.width, a.height) for a in areas],
                     kept_new, _active_categories()))
    if ok and restored:
        if main_now is not None:
            _try_activate_category(_target_category())
            _tag_redraw_area(main_now)
        return True
    _tab_rebuild["pending_join"] = (
        new.as_pointer(), old.as_pointer(), len(before))
    return False


def _finish_tab_rebuild(note):
    _tab_rebuild["done"] = True
    _tab_rebuild["scheduled"] = False
    _rebuild_log("done (%s); steps=%s" % (note, _tab_rebuild["steps"]))


def _tab_rebuild_tick():
    """One ladder stage per tick so redraws happen between stages.

    Returning a float reschedules; None stops. Defers (bounded)
    while desktop panels remain, the layout is not settled, or a
    modal dialog makes area ops fail.
    """
    state = _tab_rebuild
    try:
        if state["pending_join"]:
            if _retry_pending_join():
                state["pending_join"] = None
                state["recreations"] += 1
                _finish_tab_rebuild("pending join completed")
                return None
            state["join_tries"] += 1
            if state["join_tries"] < 5:
                return 2.0
            state["pending_join"] = None
            _finish_tab_rebuild("pending join gave up after 5 tries; "
                                "extra area may remain")
            return None
        categories, desktop, _unknown = _inventory()
        desktop_cats = [cat for cat in categories
                        if cat.strip().casefold() in _DESKTOP_CATEGORIES]
        if desktop or desktop_cats or _panel_guard.get("merged_category"):
            state["defer"] += 1
            if state["defer"] == 1 or state["defer"] % 10 == 0:
                _rebuild_log("deferred, desktop panels/categories "
                             "still present: categories=%s remaining=%s"
                             % (categories,
                                [name for name, _c, _cl in desktop]))
            if state["defer"] < 30:
                return 2.0
            state["scheduled"] = False
            _rebuild_log("stopped deferring; next clean sweep re-arms")
            return None
        main, strip, reason = _settled_phone_layout()
        if main is None:
            state["defer"] += 1
            if state["defer"] == 1 or state["defer"] % 10 == 0:
                _rebuild_log("deferred, layout not settled: %s" % reason)
            if state["defer"] < 40:
                return 1.0
            state["scheduled"] = False
            _rebuild_log("stopped deferring; reshape/toggle re-arms")
            return None
        state["defer"] = 0
        space = main.spaces.active
        stage = state["stage"]
        if stage == 0:
            hit = _tag_redraw_area(main)
            _rebuild_log("stage0 tag_redraw area+regions (%d regions), "
                         "categories=%s active=%s"
                         % (hit, categories, _active_categories()))
            state["stage"] = 1
            return 0.45
        if stage == 1:
            _set(space, "show_region_ui", False)
            hit = _tag_redraw_area(main)
            _rebuild_log("stage1 show_region_ui=False readback=%r "
                         "tag_redraw %d regions"
                         % (getattr(space, "show_region_ui", None), hit))
            state["stage"] = 2
            return 0.6
        if stage == 2:
            _set(space, "show_region_ui", True)
            activated = _try_activate_category(_target_category())
            hit = _tag_redraw_area(main)
            _rebuild_log("stage2 show_region_ui=True readback=%r "
                         "activate %s ok=%s tag_redraw %d regions "
                         "active=%s" % (
                             getattr(space, "show_region_ui", None),
                             _target_category(), activated, hit,
                             _active_categories()))
            state["stage"] = 3
            return 0.6
        # Stage 3: recreate the area. Python cannot see the stale
        # tab, so this runs even though stages 0-2 may have worked.
        if state["recreations"] >= _TAB_REBUILD_MAX_RECREATIONS:
            _finish_tab_rebuild("recreation cap %d reached; toggle "
                                "stages only" % state["recreations"])
            return None
        state["attempts"] += 1
        _rebuild_log("stage3 recreate attempt %d (main %sx%s strip=%s)"
                     % (state["attempts"], main.width, main.height,
                        bool(strip)))
        try:
            recreated = _recreate_main_area(main, strip)
        except Exception as exc:
            recreated = False
            _rebuild_log("recreate raised: %s: %s"
                         % (type(exc).__name__, exc))
            if not state["pending_join"]:
                try:
                    areas = list(bpy.context.screen.areas)
                    strip_ptr = (strip.as_pointer()
                                 if strip is not None else None)
                    cand = [a for a in areas
                            if a.as_pointer() != strip_ptr]
                    expected = 2 if strip is not None else 1
                    if len(areas) > expected and len(cand) >= 2:
                        keep = next(
                            (a for a in cand
                             if a.as_pointer() != main.as_pointer()),
                            cand[0])
                        drop = next(
                            a for a in cand
                            if a.as_pointer() != keep.as_pointer())
                        state["pending_join"] = (
                            keep.as_pointer(), drop.as_pointer(),
                            expected)
                        _rebuild_log("pending join recorded after "
                                     "recreate raised")
                except Exception:
                    pass
        if recreated:
            state["recreations"] += 1
            categories, desktop, _unknown = _inventory()
            _rebuild_log("after recreation categories=%s "
                         "desktop_remaining=%s active=%s" % (
                             categories,
                             [name for name, _c, _cl in desktop],
                             _active_categories()))
            _finish_tab_rebuild("area recreated")
            return None
        if state["pending_join"]:
            return 1.5
        if state["attempts"] < 8:
            _rebuild_log("recreate attempt %d failed, retrying"
                         % state["attempts"])
            return 3.0
        _finish_tab_rebuild("recreate gave up after %d attempts"
                            % state["attempts"])
        return None
    except Exception as exc:
        _rebuild_log("tick skipped: %s: %s"
                     % (type(exc).__name__, exc))
        state["attempts"] += 1
        if state["attempts"] < 8:
            return 3.0
        state["scheduled"] = False
        return None


# ------------------------------------------------------------------ panels
class _StudioPanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"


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
        grid.scale_y = 2.5
        grid.operator("forge3d.studio_mode", text=A("مجسّم"),
                      icon="OBJECT_DATAMODE").mode = "OBJECT"
        grid.operator("forge3d.studio_mode", text=A("تحرير"),
                      icon="EDITMODE_HLT").mode = "EDIT"
        grid.operator("forge3d.studio_mode", text=A("نحت"),
                      icon="SCULPTMODE_HLT").mode = "SCULPT"
        grid.operator("forge3d.studio_mode", text=A("تلوين"),
                      icon="BRUSH_DATA").mode = "VERTEX_PAINT"
        grid.operator("forge3d.shortcut", text=A("توسيط"),
                      icon="FULLSCREEN_ENTER").action = "FRAME_ALL"
        layout.label(text=A("أدوات نحت لمسية"), icon="BRUSH_DATA")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for kind, label in (("DRAW", "رسم"), ("CLAY", "طين"),
                            ("SMOOTH", "تنعيم"), ("GRAB", "سحب"),
                            ("PINCH", "ضغط"), ("CREASE", "تجعيد"),
                            ("FLATTEN", "تسطيح"), ("SCRAPE", "كشط"),
                            ("INFLATE", "نفخ"), ("BLOB", "كتلة"),
                            ("LAYER", "طبقة"), ("MASK", "قناع حماية"),
                            ("POSE", "وضعية"), ("NUDGE", "دفع"),
                            ("CLOTH", "قماش"),
                            ("DRAW_SHARP", "رسم حاد"),
                            ("THUMB", "إبهام"), ("ELASTIC", "تشوه مرن"),
                            ("BOUNDARY", "حدود مرنة"),
                            ("SLIDE_RELAX", "إرخاء انزلاقي"),
                            ("SIMPLIFY", "تبسيط نحت"),
                            ("CLAY_THUMB", "إبهام طين"),
                            ("PAINT_SCULPT", "رسم على النحت"),
                            ("SMEAR", "مسح لوني")):
            grid.operator("forge3d.sculpt_tool", text=A(label)).kind = kind
        layout.label(text=A("نمذجة مبسطة"), icon="MODIFIER")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for action, label in (("SUBDIVIDE", "تقسيم"), ("MIRROR", "مرآة"),
                              ("ARRAY", "تكرار"), ("SOLIDIFY", "سماكة"),
                              ("BEVEL", "حواف ناعمة"), ("SMOOTH", "تنعيم"),
                              ("MIRROR_Y", "مرآة أمام وخلف"),
                              ("ARRAY_Y", "صف أمامي"),
                              ("DECIMATE", "تبسيط الشكل"),
                              ("WIREFRAME", "هيكل سلكي"),
                              ("ADD_CIRCLE", "دائرة"),
                              ("ADD_GRID", "شبكة أرضية"),
                              ("ADD_CURVE", "منحنى"),
                              ("ADD_EMPTY", "عنصر فارغ"),
                              ("MIRROR_Z", "مرآة فوق وتحت"),
                              ("ARRAY_Z", "صف عمودي"),
                              ("SCREW", "دوران لولبي"),
                              ("WAVE", "موجة"),
                              ("ADD_ARMATURE", "هيكل عظمي"),
                              ("ADD_BEZIER_CIRCLE", "دائرة منحنى"),
                              ("ADD_NURBS", "سطح نيربس"),
                              ("ADD_SPEAKER", "سماعة"),
                              ("ADD_FORCE", "قوة فيزيائية"),
                              ("MIRROR_XZ", "مرآة مزدوجة"),
                              ("ARRAY_6", "صف سداسي"),
                              ("BEVEL_BIG", "حواف كبيرة"),
                              ("CAST_CUBE", "تحويل لمكعب"),
                              ("SIMPLE_BEND", "انحناء كبير")):
            grid.operator("forge3d.model_action", text=A(label)).action = action


class FORGE3D_PT_studio_look(_StudioPanel):
    bl_label = A("3 خامات وإضاءة")
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 2

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("خامة بنقرة"), icon="MATERIAL")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for kind, label in (("GOLD", "ذهبي"), ("CHROME", "كروم"),
                            ("MARBLE", "رخام"), ("WOOD", "خشب"),
                            ("GLASS", "زجاج"), ("NEON", "نيون"),
                            ("CLAY", "طين"), ("MATTE_BLACK", "أسود مطفي"),
                            ("SILVER", "فضي"), ("COPPER", "نحاسي"),
                            ("EMERALD", "زمرد"), ("PEARL", "لؤلؤي"),
                            ("CHAMPAGNE", "ذهبي شمبين"),
                            ("VELVET", "مخمل أحمر"),
                            ("GLASS_GREEN", "زجاج أخضر"),
                            ("HOLOGRAM", "هولوغرام"),
                            ("PLATINUM", "بلاتين"), ("AMETHYST", "جمشت"),
                            ("OAK", "بلوط"), ("LINEN", "كتان"),
                            ("SILK_PINK", "حرير وردي"),
                            ("GLASS_RED", "زجاج أحمر"),
                            ("NEON_BLUE", "نيون أزرق"),
                            ("LAVA", "حمم بركانية"),
                            ("LAPIS", "لازورد"), ("JADE", "يشم"),
                            ("OPAL", "أوبال"), ("TOPAZ", "توباز"),
                            ("BASALT", "بازلت"), ("GRANITE", "جرانيت"),
                            ("TERRAZZO", "تيرازو"), ("CORK", "فلين"),
                            ("RATTAN", "راتان"), ("SUEDE", "شمواه"),
                            ("GLASS_SMOKE", "زجاج مدخن"),
                            ("GLASS_GOLD", "زجاج ذهبي"),
                            ("NEON_GREEN", "نيون أخضر"),
                            ("GLOW_BLUE", "توهج أزرق"),
                            ("ICE_CRYSTAL", "كريستال ثلجي"),
                            ("SAND_GOLD", "رمل ذهبي")):
            grid.operator("forge3d.material", text=A(label)).kind = kind
        layout.label(text=A("إضاءة جاهزة"), icon="LIGHT_SUN")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for kind, label in (("THREE_POINT", "ثلاث نقاط"), ("SUNSET", "غروب"),
                            ("SOFTBOX", "إضاءة ناعمة"), ("NEON", "نيون ليلي"),
                            ("GOLDEN", "ساعة ذهبية"), ("MOON", "ضوء قمر"),
                            ("MUSEUM", "متحف دافئ"),
                            ("UNDERWATER", "تحت الماء"),
                            ("FOREST", "غابة خضراء"),
                            ("CITY_NIGHT", "مدينة ليلية"),
                            ("STAGE", "مسرح وحفل"),
                            ("FIREPLACE", "مدفأة دافئة"),
                            ("EGYPT_SUN", "شمس مصرية"),
                            ("AURORA", "شفق قطبي"),
                            ("BAKERY", "مخبز دافئ"),
                            ("SPACE", "فضاء أزرق"),
                            ("NILE_DAWN", "فجر النيل"),
                            ("CAIRO_NOON", "ظهر القاهرة"),
                            ("ALEX_SEA", "بحر الإسكندرية"),
                            ("DESERT_DUSK", "غسق الصحراء"),
                            ("MARKET_LANTERNS", "فوانيس السوق"),
                            ("MOSQUE_GOLD", "ذهبي المسجد"),
                            ("REEF_GLOW", "توهج الشعاب"),
                            ("BAMBOO_MIST", "ضباب الخيزران"),
                            ("ICE_CAVE", "كهف جليدي"),
                            ("GAME_ARCADE", "أركيد ألعاب")):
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
        layout.label(text=A("تصوير بجودة تختارها"), icon="RENDER_STILL")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for quality, label in (("DRAFT", "تصوير مسودة"),
                               ("FAST", "تصوير سريع"),
                               ("BALANCED", "تصوير متوازن"),
                               ("HIGH", "تصوير عالي"),
                               ("ULTRA", "تصوير فائق"),
                               ("POSTER", "تصوير ملصق"),
                               ("CINEMA", "تصوير سينمائي"),
                               ("PRINT", "تصوير طباعة"),
                               ("SQUARE", "تصوير مربع"),
                               ("VERTICAL", "تصوير عمودي"),
                               ("WIDE", "تصوير واسع"),
                               ("THUMBNAIL", "تصوير مصغرة"),
                               ("WALLPAPER", "خلفية هاتف"),
                               ("ULTRAWIDE", "فائق العرض"),
                               ("PORTRAIT", "تصوير بورتريه"),
                               ("LANDSCAPE", "تصوير أفقي")):
            props = _btn(grid, "forge3d.stage_render", label,
                         "RENDER_STILL")
            if props is not None:
                _set_prop(props, "quality", quality)
        layout.label(text=A("تصدير بنقرة"), icon="EXPORT")
        grid = layout.grid_flow(row_major=True, columns=2, align=True)
        grid.scale_y = 2.4
        for fmt, label in (("GLB", "GLB"), ("OBJ", "OBJ"),
                           ("STL", "STL للطباعة"), ("FBX", "FBX للألعاب"),
                           ("PLY", "PLY"), ("GLTF", "glTF منفصل"),
                           ("USD", "USD"), ("ABC", "ABC للسينما"),
                           ("X3D", "X3D"), ("DAE", "DAE"),
                           ("BVH", "BVH للحركة"),
                           ("GLB_SELECTED", "GLB للمحدد"),
                           ("OBJ_SELECTED", "OBJ للمحدد"),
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
        grid.scale_y = 2.4
        for kind, label in (("SPIN", "دوران"), ("BOUNCE", "نطاط"),
                            ("FLOAT", "طفو"), ("SWAY", "تأرجح"),
                            ("PULSE", "نبض"), ("SLIDE", "انزلاق"),
                            ("RISE", "صعود ودوران"),
                            ("SPIN_REVERSE", "دوران عكسي"),
                            ("FLIP", "شقلبة"), ("PENDULUM", "بندول"),
                            ("CIRCLE", "دائري"), ("GROW", "ظهور"),
                            ("SPIRAL", "حلزوني"), ("WIGGLE", "تمايل"),
                            ("HEARTBEAT", "نبض قلب"), ("SWING", "أرجوحة"),
                            ("ORBIT", "مدار"), ("DIVE", "غوص"),
                            ("WAVE_RIDE", "ركوب موجة"),
                            ("TWIST", "التواء"),
                            ("NINJA_JUMP", "قفز النينجا"),
                            ("ROBOT_DANCE", "رقصة الروبوت"),
                            ("ROCKET_LAUNCH", "إطلاق صاروخ"),
                            ("BUTTERFLY", "رفرفة فراشة"),
                            ("CAT_POUNCE", "انقضاض قطة"),
                            ("SPIN_DOUBLE", "دوران مزدوج"),
                            ("BOUNCE_HIGH", "نطاط عالٍ"),
                            ("SLIDE_DIAGONAL", "انزلاق قطري")):
            try:
                grid.operator("forge3d.animate_preset",
                              text=A(label)).kind = kind
            except Exception:
                pass
        col.operator("forge3d.help_ar", text=A("تعليمات عربية"), icon="HELP")


_CLASSES = (FORGE3D_OT_studio_search, FORGE3D_OT_scenes_home,
            FORGE3D_OT_home, FORGE3D_OT_mode, FORGE3D_OT_touch_add,
            FORGE3D_OT_touch_move, FORGE3D_OT_touch_rotate,
            FORGE3D_OT_touch_scale, FORGE3D_OT_touch_undo,
            FORGE3D_OT_animate_preset, FORGE3D_OT_toggle_desktop, FORGE3D_PT_studio_create,
            FORGE3D_PT_studio_edit, FORGE3D_PT_studio_look,
            FORGE3D_PT_studio_finish)


# ------------------------------------------------------------------ startup
def _mark_phone_setup_done():
    """Forge 3D home replaces the old Phone Setup dialog."""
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
        print("Forge 3D: phone config mark skipped:", exc)


def _deferred():
    _mark_phone_setup_done()
    try:
        print("Forge 3D step: apply_big_ui()", flush=True)
        apply_big_ui()
    except Exception as exc:
        print("Forge 3D: big UI skipped:", exc)
    # Close splash / Quick Setup if it is up, then save prefs so the
    # desktop quick-setup never returns on this device.
    for op in ("splash_close",):
        try:
            getattr(bpy.ops.wm, op)()
        except Exception:
            pass
    try:
        _hide_desktop_panels()
        _arm_panel_guard()  # v18: keep sweeping for late Item panels
    except Exception as exc:
        print("Forge 3D v28: late panel hide skipped:", exc)
    try:
        print("Forge 3D step: tidy_workspaces()", flush=True)
        tidy_workspaces()
        print("Forge 3D step: reshape_screen()", flush=True)
        reshape_screen()
        print("Forge 3D step: starter_scene()", flush=True)
        starter_scene()
        _done["reshaped"] = True
    except Exception as exc:
        print("Forge 3D: reshape skipped:", exc)
    try:
        bpy.ops.wm.save_userpref()
    except Exception as exc:
        print("Forge 3D: save_userpref skipped:", exc)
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
    """Open our sidebar tab by default (Forge 3D, or the merged tab).

    active_panel_category is read-only on this build (v14 log), so
    failure is logged once and the panel guard's merge fallback
    handles a stuck active desktop tab instead of spamming retries.
    """
    _forge_tab_tries["n"] += 1
    try:
        target = _target_category()
        active = _active_categories()
        if active and all(cat == target for cat in active):
            if not _forge_tab_tries.get("logged_ok"):
                _forge_tab_tries["logged_ok"] = True
                print("Forge 3D v28: sidebar tab active:",
                      target, flush=True)
            return None
        if _try_activate_category(target):
            print("Forge 3D v28: sidebar tab set to", target,
                  "was", active, flush=True)
            return None
        if not _forge_tab_tries.get("logged_fail"):
            _forge_tab_tries["logged_fail"] = True
            print("Forge 3D v28: tab activate read-only, "
                  "active:", active, "target:", target, flush=True)
    except Exception as exc:
        if not _forge_tab_tries.get("logged_fail"):
            _forge_tab_tries["logged_fail"] = True
            print("Forge 3D v28: tab timer skipped:", exc,
                  flush=True)
    if _forge_tab_tries["n"] < 8:
        return 2.0
    return None


def _show_home():
    try:
        screen = bpy.context.screen
        view3d = _main_view3d(screen)
        print("Forge 3D step: home (deferred), areas:",
              [a.type for a in screen.areas], flush=True)
        if view3d is not None:
            with bpy.context.temp_override(window=bpy.context.window,
                                           screen=screen, area=view3d):
                bpy.ops.forge3d.home("INVOKE_DEFAULT")
        else:
            bpy.ops.forge3d.home("INVOKE_DEFAULT")
        print("Forge 3D: home dialog invoked", flush=True)
    except Exception as exc:
        print("Forge 3D: home skipped:", exc, flush=True)
    return None


@persistent
def _on_load(_filepath):
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    _reset_tab_rebuild("file load")
    _arm_panel_guard()  # add-ons may re-register Item tabs per file


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            print("Forge 3D: cannot register %s: %s"
                  % (cls.__name__, exc))
    # استبدال شريط الأدوات الإنجليزي الأصلي (خيارات + أيقونات وضع صغيرة
    # icons) with our Arabic phone bar; fall back to appending.
    try:
        bpy.utils.unregister_class(bpy.types.VIEW3D_HT_tool_header)
        bpy.utils.register_class(FORGE3D_HT_phone_bar)
        print("Forge 3D v28: English tool header replaced",
              flush=True)
    except Exception as exc:
        print("Forge 3D v28: header replace skipped:", exc,
              flush=True)
        try:
            bpy.types.VIEW3D_HT_tool_header.append(_draw_phone_bar)
        except Exception as exc2:
            print("Forge 3D: toolbar skipped:", exc2)
    try:
        _hide_desktop_panels()
        _arm_panel_guard()
    except Exception as exc:
        print("Forge 3D v28: hide desktop panels skipped:", exc,
              flush=True)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    apply_big_ui()
    if not bpy.app.timers.is_registered(_deferred):
        bpy.app.timers.register(_deferred, first_interval=1.2,
                                persistent=True)
    print("Forge 3D v28: واجهة عربية كاملة، شريطان لمسيان "
          "بتسميات كاملة وأيقونات عربية التلميح، تبويبات سطح "
          "المكتب مخفية وإعادة بناء تبويبات المنطقة مسلّحة")


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    try:
        if bpy.app.timers.is_registered(_panel_guard_tick):
            bpy.app.timers.unregister(_panel_guard_tick)
        if bpy.app.timers.is_registered(_tab_rebuild_tick):
            bpy.app.timers.unregister(_tab_rebuild_tick)
            _tab_rebuild["scheduled"] = False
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
