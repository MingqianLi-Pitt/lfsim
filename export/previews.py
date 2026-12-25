# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview renders for the exports (camera view, film look, false colour)."""
import bpy
import os
import tempfile


def render_png(scene, long_side):
    from ..scene import farenv, perf
    farenv.ensure(scene)
    with perf.final_render(scene), perf.timed(scene, "拍摄单预览图"):
        return _render_png_now(scene, long_side)


def _render_png_now(scene, long_side):
    path = os.path.join(tempfile.gettempdir(), "lfsim_preview_%d.png" % os.getpid())
    r = scene.render
    old = (r.resolution_percentage, r.filepath, r.image_settings.file_format, r.image_settings.color_depth)
    gg = getattr(scene, "lfsim_gg", None)
    gg_on = gg is not None and gg.enabled
    if gg_on:
        gg.enabled = False   # the sheet shows the film, not the ground glass
    try:
        r.resolution_percentage = max(1, min(100, round(100 * long_side / max(r.resolution_x, r.resolution_y))))
        r.image_settings.file_format = 'PNG'
        r.image_settings.color_depth = '8'
        r.filepath = path
        bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        r.resolution_percentage, r.filepath = old[0], old[1]
        r.image_settings.file_format = old[2]
        try:
            r.image_settings.color_depth = old[3]
        except Exception:
            pass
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
    old = (r.resolution_percentage, r.filepath, r.image_settings.file_format, r.image_settings.color_depth,
           scene.lfsim_preview, scene.lfsim_gg.aperture, scene.lfsim_gg.loupe)
    out = {}
    try:
        r.resolution_percentage = max(1, min(100, round(100 * long_side / max(r.resolution_x, r.resolution_y))))
        r.image_settings.file_format = 'PNG'
        r.image_settings.color_depth = '8'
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
        r.resolution_percentage, r.filepath, r.image_settings.file_format = old[0], old[1], old[2]
        try:
            r.image_settings.color_depth = old[3]
        except Exception:
            pass
        scene.lfsim_preview = old[4]
        scene.lfsim_gg.aperture = old[5]
        scene.lfsim_gg.loupe = old[6]
    return out
