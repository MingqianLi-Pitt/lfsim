# SPDX-License-Identifier: GPL-3.0-or-later
"""What a light puts out: rated output, power setting, colour, per-watt calibration and render energy."""

import math
from .. import refresh
from ...core import units, expocalc
from .catalog import db, head, modifier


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
