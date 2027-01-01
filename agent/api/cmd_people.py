# SPDX-License-Identifier: GPL-3.0-or-later
"""People and moving things around."""

import math
import bpy
from ...scene.colls import ROLE
from .cmd_base import Error, _desc, _ground_z, _obj, _person, _scene, _select, resolve_position


# ---------------------------------------------------------------------------
# people and positions
# ---------------------------------------------------------------------------

def set_person(name=None, hold_height=None, face_target=None, face_bone=None):
    """hold_height: True for a sitting, kneeling or raised person (keeps its height above the ground when moved).
    face_target: an Empty at the face, or the armature (with face_bone, e.g. a head or eye bone); "" clears it.
    Meters, light aim and focus then follow the real face."""
    from ...scene.colls import face_point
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
    from ...scene import scenekit
    from ...scene.colls import scene_coll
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
        from ...scene import gear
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
