# SPDX-License-Identifier: GPL-3.0-or-later
"""Realistic look: render quality presets, real materials and haze.

Materials keep a measured albedo (how much light they reflect), so
exposure predictions stay right; photo textures only add detail. The
detail comes from CC0 textures (Poly Haven, downloaded once into your
library folder) or, offline, from procedural noise. Buildings get windows
from their façade coordinates; glass reflects the sky."""

import json
import os
import urllib.request

import bpy

from .. import i18n
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from ..core import sun

UA = "LFSim Blender add-on"

# name: (texture id, target linear albedo RGB, roughness, tile metres, windows, resolution)
MATERIALS = {
    "LFSim 黄砖": ("brick_wall_001", (0.42, 0.31, 0.20), 0.85, 2.0, "brick", "1k"),
    "LFSim 黄砖 · 高度估计": ("brick_wall_001", (0.42, 0.31, 0.20), 0.85, 2.0, "brick", "1k"),
    "LFSim 石材": ("concrete_block_wall", (0.40, 0.38, 0.35), 0.8, 2.5, "brick", "1k"),
    "LFSim 玻璃幕墙": (None, (0.02, 0.022, 0.025), 0.05, 1.0, "curtain", "1k"),
    "LFSim 屋顶": ("bitumen", (0.12, 0.12, 0.12), 0.9, 3.0, None, "1k"),
    "LFSim 沥青": ("asphalt_01", (0.07, 0.07, 0.07), 0.75, 4.0, None, "2k"),
    "LFSim 步道": ("concrete_pavers_02", (0.30, 0.29, 0.27), 0.7, 2.0, None, "2k"),
    "LFSim 草坪 (冬)": ("grass_ground", (0.12, 0.12, 0.06), 0.95, 3.0, None, "2k"),
    "LFSim 地面": ("grass_ground", (0.12, 0.13, 0.08), 0.95, 3.0, None, "2k"),
    "LFSim 树干": ("bark_brown_01", (0.09, 0.07, 0.05), 0.9, 1.0, None, "1k"),
}


def tex_dir():
    from . import library
    d = os.path.join(library.lib_dir(), "textures")
    os.makedirs(d, exist_ok=True)
    return d


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def download_texture(tid, res="1k"):
    """Diffuse and roughness maps of a Poly Haven texture (CC0)."""
    d = os.path.join(tex_dir(), tid)
    os.makedirs(d, exist_ok=True)
    out = {}
    files = None
    for key, name in (("Diffuse", "diff"), ("Rough", "rough")):
        p = os.path.join(d, "%s_%s.jpg" % (name, res))
        if not os.path.exists(p):
            if files is None:
                files = _get_json("https://api.polyhaven.com/files/" + tid)
            entry = files.get(key, {}).get(res, {}).get("jpg") or files.get(key, {}).get("1k", {}).get("jpg")
            if not entry:
                continue
            req = urllib.request.Request(entry["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r, open(p + ".part", "wb") as fh:
                fh.write(r.read())
            os.replace(p + ".part", p)
        out[name] = p
    return out


def local_texture(tid, res="1k"):
    if not tid:
        return {}
    d = os.path.join(tex_dir(), tid)
    out = {}
    for name in ("diff", "rough"):
        for r in (res, "1k", "2k"):
            p = os.path.join(d, "%s_%s.jpg" % (name, r))
            if os.path.exists(p):
                out[name] = p
                break
    return out


def _image(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    return img


def mean_linear_luminance(img):
    """Mean scene-linear luminance of an sRGB image (sampled)."""
    import numpy as np
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)[::7, :3]
    lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    return float(max(1e-4, (lin @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)).mean()))


# ---------------------------------------------------------------------------
# Material builder
# ---------------------------------------------------------------------------


def build_material(mat, tid, albedo, rough, tile, windows, res, tex):
    """Rewrite the node tree of `mat`. tex: {"diff": path, "rough": path} or {}."""
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N, L = nt.nodes.new, nt.links.new
    out = N('ShaderNodeOutputMaterial')
    bsdf = N('ShaderNodeBsdfPrincipled')
    bsdf.name = "Principled BSDF"
    bsdf.inputs['Roughness'].default_value = rough
    tc = N('ShaderNodeTexCoord')
    mp = N('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1.0 / tile, 1.0 / tile, 1.0 / tile)
    L(tc.outputs['Object'], mp.inputs['Vector'])
    tint = N('ShaderNodeRGB')
    tint.name = "LFSIM_TINT"
    tint.outputs[0].default_value = (*albedo, 1.0)
    detail_amt = N('ShaderNodeValue')
    detail_amt.name = "LFSIM_DETAIL"
    detail_amt.outputs[0].default_value = 1.0
    # detail = luminance of the texture divided by its mean (≈1 on average)
    if tex.get("diff"):
        img = _image(tex["diff"])
        ti = N('ShaderNodeTexImage')
        ti.image = img
        ti.projection = 'BOX'
        ti.projection_blend = 0.25
        L(mp.outputs[0], ti.inputs['Vector'])
        bw = N('ShaderNodeRGBToBW')
        L(ti.outputs['Color'], bw.inputs[0])
        mean = mean_linear_luminance(img)
        detail = N('ShaderNodeMath')
        detail.operation = 'DIVIDE'
        detail.inputs[1].default_value = mean
        L(bw.outputs[0], detail.inputs[0])
        height_src = bw.outputs[0]
        mat["lfsim_texture"] = tid
    else:
        nz = N('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 6.0
        nz.inputs['Detail'].default_value = 8.0
        L(mp.outputs[0], nz.inputs['Vector'])
        detail = N('ShaderNodeMapRange')
        detail.inputs['From Min'].default_value = 0.3
        detail.inputs['From Max'].default_value = 0.7
        detail.inputs['To Min'].default_value = 0.8
        detail.inputs['To Max'].default_value = 1.2
        L(nz.outputs['Fac'], detail.inputs['Value'])
        height_src = nz.outputs['Fac']
        mat["lfsim_texture"] = ""
    # blend detail with 1 by LFSIM_DETAIL, then multiply the tint
    one_minus = N('ShaderNodeMath')
    one_minus.operation = 'SUBTRACT'
    one_minus.inputs[0].default_value = 1.0
    L(detail_amt.outputs[0], one_minus.inputs[1])
    mix_d = N('ShaderNodeMath')
    mix_d.operation = 'MULTIPLY_ADD'
    L(detail.outputs[0], mix_d.inputs[0])
    L(detail_amt.outputs[0], mix_d.inputs[1])
    L(one_minus.outputs[0], mix_d.inputs[2])
    col = N('ShaderNodeVectorMath')
    col.operation = 'SCALE'
    L(tint.outputs[0], col.inputs[0])
    L(mix_d.outputs[0], col.inputs['Scale'])
    clamp = N('ShaderNodeVectorMath')
    clamp.operation = 'MINIMUM'
    clamp.inputs[1].default_value = (0.95, 0.95, 0.95)
    L(col.outputs[0], clamp.inputs[0])
    L(clamp.outputs[0], bsdf.inputs['Base Color'])
    if tex.get("rough"):
        ri = N('ShaderNodeTexImage')
        ri.image = _image(tex["rough"], non_color=True)
        ri.projection = 'BOX'
        ri.projection_blend = 0.25
        L(mp.outputs[0], ri.inputs['Vector'])
        rr = N('ShaderNodeMapRange')
        rr.name = "LFSIM_ROUGH"
        rr.inputs['To Min'].default_value = max(0.02, rough - 0.25)
        rr.inputs['To Max'].default_value = min(1.0, rough + 0.1)
        L(ri.outputs['Color'], rr.inputs['Value'])
        L(rr.outputs['Result'], bsdf.inputs['Roughness'])
    bump = N('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    bump.inputs['Distance'].default_value = 0.02
    L(height_src, bump.inputs['Height'])
    L(bump.outputs['Normal'], bsdf.inputs['Normal'])
    surface = bsdf.outputs[0]
    if windows:
        surface = _add_windows(nt, surface, windows)
    L(surface, out.inputs['Surface'])
    mat["lfsim_real"] = 2
    mat["lfsim_albedo"] = list(albedo)


def _add_windows(nt, wall_shader, kind):
    """Windows from the façade UVs (u = metres along the wall, v = height)."""
    N, L = nt.nodes.new, nt.links.new
    uv = N('ShaderNodeUVMap')
    uv.uv_map = "lfsim_facade"
    sep = N('ShaderNodeSeparateXYZ')
    L(uv.outputs['UV'], sep.inputs[0])
    if kind == "curtain":
        bay, floor_h, x0, x1, y0, y1 = 1.5, 3.6, 0.04, 0.96, 0.05, 0.95
    else:
        bay, floor_h, x0, x1, y0, y1 = 3.0, 3.6, 0.22, 0.78, 0.30, 0.86

    def band(src, period, lo, hi):
        d = N('ShaderNodeMath'); d.operation = 'DIVIDE'; d.inputs[1].default_value = period
        L(src, d.inputs[0])
        f = N('ShaderNodeMath'); f.operation = 'FRACT'
        L(d.outputs[0], f.inputs[0])
        a = N('ShaderNodeMath'); a.operation = 'GREATER_THAN'; a.inputs[1].default_value = lo
        L(f.outputs[0], a.inputs[0])
        b = N('ShaderNodeMath'); b.operation = 'LESS_THAN'; b.inputs[1].default_value = hi
        L(f.outputs[0], b.inputs[0])
        m = N('ShaderNodeMath'); m.operation = 'MULTIPLY'
        L(a.outputs[0], m.inputs[0]); L(b.outputs[0], m.inputs[1])
        return m
    wx = band(sep.outputs['X'], bay, x0, x1)
    wy = band(sep.outputs['Y'], floor_h, y0, y1)
    above = N('ShaderNodeMath'); above.operation = 'GREATER_THAN'; above.inputs[1].default_value = 1.0
    L(sep.outputs['Y'], above.inputs[0])
    m1 = N('ShaderNodeMath'); m1.operation = 'MULTIPLY'
    L(wx.outputs[0], m1.inputs[0]); L(wy.outputs[0], m1.inputs[1])
    mask = N('ShaderNodeMath'); mask.operation = 'MULTIPLY'; mask.name = "LFSIM_WINDOWS"
    L(m1.outputs[0], mask.inputs[0]); L(above.outputs[0], mask.inputs[1])
    glass = N('ShaderNodeBsdfPrincipled')
    glass.inputs['Base Color'].default_value = (0.015, 0.017, 0.02, 1.0)
    glass.inputs['Roughness'].default_value = 0.03
    glass.inputs['IOR'].default_value = 1.52
    if kind == "curtain":
        frame = N('ShaderNodeBsdfPrincipled')
        frame.inputs['Base Color'].default_value = (0.25, 0.26, 0.27, 1.0)
        frame.inputs['Metallic'].default_value = 0.8
        frame.inputs['Roughness'].default_value = 0.35
        wall_shader = frame.outputs[0]
    mix = N('ShaderNodeMixShader')
    L(mask.outputs[0], mix.inputs['Fac'])
    L(wall_shader, mix.inputs[1])
    L(glass.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def build_special(name, mat):
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    if b is None:
        return
    if name == "LFSim 冬季树冠 (落叶)":
        # bare branches: a sparse, dark, partly see-through crown
        for n in list(nt.nodes):
            if n not in (b,) and n.bl_idname != 'ShaderNodeOutputMaterial':
                nt.nodes.remove(n)
        N, L = nt.nodes.new, nt.links.new
        b.inputs['Base Color'].default_value = (0.08, 0.06, 0.045, 1.0)
        b.inputs['Roughness'].default_value = 0.9
        vor = N('ShaderNodeTexVoronoi')
        vor.feature = 'DISTANCE_TO_EDGE'
        vor.inputs['Scale'].default_value = 4.0
        tc = N('ShaderNodeTexCoord')
        L(tc.outputs['Object'], vor.inputs['Vector'])
        th = N('ShaderNodeMath'); th.operation = 'LESS_THAN'; th.inputs[1].default_value = 0.035
        L(vor.outputs['Distance'], th.inputs[0])
        L(th.outputs[0], b.inputs['Alpha'])
        mat.diffuse_color = (0.1, 0.08, 0.06, 0.4)
    elif name == "LFSim 不锈钢":
        b.inputs['Base Color'].default_value = (0.62, 0.62, 0.64, 1.0)
        b.inputs['Metallic'].default_value = 1.0
        b.inputs['Roughness'].default_value = 0.32
    elif name == "LFSim 皮肤":
        b.inputs['Base Color'].default_value = (0.36, 0.26, 0.20, 1.0)
        b.inputs['Roughness'].default_value = 0.45
        for k, v in (('Subsurface Weight', 0.25), ('Subsurface Scale', 0.01)):
            if k in b.inputs:
                b.inputs[k].default_value = v
    elif name.startswith("LFSim 衣服"):
        b.inputs['Roughness'].default_value = 0.8
        for k, v in (('Sheen Weight', 0.4), ('Sheen Roughness', 0.4)):
            if k in b.inputs:
                b.inputs[k].default_value = v
    mat["lfsim_real"] = 2


def upgrade_materials(scene, download=True, report=None):
    """Make every LFSim material realistic. Returns (done, downloaded, failed)."""
    done, got, failed = 0, 0, []
    for name, (tid, albedo, rough, tile, windows, res) in MATERIALS.items():
        mat = bpy.data.materials.get(name)
        if mat is None:
            continue
        tex = local_texture(tid, res)
        if download and tid and not tex.get("diff") and getattr(bpy.app, "online_access", True):
            try:
                tex = download_texture(tid, res)
                got += 1
            except Exception as ex:
                failed.append("%s (%s)" % (tid, ex))
        if name == "LFSim 地面":
            g = scene.lfsim_sky.ground
            albedo = sun.GROUNDS[g][2]
        build_material(mat, tid, albedo, rough, tile, windows, res, tex)
        if name == "LFSim 黄砖 · 高度估计":
            mat.diffuse_color = (0.55, 0.30, 0.22, 1.0)   # viewport hint only
        else:
            mat.diffuse_color = (*albedo, 1.0)
        done += 1
    for mat in bpy.data.materials:
        if mat.name in ("LFSim 冬季树冠 (落叶)", "LFSim 不锈钢", "LFSim 皮肤") or mat.name.startswith("LFSim 衣服"):
            build_special(mat.name, mat)
            done += 1
    sync_ground(scene)
    return done, got, failed


def sync_ground(scene):
    """Ground colour follows the sky panel's ground choice (grass, asphalt, snow)."""
    mat = bpy.data.materials.get("LFSim 地面")
    if mat is None or mat.node_tree is None:
        return
    t = mat.node_tree.nodes.get("LFSIM_TINT")
    d = mat.node_tree.nodes.get("LFSIM_DETAIL")
    g = scene.lfsim_sky.ground
    if t is not None:
        t.outputs[0].default_value = (*sun.GROUNDS[g][2], 1.0)
    if d is not None:
        d.outputs[0].default_value = 0.15 if g == "SNOW" else 1.0
    wet = scene.lfsim_real.wet
    for name in ("LFSim 沥青", "LFSim 步道", "LFSim 地面", "LFSim 草坪 (冬)"):
        m = bpy.data.materials.get(name)
        if m is None or m.node_tree is None:
            continue
        r = m.node_tree.nodes.get("LFSIM_ROUGH")
        b = m.node_tree.nodes.get("Principled BSDF")
        base = MATERIALS[name][2]
        if r is not None:
            r.inputs['To Min'].default_value = 0.08 if wet else max(0.02, base - 0.25)
            r.inputs['To Max'].default_value = 0.25 if wet else min(1.0, base + 0.1)
        elif b is not None and not b.inputs['Roughness'].is_linked:
            b.inputs['Roughness'].default_value = 0.15 if wet else base
        tn = m.node_tree.nodes.get("LFSIM_TINT")
        if tn is not None and name != "LFSim 地面":
            a = MATERIALS[name][1]
            k = 0.7 if wet else 1.0   # wet surfaces look darker
            tn.outputs[0].default_value = (a[0] * k, a[1] * k, a[2] * k, 1.0)


# ---------------------------------------------------------------------------
# Haze
# ---------------------------------------------------------------------------

def apply_haze(scene):
    """Haze as aerial perspective in the compositor (depth pass), not a volume:
    a volume makes every ray march through the air and is the slowest thing
    in the scene, for a few per cent of contrast at a few hundred metres."""
    rs = scene.lfsim_real
    # remove the volume box and world volume of earlier versions
    w = scene.world
    if w is not None and w.node_tree is not None:
        old = w.node_tree.nodes.get("LFSIM_HAZE")
        if old is not None:
            w.node_tree.nodes.remove(old)
    for o in list(scene.objects):
        if o.get("lfsim_role") == "HAZE":
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    if rs.haze:
        for vl in scene.view_layers:
            vl.use_pass_z = True
    from . import film
    film.update(scene)


# ---------------------------------------------------------------------------
# Quality
# ---------------------------------------------------------------------------

QUALITY = {
    # samples render, viewport, max bounces, diffuse, glossy, transmission, volume, transparent
    "FAST": (32, 16, 4, 2, 2, 4, 0, 8),
    "PREVIEW": (128, 48, 8, 3, 3, 8, 1, 12),
    "FINAL": (1024, 128, 12, 4, 4, 12, 2, 16),
}


def apply_quality(scene):
    q = QUALITY[scene.lfsim_real.quality]
    c = scene.cycles
    c.samples, c.preview_samples = q[0], q[1]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = q[2], q[3], q[4]
    c.transmission_bounces, c.volume_bounces, c.transparent_max_bounces = q[5], q[6], q[7]
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.01 if scene.lfsim_real.quality != "FINAL" else 0.005
    c.use_denoising = True
    c.use_preview_denoising = True
    try:
        dev = bpy.context.preferences.addons["cycles"].preferences.compute_device_type
    except Exception:
        dev = "NONE"
    den = 'OPTIX' if (c.device == 'GPU' and dev == 'OPTIX') else 'OPENIMAGEDENOISE'
    try:
        c.denoiser = den
        c.preview_denoiser = den
    except TypeError:
        pass
    try:
        c.preview_denoising_start_sample = 1
    except AttributeError:
        pass
    try:
        c.use_light_tree = True
    except AttributeError:
        pass


def _on_quality(self, context):
    apply_quality(context.scene)


def _on_haze(self, context):
    apply_haze(context.scene)


def _on_far(self, context):
    from . import farenv
    farenv.apply(context.scene)


def _on_wet(self, context):
    sync_ground(context.scene)


class LFSimRealSettings(bpy.types.PropertyGroup):
    quality: EnumProperty(name="画质", items=(
        ("FAST", "调整 (快)", "Few samples: for moving things around"),
        ("PREVIEW", "预览", "Good enough to judge light and exposure"),
        ("FINAL", "出图", "Many samples and bounces: final previews and plan images")),
        default="PREVIEW", update=_on_quality)
    haze: BoolProperty(name="空气 (薄雾)", default=False, update=_on_haze,
                       description="远处变淡的空气透视 (按深度在合成里加，不增加渲染时间)")
    visibility_km: FloatProperty(name="能见度 (km)", default=8.0, min=0.2, max=80.0, update=_on_haze,
                                 description="Typical: clear day 30+ km, hazy 5–10 km, mist 1 km")
    far_env: BoolProperty(name="远景烘焙", default=True, update=lambda s, c: _on_far(s, c),
                          description="远处的楼和地面先烘焙成环境图，测光和出图更快 (只影响反弹光，阴影和画面里的楼不变)")
    far_radius: FloatProperty(name="近处半径 (m)", default=60.0, min=15.0, max=400.0,
                              description="这个距离以内的物体保持完整计算")
    wet: BoolProperty(name="地面湿", default=False, update=_on_wet,
                      description="Wet paving and asphalt: darker and shinier (reflections)")


class LFSIM_OT_real_materials(bpy.types.Operator):
    bl_idname = "lfsim.real_materials"
    bl_label = "真实材质"
    bl_description = ("Realistic materials for site, people and sculpture: real albedo, photo texture detail "
                      "(CC0, downloaded once), windows with glass that reflects the sky")
    bl_options = {'REGISTER', 'UNDO'}

    download: BoolProperty(name="下载照片纹理 (Poly Haven, 免费)", default=True)

    def execute(self, context):
        done, got, failed = upgrade_materials(context.scene, self.download)
        msg = "%d 种材质已更新" % done
        if got:
            msg += "，下载了 %d 套纹理" % got
        if failed:
            msg += "；下载失败：%s（用程序纹理代替）" % "、".join(failed[:3])
        i18n.report(self, {'WARNING'} if failed else {'INFO'}, msg)
        return {'FINISHED'}


classes = (
    LFSimRealSettings,
    LFSIM_OT_real_materials,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_real = bpy.props.PointerProperty(type=LFSimRealSettings)


def unregister():
    del bpy.types.Scene.lfsim_real
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
