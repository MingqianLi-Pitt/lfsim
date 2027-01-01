# SPDX-License-Identifier: GPL-3.0-or-later
"""Camera exposure: ISO, shutter, aperture, filters, bellows, reciprocity.

The rendered image is scaled so that an 18% grey card that an incident
meter (calibration constant C) reads as correctly exposed comes out at
0.18 scene-linear. With Blender radiance P (W m^-2 sr^-1):

    exposure multiplier m = pi * 683 * ISO * t / (C * N_eff^2)

Flash lights are scaled by 1/t elsewhere, so their contribution does not
depend on the shutter speed, as with a real leaf shutter.
"""

import math

import bpy
from . import refresh
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from ..core import units, optics
from ..core.expocalc import filter_loss_stops, reciprocity, shutter_seconds


def _shutter_items():
    return [("%g" % t, units.shutter_str(t), "") for t in units.SHUTTERS]


def _filter_items():
    items = [("NONE", "无", "")]
    items += [(k, v[0], "%+.0f mired, −%.2f 档" % (v[1], v[2])) for k, v in units.LENS_FILTERS.items()]
    return items


def _on_update(self, context):
    refresh.exposure(context.scene if context else bpy.context.scene)


def _on_film(self, context):
    f = units.FILMS[self.film]
    if self.iso_follows_film:
        self.iso = f[1]
    _on_update(self, context)


class LFSimExposureSettings(bpy.types.PropertyGroup):
    film: EnumProperty(name="胶片", items=[(k, v[0], "") for k, v in units.FILMS.items()],
                       default="PORTRA400", update=_on_film)
    iso_follows_film: BoolProperty(name="ISO 跟随胶片", default=True)
    iso: IntProperty(name="ISO", default=100, min=1, max=102400, update=_on_update)
    shutter: EnumProperty(name="快门", items=_shutter_items(), default="%g" % (1 / 60),
                          update=_on_update)
    use_custom_shutter: BoolProperty(name="自定义快门", default=False, update=_on_update)
    custom_shutter: FloatProperty(name="快门 (秒)", default=1 / 60, min=1e-5, max=3600.0,
                                  precision=4, update=_on_update)
    filter1: EnumProperty(name="滤镜 1", items=_filter_items(), default="NONE", update=_on_update)
    filter2: EnumProperty(name="滤镜 2", items=_filter_items(), default="NONE", update=_on_update)
    exposure_comp: FloatProperty(name="曝光补偿 (档)", default=0.0, min=-6.0, max=6.0,
                                 step=33, update=_on_update)
    include_bellows: BoolProperty(name="计入皮腔补偿", default=True, update=_on_update,
                                  description="Darken the image by (bellows/focal)^2, like a real view camera")
    include_reciprocity: BoolProperty(name="计入倒易律", default=True, update=_on_update)
    meter_c: FloatProperty(name="测光表常数 C", default=units.DEFAULT_C, min=100.0, max=500.0,
                           update=_on_update,
                           description="Incident meter calibration constant. Flat diffuser ~250, dome ~330")
    fallback_aperture: FloatProperty(name="光圈 (普通相机)", default=8.0, min=0.5,
                                     update=_on_update)


# ---------------------------------------------------------------------------

def settings(scene):
    return scene.lfsim_exp


def aperture(scene):
    """True f-number (the marked one's real value: f/11 is 11.3) and bellows factor (>= 1)."""
    n, bf = scene_marked_aperture(scene)
    return units.true_aperture(n), bf


def scene_marked_aperture(scene):
    s = settings(scene)
    cam_obj = scene.camera
    if cam_obj is not None and cam_obj.type == 'CAMERA':
        cam = cam_obj.data
        from . import camera as lfcam
        if lfcam.is_lfsim(cam):
            n = cam.lfsim.f_number
            e = optics.bellows_draw(cam.lfsim)
            bf = (e / cam.lfsim.focal_length) ** 2 if s.include_bellows else 1.0
            return n, max(bf, 1.0)
        if cam.dof.use_dof:
            return cam.dof.aperture_fstop, 1.0
    return s.fallback_aperture, 1.0


def exposure_stops(scene):
    s = settings(scene)
    t = shutter_seconds(s)
    n, bf = aperture(scene)
    m = math.pi * units.LM_PER_W * s.iso * t / (s.meter_c * n * n * bf)
    return (math.log2(m) - filter_loss_stops(s) - reciprocity(s) + s.exposure_comp + personal_bias(s))


def personal_bias(s):
    """How your sheets of this film come out (stops, + = denser), learned
    in the project review and stored in the library."""
    try:
        from . import library
        return library.film_bias(s.film)
    except Exception:
        return 0.0


def setting_ev(scene):
    """EV of the camera setting (ISO-adjusted to EV at ISO 100)."""
    s = settings(scene)
    n, bf = aperture(scene)
    t = shutter_seconds(s)
    return math.log2(n * n / t) - math.log2(s.iso / 100.0)


def recommended_aperture(scene, ambient_lux, flash_lux_s=0.0):
    """Marked aperture for a correct exposure of an incident reading."""
    s = settings(scene)
    t = shutter_seconds(s)
    _n, bf = aperture(scene)
    h = ambient_lux * t * 2.0 ** (-reciprocity(s)) + flash_lux_s     # a flash has no reciprocity failure
    h *= 2.0 ** (-filter_loss_stops(s) + s.exposure_comp + personal_bias(s))
    n_eff = math.sqrt(max(h, 1e-12) * s.iso / s.meter_c)
    return n_eff / math.sqrt(bf)


def search_shutter(scene, enough, lo=1e-5, hi=3600.0):
    """The shutter time at which enough() turns True (it must grow with the time), by bisection.
    While searching the shutter is written straight into the stored values, so nothing refreshes
    on every step, and put back afterwards. Returns (seconds, "short" | "long" | None): "short" when
    even lo is already enough, "long" when even hi is not."""
    es = settings(scene)
    was = (es.use_custom_shutter, es.custom_shutter)
    a, b = math.log2(lo), math.log2(hi)
    try:
        es["use_custom_shutter"] = True
        es["custom_shutter"] = lo
        if enough():
            return lo, "short"
        es["custom_shutter"] = hi
        if not enough():
            return hi, "long"
        for _ in range(50):
            mid = (a + b) / 2
            es["custom_shutter"] = 2.0 ** mid
            if enough():
                b = mid
            else:
                a = mid
    finally:
        es["use_custom_shutter"], es["custom_shutter"] = was
    return 2.0 ** ((a + b) / 2), None


def solve_shutter_for(scene, delta_stops):
    """Set a custom shutter that adds delta stops of exposure, reciprocity included.
    Returns (old seconds, new seconds)."""
    s = settings(scene)
    t0 = shutter_seconds(s)
    want = exposure_stops(scene) + delta_stops
    t, _edge = search_shutter(scene, lambda: exposure_stops(scene) >= want)
    s.use_custom_shutter = True             # one real update at the end
    s.custom_shutter = t
    return t0, t


@refresh.on_exposure(10)
def _display_exposure(scene):
    stops = exposure_stops(scene)
    film_on = getattr(scene, "lfsim_film", None) is not None and (scene.lfsim_film.enabled or scene.lfsim_film.false_colour or (getattr(scene, "lfsim_gg", None) is not None and scene.lfsim_gg.enabled))
    # With the film preview on, exposure is applied before the film curve
    # (in the compositor), so the display exposure must stay at 0.
    scene.view_settings.exposure = 0.0 if film_on else max(-32.0, min(32.0, stops))


# ---------------------------------------------------------------------------

class LFSIM_OT_apply_exposure(bpy.types.Operator):
    bl_idname = "lfsim.apply_exposure"
    bl_label = "刷新曝光"
    bl_description = "Recompute exposure, flash levels and film settings"

    def execute(self, context):
        refresh.exposure(context.scene)
        return {'FINISHED'}


classes = (
    LFSimExposureSettings,
    LFSIM_OT_apply_exposure,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_exp = bpy.props.PointerProperty(type=LFSimExposureSettings)


def unregister():
    del bpy.types.Scene.lfsim_exp
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
