# SPDX-License-Identifier: GPL-3.0-or-later
"""Sun position and photometric sky (clear, overcast, twilight / blue hour).

Sun position: NOAA solar calculator equations.
Sky luminance: CIE overcast gradient (1 + 2 sin h) for overcast skies, a
horizon-bright gradient for clear skies, plus a glow toward the sun that
carries the warm sunset / blue hour colour. Absolute levels come from
simple illuminance models (lux) and can be calibrated to a real meter
reading with the Meter panel.
"""

import datetime
import math

import bpy
from .colls import ROLE
from bpy.props import StringProperty, EnumProperty, FloatProperty, IntProperty, BoolProperty
from mathutils import Vector

from ..core import units
from ..core.irradiance import AIR


import datetime as _dtm
from ..core.sun import (
    CONDITIONS,
    GROUNDS,
    _saturate,
    _sky_shape_integrals,
    current_datetime,
    model_for,
    solar_position,
    sun_events,
    utc_offset,
)
_THIS_YEAR = _dtm.date.today().year


# ---------------------------------------------------------------------------
# Solar position (NOAA)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Illuminance and colour models
# ---------------------------------------------------------------------------


def sun_vector(alt, az, north_offset=0.0):
    a = math.radians(alt)
    z = math.radians(az - north_offset)
    return Vector((math.sin(z) * math.cos(a), math.cos(z) * math.cos(a), math.sin(a)))


# ---------------------------------------------------------------------------
# World and sun objects
# ---------------------------------------------------------------------------

def _world_tree(world):
    world.use_nodes = True
    nt = world.node_tree
    if nt.nodes.get("LFSIM_OUT"):
        return nt
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N = nt.nodes.new
    L = nt.links.new

    def math_node(op, a=None, b=None, name=None):
        n = N('ShaderNodeMath')
        n.operation = op
        if name:
            n.name = name
        if a is not None:
            n.inputs[0].default_value = a
        if b is not None:
            n.inputs[1].default_value = b
        return n

    tc = N('ShaderNodeTexCoord')
    norm = N('ShaderNodeVectorMath'); norm.operation = 'NORMALIZE'
    L(tc.outputs['Generated'], norm.inputs[0])
    sep = N('ShaderNodeSeparateXYZ')
    L(norm.outputs[0], sep.inputs[0])
    zc = math_node('MAXIMUM', b=0.0)
    L(sep.outputs['Z'], zc.inputs[0])
    # base gradient: Lz (1 + b z) / (1 + b)
    base = math_node('MULTIPLY_ADD', name="B_MULADD")
    L(zc.outputs[0], base.inputs[0])
    base.inputs[1].default_value = 2.0
    base.inputs[2].default_value = 1.0
    basek = math_node('MULTIPLY', name="B_SCALE")
    L(base.outputs[0], basek.inputs[0])
    # colour gradient horizon -> zenith
    sq = math_node('SQRT')
    L(zc.outputs[0], sq.inputs[0])
    mix = N('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.name = "SKY_COL"
    L(sq.outputs[0], mix.inputs['Factor'])
    skyc = N('ShaderNodeVectorMath'); skyc.operation = 'SCALE'
    L(mix.outputs[2], skyc.inputs[0])
    L(basek.outputs[0], skyc.inputs['Scale'])
    # glow toward the sun
    dot = N('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; dot.name = "GLOW_DIR"
    L(norm.outputs[0], dot.inputs[0])
    gmax = math_node('MAXIMUM', b=0.0)
    L(dot.outputs['Value'], gmax.inputs[0])
    gpow = math_node('POWER', b=4.0, name="GLOW_POW")
    L(gmax.outputs[0], gpow.inputs[0])
    gk = math_node('MULTIPLY', name="GLOW_K")
    L(gpow.outputs[0], gk.inputs[0])
    gcol = N('ShaderNodeVectorMath'); gcol.operation = 'SCALE'; gcol.name = "GLOW_COL"
    L(gk.outputs[0], gcol.inputs['Scale'])
    add = N('ShaderNodeVectorMath'); add.operation = 'ADD'
    L(skyc.outputs[0], add.inputs[0])
    L(gcol.outputs[0], add.inputs[1])
    # below the horizon: ground radiance
    below = math_node('LESS_THAN', b=0.0)
    L(sep.outputs['Z'], below.inputs[0])
    gmix = N('ShaderNodeMix'); gmix.data_type = 'RGBA'; gmix.name = "GROUND_MIX"
    L(below.outputs[0], gmix.inputs['Factor'])
    L(add.outputs[0], gmix.inputs[6])
    bg = N('ShaderNodeBackground')
    L(gmix.outputs[2], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 1.0
    out = N('ShaderNodeOutputWorld'); out.name = "LFSIM_OUT"
    L(bg.outputs[0], out.inputs['Surface'])
    return nt


def scene_world(scene):
    """This location's own sky World. Every location keeps its own weather and time: a copied,
    renamed or newly made scene gets a World of its own instead of sharing one (which made
    one location's weather change the others)."""
    w = scene.world
    if w is not None and w.get("lfsim_sky") and w.get("lfsim_scene") == scene.name and w.users <= 1 + w.use_fake_user:
        return w
    if w is not None and w.get("lfsim_sky"):
        w = w.copy()                            # keep its look, make it ours
    else:
        w = bpy.data.worlds.new("LFSim Sky")
    w.name = "LFSim Sky · " + scene.name
    w["lfsim_sky"] = 1
    w["lfsim_scene"] = scene.name
    scene.world = w
    return w


def _ensure_sun(scene):
    ob = next((o for o in scene.objects if o.get(ROLE) == "SUN"), None)
    if ob is None:
        ld = bpy.data.lights.new("LFSim Sun", 'SUN')
        ob = bpy.data.objects.new("LFSim Sun", ld)
        ob[ROLE] = "SUN"
        scene.collection.objects.link(ob)
    if ob.data.users > 1:                       # sun light shared with another location: make our own
        ob.data = ob.data.copy()
    if len(ob.users_scene) > 1:                 # sun object linked into several scenes: give this one its own
        own = ob.copy()
        own.data = ob.data.copy()
        for c in list(own.users_collection):
            c.objects.unlink(own)
        for c in [c for c in scene.collection.children_recursive if ob.name in c.objects] + [scene.collection]:
            if ob.name in c.objects:
                c.objects.unlink(ob)
                c.objects.link(own)
                break
        ob = own
    return ob


def set_location(scene, lat, lon):
    """Set the place for the sun and look up its time zone in the background."""
    s = scene.lfsim_sky
    s.latitude, s.longitude = lat, lon
    lookup_timezone(scene.name, lat, lon)


_TZ_RESULTS = []


def lookup_timezone(scene_name, lat, lon):
    import threading
    import json
    import urllib.parse
    import urllib.request

    def work():
        try:
            url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(
                {"latitude": "%.4f" % lat, "longitude": "%.4f" % lon, "timezone": "auto", "forecast_days": 1,
                 "current": "temperature_2m"})
            with urllib.request.urlopen(url, timeout=20) as r:
                js = json.loads(r.read().decode("utf-8"))
            _TZ_RESULTS.append((scene_name, lat, lon, js.get("timezone", ""),
                                js.get("utc_offset_seconds", 0) / 3600.0))
        except Exception as ex:
            print("LFSim time zone lookup:", ex)
    if not getattr(bpy.app, "online_access", True):
        return
    threading.Thread(target=work, daemon=True).start()
    if not bpy.app.timers.is_registered(_apply_tz_results):
        bpy.app.timers.register(_apply_tz_results, first_interval=0.5)


def _apply_tz_results():
    while _TZ_RESULTS:
        name, lat, lon, tz, off = _TZ_RESULTS.pop(0)
        sc = bpy.data.scenes.get(name)
        if sc is None:
            continue
        s = sc.lfsim_sky
        if abs(s.latitude - lat) < 1e-6 and abs(s.longitude - lon) < 1e-6 and tz:
            s.tz_name = tz
    import threading
    busy = any(t.daemon and t.is_alive() for t in threading.enumerate() if t is not threading.current_thread())
    return 0.5 if (busy or _TZ_RESULTS) else None


def state(scene):
    s = scene.lfsim_sky
    when = current_datetime(s)
    alt, az = solar_position(s.latitude, s.longitude, when, utc_offset(s))
    model = model_for(s, alt, when)
    return alt, az, model


def apply(scene):
    s = scene.lfsim_sky
    if not s.enabled:
        return
    alt, az, md = state(scene)
    sdir = sun_vector(alt, az, s.north_offset)
    cal = s.calibration
    ed = md["diffuse_lux"] * cal
    beam = md["beam_lux"] * cal
    eb, eg, gdir = _sky_shape_integrals(md["b"], md["glow_pow"], sdir)
    lz = units.lux_to_w(ed * (1.0 - md["glow_frac"])) / eb
    gk = units.lux_to_w(ed * md["glow_frac"]) / eg

    world = scene_world(scene)
    nt = _world_tree(world)
    n = nt.nodes
    n["B_MULADD"].inputs[1].default_value = md["b"]
    n["B_SCALE"].inputs[1].default_value = lz / (1.0 + md["b"])
    hc = _saturate(units.kelvin_to_rgb(md["horizon_cct"]), md["sat_h"])
    zc = _saturate(units.kelvin_to_rgb(md["zenith_cct"]), md["sat_z"])
    n["SKY_COL"].inputs[6].default_value = (*hc, 1.0)
    n["SKY_COL"].inputs[7].default_value = (*zc, 1.0)
    n["GLOW_DIR"].inputs[1].default_value = gdir
    n["GLOW_POW"].inputs[1].default_value = md["glow_pow"]
    n["GLOW_K"].inputs[1].default_value = gk
    gc = units.kelvin_to_rgb(md["glow_cct"])
    n["GLOW_COL"].inputs[0].default_value = gc
    albedo = GROUNDS[s.ground][1]
    e_total_h = units.lux_to_w(ed + beam * max(sdir.z, 0.0))
    gr = albedo * e_total_h / math.pi
    n["GROUND_MIX"].inputs[7].default_value = (gr, gr, gr * 0.97, 1.0)
    gmat = bpy.data.materials.get("LFSim 地面")
    if gmat is not None and gmat.node_tree and gmat.node_tree.nodes.get("LFSIM_TINT"):
        from . import realism
        realism.sync_ground(scene)
        gmat.diffuse_color = (*GROUNDS[s.ground][2], 1.0)
    elif gmat is not None and gmat.node_tree:
        b = gmat.node_tree.nodes.get("Principled BSDF")
        col = GROUNDS[s.ground][2]
        if b:
            b.inputs['Base Color'].default_value = (*col, 1.0)
            b.inputs['Roughness'].default_value = 0.95 if s.ground != "SNOW" else 0.7
        gmat.diffuse_color = (*col, 1.0)

    sun = _ensure_sun(scene)
    ld = sun.data
    ld.energy = units.lux_to_w(beam)
    ld.angle = math.radians(md["sun_angle"])
    ld.use_temperature = True
    ld.temperature = md["sun_cct"]
    sun.hide_render = beam <= 0.0 or not s.use_sun
    sun.hide_viewport = sun.hide_render
    sun.rotation_mode = 'QUATERNION'
    sun.rotation_quaternion = sdir.to_track_quat('Z', 'Y')
    hr = lz / (1.0 + md["b"])
    scene["lfsim_sky_state"] = {"alt": alt, "az": az, "diffuse": ed, "beam": beam,
                                "horiz": units.w_to_lux(e_total_h),
                                "horizon_rgb": [hr * c for c in hc],
                                "forecast": md.get("forecast") or {},
                                "forecast_missing": bool(md.get("forecast_missing"))}
    try:
        from . import realism
        realism.apply_haze(scene)
    except Exception:
        pass


def _on_update(self, context):
    apply(context.scene if context else bpy.context.scene)


class LFSimSkySettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="启用 LFSim 天空", default=False, update=_on_update)
    latitude: FloatProperty(name="纬度", default=0.0, min=-90, max=90, update=_on_update)
    longitude: FloatProperty(name="经度", default=0.0, min=-180, max=180, update=_on_update)
    utc_offset: FloatProperty(name="时区 (UTC±)", default=0.0, min=-12, max=14, update=_on_update,
                              description="只在不知道地点时区名时使用 (不含夏令时)")
    tz_name: StringProperty(name="时区", default="", update=_on_update,
                            description="例如 America/Los_Angeles。找地点、导入场地时自动填；夏令时按日期自动算")
    north_offset: FloatProperty(name="北方偏转 (°)", default=0.0, update=_on_update,
                                description="0 = scene +Y is north")
    year: IntProperty(name="年", default=_THIS_YEAR, min=1900, max=2100, update=_on_update)
    month: IntProperty(name="月", default=1, min=1, max=12, update=_on_update)
    day: IntProperty(name="日", default=7, min=1, max=31, update=_on_update)
    hour: FloatProperty(name="时间 (小时)", default=15.0, min=0.0, max=23.99, step=10,
                        precision=2, update=_on_update)
    condition: EnumProperty(name="天气", items=CONDITIONS, default="OVERCAST", update=_on_update)
    ground: EnumProperty(name="地面", items=[(k, v[0], "") for k, v in GROUNDS.items()],
                         default="GRASS", update=_on_update)
    use_sun: BoolProperty(name="直射阳光", default=True, update=_on_update)
    calibration: FloatProperty(name="校准系数", default=1.0, min=0.001, max=1000.0,
                               update=_on_update)
    air: EnumProperty(name="空气", items=[(k, n, "Linke turbidity %.1f" % tl) for k, n, tl in AIR],
                      default="NORMAL", update=_on_update,
                      description="How clear the air is on a sunny day: haze takes direct sun and adds sky light")


class LFSIM_OT_sky_apply(bpy.types.Operator):
    bl_idname = "lfsim.sky_apply"
    bl_label = "应用天空"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        context.scene.lfsim_sky.enabled = True
        apply(context.scene)
        return {'FINISHED'}


class LFSIM_OT_sky_time(bpy.types.Operator):
    bl_idname = "lfsim.sky_time"
    bl_label = "跳到时刻"
    bl_options = {'REGISTER', 'UNDO'}

    which: EnumProperty(items=[
        ("NOON", "正午", ""), ("GOLDEN", "金色时段", ""), ("SUNSET", "日落", ""),
        ("BLUE", "蓝调中段", ""), ("SUNRISE", "日出", "")])

    def execute(self, context):
        s = context.scene.lfsim_sky
        ev = sun_events(s.latitude, s.longitude, current_datetime(s).date(), utc_offset(s))
        target = {
            "NOON": ev["noon"][0],
            "GOLDEN": ev["golden_end"][1],
            "SUNSET": ev["sunrise"][1],
            "BLUE": ev["civil"][1],
            "SUNRISE": ev["sunrise"][0],
        }[self.which]
        if target is None:
            return {'CANCELLED'}
        s.hour = target
        return {'FINISHED'}


classes = (
    LFSimSkySettings,
    LFSIM_OT_sky_apply,
    LFSIM_OT_sky_time,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_sky = bpy.props.PointerProperty(type=LFSimSkySettings)


def unregister():
    del bpy.types.Scene.lfsim_sky
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
