# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview renders for the exports (camera view, film look, false colour)."""
import bpy
import os
import tempfile
from ..scene.renderstate import png_output


def render_png(scene, long_side):
    from ..scene import farenv, perf
    farenv.ensure(scene)
    with perf.final_render(scene), perf.timed(scene, "拍摄单预览图"):
        return _render_png_now(scene, long_side)


def _render_png_now(scene, long_side):
    path = os.path.join(tempfile.gettempdir(), "lfsim_preview_%d.png" % os.getpid())
    gg = getattr(scene, "lfsim_gg", None)
    gg_on = gg is not None and gg.enabled
    if gg_on:
        gg.enabled = False   # the sheet shows the film, not the ground glass
    try:
        with png_output(scene, _percent(scene, long_side)) as r:
            r.filepath = path
            bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        if gg_on:
            gg.enabled = True
    return path if os.path.exists(path) else None


def _percent(scene, long_side):
    r = scene.render
    return max(1, min(100, round(100 * long_side / max(r.resolution_x, r.resolution_y))))


def render_previews(scene, long_side, modes=("FILM", "FALSE", "GG")):
    from ..scene import farenv, perf
    farenv.ensure(scene)
    with perf.final_render(scene), perf.timed(scene, "方案预览图"):
        return _render_previews(scene, long_side, modes)


def _render_previews(scene, long_side, modes):
    gg = scene.lfsim_gg
    old = (scene.lfsim_preview, gg.aperture, gg.loupe)
    out = {}
    try:
        with png_output(scene, _percent(scene, long_side)) as r:
            gg.loupe = False
            gg.aperture = 'OPEN'
            for m in modes:
                scene.lfsim_preview = m
                path = os.path.join(tempfile.gettempdir(), "lfsim_plan_%s_%d.png" % (m, os.getpid()))
                r.filepath = path
                bpy.ops.render.render(write_still=True, scene=scene.name)
                if os.path.exists(path):
                    out[m] = path
    finally:
        scene.lfsim_preview, gg.aperture, gg.loupe = old
    return out
