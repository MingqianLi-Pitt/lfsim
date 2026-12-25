# SPDX-License-Identifier: GPL-3.0-or-later
"""Calls from lower scene modules up to higher ones, without importing them.

A lower module (camera, film, ground glass, a property update) calls
refresh.exposure(scene) when anything that changes exposure has changed.
Higher modules subscribe once at import: exposure sets the display
exposure, gear rescales the lights, film rebuilds its preview.

The light meter works the same way: gear needs a light's irradiance per
watt to calibrate it, the meter (above gear) provides the function."""

_exposure = []
_busy = False
_light_meter = None


def on_exposure(step):
    """Subscribe fn(scene) at a fixed step; lower steps run first:
    10 display exposure, 20 light power, 30 film preview."""
    def add(fn):
        if all(f is not fn for _s, f in _exposure):
            _exposure.append((step, fn))
            _exposure.sort(key=lambda e: e[0])
        return fn
    return add


def exposure(scene):
    global _busy
    if _busy or scene is None or not hasattr(scene, "lfsim_exp"):
        return
    _busy = True
    try:
        for _step, fn in _exposure:
            fn(scene)
    finally:
        _busy = False


def provide_light_meter(fn):
    global _light_meter
    _light_meter = fn
    return fn


def light_irradiance_per_watt(ld, power):
    if _light_meter is None:
        raise RuntimeError("LFSim: light meter not loaded")
    return _light_meter(ld, power)
