# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared by all commands: errors, finding things by name, positions, descriptions."""

import math
import bpy
from mathutils import Vector
from ...scene.colls import ROLE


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
    from ...scene import colls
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
    from ...scene import gravity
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
    from ...scene import gravity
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


def _shutter(es):
    from ...core import expocalc
    return expocalc.shutter_seconds(es)
