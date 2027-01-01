# SPDX-License-Identifier: GPL-3.0-or-later
"""Gear operators and registration."""

import json
import math
import os
import bpy
from .. import refresh
from ... import i18n
from ..colls import ROLE, active as _colls_active, selected as _colls_selected
from bpy.props import EnumProperty, FloatProperty, StringProperty
from mathutils import Vector
from .catalog import db, face_items, gel_items, head_items, load_preset, modifier_items, reflector_items, stand_items, user_db_path
from .info import ROLE_NAMES, frame_check
from .lightprops import LFSimLightSettings, _on_modifier_change, _on_stand
from .output import calibrate, update_all_lights, update_light
from .placement import _track, lfsim_lights, light_parts, place, subject_point, track_target
from .rig import _mesh_from, reflector_material, build_stand, gear_collection, proxy_collection


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class LFSIM_OT_add_light(bpy.types.Operator):
    bl_idname = "lfsim.add_light"
    bl_label = "添加灯"
    bl_description = "Add a light from the gear database, aimed at the selected subject"
    bl_options = {'REGISTER', 'UNDO'}

    head: EnumProperty(name="灯头", items=head_items)
    modifier: EnumProperty(name="附件", items=modifier_items)
    stand: EnumProperty(name="灯架", items=stand_items, update=_on_stand)
    gel1: EnumProperty(name="色片", items=gel_items(), default="NONE")
    azimuth: FloatProperty(name="水平角 (°)", default=45.0, min=-180, max=180,
                           description="0 = from the camera, + = camera right, - = camera left")
    elevation: FloatProperty(name="高度角 (°)", default=25.0, min=-60, max=89)
    distance: FloatProperty(name="距离 (m)", default=1.5, min=0.2, max=50.0)
    power_stops: FloatProperty(name="功率 (档)", default=0.0, min=-10, max=0)
    cct: FloatProperty(name="色温 K", default=5600.0, min=1500, max=12000)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def execute(self, context):
        scene = context.scene
        target = _colls_active(context)
        if target is not None and target.get(ROLE) in {"LIGHT", "PROXY", "STAND", "REFLECTOR"}:
            target = None
        subj = subject_point(context, target)
        h = db()["heads"].get(self.head)
        if h is None:
            return {'CANCELLED'}
        n = len(lfsim_lights(scene)) + 1
        ld = bpy.data.lights.new("灯%d" % n, 'SPOT')
        load_preset(ld, self.head)
        ld.lfsim["_loading"] = 1
        ld.lfsim.preset = self.head
        if h.get("kind") != "flash":
            ld.lfsim.cct = min(max(self.cct, ld.lfsim.cct_min), ld.lfsim.cct_max) if ld.lfsim.cct_max > ld.lfsim.cct_min else ld.lfsim.cct
        del ld.lfsim["_loading"]
        ob = bpy.data.objects.new("灯%d · %s" % (n, h.get("name", self.head)), ld)
        ob[ROLE] = "LIGHT"
        gear_collection(scene).objects.link(ob)
        ob.location = place(context, subj, self.azimuth, self.elevation, self.distance)
        _track(ob, track_target(target), 'TRACK_NEGATIVE_Z')
        # setting the modifier triggers geometry, calibration and output
        ld.lfsim.modifier = self.modifier
        ld.lfsim.gel1 = self.gel1
        ld.lfsim.power_stops = self.power_stops
        ld.lfsim.stand = self.stand
        if not ld.lfsim.calib_key:
            _on_modifier_change(ld.lfsim, context)
        build_stand(ob, self.stand)
        for o in _colls_selected(context):
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class LFSIM_OT_recalibrate(bpy.types.Operator):
    bl_idname = "lfsim.recalibrate_lights"
    bl_label = "重新校准灯光"
    bl_description = "Re-measure every LFSim light's output after changing sizes by hand"

    def execute(self, context):
        for ob in lfsim_lights(context.scene):
            calibrate(ob.data)
            update_light(ob.data, context.scene)
        return {'FINISHED'}


class LFSIM_OT_add_reflector(bpy.types.Operator):
    bl_idname = "lfsim.add_reflector"
    bl_label = "添加反光板"
    bl_options = {'REGISTER', 'UNDO'}

    reflector: EnumProperty(name="反光板", items=reflector_items)
    face: EnumProperty(name="面", items=face_items)
    azimuth: FloatProperty(name="水平角 (°)", default=-60.0, min=-180, max=180,
                           description="0 = from the camera, + = camera right, - = camera left")
    elevation: FloatProperty(name="高度角 (°)", default=-15.0, min=-80, max=80)
    distance: FloatProperty(name="距离 (m)", default=0.9, min=0.2, max=10.0)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=340)

    def execute(self, context):
        scene = context.scene
        target = _colls_active(context)
        if target is not None and target.get(ROLE) in {"LIGHT", "PROXY", "STAND", "REFLECTOR"}:
            target = None
        subj = subject_point(context, target)
        r = db()["reflectors"][self.reflector]
        sx, sy = r["size_x"] / 2, r["size_y"] / 2
        if r.get("shape") == "DISK":
            n = 24
            verts = [(sx * math.cos(2 * math.pi * i / n), sy * math.sin(2 * math.pi * i / n), 0.0) for i in range(n)]
            faces = [tuple(range(n))]
        else:
            verts = [(-sx, -sy, 0), (sx, -sy, 0), (sx, sy, 0), (-sx, sy, 0)]
            faces = [(0, 1, 2, 3)]
        me = _mesh_from("lfsim_reflector", verts, faces)
        me.materials.append(reflector_material(self.face))
        ob = bpy.data.objects.new("反光板 · " + r["name"], me)
        ob[ROLE] = "REFLECTOR"
        ob["lfsim_reflector"] = self.reflector
        ob["lfsim_face"] = self.face
        gear_collection(scene).objects.link(ob)
        ob.location = place(context, subj, self.azimuth, self.elevation, self.distance)
        _track(ob, track_target(target), 'TRACK_Z')
        for o in _colls_selected(context):
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class LFSIM_OT_set_reflector_face(bpy.types.Operator):
    bl_idname = "lfsim.set_reflector_face"
    bl_label = "换面"
    bl_options = {'REGISTER', 'UNDO'}

    face: EnumProperty(name="面", items=face_items)

    def execute(self, context):
        ob = _colls_active(context)
        if ob is None or ob.get(ROLE) != "REFLECTOR":
            return {'CANCELLED'}
        ob.data.materials.clear()
        ob.data.materials.append(reflector_material(self.face))
        ob["lfsim_face"] = self.face
        return {'FINISHED'}


class LFSIM_OT_aim_reflector(bpy.types.Operator):
    bl_idname = "lfsim.aim_reflector"
    bl_label = "对准反射"
    bl_description = ("Turn the active reflector so it bounces the sun (or the chosen light) "
                      "onto the subject: its normal bisects the two directions")
    bl_options = {'REGISTER', 'UNDO'}

    source: StringProperty(name="光源", default="",
                           description="Light object name; empty = the LFSim sun")
    subject: StringProperty(name="被摄", default="")

    def execute(self, context):
        scene = context.scene
        ob = _colls_active(context)
        if ob is None or ob.get(ROLE) != "REFLECTOR":
            i18n.report(self, {'ERROR'}, "先选中反光板")
            return {'CANCELLED'}
        tgt = None
        for con in ob.constraints:
            if con.type == 'DAMPED_TRACK':
                tgt = con.target
        if self.subject:
            tgt = scene.objects.get(self.subject) or tgt
        if tgt is None:
            i18n.report(self, {'ERROR'}, "反光板没有对准的被摄对象")
            return {'CANCELLED'}
        p = ob.matrix_world.translation
        to_subj = (tgt.matrix_world.translation - p).normalized()
        src = scene.objects.get(self.source) if self.source else next(
            (o for o in scene.objects if o.get(ROLE) == "SUN"), None)
        if src is None:
            i18n.report(self, {'ERROR'}, "没有找到光源")
            return {'CANCELLED'}
        if src.type == 'LIGHT' and src.data.type == 'SUN':
            to_src = (src.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
        else:
            to_src = (src.matrix_world.translation - p).normalized()
        nrm = (to_subj + to_src)
        if nrm.length < 1e-6:
            return {'CANCELLED'}
        for con in list(ob.constraints):
            if con.type == 'DAMPED_TRACK':
                ob.constraints.remove(con)
        ob.rotation_mode = 'QUATERNION'
        ob.rotation_quaternion = nrm.normalized().to_track_quat('Z', 'Y')
        return {'FINISHED'}


class LFSIM_OT_frame_check(bpy.types.Operator):
    bl_idname = "lfsim.frame_check"
    bl_label = "入镜检查"
    bl_description = "Check whether lights, modifiers, stands or reflectors fall inside the (shifted/tilted) frame"

    def execute(self, context):
        hits = frame_check(context)
        context.scene["lfsim_frame_hits"] = ["%s (%s)" % (o, ROLE_NAMES.get(r, r)) for o, r in hits]
        if hits:
            i18n.report(self, {'WARNING'}, "入镜: " + ", ".join("%s(%s)" % (o, ROLE_NAMES.get(r, r)) for o, r in hits))
        else:
            i18n.report(self, {'INFO'}, "没有器材入镜")
        return {'FINISHED'}


class LFSIM_OT_open_gear_file(bpy.types.Operator):
    bl_idname = "lfsim.open_gear_file"
    bl_label = "编辑我的器材库"
    bl_description = "Create (if needed) and open user_gear.json, which adds to or overrides the built-in database"

    def execute(self, context):
        p = user_db_path()
        if not os.path.exists(p):
            template = {
                "_comment": "Add your own gear here. Same fields as the built-in gear_db.json. Entries with the same id override the built-in ones.",
                "heads": {}, "modifiers": {}, "reflectors": {}, "stands": {}}
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(template, fh, ensure_ascii=False, indent=2)
        bpy.ops.wm.path_open(filepath=os.path.dirname(p))
        i18n.report(self, {'INFO'}, p)
        return {'FINISHED'}


class LFSIM_OT_reload_gear(bpy.types.Operator):
    bl_idname = "lfsim.reload_gear"
    bl_label = "重新载入器材库"

    def execute(self, context):
        db(reload=True)
        update_all_lights(context.scene)
        return {'FINISHED'}


class LFSIM_OT_toggle_gear_render(bpy.types.Operator):
    bl_idname = "lfsim.toggle_gear_render"
    bl_label = "渲染中显示器材"
    bl_description = "Show or hide modifiers and stands in renders (to see what enters the frame)"

    def execute(self, context):
        coll = proxy_collection(context.scene)
        coll.hide_render = not coll.hide_render
        return {'FINISHED'}


class LFSIM_OT_light_select(bpy.types.Operator):
    bl_idname = "lfsim.light_select"
    bl_label = "选中这盏灯"
    bl_description = "Select this light (then G moves it, and its settings show below)"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None:
            return {'CANCELLED'}
        for o in _colls_selected(context):
            o.select_set(False)
        ob.hide_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class LFSIM_OT_light_delete(bpy.types.Operator):
    bl_idname = "lfsim.light_delete"
    bl_label = "删除这盏灯"
    bl_description = "Delete the light with its softbox/reflector model and its stand"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None or ob.type != 'LIGHT':
            return {'CANCELLED'}
        ld = ob.data
        for o in light_parts(ob):
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
        bpy.data.objects.remove(ob, do_unlink=True)
        if ld.users == 0:
            bpy.data.lights.remove(ld)
        refresh.exposure(context.scene)
        return {'FINISHED'}


classes = (
    LFSimLightSettings,
    LFSIM_OT_add_light,
    LFSIM_OT_recalibrate,
    LFSIM_OT_add_reflector,
    LFSIM_OT_set_reflector_face,
    LFSIM_OT_aim_reflector,
    LFSIM_OT_frame_check,
    LFSIM_OT_open_gear_file,
    LFSIM_OT_reload_gear,
    LFSIM_OT_toggle_gear_render,
    LFSIM_OT_light_select,
    LFSIM_OT_light_delete,
)


def register():
    db()
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Light.lfsim = bpy.props.PointerProperty(type=LFSimLightSettings)


def unregister():
    del bpy.types.Light.lfsim
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
