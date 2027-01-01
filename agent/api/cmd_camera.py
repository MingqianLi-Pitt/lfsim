# SPDX-License-Identifier: GPL-3.0-or-later
"""The camera, exposure and metering."""

import math
import bpy
from ...core import optics, units
from .cmd_base import Error, _obj, _people, _scene, _select
from .cmd_people import move
from .cmd_state import status


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------

def set_camera(position=None, aim_at=None, focus_on=None, format=None, orientation=None, lens=None,
               focal_length=None, max_aperture=None, image_circle=None, max_bellows=None, rear_cell_only=None,
               movements=None, focus_distance=None, plane_of_focus_on_ground=False, three_point_focus=None):
    """Place and set up the view camera. aim_at / focus_on: a name (a person means her face).
    movements: {"front_rise": mm, "front_shift": mm, "front_tilt": deg, "front_swing": deg, "rear_...": ...}.
    three_point_focus: three names to share the plane of sharp focus."""
    from ...scene import camera as lfcam
    scene = _scene()
    cam = scene.camera
    if cam is None or not lfcam.is_lfsim(cam.data):
        bpy.ops.lfsim.new_camera('EXEC_DEFAULT')
        cam = scene.camera
    s = cam.data.lfsim
    if format:
        s.film_format = format
    if orientation:
        s.orientation = orientation.upper()
    if lens:
        if lens not in optics.LENSES:
            raise Error("没有这个镜头预设；用 list_presets('lenses') 看，或者直接给 focal_length。")
        s.lens = lens
    if rear_cell_only is not None:
        s.lens_rear_only = bool(rear_cell_only)
    for k, v in (("focal_length", focal_length), ("max_aperture", max_aperture),
                 ("image_circle", image_circle), ("max_bellows", max_bellows)):
        if v is not None:
            setattr(s, k, float(v))
    if position:
        move(cam.name, dict({"height": 1.4}, **position) if "height" not in position and "z" not in position else position)
    if aim_at:
        _select(_obj(aim_at))
        with bpy.context.temp_override(camera=cam.data):
            bpy.ops.lfsim.aim_level('EXEC_DEFAULT')
    if movements:
        for k, v in movements.items():
            if not hasattr(s, k):
                raise Error("没有这个移轴：%s" % k)
            setattr(s, k, float(v))
    if focus_on:
        _select(_obj(focus_on))
        with bpy.context.temp_override(camera=cam.data):
            bpy.ops.lfsim.focus_selected('EXEC_DEFAULT')
    if focus_distance is not None:
        s.focus_distance = float(focus_distance)
    if plane_of_focus_on_ground:
        with bpy.context.temp_override(camera=cam.data):
            r = bpy.ops.lfsim.tilt_onto_ground('EXEC_DEFAULT')
        if r != {'FINISHED'}:
            raise Error("没法让焦平面贴地 (相机离地面太近？)")
    if three_point_focus:
        objs = [_obj(n) for n in three_point_focus]
        if len(objs) != 3:
            raise Error("三点对焦要正好三个名字")
        vl = bpy.context.view_layer
        for o in vl.objects:
            o.select_set(False)
        for o in objs:
            o.select_set(True)
        vl.objects.active = objs[0]
        with bpy.context.temp_override(camera=cam.data):
            bpy.ops.lfsim.focus_three_points('EXEC_DEFAULT')
    bpy.context.view_layer.update()
    return status()["camera"]


# ---------------------------------------------------------------------------
# exposure, metering, pictures
# ---------------------------------------------------------------------------

def set_exposure(film=None, iso=None, f_number=None, shutter_s=None, filters=None, compensation=None):
    scene = _scene()
    es = scene.lfsim_exp
    if film:
        if film not in units.FILMS:
            raise Error("没有这种胶片；用 list_presets('films') 看。")
        es.film = film
    if iso:
        es.iso_follows_film = False
        es.iso = int(iso)
    if f_number is not None and scene.camera is not None:
        scene.camera.data.lfsim.f_number = float(f_number)
    if shutter_s is not None:
        t = float(shutter_s)
        if not t > 0:
            raise Error("shutter_s 要大于 0 (秒)")
        marked = [v for v in units.SHUTTERS if abs(v - t) / t < 0.02]
        if marked:      # a marked speed such as 1/60: use the menu, so it counts as 1/64 like a meter
            es.use_custom_shutter = False
            es.shutter = "%g" % marked[0]
        else:
            es.use_custom_shutter = True
            es.custom_shutter = t
    if filters is not None:
        f = list(filters) + ["NONE", "NONE"]
        es.filter1, es.filter2 = f[0], f[1]
    if compensation is not None:
        es.exposure_comp = float(compensation)
    return status()["exposure"]


def meter(set_exposure_to_suggestion=False, keep="aperture"):
    """Incident readings at every meter point (a person's point is in front of her face).
    With set_exposure_to_suggestion, the shutter (keep="aperture") or the aperture (keep="shutter") is set so the first point is right."""
    from ...scene import meter as M
    scene = _scene()
    pts = M.meter_points(scene)
    if not pts:
        p = _people()
        if not p:
            raise Error("没有测光点，也没有人。先 add_person。")
        _select(p[0])
        bpy.ops.lfsim.add_meter('EXEC_DEFAULT')
        pts = M.meter_points(scene)
    M.measure_all(scene, pts, 128)
    notes = []
    if set_exposure_to_suggestion and pts:
        ob = pts[0]
        es = scene.lfsim_exp
        if keep == "shutter" and scene.camera is not None:
            scene.camera.data.lfsim.f_number = units.snap_aperture(float(ob["lfsim_rec_n"]))
        else:
            t, note = _shutter_for_reading(scene, ob)
            if note:
                notes.append(note)
            if t is not None:
                best = min(units.SHUTTERS, key=lambda v: abs(math.log2(units.true_shutter(v) / t)))
                if abs(math.log2(units.true_shutter(best) / t)) < 0.17:
                    es.use_custom_shutter = False
                    es.shutter = "%g" % best
                else:   # beyond the marked speeds (very long exposures)
                    es.use_custom_shutter = True
                    es.custom_shutter = t
        M.measure_all(scene, pts, 128)
    res = {"meters": status()["meters"], "exposure": status()["exposure"]}
    if notes:
        res["notes"] = notes
    return res


def _shutter_for_reading(scene, ob):
    """Shutter time that makes the reading at ob right at the current aperture. Only the ambient
    part follows the shutter (with reciprocity); a flash part stays. Returns (seconds, note or None)."""
    from ...scene import exposure
    n_cur, _bf = exposure.aperture(scene)
    amb, flash = float(ob.get("lfsim_amb_lux", 0.0)), float(ob.get("lfsim_flash_lxs", 0.0))
    t, edge = exposure.search_shutter(scene, lambda: exposure.recommended_aperture(scene, amb, flash) >= n_cur,
                                      lo=1e-4)
    if edge == "short":
        return None, ("闪光本身已经过曝，光靠快门调不回来：收光圈或降低闪光功率" if flash > 0 else
                      "光太强，最快的快门也过曝：收光圈或加 ND")
    if edge == "long":
        return None, "光太暗，快门开到一小时也不够：开大光圈、提高感光度或加灯"
    return t, None
