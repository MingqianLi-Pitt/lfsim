# SPDX-License-Identifier: GPL-3.0-or-later
"""What an AI (or a script) can ask LFSim to do. Every function takes plain
values and returns a dict that can be sent as JSON.

Positions are metres in the scene: +X east, +Y north, Z up (after a real site
is imported the origin is the place you searched for). Anything can be placed
by coordinates, or relative to something else: "3 m in front of Model A, 30°
to her left, lens 1.4 m above the ground".

Angles for relative placement:
  angle_from="front"  : 0° = straight in front of the reference (where a person
                        faces, where the camera looks), + = to its left
  angle_from="camera" : 0° = from the camera side, + = camera right (as in ④)
  angle_from="north"  : compass bearing from the reference, 0° = north, 90° = east
"""
import math
import os
import threading
import time

import bpy
from ..scene.colls import face_point as _face_point
from mathutils import Vector

from ..core import optics, units, sun
from ..scene.colls import ROLE

API_VERSION = 1


class Error(Exception):
    """A request that can't be done; the message says why, in plain words."""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _scene():
    return bpy.context.scene


def _obj(name, roles=None):
    # only this location's objects: after a scene copy "模特 A" is "模特 A.001" here, and the
    # object that keeps the old name belongs to the other location
    from ..scene import colls
    ob = colls.find(_scene(), name or "")
    if ob is None and name:
        low = name.lower()
        for o in _scene().objects:      # forgiving: "灯1" finds "灯1 · COB 常亮灯 300W"
            if o.name.lower().startswith(low) and (roles is None or o.get(ROLE) in roles or o.type in roles):
                ob = o
                break
    if ob is None:
        raise Error("没有叫「%s」的东西。用 status 看场景里有什么。" % name)
    return ob


def _people(scene=None):
    return [o for o in (scene or _scene()).objects if o.get(ROLE) == "PERSON"]


def _person(name=None):
    if name:
        return _obj(name, {"PERSON"})
    p = _people()
    if not p:
        raise Error("场景里还没有人。先 add_person。")
    return p[0]


def _select(ob):
    vl = bpy.context.view_layer
    for o in vl.objects:
        if o.select_get():
            o.select_set(False)
    if ob is not None:
        ob.hide_set(False)
        ob.select_set(True)
        vl.objects.active = ob


def _ground_z(x, y, top=500.0, skip=()):
    from ..scene import gravity
    dg = bpy.context.evaluated_depsgraph_get()
    g = gravity.ground_z(_scene(), dg, x, y, top, set(skip))
    return 0.0 if g is None else g


def _front(ob):
    """Horizontal unit vector the object faces."""
    if ob.get(ROLE) == "PERSON":
        a = ob.matrix_world.to_euler().z
        return Vector((-math.sin(a), math.cos(a), 0.0))
    if ob.type == 'CAMERA':
        d = ob.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    else:
        d = ob.matrix_world.to_quaternion() @ Vector((0, 1, 0))
    d.z = 0.0
    return d.normalized() if d.length > 1e-6 else Vector((0, 1, 0))


def _ref_point(ob):
    if ob.get(ROLE) == "PERSON":
        return _face_point(ob)
    return ob.matrix_world.translation.copy()


def _rotate(v, deg):
    a = math.radians(deg)
    return Vector((v.x * math.cos(a) - v.y * math.sin(a), v.x * math.sin(a) + v.y * math.cos(a), 0.0))


def resolve_position(spec, moving=None):
    """spec: {"x":.., "y":.., "z"?:..}  or
             {"relative_to": name, "distance": m, "angle": deg, "angle_from": "front"|"camera"|"north",
              "height": m above the ground  (or "z": absolute)}
    Returns a Vector; the height is above the ground under the new spot."""
    if spec is None:
        return None
    scene = _scene()
    skip = [moving] if moving is not None else []
    if "relative_to" in spec:
        ref = _obj(spec["relative_to"])
        base = ref.matrix_world.translation.copy()
        mode = spec.get("angle_from", "front")
        ang = float(spec.get("angle", 0.0))
        if mode == "north":
            d = Vector((math.sin(math.radians(ang)), math.cos(math.radians(ang)), 0.0))
        elif mode == "camera":
            cam = scene.camera
            c = (cam.matrix_world.translation - base) if cam is not None else Vector((0, -1, 0))
            c.z = 0.0
            c = c.normalized() if c.length > 1e-6 else Vector((0, -1, 0))
            d = _rotate(c, -ang)           # + = camera right
        else:
            d = _rotate(_front(ref), ang)  # + = the reference's left
        p = base + d * float(spec.get("distance", 2.0))
    else:
        if "x" not in spec or "y" not in spec:
            raise Error("位置要么给 x, y，要么给 relative_to + distance + angle。")
        p = Vector((float(spec["x"]), float(spec["y"]), 0.0))
    if "z" in spec:
        p.z = float(spec["z"])
    else:
        p.z = _ground_z(p.x, p.y, skip=skip) + float(spec.get("height", 0.0))
    return p


def _desc(ob):
    from ..scene import gravity
    p = ob.matrix_world.translation
    d = {"name": ob.name, "kind": (ob.get(ROLE) or ob.type).lower(),
         "x": round(p.x, 2), "y": round(p.y, 2), "z": round(p.z, 2)}
    try:
        d["height_above_ground"] = round(gravity.height_above_ground(_scene(), ob), 2)
    except Exception:
        pass
    if ob.get(ROLE) == "PERSON":
        a = math.degrees(ob.matrix_world.to_euler().z)
        d["facing_bearing"] = round((-a) % 360.0, 1)     # compass: 0 = north, 90 = east
        d["height_m"] = round(float(ob.get("lfsim_height", 1.7)), 2)
        d["hold_height"] = bool(getattr(ob, "lfsim_hold_height", False))
    return d


# ---------------------------------------------------------------------------
# looking at the scene
# ---------------------------------------------------------------------------

def status():
    """Everything an AI needs to know before acting: place, time, camera, people, lights, exposure, warnings."""
    from ..scene import gear, meter, camera as lfcam
    from ..ui.overview import next_step
    from ..scene.checks import collect_warnings
    scene = _scene()
    sk = scene.lfsim_sky
    out = {"api_version": API_VERSION, "scene": scene.name, "file": bpy.data.filepath or None,
           "locations": [s.name for s in bpy.data.scenes if s.camera is not None]}
    out["place"] = {"latitude": round(sk.latitude, 6), "longitude": round(sk.longitude, 6), "time_zone": sk.tz_name,
                    "site_imported": bool(scene.lfsim_site.cache), "site_radius_m": scene.lfsim_site.radius}
    alt = az = None
    try:
        from ..scene import sky
        alt, az, _m = sky.state(scene)
    except Exception:
        pass
    out["time"] = {"date": "%04d-%02d-%02d" % (sk.year, sk.month, sk.day), "hour": round(sk.hour, 2),
                   "clock": sun.hm(sk.hour), "weather": sk.condition,
                   "sun_altitude": None if alt is None else round(alt, 1),
                   "sun_bearing": None if az is None else round(az, 0)}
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
    from ..scene import haze
    out["hazers"] = [dict(_desc(o), visibility_m=round(o.lfsim_haze_vis, 1), size=list(o.lfsim_haze_size))
                     for o in haze.hazers(scene)]
    es = scene.lfsim_exp
    from ..scene import exposure
    n, _bf = exposure.aperture(scene)
    marked_n = exposure._marked_aperture(scene)[0]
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


def _shutter(es):
    from ..core import expocalc
    return expocalc.shutter_seconds(es)


def list_presets(kind="all"):
    """Names an AI can use: lenses, lights, modifiers, reflectors, faces, stands, films, weather, formats, filters, gels."""
    from ..scene import gear, shaping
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


# ---------------------------------------------------------------------------
# project, place, time
# ---------------------------------------------------------------------------

def new_project(title="LFSim 项目", place=None, location_name="地点 A", format="4X5", lens="GEN_150",
                film="PORTRA400", person="模特 A", height=1.65, date=None, hour=15.0, download_site=True):
    """Start a project in the current file. place = address, "lat, lon" or a map link (None = empty flat ground).
    With a place, the site download starts in the background: poll site_status."""
    kw = dict(title=title, loc_name=location_name, body=format, lens=lens, film=film, person=person,
              height=float(height), hour=float(hour))
    if date:
        y, m, d = (int(v) for v in str(date).split("-"))
        kw.update(year=y, month=m, day=d)
    kw["location"] = "EMPTY"
    r = bpy.ops.lfsim.new_project('EXEC_DEFAULT', **kw)
    if r != {'FINISHED'}:
        raise Error("新建项目失败")
    out = {"ok": True}
    if place:
        out.update(find_place(place))
        if download_site:
            out.update(import_site())
    out["status"] = status()
    return out


def find_place(query):
    """Set the place for the sun, sky, time zone and site from an address, "lat, lon" or a map link."""
    from ..core import osm
    from ..scene import sky
    scene = _scene()
    try:
        lat, lon, label = osm.geocode(query)
    except Exception as ex:
        raise Error("找不到这个地点：%s" % ex)
    st = scene.lfsim_site
    st.latitude, st.longitude = lat, lon
    try:
        st.found = label[:200]
    except Exception:
        pass
    sky.set_location(scene, lat, lon)
    return {"latitude": lat, "longitude": lon, "found": label}


_SITE = {"state": "idle", "stage": "", "error": None, "message": "", "t0": 0.0}


def import_site(radius=None, terrain=None, winter=None):
    """Download buildings, trees, roads and terrain around the place, in the background.
    Returns at once; poll site_status until state is "done" or "error"."""
    from ..scene import site
    scene = _scene()
    st = scene.lfsim_site
    if abs(st.latitude) < 1e-9 and abs(st.longitude) < 1e-9:
        raise Error("还没有地点：先 find_place。")
    if not getattr(bpy.app, "online_access", True):
        raise Error("Blender 禁止联网：偏好设置 → 系统 → 网络 → 允许在线访问")
    if _SITE["state"] == "running":
        return site_status()
    if radius is not None:
        st.radius = float(radius)
    if terrain is not None:
        st.terrain = bool(terrain)
    if winter is not None:
        st.winter = bool(winter)
    lat, lon, rad, ter, win = st.latitude, st.longitude, st.radius, st.terrain, st.winter
    stage = ["开始"]
    result = {}
    cache_dir = site.site_cache_dir()
    scene_name = scene.name

    def work():
        try:
            result["data"] = site.download_site(lat, lon, rad, ter, stage, cache_dir)
        except Exception as ex:
            result["error"] = ex

    th = threading.Thread(target=work, daemon=True)
    _SITE.update(state="running", stage=stage, error=None, message="", t0=time.time())
    th.start()

    def poll():
        if th.is_alive():
            return 0.5
        if "error" in result:
            _SITE.update(state="error", error=str(result["error"]))
            return None
        js, elev, dem, warn = result["data"]
        sc = bpy.data.scenes.get(scene_name) or bpy.context.scene
        try:
            msg = site.build_downloaded(sc, lat, lon, rad, win, js, elev, dem)
            _SITE.update(state="done", message=msg + ((" " + warn) if warn else ""))
        except Exception as ex:
            _SITE.update(state="error", error=str(ex))
        return None

    bpy.app.timers.register(poll, first_interval=0.5)
    return site_status()


def site_status():
    s = dict(state=_SITE["state"], error=_SITE["error"], message=_SITE["message"])
    if _SITE["state"] == "running":
        s["stage"] = _SITE["stage"][0] if isinstance(_SITE["stage"], list) else str(_SITE["stage"])
        s["seconds"] = round(time.time() - _SITE["t0"])
    return s


def set_time(date=None, hour=None, weather=None, use_forecast=False, jump=None):
    """date "YYYY-MM-DD", hour 0–24 (15.5 = 15:30), weather from list_presets("weather"),
    jump = "NOON" | "GOLDEN" | "SUNSET" | "BLUE" to go straight there."""
    scene = _scene()
    sk = scene.lfsim_sky
    if date:
        y, m, d = (int(v) for v in str(date).split("-"))
        sk.year, sk.month, sk.day = y, m, d
    if hour is not None:
        sk.hour = float(hour)
    if jump:
        bpy.ops.lfsim.sky_time('EXEC_DEFAULT', which=str(jump).upper())
    if weather:
        valid = [k for k, _l, _d in sun.CONDITIONS]
        if weather not in valid:
            raise Error("天气可以是：" + ", ".join(valid))
        sk.condition = weather
    if use_forecast:
        bpy.ops.lfsim.fetch_forecast('EXEC_DEFAULT')
        bpy.ops.lfsim.apply_forecast('EXEC_DEFAULT')
    try:
        bpy.ops.lfsim.sky_apply('EXEC_DEFAULT')
    except Exception:
        pass
    return status()["time"]


def set_building_height(name, height=None, floors=None):
    ob = _obj(name)
    _select(ob)
    kw = {"height": float(height or 15.0)}
    if floors:
        kw["floors"] = int(floors)
    bpy.ops.lfsim.set_building_height('EXEC_DEFAULT', **kw)
    return _desc(ob)


# ---------------------------------------------------------------------------
# people and positions
# ---------------------------------------------------------------------------

def set_person(name=None, hold_height=None, face_target=None, face_bone=None):
    """hold_height: True for a sitting, kneeling or raised person (keeps its height above the ground when moved).
    face_target: an Empty at the face, or the armature (with face_bone, e.g. a head or eye bone); "" clears it.
    Meters, light aim and focus then follow the real face."""
    from ..scene.colls import face_point
    ob = _person(name)
    if hold_height is not None:
        ob.lfsim_hold_height = bool(hold_height)
    if face_target is not None:
        ob.lfsim_face_target = _obj(face_target) if face_target else None
    if face_bone is not None:
        ob.lfsim_face_bone = face_bone
    fp = face_point(ob)
    return dict(_desc(ob), hold_height=ob.lfsim_hold_height,
                face_target=ob.lfsim_face_target.name if ob.lfsim_face_target else None,
                face_bone=ob.lfsim_face_bone, face=[round(x, 3) for x in fp])


def add_person(name="模特 B", height=1.65, position=None, face_toward="camera", pose="STAND", clothes="MID"):
    """Add a person at the right height. position as in resolve_position (default: the 3D cursor)."""
    from ..scene import scenekit
    from ..scene.colls import scene_coll
    scene = _scene()
    loc = resolve_position(position) if position else scene.cursor.location.copy()
    if not position:
        loc.z = _ground_z(loc.x, loc.y)
    ob = scenekit.add_person(scene, scene_coll(scene, "LFSim 人物"), name, float(height), pose, clothes, loc, 0.0)
    if face_toward:
        turn(ob.name, face_toward=face_toward)
    _select(ob)
    return _desc(ob)


def move(name, position):
    """Move anything (person, camera, light, reflector, meter point, prop) to a new position.
    People stay on the ground; lights and the camera take the given height above the ground."""
    ob = _obj(name)
    p = resolve_position(position, moving=ob)
    if ob.get(ROLE) == "PERSON":
        if "z" in position or "height" in position:
            ob.lfsim_hold_height = True      # placed at a height on purpose (sitting, on a step): keep it
        else:
            g = _ground_z(p.x, p.y, skip=[ob])
            if ob.lfsim_hold_height:        # keep the height above the ground (sitting, on a step)
                here = ob.matrix_world.translation
                p.z = g + max(0.0, here.z - _ground_z(here.x, here.y, skip=[ob]))
            else:
                p.z = g
    ob.matrix_world.translation = p
    bpy.context.view_layer.update()
    if ob.type == 'LIGHT':
        from ..scene import gear
        gear.build_stand(ob, ob.data.lfsim.stand)
    return _desc(ob)


def turn(name, face_toward=None, bearing=None):
    """Turn a person (or prop) to face something ("camera", a name) or a compass bearing (0 = north)."""
    ob = _obj(name)
    if bearing is not None:
        ob.rotation_euler.z = math.radians(-float(bearing))
    elif face_toward:
        tgt = _scene().camera if face_toward == "camera" else _obj(face_toward)
        if tgt is None:
            raise Error("没有相机可以对着")
        d = tgt.matrix_world.translation - ob.matrix_world.translation
        ob.rotation_euler.z = math.atan2(-d.x, d.y)
    bpy.context.view_layer.update()
    return _desc(ob)


def delete(name):
    ob = _obj(name)
    if ob.type == 'LIGHT':
        bpy.ops.lfsim.light_delete('EXEC_DEFAULT', name=ob.name)
    else:
        kids = list(ob.children_recursive)
        for o in kids + [ob]:
            bpy.data.objects.remove(o, do_unlink=True)
    return {"deleted": name}


def set_person_look(name=None, look="SCULPT"):
    """look: MANNEQUIN | SCULPT | REAL (real needs the MPFB add-on)."""
    ob = _person(name)
    _select(ob)
    bpy.ops.lfsim.person_look('EXEC_DEFAULT', mode=look)
    return _desc(ob)


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------

def set_camera(position=None, aim_at=None, focus_on=None, format=None, orientation=None, lens=None,
               focal_length=None, max_aperture=None, image_circle=None, max_bellows=None, rear_cell_only=None,
               movements=None, focus_distance=None, plane_of_focus_on_ground=False, three_point_focus=None):
    """Place and set up the view camera. aim_at / focus_on: a name (a person means her face).
    movements: {"front_rise": mm, "front_shift": mm, "front_tilt": deg, "front_swing": deg, "rear_...": ...}.
    three_point_focus: three names to share the plane of sharp focus."""
    from ..scene import camera as lfcam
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
# lights
# ---------------------------------------------------------------------------

LIGHT_FIELDS = ("label", "kind", "ws", "gn", "watts", "lux_1m", "cct", "cct_min", "cct_max", "beam", "emit_w", "emit_h",
                "source_size", "power_min", "power_stops", "gel1", "gel2", "measured_ref",
                "emitter", "warm_output", "rgb_mode", "rgb_color", "tint_gm")


def add_light(preset="cob_300", modifier="softbox_60x90", subject=None, azimuth=45.0, elevation=25.0, distance=1.6,
              stand="stand_260", power_stops=0.0, cct=None, position=None, **fields):
    """Add a light aimed at a subject's face (default: the first person).
    azimuth: 0 = from the camera side, + = camera right; elevation in degrees; distance in m.
    Or position as in resolve_position. Any field of set_light can be given too."""
    from ..scene import gear
    subj = _person(subject) if subject is None or _obj(subject).get(ROLE) == "PERSON" else _obj(subject)
    if preset not in gear.db()["heads"]:
        raise Error("没有这个灯的预设；用 list_presets('lights') 看。")
    if modifier not in gear.db()["modifiers"]:
        raise Error("没有这个附件；用 list_presets('modifiers') 看。")
    _select(subj)
    kw = dict(head=preset, modifier=modifier, stand=stand, azimuth=float(azimuth), elevation=float(elevation),
              distance=float(distance), power_stops=float(power_stops))
    if cct is not None:
        kw["cct"] = float(cct)
    r = bpy.ops.lfsim.add_light('EXEC_DEFAULT', **kw)
    if r != {'FINISHED'}:
        raise Error("加灯失败")
    ob = bpy.context.view_layer.objects.active
    if position:
        move(ob.name, position)
    if fields or cct is not None:
        set_light(ob.name, cct=cct, **fields)
    return light_info(ob.name)


def set_light(name, preset=None, modifier=None, stand=None, position=None, **fields):
    """Change anything about a light: preset, modifier, stand, position, and any of
    label kind ws gn watts lux_1m cct cct_min cct_max beam emit_w emit_h source_size power_min power_stops gel1 gel2 measured_ref."""
    from ..scene import gear
    ob = _obj(name, {"LIGHT"})
    if ob.type != 'LIGHT':
        raise Error("「%s」不是灯" % name)
    ls = ob.data.lfsim
    if preset:
        ls.preset = preset
    if modifier:
        ls.modifier = modifier
    for k, v in fields.items():
        if v is None:
            continue
        if k not in LIGHT_FIELDS:
            raise Error("灯没有这个参数：%s (可以改：%s)" % (k, ", ".join(LIGHT_FIELDS)))
        if k in ("kind", "emitter", "rgb_mode"):
            v = str(v).upper()
        if k == "rgb_color":
            v = [float(x) for x in v][:3]
        setattr(ls, k, v)
    if stand:
        ls.stand = stand
    if position:
        move(ob.name, position)
    gear.update_light(ob.data, _scene())
    return light_info(ob.name)


def light_info(name):
    from ..scene import gear
    ob = _obj(name, {"LIGHT"})
    ls = ob.data.lfsim
    d = _desc(ob)
    for k in LIGHT_FIELDS:
        v = getattr(ls, k)
        d[k] = round(v, 3) if isinstance(v, float) else ([round(x, 3) for x in v] if hasattr(v, "__len__") and
                                                         not isinstance(v, str) else v)
    d["lamp_kelvin"] = round(gear.lamp_kelvin(ls))
    d.update(kind="light", type=ls.kind.lower(), preset=ls.head, modifier=ls.modifier, stand=ls.stand,
             output=gear.light_summary(ob.data, _scene()))
    return d


def add_reflector(subject=None, reflector="reflector_5in1_110", face="WHITE", azimuth=-60.0, elevation=-15.0,
                  distance=0.9, bounce="sun"):
    """Add a reflector near a subject and turn it to bounce the sun (bounce="sun"), a light (its name) or not at all (None)."""
    subj = _person(subject)
    _select(subj)
    r = bpy.ops.lfsim.add_reflector('EXEC_DEFAULT', reflector=reflector, face=face, azimuth=float(azimuth),
                                    elevation=float(elevation), distance=float(distance))
    if r != {'FINISHED'}:
        raise Error("加反光板失败")
    ob = bpy.context.view_layer.objects.active
    if bounce:
        _select(ob)
        bpy.ops.lfsim.aim_reflector('EXEC_DEFAULT', source="" if bounce == "sun" else bounce, subject=subj.name)
    return _desc(ob)


def add_flag_or_silk(panel="SILK_FULL_120", light=None, subject=None):
    from ..scene import shaping
    if panel not in shaping.PANELS:
        raise Error("panel 可以是：" + ", ".join(shaping.PANELS))
    """Silk, flag or V-flat. With a light named, it goes between that light and its subject."""
    if light:
        _select(_obj(light))
    else:
        _select(_person(subject))
    bpy.ops.lfsim.add_panel('EXEC_DEFAULT', panel=panel)
    return _desc(bpy.context.view_layer.objects.active)


def add_hazer(position=None, subject=None, size=(8.0, 8.0, 3.5), visibility_m=20.0):
    """Fill the set with haze so light beams show. visibility_m: light haze 30–50, beams 10–20, smoke 2–5."""
    from ..scene import haze
    scene = _scene()
    if position:
        c = resolve_position(position)
    else:
        c = _person(subject).matrix_world.translation.copy()
    ob = haze.add_hazer(scene, c, tuple(float(x) for x in size), float(visibility_m),
                        ground_z=_ground_z(c.x, c.y))
    return dict(_desc(ob), visibility_m=ob.lfsim_haze_vis, size=list(ob.lfsim_haze_size))


def set_hazer(name, visibility_m=None, size=None, position=None):
    ob = _obj(name)
    if ob.get(ROLE) != "HAZE":
        raise Error("「%s」不是造雾机" % name)
    if visibility_m is not None:
        ob.lfsim_haze_vis = float(visibility_m)
    if size is not None:
        ob.lfsim_haze_size = [float(x) for x in size][:3]
    if position:
        p = resolve_position(position, moving=ob)
        p.z += ob.lfsim_haze_size[2] / 2.0
        ob.location = p
    return dict(_desc(ob), visibility_m=ob.lfsim_haze_vis, size=list(ob.lfsim_haze_size))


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
    from ..scene import meter as M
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
    from ..scene import exposure
    es = scene.lfsim_exp
    n_cur, _bf = exposure.aperture(scene)
    amb, flash = float(ob.get("lfsim_amb_lux", 0.0)), float(ob.get("lfsim_flash_lxs", 0.0))
    was = (es.use_custom_shutter, es.custom_shutter)
    lo, hi = math.log2(1e-4), math.log2(3600.0)
    try:
        es["use_custom_shutter"] = True           # raw writes: no refresh on every step
        es["custom_shutter"] = 2.0 ** lo
        if exposure.recommended_aperture(scene, amb, flash) > n_cur:
            return None, ("闪光本身已经过曝，光靠快门调不回来：收光圈或降低闪光功率" if flash > 0 else
                          "光太强，最快的快门也过曝：收光圈或加 ND")
        es["custom_shutter"] = 2.0 ** hi
        if exposure.recommended_aperture(scene, amb, flash) < n_cur:
            return None, "光太暗，快门开到一小时也不够：开大光圈、提高感光度或加灯"
        for _ in range(50):
            mid = (lo + hi) / 2
            es["custom_shutter"] = 2.0 ** mid
            if exposure.recommended_aperture(scene, amb, flash) < n_cur:
                lo = mid
            else:
                hi = mid
    finally:
        es["use_custom_shutter"], es["custom_shutter"] = was
    return 2.0 ** ((lo + hi) / 2), None


def render(look="FILM", long_side=1200, file_name=None):
    """Render the camera view and save a PNG. look: PHOTO | FILM | FALSE (false colour) | GG (ground glass).
    Returns the file path; the MCP server sends the picture itself to the AI."""
    from ..export import previews, doc
    scene = _scene()
    if scene.camera is None:
        raise Error("没有相机")
    look = str(look).upper()
    mode = {"PHOTO": "RENDER"}.get(look, look)
    if mode not in ("RENDER", "FILM", "FALSE", "GG"):
        raise Error("look 可以是 PHOTO、FILM、FALSE、GG")
    src = previews.render_previews(scene, int(long_side), (mode,)).get(mode)
    if not src or not os.path.exists(src):
        raise Error("出图失败")
    with open(src, "rb") as fh:
        data = fh.read()
    folder = os.path.join(doc.output_dir(), "ai_renders")
    os.makedirs(folder, exist_ok=True)
    name = file_name or "%s_%s_%s.png" % (scene.name, look.lower(), time.strftime("%H%M%S"))
    name = "".join(c if c.isalnum() or c in "._- " else "_" for c in name)
    path = os.path.join(folder, name if name.endswith(".png") else name + ".png")
    with open(path, "wb") as fh:
        fh.write(data)
    out = {"path": path, "look": look, "long_side": int(long_side)}
    from ..ui.overview import exposure_warning
    w = exposure_warning(scene)
    if w:
        out["exposure_warning"] = w + " (用 meter(set_exposure_to_suggestion=true))"
    return out


def render_setup(view="AUTO_3Q", show_camera=True, show_stands=True, show_modifiers=True, cutaway="AUTO",
                 long_side=1600, file_name=None, scenes=None, shots=None):
    """Lighting-setup picture(s): the set from an observer camera with lights, modifiers, stands and the
    view camera on a tripod. view: AUTO_3Q | FRONT | SIDE_L | SIDE_R | BACK | TOP. cutaway: AUTO | NONE.
    scenes / shots: names, to do several at once (everything is restored afterwards)."""
    from ..export import setup, doc
    kw = dict(view=view, show_camera=show_camera, show_stands=show_stands, show_modifiers=show_modifiers,
              cutaway=cutaway, long_side=int(long_side))
    if file_name and not scenes and not shots:
        folder = os.path.join(doc.output_dir(), "setup")
        os.makedirs(folder, exist_ok=True)
        name = "".join(c if c.isalnum() or c in "._- " else "_" for c in str(file_name))
        kw["path"] = os.path.join(folder, name if name.endswith(".png") else name + ".png")
    scenes = [scenes] if isinstance(scenes, str) else scenes
    shots = [shots] if isinstance(shots, str) else shots
    missing = [n for n in (scenes or []) if n not in bpy.data.scenes]
    if missing:
        raise Error("没有这些场景：%s" % "、".join(missing))
    try:
        if scenes or shots:
            return {"results": setup.render_setups(scenes=scenes, shots=shots, **kw)}
        return setup.render_setup(_scene(), **kw)
    except (RuntimeError, KeyError) as ex:
        raise Error(str(ex))


# ---------------------------------------------------------------------------
# shots and exports
# ---------------------------------------------------------------------------

def save_shot(name, notes="", sheets=None, overwrite=False):
    scene = _scene()
    sh = scene.lfsim_shot
    sh.name = name
    sh.notes = notes or ""
    if sheets:
        sh.sheets = int(sheets)
    if overwrite:
        for i, s in enumerate(scene.lfsim_shots):
            if s.name == name:
                scene.lfsim_shots_index = i
                bpy.ops.lfsim.shot_update('EXEC_DEFAULT')
                return {"saved": name, "overwritten": True}
    bpy.ops.lfsim.shot_add('EXEC_DEFAULT')
    return {"saved": name, "shots": [s.name for s in scene.lfsim_shots]}


def switch_shot(name):
    scene = _scene()
    for i, s in enumerate(scene.lfsim_shots):
        if s.name == name:
            bpy.ops.lfsim.shot_restore('EXEC_DEFAULT', index=i)
            return status()
    raise Error("没有这个镜头：%s" % name)


def export_plan(all_locations=False, previews=True):
    from ..export import doc
    before = set(os.listdir(doc.output_dir()))
    op = bpy.ops.lfsim.export_project_plan if all_locations else bpy.ops.lfsim.export_plan
    r = op('EXEC_DEFAULT', previews=bool(previews), open_browser=False)
    if r != {'FINISHED'}:
        raise Error("导出失败")
    new = [f for f in os.listdir(doc.output_dir()) if f not in before and f.endswith(".html")]
    files = new or sorted((f for f in os.listdir(doc.output_dir()) if f.endswith(".html")),
                          key=lambda f: os.path.getmtime(os.path.join(doc.output_dir(), f)))[-1:]
    return {"path": os.path.join(doc.output_dir(), files[-1]) if files else None}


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


# the commands the bridge accepts, with a one-line description each (also used by the MCP server)
COMMANDS = {
    "status": status, "list_presets": list_presets, "new_project": new_project, "find_place": find_place,
    "import_site": import_site, "site_status": site_status, "set_time": set_time,
    "set_building_height": set_building_height, "add_person": add_person, "move": move, "turn": turn,
    "delete": delete, "set_person_look": set_person_look, "set_person": set_person, "set_camera": set_camera, "add_light": add_light,
    "set_light": set_light, "light_info": light_info, "add_reflector": add_reflector,
    "add_flag_or_silk": add_flag_or_silk, "add_hazer": add_hazer, "set_hazer": set_hazer, "set_exposure": set_exposure, "meter": meter, "render": render,
    "render_setup": render_setup, "save_shot": save_shot, "switch_shot": switch_shot, "export_plan": export_plan, "check": check,
    "save_file": save_file,
}


def call(command, args=None):
    fn = COMMANDS.get(command)
    if fn is None:
        raise Error("没有这个命令：%s" % command)
    return fn(**(args or {}))
