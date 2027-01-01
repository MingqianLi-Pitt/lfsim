# SPDX-License-Identifier: GPL-3.0-or-later
"""Far environment, the way games light a scene from a baked probe.

Everything farther than R from the subject is rendered once into a 360°
image from the subject's position. For metering and final renders the far
objects then stop taking part in bounced light: rays from near objects that
would hit them read the image instead. They still cast sun shadows and the
camera still sees them as real geometry. Re-baked automatically when the
time, the weather, the subject position or the site changes."""

import math
import os
import tempfile

import bpy
from .colls import face_point as _face_point
from .colls import ROLE

from .. import i18n
from mathutils import Vector
from . import renderstate

IMAGE = "LFSim 远景"
SKIP_ROLES = {"PERSON", "METER", "FACE", "LIGHT", "REFLECTOR", "PANEL", "FLAG", "STAND", "STAND_BASE", "SUN",
              "HAZE"}
FLAGS = ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter")


def enabled(scene):
    rs = getattr(scene, "lfsim_real", None)
    return bool(rs is not None and rs.far_env)


def center(scene):
    for o in scene.objects:
        if o.get(ROLE) == "PERSON" and o.visible_get():
            return _face_point(o)
    for o in scene.objects:
        if o.get(ROLE) == "METER":
            return o.matrix_world.translation.copy()
    return scene.cursor.location.copy()


def _aabb_distance(ob, p):
    try:
        corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    except Exception:
        return 0.0
    lo = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    hi = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    d = Vector((max(lo.x - p.x, 0.0, p.x - hi.x), max(lo.y - p.y, 0.0, p.y - hi.y),
                max(lo.z - p.z, 0.0, p.z - hi.z)))
    return d.length


def _candidates(scene):
    for o in scene.objects:
        if o.type not in {'MESH', 'CURVE', 'CURVES'} or o.get(ROLE) in SKIP_ROLES:
            continue
        if o.get("lfsim_real_human") or (o.parent is not None and o.parent.get(ROLE) in SKIP_ROLES):
            continue
        if o.name.startswith("lfsim_"):
            continue
        yield o


def split(scene, c, radius):
    near, far = [], []
    for o in _candidates(scene):
        (far if _aabb_distance(o, c) > radius else near).append(o)
    return near, far


FRESH_M = 10.0   # the far environment only changes noticeably when the subject moves this far


def key(scene):
    sk = scene.lfsim_sky
    rs = scene.lfsim_real
    c = center(scene)
    return "|".join(str(v) for v in (sk.year, sk.month, sk.day, round(sk.hour, 2), sk.condition,
                                     round(sk.calibration, 3), sk.ground, sk.use_sun,
                                     round(c.x / FRESH_M), round(c.y / FRESH_M), round(c.z / FRESH_M),
                                     round(rs.far_radius, 1)))


def is_fresh(scene):
    return scene.get("lfsim_farenv_key") == key(scene) and bpy.data.images.get(IMAGE) is not None


# ---------------------------------------------------------------------------
# World nodes: camera rays see the sky, all other rays see the baked image
# ---------------------------------------------------------------------------

def ensure_world_nodes(world):
    nt = world.node_tree
    out = nt.nodes.get("LFSIM_OUT")
    if out is None or nt.nodes.get("FAR_MIX") is not None:
        return nt
    sky_bg = out.inputs['Surface'].links[0].from_node if out.inputs['Surface'].is_linked else None
    N = nt.nodes.new
    L = nt.links.new
    lp = N('ShaderNodeLightPath')
    off = N('ShaderNodeMath')
    off.operation = 'MAXIMUM'
    off.name = "FAR_OFF"
    off.inputs[1].default_value = 1.0
    L(lp.outputs['Is Camera Ray'], off.inputs[0])
    env = N('ShaderNodeTexEnvironment')
    env.name = "FAR_ENV"
    bg = N('ShaderNodeBackground')
    bg.name = "FAR_BG"
    L(env.outputs['Color'], bg.inputs['Color'])
    mix = N('ShaderNodeMixShader')
    mix.name = "FAR_MIX"
    L(off.outputs[0], mix.inputs[0])
    L(bg.outputs[0], mix.inputs[1])
    if sky_bg is not None:
        L(sky_bg.outputs[0], mix.inputs[2])
    L(mix.outputs[0], out.inputs['Surface'])
    return nt


def _set_world(scene, on):
    w = scene.world
    if w is None or w.node_tree is None or w.node_tree.nodes.get("LFSIM_OUT") is None:
        return
    nt = ensure_world_nodes(w)
    img = bpy.data.images.get(IMAGE)
    nt.nodes["FAR_ENV"].image = img
    nt.nodes["FAR_OFF"].inputs[1].default_value = 0.0 if (on and img is not None) else 1.0
    nt.nodes["FAR_BG"].inputs['Strength'].default_value = 1.0


def _set_far_flags(scene, far):
    """Far objects: seen by the camera and casting shadows, not lit by or lighting bounces."""
    farset = set(far)
    for o in _candidates(scene):
        saved = o.get("lfsim_far_flags")
        if o in farset:
            if saved is None:
                o["lfsim_far_flags"] = [int(getattr(o, k)) for k in FLAGS]
            for k in FLAGS:
                setattr(o, k, False)
        elif saved is not None:
            for k, v in zip(FLAGS, saved):
                setattr(o, k, bool(v))
            del o["lfsim_far_flags"]


def release(scene):
    """Back to plain geometry everywhere."""
    _set_far_flags(scene, [])
    _set_world(scene, False)


# ---------------------------------------------------------------------------
# Bake
# ---------------------------------------------------------------------------

def bake(scene, width=1024, samples=32):
    """Render the far environment from the subject into an equirectangular image."""
    from . import perf
    rs = scene.lfsim_real
    c = center(scene)
    release(scene)
    near, far = split(scene, c, rs.far_radius)
    hide = list(near)
    hide += [o for o in scene.objects if o.get(ROLE) in SKIP_ROLES - {"SUN"}]
    hide += [o for o in scene.objects if o.type == 'LIGHT' and o.get(ROLE) != "SUN"]
    hide += [o for o in scene.objects if o.get("lfsim_real_human") or
             (o.parent is not None and (o.parent.get("lfsim_real_human") or o.parent.get(ROLE) == "PERSON"))]
    saved = [(o, o.hide_render) for o in set(hide)]
    cd = bpy.data.cameras.new("lfsim_far_cam")
    cd.type = 'PANO'
    try:
        cd.panorama_type = 'EQUIRECTANGULAR'
    except Exception:
        cd.cycles.panorama_type = 'EQUIRECTANGULAR'
    co = bpy.data.objects.new("lfsim_far_cam", cd)
    scene.collection.objects.link(co)
    co.location = c
    co.rotation_euler = (math.radians(90.0), 0.0, math.radians(-90.0))
    path = os.path.join(tempfile.gettempdir(), "lfsim_far_%d.exr" % os.getpid())
    try:
        for o, _v in saved:
            o.hide_render = True
        with perf.timed(scene, "远景烘焙"), renderstate._RenderState(scene):
            scene.camera = co
            scene.render.resolution_x, scene.render.resolution_y = width, width // 2
            scene.cycles.samples = samples
            scene.cycles.use_denoising = True
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        for o, v in saved:
            o.hide_render = v
        bpy.data.objects.remove(co, do_unlink=True)
        bpy.data.cameras.remove(cd)
    old = bpy.data.images.get(IMAGE)
    if old is not None:
        bpy.data.images.remove(old)
    img = bpy.data.images.load(path, check_existing=False)
    img.name = IMAGE
    img.pack()
    try:
        os.remove(path)
    except OSError:
        pass
    scene["lfsim_farenv_key"] = key(scene)
    scene["lfsim_farenv_info"] = {"near": len(near), "far": len(far), "radius": rs.far_radius}
    apply(scene)
    return len(near), len(far)


def apply(scene):
    """Switch the far setup on or off to match the setting."""
    if not enabled(scene) or bpy.data.images.get(IMAGE) is None:
        release(scene)
        return
    _near, far = split(scene, center(scene), scene.lfsim_real.far_radius)
    _set_far_flags(scene, far)
    _set_world(scene, True)


def ensure(scene):
    """Before metering or a final render: bake if the image is missing or out of date."""
    if not enabled(scene):
        release(scene)
        return False
    if not is_fresh(scene):
        bake(scene)
        return True
    apply(scene)
    return False


class LFSIM_OT_far_env_bake(bpy.types.Operator):
    bl_idname = "lfsim.far_env_bake"
    bl_label = "烘焙远景"
    bl_description = ("把离人物 R 米以外的场景渲染成一张 360° 环境图；测光和出图时远处只从这张图取光，更快。"
                      "时间、天气或人物位置变了会自动重烘")
    bl_options = {'REGISTER'}

    def execute(self, context):
        scene = context.scene
        if not enabled(scene):
            scene.lfsim_real.far_env = True
        n, f = bake(scene)
        i18n.report(self, {'INFO'}, "远景已烘焙：近处 %d 个物体保留，远处 %d 个改从环境图取光" % (n, f))
        return {'FINISHED'}


classes = (
    LFSIM_OT_far_env_bake,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
