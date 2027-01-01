# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the scene: status, presets, checks; saving the file."""

import bpy
from ...core import optics, units, sun
from .cmd_base import API_VERSION, Error, _desc, _people, _scene, _shutter


# ---------------------------------------------------------------------------
# looking at the scene
# ---------------------------------------------------------------------------

def status():
    """Everything an AI needs to know before acting: place, time, camera, people, lights, exposure, warnings."""
    from ...scene import gear, meter, camera as lfcam
    from ...ui.overview import next_step
    from ...scene.checks import collect_warnings
    scene = _scene()
    sk = scene.lfsim_sky
    out = {"api_version": API_VERSION, "scene": scene.name, "file": bpy.data.filepath or None,
           "locations": [s.name for s in bpy.data.scenes if s.camera is not None]}
    out["place"] = {"latitude": round(sk.latitude, 6), "longitude": round(sk.longitude, 6), "time_zone": sk.tz_name,
                    "site_imported": bool(scene.lfsim_site.cache), "site_radius_m": scene.lfsim_site.radius}
    alt = az = None
    try:
        from ...scene import sky
        alt, az, _m = sky.state(scene)
    except Exception:
        _m = {}
    out["time"] = {"date": "%04d-%02d-%02d" % (sk.year, sk.month, sk.day), "hour": round(sk.hour, 2),
                   "clock": sun.hm(sk.hour), "weather": sk.condition,
                   "sun_altitude": None if alt is None else round(alt, 1),
                   "sun_bearing": None if az is None else round(az, 0), "air": sk.air,
                   "diffuse_lux": round(_m.get("diffuse_lux", 0.0)) if _m else None,
                   "sun_lux": round(_m.get("beam_lux", 0.0)) if _m else None}
    if _m and _m.get("forecast"):
        out["time"]["forecast"] = _m["forecast"]      # includes agree (GOOD/SOME/POOR), spread, change, linke
    if _m and _m.get("forecast_missing"):
        out["time"]["forecast_missing"] = "no forecast for this hour: treated as OVERCAST"
    cam = scene.camera
    if cam is not None and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        out["camera"] = dict(_desc(cam), format=s.film_format, orientation=s.orientation, lens=optics.lens_label(s),
                             focal_length=s.focal_length, max_aperture=s.max_aperture, focus_distance=round(s.focus_distance, 2),
                             movements={k: round(getattr(s, k), 2) for k in ("front_rise", "front_shift", "front_tilt", "front_swing",
                                                                         "rear_rise", "rear_shift", "rear_tilt", "rear_swing")})
    out["people"] = [_desc(o) for o in _people()]
    out["lights"] = []
    for o in gear.lfsim_lights(scene):
        ls = o.data.lfsim
        out["lights"].append(dict(_desc(o), preset=ls.head, label=gear.light_name(o.data), type=ls.kind.lower(),
                                  modifier=ls.modifier, power_stops=round(ls.power_stops, 2), cct=round(ls.cct),
                                  output=gear.light_summary(o.data, scene)))
    out["reflectors"] = [_desc(o) for o in gear.reflectors(scene)]
    from ...scene import haze
    from ...scene import splatsite
    out["splat_locations"] = [{"name": o.name, "frames": len(o.get("lfsim_splat_files") or []),
                               "note": "backdrop only, not metered"} for o in splatsite.splats(scene)]
    out["hazers"] = [dict(_desc(o), visibility_m=round(o.lfsim_haze_vis, 1), size=list(o.lfsim_haze_size))
                     for o in haze.hazers(scene)]
    es = scene.lfsim_exp
    from ...scene import exposure
    n, _bf = exposure.aperture(scene)
    marked_n = exposure.scene_marked_aperture(scene)[0]
    marked_t = es.custom_shutter if es.use_custom_shutter else float(es.shutter)
    # marked values, as on the lens and as set_exposure takes them; the *_effective ones go into the maths
    out["exposure"] = {"film": es.film, "iso": es.iso, "f_number": round(marked_n, 2), "shutter_s": round(marked_t, 6),
                       "f_number_effective": round(n, 2), "shutter_s_effective": round(_shutter(es), 6),
                       "filters": [f for f in (es.filter1, es.filter2) if f != "NONE"]}
    out["meters"] = []
    for ob in meter.meter_points(scene):
        m = {"name": ob.name}
        if "lfsim_amb_lux" in ob:
            m.update(lux=round(ob["lfsim_amb_lux"], 1), ev100=round(units.ev100_from_lux(ob["lfsim_amb_lux"], es.meter_c), 2),
                     suggested_f=units.snap_aperture(float(ob["lfsim_rec_n"])), off_by_stops=round(ob.get("lfsim_dev_stops", 0.0), 2),
                     fresh=bool(meter.is_fresh(scene, ob.get("lfsim_key"))))
            rep = meter.colour_report(scene, ob)
            if rep:
                m["colour"] = rep
        out["meters"].append(m)
    out["shots"] = [sh.name for sh in scene.lfsim_shots]
    out["warnings"] = ["%s: %s" % (c, w) for c, w in collect_warnings(scene)]
    out["next_step"] = next_step(scene)[0]
    return out


def list_presets(kind="all"):
    """Names an AI can use: lenses, lights, modifiers, reflectors, faces, stands, films, weather, formats, filters, gels."""
    from ...scene import gear, shaping
    db = gear.db()
    every = {
        "formats": {k: v[0] for k, v in optics.FORMATS.items()},
        "lenses": {k: v[0] for k, v in optics.LENSES.items() if k != "CUSTOM"},
        "lights": {k: v.get("name", k) for k, v in db["heads"].items()},
        "modifiers": {k: v.get("name", k) for k, v in db["modifiers"].items()},
        "reflectors": {k: v.get("name", k) for k, v in db["reflectors"].items()},
        "reflector_faces": {k: v.get("name", k) for k, v in db["reflector_faces"].items()},
        "stands": {k: v.get("name", k) for k, v in db["stands"].items()},
        "films": {k: v[0] for k, v in units.FILMS.items()},
        "weather": {k: label for k, label, _d in sun.CONDITIONS},
        "filters": {k: v[0] for k, v in units.LENS_FILTERS.items()},
        "gels": {k: v[0] for k, v in units.GELS.items()},
        "panels": {k: v[0] for k, v in shaping.PANELS.items()},
        "looks": {"PHOTO": "照片", "FILM": "胶片", "FALSE": "伪色 (档数)", "GG": "毛玻璃"},
    }
    if kind in (None, "", "all"):
        return every
    if kind not in every:
        raise Error("kind 可以是：" + ", ".join(every))
    return {kind: every[kind]}


def check():
    bpy.ops.lfsim.quick_check('EXEC_DEFAULT')
    return {"warnings": status()["warnings"]}


def save_file(path=None):
    if path:
        bpy.ops.wm.save_as_mainfile(filepath=path)
    elif bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
    else:
        raise Error("文件还没存过：给一个 path")
    return {"file": bpy.data.filepath}
