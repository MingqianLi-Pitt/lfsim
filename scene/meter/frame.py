# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-frame exposure analysis, spot readings and zone placement."""

import math
import bpy
from ..colls import face_point as _face_point
from ..colls import ROLE
import numpy as np
from ...core import units
from ...core.expocalc import LATITUDE, ZONE_COLOURS
from ..renderstate import _RenderState
from .bake import _render, _tmp
from .fresh import _KEY_CACHE, state_key


# ---------------------------------------------------------------------------
# Frame analysis (zone map)
# ---------------------------------------------------------------------------


def analyze_frame(scene, long_side=240, samples=48):
    from .. import exposure, farenv, perf
    cached = _ANALYSIS.get(scene.name)
    _KEY_CACHE.clear()
    if cached is not None and cached[0] == state_key(scene) and cached[1] == long_side:
        return cached[2], cached[3]
    farenv.ensure(scene)
    with perf.timed(scene, "曝光分析"), _RenderState(scene, hide_splats=False):
        rx, ry = scene.render.resolution_x, scene.render.resolution_y
        k = long_side / max(rx, ry)
        scene.render.resolution_x = max(8, round(rx * k))
        scene.render.resolution_y = max(8, round(ry * k))
        scene.cycles.samples = samples
        a = _render(scene, _tmp("frame"))
    rgb = a[:, :, :3]
    # Film balance and filters change colour, not the luminance zones much;
    # zones use the exposure multiplier only.
    m = 2.0 ** exposure.exposure_stops(scene)
    y = np.tensordot(rgb, np.array(units.LUMA, dtype=np.float32), axes=([2], [0])) * m
    stops = np.log2(np.maximum(y, 1e-8) / units.MID_GREY)
    film = units.FILMS[scene.lfsim_exp.film]
    lo, hi = LATITUDE[film[3]]
    stats = {
        "median": float(np.median(stops)),
        "p05": float(np.percentile(stops, 5)),
        "p95": float(np.percentile(stops, 95)),
        "over": float((stops > hi).mean() * 100.0),
        "under": float((stops < lo).mean() * 100.0),
        "lo": lo, "hi": hi,
    }
    # false colour image
    h, w = stops.shape
    col = np.zeros((h, w, 4), dtype=np.float32)
    col[:, :, 3] = 1.0
    prev = -1e9
    for ub, c, _lab in ZONE_COLOURS:
        mask = (stops > prev) & (stops <= ub)
        col[mask, 0:3] = c
        prev = ub
    name = "LFSim 曝光分区"
    img = bpy.data.images.get(name)
    if img is not None and tuple(img.size) != (w, h):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color' if 'Non-Color' in [
        i.name for i in img.colorspace_settings.bl_rna.properties['name'].enum_items] else img.colorspace_settings.name
    img.pixels.foreach_set(col.ravel())
    img.update()
    scene["lfsim_zone_stats"] = stats
    _KEY_CACHE.clear()
    scene["lfsim_zone_key"] = state_key(scene)
    _ANALYSIS[scene.name] = (scene["lfsim_zone_key"], long_side, stats, stops)
    return stats, stops


_ANALYSIS = {}


def face_spot(scene, stops, person):
    """Median stops over the face of a person (about the size of the face)."""
    from .. import camera as lfcam
    from mathutils import Vector
    cam = scene.camera
    h, w = stops.shape
    p = _face_point(person)
    u, v, front = lfcam.project_point(scene, cam, p)
    if not front or not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    right = cam.matrix_world.to_3x3() @ Vector((1, 0, 0))
    u2, v2, _f = lfcam.project_point(scene, cam, p + right * 0.07)
    r = max(abs(u2 - u) * w, 1.0)
    x0, x1 = int(max(0, u * w - r)), int(min(w, u * w + r + 1))
    y0, y1 = int(max(0, v * h - r)), int(min(h, v * h + r + 1))
    if x1 <= x0 or y1 <= y0:
        return None
    return float(np.median(stops[y0:y1, x0:x1]))


def spot_reading(scene, stops, ob):
    """Median stops of the middle of an object's projected bounding box."""
    from .. import camera as lfcam
    cam = scene.camera
    h, w = stops.shape
    if ob.type == 'MESH' and len(ob.data.vertices):
        mw = ob.matrix_world
        verts = ob.data.vertices
        step = max(1, len(verts) // 400)
        pts = [mw @ verts[i].co for i in range(0, len(verts), step)]
    else:
        pts = [ob.matrix_world.translation]
    uv = []
    for p in pts:
        u, v, front = lfcam.project_point(scene, cam, p)
        if front:
            uv.append((u, v))
    if not uv:
        return None
    us = sorted(u for u, _ in uv)
    vs = sorted(v for _, v in uv)
    u0, u1 = us[0], us[-1]
    v0, v1 = vs[0], vs[-1]
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    hu, hv = max((u1 - u0) * 0.25, 1.0 / w), max((v1 - v0) * 0.25, 1.0 / h)
    x0, x1 = int((cu - hu) * w), int(math.ceil((cu + hu) * w))
    y0, y1 = int((cv - hv) * h), int(math.ceil((cv + hv) * h))
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    y0, y1 = max(0, y0), min(h, max(y1, y0 + 1))
    if x0 >= w or y0 >= h or x1 <= 0 or y1 <= 0:
        return None
    return float(np.median(stops[y0:y1, x0:x1]))


# ---------------------------------------------------------------------------
# Zone placement and face lighting ratio
# ---------------------------------------------------------------------------

ZONE_ITEMS = [("%d" % z, "%s 区 (%+d 档)" % (r, z - 5), d) for z, r, d in (
    (2, "II", "有纹理的最深黑"), (3, "III", "暗部细节"), (4, "IV", "深色衣物、阴影里的脸"),
    (5, "V", "中灰"), (6, "VI", "亚洲/白人肤色的亮面"), (7, "VII", "浅色皮肤高光、浅色衣物"),
    (8, "VIII", "白色有纹理 (白衬衫、雪)"), (9, "IX", "接近纯白"))]


def frame_readings(scene, stops, extra=()):
    """Faces of every person, every meter point and any extra objects, in stops from mid grey."""
    out = {}
    for ob in scene.objects:
        if ob.get(ROLE) == "PERSON" and ob.visible_get():
            r = face_spot(scene, stops, ob)
            if r is not None:
                out[ob.name + " · 脸"] = r
    for ob in extra:
        if ob.get(ROLE) in {"PERSON", "STAND", "STAND_BASE", "METER"}:
            continue
        if ob.type in {'MESH', 'EMPTY'}:
            r = spot_reading(scene, stops, ob)
            if r is not None:
                out[ob.name] = r
    return out
