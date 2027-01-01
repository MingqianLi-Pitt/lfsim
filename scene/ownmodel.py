# SPDX-License-Identifier: GPL-3.0-or-later
"""A person's own body model: a scan, an AI-made figure or any model file, put on an LFSim person.

Like the MPFB human, the model hangs under the LFSim person: the person stays the handle (position,
height, gravity, meters) and the mannequin becomes invisible to the camera and the light. The model is
scaled to the person's height, stands on the ground and gets a face point on its skin that follows the
head when the model has (or gets) a skeleton."""
import math
import os

import bpy
from mathutils import Matrix, Vector

from .colls import ROLE
from .humans import ground_under, lowest_z

TAG = "lfsim_real_human"          # what the rest of LFSim already treats as "the real body"
ROOT = "lfsim_own_model"
FACE = "lfsim_face_marker"
IMPORTERS = {".glb": "gltf", ".gltf": "gltf", ".fbx": "fbx", ".obj": "obj", ".ply": "ply", ".vrm": "gltf"}
# where the model faces in its own file; LFSim people face local +Y
FACING = (("NEG_Y", "-Y (glTF, FBX 常见)", "The model looks towards -Y, as most glTF/FBX files"),
          ("POS_Y", "+Y", ""), ("POS_X", "+X", ""), ("NEG_X", "-X", ""))
_TURN = {"NEG_Y": math.pi, "POS_Y": 0.0, "POS_X": math.pi / 2, "NEG_X": -math.pi / 2}
HIDE = ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
        "visible_transmission", "visible_volume_scatter")


def model_root(person):
    return next((c for c in person.children if c.get(ROOT)), None)


def model_meshes(root):
    return [o for o in root.children_recursive if o.type == 'MESH']


def model_armature(root):
    return next((o for o in [root] + list(root.children_recursive) if o.type == 'ARMATURE'), None)


def _import(path):
    """Import a model file; returns the new objects."""
    ext = os.path.splitext(path)[1].lower()
    kind = IMPORTERS.get(ext)
    if kind is None:
        raise ValueError("不支持的模型格式：%s (支持 %s)" % (ext, " ".join(sorted(IMPORTERS))))
    before = set(bpy.data.objects)
    if kind == "gltf":
        props = bpy.ops.import_scene.gltf.get_rna_type().properties.keys()
        kw = {"disable_bone_shape": True} if "disable_bone_shape" in props else {}
        bpy.ops.import_scene.gltf(filepath=path, **kw)
    elif kind == "fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif kind == "obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        bpy.ops.wm.ply_import(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    # bone display shapes the importer may add are not part of the body
    shapes = {pb.custom_shape for o in new if o.type == 'ARMATURE' for pb in o.pose.bones if pb.custom_shape}
    for o in list(new):
        if o in shapes:
            new.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)
    # SkinTokens' exporter leaves an empty helper node behind
    for o in list(new):
        if o.type == 'EMPTY' and o.name.startswith("glTF_not_exported"):
            for c in o.children:
                mw = c.matrix_world.copy()
                c.parent = None
                c.matrix_world = mw
            new.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)
    return new


def _world_bounds(obs):
    dg = bpy.context.evaluated_depsgraph_get()
    lo = Vector((1e9, 1e9, 1e9))
    hi = -lo
    for o in obs:
        ev = o.evaluated_get(dg)
        for c in ev.bound_box:
            p = ev.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def _tops(obs):
    """Top-level objects among obs (their parents are not in obs)."""
    s = set(obs)
    return [o for o in obs if o.parent not in s]


def attach(person, objects, facing="NEG_Y", name=None):
    """Put objects (a model already in the file) on the person. Returns the model's root Empty."""
    from .humans import remove_real_human
    remove_real_human(person)
    root = bpy.data.objects.new((name or person.name) + " · 自己的模型", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.2
    for coll in person.users_collection:
        coll.objects.link(root)
    meshes = [o for o in objects if o.type == 'MESH']
    if not meshes:
        raise ValueError("模型里没有网格")
    bpy.context.view_layer.update()
    lo, hi = _world_bounds(meshes)
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    root.matrix_world = Matrix.Translation(centre)
    for o in _tops(objects):
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    for o in objects:
        o[TAG] = True
        for coll in list(o.users_collection):
            coll.objects.unlink(o)
        for coll in person.users_collection:
            coll.objects.link(o)
    root[TAG] = True
    root[ROOT] = True
    root["lfsim_facing"] = facing
    bpy.context.view_layer.update()
    height = float(person.get("lfsim_height", 1.7))
    k = height / max(hi.z - lo.z, 1e-6)
    # face the person's way, stand at her feet at her height
    root.matrix_world = (Matrix.Translation(person.matrix_world.translation) @ person.matrix_world.to_quaternion()
                         .to_matrix().to_4x4() @ Matrix.Rotation(_TURN.get(facing, math.pi), 4, 'Z')
                         @ Matrix.Scale(k, 4))
    bpy.context.view_layer.update()
    ground = ground_under(person, root)
    root.matrix_world.translation.z += ground - min(lowest_z(m) for m in meshes)
    bpy.context.view_layer.update()
    root.parent = person
    root.matrix_parent_inverse = person.matrix_world.inverted()
    root["lfsim_orig_mats"] = {o.name: [m.name if m else "" for m in o.data.materials] for o in meshes}
    for kk in HIDE:
        setattr(person, kk, False)
    person.display_type = 'WIRE'
    if "lfsim_face_mannequin" not in person:
        person["lfsim_face_mannequin"] = list(person.get("lfsim_face", (0, 0, 1.6)))
    person["lfsim_look_mode"] = "REAL"
    place_face(person)
    return root


def attach_file(person, path, facing="NEG_Y"):
    objs = _import(path)
    return attach(person, objs, facing, os.path.splitext(os.path.basename(path))[0])


# ---------------------------------------------------------------- the head and the face

def head_bone(arm, eye_z=None):
    """The head bone of any skeleton: by name first (head, Head, J_Bip_C_Head, mixamorig:Head), else
    the bone of the upward chain that holds the eyes' height (UniRig's bones are just bone_0, bone_1…)."""
    bones = arm.data.bones
    named = [b for b in bones if "head" in b.name.lower()
             and not any(t in b.name.lower() for t in ("end", "top", "nub", "tip"))]
    if named:
        return min(named, key=lambda b: len(b.parent_recursive)).name
    if not bones:
        return None
    mw = arm.matrix_world

    def z(p):
        return (mw @ p).z

    roots = [b for b in bones if b.parent is None]
    b = max(roots, key=lambda r: z(r.tail_local))
    chain = [b]
    while b.children:
        b = max(b.children, key=lambda c: z(c.tail_local))
        if z(b.tail_local) < z(chain[-1].tail_local) - 1e-4:
            break
        chain.append(b)
    if eye_z is not None:
        for c in chain:
            if z(c.head_local) <= eye_z <= z(c.tail_local) + 1e-3:
                return c.name
        # eyes above the chain's end: the last bone that starts below them
        below = [c for c in chain if z(c.head_local) <= eye_z]
        if below:
            return below[-1].name
    return chain[-1].name


def _skin_point(person, meshes, z):
    """Front of the face at height z: cast from in front of the person back towards her axis."""
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    m = person.matrix_world
    fwd = (m.to_quaternion() @ Vector((0, 1, 0))).normalized()
    axis = m.translation.copy()
    target = Vector((axis.x, axis.y, z))
    origin = target + fwd * 1.5
    d = (target - origin).normalized()
    mesh_set = set(meshes)
    for _i in range(12):
        hit, loc, _n, _f, ob, _mx = sc.ray_cast(dg, origin, d, distance=3.0)
        if not hit:
            break
        if ob in mesh_set:
            return loc + fwd * 0.01
        origin = loc + d * 1e-3
    return target + fwd * 0.09


def place_face(person):
    """A small Empty on the face skin, at eye level, following the head bone if there is one; the person's
    face target points at it, so meters, light aim and focus follow the face."""
    root = model_root(person)
    if root is None:
        return None
    meshes = model_meshes(root)
    bpy.context.view_layer.update()
    lo, hi = _world_bounds(meshes)
    height = hi.z - lo.z
    eye_z = lo.z + 0.935 * height
    arm = model_armature(root)
    mk = next((c for c in root.children_recursive if c.get(FACE)), None)
    if mk is None:
        mk = bpy.data.objects.new(person.name + " · 脸部测光点", None)
        mk.empty_display_type = 'SPHERE'
        mk.empty_display_size = 0.03
        mk[FACE] = True
        mk[TAG] = True
        for coll in person.users_collection:
            coll.objects.link(mk)
    p = _skin_point(person, meshes, eye_z - 0.03 * height / 1.7)
    mk.parent = None
    mk.matrix_world = Matrix.Translation(p)
    bone = head_bone(arm, eye_z) if arm is not None else None
    if bone:
        mk.parent = arm
        mk.parent_type = 'BONE'
        mk.parent_bone = bone
    else:
        mk.parent = root
    mk.matrix_world = Matrix.Translation(p)       # keep it where it is, whatever the parent
    person.lfsim_face_target = mk
    person.lfsim_face_bone = ""
    person["lfsim_face_bone_used"] = bone or ""
    loc = person.matrix_world.inverted() @ p
    person["lfsim_face"] = tuple(loc)
    person["lfsim_face_real"] = list(loc)
    for c in person.children:
        if c.get(ROLE) == "FACE":
            c.location = loc
    bpy.context.view_layer.update()
    from . import meter
    meter.sync_person_meters(bpy.context.scene)
    return mk


def replace_model(person, new_objects):
    """Swap the model's objects for a rigged copy (same place: the copy was exported from here)."""
    root = model_root(person)
    if root is None:
        raise ValueError("这个人物没有自己的模型")
    keep_face = next((c for c in root.children_recursive if c.get(FACE)), None)
    for o in list(root.children_recursive):
        if o is keep_face:
            continue
        me = o.data if o.type == 'MESH' else None
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    for o in _tops(new_objects):
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    for o in new_objects:
        o[TAG] = True
        for coll in list(o.users_collection):
            coll.objects.unlink(o)
        for coll in person.users_collection:
            coll.objects.link(o)
    root["lfsim_orig_mats"] = {o.name: [m.name if m else "" for m in o.data.materials]
                               for o in model_meshes(root)}
    return place_face(person)


# ---------------------------------------------------------------- operators

class LFSIM_OT_own_model(bpy.types.Operator):
    bl_idname = "lfsim.own_model"
    bl_label = "换成自己的模型…"
    bl_description = ("Put a model file (a scan, an AI figure, .glb .gltf .fbx .obj .ply .vrm) on the selected person, "
                      "at her height and place; the mannequin stays as the invisible handle")
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.glb;*.gltf;*.fbx;*.obj;*.ply;*.vrm", options={'HIDDEN'})
    facing: bpy.props.EnumProperty(name="模型朝向", items=FACING, default="NEG_Y")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        from .humans import _person_of
        from .colls import active
        from .. import i18n
        person = _person_of(active(context))
        if person is None:
            i18n.report(self, {'ERROR'}, "先选一个人物")
            return {'CANCELLED'}
        try:
            attach_file(person, bpy.path.abspath(self.filepath), self.facing)
        except (ValueError, RuntimeError) as ex:
            i18n.report(self, {'ERROR'}, str(ex))
            return {'CANCELLED'}
        return {'FINISHED'}


class LFSIM_OT_own_model_turn(bpy.types.Operator):
    bl_idname = "lfsim.own_model_turn"
    bl_label = "模型转 90°"
    bl_description = "Turn the person's own model a quarter turn, if it came in facing the wrong way"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from .humans import _person_of
        from .colls import active
        person = _person_of(active(context))
        root = model_root(person) if person else None
        if root is None:
            return {'CANCELLED'}
        root.matrix_basis = root.matrix_basis @ Matrix.Rotation(math.pi / 2, 4, 'Z')
        place_face(person)
        return {'FINISHED'}


classes = (LFSIM_OT_own_model, LFSIM_OT_own_model_turn)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
