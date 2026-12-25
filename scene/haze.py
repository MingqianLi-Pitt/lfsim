# SPDX-License-Identifier: GPL-3.0-or-later
"""Fog machine / hazer: a box of even haze around the set, so light beams show
and the air takes some light and contrast, as on a real hazed set.

Density is given as visibility: the distance at which haze hides about 98% of
what is behind it (σ = 3.912 / visibility, the same rule as the outdoor haze).
Cycles scatters light in it (mostly forward, like real haze fluid), and the
meter's bake sees it too, so readings include what the haze takes."""

import bpy
from bpy.props import FloatProperty, FloatVectorProperty
from mathutils import Vector

from .. import i18n
from .colls import ROLE

ANISOTROPY = 0.6      # haze droplets scatter mostly forward: beams look bright from in front
MAT = "LFSim 造雾"


def _material(ob):
    mat = ob.active_material
    if mat is None or not mat.get("lfsim_haze"):
        mat = bpy.data.materials.new(MAT)
        mat["lfsim_haze"] = 1
        mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        vol = nt.nodes.new('ShaderNodeVolumePrincipled')
        vol.name = "HAZE"
        vol.inputs["Color"].default_value = (0.95, 0.95, 0.95, 1.0)
        vol.inputs["Absorption Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        vol.inputs["Anisotropy"].default_value = ANISOTROPY
        nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    return mat


def apply(ob):
    """Push the object's visibility into its haze density."""
    mat = _material(ob)
    vis = max(0.5, float(ob.lfsim_haze_vis))
    mat.node_tree.nodes["HAZE"].inputs["Density"].default_value = 3.912 / vis


def _on_vis(self, context):
    if self.get(ROLE) == "HAZE":
        apply(self)


def _on_size(self, context):
    if self.get(ROLE) == "HAZE":
        sx, sy, sz = self.lfsim_haze_size
        self.scale = (sx / 2.0, sy / 2.0, sz / 2.0)


def hazers(scene):
    return [o for o in scene.objects if o.get(ROLE) == "HAZE"]


def add_hazer(scene, center, size=(8.0, 8.0, 3.5), visibility=20.0, ground_z=None):
    """A box of haze, its floor on the ground under center."""
    from .colls import scene_coll
    import bmesh
    me = bpy.data.meshes.new("LFSim 造雾")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("造雾机", me)
    scene_coll(scene, "LFSim 器材").objects.link(ob)
    ob[ROLE] = "HAZE"
    ob.display_type = 'WIRE'          # solid view stays clear; the haze shows in renders and 看光
    ob.hide_select = False
    gz = center.z if ground_z is None else ground_z
    ob.location = Vector((center.x, center.y, gz + size[2] / 2.0))
    ob.lfsim_haze_size = size
    ob.lfsim_haze_vis = visibility
    apply(ob)
    return ob


class LFSIM_OT_add_hazer(bpy.types.Operator):
    """Fill the set with even haze so light beams show (like a hazer). Renders and metering get slower"""
    bl_idname = "lfsim.add_hazer"
    bl_label = "加造雾机"
    bl_options = {'REGISTER', 'UNDO'}

    visibility: FloatProperty(name="能见距离 (m)", default=20.0, min=0.5, max=500.0,
                              description="Light haze 30–50 m, visible beams 10–20 m, thick smoke 2–5 m")

    def execute(self, context):
        scene = context.scene
        ob = context.view_layer.objects.active
        from .colls import ROLE as R
        if ob is not None and ob.get(R) == "PERSON":
            c = ob.matrix_world.translation.copy()
        else:
            c = scene.cursor.location.copy()
        from . import gravity
        dg = context.evaluated_depsgraph_get()
        g = gravity.ground_z(scene, dg, c.x, c.y, c.z + 50.0, set())
        hz = add_hazer(scene, c, visibility=self.visibility, ground_z=g if g is not None else c.z)
        for o in context.view_layer.objects:
            o.select_set(False)
        hz.select_set(True)
        context.view_layer.objects.active = hz
        i18n.report(self, {'INFO'}, "加了造雾机：8×8×3.5 m，能见距离 %.0f m。出图和测光会慢一些" % self.visibility)
        return {'FINISHED'}


def draw(lay, ob):
    """Settings of a selected hazer (④)."""
    box = lay.box().column(align=True)
    box.label(text=ob.name + " · 造雾", icon='OUTLINER_OB_VOLUME')
    box.prop(ob, "lfsim_haze_vis")
    box.prop(ob, "lfsim_haze_size")
    box.label(text="薄雾 30–50 m · 看得见光束 10–20 m · 浓烟 2–5 m")
    box.label(text="雾只在渲染和「看光」里显示；测光会算进雾吃掉的光", icon='INFO')


classes = (LFSIM_OT_add_hazer,)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.lfsim_haze_vis = FloatProperty(
        name="能见距离 (m)", default=20.0, min=0.5, max=500.0, update=_on_vis,
        description="How far you can see through the haze; smaller = thicker")
    bpy.types.Object.lfsim_haze_size = FloatVectorProperty(
        name="范围 (m)", size=3, default=(8.0, 8.0, 3.5), min=0.5, max=200.0, update=_on_size,
        description="Width, depth and height of the hazed space")


def unregister():
    del bpy.types.Object.lfsim_haze_size
    del bpy.types.Object.lfsim_haze_vis
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
