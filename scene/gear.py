# SPDX-License-Identifier: GPL-3.0-or-later
"""Gear database, light rigs (head + modifier + gels + stand), reflectors
and the in-frame check."""

import json
import math
import os

import bpy
from .colls import face_point as _face_point
from .. import paths
from . import refresh

from .. import i18n

from .colls import ROLE, active as _colls_active, selected as _colls_selected

from bpy.props import FloatVectorProperty, EnumProperty, FloatProperty, StringProperty
from mathutils import Matrix, Vector

from ..core import units, expocalc

DB_FILE = paths.data("gear_db.json")
GEAR_COLLECTION = "LFSim 器材"

_DB = None
_ENUM_CACHE = {}


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def user_db_path():
    try:
        d = bpy.utils.user_resource('CONFIG', path="lfsim", create=True)
    except Exception:
        d = paths.ROOT
    return os.path.join(d, "user_gear.json")


def db(reload=False):
    global _DB
    if _DB is None or reload:
        with open(DB_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        p = user_db_path()
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    user = json.load(fh)
                for sect, items in user.items():
                    if isinstance(items, dict) and not sect.startswith("_"):
                        data.setdefault(sect, {}).update(items)
            except Exception as ex:
                print("LFSim: could not read user gear file:", ex)
        _DB = data
        _ENUM_CACHE.clear()
    return _DB


def _enum(section, filt=None):
    key = (section, filt)
    if key not in _ENUM_CACHE:
        items = []
        for k, v in db()[section].items():
            if filt and not filt(v):
                continue
            label = v.get("name", k)
            items.append((k, label, ""))
        _ENUM_CACHE[key] = items or [("NONE", "-", "")]
    return _ENUM_CACHE[key]


def head_items(self, context):
    return _enum("heads")


def modifier_items(self, context):
    return _enum("modifiers")


def reflector_items(self, context):
    return _enum("reflectors")


def face_items(self, context):
    return _enum("reflector_faces")


def stand_items(self, context):
    return _enum("stands")


def gel_items():
    return [(k, v[0], "%+.0f mired, −%.2f 档" % (v[1], v[2])) for k, v in units.GELS.items()]


def head(light_data):
    return db()["heads"].get(light_data.lfsim.head)


def modifier(light_data):
    return db()["modifiers"].get(light_data.lfsim.modifier, db()["modifiers"]["none"])


def is_flash(light_data):
    ls = light_data.lfsim
    if ls.kind:
        return ls.kind == 'FLASH'
    h = head(light_data)
    return bool(h and h.get("kind") == "flash")


def light_name(light_data):
    ls = light_data.lfsim
    if ls.label:
        return ls.label
    h = head(light_data) or {}
    return h.get("name", ls.head)


FLASH_GN_PER_SQRT_WS = 3.6   # guide number (m, ISO 100, standard reflector) ≈ 3.6 × √Ws


def load_preset(ld, key):
    """Copy a preset's values into the light; they stay editable afterwards."""
    h = db()["heads"].get(key)
    if h is None:
        return
    ls = ld.lfsim
    ls["_loading"] = 1
    try:
        ls.head = key
        ls.label = h.get("name", key)
        ls.kind = 'FLASH' if h.get("kind") == "flash" else 'CONTINUOUS'
        if ls.kind == 'FLASH':
            ls.ws = float(h.get("ws", (h.get("gn_m", 30) / FLASH_GN_PER_SQRT_WS) ** 2))
            ls.gn = float(h.get("gn_eff_m", h.get("gn_m", FLASH_GN_PER_SQRT_WS * math.sqrt(ls.ws))))
        else:
            ls.watts = float(h.get("watts", 100))
            ls.lux_per_w = float(h.get("lux_per_w", h.get("lux_1m", 3000) / max(ls.watts, 1)))
            ls.lux_1m = float(h.get("lux_1m", ls.watts * ls.lux_per_w))
        ls.cct_min = float(h.get("cct_min", h.get("cct", 5600)))
        ls.cct_max = float(h.get("cct_max", h.get("cct", 5600)))
        ls.cct = float(h.get("cct", 5600))
        ls.beam = float(h.get("beam_deg", 55))
        ls.emit_w = float(h.get("emit_w", 0.0))
        ls.emit_h = float(h.get("emit_h", 0.0))
        ls.source_size = float(h.get("source_size_m", 0.1))
        ls.power_min = float(h.get("power_min_stops", -7))
        em = str(h.get("emitter", "led")).upper()
        ls.emitter = em if em in {e[0] for e in EMITTERS} else 'LED'
        bicolor = ls.kind == 'CONTINUOUS' and ls.cct_max > ls.cct_min and ls.emitter == 'LED'
        ls.warm_output = float(h.get("warm_output", 0.85 if bicolor else 1.0))
        ls.rgb_mode = 'CCT'
        ls.tint_gm = 0.0
    finally:
        del ls["_loading"]


# ---------------------------------------------------------------------------
# Light output
# ---------------------------------------------------------------------------

def gel_loss_and_mired(ls):
    loss = mired = 0.0
    for g in (ls.gel1, ls.gel2):
        if g != "NONE":
            loss += units.GELS[g][2]
            mired += units.GELS[g][1]
    return loss, mired


def reference_output(light_data, scene):
    """Full-power, ungelled output at 1 m on axis with this modifier.

    Returns ("lux", value) for continuous or ("lxs", value) for flash.
    """
    ls = light_data.lfsim
    h = head(light_data)
    m = modifier(light_data)
    c = scene.lfsim_exp.meter_c
    if ls.kind:
        loss = m.get("loss_stops", 0.0)
        if ls.measured_ref > 0.0:
            return ("lxs", ls.measured_ref ** 2 * c / 100.0) if ls.kind == 'FLASH' else ("lux", ls.measured_ref)
        if ls.kind == 'FLASH':
            return "lxs", ls.gn * ls.gn * c / 100.0 * 2.0 ** (-loss)
        return "lux", ls.lux_1m * 2.0 ** (-loss)
    if h is None:
        return "lux", 0.0
    mref = ls.measured_ref if ls.measured_ref > 0.0 else float(
        db().get("measured", {}).get("%s|%s" % (ls.head, ls.modifier), 0.0))
    if h.get("kind") == "flash":
        if mref > 0.0:
            return "lxs", mref ** 2 * c / 100.0
        if ls.measured_ref > 0.0:
            return "lxs", ls.measured_ref ** 2 * c / 100.0
        gn = h.get("gn_eff_m", h.get("gn_m", 30))
        return "lxs", gn * gn * c / 100.0 * 2.0 ** (-m.get("loss_stops", 0.0))
    if mref > 0.0:
        return "lux", mref
    return "lux", h.get("lux_1m", 1000.0) * 2.0 ** (-m.get("loss_stops", 0.0))


TUNGSTEN_K_PER_STOP = 0.1235   # filament: light ∝ V^3.4, colour temperature ∝ V^0.42 → K ∝ light^0.12


def effective_cct(ls):
    """Colour temperature the lamp really gives now, before gels (tungsten dims warmer)."""
    if ls.kind == 'CONTINUOUS' and ls.emitter == 'TUNGSTEN':
        return ls.cct * 2.0 ** (TUNGSTEN_K_PER_STOP * ls.power_stops)
    return ls.cct


def bicolour_factor(ls):
    """Output at this colour temperature relative to the coolest end (1 for single-colour lights)."""
    if ls.kind != 'CONTINUOUS' or ls.cct_max <= ls.cct_min or ls.emitter not in {'LED', 'RGB'}:
        return 1.0
    if ls.emitter == 'RGB' and ls.rgb_mode == 'COLOR':
        return 1.0
    m, m_cool, m_warm = 1e6 / ls.cct, 1e6 / ls.cct_max, 1e6 / ls.cct_min
    t = min(max((m - m_cool) / (m_warm - m_cool), 0.0), 1.0)
    return 1.0 + t * (ls.warm_output - 1.0)


def light_colour(ls):
    """(Blender light colour, use temperature, its luminance). Luminance < 1 means the light's colour
    itself takes light away (a saturated RGB colour), so it also lowers the reported output."""
    if ls.kind == 'CONTINUOUS' and ls.emitter == 'RGB' and ls.rgb_mode == 'COLOR':
        c = [max(0.0, float(x)) for x in ls.rgb_color]
        top = max(c) or 1.0
        c = [x / top for x in c]
        _loss, mired = gel_loss_and_mired(ls)
        if mired:
            f = units.mired_filter_rgb(mired)
            c = [a * b for a, b in zip(c, f)]
        return tuple(c), False, sum(a * b for a, b in zip(c, units.LUMA))
    if ls.kind == 'CONTINUOUS' and ls.emitter == 'RGB' and abs(ls.tint_gm) > 0.01:
        g = 10.0 ** (ls.tint_gm / 100.0)
        k = units.kelvin_to_rgb(lamp_kelvin(ls))
        lum = k[0] * units.LUMA[0] + k[1] * g * units.LUMA[1] + k[2] * units.LUMA[2]
        return (1.0 / lum, g / lum, 1.0 / lum), True, 1.0
    return (1.0, 1.0, 1.0), True, 1.0


def lamp_kelvin(ls):
    """Colour temperature leaving the light, gels included."""
    _loss, mired = gel_loss_and_mired(ls)
    return units.shift_kelvin(effective_cct(ls), mired)


def current_output(light_data, scene):
    kind, ref = reference_output(light_data, scene)
    ls = light_data.lfsim
    loss, _mired = gel_loss_and_mired(ls)
    _c, _t, lum = light_colour(ls)
    return kind, ref * 2.0 ** (ls.power_stops - loss) * bicolour_factor(ls) * lum


def geometry_key(ld):
    # "v2": calibrated with the meter's bake (v1 used a tiny render that read ~12% high)
    if ld.type == 'AREA':
        return "v2|AREA|%s|%.4f|%.4f|%.4f" % (ld.shape, ld.size, ld.size_y, ld.spread)
    return "v2|" + ld.type


def calibrate(ld):
    ld.lfsim.calib = refresh.light_irradiance_per_watt(ld, 1.0)
    ld.lfsim.calib_key = geometry_key(ld)


def update_light(ld, scene):
    ls = ld.lfsim
    if not ls.head:
        return
    if ls.calib_key != geometry_key(ld):
        if ld.type in {'POINT', 'SPOT', 'SUN'}:
            calibrate(ld)
    kind, out = current_output(ld, scene)
    if kind == "lxs":
        # The render is lit for the whole shutter time and then darkened for reciprocity failure.
        # A flash lasts ~1/1000 s and has no reciprocity failure, so give that loss back to it:
        # changing the shutter, or a long exposure for the ambient light, leaves the flash as it is.
        t = expocalc.shutter_seconds(scene.lfsim_exp)
        lux = out / t * 2.0 ** expocalc.reciprocity(scene.lfsim_exp)
    else:
        lux = out
    calib = ls.calib if ls.calib > 0 else 1.0 / (4.0 * math.pi)
    colour, use_temp, lum = light_colour(ls)
    # the light's colour already removes (1 - lum) of the output, so don't count it twice
    ld.energy = units.lux_to_w(lux / max(lum, 1e-6)) / calib
    ld.use_temperature = use_temp
    if use_temp:
        ld.temperature = lamp_kelvin(ls)
    ld.color = colour


@refresh.on_exposure(20)
def update_all_lights(scene):
    for ob in scene.objects:
        if ob.type == 'LIGHT' and getattr(ob.data, "lfsim", None) and ob.data.lfsim.head:
            update_light(ob.data, scene)


def _on_light_update(self, context):
    ld = bpy.data.lights[self.id_data.name]
    scene = context.scene if context else bpy.context.scene
    update_light(ld, scene)


def _on_modifier_change(self, context):
    ld = bpy.data.lights[self.id_data.name]
    ld = apply_modifier_geometry(ld)
    scene = context.scene if context else bpy.context.scene
    try:
        calibrate(ld)
    except Exception as ex:
        print("LFSim calibration failed:", ex)
    update_light(ld, scene)
    for ob in bpy.data.objects:
        if ob.data == ld:
            build_proxy(ob)


def _busy(ls):
    return "_loading" in ls


def _on_ws(self, context):
    if not _busy(self):
        self["_loading"] = 1
        self.gn = FLASH_GN_PER_SQRT_WS * math.sqrt(max(self.ws, 0.1))
        del self["_loading"]
    _on_light_update(self, context)


def _on_watts(self, context):
    if not _busy(self):
        self["_loading"] = 1
        self.lux_1m = self.watts * self.lux_per_w
        del self["_loading"]
    _on_light_update(self, context)


def _on_lux(self, context):
    if not _busy(self) and self.watts > 0:
        self["_loading"] = 1
        self.lux_per_w = self.lux_1m / self.watts
        del self["_loading"]
    _on_light_update(self, context)


def _on_shape(self, context):
    if not _busy(self):
        _on_modifier_change(self, context)


def _on_preset(self, context):
    if self.preset and self.preset != self.head and self.preset in db()["heads"]:
        ld = bpy.data.lights[self.id_data.name]
        load_preset(ld, self.preset)
        _on_modifier_change(self, context)


def _on_cct(self, context):
    if not _busy(self) and self.kind == 'CONTINUOUS' and self.cct_max > self.cct_min:
        c = min(max(self.cct, self.cct_min), self.cct_max)
        if abs(c - self.cct) > 0.5:
            self.cct = c
            return
    _on_light_update(self, context)


def _on_stand(self, context):
    if _busy(self):
        return
    for ob in bpy.data.objects:
        if ob.type == 'LIGHT' and ob.data == self.id_data:
            build_stand(ob, self.stand)


EMITTERS = (('LED', "LED", "Same colour at any power"),
            ('TUNGSTEN', "钨丝灯", "Gets warmer when dimmed (about 8% lower K per stop)"),
            ('HMI', "镝灯 (HMI)", "Daylight; same colour at any power"),
            ('RGB', "RGB 灯", "White at any colour temperature, or coloured light"))


class LFSimLightSettings(bpy.types.PropertyGroup):
    head: StringProperty(name="灯头")
    preset: EnumProperty(name="预设", items=head_items, update=_on_preset,
                         description="Fill in typical values; every value below can be changed afterwards")
    label: StringProperty(name="名字", default="")
    kind: EnumProperty(name="类型", items=(('FLASH', "闪光灯", ""), ('CONTINUOUS', "常亮灯", "")),
                       default='CONTINUOUS', update=_on_light_update)
    ws: FloatProperty(name="能量 (Ws)", default=200.0, min=1.0, max=10000.0, update=_on_ws,
                      description="Changing it updates the guide number (≈ 3.6 × √Ws)")
    gn: FloatProperty(name="闪光指数 GN (m)", default=50.0, min=1.0, max=500.0, update=_on_light_update,
                      description="Metres at ISO 100, full power, standard reflector: what you really get")
    watts: FloatProperty(name="功率 (W)", default=200.0, min=1.0, max=20000.0, update=_on_watts,
                         description="Changing it updates the 1 m illuminance at the same efficiency")
    lux_1m: FloatProperty(name="1 米照度 (lux)", default=6000.0, min=1.0, max=1e6, update=_on_lux,
                          description="Full power, 1 m on axis, standard reflector")
    lux_per_w: FloatProperty(name="每瓦照度", default=30.0, min=0.01)
    cct_min: FloatProperty(name="色温下限 K", default=5600.0, min=1500.0, max=12000.0, update=_on_light_update)
    cct_max: FloatProperty(name="色温上限 K", default=5600.0, min=1500.0, max=12000.0, update=_on_light_update)
    beam: FloatProperty(name="光束角 (°)", default=55.0, min=1.0, max=360.0, update=_on_shape,
                        description="Bare head, or the spread of a panel or tube; a modifier sets its own")
    emit_w: FloatProperty(name="发光面 宽 (m)", default=0.0, min=0.0, max=10.0, update=_on_shape,
                          description="Panels and tubes: size of the glowing surface. 0 = a small bulb")
    emit_h: FloatProperty(name="发光面 高 (m)", default=0.0, min=0.0, max=10.0, update=_on_shape)
    source_size: FloatProperty(name="灯头大小 (m)", default=0.1, min=0.005, max=2.0, update=_on_shape,
                               description="Size of the bare bulb or reflector opening: decides how soft the shadows are")
    power_min: FloatProperty(name="最低功率 (档)", default=-7.0, min=-12.0, max=0.0)
    modifier: EnumProperty(name="附件", items=modifier_items, update=_on_modifier_change)
    gel1: EnumProperty(name="色片 1", items=gel_items(), default="NONE", update=_on_light_update)
    gel2: EnumProperty(name="色片 2", items=gel_items(), default="NONE", update=_on_light_update)
    power_stops: FloatProperty(name="功率 (档)", default=0.0, min=-12.0, max=0.0, step=33,
                               precision=1, update=_on_light_update,
                               description="0 = full power, -1 = half, -2 = quarter ...")
    cct: FloatProperty(name="色温 K", default=5600.0, min=1500.0, max=12000.0, step=1000,
                       precision=0, update=_on_cct)
    measured_ref: FloatProperty(name="实测 1 米读数", default=0.0, min=0.0, update=_on_light_update,
                                description=("Your own reading at 1 m on axis, full power, no gel. "
                                             "Continuous: lux. Flash: f-number at ISO 100. 0 = use the database"))
    calib: FloatProperty(name="calib", default=0.0)
    calib_key: StringProperty()
    stand: EnumProperty(name="灯架", items=stand_items, update=_on_stand)
    emitter: EnumProperty(name="发光类型", items=EMITTERS, default='LED', update=_on_light_update,
                          description="Tungsten gets warmer when dimmed; RGB lights can make coloured light")
    warm_output: FloatProperty(name="暖端亮度", default=1.0, min=0.2, max=2.0, update=_on_light_update,
                               description=("Bi-colour lights: output at the warmest setting relative to the coolest "
                                            "(warm LEDs are often dimmer, e.g. 0.85). In between it goes smoothly"))
    rgb_mode: EnumProperty(name="RGB 模式", items=(('CCT', "白光 (色温)", ""), ('COLOR', "彩色", "")),
                           default='CCT', update=_on_light_update)
    rgb_color: FloatVectorProperty(name="颜色", subtype='COLOR', size=3, min=0.0, max=1.0,
                                   default=(1.0, 0.25, 0.1), update=_on_light_update,
                                   description="Coloured light: the brightest channel runs at full power, "
                                               "so saturated colours are dimmer than white, as on real RGB lights")
    tint_gm: FloatProperty(name="偏绿/偏品 (CC)", default=0.0, min=-30.0, max=30.0, update=_on_light_update,
                           description="RGB white light: + = greener, - = more magenta, in CC filter units")


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def gear_collection(scene):
    from .colls import scene_coll
    return scene_coll(scene, GEAR_COLLECTION)


def proxy_collection(scene):
    from .colls import scene_coll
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
    from . import gravity
    bpy.context.view_layer.update()
    gravity.update_stands(scene, bpy.context.evaluated_depsgraph_get(), target_ob, {})
    return pole


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

def subject_point(context, target):
    if target is None:
        return context.scene.cursor.location.copy()
    if target.get(ROLE) == "PERSON":
        return _face_point(target)
    return target.matrix_world.translation.copy()


def track_target(target):
    if target is not None and target.get(ROLE) == "PERSON":
        for c in target.children:
            if c.get(ROLE) == "FACE":
                return c
    return target


def place(context, subject, azimuth_deg, elevation_deg, distance):
    """Azimuth 0 = from the camera side, + = camera right, - = camera left."""
    cam = context.scene.camera
    if cam is not None:
        c = cam.matrix_world.translation - subject
        c.z = 0.0
    else:
        c = Vector((0, -1, 0))
    if c.length < 1e-6:
        c = Vector((0, -1, 0))
    c.normalize()
    a = math.radians(azimuth_deg)
    rot = Vector((c.x * math.cos(a) - c.y * math.sin(a), c.x * math.sin(a) + c.y * math.cos(a), 0.0))
    e = math.radians(elevation_deg)
    return subject + distance * Vector((rot.x * math.cos(e), rot.y * math.cos(e), math.sin(e)))


def _track(ob, target, axis):
    for con in list(ob.constraints):
        if con.type == 'DAMPED_TRACK':
            ob.constraints.remove(con)
    if target is None:
        return
    con = ob.constraints.new('DAMPED_TRACK')
    con.target = target
    con.track_axis = axis


def lfsim_lights(scene):
    return [o for o in scene.objects
            if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head]


def reflectors(scene):
    return [o for o in scene.objects if o.get(ROLE) == "REFLECTOR"]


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


def _reflector_material(face_id):
    f = db()["reflector_faces"][face_id]
    col = tuple(c * f["albedo"] for c in f["color"])
    return _material("LFSim 反光板 " + f["name"], col, f["metallic"], f["roughness"])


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
        me.materials.append(_reflector_material(self.face))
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
        ob.data.materials.append(_reflector_material(self.face))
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


def frame_check(context):
    from . import camera as lfcam
    scene = context.scene
    cam = scene.camera
    if cam is None:
        return []
    dg = context.evaluated_depsgraph_get()
    hits = []
    for ob in scene.objects:
        role = ob.get(ROLE)
        if role not in {"LIGHT", "PROXY", "STAND", "STAND_BASE", "REFLECTOR", "PANEL"}:
            continue
        ev = ob.evaluated_get(dg)
        mw = ev.matrix_world
        pts = []
        if ob.type == 'MESH':
            me = ev.data
            step = max(1, len(me.vertices) // 200)
            pts = [mw @ me.vertices[i].co for i in range(0, len(me.vertices), step)]
            if role == "STAND":
                pts += [mw @ Vector((0, 0, z / 10.0)) for z in range(11)]
        else:
            pts = [mw.translation]
            if ob.type == 'LIGHT' and ob.data.type == 'AREA':
                sx, sy = ob.data.size / 2, (ob.data.size_y if ob.data.shape in {'RECTANGLE', 'ELLIPSE'} else ob.data.size) / 2
                pts += [mw @ Vector((x, y, 0)) for x in (-sx, sx) for y in (-sy, sy)]
        for p in pts:
            u, v, front = lfcam.project_point(scene, cam, p)
            if front and 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
                owner = ob.get("lfsim_owner") or (ob.parent.name if role == "PROXY" and ob.parent else ob.name)
                hits.append((owner, role))
                break
    return hits


ROLE_NAMES = {"LIGHT": "灯", "PROXY": "附件", "STAND": "灯架", "STAND_BASE": "灯架脚",
              "REFLECTOR": "反光板", "PANEL": "柔光布/黑旗"}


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


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

def light_parts(light_ob):
    """The light's softbox/reflector model and its stand."""
    parts = [o for o in light_ob.children if o.get(ROLE) == "PROXY"]
    parts += [o for o in bpy.data.objects if o.get(ROLE) in {"STAND", "STAND_BASE"}
              and o.get("lfsim_owner") == light_ob.name]
    return parts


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


def light_summary(ld, scene):
    """Flash: rated Ws, the power setting and what it gives now; continuous: percent and lux. Never the
    render light's W (that is a Blender unit, not a flash's Ws)."""
    kind, out = current_output(ld, scene)
    ls = ld.lfsim
    if kind == "lxs":
        n = math.sqrt(out * 100.0 / scene.lfsim_exp.meter_c)
        txt = "%s · 1 米 ISO100 %s" % (units.fraction_str(ls.power_stops), units.fstop_str(n))
        if ls.ws > 0:
            txt = "额定 %.0f Ws · %s = %.0f Ws · 1 米 ISO100 %s" % (
                ls.ws, units.fraction_str(ls.power_stops), ls.ws * 2 ** ls.power_stops, units.fstop_str(n))
        return txt
    return "%d%% · 1 米 %.0f lux" % (round(100 * 2 ** ls.power_stops), out)


def modifier_summary(ls):
    """One line about the modifier, marked when its numbers are estimates."""
    from .. import i18n
    tr = i18n.tr
    m = db()["modifiers"].get(ls.modifier)
    if not m or ls.modifier == "none":
        return None
    size = m.get("size_x", m.get("size_m"))
    parts = []
    if size:
        parts.append(tr("口径 %.2f m" if m.get("shape") == "DISK" else "宽 %.2f m") % size)
    if m.get("depth_m"):
        parts.append(tr("深 %.2f m") % m["depth_m"])
    beam = m.get("beam_deg", m.get("spread_deg"))
    if beam:
        parts.append(tr("光束约 %.0f°") % beam)
    parts.append(tr("损失 %.1f 档") % m.get("loss_stops", 0.0))
    return " · ".join(parts) + tr(" (估计)" if m.get("estimate", True) else " (实测)")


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
