# SPDX-License-Identifier: GPL-3.0-or-later
"""A real location as a Gaussian splat (a phone or drone capture, .ply or .spz), using Blender 5.3's own
splat support, and a numbered sequence of them (a 4D capture) shown one frame at a time.

What a splat is and is not, for LFSim:
  * It is the look of the place as captured: right shapes, right colours, the light of capture day.
  * It does not take part in the light: LFSim's lights don't light it, it casts no shadow, it bounces
    nothing, and its brightness is not a measured luminance. So it is kept out of every meter reading,
    and the trust check says so. For light that bounces off the floor or a wall, put a plain surface
    there (the floor button does that for the floor).

The splat is never transformed in its data (Blender 5.3 does not turn the splats' rotations and colour
harmonics with Transform Geometry): levelling, scale and turn all live on the object."""
import math
import os
import re

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty
from mathutils import Matrix, Vector

from .. import i18n
from .colls import ROLE, scene_coll

ROLE_SPLAT = "SITE_SPLAT"
C0 = 0.28209479177387814          # degree-0 spherical harmonic: colour = 0.5 + C0 * f_dc
ORIG = "lfsim_orig:"


def is_splat(ob):
    return ob is not None and ob.get(ROLE) == ROLE_SPLAT


def splats(scene):
    return [o for o in scene.objects if is_splat(o)]


# ---------------------------------------------------------------- reading the points

def _positions(ob, limit=60000):
    import numpy as np
    pts = ob.data.points
    n = len(pts)
    arr = np.empty(n * 3, dtype=np.float32)
    ob.data.attributes["position"].data.foreach_get("vector", arr)
    arr = arr.reshape(n, 3)
    if n > limit:
        rng = np.random.default_rng(7)
        arr = arr[rng.choice(n, limit, replace=False)]
    return arr.astype(np.float64)


def find_planes(ob, count=3):
    """The largest flat parts of the capture (floor, walls), biggest first; each as
    {"n": normal, "c": centroid, "inliers": share}. Local coordinates of the splat's data."""
    import numpy as np
    P = _positions(ob)
    if len(P) < 50:
        return []
    diag = float(np.linalg.norm(P.max(0) - P.min(0)))
    tol = max(diag * 0.006, 1e-4)
    rng = np.random.default_rng(11)
    left = P
    out = []
    for _k in range(count):
        if len(left) < 50:
            break
        best = None
        for _i in range(300):
            a, b, c = left[rng.choice(len(left), 3, replace=False)]
            n = np.cross(b - a, c - a)
            ln = np.linalg.norm(n)
            if ln < 1e-12:
                continue
            n /= ln
            d = -n.dot(a)
            inl = np.abs(left @ n + d) < tol
            if best is None or inl.sum() > best.sum():
                best = inl
        if best is None or best.sum() < 30:
            break
        Q = left[best]
        c = Q.mean(0)
        # refine with a least-squares fit of the inliers
        u, s, vt = np.linalg.svd(Q - c, full_matrices=False)
        n = vt[2]
        # the side with more of the rest of the capture is "up" (things stand on a floor)
        side = (P - c) @ n
        far = np.abs(side) > tol * 3
        if far.any() and (side[far] < 0).sum() > (side[far] > 0).sum():
            n = -n
        out.append({"n": [float(x) for x in n], "c": [float(x) for x in c], "inliers": float(best.sum()) / len(P)})
        left = left[~best]
    # a floor is usually up along the file's Z or Y (COLMAP captures are Y-down): prefer those a little
    def score(p):
        n = p["n"]
        return p["inliers"] * (0.6 + 0.4 * max(abs(n[1]), abs(n[2])))
    out.sort(key=score, reverse=True)
    return out


# ---------------------------------------------------------------- placing

def _level_matrix(plane, flip):
    n = Vector(plane["n"]) * (-1 if flip else 1)
    q = n.rotation_difference(Vector((0, 0, 1)))
    return q.to_matrix().to_4x4() @ Matrix.Translation(-Vector(plane["c"]))


def apply(ob, _context=None):
    """Object matrix from the settings: anchor · turn · scale · level."""
    st = ob.lfsim_splat
    planes = ob.get("lfsim_planes")
    planes = [dict(p) for p in planes] if planes else []
    if planes:
        lvl = _level_matrix(planes[min(st.plane, len(planes) - 1)], st.flip)
    else:
        lvl = Matrix.Identity(4)
    ob.matrix_world = (Matrix.Translation(Vector(st.anchor)) @ Matrix.Rotation(math.radians(st.turn), 4, 'Z')
                       @ Matrix.Scale(st.scale, 4) @ lvl)


def _on_change(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object) and is_splat(ob):
        apply(ob)


def _on_brightness(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object) and is_splat(ob):
        set_brightness(ob, self.brightness)


def set_brightness(ob, stops):
    """Brighter or darker backdrop, in stops (the capture's brightness is arbitrary: match it by eye)."""
    import numpy as np
    d = ob.data
    g = 2.0 ** stops
    for a in list(d.attributes):
        name = a.name
        if not name.startswith("radiance:") or a.data_type not in {'FLOAT4', 'FLOAT_VECTOR', 'FLOAT_COLOR'}:
            continue
        width = 4 if a.data_type in {'FLOAT4', 'FLOAT_COLOR'} else 3
        key = "vector" if a.data_type != 'FLOAT_COLOR' else "color"
        n = len(a.data)
        keep = d.attributes.get(ORIG + name)
        if keep is None:
            keep = d.attributes.new(ORIG + name, a.data_type, a.domain)
            buf = np.empty(n * width, dtype=np.float32)
            a.data.foreach_get(key, buf)
            keep.data.foreach_set(key, buf)
            a = d.attributes[name]
        buf = np.empty(n * width, dtype=np.float32)
        keep.data.foreach_get(key, buf)
        v = buf.reshape(n, width)
        if name == "radiance:base":
            v[:, :3] = (g * (0.5 + C0 * v[:, :3]) - 0.5) / C0        # colour scales, not the coefficient
        else:
            v[:, :3] *= g                                           # higher harmonics have no offset
        a.data.foreach_set(key, v.reshape(-1))
    d.update_tag()


class LFSimSplat(bpy.types.PropertyGroup):
    plane: IntProperty(name="地面", min=0, max=2, update=_on_change,
                       description="Which flat part of the capture is the floor (the biggest first)")
    flip: BoolProperty(name="上下翻转", update=_on_change, description="The capture came in upside down")
    scale: FloatProperty(name="比例", default=1.0, min=1e-4, soft_max=100.0, update=_on_change,
                         description="Captures have no true size: set it from a length you know")
    turn: FloatProperty(name="转向", default=0.0, soft_min=-180, soft_max=180, update=_on_change,
                        description="Turn about the vertical, degrees (to match north)")
    anchor: bpy.props.FloatVectorProperty(name="位置", size=3, subtype='TRANSLATION', update=_on_change)
    brightness: FloatProperty(name="背景亮度", default=0.0, soft_min=-6, soft_max=6, step=10,
                              update=_on_brightness, description="Stops; only how the backdrop looks")
    frame: IntProperty(name="帧", default=0, min=0, description="Frame of a 4D capture (a numbered sequence)",
                       update=lambda self, ctx: set_frame(self.id_data, self.frame))


# ---------------------------------------------------------------- import, sequence, floor

def _read(path):
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".spz":
        bpy.ops.wm.spz_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    else:
        raise ValueError("泼溅要 .ply 或 .spz 文件")
    new = [o for o in bpy.data.objects if o not in before]
    pc = next((o for o in new if o.type == 'POINTCLOUD'), None)
    if pc is None:
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        raise ValueError("这不是高斯泼溅文件 (没有泼溅属性)")
    if "rotation" not in pc.data.attributes or not any(a.name.startswith("radiance:") for a in pc.data.attributes):
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        raise ValueError("这个 .ply 只是普通点云，不是高斯泼溅")
    for o in new:
        if o is not pc:
            bpy.data.objects.remove(o, do_unlink=True)
    return pc


def sequence_of(path):
    """Other numbered files next to this one (a 4D capture exported one .ply per frame), in order."""
    folder, name = os.path.split(path)
    m = re.match(r"^(.*?)(\d+)(\.(ply|spz))$", name, re.I)
    if not m:
        return [path]
    pre, ext = m.group(1), m.group(3).lower()
    pat = re.compile(r"^%s(\d+)%s$" % (re.escape(pre), re.escape(ext)), re.I)
    frames = sorted(((int(pat.match(f).group(1)), f) for f in os.listdir(folder or ".") if pat.match(f)))
    return [os.path.join(folder, f) for _i, f in frames] if len(frames) > 1 else [path]


def import_splat(scene, path, anchor=None):
    """Bring a capture in as the location's backdrop; level it on its floor at anchor (default: the 3D
    cursor). Returns the object."""
    path = os.path.abspath(bpy.path.abspath(path))
    ob = _read(path)
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    scene_coll(scene, "LFSim 场地").objects.link(ob)
    ob.name = "泼溅 · " + os.path.splitext(os.path.basename(path))[0]
    ob[ROLE] = ROLE_SPLAT
    seq = sequence_of(path)
    ob["lfsim_splat_files"] = seq
    ob["lfsim_splat_shown"] = path
    ob["lfsim_planes"] = find_planes(ob)
    st = ob.lfsim_splat
    st["frame"] = seq.index(path) if path in seq else 0
    st.anchor = anchor if anchor is not None else scene.cursor.location
    apply(ob)
    return ob


def set_frame(ob, i):
    """Show frame i of a 4D capture: the data is swapped, placement and brightness stay."""
    files = list(ob.get("lfsim_splat_files") or [])
    if not files or not is_splat(ob):
        return
    i = max(0, min(int(i), len(files) - 1))
    if ob.get("lfsim_splat_shown") == files[i]:
        return
    tmp = _read(files[i])
    old = ob.data
    ob.data = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True)
    if old.users == 0:
        bpy.data.pointclouds.remove(old)
    ob["lfsim_splat_shown"] = files[i]
    if abs(ob.lfsim_splat.brightness) > 1e-6:
        set_brightness(ob, ob.lfsim_splat.brightness)


def add_floor(scene, ob, reflectance=0.2):
    """A plain matte floor where the capture's floor is: it bounces LFSim's light and the sun, people
    stand on it; the camera still sees the splat's floor."""
    import numpy as np
    planes = ob.get("lfsim_planes")
    if not planes:
        raise ValueError("这个泼溅里没找到平的地面")
    P = _positions(ob, 20000)
    mw = np.array(ob.matrix_world)
    W = P @ mw[:3, :3].T + mw[:3, 3]
    z0 = Vector(ob.lfsim_splat.anchor).z
    near = W[np.abs(W[:, 2] - z0) < max(0.05, 0.01 * ob.lfsim_splat.scale)]
    if len(near) < 10:
        near = W
    lo, hi = np.percentile(near[:, :2], 2, axis=0), np.percentile(near[:, :2], 98, axis=0)
    name = ob.name + " · 地面"
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    me = bpy.data.meshes.new(name)
    x0, y0, x1, y1 = float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])
    me.from_pydata([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new(name, me)
    scene_coll(scene, "LFSim 场地").objects.link(fl)
    mat = bpy.data.materials.get("LFSim 泼溅地面") or bpy.data.materials.new("LFSim 泼溅地面")
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None) if nt else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (reflectance, reflectance, reflectance, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
    mat.diffuse_color = (reflectance, reflectance, reflectance, 1.0)
    me.materials.append(mat)
    fl.visible_camera = False           # the camera sees the real floor in the splat
    fl["lfsim_splat_floor"] = ob.name
    return fl


# ---------------------------------------------------------------- operators

class LFSIM_OT_import_splat(bpy.types.Operator):
    bl_idname = "lfsim.import_splat"
    bl_label = "导入真实场地 (高斯泼溅)…"
    bl_description = ("Bring in a capture of the real place (.ply or .spz, Blender 5.3 splats) as the backdrop, "
                      "levelled on its floor at the 3D cursor. A numbered sequence is a 4D capture")
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.ply;*.spz", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        try:
            ob = import_splat(context.scene, self.filepath)
        except (ValueError, RuntimeError) as ex:
            i18n.report(self, {'ERROR'}, str(ex))
            return {'CANCELLED'}
        for o in context.view_layer.objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        n = len(ob.get("lfsim_splat_files") or [])
        i18n.report(self, {'INFO'}, ("导入了 %d 帧的 4D 场地" % n) if n > 1 else "导入了场地；不参与测光")
        return {'FINISHED'}


class LFSIM_OT_splat_floor(bpy.types.Operator):
    bl_idname = "lfsim.splat_floor"
    bl_label = "加一块会反光的地面"
    bl_description = ("A plain matte floor where the capture's floor is, so the light bounces off it and people "
                      "stand on it (the camera still sees the captured floor)")
    bl_options = {'REGISTER', 'UNDO'}

    reflectance: FloatProperty(name="反光率", default=0.2, min=0.02, max=0.9,
                               description="Share of light the real floor reflects: asphalt 0.1, concrete 0.25, "
                                           "light stone 0.4")

    def execute(self, context):
        ob = context.active_object
        if not is_splat(ob):
            i18n.report(self, {'ERROR'}, "先选中泼溅场地")
            return {'CANCELLED'}
        try:
            add_floor(context.scene, ob, self.reflectance)
        except ValueError as ex:
            i18n.report(self, {'ERROR'}, str(ex))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (LFSimSplat, LFSIM_OT_import_splat, LFSIM_OT_splat_floor)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.lfsim_splat = PointerProperty(type=LFSimSplat)


def unregister():
    del bpy.types.Object.lfsim_splat
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
