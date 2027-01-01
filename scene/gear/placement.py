# SPDX-License-Identifier: GPL-3.0-or-later
"""Placing and aiming lights and reflectors; finding them in a scene."""

import math
import bpy
from ..colls import face_point as _face_point
from ..colls import ROLE
from mathutils import Vector


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

def subject_point(context, target):
    if target is None:
        return context.scene.cursor.location.copy()
    if target.get(ROLE) == "PERSON":
        return _face_point(target)
    return target.matrix_world.translation.copy()


def track_target(target):
    if target is not None and target.get(ROLE) == "PERSON":
        for c in target.children:
            if c.get(ROLE) == "FACE":
                return c
    return target


def place(context, subject, azimuth_deg, elevation_deg, distance):
    """Azimuth 0 = from the camera side, + = camera right, - = camera left."""
    cam = context.scene.camera
    if cam is not None:
        c = cam.matrix_world.translation - subject
        c.z = 0.0
    else:
        c = Vector((0, -1, 0))
    if c.length < 1e-6:
        c = Vector((0, -1, 0))
    c.normalize()
    a = math.radians(azimuth_deg)
    rot = Vector((c.x * math.cos(a) - c.y * math.sin(a), c.x * math.sin(a) + c.y * math.cos(a), 0.0))
    e = math.radians(elevation_deg)
    return subject + distance * Vector((rot.x * math.cos(e), rot.y * math.cos(e), math.sin(e)))


def _track(ob, target, axis):
    for con in list(ob.constraints):
        if con.type == 'DAMPED_TRACK':
            ob.constraints.remove(con)
    if target is None:
        return
    con = ob.constraints.new('DAMPED_TRACK')
    con.target = target
    con.track_axis = axis


def lfsim_lights(scene):
    return [o for o in scene.objects
            if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head]


def reflectors(scene):
    return [o for o in scene.objects if o.get(ROLE) == "REFLECTOR"]


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

def light_parts(light_ob):
    """The light's softbox/reflector model and its stand."""
    parts = [o for o in light_ob.children if o.get(ROLE) == "PROXY"]
    parts += [o for o in bpy.data.objects if o.get(ROLE) in {"STAND", "STAND_BASE"}
              and o.get("lfsim_owner") == light_ob.name]
    return parts
