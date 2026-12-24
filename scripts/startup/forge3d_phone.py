# SPDX-License-Identifier: GPL-3.0-or-later
"""Forge 3D phone defaults.

Startup script for the Forge 3D Android build of Blender. Applies calm dark
theme with one champagne-gold accent, 1.35 interface scale for touch, and a
light performance profile. Only ordinary Blender preferences; no Blender
functionality is replaced. Applied once per launch via a load handler so a
fresh install starts phone-friendly; users can change everything later.
"""

import bpy
from bpy.app.handlers import persistent

_applied = False


def _apply():
    global _applied
    if _applied:
        return
    _applied = True
    try:
        prefs = bpy.context.preferences
        view = prefs.view
        view.ui_scale = 1.35
        view.ui_line_width = 'THICK'
        view.show_splash = True
        view.show_tooltips = True

        theme = prefs.themes[0]
        ui = theme.user_interface
        gold = (0.79, 0.66, 0.42, 1.0)
        ui.wcol_regular.inner = (0.11, 0.11, 0.13, 1.0)
        ui.wcol_regular.text = (0.95, 0.95, 0.96, 1.0)
        ui.wcol_tool.inner = (0.16, 0.16, 0.18, 1.0)
        ui.wcol_tool.text = (0.95, 0.95, 0.96, 1.0)
        ui.wcol_radio.inner_sel = gold
        ui.wcol_radio.text_sel = (0.06, 0.06, 0.07, 1.0)
        ui.wcol_numslider.inner = (0.11, 0.11, 0.13, 1.0)
        ui.wcol_box.inner = (0.09, 0.09, 0.11, 0.9)
        ui.wcol_menu_back.inner = (0.08, 0.08, 0.10, 0.98)
        ui.wcol_menu_item.inner_sel = gold
        ui.wcol_menu_item.text_sel = (0.06, 0.06, 0.07, 1.0)

        system = prefs.system
        system.memory_cache_limit = 512
        system.gl_texture_limit = 'CLAMP_1024'
        system.anisotropic_filter = 'FILTER_4'
        system.use_gpu_subdivision = False

        edit = prefs.edit
        edit.use_global_undo = True
        edit.undo_steps = 32
        edit.use_auto_save_temporary_files = True
        edit.auto_save_time = 3
    except Exception as exc:  # never block startup over cosmetics
        print("Forge 3D defaults skipped:", exc)


@persistent
def _on_load(_filepath):
    _apply()


def register():
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    _apply()


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
