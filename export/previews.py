# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview renders for the exports (camera view, film look, false colour)."""
import bpy
import os
import tempfile
from ..scene.renderstate import save_image_format, set_image_format, restore_image_format


def render_png(scene, long_side):
    from ..scene import farenv, perf
    farenv.ensure(scene)
    with perf.final_render(scene), perf.timed(scene, "拍摄单预览图"):
        return _render_png_now(scene, long_side)


def _render_png_now(scene, long_side):
    path = os.path.join(tempfile.gettempdir(), "lfsim_preview_%d.png" % os.getpid())
    r = scene.render
    old = (r.resolution_percentage, r.filepath, save_image_format(r.image_settings))
    gg = getattr(scene, "lfsim_gg", None)
    gg_on = gg is not None and gg.enabled
    if gg_on:
        gg.enabled = False   # the sheet shows the film, not the ground glass
    try:
        r.resolution_percentage = max(1, min(100, round(100 * long_side / max(r.resolution_x, r.resolution_y))))
        set_image_format(r.image_settings, 'PNG', '8')
        r.filepath = path
        bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        r.resolution_percentage, r.filepath = old[0], old[1]
        restore_image_format(r.image_settings, old[2])
        if gg_on:
            gg.enabled = True
    return path if os.path.exists(path) else None


def render_previews(scene, long_side, modes=("FILM", "FALSE", "GG")):
    from ..scene import farenv, perf
    farenv.ensure(scene)
    with perf.final_render(scene), perf.timed(scene, "方案预览图"):
        return _render_previews(scene, long_side, modes)


def _render_previews(scene, long_side, modes):
    r = scene.render
    old = (r.resolution_percentage, r.filepath, save_image_format(r.image_settings), None,
           scene.lfsim_preview, scene.lfsim_gg.aperture, scene.lfsim_gg.loupe)
    out = {}
    try:
        r.resolution_percentage = max(1, min(100, round(100 * long_side / max(r.resolution_x, r.resolution_y))))
        set_image_format(r.image_settings, 'PNG', '8')
        scene.lfsim_gg.loupe = False
        scene.lfsim_gg.aperture = 'OPEN'
        for m in modes:
            scene.lfsim_preview = m
            path = os.path.join(tempfile.gettempdir(), "lfsim_plan_%s_%d.png" % (m, os.getpid()))
            r.filepath = path
            bpy.ops.render.render(write_still=True, scene=scene.name)
            if os.path.exists(path):
                out[m] = path
    finally:
        r.resolution_percentage, r.filepath = old[0], old[1]
        restore_image_format(r.image_settings, old[2])
        scene.lfsim_preview = old[4]
        scene.lfsim_gg.aperture = old[5]
        scene.lfsim_gg.loupe = old[6]
    return out
