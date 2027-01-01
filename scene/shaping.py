# SPDX-License-Identifier: GPL-3.0-or-later
"""Light shaping: scrims (silk / diffusion), flags and negative fill, classic
portrait patterns, and an interactive orbit for lights and reflectors."""

import math

import bpy
from .colls import face_point as _face_point

from .. import i18n

from .colls import ROLE, active as _colls_active, selected as _colls_selected

from bpy.props import EnumProperty, FloatProperty
from mathutils import Vector

from . import gear


# transmission straight through, diffuse transmission, diffuse reflection.
# A 'full stop' silk passes about half the light, almost all of it scattered.
PANELS = {
    "SILK_FULL_120": ("柔光布 全档 120×120", 1.2, 1.2, 0.05, 0.45, 0.40, "LFSim 柔光布"),
    "SILK_HALF_120": ("柔光布 半档 120×120", 1.2, 1.2, 0.25, 0.45, 0.25, "LFSim 半档柔光布"),
    "SILK_FULL_180": ("柔光布 全档 180×180 (蝴蝶架)", 1.8, 1.8, 0.05, 0.45, 0.40, "LFSim 柔光布"),
    "SCRIM_5IN1_110": ("五合一 柔光面 110 (圆)", 1.1, 1.1, 0.08, 0.50, 0.35, "LFSim 柔光布"),
    "FLAG_60x90": ("黑旗 60×90", 0.6, 0.9, 0.0, 0.0, 0.03, "LFSim 黑旗"),
    "FLOPPY_120": ("黑旗 floppy 120×120 (负补光)", 1.2, 1.2, 0.0, 0.0, 0.03, "LFSim 黑旗"),
    "VFLAT_BLACK": ("黑色 V 板 120×240", 1.2, 2.4, 0.0, 0.0, 0.03, "LFSim 黑旗"),
    "VFLAT_WHITE": ("白色 V 板 120×240 (泡沫板)", 1.2, 2.4, 0.0, 0.0, 0.85, "LFSim 白泡沫板"),
}


def panel_items(self, context):
    return [(k, v[0], "") for k, v in PANELS.items()]


def panel_material(pid):
    label, _x, _y, t_dir, t_dif, refl, name = PANELS[pid]
    key = "%s %.2f/%.2f/%.2f" % (name, t_dir, t_dif, refl)
    mat = bpy.data.materials.get(key)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    parts = []
    if t_dir > 0:
        n = nt.nodes.new('ShaderNodeBsdfTransparent')
        n.inputs[0].default_value = (t_dir, t_dir, t_dir, 1)
        parts.append(n)
    if t_dif > 0:
        n = nt.nodes.new('ShaderNodeBsdfTranslucent')
        n.inputs[0].default_value = (t_dif, t_dif, t_dif, 1)
        parts.append(n)
    n = nt.nodes.new('ShaderNodeBsdfDiffuse')
    n.inputs[0].default_value = (refl, refl, refl, 1)
    parts.append(n)
    cur = parts[0]
    for p in parts[1:]:
        add = nt.nodes.new('ShaderNodeAddShader')
        nt.links.new(cur.outputs[0], add.inputs[0])
        nt.links.new(p.outputs[0], add.inputs[1])
        cur = add
    nt.links.new(cur.outputs[0], out.inputs['Surface'])
    v = 0.9 if t_dif > 0 else refl
    mat.diffuse_color = (v, v, v, 0.6 if t_dif > 0 else 1.0)
    return mat


def _panel_mesh(pid):
    label, sx, sy = PANELS[pid][:3]
    if pid.startswith("SCRIM_5IN1"):
        n = 24
        verts = [(sx / 2 * math.cos(2 * math.pi * i / n), sy / 2 * math.sin(2 * math.pi * i / n), 0.0)
                 for i in range(n)]
        faces = [tuple(range(n))]
    else:
        verts = [(-sx / 2, -sy / 2, 0), (sx / 2, -sy / 2, 0), (sx / 2, sy / 2, 0), (-sx / 2, sy / 2, 0)]
        faces = [(0, 1, 2, 3)]
    me = bpy.data.meshes.new("lfsim_panel")
    me.from_pydata(verts, [], faces)
    me.update()
    me.materials.append(panel_material(pid))
    return me


def light_subject(light_ob):
    for c in light_ob.constraints:
        if c.type == 'DAMPED_TRACK' and c.target is not None:
            return c.target
    return None


def _point_of(ob):
    if ob.get(ROLE) == "PERSON":
        return _face_point(ob)
    return ob.matrix_world.translation.copy()


def _aim_at(ob, point):
    d = point - ob.matrix_world.translation
    if d.length < 1e-6:
        return
    # panel normal is local +Z: point it at the target
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = d.to_track_quat('Z', 'Y')


class LFSIM_OT_add_panel(bpy.types.Operator):
    bl_idname = "lfsim.add_panel"
    bl_label = "添加柔光布 / 黑旗"
    bl_description = ("Add a silk, flag or V-flat. With a light selected it goes between the light "
                      "and its subject; otherwise it is placed around the selected subject")
    bl_options = {'REGISTER', 'UNDO'}

    panel: EnumProperty(name="类型", items=panel_items)
    gap: FloatProperty(name="离主体 (m)", default=0.8, min=0.1, max=10.0,
                       description="Distance from the subject (closer = softer through a silk)")
    azimuth: FloatProperty(name="水平角 (°)", default=-70.0, min=-180, max=180,
                           description="When no light is selected. 0 = camera side, + = camera right")
    elevation: FloatProperty(name="高度角 (°)", default=0.0, min=-60, max=89)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def execute(self, context):
        scene = context.scene
        act = _colls_active(context)
        me = _panel_mesh(self.panel)
        ob = bpy.data.objects.new(PANELS[self.panel][0], me)
        ob[ROLE] = "PANEL"
        ob["lfsim_panel"] = self.panel
        gear.gear_collection(scene).objects.link(ob)
        if act is not None and act.type == 'LIGHT' and light_subject(act) is not None:
            subj = _point_of(light_subject(act))
            lp = act.matrix_world.translation
            d = lp - subj
            dist = min(self.gap, d.length * 0.85)
            ob.location = subj + d.normalized() * dist
            _aim_at(ob, lp)
            ob["lfsim_panel_light"] = act.name
        else:
            target = act if act is not None and act.get(ROLE) not in {"LIGHT", "PROXY", "STAND",
                                                                      "REFLECTOR", "PANEL"} else None
            subj = gear.subject_point(context, target)
            ob.location = gear.place(context, subj, self.azimuth, self.elevation, self.gap)
            bpy.context.view_layer.update()
            _aim_at(ob, subj)
        for o in _colls_selected(context):
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Classic portrait patterns
# ---------------------------------------------------------------------------

PATTERNS = {
    # id: (label, azimuth from the face direction, elevation, description)
    "BUTTERFLY": ("蝴蝶光 / 派拉蒙", 0.0, 40.0, "Straight in front, high: butterfly shadow under the nose"),
    "LOOP": ("环形光", 35.0, 30.0, "Small loop shadow from the nose toward the cheek"),
    "REMBRANDT": ("伦勃朗光", 50.0, 40.0, "Triangle of light on the shadow cheek"),
    "SPLIT": ("侧光 / 分割光", 90.0, 5.0, "Half the face lit"),
    "RIM": ("轮廓光", 150.0, 25.0, "From behind: a rim on the hair and shoulder"),
    "CLAMSHELL_LOW": ("蚌壳光 (下方补)", 0.0, -25.0, "Low fill under a butterfly key"),
}


def _face_direction(person):
    d = person.matrix_world.to_3x3() @ Vector((0, 1, 0))
    d.z = 0
    return d.normalized() if d.length > 1e-6 else Vector((0, -1, 0))


def pattern_position(person, pattern, side, distance):
    label, az, el, _d = PATTERNS[pattern]
    f = _face_direction(person)
    a = math.radians(az) * (1 if side == 'RIGHT' else -1)
    # with the face toward the camera, rotating counter-clockwise (seen from above) moves the
    # light to picture right
    r = Vector((f.x * math.cos(a) - f.y * math.sin(a), f.x * math.sin(a) + f.y * math.cos(a), 0))
    e = math.radians(el)
    p = _point_of(person)
    return p + distance * Vector((r.x * math.cos(e), r.y * math.cos(e), math.sin(e)))


class LFSIM_OT_light_pattern(bpy.types.Operator):
    bl_idname = "lfsim.light_pattern"
    bl_label = "经典布光位置"
    bl_description = ("Move the active light to a classic portrait position relative to where its "
                      "subject's face points, keeping the distance")
    bl_options = {'REGISTER', 'UNDO'}

    pattern: EnumProperty(name="布光", items=[(k, v[0], v[3]) for k, v in PATTERNS.items()], default="LOOP")
    side: EnumProperty(name="方向", items=(("LEFT", "画面左", ""), ("RIGHT", "画面右", "")), default="LEFT")
    distance: FloatProperty(name="距离 (m)", default=0.0, min=0.0, max=30.0,
                            description="0 keeps the current distance")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def execute(self, context):
        ob = _colls_active(context)
        if ob is None or ob.get(ROLE) not in {"LIGHT", "REFLECTOR", "PANEL"}:
            i18n.report(self, {'ERROR'}, "先选中一盏 LFSim 灯 (或反光板)")
            return {'CANCELLED'}
        subj = light_subject(ob)
        person = subj
        while person is not None and person.get(ROLE) != "PERSON":
            person = person.parent
        if person is None:
            people = [o for o in context.scene.objects if o.get(ROLE) == "PERSON"]
            if not people:
                i18n.report(self, {'ERROR'}, "灯没有对准人物")
                return {'CANCELLED'}
            person = min(people, key=lambda o: (o.matrix_world.translation - ob.matrix_world.translation).length)
        dist = self.distance or (ob.matrix_world.translation - _point_of(person)).length
        ob.location = pattern_position(person, self.pattern, self.side, dist)
        if ob.get(ROLE) == "PANEL":
            context.view_layer.update()
            _aim_at(ob, _point_of(person))
        i18n.report(self, {'INFO'}, "%s，%s，%.1f m" % (PATTERNS[self.pattern][0],
                                                 "画面左" if self.side == 'LEFT' else "画面右", dist))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Orbit: drag a light around its subject
# ---------------------------------------------------------------------------

def spherical(center, p):
    d = p - center
    r = d.length
    az = math.degrees(math.atan2(d.y, d.x))
    el = math.degrees(math.asin(max(-1, min(1, d.z / r)))) if r > 0 else 0.0
    return az, el, r


def from_spherical(center, az, el, r):
    a, e = math.radians(az), math.radians(el)
    return center + r * Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))


class LFSIM_OT_orbit(bpy.types.Operator):
    bl_idname = "lfsim.orbit"
    bl_label = "绕主体拖动"
    bl_description = ("Drag the active light, reflector or panel around its subject: mouse left/right = "
                      "around, up/down = height, wheel = distance. Click to confirm, right-click to cancel")
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        ob = _colls_active(context)
        return ob is not None and ob.get(ROLE) in {"LIGHT", "REFLECTOR", "PANEL"}

    def _center(self, context, ob):
        s = light_subject(ob)
        if s is not None:
            return _point_of(s)
        return context.scene.cursor.location.copy()

    def invoke(self, context, event):
        ob = _colls_active(context)
        self.ob_name = ob.name
        self.c = self._center(context, ob)
        self.start = ob.location.copy()
        self.az, self.el, self.r = spherical(self.c, ob.matrix_world.translation)
        self.az0, self.el0, self.r0 = self.az, self.el, self.r
        self.mx, self.my = event.mouse_x, event.mouse_y
        context.window_manager.modal_handler_add(self)
        self._header(context)
        return {'RUNNING_MODAL'}

    def _header(self, context):
        if context.area:
            context.area.header_text_set("LFSim 绕主体: 水平 %.0f°  高度 %.0f°  距离 %.2f m   (左键确认, 右键取消, 滚轮距离)"
                                         % (self.az, self.el, self.r))

    def _apply(self, context):
        ob = bpy.data.objects[self.ob_name]
        ob.location = from_spherical(self.c, self.az, self.el, self.r)
        if ob.get(ROLE) == "PANEL":
            context.view_layer.update()
            _aim_at(ob, self.c)

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            k = 0.1 if event.shift else 0.4
            self.az = self.az0 - (event.mouse_x - self.mx) * k
            self.el = max(-80.0, min(89.0, self.el0 + (event.mouse_y - self.my) * k))
            self._apply(context)
        elif event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            f = 0.95 if event.type == 'WHEELUPMOUSE' else 1.05
            self.r = max(0.2, self.r * f)
            self._apply(context)
        elif event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS':
            if context.area:
                context.area.header_text_set(None)
            return {'FINISHED'}
        elif event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            bpy.data.objects[self.ob_name].location = self.start
            if context.area:
                context.area.header_text_set(None)
            return {'CANCELLED'}
        self._header(context)
        return {'RUNNING_MODAL'}


classes = (
    LFSIM_OT_add_panel,
    LFSIM_OT_light_pattern,
    LFSIM_OT_orbit,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
