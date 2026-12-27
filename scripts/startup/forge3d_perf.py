"""Forge 3D v31 performance system: culling, LOD, adaptive quality, FPS.

Phone-first defaults for Adreno-class GPUs:
- frustum + distance culling (hide far/out-of-view objects, bounds LOD mid)
- flat solid viewport shading, no cavity/shadows/xray, simplify on,
  texture clamp, Eevee viewport samples minimal
- adaptive tiers driven by measured FPS
- FPS overlay + deterministic benchmark (debug.forge3d.bench=1)
"""
import math
import os
import subprocess
import time

import bpy
from mathutils import Quaternion, Vector

_STATE = {
    "enabled": True,
    "culling": True,
    "fps": 0.0,
    "frames": [],
    "last_frame": 0.0,
    "culled": 0,
    "bounds": 0,
    "tier": 1,  # 0 ultra-smooth, 1 smooth, 2 balanced
    "orig": {},
    "bench": None,
    "handle": None,
}
_TIERS = (
    {"cull_dist": 70.0, "bounds_dist": 32.0, "clip_end": 160.0,
     "tex": "CLAMP_256"},
    {"cull_dist": 110.0, "bounds_dist": 55.0, "clip_end": 260.0,
     "tex": "CLAMP_512"},
    {"cull_dist": 180.0, "bounds_dist": 90.0, "clip_end": 420.0,
     "tex": "CLAMP_1024"},
)


def _prop(name):
    try:
        out = subprocess.run(["getprop", name], capture_output=True,
                             text=True, timeout=3)
        return out.stdout.strip()
    except Exception:
        return os.environ.get(name.upper().replace(".", "_"), "")


def _set(obj, attr, value):
    try:
        if obj is not None and hasattr(obj, attr):
            setattr(obj, attr, value)
    except Exception:
        pass


def _spaces():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                yield area, area.spaces.active


def apply_smooth():
    tier = _TIERS[_STATE["tier"]]
    scene = bpy.context.scene
    if scene:
        _set(scene.render, "use_simplify", True)
        _set(scene.render, "simplify_subdivision", 0)
        _set(scene.render, "simplify_texture_limit", tier["tex"])
        _set(scene.render, "resolution_percentage", 50)
        eevee = getattr(scene, "eevee", None)
        for attr, val in (("taa_samples", 1), ("taa_render_samples", 8),
                          ("use_shadows", False),
                          ("use_shadow_jitter_viewport", False),
                          ("use_volumetric_shadows", False),
                          ("volumetric_tile_size", "16"),
                          ("use_bloom", False), ("use_ssr", False),
                          ("use_ssr_refraction", False),
                          ("use_motion_blur", False)):
            _set(eevee, attr, val)
    prefs = bpy.context.preferences
    system = getattr(prefs, "system", None)
    _set(system, "gl_texture_limit", tier["tex"])
    _set(system, "anisotropic_filter", "OFF")
    _set(system, "use_gpu_subdivision", False)
    for _area, space in _spaces():
        shading = space.shading
        _set(shading, "type", "SOLID")
        _set(shading, "light", "FLAT")
        _set(shading, "color_type", "MATERIAL")
        _set(shading, "show_cavity", False)
        _set(shading, "show_shadows", False)
        _set(shading, "show_xray", False)
        _set(shading, "xray_alpha", 1.0)
        _set(shading, "show_object_outline", False)
        _set(shading, "show_backface_culling", True)
        overlay = space.overlay
        _set(overlay, "show_floor", False)
        _set(overlay, "show_axis_x", False)
        _set(overlay, "show_axis_y", False)
        _set(overlay, "show_axis_z", False)
        _set(overlay, "show_text", False)
        _set(overlay, "show_stats", False)
        _set(space, "show_region_tool_header", False)
        if space.region_3d:
            _set(space.region_3d, "clip_end", tier["clip_end"])
    print("FORGE3D_PERF smooth tier", _STATE["tier"], flush=True)


def _frustum_planes(space):
    m = space.region_3d.perspective_matrix
    rows = [Vector(m[i][j] for i in range(4)) for j in range(4)]
    planes = []
    for a, b, sign in ((3, 0, 1), (3, 0, -1), (3, 1, 1), (3, 1, -1),
                       (3, 2, 1), (3, 2, -1)):
        p = rows[a] + sign * rows[b]
        n = Vector(p[:3])
        if n.length:
            planes.append((n.normalized(), p[3] / n.length))
    return planes


def cull_pass():
    if not (_STATE["enabled"] and _STATE["culling"]):
        return 1.0
    scene = bpy.context.scene
    spaces = list(_spaces())
    if not scene or not spaces:
        return 0.3
    _area, space = spaces[0]
    r3d = space.region_3d
    if not r3d:
        return 1.0
    tier = _TIERS[_STATE["tier"]]
    view_pos = r3d.view_matrix.inverted().translation
    planes = _frustum_planes(space)
    culled = bounds = 0
    active = bpy.context.view_layer.objects.active
    for obj in scene.objects:
        if obj.type in ("CAMERA",) or obj == active or obj.select_get():
            continue
        if obj.name not in _STATE["orig"]:
            _STATE["orig"][obj.name] = (obj.hide_viewport, obj.display_type)
        center = obj.matrix_world.translation
        radius = max(obj.dimensions) * 0.75 + 0.5
        dist = (center - view_pos).length
        outside = any(n.dot(center) + d < -radius for n, d in planes)
        if outside or dist > tier["cull_dist"]:
            if not obj.hide_viewport:
                obj.hide_viewport = True
            culled += 1
        elif dist > tier["bounds_dist"]:
            if obj.hide_viewport:
                obj.hide_viewport = False
            if obj.display_type != "BOUNDS":
                obj.display_type = "BOUNDS"
            bounds += 1
        else:
            if obj.hide_viewport:
                obj.hide_viewport = False
            orig = _STATE["orig"][obj.name][1]
            if obj.display_type != orig:
                obj.display_type = orig
    _STATE["culled"], _STATE["bounds"] = culled, bounds
    return 1.0


def restore_all():
    scene = bpy.context.scene
    if scene:
        for obj in scene.objects:
            orig = _STATE["orig"].get(obj.name)
            if orig:
                obj.hide_viewport, obj.display_type = orig
    _STATE["culled"] = _STATE["bounds"] = 0


def _draw_fps():
    now = time.perf_counter()
    if _STATE["last_frame"]:
        dt = now - _STATE["last_frame"]
        if 0 < dt < 1:
            _STATE["frames"].append(dt)
            if len(_STATE["frames"]) > 240:
                _STATE["frames"] = _STATE["frames"][-240:]
            avg = sum(_STATE["frames"][-60:]) / len(_STATE["frames"][-60:])
            _STATE["fps"] = 1.0 / avg if avg else 0.0
    _STATE["last_frame"] = now
    bench = _STATE["bench"]
    if bench and bench.get("measuring"):
        bench["stamps"].append(now)
    try:
        import blf
        blf.size(0, 28)
        blf.color(0, 0.79, 0.66, 0.42, 1.0)
        blf.position(0, 24, 24, 0)
        blf.draw(0, "FPS %.0f | culled %d | LOD %d" %
                 (_STATE["fps"], _STATE["culled"], _STATE["bounds"]))
    except Exception:
        pass


def _adaptive():
    if not _STATE["enabled"]:
        return 2.0
    fps = _STATE["fps"]
    if fps and fps < 42 and _STATE["tier"] > 0:
        _STATE["tier"] -= 1
        apply_smooth()
        print("FORGE3D_PERF adaptive down tier", _STATE["tier"],
              "fps", round(fps, 1), flush=True)
    elif fps > 59 and _STATE["tier"] < 1:
        _STATE["tier"] += 1
        apply_smooth()
        print("FORGE3D_PERF adaptive up tier", _STATE["tier"],
              "fps", round(fps, 1), flush=True)
    return 2.0


# ------------------------------------------------------------ benchmark
def build_bench_scene():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new("BenchCube")
    verts = [(x, y, z) for z in (-0.5, 0.5) for y in (-0.5, 0.5)
             for x in (-0.5, 0.5)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6),
             (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mats = []
    for i, col in enumerate(((0.8, 0.3, 0.2, 1), (0.2, 0.5, 0.8, 1),
                             (0.3, 0.8, 0.4, 1), (0.85, 0.7, 0.3, 1))):
        mat = bpy.data.materials.new("BenchMat%d" % i)
        mat.diffuse_color = col
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = col
            bsdf.inputs["Roughness"].default_value = 0.6
        mats.append(mat)
    n = 16
    for ix in range(n):
        for iy in range(n):
            obj = bpy.data.objects.new("Bench_%02d_%02d" % (ix, iy), mesh)
            h = 1.0 + ((ix * 7 + iy * 13) % 9)
            obj.location = ((ix - n / 2) * 3.0, (iy - n / 2) * 3.0, h / 2)
            obj.scale = (1.2, 1.2, h)
            scene.collection.objects.link(obj)
            obj.data.materials.clear()
            obj.active_material = mats[(ix + iy) % 4]
    sun_data = bpy.data.lights.new("BenchSun", "SUN")
    sun = bpy.data.objects.new("BenchSun", sun_data)
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(sun)
    for area, space in _spaces():
        space.show_region_ui = False
        space.show_region_toolbar = False
        space.show_region_tool_header = False
        r3d = space.region_3d
        r3d.view_location = (0, 0, 4)
        r3d.view_distance = 55
        r3d.view_rotation = Quaternion((0.82, 0.42, 0.1, 0.37)).normalized()
    print("FORGE3D_BENCH scene objects", len(scene.objects), flush=True)


def _bench_tick():
    bench = _STATE["bench"]
    if not bench:
        return None
    now = time.perf_counter()
    angle = (now - bench["t0"]) * 0.35
    for area, space in _spaces():
        r3d = space.region_3d
        q = Quaternion((0, 0, 1), angle) @ bench["base_q"]
        r3d.view_rotation = q
        area.tag_redraw()
    if now >= bench["measure_start"] and not bench["measuring"]:
        bench["measuring"] = True
        bench["stamps"] = []
        print("FORGE3D_BENCH measuring", flush=True)
    if now >= bench["end"]:
        stamps = bench["stamps"]
        dts = [b - a for a, b in zip(stamps, stamps[1:]) if 0 < b - a < 2]
        if dts:
            avg = sum(dts) / len(dts)
            srt = sorted(dts)
            p95 = srt[int(len(srt) * 0.95)]
            print("FORGE3D_FPS avg=%.1f p95_ms=%.1f frames=%d "
                  "culled=%d lod=%d tier=%d perf=%s" %
                  (1.0 / avg, p95 * 1000, len(dts), _STATE["culled"],
                   _STATE["bounds"], _STATE["tier"],
                   "on" if _STATE["enabled"] else "off"), flush=True)
        _STATE["bench"] = None
        return None
    return 0.001


def start_bench():
    build_bench_scene()
    spaces = list(_spaces())
    base_q = spaces[0][1].region_3d.view_rotation.copy() if spaces else Quaternion()
    now = time.perf_counter()
    _STATE["bench"] = {"t0": now, "base_q": base_q, "mark": 0, "seen": 0,
                       "dts": [], "stamps": [], "measuring": False,
                       "measure_start": now + 15, "end": now + 30}
    bpy.app.timers.register(_bench_tick, first_interval=0.1)
    print("FORGE3D_BENCH started perf=",
          "on" if _STATE["enabled"] else "off", flush=True)


# ------------------------------------------------------------------ UI
class FORGE3D_OT_perf_smooth(bpy.types.Operator):
    bl_idname = "forge3d.perf_smooth"
    bl_label = "وضع السلاسة الفائقة"

    def execute(self, context):
        _STATE["enabled"] = True
        _STATE["tier"] = 0
        apply_smooth()
        return {"FINISHED"}


class FORGE3D_OT_perf_culling(bpy.types.Operator):
    bl_idname = "forge3d.perf_culling"
    bl_label = "تشغيل/إيقاف الحجب"

    def execute(self, context):
        _STATE["culling"] = not _STATE["culling"]
        if not _STATE["culling"]:
            restore_all()
        return {"FINISHED"}


class FORGE3D_PT_perf(bpy.types.Panel):
    bl_label = "الأداء والسلاسة"
    bl_idname = "FORGE3D_PT_perf"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forge 3D"

    def draw(self, context):
        col = self.layout.column(align=True)
        col.label(text="FPS %.0f" % _STATE["fps"])
        col.label(text="محجوب %d | مبسّط %d" %
                  (_STATE["culled"], _STATE["bounds"]))
        col.operator("forge3d.perf_smooth")
        col.operator("forge3d.perf_culling")


_CLASSES = (FORGE3D_OT_perf_smooth, FORGE3D_OT_perf_culling, FORGE3D_PT_perf)


def _delayed_start():
    perf = _prop("debug.forge3d.perf")
    bench = _prop("debug.forge3d.bench")
    if perf == "off":
        _STATE["enabled"] = False
        _STATE["culling"] = False
        for _area, space in _spaces():
            _set(space.shading, "type", "MATERIAL")
        print("FORGE3D_PERF off (baseline)", flush=True)
    else:
        apply_smooth()
    if bench == "1":
        for _ in range(3):
            try:
                bpy.ops.wm.popup_close()
            except Exception:
                pass
        start_bench()
    return None


def register():
    if _prop("debug.forge3d.bench") == "1":
        os.environ["FORGE3D_NO_HOME"] = "1"
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception:
            pass
    _STATE["handle"] = bpy.types.SpaceView3D.draw_handler_add(
        _draw_fps, (), "WINDOW", "POST_PIXEL")
    bpy.app.timers.register(cull_pass, first_interval=2.0, persistent=True)
    bpy.app.timers.register(_adaptive, first_interval=6.0, persistent=True)
    bpy.app.timers.register(_delayed_start, first_interval=3.0)


def unregister():
    if _STATE["handle"]:
        bpy.types.SpaceView3D.draw_handler_remove(_STATE["handle"], "WINDOW")
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
