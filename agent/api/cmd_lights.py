# SPDX-License-Identifier: GPL-3.0-or-later
"""Lights, reflectors, flags and hazers."""

import bpy
from ...scene.colls import ROLE
from .cmd_base import Error, _desc, _ground_z, _obj, _person, _scene, _select, resolve_position
from .cmd_people import move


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
    from ...scene import gear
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
    from ...scene import gear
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
    from ...scene import gear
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
    from ...scene import shaping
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
    from ...scene import haze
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
