# SPDX-License-Identifier: GPL-3.0-or-later
"""Meter points and the lights that fall on them."""

import bpy
from ..colls import face_point as _face_point
from ..colls import ROLE
from mathutils import Vector


# ---------------------------------------------------------------------------
# Meter points
# ---------------------------------------------------------------------------

def meter_points(scene):
    return [o for o in scene.objects if o.get(ROLE) == "METER"]


def flash_light_objects(scene):
    out = []
    for o in scene.objects:
        if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head:
            from .. import gear
            if gear.is_flash(o.data):
                out.append(o)
    return out


def artificial_light_objects(scene):
    return [o for o in scene.objects
            if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head]


def meter_normal(scene, ob):
    cam = scene.camera
    loc = ob.matrix_world.translation.copy()
    if ob.get("lfsim_face_camera", True) and cam is not None:
        normal = (cam.matrix_world.translation - loc)
    else:
        normal = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))
    if normal.length < 1e-6:
        normal = Vector((0, 0, 1))
    return loc, normal


def add_meter_point(context, location=None, name="测光点"):
    scene = context.scene
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = 'SPHERE'
    ob.empty_display_size = 0.05
    ob[ROLE] = "METER"
    ob["lfsim_face_camera"] = True
    ob.location = location if location is not None else scene.cursor.location
    coll = _gear_collection(scene)
    coll.objects.link(ob)
    return ob


def _gear_collection(scene, name="LFSim 测光"):
    from ..colls import scene_coll
    coll = scene_coll(scene, name)
    return coll


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _meter_at_face(context, person):
    loc = _face_point(person)
    cam = context.scene.camera
    if cam is not None:
        d = (cam.matrix_world.translation - loc)
        d.z = 0
        if d.length > 1e-6:
            loc = loc + d.normalized() * 0.15
    for o in meter_points(context.scene):
        if o.name == "测光点 · " + person.name:
            o.location = loc
            return o
    mp = add_meter_point(context, loc)
    mp.name = "测光点 · " + person.name
    return mp


def sync_person_meters(scene):
    """A person's own meter point (“测光点 · name”) always sits 15 cm in front of the face,
    toward the camera, even after the person, the camera or the person's look changes."""
    cam = scene.camera
    for o in meter_points(scene):
        if not o.name.startswith("测光点 · "):
            continue
        from ..colls import find
        person = find(scene, o.name[len("测光点 · "):])
        if person is None or person.get(ROLE) != "PERSON":
            continue
        loc = _face_point(person)
        if cam is not None:
            d = cam.matrix_world.translation - loc
            d.z = 0
            if d.length > 1e-6:
                loc = loc + d.normalized() * 0.15
        o.matrix_world.translation = loc
        o.matrix_world = o.matrix_world
