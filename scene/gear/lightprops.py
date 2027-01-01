# SPDX-License-Identifier: GPL-3.0-or-later
"""The light's LFSim settings and what happens when one of them changes."""

import math
import bpy
from bpy.props import FloatVectorProperty, EnumProperty, FloatProperty, StringProperty
from .catalog import EMITTERS, FLASH_GN_PER_SQRT_WS, db, gel_items, head_items, load_preset, modifier_items, stand_items
from .output import calibrate, update_light
from .rig import apply_modifier_geometry, build_proxy, build_stand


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
