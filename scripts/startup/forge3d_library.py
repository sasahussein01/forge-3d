# Forge 3D v22 — libraries: procedural textures/materials, ready
# models (199), device import (glTF/GLB/OBJ/FBX/STL/PLY) and Sketchfab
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
from bpy.props import EnumProperty, StringProperty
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
    "version": (22, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("مكتبات خامات ومواد وموديلات جاهزة واستيراد من الجهاز "
                     "وبحث وتنزيل Sketchfab بحساب المستخدم"),
}

_SKETCHFAB = {"results": [], "query": "", "error": "", "status": ""}
_TEXTURE_QUERY = {"text": ""}
_MODEL_QUERY = {"text": ""}


def _invoke_popup(context, operator, width):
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
    ("TRAVERTINE", "ترافرتين", "wave", (0.90, 0.84, 0.72), (0.78, 0.70, 0.56), 8.0, 0.55, 0.0),
    ("OAK_WOOD", "خشب بلوط", "wave", (0.72, 0.54, 0.34), (0.52, 0.36, 0.20), 5.0, 0.72, 0.0),
    ("WALNUT", "خشب جوز داكن", "wave", (0.42, 0.30, 0.20), (0.28, 0.19, 0.12), 5.0, 0.65, 0.0),
    ("PINE_WOOD", "خشب صنوبر فاتح", "wave", (0.88, 0.72, 0.48), (0.72, 0.54, 0.32), 6.0, 0.78, 0.0),
    ("BAMBOO", "خيزران", "wave", (0.82, 0.72, 0.46), (0.64, 0.54, 0.30), 10.0, 0.6, 0.0),
    ("CORK", "فلين طبيعي", "voronoi", (0.80, 0.64, 0.42), (0.62, 0.46, 0.28), 18.0, 0.95, 0.0),
    ("CONCRETE", "خرسانة ناعمة", "noise", (0.68, 0.68, 0.70), (0.54, 0.54, 0.56), 7.0, 0.9, 0.0),
    ("CONCRETE_RAW", "خرسانة خام", "noise", (0.58, 0.57, 0.55), (0.40, 0.39, 0.38), 4.0, 1.0, 0.0),
    ("BRICK_RED", "طوب أحمر", "brick", (0.68, 0.34, 0.26), (0.55, 0.26, 0.20), 4.0, 0.92, 0.0),
    ("BRICK_WHITE", "طوب أبيض", "brick", (0.92, 0.90, 0.86), (0.80, 0.78, 0.72), 4.0, 0.88, 0.0),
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
    ("GALAXY", "مجرة نجوم", "noise", (0.08, 0.10, 0.26), (0.42, 0.30, 0.72), 3.0, 0.5, 0.0),
    ("NEON_GRID", "شبكة نيون", "checker", (0.06, 0.06, 0.14), (0.20, 0.85, 0.95), 10.0, 0.4, 0.0),
    ("PAPER", "ورق قديم", "noise", (0.92, 0.86, 0.70), (0.80, 0.72, 0.54), 6.0, 0.95, 0.0),
    ("PAPYRUS", "بردي مصري", "wave", (0.88, 0.78, 0.54), (0.74, 0.62, 0.38), 12.0, 0.92, 0.0),
    ("HONEYCOMB", "خلية نحل", "voronoi", (0.96, 0.74, 0.28), (0.82, 0.56, 0.16), 9.0, 0.45, 0.0),
    ("SNAKE_SKIN", "جلد ثعبان", "voronoi", (0.42, 0.52, 0.34), (0.26, 0.36, 0.20), 11.0, 0.5, 0.05),
    ("PEARL", "لؤلؤ وردي", "wave", (0.96, 0.90, 0.88), (0.88, 0.78, 0.80), 4.0, 0.15, 0.1),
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
    if key in ("LAVA", "NEON_GRID", "GALAXY"):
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
# Ready-model catalog mirrors forge3d_scenes (199). The full Arabic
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
def sketchfab_search(query, token=""):
    """Public Sketchfab search for downloadable models. Works without
    a token for search; download needs the user's own token."""
    q = urllib.parse.quote(str(query or "car"))
    url = ("https://api.sketchfab.com/v3/search?type=models"
           "&downloadable=true&count=24&q=" + q)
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
    bl_label = A("بحث Sketchfab")
    bl_description = A("ابحث في موديلات Sketchfab القابلة للتنزيل")
    bl_options = {"REGISTER"}

    query: StringProperty(name=A("كلمة البحث"), default="car")

    def execute(self, context):
        try:
            _SKETCHFAB["results"] = sketchfab_search(self.query)
            _SKETCHFAB["query"] = self.query
            _SKETCHFAB["error"] = ""
            _SKETCHFAB["status"] = "ok"
        except Exception as exc:
            _SKETCHFAB["results"] = []
            _SKETCHFAB["error"] = str(exc)[:160]
            _SKETCHFAB["status"] = "error"
            self.report({"WARNING"}, A("فشل بحث Sketchfab"))
            return {"CANCELLED"}
        self.report({"INFO"}, A("نتائج Sketchfab") + ": %d"
                    % len(_SKETCHFAB["results"]))
        return {"FINISHED"}


class FORGE3D_OT_sketchfab_download(Operator):
    bl_idname = "forge3d.sketchfab_download"
    bl_label = A("تنزيل من Sketchfab")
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
                        A("أدخل توكن Sketchfab الخاص بك أولًا"))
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
    """مكتبات الخامات والموديلات وSketchfab"""
    bl_idname = "forge3d.library_home"
    bl_label = A("المكتبات — خامات وموديلات")
    bl_description = A("خامات إجرائية وموديلات جاهزة واستيراد وSketchfab")
    bl_options = {"REGISTER"}

    section: EnumProperty(items=[
        ("TEXTURES", A("خامات ومواد"), ""),
        ("MODELS", A("موديلات جاهزة"), ""),
        ("IMPORT", A("استيراد من الجهاز"), ""),
        ("SKETCHFAB", "Sketchfab", ""),
    ], default="TEXTURES")

    def invoke(self, context, event):
        return _invoke_popup(context, self, 760)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("مكتبات Forge 3D"), icon="MATERIAL")
        row = layout.row(align=True)
        row.scale_y = 1.9
        for key, label in (("TEXTURES", "خامات"), ("MODELS", "موديلات"),
                           ("IMPORT", "استيراد"),
                           ("SKETCHFAB", "Sketchfab")):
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

    def _draw_textures(self, layout):
        layout.label(text=A("خامات ومواد إجرائية") + " (%d) — "
                     % len(TEXTURES) + A("طبّق بنقرة"))
        layout.label(text=A("تُطبق على المجسّم النشط أو كرة معاينة"))
        for i in range(0, len(TEXTURES), 3):
            row = layout.row(align=True)
            row.scale_y = 1.9
            for entry in TEXTURES[i:i + 3]:
                op = row.operator("forge3d.texture_apply",
                                  text=A(entry[1]))
                op.kind = entry[0]

    def _draw_models(self, layout):
        kinds = model_kinds()
        layout.label(text=A("موديلات ومشاهد جاهزة") + " (%d) — "
                     % len(kinds) + A("ابنِ بنقرة"))
        shown = kinds[:48]
        for i in range(0, len(shown), 3):
            row = layout.row(align=True)
            row.scale_y = 1.9
            for kind in shown[i:i + 3]:
                label = _MODEL_AR.get(kind, kind.replace("_", " ").title())
                op = row.operator("forge3d.scene", text=A(label))
                op.kind = kind
        layout.label(text=A("كل الموديلات في صفحة المشاهد والبحث العربي"))

    def _draw_import(self, layout):
        layout.label(text=A("استيراد موديل من جهازك"), icon="IMPORT")
        layout.label(text="glTF / GLB / OBJ / FBX / STL / PLY")
        row = layout.row(align=True)
        row.scale_y = 2.4
        row.operator("forge3d.import_model",
                     text=A("اختر ملف موديل من الجهاز"), icon="FILE_FOLDER")
        layout.label(text=A("يُستورد مباشرة إلى المشهد الحالي"))

    def _draw_sketchfab(self, layout):
        layout.label(text="Sketchfab — " + A("موديلات قابلة للتنزيل"),
                     icon="WORLD")
        layout.label(text=A("البحث عام، والتنزيل بحسابك وتوكنك أنت"))
        layout.label(text=A("احترم ترخيص كل موديل وانسبه لصاحبه"))
        try:
            layout.prop(bpy.context.scene, "forge_sketchfab_token",
                        text=A("توكن Sketchfab الخاص بك"))
        except Exception:
            pass
        layout.label(text=A("التوكن للجلسة فقط ولا يُحفظ في الكود"))
        row = layout.row(align=True)
        row.scale_y = 2.0
        for query, label in (("car", "سيارات"), ("house", "منازل"),
                             ("robot", "روبوتات"), ("tree", "أشجار")):
            op = row.operator("forge3d.sketchfab_search", text=A(label))
            op.query = query
        if _SKETCHFAB["status"] == "error":
            layout.label(text=A("فشل البحث") + ": " + _SKETCHFAB["error"],
                         icon="ERROR")
        results = _SKETCHFAB["results"]
        if results:
            layout.label(text=A("نتائج") + " «" + _SKETCHFAB["query"]
                         + "» (%d)" % len(results))
            for item in results[:12]:
                box = layout.box()
                box.label(text=item["name"][:56])
                box.label(text=A("صاحب الموديل") + ": "
                          + item["author"][:40] + " — "
                          + A("الترخيص") + ": " + item["license"])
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
                ("SKETCHFAB", "Sketchfab", "WORLD")):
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
            name=A("توكن Sketchfab"), subtype="PASSWORD",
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
    print("Forge 3D Library v22: %d textures, models, import, Sketchfab"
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
