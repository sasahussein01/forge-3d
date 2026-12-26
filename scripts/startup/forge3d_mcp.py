# Forge 3D v28 — public MCP server (one-tap tunnel + strong token).
# Full control for the user's own agent: scenes, city builder, objects,
# materials, lighting, cameras, animation, sculpt/model actions, save,
# export, render, screenshot and token-only Python. The public URL is
# temporary; stopping revokes the URL and token instantly. No control
# without the token. Part of Forge 3D Studio (GPL; see PROGRESS-AR.md).
import base64
import hmac
import http.client
import json
import math
import os
import queue
import random
import secrets
import socket
import ssl
import struct
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty  # noqa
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
    "name": "Forge 3D — MCP عام",
    "author": "Forge 3D",
    "version": (28, 0, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
    "description": A("خادم MCP عام بنقرة واحدة: رابط مؤقت وتوكن قوي "
                     "وتحكم كامل بالمشاهد والموديلات والرندر"),
}

LOCAL_PORT = 8766
_state = {
    "running": False, "token": "", "public_url": "", "provider": "",
    "status": "off", "error": "", "started_at": 0.0, "requests": 0,
}
_server = None
_tunnel = None
_job_queue = queue.Queue()
_timer_armed = False


# ------------------------------------------------------------ main thread
def _process_jobs():
    """Run queued MCP tool calls on the UI thread (bpy is not
    thread-safe). Returns the timer interval while running."""
    try:
        while True:
            job = _job_queue.get_nowait()
            try:
                job["result"] = job["fn"]()
            except Exception as exc:
                job["error"] = "%s: %s" % (type(exc).__name__, exc)
            job["done"].set()
    except queue.Empty:
        pass
    return 0.15 if _state["running"] else None


def _run_on_main(fn, timeout=180.0):
    if threading.current_thread() is threading.main_thread():
        return fn()
    job = {"fn": fn, "done": threading.Event(), "result": None,
           "error": None}
    _job_queue.put(job)
    if not job["done"].wait(timeout):
        raise TimeoutError("tool timed out after %ss" % timeout)
    if job["error"]:
        raise RuntimeError(job["error"])
    return job["result"]


def _arm_timer():
    global _timer_armed
    try:
        if not bpy.app.timers.is_registered(_process_jobs):
            bpy.app.timers.register(_process_jobs, first_interval=0.2,
                                    persistent=True)
        _timer_armed = True
    except Exception as exc:
        print("Forge MCP: timer arm skipped:", exc)


# ------------------------------------------------------------ helpers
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
        print("Forge MCP: op %s skipped: %s" % (idname, exc))
        return False


def _mat(name, color, metallic=0.0, roughness=0.55, emission=None,
         emission_strength=0.0, alpha=1.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    try:
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*color, 1.0)
            bsdf.inputs["Metallic"].default_value = metallic
            bsdf.inputs["Roughness"].default_value = roughness
            if "Alpha" in bsdf.inputs:
                bsdf.inputs["Alpha"].default_value = alpha
            if emission is not None:
                key = ("Emission Color" if "Emission Color" in bsdf.inputs
                       else "Emission")
                if key in bsdf.inputs:
                    bsdf.inputs[key].default_value = (*emission, 1.0)
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = \
                        emission_strength
    except Exception:
        pass
    return m


def _box(name, loc, dims, material, rot=(0, 0, 0)):
    x, y, z = dims[0] / 2, dims[1] / 2, dims[2] / 2
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    return obj


def _cyl(name, loc, radius, depth, material, rot=(0, 0, 0), seg=18,
         r_top=None):
    rt = radius if r_top is None else max(r_top, 0.001)
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts.append((radius * math.cos(a), radius * math.sin(a),
                       -depth / 2))
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts.append((rt * math.cos(a), rt * math.sin(a), depth / 2))
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((i, j, seg + j, seg + i))
    faces.append(tuple(reversed(range(seg))))
    faces.append(tuple(range(seg, 2 * seg)))
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    return obj


def _ball(name, loc, radii, material, seg=18, rings=11):
    if isinstance(radii, (int, float)):
        radii = (radii, radii, radii)
    rx, ry, rz = radii
    verts = [(0, 0, rz)]
    for r in range(1, rings):
        phi = math.pi * r / rings
        for s in range(seg):
            th = 2 * math.pi * s / seg
            verts.append((rx * math.sin(phi) * math.cos(th),
                          ry * math.sin(phi) * math.sin(th),
                          rz * math.cos(phi)))
    verts.append((0, 0, -rz))
    faces = []
    for s in range(seg):
        faces.append((0, 1 + s, 1 + (s + 1) % seg))
    for r in range(rings - 2):
        a0 = 1 + r * seg
        b0 = a0 + seg
        for s in range(seg):
            j = (s + 1) % seg
            faces.append((a0 + s, b0 + s, b0 + j, a0 + j))
    last = len(verts) - 1
    base = 1 + (rings - 2) * seg
    for s in range(seg):
        faces.append((base + s, last, base + (s + 1) % seg))
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    return obj


def _aim(pos, target):
    dx, dy, dz = (target[0] - pos[0], target[1] - pos[1],
                  target[2] - pos[2])
    return (math.atan2(math.hypot(dx, dy), -dz), 0.0,
            math.atan2(-dx, dy))


def _camera(pos, target, lens=38):
    data = bpy.data.cameras.new("ForgeMCPCamera")
    data.lens = lens
    obj = bpy.data.objects.new("ForgeMCPCamera", data)
    obj.location = pos
    obj.rotation_euler = _aim(pos, target)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    return obj


def _light(name, kind, pos, target, energy, color=(1, 1, 1), size=4.0):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if kind == "AREA":
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = size * 0.7
    obj = bpy.data.objects.new(name, data)
    obj.location = pos
    obj.rotation_euler = _aim(pos, target)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _world(color, strength):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ForgeMCPWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (*color, 1.0)
        bg.inputs[1].default_value = strength


def _frame_camera_view():
    """Switch VIEW_3D areas to the scene camera so a city/scene built
    over MCP is actually visible on the phone screen."""
    try:
        screen = bpy.context.screen
        if screen is None:
            return
        for area in screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if hasattr(space, "region_3d") and space.region_3d:
                        space.region_3d.view_perspective = "CAMERA"
                region = next((r for r in area.regions
                               if r.type == "WINDOW"), None)
                if region is not None:
                    try:
                        with bpy.context.temp_override(area=area,
                                                       region=region):
                            bpy.ops.view3d.view_camera()
                    except Exception:
                        pass
    except Exception as exc:
        print("Forge MCP: camera view skipped:", exc)


def _export_dir():
    for base in (os.path.expanduser("~/Documents/Forge3D"),
                 os.path.expanduser("~/Forge3D"),
                 tempfile.gettempdir()):
        try:
            os.makedirs(base, exist_ok=True)
            return base
        except Exception:
            continue
    return tempfile.gettempdir()


# ------------------------------------------------------------ city builder
def build_city(description="", seed=7, style="modern", blocks=5):
    """Procedural professional city: grid roads, varied towers with
    lit windows, street lights, trees, cars, park, plaza, camera."""
    rng = random.Random(int(seed) if str(seed).isdigit() else 7)
    blocks = max(3, min(8, int(blocks or 5)))
    night = "ليل" in str(description) or style == "night"
    desert = "صحر" in str(description) or style == "desert"
    created = []
    ground_c = (0.10, 0.11, 0.14) if night else (
        (0.86, 0.74, 0.54) if desert else (0.42, 0.55, 0.40))
    asphalt = _mat("CityAsphalt", (0.13, 0.13, 0.15), roughness=0.95)
    created.append(_box("CityGround", (0, 0, -0.12),
                        (blocks * 9 + 14, blocks * 9 + 14, 0.24),
                        _mat("CityGroundM", ground_c, roughness=1.0)))
    palette = [(0.82, 0.80, 0.76), (0.68, 0.72, 0.80), (0.88, 0.76, 0.62),
               (0.55, 0.62, 0.72), (0.92, 0.88, 0.82), (0.62, 0.58, 0.54)]
    if desert:
        palette = [(0.90, 0.78, 0.58), (0.84, 0.68, 0.48),
                   (0.94, 0.84, 0.66), (0.78, 0.62, 0.44)]
    glass = _mat("CityGlass", (0.35, 0.55, 0.78), metallic=0.4,
                 roughness=0.18,
                 emission=(1.0, 0.82, 0.50) if night else None,
                 emission_strength=0.9 if night else 0.0)
    gold = _mat("CityGold", (0.79, 0.66, 0.42), metallic=0.85,
                roughness=0.3)
    win_m = _mat("CityWindows", (1.0, 0.85, 0.55) if night
                 else (0.45, 0.62, 0.82), roughness=0.25,
                 emission=(1.0, 0.80, 0.45) if night else None,
                 emission_strength=1.4 if night else 0.0)
    step = 9.0
    half = (blocks - 1) * step / 2
    # roads both directions + dashes
    for i in range(blocks + 1):
        c = -half - step / 2 + i * step
        created.append(_box("RoadNS", (c, 0, 0.02),
                            (2.6, blocks * step + 8, 0.06), asphalt))
        created.append(_box("RoadEW", (0, c, 0.02),
                            (blocks * step + 8, 2.6, 0.06), asphalt))
    dash = _mat("CityDash", (0.95, 0.94, 0.90), roughness=0.7)
    for i in range(blocks * 4):
        c = -half - 4 + i * 2.4
        created.append(_box("Dash", (c, -half - step / 2, 0.07),
                            (1.1, 0.16, 0.03), dash))
    towers = 0
    for bx in range(blocks):
        for by in range(blocks):
            cx = -half + bx * step
            cy = -half + by * step
            dist = math.hypot(bx - blocks / 2 + 0.5, by - blocks / 2 + 0.5)
            if bx == blocks // 2 and by == blocks // 2:
                # central plaza + fountain + obelisk
                created.append(_cyl("Plaza", (cx, cy, 0.10), 3.6, 0.2,
                                    _mat("PlazaStone", (0.78, 0.75, 0.70),
                                         roughness=0.8), seg=32))
                created.append(_cyl("Fountain", (cx, cy, 0.45), 1.7, 0.5,
                                    _mat("FountainWater", (0.25, 0.58, 0.85),
                                         roughness=0.12, alpha=0.92),
                                    seg=28))
                created.append(_box("Obelisk", (cx, cy, 3.4),
                                    (0.7, 0.7, 5.6),
                                    _mat("ObeliskStone", (0.84, 0.72, 0.54),
                                         roughness=0.9)))
                created.append(_cyl("ObeliskTip", (cx, cy, 6.55), 0.48, 0.8,
                                    gold, r_top=0.02, seg=4))
                continue
            if rng.random() < 0.14:
                # park block
                created.append(_box("Park", (cx, cy, 0.08), (6.4, 6.4, 0.16),
                                    _mat("ParkGrass", (0.34, 0.62, 0.36),
                                         roughness=1.0)))
                for _ in range(6):
                    tx = cx + rng.uniform(-2.4, 2.4)
                    ty = cy + rng.uniform(-2.4, 2.4)
                    created.append(_cyl("TreeTrunk", (tx, ty, 0.7), 0.14,
                                        1.4, _mat("TrunkM", (0.42, 0.30, 0.20),
                                                  roughness=0.95), seg=10))
                    created.append(_ball("TreeTop", (tx, ty, 2.0),
                                         (0.95, 0.95, 1.05),
                                         _mat("LeafM", (0.30, 0.60, 0.34),
                                              roughness=0.95)))
                continue
            height = max(2.6, rng.uniform(3.0, 11.0) - dist * 1.5)
            w = rng.uniform(3.4, 5.2)
            d = rng.uniform(3.4, 5.2)
            body_m = _mat("Tower%d" % towers,
                          palette[rng.randrange(len(palette))],
                          roughness=0.65)
            created.append(_box("Tower", (cx, cy, height / 2),
                                (w, d, height), body_m))
            created.append(_box("TowerRoof", (cx, cy, height + 0.22),
                                (w * 0.72, d * 0.72, 0.45),
                                _mat("RoofM", (0.30, 0.30, 0.34),
                                     roughness=0.8)))
            if height > 8.5:
                created.append(_cyl("TowerSpire", (cx, cy, height + 1.3),
                                    0.09, 2.2, gold, r_top=0.02, seg=10))
                created.append(_ball("TowerBeacon", (cx, cy, height + 2.5),
                                     0.20,
                                     _mat("BeaconM", (1.0, 0.45, 0.40),
                                          emission=(1.0, 0.35, 0.30),
                                          emission_strength=1.6)))
            # window strips on the street-facing side
            floors = max(2, int(height / 2.3))
            for f in range(floors):
                z = 1.1 + f * 2.3
                if z > height - 0.4:
                    break
                created.append(_box("Windows", (cx, cy - d / 2 - 0.03, z),
                                    (w * 0.82, 0.06, 1.15), win_m))
                created.append(_box("WindowsSide",
                                    (cx - w / 2 - 0.03, cy, z),
                                    (0.06, d * 0.82, 1.15), glass))
            towers += 1
    # street lights + cars on the main avenue
    lamp_m = _mat("StreetLamp", (1.0, 0.88, 0.60),
                  emission=(1.0, 0.84, 0.52),
                  emission_strength=1.6 if night else 0.5)
    pole_m = _mat("PoleM", (0.35, 0.36, 0.40), metallic=0.7, roughness=0.4)
    car_cols = [(0.85, 0.30, 0.28), (0.30, 0.55, 0.90), (0.92, 0.90, 0.88),
                (0.25, 0.28, 0.34), (0.95, 0.75, 0.30)]
    for i in range(blocks * 2 + 2):
        c = -half - 4 + i * 4.4
        for sy in (-1, 1):
            created.append(_cyl("LampPole", (c, sy * (half + step / 2 + 1.6),
                                             1.9), 0.07, 3.8, pole_m, seg=8))
            created.append(_ball("LampGlow",
                                 (c, sy * (half + step / 2 + 1.6), 3.95),
                                 0.24, lamp_m, seg=12, rings=8))
        if i % 2 == 0:
            car_m = _mat("Car%d" % i, car_cols[i % len(car_cols)],
                         metallic=0.4, roughness=0.35)
            cy = -half - step / 2 + (0.65 if i % 4 else -0.65)
            created.append(_box("Car", (c, cy, 0.48), (2.0, 0.95, 0.55),
                                car_m))
            created.append(_box("CarCabin", (c - 0.1, cy, 0.95),
                                (1.05, 0.85, 0.45), glass))
            for dx, dy in ((-0.68, -0.48), (0.68, -0.48), (-0.68, 0.48),
                           (0.68, 0.48)):
                created.append(_cyl("CarWheel", (c + dx, cy + dy, 0.30),
                                    0.30, 0.20,
                                    _mat("TireM", (0.09, 0.09, 0.10),
                                         roughness=0.85),
                                    rot=(math.pi / 2, 0, 0), seg=16))
    span = blocks * step
    _camera((span * 1.05, -span * 1.3, span * 0.88), (0, 0, 2.2), lens=33)
    if night:
        _light("CityMoon", "SUN", (14, -10, 22), (0, 0, 0), 1.1,
               color=(0.72, 0.84, 1.0))
        _light("CityGlow", "AREA", (0, -span * 0.6, span * 0.8), (0, 0, 0),
               900, color=(1.0, 0.85, 0.62), size=18)
        _world((0.04, 0.06, 0.14), 0.85)
    else:
        _light("CitySun", "SUN", (16, -12, 24), (0, 0, 0), 3.9,
               color=(1, 0.95, 0.86))
        _light("CityFill", "AREA", (-span * 0.6, -span * 0.5, span * 0.7),
               (0, 0, 0), 700, color=(0.88, 0.93, 1.0), size=16)
        _world((0.50, 0.68, 0.94), 0.92)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 97
    _frame_camera_view()
    return {"objects": len(created), "towers": towers, "blocks": blocks,
            "style": "night" if night else ("desert" if desert else style),
            "description": str(description)}


# ------------------------------------------------------------ MCP tools
def _scene_info():
    scene = bpy.context.scene
    objs = []
    for o in bpy.data.objects:
        objs.append({"name": o.name, "type": o.type,
                     "location": [round(float(v), 3) for v in o.location],
                     "scale": [round(float(v), 3) for v in o.scale]})
    return {"objects": len(objs), "object_list": objs[:300],
            "camera": scene.camera.name if scene.camera else None,
            "frame": scene.frame_current,
            "filepath": getattr(bpy.data, "filepath", "") or ""}


def _find_object(name):
    obj = bpy.data.objects.get(str(name or ""))
    if obj is None:
        obj = next((o for o in bpy.data.objects
                    if o.name == str(name or "")), None)
    if obj is None:
        raise ValueError("object not found: %s" % name)
    return obj


def _image_stats(path):
    """Mean luminance / white fraction of a rendered PNG (guarded)."""
    try:
        img = bpy.data.images.load(path)
        px = list(img.pixels)
        step = max(4, (len(px) // 4000) * 4)
        vals = []
        white = 0
        for i in range(0, len(px) - 2, step):
            lum = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2]
            vals.append(lum)
            if lum > 0.97:
                white += 1
        bpy.data.images.remove(img)
        if not vals:
            return {}
        alpha = [px[i + 3] for i in range(0, len(px) - 3, step)]
        return {"mean_luminance": round(sum(vals) / len(vals), 4),
                "alpha_mean": round(sum(alpha) / max(1, len(alpha)), 4),
                "white_fraction": round(white / len(vals), 4),
                "samples": len(vals)}
    except Exception as exc:
        print("Forge MCP: image stats skipped:", exc)
        return {}


def _screenshot_base64():
    """Real render of the scene, hardened against black/white frames.

    v28: guarantees an active camera, un-hides render objects, adds a
    strong named sun+area rig, forces RGB (no zero-alpha PNG), disables
    compositing/sequencer, neutralises view transform/exposure and
    brightens the world per attempt (Workbench studio/material first,
    then EEVEE with stronger light, then OpenGL). Previous render
    settings are restored; the best (brightest non-white) frame wins.
    Stats carry engine/camera/object count/alpha so a black frame on
    SwiftShader is diagnosable instead of silent.
    """
    folder = _export_dir()
    path = os.path.join(folder, "forge3d-mcp-shot.png")
    best_path = os.path.join(folder, "forge3d-mcp-shot-best.png")
    scene = bpy.context.scene
    render = scene.render
    saved = {}
    for attr in ("engine", "filepath", "resolution_x", "resolution_y",
                 "resolution_percentage", "film_transparent"):
        try:
            saved[attr] = getattr(render, attr)
        except Exception:
            pass
    try:
        saved["color_mode"] = render.image_settings.color_mode
        saved["file_format"] = render.image_settings.file_format
    except Exception:
        pass
    for attr in ("use_compositing", "use_sequencer"):
        try:
            saved[attr] = getattr(render, attr)
        except Exception:
            pass
    try:
        saved["view_transform"] = scene.view_settings.view_transform
        saved["exposure"] = scene.view_settings.exposure
        saved["gamma"] = scene.view_settings.gamma
    except Exception:
        pass
    world_saved = None
    try:
        if scene.world is not None and scene.world.use_nodes:
            bg = scene.world.node_tree.nodes.get("Background")
            if bg is not None:
                world_saved = (tuple(bg.inputs[0].default_value),
                               bg.inputs[1].default_value)
    except Exception:
        pass
    # Guarantee a camera and visible objects.
    try:
        if scene.camera is None or scene.camera.name not in bpy.data.objects:
            _camera((16, -20, 13), (0, 0, 2.2), lens=34)
    except Exception as exc:
        print("Forge MCP: screenshot camera skipped:", exc)
    for obj in bpy.data.objects:
        try:
            if getattr(obj, "hide_render", False):
                obj.hide_render = False
        except Exception:
            pass
    # Strong named light rig (kept: it also helps the phone viewport).
    try:
        names = {o.name for o in bpy.data.objects}
        if "ForgeShotSun" not in names:
            _light("ForgeShotSun", "SUN", (14, -10, 22), (0, 0, 0), 3.2,
                   color=(1.0, 0.96, 0.90))
        if "ForgeShotFill" not in names:
            _light("ForgeShotFill", "AREA", (0, -16, 14), (0, 0, 1), 1400,
                   color=(0.92, 0.95, 1.0), size=16)
    except Exception as exc:
        print("Forge MCP: screenshot lights skipped:", exc)
    stats = {}
    best = None
    try:
        for attempt in range(4):
            ok = False
            engine_used = ""
            try:
                _frame_camera_view()
                try:
                    bpy.context.view_layer.update()
                except Exception:
                    pass
                engines = (("BLENDER_WORKBENCH",) if attempt == 0 else
                           ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE")
                           if attempt < 3 else ("BLENDER_WORKBENCH",))
                for engine in engines:
                    try:
                        render.engine = engine
                        engine_used = engine
                        break
                    except Exception:
                        continue
                if attempt in (0, 3):
                    try:
                        shading = scene.display.shading
                        shading.light = "STUDIO"
                        shading.color_type = "MATERIAL"
                        shading.show_cavity = True
                    except Exception:
                        pass
                render.filepath = path
                render.image_settings.file_format = "PNG"
                try:
                    render.image_settings.color_mode = "RGB"
                except Exception:
                    pass
                render.resolution_x = 960
                render.resolution_y = 600
                render.resolution_percentage = 100
                for attr, val in (("film_transparent", False),
                                  ("use_compositing", False),
                                  ("use_sequencer", False)):
                    try:
                        setattr(render, attr, val)
                    except Exception:
                        pass
                try:
                    scene.view_settings.view_transform = "Standard"
                    scene.view_settings.exposure = 0.35 * attempt
                    scene.view_settings.gamma = 1.0
                except Exception:
                    pass
                try:
                    _world((0.36, 0.46, 0.66), 0.9 + 0.35 * attempt)
                except Exception:
                    pass
                eevee = getattr(scene, "eevee", None)
                if eevee is not None:
                    for attr, val in (("taa_render_samples", 16),
                                      ("use_bloom", False)):
                        try:
                            setattr(eevee, attr, val)
                        except Exception:
                            pass
                if attempt == 3:
                    ok = _call_op("render.opengl", write_still=True)
                    engine_used = "OPENGL"
                else:
                    ok = _call_op("render.render", write_still=True)
                    if not ok or not os.path.exists(path):
                        ok = _call_op("render.opengl", write_still=True)
                        engine_used = "OPENGL"
            except Exception as exc:
                print("Forge MCP: screenshot attempt skipped:", exc)
                ok = False
            if ok and os.path.exists(path):
                stats = _image_stats(path)
                stats["engine"] = engine_used
                stats["attempt"] = attempt
                stats["camera"] = (scene.camera.name
                                   if scene.camera else None)
                stats["objects"] = len(bpy.data.objects)
                print("Forge MCP: screenshot attempt", attempt, stats,
                      flush=True)
                score = stats.get("mean_luminance", 0)
                if stats.get("white_fraction", 0) >= 0.92:
                    score = -1
                if best is None or score > best[0]:
                    best = (score, dict(stats))
                    try:
                        with open(path, "rb") as src, \
                                open(best_path, "wb") as dst:
                            dst.write(src.read())
                    except Exception:
                        best_path = path
                if (stats.get("white_fraction", 0) < 0.92
                        and stats.get("mean_luminance", 0) > 0.01):
                    break
                print("Forge MCP: screenshot blank, retrying", stats)
    finally:
        for attr, val in saved.items():
            try:
                if attr in ("color_mode", "file_format"):
                    setattr(render.image_settings, attr, val)
                elif attr in ("view_transform", "exposure", "gamma"):
                    setattr(scene.view_settings, attr, val)
                else:
                    setattr(render, attr, val)
            except Exception:
                pass
        if world_saved is not None:
            try:
                bg = scene.world.node_tree.nodes.get("Background")
                if bg is not None:
                    bg.inputs[0].default_value = world_saved[0]
                    bg.inputs[1].default_value = world_saved[1]
            except Exception:
                pass
    if best is None or not os.path.exists(best_path):
        raise RuntimeError("screenshot failed in this build")
    with open(best_path, "rb") as fh:
        return base64.b64encode(fh.read()).decode(), best_path, best[1]


_PY_DENY = ("import os", "import sys", "subprocess", "socket", "urllib",
            "shutil", "pathlib", "open(", "eval(", "exec(", "__import__",
            "input(", "globals(", "locals(")


def _execute_python(code):
    """Token-only Python inside the app. NOT a sandbox: a denylist
    blocks OS/network/file escapes, but the token holder is trusted
    with full scene control — documented in the UI warning."""
    text = str(code or "")
    lowered = text.lower()
    for bad in _PY_DENY:
        if bad in lowered:
            raise ValueError("blocked by Forge MCP safety list: %s" % bad)
    namespace = {"bpy": bpy, "math": math, "result": None}
    exec(compile(text, "<forge3d-mcp>", "exec"), namespace)  # noqa: S102
    result = namespace.get("result")
    return {"result": repr(result)[:4000]}


TOOLS = [
    ("app_info", "معلومات البرنامج وحالة MCP",
     {"type": "object", "properties": {}}),
    ("scene_info", "معلومات المشهد وكل الأجسام",
     {"type": "object", "properties": {}}),
    ("list_objects", "قائمة الأجسام", {"type": "object", "properties": {}}),
    ("list_scenes", "قائمة المشاهد والموديلات الجاهزة (419)",
     {"type": "object", "properties": {}}),
    ("create_scene", "بناء مشهد جاهز من المكتبة بنوعه",
     {"type": "object", "properties": {
         "kind": {"type": "string"}}, "required": ["kind"]}),
    ("build_city", "بناء مدينة احترافية كاملة من وصف",
     {"type": "object", "properties": {
         "description": {"type": "string"},
         "seed": {"type": "integer"},
         "style": {"type": "string",
                   "enum": ["modern", "night", "desert"]},
         "blocks": {"type": "integer"}}}),
    ("add_object", "إضافة جسم (cube/sphere/cylinder/cone/torus/plane/text/light/camera)",
     {"type": "object", "properties": {
         "type": {"type": "string"}, "name": {"type": "string"},
         "location": {"type": "array", "items": {"type": "number"}},
         "scale": {"type": "array", "items": {"type": "number"}},
         "rotation": {"type": "array", "items": {"type": "number"}},
         "color": {"type": "array", "items": {"type": "number"}}},
      "required": ["type"]}),
    ("delete_object", "حذف جسم بالاسم",
     {"type": "object", "properties": {"name": {"type": "string"}},
      "required": ["name"]}),
    ("transform_object", "تحريك/تدوير/تكبير جسم",
     {"type": "object", "properties": {
         "name": {"type": "string"},
         "location": {"type": "array", "items": {"type": "number"}},
         "rotation": {"type": "array", "items": {"type": "number"}},
         "scale": {"type": "array", "items": {"type": "number"}}},
      "required": ["name"]}),
    ("duplicate_object", "نسخ جسم",
     {"type": "object", "properties": {"name": {"type": "string"}},
      "required": ["name"]}),
    ("set_material", "خامة مخصصة لجسم (لون/معدن/خشونة/توهج)",
     {"type": "object", "properties": {
         "name": {"type": "string"},
         "color": {"type": "array", "items": {"type": "number"}},
         "metallic": {"type": "number"}, "roughness": {"type": "number"},
         "emission": {"type": "array", "items": {"type": "number"}}},
      "required": ["name"]}),
    ("apply_preset", "تطبيق خامة/إضاءة/كاميرا/حركة جاهزة",
     {"type": "object", "properties": {
         "category": {"type": "string",
                      "enum": ["material", "lighting", "camera",
                               "animation", "paint"]},
         "kind": {"type": "string"}}, "required": ["category", "kind"]}),
    ("model_action", "إجراء نمذجة جاهز",
     {"type": "object", "properties": {"action": {"type": "string"}},
      "required": ["action"]}),
    ("sculpt_action", "إجراء نحت جاهز",
     {"type": "object", "properties": {"action": {"type": "string"}},
      "required": ["action"]}),
    ("search_tools", "بحث عربي في 2326 أداة",
     {"type": "object", "properties": {"query": {"type": "string"}},
      "required": ["query"]}),
    ("run_tool", "تشغيل أي أداة من كتالوج البحث بمفتاحها",
     {"type": "object", "properties": {"key": {"type": "string"}},
      "required": ["key"]}),
    ("new_project", "مشروع جديد فارغ", {"type": "object", "properties": {}}),
    ("open_project", "فتح مشروع من مسار",
     {"type": "object", "properties": {"path": {"type": "string"}},
      "required": ["path"]}),
    ("save_project", "حفظ المشروع (مسار اختياري)",
     {"type": "object", "properties": {"path": {"type": "string"}}}),
    ("export", "تصدير المشهد (GLB/OBJ/STL/FBX/PLY/USD...)",
     {"type": "object", "properties": {"kind": {"type": "string"}}}),
    ("render", "رندر صورة بجودة جاهزة",
     {"type": "object", "properties": {"quality": {"type": "string"}}}),
    ("screenshot", "لقطة شاشة حقيقية من المشهد (PNG base64)",
     {"type": "object", "properties": {}}),
    ("scene_stats", "إحصاءات المشهد: أجسام ووجوه وخامات ومجموعات",
     {"type": "object", "properties": {}}),
    ("select_objects", "تحديد أجسام بالاسم أو النوع أو الكل",
     {"type": "object", "properties": {
         "names": {"type": "array", "items": {"type": "string"}},
         "type": {"type": "string"}, "all": {"type": "boolean"}}}),
    ("list_collections", "قائمة المجموعات وأجسامها",
     {"type": "object", "properties": {}}),
    ("create_collection", "إنشاء مجموعة جديدة",
     {"type": "object", "properties": {"name": {"type": "string"}},
      "required": ["name"]}),
    ("assign_collection", "نقل جسم إلى مجموعة",
     {"type": "object", "properties": {
         "object": {"type": "string"}, "collection": {"type": "string"}},
      "required": ["object", "collection"]}),
    ("add_physics", "فيزياء: جسم صلب أو قماش أو تصادم",
     {"type": "object", "properties": {
         "name": {"type": "string"},
         "kind": {"type": "string",
                  "enum": ["rigid_active", "rigid_passive", "cloth",
                           "collision"]}},
      "required": ["name", "kind"]}),
    ("add_particles", "جسيمات: مطر أو شرر أو غبار",
     {"type": "object", "properties": {
         "name": {"type": "string"}, "count": {"type": "integer"},
         "kind": {"type": "string",
                  "enum": ["rain", "sparks", "dust", "snow"]}},
      "required": ["name"]}),
    ("keyframe_object", "مفاتيح حركة لجسم عند إطارات محددة",
     {"type": "object", "properties": {
         "name": {"type": "string"},
         "frames": {"type": "array", "items": {"type": "integer"}},
         "locations": {"type": "array"},
         "rotations": {"type": "array"},
         "scales": {"type": "array"}},
      "required": ["name", "frames"]}),
    ("camera_path", "كاميرا متحركة: مسار دائري أو خطي بمفاتيح",
     {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["orbit", "dolly", "crane"]},
         "radius": {"type": "number"}, "height": {"type": "number"},
         "frames": {"type": "integer"}}}),
    ("apply_texture", "تطبيق خامة إجرائية من المكتبة (192)",
     {"type": "object", "properties": {
         "key": {"type": "string"}, "object": {"type": "string"}},
      "required": ["key"]}),
    ("sketchfab_search", "بحث سكتش فاب بالعربي مع فلاتر ترخيص",
     {"type": "object", "properties": {
         "query": {"type": "string"},
         "license": {"type": "string"},
         "downloadable_only": {"type": "boolean"}},
      "required": ["query"]}),
    ("frame_view", "تأطير الكاميرا على المشهد كاملًا",
     {"type": "object", "properties": {}}),
    ("set_world_color", "لون وقوة خلفية العالم",
     {"type": "object", "properties": {
         "color": {"type": "array", "items": {"type": "number"}},
         "strength": {"type": "number"}}}),
    ("add_light", "إضافة إضاءة (شمس/منطقة/نقطة)",
     {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["SUN", "AREA", "POINT", "SPOT"]},
         "location": {"type": "array", "items": {"type": "number"}},
         "energy": {"type": "number"},
         "color": {"type": "array", "items": {"type": "number"}}}}),
    ("add_camera", "إضافة كاميرا موجهة لهدف",
     {"type": "object", "properties": {
         "location": {"type": "array", "items": {"type": "number"}},
         "target": {"type": "array", "items": {"type": "number"}},
         "lens": {"type": "number"}}}),
    ("list_materials", "قائمة خامات المشهد ومستخدميها",
     {"type": "object", "properties": {}}),
    ("clear_scene", "مسح كل أجسام المشهد (اختياري إبقاء كاميرا وإضاءة)",
     {"type": "object", "properties": {
         "keep_camera_light": {"type": "boolean"}}}),
    ('rename_object', 'إعادة تسمية جسم', {'type': 'object', 'properties': {'name': {'type': 'string'}, 'new_name': {'type': 'string'}}, 'required': ['name', 'new_name']}),
    ('set_visibility', 'إظهار أو إخفاء جسم', {'type': 'object', 'properties': {'name': {'type': 'string'}, 'visible': {'type': 'boolean'}}, 'required': ['name']}),
    ('set_frame', 'الانتقال لإطار حركة', {'type': 'object', 'properties': {'frame': {'type': 'integer'}}, 'required': ['frame']}),
    ('get_object', 'تفاصيل جسم واحد', {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}),
    ('add_modifier', 'إضافة معدّل لجسم', {'type': 'object', 'properties': {'name': {'type': 'string'}, 'modifier': {'type': 'string'}}, 'required': ['name', 'modifier']}),
    ('frame_selected', 'تأطير العرض على المحدد', {'type': 'object', 'properties': {}}),
    ('set_active_object', 'جعل جسم نشطًا ومحددًا', {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}),
    ('delete_selected', 'حذف كل الأجسام المحددة', {'type': 'object', 'properties': {}}),
    ('set_render_settings', 'ضبط أبعاد وعينات الرندر', {'type': 'object', 'properties': {'resolution_x': {'type': 'integer'}, 'resolution_y': {'type': 'integer'}, 'samples': {'type': 'integer'}}}),
    ('list_lights_cameras', 'قائمة الإضاءات والكاميرات', {'type': 'object', 'properties': {}}),
    ('clear_materials', 'إزالة خامات جسم أو الكل', {'type': 'object', 'properties': {'name': {'type': 'string'}}}),
    ('center_objects', 'توسيط الأجسام المحددة عند الأصل', {'type': 'object', 'properties': {}}),
    ('list_textures', 'قائمة خامات المكتبة الإجرائية', {'type': 'object', 'properties': {}}),
    ('apply_template', 'بناء قالب سريع من قوالب الاستوديو', {'type': 'object', 'properties': {'kind': {'type': 'string'}}, 'required': ['kind']}),
    ('set_timeline', 'ضبط بداية ونهاية الخط الزمني والإطارات', {'type': 'object', 'properties': {'frame_start': {'type': 'integer'}, 'frame_end': {'type': 'integer'}, 'fps': {'type': 'integer'}}}),
    ('duplicate_selected', 'نسخ كل الأجسام المحددة', {'type': 'object', 'properties': {}}),
    ('ground_objects', 'إسقاط الأجسام المحددة على الأرض', {'type': 'object', 'properties': {}}),
    ('object_bounds', 'أبعاد ومركز جسم', {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}),
    ('join_selected', 'دمج الأجسام المحددة في جسم واحد', {'type': 'object', 'properties': {}}),
    ('set_origin_center', 'نقل أصل جسم إلى مركزه الهندسي', {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}),
    ('scale_all', 'تكبير أو تصغير كل الأجسام بعامل', {'type': 'object', 'properties': {'factor': {'type': 'number'}}, 'required': ['factor']}),
    ('rotate_all', 'تدوير كل الأجسام حول المحور العمودي', {'type': 'object', 'properties': {'degrees': {'type': 'number'}}, 'required': ['degrees']}),
    ('delete_by_type', 'حذف كل أجسام نوع معين', {'type': 'object', 'properties': {'type': {'type': 'string'}}, 'required': ['type']}),
    ('rename_prefix', 'إضافة بادئة لأسماء الأجسام المحددة', {'type': 'object', 'properties': {'prefix': {'type': 'string'}}, 'required': ['prefix']}),
    ("execute_python", "تنفيذ بايثون داخل البرنامج (بتوكن فقط، حدود موثقة)",
     {"type": "object", "properties": {"code": {"type": "string"}},
      "required": ["code"]}),
]


def _tool_call(name, args):
    args = args or {}
    if name == "app_info":
        return {"app": "Forge 3D", "version": "28",
                "mcp": {"running": _state["running"],
                        "provider": _state["provider"],
                        "public": bool(_state["public_url"]),
                        "requests": _state["requests"]},
                "scenes": 419, "search_tools": 2326}
    if name in ("scene_info", "list_objects"):
        return _scene_info()
    if name == "list_scenes":
        # kinds mirror forge3d_scenes; read live enum when available
        kinds = []
        try:
            props = bpy.ops.forge3d.scene.get_rna_type().properties["kind"]
            kinds = [i.identifier for i in props.enum_items]
        except Exception:
            pass
        return {"count": len(kinds), "kinds": kinds}
    if name == "create_scene":
        kind = str(args.get("kind") or "").upper()
        before = len(bpy.data.objects)
        if not _call_op("forge3d.scene", kind=kind):
            raise RuntimeError("scene kind failed: %s" % kind)
        _frame_camera_view()
        return {"kind": kind,
                "objects_added": len(bpy.data.objects) - before,
                "objects": len(bpy.data.objects)}
    if name == "build_city":
        return build_city(args.get("description", ""),
                          args.get("seed", 7), args.get("style", "modern"),
                          args.get("blocks", 5))
    if name == "add_object":
        kind = str(args.get("type") or "cube").lower()
        loc = tuple(args.get("location") or (0, 0, 1))
        scale = tuple(args.get("scale") or (1, 1, 1))
        rot = tuple(args.get("rotation") or (0, 0, 0))
        color = tuple(args.get("color") or (0.79, 0.66, 0.42))[:3]
        material = _mat("MCPMat", color, roughness=0.5)
        name_o = str(args.get("name") or ("MCP" + kind.title()))
        if kind == "sphere":
            obj = _ball(name_o, loc, (scale[0], scale[1], scale[2]),
                        material)
        elif kind == "cylinder":
            obj = _cyl(name_o, loc, scale[0], scale[2] * 2, material,
                       rot=rot)
        elif kind == "cone":
            obj = _cyl(name_o, loc, scale[0], scale[2] * 2, material,
                       rot=rot, r_top=0.02)
        elif kind == "plane":
            obj = _box(name_o, loc, (scale[0] * 2, scale[1] * 2, 0.05),
                       material, rot=rot)
        elif kind == "light":
            obj = _light(name_o, "AREA", loc, (0, 0, 0), 700, size=4)
        elif kind == "camera":
            obj = _camera(loc, (0, 0, 1))
            obj.name = name_o
        elif kind == "text":
            curve = bpy.data.curves.new(name_o, "FONT")
            curve.body = str(args.get("text") or "FORGE 3D")
            curve.extrude = 0.12
            obj = bpy.data.objects.new(name_o, curve)
            obj.location = loc
            obj.rotation_euler = rot
            bpy.context.scene.collection.objects.link(obj)
        else:  # cube / torus fallback as box
            obj = _box(name_o, loc,
                       (scale[0] * 2, scale[1] * 2, scale[2] * 2),
                       material, rot=rot)
        return {"name": obj.name, "type": obj.type}
    if name == "delete_object":
        obj = _find_object(args.get("name"))
        bpy.data.objects.remove(obj, do_unlink=True)
        return {"deleted": args.get("name"),
                "objects": len(bpy.data.objects)}
    if name == "transform_object":
        obj = _find_object(args.get("name"))
        if args.get("location"):
            obj.location = tuple(args["location"])
        if args.get("rotation"):
            obj.rotation_euler = tuple(args["rotation"])
        if args.get("scale"):
            obj.scale = tuple(args["scale"])
        return {"name": obj.name,
                "location": list(obj.location)}
    if name == "duplicate_object":
        obj = _find_object(args.get("name"))
        copy = obj.copy()
        if obj.data is not None:
            try:
                copy.data = obj.data.copy()
            except Exception:
                pass
        copy.location = (obj.location[0] + 1.5, obj.location[1],
                         obj.location[2])
        bpy.context.scene.collection.objects.link(copy)
        return {"name": copy.name}
    if name == "set_material":
        obj = _find_object(args.get("name"))
        color = tuple(args.get("color") or (0.79, 0.66, 0.42))[:3]
        emission = args.get("emission")
        material = _mat("MCPMat_" + obj.name, color,
                        metallic=float(args.get("metallic") or 0.0),
                        roughness=float(args.get("roughness") or 0.5),
                        emission=tuple(emission)[:3] if emission else None,
                        emission_strength=1.2 if emission else 0.0)
        if hasattr(obj.data, "materials"):
            if obj.data.materials:
                obj.data.materials[0] = material
            else:
                obj.data.materials.append(material)
        return {"name": obj.name, "material": material.name}
    if name == "apply_preset":
        category = str(args.get("category") or "")
        kind = str(args.get("kind") or "").upper()
        ops = {"material": "forge3d.material_preset",
               "lighting": "forge3d.lighting_preset",
               "camera": "forge3d.camera_preset",
               "animation": "forge3d.animation_preset",
               "paint": "forge3d.paint_color"}
        if category not in ops or not _call_op(ops[category], kind=kind):
            raise RuntimeError("preset failed: %s/%s" % (category, kind))
        return {"category": category, "kind": kind}
    if name == "model_action":
        action = str(args.get("action") or "").upper()
        if not (_call_op("forge3d.model_tool", action=action)
                or _call_op("forge3d.model_action", action=action)):
            raise RuntimeError("model action failed: %s" % action)
        return {"action": action}
    if name == "sculpt_action":
        action = str(args.get("action") or "").upper()
        if not _call_op("forge3d.sculpt_action", action=action):
            raise RuntimeError("sculpt action failed: %s" % action)
        return {"action": action}
    if name == "search_tools":
        # search via the tools operator catalog is not importable here;
        # run_tool keys are discoverable through tools/list + catalog.
        return {"query": args.get("query"),
                "hint": "use run_tool with a catalog key, e.g. scene_car"}
    if name == "run_tool":
        key = str(args.get("key") or "")
        if not _call_op("forge3d.tool_run", tool_id=key):
            raise RuntimeError("tool failed: %s" % key)
        return {"key": key, "objects": len(bpy.data.objects)}
    if name == "new_project":
        if not _call_op("wm.read_homefile", use_factory_startup=False):
            raise RuntimeError("new project failed")
        return {"objects": len(bpy.data.objects)}
    if name == "open_project":
        path = str(args.get("path") or "")
        if not _call_op("wm.open_mainfile", filepath=path):
            raise RuntimeError("open failed: %s" % path)
        return {"path": path, "objects": len(bpy.data.objects)}
    if name == "save_project":
        path = str(args.get("path") or "")
        if path:
            ok = _call_op("wm.save_as_mainfile", filepath=path)
        else:
            ok = _call_op("wm.save_mainfile")
            path = getattr(bpy.data, "filepath", "")
        if not ok:
            raise RuntimeError("save failed")
        return {"path": path}
    if name == "export":
        kind = str(args.get("kind") or "GLB").upper()
        if not _call_op("forge3d.quick_export", kind=kind):
            raise RuntimeError("export failed: %s" % kind)
        return {"kind": kind, "folder": _export_dir()}
    if name == "render":
        quality = str(args.get("quality") or "BALANCED").upper()
        if not _call_op("forge3d.quick_render", quality=quality):
            raise RuntimeError("render failed: %s" % quality)
        return {"quality": quality, "folder": _export_dir()}
    if name == "screenshot":
        data, path, stats = _screenshot_base64()
        return {"_image_base64": data, "path": path, "stats": stats}

    if name == "scene_stats":
        by_type = {}
        faces = 0
        for o in bpy.data.objects:
            by_type[o.type] = by_type.get(o.type, 0) + 1
            if o.type == "MESH" and o.data is not None:
                try:
                    faces += len(o.data.polygons)
                except Exception:
                    pass
        return {"objects": len(bpy.data.objects), "by_type": by_type,
                "faces": faces, "materials": len(bpy.data.materials),
                "collections": len(bpy.data.collections),
                "selected": [o.name for o in bpy.context.selected_objects],
                "active": (bpy.context.active_object.name
                           if bpy.context.active_object else None),
                "camera": (bpy.context.scene.camera.name
                           if bpy.context.scene.camera else None),
                "frame": bpy.context.scene.frame_current}
    if name == "select_objects":
        wanted = set(args.get("names") or [])
        otype = str(args.get("type") or "").upper()
        chosen = []
        for o in bpy.data.objects:
            hit = bool(args.get("all")) or o.name in wanted or \
                (otype and o.type == otype)
            try:
                o.select_set(bool(hit))
            except Exception:
                pass
            if hit:
                chosen.append(o)
        if chosen:
            try:
                bpy.context.view_layer.objects.active = chosen[0]
            except Exception:
                pass
        return {"selected": [o.name for o in chosen],
                "count": len(chosen)}
    if name == "list_collections":
        return {"collections": [
            {"name": c.name, "objects": [o.name for o in c.objects],
             "children": [ch.name for ch in c.children]}
            for c in bpy.data.collections]}
    if name == "create_collection":
        cname = str(args.get("name") or "مجموعة")
        coll = bpy.data.collections.get(cname) or \
            bpy.data.collections.new(cname)
        try:
            scene_coll = bpy.context.scene.collection
            if coll.name not in [c.name for c in scene_coll.children]:
                scene_coll.children.link(coll)
        except Exception:
            pass
        return {"collection": coll.name}
    if name == "assign_collection":
        obj = _find_object(args.get("object"))
        cname = str(args.get("collection") or "مجموعة")
        coll = bpy.data.collections.get(cname) or \
            bpy.data.collections.new(cname)
        try:
            scene_coll = bpy.context.scene.collection
            if coll.name not in [c.name for c in scene_coll.children]:
                scene_coll.children.link(coll)
        except Exception:
            pass
        if obj.name not in [o.name for o in coll.objects]:
            coll.objects.link(obj)
        return {"object": obj.name, "collection": coll.name,
                "objects_in_collection": len(coll.objects)}
    if name == "add_physics":
        obj = _find_object(args.get("name"))
        kind = str(args.get("kind") or "rigid_active")
        try:
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
        except Exception:
            pass
        if kind.startswith("rigid"):
            ok = _call_op("rigidbody.object_add")
            try:
                if obj.rigid_body is not None:
                    obj.rigid_body.type = ("ACTIVE" if kind == "rigid_active"
                                           else "PASSIVE")
                    obj.rigid_body.mass = 1.0
            except Exception:
                pass
            return {"object": obj.name, "physics": kind, "ok": bool(ok)}
        mod_type = "CLOTH" if kind == "cloth" else "COLLISION"
        try:
            mod = obj.modifiers.new("ForgePhysics", mod_type)
            return {"object": obj.name, "physics": kind,
                    "modifier": mod.name}
        except Exception as exc:
            raise RuntimeError("physics failed: %s" % exc)
    if name == "add_particles":
        obj = _find_object(args.get("name"))
        count = max(10, min(5000, int(args.get("count") or 600)))
        kind = str(args.get("kind") or "rain")
        try:
            mod = obj.modifiers.new("ForgeParticles", "PARTICLE_SYSTEM")
            ps = mod.particle_system
            settings = ps.settings
            settings.count = count
            settings.frame_start = 1
            settings.frame_end = 97
            settings.lifetime = 60
            settings.physics_type = "NEWTON"
            settings.normal_factor = {"rain": -2.0, "snow": -0.6,
                                      "sparks": 2.5,
                                      "dust": 0.3}.get(kind, -1.0)
            settings.particle_size = 0.05
            return {"object": obj.name, "particles": kind,
                    "count": count, "system": ps.name}
        except Exception as exc:
            raise RuntimeError("particles failed: %s" % exc)
    if name == "keyframe_object":
        obj = _find_object(args.get("name"))
        frames = [int(f) for f in (args.get("frames") or [1, 49, 97])]
        locations = args.get("locations") or []
        rotations = args.get("rotations") or []
        scales = args.get("scales") or []
        base_loc = tuple(obj.location)
        base_rot = tuple(obj.rotation_euler)
        base_scale = tuple(obj.scale)
        for i, frame in enumerate(frames):
            if i < len(locations) and locations[i]:
                obj.location = tuple(locations[i])
            if i < len(rotations) and rotations[i]:
                obj.rotation_euler = tuple(rotations[i])
            if i < len(scales) and scales[i]:
                obj.scale = tuple(scales[i])
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
            obj.keyframe_insert(data_path="scale", frame=frame)
        obj.location, obj.rotation_euler, obj.scale = \
            base_loc, base_rot, base_scale
        bpy.context.scene.frame_start = min(frames)
        bpy.context.scene.frame_end = max(frames)
        return {"object": obj.name, "keyframes": frames}
    if name == "camera_path":
        kind = str(args.get("kind") or "orbit")
        radius = float(args.get("radius") or 11.0)
        height = float(args.get("height") or 5.5)
        frames = max(24, min(480, int(args.get("frames") or 97)))
        cam = _camera((radius, 0, height), (0, 0, 1.6), lens=36)
        cam.name = "ForgeMovingCamera"
        steps = 16
        for step in range(steps + 1):
            frame = 1 + int(step * (frames - 1) / steps)
            f = step / steps
            if kind == "dolly":
                pos = (radius * (1 - 0.55 * f), -radius * 0.9, height)
            elif kind == "crane":
                pos = (radius * 0.8, -radius * 0.9,
                       1.6 + (height + 3.0) * f)
            else:
                angle = -math.pi / 2 + f * 2 * math.pi
                pos = (radius * math.cos(angle), radius * math.sin(angle),
                       height)
            cam.location = pos
            cam.rotation_euler = _aim(pos, (0, 0, 1.6))
            cam.keyframe_insert(data_path="location", frame=frame)
            cam.keyframe_insert(data_path="rotation_euler", frame=frame)
        bpy.context.scene.frame_start = 1
        bpy.context.scene.frame_end = frames
        bpy.context.scene.camera = cam
        _frame_camera_view()
        return {"camera": cam.name, "kind": kind, "frames": frames,
                "radius": radius, "height": height}
    if name == "apply_texture":
        if args.get("object"):
            obj = _find_object(args.get("object"))
            try:
                bpy.context.view_layer.objects.active = obj
                obj.select_set(True)
            except Exception:
                pass
        if not _call_op("forge3d.texture_apply",
                        kind=str(args.get("key") or "").upper()):
            raise RuntimeError("texture failed: %s" % args.get("key"))
        return {"texture": str(args.get("key") or "").upper()}
    if name == "sketchfab_search":
        if not _call_op("forge3d.sketchfab_search",
                        query=str(args.get("query") or "سيارة"),
                        license_filter=str(args.get("license") or "ALL"),
                        downloadable_only=bool(
                            args.get("downloadable_only", True))):
            raise RuntimeError("sketchfab search failed")
        return {"query": args.get("query"),
                "hint": "results shown in library dialog"}
    if name == "frame_view":
        _frame_camera_view()
        cam = bpy.context.scene.camera
        return {"framed": True,
                "camera": cam.name if cam is not None else None,
                "objects": len(bpy.data.objects)}
    if name == "set_world_color":
        color = tuple(args.get("color") or (0.35, 0.48, 0.72))[:3]
        strength = float(args.get("strength") or 0.85)
        _world(color, strength)
        return {"world_color": list(color), "strength": strength}
    if name == "add_light":
        kind = str(args.get("kind") or "AREA").upper()
        if kind not in ("SUN", "AREA", "POINT", "SPOT"):
            kind = "AREA"
        loc = tuple(args.get("location") or (4.0, -4.0, 6.0))[:3]
        energy = float(args.get("energy") or (3.8 if kind == "SUN" else 650))
        color = tuple(args.get("color") or (1.0, 0.95, 0.88))[:3]
        obj = _light("ForgeAgentLight", kind, loc, (0, 0, 1.2), energy,
                     color=color)
        return {"light": obj.name, "kind": kind, "energy": energy,
                "location": list(loc)}
    if name == "add_camera":
        loc = tuple(args.get("location") or (8.0, -9.0, 5.5))[:3]
        target = tuple(args.get("target") or (0, 0, 1.4))[:3]
        lens = float(args.get("lens") or 38)
        cam = _camera(loc, target, lens=lens)
        cam.name = "ForgeAgentCamera"
        bpy.context.scene.camera = cam
        return {"camera": cam.name, "location": list(loc),
                "target": list(target), "lens": lens}
    if name == "list_materials":
        mats = [{"name": m.name, "users": int(getattr(m, "users", 0) or 0)}
                for m in bpy.data.materials]
        return {"count": len(mats), "materials": mats}
    if name == "clear_scene":
        keep = bool(args.get("keep_camera_light", True))
        removed = 0
        for obj in list(bpy.data.objects):
            if keep and obj.type in ("CAMERA", "LIGHT"):
                continue
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
            except Exception:
                pass
        return {"removed": removed, "objects": len(bpy.data.objects),
                "keep_camera_light": keep}

    if name == "rename_object":
        obj = _find_object(args.get("name"))
        old = obj.name
        obj.name = str(args.get("new_name") or old)
        return {"renamed_from": old, "name": obj.name}
    if name == "set_visibility":
        obj = _find_object(args.get("name"))
        visible = bool(args.get("visible", True))
        try:
            obj.hide_viewport = not visible
        except Exception:
            pass
        try:
            obj.hide_render = not visible
        except Exception:
            pass
        return {"name": obj.name, "visible": visible}
    if name == "set_frame":
        frame = max(1, int(args.get("frame") or 1))
        scene = bpy.context.scene
        scene.frame_start = min(scene.frame_start, frame)
        scene.frame_end = max(scene.frame_end, frame)
        try:
            scene.frame_set(frame)
        except Exception:
            scene.frame_current = frame
        return {"frame": scene.frame_current}
    if name == "get_object":
        obj = _find_object(args.get("name"))
        return {"name": obj.name, "type": obj.type,
                "location": list(obj.location),
                "rotation": list(obj.rotation_euler),
                "scale": list(obj.scale),
                "dimensions": list(getattr(obj, "dimensions", (0, 0, 0))),
                "materials": [m.name for m in
                              getattr(obj.data, "materials", []) if m],
                "modifiers": [m.name for m in
                              getattr(obj, "modifiers", [])]}
    if name == "add_modifier":
        obj = _find_object(args.get("name"))
        mod_type = str(args.get("modifier") or "BEVEL").upper()
        mod = obj.modifiers.new("ForgeAgent" + mod_type.title(), mod_type)
        return {"name": obj.name, "modifier": mod.name, "type": mod_type}
    if name == "frame_selected":
        try:
            screen = bpy.context.screen
            if screen is not None:
                for area in screen.areas:
                    if area.type == "VIEW_3D":
                        region = next((r for r in area.regions
                                       if r.type == "WINDOW"), None)
                        if region is not None:
                            with bpy.context.temp_override(area=area,
                                                           region=region):
                                bpy.ops.view3d.view_selected()
                        break
        except Exception:
            pass
        return {"framed_selected": True,
                "selected": [o.name for o in bpy.context.selected_objects]}

    if name == "set_active_object":
        obj = _find_object(args.get("name"))
        for other in bpy.data.objects:
            try:
                other.select_set(other is obj)
            except Exception:
                pass
        bpy.context.view_layer.objects.active = obj
        return {"active": obj.name, "selected": [obj.name]}
    if name == "delete_selected":
        chosen = list(bpy.context.selected_objects)
        removed = 0
        for obj in chosen:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
            except Exception:
                pass
        return {"removed": removed, "objects": len(bpy.data.objects)}
    if name == "set_render_settings":
        scene = bpy.context.scene
        if args.get("resolution_x"):
            scene.render.resolution_x = max(64, int(args["resolution_x"]))
        if args.get("resolution_y"):
            scene.render.resolution_y = max(64, int(args["resolution_y"]))
        samples = args.get("samples")
        eevee = getattr(scene, "eevee", None)
        if samples and eevee is not None:
            try:
                eevee.taa_render_samples = max(1, int(samples))
            except Exception:
                pass
        return {"resolution_x": scene.render.resolution_x,
                "resolution_y": scene.render.resolution_y,
                "samples": int(samples) if samples else None}
    if name == "list_lights_cameras":
        return {"lights": [o.name for o in bpy.data.objects
                           if o.type == "LIGHT"],
                "cameras": [o.name for o in bpy.data.objects
                            if o.type == "CAMERA"],
                "active_camera": (bpy.context.scene.camera.name
                                  if bpy.context.scene.camera else None)}
    if name == "clear_materials":
        if args.get("name"):
            targets = [_find_object(args.get("name"))]
        else:
            targets = list(bpy.data.objects)
        cleared = 0
        for obj in targets:
            mats = getattr(getattr(obj, "data", None), "materials", None)
            if mats is not None and len(mats):
                try:
                    mats.clear()
                    cleared += 1
                except Exception:
                    pass
        return {"cleared_objects": cleared}
    if name == "center_objects":
        chosen = list(bpy.context.selected_objects) or list(bpy.data.objects)
        moved = 0
        for obj in chosen:
            try:
                loc = list(obj.location)
                loc[0] = 0.0
                loc[1] = 0.0
                obj.location = tuple(loc)
                moved += 1
            except Exception:
                pass
        return {"centered": moved}
    if name == "list_textures":
        keys = []
        try:
            props = bpy.ops.forge3d.library_texture.get_rna_type(
            ).properties["kind"]
            keys = [i.identifier for i in props.enum_items]
        except Exception:
            keys = []
        return {"count": len(keys), "textures": keys}
    if name == "apply_template":
        kind = str(args.get("kind") or "")
        if not _call_op("forge3d.template", kind=kind):
            raise RuntimeError("template failed: %s" % kind)
        return {"kind": kind, "objects": len(bpy.data.objects)}
    if name == "set_timeline":
        scene = bpy.context.scene
        if args.get("frame_start") is not None:
            scene.frame_start = int(args["frame_start"])
        if args.get("frame_end") is not None:
            scene.frame_end = int(args["frame_end"])
        if args.get("fps"):
            scene.render.fps = max(1, int(args["fps"]))
        return {"frame_start": scene.frame_start,
                "frame_end": scene.frame_end, "fps": scene.render.fps}
    if name == "duplicate_selected":
        chosen = list(bpy.context.selected_objects)
        made = []
        for obj in chosen:
            try:
                copy = obj.copy()
                if getattr(obj, "data", None) is not None:
                    try:
                        copy.data = obj.data.copy()
                    except Exception:
                        pass
                copy.location = (obj.location[0] + 1.5, obj.location[1],
                                 obj.location[2])
                bpy.context.scene.collection.objects.link(copy)
                made.append(copy.name)
            except Exception:
                pass
        return {"duplicated": made, "count": len(made)}
    if name == "ground_objects":
        chosen = list(bpy.context.selected_objects) or list(bpy.data.objects)
        moved = 0
        for obj in chosen:
            try:
                dims = getattr(obj, "dimensions", (0, 0, 0))
                loc = list(obj.location)
                loc[2] = abs(float(dims[2])) / 2.0
                obj.location = tuple(loc)
                moved += 1
            except Exception:
                pass
        return {"grounded": moved}
    if name == "object_bounds":
        obj = _find_object(args.get("name"))
        dims = getattr(obj, "dimensions", (0, 0, 0))
        return {"name": obj.name,
                "dimensions": [round(float(v), 4) for v in dims],
                "location": [round(float(v), 4) for v in obj.location],
                "type": obj.type}
    if name == "join_selected":
        chosen = [o for o in bpy.context.selected_objects
                  if o.type == "MESH"]
        if len(chosen) < 2:
            return {"joined": 0, "objects": len(bpy.data.objects)}
        bpy.context.view_layer.objects.active = chosen[0]
        ok = _call_op("object.join")
        return {"joined": len(chosen) if ok else 0,
                "objects": len(bpy.data.objects),
                "active": chosen[0].name}
    if name == "set_origin_center":
        obj = _find_object(args.get("name"))
        for other in bpy.data.objects:
            try:
                other.select_set(other is obj)
            except Exception:
                pass
        bpy.context.view_layer.objects.active = obj
        ok = _call_op("object.origin_set", type="ORIGIN_GEOMETRY",
                      center="BOUNDS")
        return {"name": obj.name, "origin_centered": bool(ok)}
    if name == "scale_all":
        factor = float(args.get("factor") or 1.0)
        if factor <= 0:
            raise ValueError("factor must be positive")
        scaled = 0
        for obj in bpy.data.objects:
            try:
                obj.scale = tuple(float(v) * factor for v in obj.scale)
                obj.location = tuple(float(v) * factor
                                     for v in obj.location)
                scaled += 1
            except Exception:
                pass
        return {"scaled": scaled, "factor": factor}
    if name == "rotate_all":
        degrees = float(args.get("degrees") or 0.0)
        rotated = 0
        for obj in bpy.data.objects:
            try:
                rot = list(obj.rotation_euler)
                rot[2] += math.radians(degrees)
                obj.rotation_euler = tuple(rot)
                rotated += 1
            except Exception:
                pass
        return {"rotated": rotated, "degrees": degrees}
    if name == "delete_by_type":
        wanted = str(args.get("type") or "").upper()
        removed = 0
        for obj in list(bpy.data.objects):
            if obj.type == wanted:
                try:
                    bpy.data.objects.remove(obj, do_unlink=True)
                    removed += 1
                except Exception:
                    pass
        return {"removed": removed, "type": wanted,
                "objects": len(bpy.data.objects)}
    if name == "rename_prefix":
        prefix = str(args.get("prefix") or "")
        chosen = list(bpy.context.selected_objects) or list(bpy.data.objects)
        renamed = []
        for obj in chosen:
            try:
                if not obj.name.startswith(prefix):
                    obj.name = prefix + obj.name
                renamed.append(obj.name)
            except Exception:
                pass
        return {"renamed": renamed[:50], "count": len(renamed)}
    if name == "execute_python":
        return _execute_python(args.get("code", ""))
    raise ValueError("unknown tool: %s" % name)


def handle_jsonrpc(payload):
    """Pure JSON-RPC dispatch (auth checked by the HTTP layer)."""
    method = payload.get("method", "")
    req_id = payload.get("id")
    params = payload.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "Forge 3D MCP", "version": "28"}}}
    if method in ("notifications/initialized", "ping"):
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": [
            {"name": n, "description": d, "inputSchema": s}
            for n, d, s in TOOLS]}}
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            result = _run_on_main(lambda: _tool_call(name, args))
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text",
                             "text": "ERROR: %s" % exc}],
                "isError": True}}
        if isinstance(result, dict) and "_image_base64" in result:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [
                    {"type": "image", "data": result["_image_base64"],
                     "mimeType": "image/png"},
                    {"type": "text", "text": json.dumps(
                        {"path": result.get("path", ""),
                         "stats": result.get("stats", {})},
                        ensure_ascii=False)}],
                "isError": False}}
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "content": [{"type": "text",
                         "text": json.dumps(result, ensure_ascii=False)}],
            "isError": False}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {
        "code": -32601, "message": "method not found: %s" % method}}


# ------------------------------------------------------------ HTTP server
class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, status, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        token = _state["token"]
        if not token:
            return False
        header = self.headers.get("Authorization", "")
        presented = header[7:] if header.startswith("Bearer ") else ""
        if not presented:
            presented = self.headers.get("X-Forge-Token", "")
        return hmac.compare_digest(presented, token)

    def do_GET(self):
        if self.path in ("/", "/health"):
            self._send(200, json.dumps(
                {"app": "Forge 3D MCP", "version": "28",
                 "auth": "Bearer token required for /mcp"}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path not in ("/mcp", "/"):
            self._send(404, json.dumps({"error": "not found"}))
            return
        if not self._authorized():
            self._send(401, json.dumps(
                {"error": "unauthorized: valid Bearer token required"}))
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(length, 8 * 1024 * 1024))
            payload = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            self._send(400, json.dumps({"error": "bad json: %s" % exc}))
            return
        _state["requests"] += 1
        self._send(200, json.dumps(handle_jsonrpc(payload),
                                   ensure_ascii=False))


# ------------------------------------------------------------ tunnels
class Tunnel:
    """Public tunnel: tunnelmole (HTTPS) -> bore -> localtunnel.
    Same protocols as SketchForge's ForgeTunnel, in pure Python."""

    def __init__(self, local_port):
        self.local_port = local_port
        self.stopping = False
        self.sockets = []
        self.ws_lock = threading.Lock()
        self.ws_sock = None

    def start(self):
        thread = threading.Thread(target=self._run, daemon=True,
                                  name="forge3d-tunnel")
        thread.start()

    def stop(self):
        self.stopping = True
        for sock in list(self.sockets):
            try:
                sock.close()
            except Exception:
                pass
        self.sockets = []

    def _run(self):
        # Bounded retry: free tunnels flap (504/drops); retry the
        # provider cycle with backoff instead of dying on first drop.
        errors = []
        for cycle in range(10):
            if self.stopping:
                return
            for name, fn in (("tunnelmole", self._tunnelmole),
                             ("bore.pub", self._bore),
                             ("localtunnel", self._localtunnel)):
                if self.stopping:
                    return
                try:
                    fn()
                    if self.stopping:
                        return
                    raise RuntimeError("tunnel closed")
                except Exception as exc:
                    errors.append("%s: %s" % (name, exc))
                    print("Forge MCP tunnel %s failed (cycle %d): %s"
                          % (name, cycle, exc), flush=True)
                    if not self.stopping:
                        _state["public_url"] = ""
                        _state["provider"] = ""
                        _state["status"] = "connecting"
            if self.stopping:
                return
            time.sleep(min(20.0, 2.0 * (cycle + 1)))
        if not self.stopping:
            _state["status"] = "error"
            _state["error"] = " | ".join(errors)[:400]

    def _connected(self, provider, url):
        _state["provider"] = provider
        _state["public_url"] = url
        _state["status"] = "connected"
        print("Forge MCP public URL ready via", provider, flush=True)

    # -- tunnelmole websocket
    def _tunnelmole(self):
        sock = None
        last_exc = None
        for use_tls in (True, False):
            try:
                raw = socket.socket()
                raw.settimeout(20)
                try:
                    raw.setsockopt(socket.SOL_SOCKET,
                                   socket.SO_KEEPALIVE, 1)
                except Exception:
                    pass
                if use_tls:
                    ctx = ssl.create_default_context()
                    sock = ctx.wrap_socket(
                        raw, server_hostname="service.tunnelmole.com")
                else:
                    sock = raw
                sock.connect(("service.tunnelmole.com", 8083))
                sock.settimeout(25)
                break
            except Exception as exc:
                last_exc = exc
                sock = None
        if sock is None:
            raise RuntimeError("tunnelmole connect failed: %s" % last_exc)
        self.sockets.append(sock)
        self.ws_sock = sock
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        handshake = (
            "GET / HTTP/1.1\r\nHost: service.tunnelmole.com:8083\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
            % key)
        sock.sendall(handshake.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("websocket handshake closed")
            buf += chunk
            if len(buf) > 16384:
                raise RuntimeError("websocket headers too large")
        if b" 101" not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError("websocket upgrade refused")
        client_id = "".join(secrets.choice(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
            "0123456789_-") for _ in range(21))
        self._ws_send(json.dumps({
            "type": "initialise", "clientId": client_id,
            "connectionInfo": {"isCli": False, "isNpm": False,
                               "nodeVersion": "android",
                               "tunnelmoleVersion": "forge3d"}}).encode())
        fragment = b""
        while not self.stopping:
            try:
                frame = self._ws_read(sock)
            except (socket.timeout, TimeoutError):
                # v27 keepalive: ping instead of dying silently
                # when the free tunnel goes idle.
                self._ws_send(b"forge3d", opcode=0x9)
                continue
            if frame is None:
                raise RuntimeError("tunnelmole connection closed")
            fin, opcode, payload = frame
            if opcode == 0x9:
                self._ws_send(payload, opcode=0xA)
                continue
            if opcode == 0x8:
                raise RuntimeError("tunnelmole closed the tunnel")
            if opcode == 0x0:
                fragment += payload
                if fin:
                    self._tm_message(fragment)
                    fragment = b""
                continue
            if opcode in (0x1, 0x2):
                if fin:
                    self._tm_message(payload)
                else:
                    fragment = payload

    def _tm_message(self, payload):
        try:
            msg = json.loads(payload.decode("utf-8"))
        except Exception:
            return
        if msg.get("type") == "hostnameAssigned":
            host = msg.get("hostname", "")
            if host:
                self._connected("tunnelmole", "https://" + host)
        elif msg.get("type") == "forwardedRequest":
            threading.Thread(target=self._tm_forward, args=(msg,),
                             daemon=True).start()

    def _tm_forward(self, msg):
        status, headers, body = 502, {}, b""
        try:
            conn = http.client.HTTPConnection("127.0.0.1",
                                              self.local_port, timeout=180)
            fwd = {}
            for k, v in (msg.get("headers") or {}).items():
                if k.lower() not in ("host", "content-length",
                                     "connection"):
                    fwd[k] = v
            raw = base64.b64decode(msg.get("body") or "")
            conn.request(msg.get("method", "GET"), msg.get("url", "/"),
                         body=raw if raw else None, headers=fwd)
            resp = conn.getresponse()
            status = resp.status
            body = resp.read()
            for k, v in resp.getheaders():
                if k.lower() not in ("content-length",
                                     "transfer-encoding", "connection"):
                    headers[k] = v
            conn.close()
        except Exception as exc:
            body = ("Forge 3D MCP unreachable: %s" % exc).encode()
            headers = {"content-type": "text/plain; charset=utf-8"}
        try:
            self._ws_send(json.dumps({
                "type": "forwardedResponse",
                "requestId": msg.get("requestId", ""),
                "url": msg.get("url", "/"), "statusCode": status,
                "headers": headers,
                "body": base64.b64encode(body).decode()}).encode())
        except Exception:
            pass

    def _ws_send(self, payload, opcode=0x1):
        with self.ws_lock:
            sock = self.ws_sock
            if sock is None:
                raise RuntimeError("tunnel not connected")
            mask = secrets.token_bytes(4)
            header = bytearray([0x80 | opcode])
            length = len(payload)
            if length < 126:
                header.append(0x80 | length)
            elif length <= 0xFFFF:
                header.append(0x80 | 126)
                header += struct.pack(">H", length)
            else:
                header.append(0x80 | 127)
                header += struct.pack(">Q", length)
            header += mask
            masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            sock.sendall(bytes(header) + masked)

    def _ws_read(self, sock):
        def read_exact(n):
            data = b""
            while len(data) < n:
                chunk = sock.recv(n - len(data))
                if not chunk:
                    raise RuntimeError("websocket stream ended")
                data += chunk
            return data
        try:
            b0, b1 = read_exact(2)
        except RuntimeError:
            return None
        fin = bool(b0 & 0x80)
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F
        if length == 126:
            length = struct.unpack(">H", read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", read_exact(8))[0]
        if length > 16 * 1024 * 1024:
            raise RuntimeError("websocket frame too large")
        mask = read_exact(4) if masked else None
        payload = read_exact(length) if length else b""
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, opcode, payload

    # -- bore.pub
    def _bore(self):
        ctrl = socket.create_connection(("bore.pub", 7835), timeout=20)
        self.sockets.append(ctrl)
        ctrl.sendall(b'{"Hello":0}\x00')
        hello = self._bore_frame(ctrl)
        if "Challenge" in hello:
            raise RuntimeError("bore server requires a secret")
        port = int(hello.get("Hello") or 0)
        if port <= 0:
            raise RuntimeError("bore assigned no port")
        self._connected("bore.pub", "http://bore.pub:%d" % port)
        while not self.stopping:
            msg = self._bore_frame(ctrl)
            uuid = msg.get("Connection", "")
            if uuid:
                threading.Thread(target=self._bore_accept, args=(uuid,),
                                 daemon=True).start()

    def _bore_frame(self, sock):
        buf = b""
        while True:
            chunk = sock.recv(1)
            if not chunk:
                raise RuntimeError("bore control closed")
            if chunk == b"\x00":
                break
            buf += chunk
            if len(buf) > 512:
                raise RuntimeError("bore frame too large")
        return json.loads(buf.decode())

    def _bore_accept(self, uuid):
        remote = local = None
        try:
            remote = socket.create_connection(("bore.pub", 7835),
                                              timeout=20)
            self.sockets.append(remote)
            remote.sendall(('{"Accept":"%s"}\x00' % uuid).encode())
            local = socket.create_connection(("127.0.0.1", self.local_port),
                                             timeout=20)
            self.sockets.append(local)
            self._proxy(remote, local)
        except Exception:
            pass
        finally:
            for s in (remote, local):
                try:
                    if s:
                        s.close()
                except Exception:
                    pass

    # -- localtunnel
    def _localtunnel(self):
        req = urllib.request.Request(
            "https://localtunnel.me/?new",
            headers={"User-Agent": "Forge3D-Studio"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            info = json.loads(resp.read().decode())
        port = int(info.get("port") or 0)
        url = info.get("url", "")
        if port <= 0 or not url:
            raise RuntimeError("localtunnel returned no url/port")
        self._connected("localtunnel", url)
        threads = []
        for _ in range(max(2, min(10, int(info.get("max_conn_count", 10))))):
            th = threading.Thread(target=self._lt_slot, args=(port,),
                                  daemon=True)
            th.start()
            threads.append(th)
        for th in threads:
            th.join()
        if not self.stopping:
            raise RuntimeError("localtunnel connection closed")

    def _lt_slot(self, port):
        while not self.stopping:
            remote = local = None
            try:
                remote = socket.create_connection(
                    ("localtunnel.me", port), timeout=20)
                self.sockets.append(remote)
                local = socket.create_connection(
                    ("127.0.0.1", self.local_port), timeout=20)
                self.sockets.append(local)
                self._proxy(remote, local)
            except Exception:
                pass
            finally:
                for s in (remote, local):
                    try:
                        if s:
                            s.close()
                    except Exception:
                        pass
            if not self.stopping:
                time.sleep(1.0)

    def _proxy(self, a, b):
        def pump(src, dst):
            try:
                while True:
                    data = src.recv(16384)
                    if not data:
                        break
                    dst.sendall(data)
            except Exception:
                pass
            try:
                dst.shutdown(socket.SHUT_WR)
            except Exception:
                pass
        threading.Thread(target=pump, args=(a, b), daemon=True).start()
        pump(b, a)


# ------------------------------------------------------------ lifecycle
def connection_code():
    if not _state["public_url"]:
        return ""
    return ("Forge 3D MCP\nURL: %s/mcp\n"
            "Authorization: Bearer %s\n"
            "JSON-RPC: initialize / tools/list / tools/call"
            % (_state["public_url"], _state["token"]))


def start_mcp():
    global _server, _tunnel
    if _state["running"]:
        return True
    _state["token"] = secrets.token_urlsafe(32)
    _state["public_url"] = ""
    _state["provider"] = ""
    _state["error"] = ""
    _state["status"] = "connecting"
    _state["requests"] = 0
    _state["started_at"] = time.time()
    try:
        _server = ThreadingHTTPServer(("127.0.0.1", LOCAL_PORT), _Handler)
    except Exception as exc:
        _state["status"] = "error"
        _state["error"] = "local server: %s" % exc
        _state["token"] = ""
        return False
    _state["running"] = True
    threading.Thread(target=_server.serve_forever, daemon=True,
                     name="forge3d-mcp-http").start()
    _arm_timer()
    _tunnel = Tunnel(LOCAL_PORT)
    _tunnel.start()
    if os.environ.get("FORGE3D_MCP_TEST") == "1":
        # CI harness only: publish url+token to a file adb can pull.
        # Never set in the shipped app flow.
        def _publish():
            last_url = ""
            for _ in range(900):
                if not _state["running"]:
                    return
                if _state["public_url"] and _state["public_url"] != last_url:
                    last_url = _state["public_url"]
                    payload = json.dumps(
                        {"url": _state["public_url"],
                         "token": _state["token"],
                         "provider": _state["provider"]})
                    for folder in ("/sdcard/Download", _export_dir()):
                        try:
                            with open(os.path.join(
                                    folder, "forge3d-mcp.json"),
                                    "w") as fh:
                                fh.write(payload)
                        except Exception:
                            pass
                time.sleep(1.0)
        threading.Thread(target=_publish, daemon=True).start()
    print("Forge MCP: local server on 127.0.0.1:%d, tunnel connecting"
          % LOCAL_PORT, flush=True)
    return True


def stop_mcp():
    """Instant stop: tunnel closed, token revoked, server shut down."""
    global _server, _tunnel
    _state["running"] = False
    _state["token"] = ""
    _state["public_url"] = ""
    _state["provider"] = ""
    _state["status"] = "off"
    if _tunnel is not None:
        _tunnel.stop()
        _tunnel = None
    if _server is not None:
        try:
            _server.shutdown()
            _server.server_close()
        except Exception:
            pass
        _server = None
    print("Forge MCP: stopped, token revoked", flush=True)
    return True


# ------------------------------------------------------------ UI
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


class FORGE3D_OT_mcp_start(Operator):
    bl_idname = "forge3d.mcp_start"
    bl_label = A("تفعيل تحكم الوكيل")
    bl_description = A("شغّل خادم MCP ونفقًا عامًا مؤقتًا بتوكن قوي بنقرة واحدة")
    bl_options = {"REGISTER"}

    def execute(self, context):
        if start_mcp():
            self.report({"INFO"}, A("جارٍ إنشاء الرابط العام — انتظر ثواني"))
            return {"FINISHED"}
        self.report({"WARNING"}, A("تعذّر تشغيل MCP") + ": "
                    + _state["error"])
        return {"CANCELLED"}


class FORGE3D_OT_mcp_stop(Operator):
    bl_idname = "forge3d.mcp_stop"
    bl_label = A("إيقاف التحكم فورًا")
    bl_description = A("أوقف النفق والخادم وأبطل الرابط والتوكن فورًا")
    bl_options = {"REGISTER"}

    def execute(self, context):
        stop_mcp()
        self.report({"INFO"}, A("أُوقف MCP وأُبطل الرابط والتوكن"))
        return {"FINISHED"}


class FORGE3D_OT_mcp_copy(Operator):
    bl_idname = "forge3d.mcp_copy"
    bl_label = A("نسخ كود الاتصال")
    bl_description = A("انسخ رابط MCP العام والتوكن وكود الاتصال")
    bl_options = {"REGISTER"}

    def execute(self, context):
        code = connection_code()
        if not code:
            self.report({"WARNING"}, A("الرابط العام لم يجهز بعد"))
            return {"CANCELLED"}
        try:
            context.window_manager.clipboard = code
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, A("نُسخ كود الاتصال — ابعته لوكيلك فقط"))
        return {"FINISHED"}


class FORGE3D_OT_mcp_home(Operator):
    """صفحة MCP العام: تفعيل بنقرة ورابط وتوكن وإيقاف فوري"""
    bl_idname = "forge3d.mcp_home"
    bl_label = A("تحكم الوكيل العام")
    bl_description = A("فعّل رابط MCP عامًا مؤقتًا بتوكن قوي ليتحكم وكيلك بالبرنامج كاملًا")
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return _invoke_popup(context, self, 720)

    def draw(self, context):
        layout = self.layout
        layout.label(text=A("تحكم الوكيل في Forge 3D"),
                     icon="WORLD")
        layout.label(text=A("تحذير: من معه الكود يتحكم بالبرنامج كاملًا"))
        layout.label(text=A("لا تنشر الكود، وشاركه مع وكيلك فقط"))
        layout.label(text=A("وأوقف الاتصال فور الانتهاء"))
        layout.separator()
        if not _state["running"]:
            row = layout.row(align=True)
            row.scale_y = 2.4
            row.operator("forge3d.mcp_start",
                         text=A("تفعيل الاتصال للوكيل بنقرة واحدة"),
                         icon="PLAY")
            layout.label(text=A("سيُنشأ رابط عام مؤقت وتوكن قوي تلقائيًا"))
            layout.label(text=A("بلا حساب وبلا أوامر وبلا تعديل IP"))
        else:
            if _state["public_url"]:
                layout.label(text=A("الرابط العام جاهز") + " ("
                             + _state["provider"] + ")", icon="CHECKMARK")
                layout.label(text=_state["public_url"] + "/mcp")
                layout.label(text=A("التوكن") + ": " + _state["token"][:18]
                             + "…")
                layout.label(text=A("طلبات منفذة") + ": %d"
                             % _state["requests"])
                row = layout.row(align=True)
                row.scale_y = 2.2
                row.operator("forge3d.mcp_copy",
                             text=A("نسخ كود الاتصال"), icon="COPYDOWN")
            elif _state["status"] == "error":
                layout.label(text=A("فشل النفق العام") + ": "
                             + _state["error"][:90], icon="ERROR")
                row = layout.row(align=True)
                row.scale_y = 2.0
                row.operator("forge3d.mcp_stop",
                             text=A("إيقاف وإعادة المحاولة"), icon="LOOP_BACK")
            else:
                layout.label(text=A("جارٍ إنشاء الرابط العام… انتظر ثواني"),
                             icon="TIME")
                layout.label(text=A("أعد فتح هذه الصفحة لعرض الرابط والتوكن"))
            row = layout.row(align=True)
            row.scale_y = 2.2
            row.operator("forge3d.mcp_stop",
                         text=A("إيقاف فوري وإبطال الرابط والتوكن"),
                         icon="CANCEL")
        layout.separator()
        layout.label(text=A("الأدوات: مشاهد ومدينة كاملة وأجسام وخامات"))
        layout.label(text=A("إضاءة وكاميرات وحركات ونحت وتصدير ورندر"))
        layout.label(text=A("إحصاءات ومجموعات وفيزياء وجسيمات وكاميرا متحركة"))
        layout.label(text=A("ولقطة شاشة وبايثون بتوكن فقط"))
        _draw_close_row(layout)

    def execute(self, context):
        return {"FINISHED"}


class FORGE3D_PT_mcp(Panel):
    bl_idname = "FORGE3D_PT_mcp"
    bl_label = A("8 تحكم الوكيل")
    bl_options = {"DEFAULT_CLOSED"}
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"
    bl_order = 8

    def draw(self, context):
        layout = self.layout
        layout.scale_y = 2.2
        if _state["running"] and _state["public_url"]:
            layout.label(text=A("التحكم يعمل — الرابط العام جاهز"),
                         icon="CHECKMARK")
            layout.operator("forge3d.mcp_copy",
                            text=A("نسخ كود الاتصال"), icon="COPYDOWN")
            layout.operator("forge3d.mcp_stop",
                            text=A("إيقاف فوري"), icon="CANCEL")
        elif _state["running"]:
            layout.label(text=A("جارٍ إنشاء الرابط العام…"), icon="TIME")
            layout.operator("forge3d.mcp_home",
                            text=A("صفحة التحكم"), icon="WORLD")
        else:
            layout.operator("forge3d.mcp_start",
                            text=A("تفعيل تحكم الوكيل بنقرة"), icon="PLAY")
            layout.operator("forge3d.mcp_home",
                            text=A("صفحة التحكم والتحذير الأمني"), icon="WORLD")


_CLASSES = (FORGE3D_OT_mcp_start, FORGE3D_OT_mcp_stop, FORGE3D_OT_mcp_copy,
            FORGE3D_OT_mcp_home, FORGE3D_PT_mcp)


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            try:
                bpy.utils.unregister_class(cls)
                bpy.utils.register_class(cls)
            except Exception:
                print("Forge MCP: cannot register %s: %s"
                      % (cls.__name__, exc))
    print("Forge 3D MCP v28: public tunnel server ready (off until tap)")


def unregister():
    stop_mcp()
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
