# SPDX-License-Identifier: GPL-3.0-or-later
"""Modifier and stand geometry in the scene."""

import math
import bpy
from ..colls import ROLE
from mathutils import Matrix
from .catalog import db, modifier


GEAR_COLLECTION = "LFSim 器材"


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def gear_collection(scene):
    from ..colls import scene_coll
    return scene_coll(scene, GEAR_COLLECTION)


def proxy_collection(scene):
    from ..colls import scene_coll
    coll = scene_coll(scene, "LFSim 器材模型", create=False)
    if coll is None:
        coll = scene_coll(scene, "LFSim 器材模型", parent=gear_collection(scene))
        coll.hide_render = True
    return coll


def _material(name, color, metallic=0.0, roughness=0.8):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs['Base Color'].default_value = (*color, 1.0)
        b.inputs['Metallic'].default_value = metallic
        b.inputs['Roughness'].default_value = roughness
    m.diffuse_color = (*color, 1.0)
    return m


def apply_modifier_geometry(ld):
    m = modifier(ld)
    h = db()["heads"].get(ld.lfsim.head, {})
    ls = ld.lfsim
    if m.get("proxy") == "none" and m.get("kind") == "spot" and ls.kind and ls.emit_w > 0.05:
        # a panel or tube with nothing in front: its own surface emits
        if ld.type != 'AREA':
            ld.type = 'AREA'
            ld = bpy.data.lights[ld.name]
            ls = ld.lfsim
        ld.shape = 'RECTANGLE'
        ld.size = ls.emit_w
        ld.size_y = max(ls.emit_h, 0.005)
        ld.spread = math.radians(min(180.0, max(ls.beam, 1.0)))
        return ld
    if m.get("kind") == "area":
        if ld.type != 'AREA':
            ld.type = 'AREA'
            ld = bpy.data.lights[ld.name]  # re-fetch: the RNA type changed
            ls = ld.lfsim
        ld.shape = m.get("shape", "SQUARE")
        ld.size = m.get("size_x", 0.6)
        ld.size_y = m.get("size_y", ld.size)
        ld.spread = math.radians(m.get("spread_deg", 180))
    else:
        if ld.type != 'SPOT':
            ld.type = 'SPOT'
            ld = bpy.data.lights[ld.name]
            ls = ld.lfsim
        own_beam = ls.beam if ls.kind else h.get("beam_deg", 60)
        beam = m.get("beam_deg", own_beam)
        ld.spot_size = math.radians(min(beam, 180.0))
        ld.spot_blend = 0.35
        own_size = ls.source_size if ls.kind else h.get("source_size_m", 0.1)
        ld.shadow_soft_size = (m.get("size_m", own_size)) / 2.0
    return ld


def _mesh_from(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _proxy_mesh(ld):
    """Mesh in light-local space. Light emits toward -Z; body is at +Z."""
    return proxy_mesh_for(modifier(ld))


def proxy_mesh_for(m):
    """The proxy mesh (verts, faces) for a modifier entry of the gear library."""
    p = m.get("proxy", "none")
    depth = m.get("depth_m", 0.15)
    verts, faces = [], []
    if p == "box":
        sx = m.get("size_x", 0.6) / 2
        sy = m.get("size_y", 0.6) / 2
        if m.get("shape") == "DISK":
            n = 8
            ring = [(sx * math.cos(2 * math.pi * i / n + math.pi / n),
                     sy * math.sin(2 * math.pi * i / n + math.pi / n)) for i in range(n)]
        else:
            ring = [(-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)]
        n = len(ring)
        verts = [(x, y, 0.0) for x, y in ring] + [(x * 0.18, y * 0.18, depth) for x, y in ring]
        faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        faces.append(tuple(range(2 * n - 1, n - 1, -1)))
    elif p in {"umbrella", "dish"}:
        r = m.get("size_x", 1.0) / 2
        rings, n = 4, 16
        for j in range(rings + 1):
            u = j / rings
            rr = r * math.cos(u * math.pi / 2) if p == "umbrella" else r * (1 - u * 0.85)
            z = depth * math.sin(u * math.pi / 2) if p == "umbrella" else depth * u
            for i in range(n):
                a = 2 * math.pi * i / n
                verts.append((rr * math.cos(a), rr * math.sin(a), z))
        for j in range(rings):
            for i in range(n):
                a0 = j * n + i
                a1 = j * n + (i + 1) % n
                faces.append((a0, a1, a1 + n, a0 + n))
        if p == "umbrella":
            verts.append((0, 0, 0.0))
            verts.append((0, 0, depth + 0.6))
    elif p == "cone":
        r = m.get("size_m", 0.18) / 2
        n = 16
        verts = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 0.0) for i in range(n)]
        verts += [(0.35 * r * math.cos(2 * math.pi * i / n), 0.35 * r * math.sin(2 * math.pi * i / n), depth) for i in range(n)]
        faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    # head body behind the modifier
    hb = 0.08
    base = len(verts)
    z0 = depth if p in {"box", "cone", "dish"} else 0.05
    cube = [(-hb, -hb, z0), (hb, -hb, z0), (hb, hb, z0), (-hb, hb, z0),
            (-hb, -hb, z0 + 0.2), (hb, -hb, z0 + 0.2), (hb, hb, z0 + 0.2), (-hb, hb, z0 + 0.2)]
    verts += cube
    faces += [tuple(base + i for i in f) for f in
              [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]]
    return verts, faces


def build_proxy(light_ob):
    scene = bpy.context.scene
    old = [o for o in light_ob.children if o.get(ROLE) == "PROXY"]
    for o in old:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)
    verts, faces = _proxy_mesh(light_ob.data)
    me = _mesh_from("lfsim_proxy", verts, faces)
    me.materials.append(_material("LFSim 器材", (0.05, 0.05, 0.05)))
    ob = bpy.data.objects.new(light_ob.name + " 附件", me)
    ob[ROLE] = "PROXY"
    proxy_collection(scene).objects.link(ob)
    ob.parent = light_ob
    ob.matrix_parent_inverse = Matrix()
    ob.visible_shadow = False
    ob.visible_diffuse = False
    ob.visible_glossy = False
    ob.visible_transmission = False
    return ob       # clicking it selects the light (gravity._redirect_selection)


def _driver_world(ob, path, index, target, ttype):
    fc = ob.driver_add(path, index)
    d = fc.driver
    d.type = 'AVERAGE'
    while d.variables:
        d.variables.remove(d.variables[0])
    v = d.variables.new()
    v.type = 'TRANSFORMS'
    v.targets[0].id = target
    v.targets[0].transform_type = ttype
    v.targets[0].transform_space = 'WORLD_SPACE'
    return fc


def build_stand(target_ob, stand_id):
    """Pole (scaled to the light height) and a tripod base, both driven by
    the light's world position. No Python drivers needed."""
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.get(ROLE) in {"STAND", "STAND_BASE"} and o.get("lfsim_owner") == target_ob.name:
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if me and me.users == 0:
                bpy.data.meshes.remove(me)
    st = db()["stands"].get(stand_id, {})
    if st.get("footprint_m", 1.0) <= 0.0:
        return None
    coll = proxy_collection(scene)
    mat = _material("LFSim 灯架", (0.02, 0.02, 0.02), 0.6, 0.4)
    n = 8
    r = 0.016
    verts = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)
             for z in (0.0, 1.0) for i in range(n)]
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    pole = bpy.data.objects.new(target_ob.name + " 灯架", _mesh_from("lfsim_pole", verts, faces))
    pole.data.materials.append(mat)
    fp = st.get("footprint_m", 1.0) / 2
    lv, lf = [], []
    for k in range(3):
        a = 2 * math.pi * k / 3
        tip = (fp * math.cos(a), fp * math.sin(a), 0.0)
        top = (0.0, 0.0, 0.55)
        side = (0.02 * -math.sin(a), 0.02 * math.cos(a), 0.0)
        b = len(lv)
        lv += [(tip[0] - side[0], tip[1] - side[1], 0.0), (tip[0] + side[0], tip[1] + side[1], 0.0),
               (top[0] + side[0], top[1] + side[1], top[2]), (top[0] - side[0], top[1] - side[1], top[2])]
        lf.append((b, b + 1, b + 2, b + 3))
    base = bpy.data.objects.new(target_ob.name + " 灯架脚", _mesh_from("lfsim_legs", lv, lf))
    base.data.materials.append(mat)
    for ob, role in ((pole, "STAND"), (base, "STAND_BASE")):
        ob[ROLE] = role
        ob["lfsim_owner"] = target_ob.name
        coll.objects.link(ob)
        _driver_world(ob, "location", 0, target_ob, 'LOC_X')
        _driver_world(ob, "location", 1, target_ob, 'LOC_Y')
    from .. import gravity
    bpy.context.view_layer.update()
    gravity.update_stands(scene, bpy.context.evaluated_depsgraph_get(), target_ob, {})
    return pole


def reflector_material(face_id):
    f = db()["reflector_faces"][face_id]
    col = tuple(c * f["albedo"] for c in f["color"])
    return _material("LFSim 反光板 " + f["name"], col, f["metallic"], f["roughness"])
