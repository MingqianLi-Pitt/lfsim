# SPDX-License-Identifier: GPL-3.0-or-later
"""Gravity for things you move with G.

People (and set pieces) always stand on whatever surface is under them.
Lights, reflectors, flags and the camera keep their height above the ground
while you slide them around with G; G then Z still raises or lowers them.
Light stands follow: the tripod sits on the ground, the pole reaches the light.
Clicking a real human's body selects the person handle, so G moves the
whole person instead of pulling the mesh off its skeleton.
"""

import math

import bpy
from .colls import ROLE

from .. import i18n
from bpy.props import BoolProperty
from mathutils import Vector

FALL = {"PERSON", "SET"}
KEEP = {"LIGHT", "REFLECTOR", "PANEL", "PROXY"}
SURFACE = {None, "SITE_GROUND", "SITE_BUILDING", "SET"}
DOWN = Vector((0.0, 0.0, -1.0))
STEP_UP = 1.2          # how high a person can step up while being dragged (m)

_STATE = {}            # object name -> [x, y, z, height above ground, ground z]
_BUSY = False


def transforming():
    wm = bpy.context.window_manager
    for w in getattr(wm, "windows", ()):
        for op in getattr(w, "modal_operators", ()):
            if op.bl_idname.startswith("TRANSFORM_OT"):
                return True
    return False


def _is_surface(ob, cache):
    r = cache.get(ob.name)
    if r is not None:
        return r
    r = ob.type == 'MESH'
    o = ob
    while r and o is not None:
        if o.get(ROLE) not in SURFACE:
            r = False
        o = o.parent
    cache[ob.name] = r
    return r


def ground_z(scene, dg, x, y, top, skip, cache=None):
    """Height of the first walkable surface below (x, y, top), or None."""
    cache = {} if cache is None else cache
    gc = getattr(scene, "lfsim_ground_coll", None)
    allowed = cache.get("_ground") if "_ground" in cache else None
    if gc is not None and allowed is None:
        allowed = cache["_ground"] = {o.name for o in gc.all_objects}
    origin = Vector((x, y, top))
    for _i in range(40):
        hit, loc, _n, _f, ob, _m = scene.ray_cast(dg, origin, DOWN, distance=1.0e5)
        if not hit:
            return None
        ob = getattr(ob, "original", ob)
        if ob.name in skip or not _is_surface(ob, cache) or (gc is not None and ob.name not in allowed):
            origin = loc + DOWN * 0.001
            continue
        return loc.z
    return None


def height_above_ground(scene, ob, dg=None):
    """How high an object is above the surface under it (m). dg: the scene's depsgraph when the
    scene is not the context's (a batch over locations)."""
    p = ob.matrix_world.translation
    dg = dg or bpy.context.evaluated_depsgraph_get()
    g = ground_z(scene, dg, p.x, p.y, p.z + 0.01, _skip_set([ob]))
    return p.z - (0.0 if g is None else g)


def _kind(ob, scene):
    if ob.parent is not None:
        return None
    role = ob.get(ROLE)
    if role in FALL:
        # sitting, kneeling, standing on a box: keep the height above the ground instead of falling
        return "KEEP" if getattr(ob, "lfsim_hold_height", False) else "FALL"
    if role in KEEP:
        if ob.type == 'LIGHT' and ob.data.type == 'SUN':
            return None
        return "KEEP"
    if ob == scene.camera:
        return "KEEP"
    return None


def _skip_set(objs):
    s = set()
    for o in objs:
        s.add(o.name)
        s.update(c.name for c in o.children_recursive)
    return s


def update_stands(scene, dg, light, cache):
    stands = [o for o in scene.objects
              if o.get(ROLE) in {"STAND", "STAND_BASE"} and o.get("lfsim_owner") == light.name]
    if not stands:
        return
    p = light.location if light.parent is None else light.matrix_world.translation
    skip = _skip_set([light] + stands)
    g = ground_z(scene, dg, p.x, p.y, p.z + 0.01, skip, cache)
    g = 0.0 if g is None else g
    for o in stands:
        if abs(o.location.z - g) > 1e-4:
            o.location.z = g
        if o.get(ROLE) == "STAND":
            ad = o.animation_data
            if ad is not None:
                fc = ad.drivers.find("scale", index=2)
                if fc is not None:
                    ad.drivers.remove(fc)
            want = max(0.01, p.z - g)
            if abs(o.scale.z - want) > 1e-4:
                o.scale.z = want


def settle(scene, dg, moving=None):
    """Bring moved objects back onto the ground. Returns how many it moved."""
    global _BUSY
    if moving is None:
        moving = transforming()
    on = getattr(scene, "lfsim_gravity", True)
    cache = {}
    sel = [o for o in scene.objects if o.select_get()] if moving else []
    base_skip = _skip_set(sel)
    n = 0
    _BUSY = True
    try:
        for ob in scene.objects:
            kind = _kind(ob, scene)
            if kind is None:
                continue
            x, y, z = ob.location
            skip = base_skip | _skip_set([ob])
            st = _STATE.get(ob.name)
            if st is None:
                g = ground_z(scene, dg, x, y, z + 0.05, skip, cache)
                h = 0.0 if (g is None or kind == "FALL") else z - g
                _STATE[ob.name] = [x, y, z, h, z if g is None else g]
                if ob.type == 'LIGHT':
                    update_stands(scene, dg, ob, cache)
                continue
            dxy = math.hypot(x - st[0], y - st[1])
            dz = z - st[2]
            if dxy < 1e-4 and abs(dz) < 1e-4:
                continue
            newz, h, g = z, st[3], st[4]
            if on and kind == "FALL":
                top = z + 0.05 if dxy < 1e-4 else max(z, st[4] + STEP_UP) + 0.05
                gg = ground_z(scene, dg, x, y, top, skip, cache)
                if gg is not None:
                    g = newz = gg
            elif on and kind == "KEEP":
                gg = ground_z(scene, dg, x, y, max(z, st[4] + STEP_UP) + 0.05, skip, cache)
                if gg is not None:
                    g = gg
                    if dxy >= 1e-4 and moving:
                        newz = gg + st[3]
                    else:
                        h = z - gg            # G Z, or placed by a panel button
            if abs(newz - z) > 1e-4:
                ob.location.z = newz
                n += 1
            _STATE[ob.name] = [x, y, newz, h, g]
            if ob.type == 'LIGHT':
                update_stands(scene, dg, ob, cache)
    finally:
        _BUSY = False
    return n


def _redirect_selection(context):
    """A click on a real human's body, hair or clothes selects the person;
    a click on a light's softbox, reflector or stand selects the light."""
    vl = context.view_layer
    ao = vl.objects.active
    if ao is None or ao.get(ROLE) == "PERSON" or context.mode != 'OBJECT':
        return
    role = ao.get(ROLE)
    if role in {"STAND", "STAND_BASE"}:
        from .colls import find
        p = find(context.scene, ao.get("lfsim_owner", ""))
    elif role == "PROXY":
        p = ao.parent
    else:
        p = ao.parent
        while p is not None and p.get(ROLE) != "PERSON":
            p = p.parent
    if p is None or not ao.select_get():
        return
    ao.select_set(False)
    try:
        p.select_set(True)
    except RuntimeError:
        return
    vl.objects.active = p


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph):
    if _BUSY:
        return
    try:
        _redirect_selection(bpy.context)
        settle(scene, depsgraph)
    except Exception as e:      # never let a handler break the user's session
        print("LFSim gravity:", e)


@bpy.app.handlers.persistent
def _on_load(_dummy):
    _STATE.clear()


class LFSIM_OT_drop_to_ground(bpy.types.Operator):
    """Put the selected people and things back on the ground"""
    bl_idname = "lfsim.drop_to_ground"
    bl_label = "落到地面"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        dg = context.evaluated_depsgraph_get()
        n = 0
        for ob in context.selected_objects:
            while ob.parent is not None and ob.get(ROLE) != "PERSON":
                ob = ob.parent
            skip = _skip_set([ob])
            p = ob.location
            g = ground_z(scene, dg, p.x, p.y, p.z + 0.05, skip)
            if g is None:
                g = ground_z(scene, dg, p.x, p.y, 1.0e4, skip)
            if g is None:
                continue
            ob.location.z = g
            _STATE.pop(ob.name, None)
            n += 1
        i18n.report(self, {'INFO'}, "放到地面：%d 个" % n)
        return {'FINISHED'}


classes = (
    LFSIM_OT_drop_to_ground,
)


def _is_armature_or_empty(self, ob):
    return ob.type in {'EMPTY', 'ARMATURE', 'MESH'} and ob != self


def register():
    bpy.types.Object.lfsim_face_target = bpy.props.PointerProperty(
        type=bpy.types.Object, name="脸部目标", poll=_is_armature_or_empty,
        description="An Empty at the face, or the person's armature (then pick a head or eye bone). "
                    "Meters, light aim and focus use it instead of the stored face height")
    bpy.types.Object.lfsim_face_bone = bpy.props.StringProperty(
        name="骨骼", description="Bone of the face target armature to use (head, eye …)")
    bpy.types.Scene.lfsim_ground_coll = bpy.props.PointerProperty(
        type=bpy.types.Collection, name="地面集合",
        description="Only objects in this collection count as ground for people, stands and tripods "
                    "(leave empty: any walkable surface; use it to skip roofs, props, furniture)")
    bpy.types.Object.lfsim_hold_height = BoolProperty(
        name="保持离地高度", default=False,
        description="坐着、跪着、站在箱子或台子上的人：移动时保持现在的离地高度，不自动落到地面")
    bpy.types.Scene.lfsim_gravity = BoolProperty(
        name="移动时贴地", default=True,
        description="按 G 移动时，人站在地面上；灯、反光板、相机保持离地高度。G 再按 Z 可以升降")
    for c in classes:
        bpy.utils.register_class(c)
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)


def unregister():
    for h, f in ((bpy.app.handlers.depsgraph_update_post, _on_depsgraph),
                 (bpy.app.handlers.load_post, _on_load)):
        while f in h:
            h.remove(f)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    del bpy.types.Scene.lfsim_gravity
    del bpy.types.Object.lfsim_hold_height
    del bpy.types.Scene.lfsim_ground_coll
    del bpy.types.Object.lfsim_face_bone
    del bpy.types.Object.lfsim_face_target
