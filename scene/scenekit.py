# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene kit: simple people with real heights."""

import math

import bpy
from . import materials

from .colls import ROLE, selected as _colls_selected
import bmesh
from bpy.props import EnumProperty, FloatProperty, StringProperty
from mathutils import Matrix, Vector
from .. import i18n


POSES = [
    ("STAND", "站立", ""),
    ("WALK", "行走", ""),
    ("LOOKUP", "抬头指向", ""),
    ("ARMS_UP", "双手上举", ""),
]

CLOTHES = {
    "GOWN": ("学位服 (深色)", (0.035, 0.035, 0.04)),
    "DARK": ("深色外套", (0.08, 0.08, 0.09)),
    "MID": ("中灰", (0.25, 0.25, 0.25)),
    "LIGHT": ("浅色", (0.6, 0.58, 0.55)),
    "STATUE": ("雕塑 (彩绘玻璃钢)", (0.45, 0.42, 0.38)),
}


def _align(a, b):
    """Matrix placing a Z-aligned primitive of length |b-a| between a and b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    q = d.normalized().to_track_quat('Z', 'Y')
    return Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4(), d.length


def _cap(bm, a, b, r, mat_index=0):
    n0 = len(bm.faces)
    m, length = _align(a, b)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10,
                          radius1=r, radius2=r, depth=max(length, 1e-4), matrix=m)
    for p in (a, b):
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=r,
                                  matrix=Matrix.Translation(Vector(p)))
    bm.faces.ensure_lookup_table()
    for i in range(n0, len(bm.faces)):
        bm.faces[i].material_index = mat_index


def _sphere(bm, c, r, mat_index):
    n0 = len(bm.faces)
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=r,
                              matrix=Matrix.Translation(Vector(c)))
    bm.faces.ensure_lookup_table()
    for i in range(n0, len(bm.faces)):
        bm.faces[i].material_index = mat_index


def person_mesh(height, pose):
    """Mesh with feet at the origin, facing +Y. Returns (mesh, face point)."""
    H = height
    bm = bmesh.new()
    hz = H - 0.065 * H
    neck = (0, 0, 0.855 * H)
    sh = 0.82 * H
    hip = 0.52 * H
    swx = 0.115 * H
    hpx = 0.055 * H
    head = Vector((0, 0, hz))
    face = Vector((0, 0.075 * H, hz))
    # legs
    if pose == "WALK":
        lk, la = (hpx, 0.07 * H, 0.28 * H), (hpx, 0.13 * H, 0.04 * H)
        rk, ra = (-hpx, -0.03 * H, 0.28 * H), (-hpx, -0.12 * H, 0.06 * H)
    else:
        lk, la = (hpx, 0.01 * H, 0.28 * H), (hpx * 1.1, 0, 0.04 * H)
        rk, ra = (-hpx, 0.01 * H, 0.28 * H), (-hpx * 1.1, 0, 0.04 * H)
    lh, rh = (hpx, 0, hip), (-hpx, 0, hip)
    # arms
    ls, rs = (swx, 0, sh), (-swx, 0, sh)
    if pose == "WALK":
        le, lw = (swx + 0.01 * H, -0.06 * H, 0.63 * H), (swx + 0.01 * H, -0.09 * H, 0.47 * H)
        re, rw = (-swx - 0.01 * H, 0.06 * H, 0.63 * H), (-swx - 0.01 * H, 0.12 * H, 0.49 * H)
    elif pose == "LOOKUP":
        le, lw = (swx + 0.01 * H, 0, 0.63 * H), (swx + 0.015 * H, 0.01 * H, 0.47 * H)
        re, rw = (-swx - 0.02 * H, 0.10 * H, 0.95 * H), (-swx - 0.03 * H, 0.22 * H, 1.08 * H)
        head = Vector((0, -0.012 * H, hz))
        face = Vector((0, 0.06 * H, hz + 0.04 * H))
    elif pose == "ARMS_UP":
        le, lw = (swx + 0.05 * H, 0.02 * H, 0.98 * H), (swx + 0.03 * H, 0.03 * H, 1.15 * H)
        re, rw = (-swx - 0.05 * H, 0.02 * H, 0.98 * H), (-swx - 0.03 * H, 0.03 * H, 1.15 * H)
    else:
        le, lw = (swx + 0.012 * H, 0, 0.63 * H), (swx + 0.015 * H, 0.01 * H, 0.47 * H)
        re, rw = (-swx - 0.012 * H, 0, 0.63 * H), (-swx - 0.015 * H, 0.01 * H, 0.47 * H)
    _cap(bm, (0, 0, hip + 0.02 * H), (0, 0, sh - 0.03 * H), 0.075 * H, 1)  # torso
    _cap(bm, ls, rs, 0.04 * H, 1)
    _cap(bm, lh, rh, 0.06 * H, 1)
    for a, b, r in ((lh, lk, 0.034 * H), (lk, la, 0.025 * H), (rh, rk, 0.034 * H), (rk, ra, 0.025 * H),
                    (ls, le, 0.022 * H), (le, lw, 0.018 * H), (rs, re, 0.022 * H), (re, rw, 0.018 * H)):
        _cap(bm, a, b, r, 1)
    _cap(bm, neck, (0, 0, sh), 0.028 * H, 0)
    _sphere(bm, head, 0.062 * H, 0)
    me = bpy.data.meshes.new("lfsim_person")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me, face


def add_person(scene, collection, name, height, pose, clothes, location, facing):
    me, face = person_mesh(height, pose)
    me.materials.append(materials.flat("LFSim 皮肤", (0.36, 0.26, 0.2), 0.5))
    me.materials.append(materials.flat("LFSim 衣服 " + CLOTHES[clothes][0], CLOTHES[clothes][1], 0.7))
    ob = bpy.data.objects.new(name, me)
    ob[ROLE] = "PERSON"
    ob["lfsim_height"] = height
    ob["lfsim_face"] = tuple(face)
    collection.objects.link(ob)
    ob.location = location
    ob.rotation_euler = (0, 0, facing)
    fe = bpy.data.objects.new(name + " · 脸", None)
    fe.empty_display_type = 'PLAIN_AXES'
    fe.empty_display_size = 0.08
    fe[ROLE] = "FACE"
    collection.objects.link(fe)
    fe.parent = ob
    fe.location = face
    return ob


def _facing_to(src, dst):
    d = Vector(dst) - Vector(src)
    return math.atan2(-d.x, d.y)


def _coll(scene, name):
    from .colls import scene_coll
    return scene_coll(scene, name)


class LFSIM_OT_add_person(bpy.types.Operator):
    bl_idname = "lfsim.add_person"
    bl_label = "添加人物"
    bl_description = "加一个真实身高的人，然后鼠标移到地面上点一下放下 (右键留在 3D 游标处)"
    bl_options = {'REGISTER', 'UNDO'}

    height: FloatProperty(name="身高 (m)", default=1.70, min=0.5, max=2.3)
    pose: EnumProperty(name="姿势", items=POSES, default="STAND")
    clothes: EnumProperty(name="衣服", items=[(k, v[0], "") for k, v in CLOTHES.items()], default="MID")
    name: bpy.props.StringProperty(name="名字", default="人物")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scene = context.scene
        loc = scene.cursor.location.copy()
        facing = 0.0
        if scene.camera is not None:
            facing = _facing_to(loc, scene.camera.matrix_world.translation)
        ob = add_person(scene, _coll(scene, "LFSim 人物"), self.name, self.height, self.pose,
                        self.clothes, loc, facing)
        for o in _colls_selected(context):
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        place_by_click(ob)
        return {'FINISHED'}


class LFSIM_OT_place_click(bpy.types.Operator):
    """Move an object with the mouse over the ground; left click places it, right click / Esc leaves it where it was"""
    bl_idname = "lfsim.place_click"
    bl_label = "点地面放下"
    bl_options = {'REGISTER', 'UNDO'}

    target: StringProperty()

    def invoke(self, context, event):
        ob = context.scene.objects.get(self.target)
        if ob is None or context.area is None or context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self._start = ob.location.copy()
        context.window_manager.modal_handler_add(self)
        context.area.header_text_set(i18n.tr("移动鼠标，在地面上点一下放下 · 右键 / Esc 留在原处"))
        return {'RUNNING_MODAL'}

    def _hit(self, context, event):
        from bpy_extras import view3d_utils
        from . import gravity
        region, rv3d = context.region, context.region_data
        if region is None or rv3d is None or region.type != 'WINDOW':
            return None
        co = (event.mouse_region_x, event.mouse_region_y)
        origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, co)
        direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, co)
        ob = context.scene.objects.get(self.target)
        skip = gravity._skip_set([ob]) if ob is not None else set()
        cache = {}
        dg = context.view_layer.depsgraph
        for _i in range(20):
            hit, loc, _n, _f, hob, _m = context.scene.ray_cast(dg, origin, direction)
            if not hit:
                return None
            hob = getattr(hob, "original", hob)
            if hob.name not in skip and gravity._is_surface(hob, cache):
                return loc
            origin = loc + direction * 0.001
        return None

    def _end(self, context):
        context.area.header_text_set(None)

    def modal(self, context, event):
        ob = context.scene.objects.get(self.target)
        if ob is None:
            self._end(context)
            return {'CANCELLED'}
        if event.type in {'RIGHTMOUSE', 'ESC'}:
            ob.location = self._start
            self._end(context)
            return {'CANCELLED'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN', 'TRACKPADZOOM'}:
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            p = self._hit(context, event)
            if p is not None:
                ob.location = p
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            p = self._hit(context, event)
            if p is not None:
                ob.location = p
            self._end(context)
            cam = context.scene.camera
            if cam is not None and ob.get(ROLE) == "PERSON":
                ob.rotation_euler.z = _facing_to(ob.location, cam.matrix_world.translation)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


def place_by_click(ob):
    """Start click-to-place for a just-added object (no-op without a 3D view)."""
    if bpy.app.background:
        return
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                with bpy.context.temp_override(window=win, area=area, region=region):
                    bpy.ops.lfsim.place_click('INVOKE_DEFAULT', target=ob.name)
                return


classes = (
    LFSIM_OT_place_click,
    LFSIM_OT_add_person,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
