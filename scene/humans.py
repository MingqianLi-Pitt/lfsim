# SPDX-License-Identifier: GPL-3.0-or-later
"""Realistic people with MPFB (MakeHuman for Blender, GPL-3, from
extensions.blender.org) and the MakeHuman CC0 asset packs. The LFSim
person stays the controller (position, height, face point for metering);
the MPFB human is attached to it and the mannequin is hidden from the camera."""

import math
import os

import bpy

from .. import i18n
from bpy.props import EnumProperty
from mathutils import Matrix, Vector

from .colls import ROLE, active as _colls_active, selected as _colls_selected

MPFB = "bl_ext.user_default.mpfb"

AGES = (("young", "青年", ""), ("middleage", "中年", ""), ("old", "老年", ""))
ETHN = (("asian", "亚洲", ""), ("caucasian", "欧洲", ""), ("african", "非洲", ""))
HAIRS = (("bob01", "短发 波波 1", ""), ("bob02", "短发 波波 2", ""), ("long01", "长发", ""),
         ("ponytail01", "马尾", ""), ("braid01", "辫子", ""), ("short01", "短发 1", ""),
         ("short02", "短发 2", ""), ("short03", "短发 3", ""), ("short04", "短发 4", ""),
         ("afro01", "卷发", ""), ("NONE", "无", ""))
OUTFITS = {
    "FORMAL": ("深色正装", {"female": ["female_elegantsuit01", "shoes02"], "male": ["male_elegantsuit01", "shoes01"]}),
    "CASUAL": ("便装", {"female": ["female_casualsuit01", "shoes02"], "male": ["male_casualsuit01", "shoes03"]}),
}
AGE_MACRO = {"young": 0.5, "middleage": 0.78, "old": 0.95}


def mpfb_available():
    try:
        __import__(MPFB + ".services.humanservice")
        return True
    except Exception:
        return False


def _services():
    hs = __import__(MPFB + ".services.humanservice", fromlist=["HumanService"]).HumanService
    ts = __import__(MPFB + ".services.targetservice", fromlist=["TargetService"]).TargetService
    ls = __import__(MPFB + ".services.locationservice", fromlist=["LocationService"]).LocationService
    return hs, ts, ls


def _asset(data, sub, name, ext):
    p = os.path.join(data, sub, name, name + ext)
    return p if os.path.exists(p) else None


def _point_bone(pb, target):
    M = pb.matrix.copy()
    head = M.translation.copy()
    cur = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
    R = cur.rotation_difference(target.normalized()).to_matrix().to_4x4()
    pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ M
    bpy.context.view_layer.update()


def tint_material(mat, rgb, gain):
    """Keep a texture's detail but give it another colour (hair, clothes)."""
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF") if nt else None
    if b is None or not b.inputs['Base Color'].is_linked or nt.nodes.get("LFSIM_TINT_BW"):
        return False
    src = b.inputs['Base Color'].links[0].from_socket
    bw = nt.nodes.new('ShaderNodeRGBToBW')
    bw.name = "LFSIM_TINT_BW"
    nt.links.new(src, bw.inputs[0])
    g = nt.nodes.new('ShaderNodeMath')
    g.operation = 'MULTIPLY'
    g.inputs[1].default_value = gain
    nt.links.new(bw.outputs[0], g.inputs[0])
    col = nt.nodes.new('ShaderNodeVectorMath')
    col.operation = 'SCALE'
    col.inputs[0].default_value = rgb
    nt.links.new(g.outputs[0], col.inputs['Scale'])
    nt.links.new(col.outputs[0], b.inputs['Base Color'])
    return True


HAIR_COLOURS = {"asian": (0.035, 0.028, 0.022), "african": (0.03, 0.024, 0.02)}


def relax_arms(rig):
    """From MakeHuman's A-pose to arms hanging naturally."""
    for side in ("L", "R"):
        ua = rig.pose.bones.get("upperarm01." + side)
        la = rig.pose.bones.get("lowerarm01." + side)
        if ua is None:
            continue
        cur = (ua.matrix.to_3x3() @ Vector((0, 1, 0))).normalized()
        _point_bone(ua, Vector((cur.x * 0.34, cur.y * 0.34, -1.0)) + Vector((0, -0.12, 0)))
        if la is not None:
            cur = (la.matrix.to_3x3() @ Vector((0, 1, 0))).normalized()
            _point_bone(la, cur + Vector((0, -0.35, 0)))


def remove_real_human(person):
    for c in list(person.children):
        if c.get("lfsim_real_human"):
            for o in [c] + list(c.children_recursive):
                me = o.data if o.type == 'MESH' else None
                bpy.data.objects.remove(o, do_unlink=True)
                if me is not None and me.users == 0:
                    bpy.data.meshes.remove(me)
    for k in ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
              "visible_transmission", "visible_volume_scatter"):
        setattr(person, k, True)
    person.display_type = 'TEXTURED'
    if "lfsim_face_mannequin" in person:
        person["lfsim_face"] = person["lfsim_face_mannequin"]
        for c in person.children:
            if c.get(ROLE) == "FACE":
                c.location = Vector(person["lfsim_face"])


def make_real_human(person, gender="female", age="young", ethnicity="asian", hair="bob01", outfit="FORMAL"):
    hs, ts, ls = _services()
    data = ls.get_user_data()
    remove_real_human(person)
    height = float(person.get("lfsim_height", 1.7))
    macro = ts.get_default_macro_info_dict()
    w = {"asian": 0.05, "caucasian": 0.05, "african": 0.05}
    w[ethnicity] = 0.9
    macro.update({"gender": 0.0 if gender == "female" else 1.0, "age": AGE_MACRO[age], "race": w})
    bm = hs.create_human(macro_detail_dict=macro, feet_on_ground=True, scale=0.1)
    rig = hs.add_builtin_rig(bm, "default")
    skin = _asset(data, "skins", "%s_%s_%s" % (age, ethnicity, gender), ".mhmat")
    if skin:
        hs.set_character_skin(skin, bm, skin_type='ENHANCED_SSS')
    assets = [(os.path.join(data, "eyes", "high-poly", "high-poly.mhclo"), "Eyes"),
              (_asset(data, "eyebrows", "eyebrow001" if gender == "female" else "eyebrow006", ".mhclo"), "Eyebrows"),
              (_asset(data, "eyelashes", "eyelashes01", ".mhclo"), "Eyelashes")]
    if hair != "NONE":
        assets.append((_asset(data, "hair", hair, ".mhclo"), "Hair"))
    for c in OUTFITS[outfit][1][gender]:
        assets.append((_asset(data, "clothes", c, ".mhclo"), "Clothes"))
    for p, typ in assets:
        if p and os.path.exists(p):
            hs.add_mhclo_asset(p, bm, asset_type=typ, subdiv_levels=1, material_type='MAKESKIN')
    # natural hair colour; the formal outfit is tinted dark
    for o in rig.children_recursive:
        for m in (o.data.materials if o.type == 'MESH' else []):
            if m is None:
                continue
            if hair != "NONE" and o.name.endswith("." + hair) and ethnicity in HAIR_COLOURS:
                tint_material(m, HAIR_COLOURS[ethnicity], 2.2)
            elif outfit == "FORMAL" and any(o.name.endswith("." + c) for c in OUTFITS[outfit][1][gender][:1]):
                tint_material(m, (0.03, 0.03, 0.035), 2.0)
    # scale to the person's real height (body only, hair not counted)
    bpy.context.view_layer.update()
    body_h = bm.dimensions.z * bm.matrix_world.to_scale().z
    k = height / body_h if body_h > 0.5 else 1.0
    rig.scale = (k, k, k)
    # place: LFSim people face local +Y, MakeHuman faces -Y
    rig.matrix_world = person.matrix_world @ Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Scale(k, 4)
    bpy.context.view_layer.update()
    relax_arms(rig)
    # stand on the ground: the rig origin is not at the soles once scaled
    ground = _ground_under(person, rig)
    rig.matrix_world.translation.z += ground - _lowest_z(bm)
    bpy.context.view_layer.update()
    rig.parent = person
    rig.matrix_parent_inverse = person.matrix_world.inverted()
    rig["lfsim_real_human"] = True
    rig.name = person.name + " · 真人"
    bm.name = person.name + " · 身体"
    # keep everything in the person's collections
    for o in [rig] + list(rig.children_recursive):
        for coll in list(o.users_collection):
            coll.objects.unlink(o)
        for coll in person.users_collection:
            coll.objects.link(o)
    # the mannequin stays as the handle but is invisible to the camera and the light
    for kk in ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
               "visible_transmission", "visible_volume_scatter"):
        setattr(person, kk, False)
    person.display_type = 'WIRE'
    if "lfsim_face_mannequin" not in person:
        person["lfsim_face_mannequin"] = list(person.get("lfsim_face", (0, 0, 1.6)))
    person["lfsim_face"] = tuple(_face_point(person, rig, height))
    person["lfsim_face_real"] = list(person["lfsim_face"])
    for c in person.children:
        if c.get(ROLE) == "FACE":
            c.location = Vector(person["lfsim_face"])
    person["lfsim_look"] = "%s/%s/%s/%s/%s" % (gender, age, ethnicity, hair, outfit)
    _natural_skin(bm)
    # viewport stays light: subdivision only when rendering
    for o in [bm] + list(rig.children_recursive):
        for md in getattr(o, "modifiers", []):
            if md.type == 'SUBSURF':
                md.levels = 0
    for o in rig.children_recursive:
        if hair != "NONE" and o.type == 'MESH' and o.name.endswith("." + hair):
            for _pass in range(2):
                _tuck_fringe(person, rig, o)
    rig["lfsim_orig_mats"] = {o.name: [m.name if m else "" for m in o.data.materials]
                              for o in rig.children_recursive if o.type == 'MESH'}
    person["lfsim_look_mode"] = "REAL"
    bpy.context.view_layer.update()
    from . import meter
    meter.sync_person_meters(bpy.context.scene)
    return rig


def _lowest_z(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    z = min((ev.matrix_world @ v.co).z for v in me.vertices)
    ev.to_mesh_clear()
    return z


def _ground_under(person, rig):
    """Height of whatever she stands on (lawns sit a few cm above the terrain)."""
    base = person.matrix_world.translation
    own = {person, rig} | set(person.children_recursive) | set(rig.children_recursive)
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    origin = Vector((base.x, base.y, base.z + 1.0))
    for _i in range(20):
        hit, loc, _n, _f, ob, _m = sc.ray_cast(dg, origin, Vector((0, 0, -1)), distance=1.5)
        if not hit:
            break
        if ob in own or ob.type != 'MESH':
            origin = loc - Vector((0, 0, 0.001))
            continue
        if abs(loc.z - base.z) < 0.3:
            return loc.z
        break
    return base.z


def _face_point(person, rig, height):
    """Metering point on the face: between the eyes, on the skin, a little below eye level."""
    eyes = [rig.pose.bones.get(b) for b in ("eye.L", "eye.R")]
    if not all(eyes):
        return Vector((0.0, 0.09, 0.935 * height))
    mid = sum(((rig.matrix_world @ b.head) for b in eyes), Vector()) / 2
    loc = person.matrix_world.inverted() @ mid
    return Vector((0.0, loc.y + 0.035, loc.z - 0.03))


def _natural_skin(bm):
    """MakeHuman's enhanced skin reads waxy: rougher, less coat, a little more scattering."""
    for m in bm.data.materials:
        g = m.node_tree.nodes.get("Human.body") if m and m.node_tree else None
        if g is None or g.type != 'GROUP':
            continue
        lips = m.name.endswith("lips")
        vals = {"Roughness": 0.5 if lips else 0.58, "Clearcoat": 0.0 if not lips else 0.05,
                "SSS strength": 0.35, "Pore strength": 0.12}
        for k, v in vals.items():
            if k in g.inputs and not g.inputs[k].is_linked:
                g.inputs[k].default_value = v
        if lips and "colorMixInStrength" in g.inputs:
            g.inputs["colorMixIn"].default_value = (0.42, 0.24, 0.21, 1.0)
            g.inputs["colorMixInStrength"].default_value = 0.35


def _tuck_fringe(person, rig, hair):
    """Side-swept fringes (bob02) hang over one eye: tuck that hair aside so both eyes show."""
    fwd = (person.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
    side0 = (person.matrix_world.to_3x3() @ Vector((1, 0, 0))).normalized()
    M = hair.matrix_world
    Mi = M.inverted().to_3x3()
    centre = person.matrix_world.translation
    for b in ("eye.L", "eye.R"):
        pb = rig.pose.bones.get(b)
        if pb is None:
            continue
        e = rig.matrix_world @ pb.head
        covering = sum(1 for v in hair.data.vertices
                       if ((M @ v.co) - e).dot(fwd) > 0 and abs(((M @ v.co) - e).dot(side0)) < 0.03
                       and abs(((M @ v.co) - e).z) < 0.03)
        if covering < 6:
            continue
        side = side0 if (e - centre).dot(side0) > 0 else -side0
        for v in hair.data.vertices:
            d = (M @ v.co) - e
            if d.dot(fwd) < -0.005:
                continue
            r = ((d.dot(side) * 0.8) ** 2 + d.z ** 2) ** 0.5
            f = max(0.0, 1.0 - r / 0.075)
            if f <= 0.0:
                continue
            f = f * f * (3 - 2 * f)
            v.co += Mi @ (side * (0.055 * f) + Vector((0, 0, 0.02 * f)) - fwd * (0.004 * f))
    hair.data.update()


SKIN_ALBEDO = {"asian": (0.45, 0.30, 0.22), "caucasian": (0.55, 0.38, 0.30), "african": (0.17, 0.10, 0.075)}


def _sculpt_material(ethnicity):
    name = "LFSim 雕塑皮肤 · " + ethnicity
    m = bpy.data.materials.get(name)
    if m is None or not m.get("lfsim_sculpt"):
        m = m or bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if b is None:
            b = nt.nodes.new('ShaderNodeBsdfPrincipled')
            out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None) or nt.nodes.new('ShaderNodeOutputMaterial')
            nt.links.new(b.outputs[0], out.inputs[0])
        m["lfsim_sculpt"] = True
        b.inputs["Base Color"].default_value = SKIN_ALBEDO.get(ethnicity, SKIN_ALBEDO["asian"]) + (1.0,)
        b.inputs["Roughness"].default_value = 0.6
        b.inputs["Subsurface Weight"].default_value = 0.15
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        b.inputs["Subsurface Scale"].default_value = 0.01
        m.diffuse_color = b.inputs["Base Color"].default_value
    return m


def _real_parts(person):
    rig = next((c for c in person.children if c.get("lfsim_real_human")), None)
    if rig is None:
        return None, None, []
    parts = [o for o in rig.children_recursive if o.type == 'MESH']
    bm = next((o for o in parts if o.name.endswith("· 身体")), parts[0] if parts else None)
    return rig, bm, parts


LOOKS = (("MANNEQUIN", "木头人", "Simple mannequin: fastest"),
         ("SCULPT", "雕塑", "Real body shape, matte skin of true brightness, no uncanny face"),
         ("REAL", "真人", "Textured skin, hair and eyes"))


def set_look(person, mode):
    rig, bm, parts = _real_parts(person)
    if mode != "MANNEQUIN" and rig is None:
        look = str(person.get("lfsim_look", "female/young/asian/bob02/FORMAL")).split("/")
        rig = make_real_human(person, *look)
        rig, bm, parts = _real_parts(person)
    show_real = mode != "MANNEQUIN"
    for o in ([rig] + parts) if rig else []:
        o.hide_render = not show_real
        o.hide_viewport = not show_real
    for kk in ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
               "visible_transmission", "visible_volume_scatter"):
        setattr(person, kk, not show_real)
    person.display_type = 'WIRE' if show_real else 'TEXTURED'
    if rig is not None:
        orig = rig.get("lfsim_orig_mats", {})
        eth = str(person.get("lfsim_look", "//asian")).split("/")[2] if person.get("lfsim_look") else "asian"
        for o in parts:
            names = list(orig.get(o.name, []))
            is_skin = o == bm or "high-poly" in o.name
            small = any(t in o.name.lower() for t in ("eyelash", "eyebrow"))
            if mode == "SCULPT":
                if small:
                    o.hide_render = o.hide_viewport = True
                elif is_skin:
                    for i in range(len(o.data.materials)):
                        o.data.materials[i] = _sculpt_material(eth)
            else:
                for i, n in enumerate(names):
                    if i < len(o.data.materials) and n and n in bpy.data.materials:
                        o.data.materials[i] = bpy.data.materials[n]
        face = person.get("lfsim_face_real")
        if face is None:
            person["lfsim_face_real"] = list(person["lfsim_face"])
    if mode == "MANNEQUIN" and "lfsim_face_mannequin" in person:
        person["lfsim_face"] = person["lfsim_face_mannequin"]
    elif "lfsim_face_real" in person:
        person["lfsim_face"] = person["lfsim_face_real"]
    for c in person.children:
        if c.get(ROLE) == "FACE":
            c.location = Vector(person["lfsim_face"])
    person["lfsim_look_mode"] = mode
    bpy.context.view_layer.update()
    from . import meter
    meter.sync_person_meters(bpy.context.scene)


def _person_of(o):
    while o is not None and o.get(ROLE) != "PERSON":
        o = o.parent
    return o


class LFSIM_OT_look(bpy.types.Operator):
    bl_idname = "lfsim.person_look"
    bl_label = "人物外观"
    bl_description = "Switch the selected person(s), or every person if none is selected"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(items=LOOKS)

    def execute(self, context):
        people = []
        for o in _colls_selected(context):
            p = _person_of(o)
            if p is not None and p not in people:
                people.append(p)
        if not people:
            people = [o for o in context.scene.objects if o.get(ROLE) == "PERSON"]
        if self.mode != "MANNEQUIN" and not mpfb_available():
            i18n.report(self, {'ERROR'}, "雕塑和真人需要 MPFB 插件")
            return {'CANCELLED'}
        for p in people:
            set_look(p, self.mode)
        i18n.report(self, {'INFO'}, "%d 个人物 → %s" % (len(people), dict((k, n) for k, n, _ in LOOKS)[self.mode]))
        return {'FINISHED'}


class LFSIM_OT_real_human(bpy.types.Operator):
    bl_idname = "lfsim.real_human"
    bl_label = "换成真人模型"
    bl_description = ("Replace the selected mannequin(s) with a realistic human made by MPFB, at the same height "
                      "and position (the mannequin stays as an invisible handle)")
    bl_options = {'REGISTER', 'UNDO'}

    gender: EnumProperty(name="性别", items=(("female", "女", ""), ("male", "男", "")))
    age: EnumProperty(name="年龄", items=AGES)
    ethnicity: EnumProperty(name="长相", items=ETHN)
    hair: EnumProperty(name="发型", items=HAIRS, default="bob01")
    outfit: EnumProperty(name="衣服", items=[(k, v[0], "") for k, v in OUTFITS.items()])

    @classmethod
    def poll(cls, context):
        return mpfb_available()

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        people = []
        for o in _colls_selected(context) or [_colls_active(context)]:
            p = o
            while p is not None and p.get(ROLE) != "PERSON":
                p = p.parent
            if p is not None and p not in people:
                people.append(p)
        if not people:
            i18n.report(self, {'ERROR'}, "先选中人物")
            return {'CANCELLED'}
        for p in people:
            make_real_human(p, self.gender, self.age, self.ethnicity, self.hair, self.outfit)
        i18n.report(self, {'INFO'}, "%d 个人物换成了真人模型" % len(people))
        return {'FINISHED'}


class LFSIM_OT_mannequin(bpy.types.Operator):
    bl_idname = "lfsim.back_to_mannequin"
    bl_label = "换回木头人"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        n = 0
        for o in _colls_selected(context):
            p = o
            while p is not None and p.get(ROLE) != "PERSON":
                p = p.parent
            if p is not None:
                remove_real_human(p)
                n += 1
        i18n.report(self, {'INFO'}, "%d 个人物换回木头人" % n)
        return {'FINISHED'}


classes = (
    LFSIM_OT_real_human,
    LFSIM_OT_mannequin,
    LFSIM_OT_look,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
