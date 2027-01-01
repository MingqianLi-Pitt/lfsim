# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a tiny white sensor with Cycles and read the irradiance back."""

import math
import os
import tempfile
import bpy
from .. import refresh
import numpy as np
from mathutils import Vector
from ...core import units
from ..renderstate import _RenderState


SENSOR_SIZE = 0.02


# ---------------------------------------------------------------------------
# Low level rendering helpers
# ---------------------------------------------------------------------------

def _tmp(name):
    return os.path.join(tempfile.gettempdir(), "lfsim_%s_%d.exr" % (name, os.getpid()))


def _load_exr(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    try:
        os.remove(path)
    except OSError:
        pass
    return buf.reshape(h, w, 4)


def _render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return _load_exr(path)


def _white_material():
    m = bpy.data.materials.get("LFSim Sensor")
    if m is None:
        m = bpy.data.materials.new("LFSim Sensor")
        m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.bl_idname != 'ShaderNodeOutputMaterial':
                nt.nodes.remove(n)
        d = nt.nodes.new('ShaderNodeBsdfDiffuse')
        d.inputs['Color'].default_value = (1, 1, 1, 1)
        d.inputs['Roughness'].default_value = 0.0
        out = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeOutputMaterial')
        nt.links.new(d.outputs[0], out.inputs['Surface'])
    return m


def _bake_material():
    m = bpy.data.materials.get("LFSim Sensor Bake")
    if m is None:
        m = bpy.data.materials.new("LFSim Sensor Bake")
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.type != 'OUTPUT_MATERIAL':
                nt.nodes.remove(n)
        d = nt.nodes.new('ShaderNodeBsdfDiffuse')
        d.inputs['Color'].default_value = (1, 1, 1, 1)
        d.inputs['Roughness'].default_value = 0.0
        nt.links.new(d.outputs[0], next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL').inputs['Surface'])
        t = nt.nodes.new('ShaderNodeTexImage')
        t.name = "LFSIM_BAKE_TARGET"
    return m


def irradiance_many(scene, specs, samples=256, hidden=(), rgb=False):
    """Irradiance (Blender W/m^2) at many points in ONE Cycles bake.

    specs: [(location, normal)]. Each becomes a small white square in one
    temporary mesh that nothing else can see; the diffuse light falling on it
    is baked into its own cell of a tiny float image (E = pi x baked value)."""
    if not specs:
        return []
    cell = 4
    n = len(specs)
    w, h = n * cell, cell
    half = SENSOR_SIZE / 2
    verts, faces, uvs = [], [], []
    for i, (loc, nor) in enumerate(specs):
        rot = Vector(nor).normalized().to_track_quat('Z', 'Y').to_matrix()
        b = len(verts)
        for x, y in ((-half, -half), (half, -half), (half, half), (-half, half)):
            verts.append(tuple(Vector(loc) + rot @ Vector((x, y, 0.0))))
        faces.append((b, b + 1, b + 2, b + 3))
        u0, u1 = (i * cell + 0.5) / w, ((i + 1) * cell - 0.5) / w
        v0, v1 = 0.5 / h, (cell - 0.5) / h
        uvs += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    me = bpy.data.meshes.new("lfsim_sensors")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new()
    for li, lp in enumerate(me.loops):
        uv.data[li].uv = uvs[lp.vertex_index]
    mat = _bake_material()
    me.materials.append(mat)
    img = bpy.data.images.new("lfsim_sensor_bake", w, h, float_buffer=True, alpha=False)
    tgt = mat.node_tree.nodes["LFSIM_BAKE_TARGET"]
    tgt.image = img
    mat.node_tree.nodes.active = tgt
    ob = bpy.data.objects.new("lfsim_sensors", me)
    scene.collection.objects.link(ob)
    for k in ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
              "visible_transmission", "visible_volume_scatter"):
        setattr(ob, k, False)
    restore = [(o, o.hide_render) for o in hidden]
    for o in hidden:
        o.hide_render = True
    ctx = bpy.context
    vl = ctx.view_layer
    sel = [o for o in vl.objects if o.select_get()]
    act = vl.objects.active
    try:
        if ctx.mode != 'OBJECT' and act is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        for o in sel:
            o.select_set(False)
        ob.select_set(True)
        vl.objects.active = ob
        with _RenderState(scene):
            scene.cycles.samples = samples
            bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=0,
                                use_clear=True, target='IMAGE_TEXTURES')
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)
    finally:
        for o, v in restore:
            o.hide_render = v
        ob.select_set(False)
        for o in sel:
            try:
                o.select_set(True)
            except Exception:
                pass
        vl.objects.active = act
        tgt.image = None
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me)
        bpy.data.images.remove(img)
    out = []
    for i in range(n):
        px = a[1:cell - 1, i * cell + 1:(i + 1) * cell - 1, :3].reshape(-1, 3).mean(0)
        e = math.pi * float(np.dot(px, units.LUMA))
        out.append((e, tuple(math.pi * float(c) for c in px)) if rgb else e)
    return out


def render_irradiance(scene, loc, normal, samples=256, hidden=()):
    """Irradiance (Blender W/m^2) on a small plane at loc facing normal."""
    return irradiance_many(scene, [(loc, normal)], samples, hidden)[0]


@refresh.provide_light_meter
def light_irradiance_per_watt(light_data, distance=1.0):
    """On-axis irradiance (W/m^2) at `distance` per watt of light energy.

    Spot and point lights are analytic (I = P / 4 pi). Area lights, whose
    on-axis intensity depends on size and spread in Cycles, are measured with
    a bake far away from the scene, with everything else and the sky hidden.
    (Same bake as the meter, so lights and meter readings agree.)"""
    if light_data.type in {'POINT', 'SPOT'}:
        return 1.0 / (4.0 * math.pi * distance * distance)
    if light_data.type == 'SUN':
        return 1.0
    from .. import gear
    key = (gear.geometry_key(light_data), round(distance, 3))
    if key in _CALIB_CACHE:
        return _CALIB_CACHE[key]
    scene = bpy.context.scene
    world = scene.world
    ld = light_data.copy()
    ld.energy = 100.0
    ld.use_temperature = False
    ld.color = (1, 1, 1)
    lo = bpy.data.objects.new("lfsim_calib_light", ld)
    far = Vector((0.0, 0.0, 50000.0))
    try:
        # 50 km above the site with no sky: nothing else reaches the meter, so the
        # scene does not need hiding (hiding every object forces a full re-sync)
        scene.world = None
        scene.collection.objects.link(lo)
        lo.location = far + Vector((0, 0, distance))
        e = irradiance_many(scene, [(far, Vector((0, 0, 1)))], 64)[0]
    finally:
        scene.world = world
        bpy.data.objects.remove(lo, do_unlink=True)
        bpy.data.lights.remove(ld)
    _CALIB_CACHE[key] = e / 100.0
    return _CALIB_CACHE[key]


_CALIB_CACHE = {}   # same modifier geometry → same calibration, measured once per session
