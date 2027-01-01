# SPDX-License-Identifier: GPL-3.0-or-later
"""Sunlight and skylight from irradiance, the way solar-energy and daylighting work does it. No Blender.

  * Clear sky: the Ineichen-Perez model (Ineichen & Perez 2002, Solar Energy 73), driven by the Linke
    turbidity: how hazy the air is (about 2 very clean, 3 ordinary, 5-6 hazy or humid summer).
  * Any sky from measured or forecast irradiance: direct normal (DNI) and diffuse horizontal (DHI), in W/m²,
    turned into lux with Perez's luminous efficacy model (Perez et al. 1990, Solar Energy 44, Table 4 and
    equations 7-8), which also gives the sky clearness used to shape the sky.
"""
import math

SOLAR_CONSTANT = 1367.0

# Perez 1990, sky clearness bins (upper limits) and luminous efficacy coefficients (a, b, c, d)
EPS_BINS = (1.065, 1.23, 1.5, 1.95, 2.8, 4.5, 6.2)
_DIRECT = ((57.20, -4.55, -2.98, 117.12), (98.99, -3.46, -1.21, 12.38), (109.83, -4.90, -1.71, -8.81),
           (110.34, -5.84, -1.99, -4.56), (106.36, -3.97, -1.75, -6.16), (107.19, -1.25, -1.51, -26.73),
           (105.75, 0.77, -1.26, -34.44), (101.18, 1.58, -1.10, -8.29))
_DIFFUSE = ((97.24, -0.46, 12.00, -8.91), (107.22, 1.15, 0.59, -3.95), (104.97, 2.96, -5.52, -8.77),
            (102.39, 5.59, -13.95, -13.90), (100.71, 5.94, -22.75, -23.74), (106.42, 3.83, -36.15, -28.83),
            (141.88, 1.90, -53.24, -14.03), (152.23, 0.35, -45.27, -7.98))

# air clarity presets for a clear sky (Linke turbidity)
AIR = (("CLEAN", "很通透 (雨后、冬天、高原)", 2.2), ("NORMAL", "一般", 3.0),
       ("HAZY", "有霾 (夏天闷热、城市)", 4.5), ("VERY_HAZY", "很浊 (重霾、沙尘)", 6.5))
AIR_TL = {k: tl for k, _n, tl in AIR}


def extraterrestrial(doy):
    return SOLAR_CONSTANT * (1.0 + 0.033 * math.cos(2.0 * math.pi * doy / 365.0))


def relative_airmass(alt_deg):
    """Kasten & Young 1989."""
    h = max(alt_deg, -0.5)
    return 1.0 / (math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364)


def ineichen(alt_deg, doy, linke=3.0, elevation_m=0.0):
    """Clear-sky (GHI, DNI, DHI) in W/m²."""
    if alt_deg <= 0.0:
        return 0.0, 0.0, 0.0
    cz = math.sin(math.radians(alt_deg))
    am = relative_airmass(alt_deg) * math.exp(-elevation_m / 8434.5)
    i0 = extraterrestrial(doy)
    fh1 = math.exp(-elevation_m / 8000.0)
    fh2 = math.exp(-elevation_m / 1250.0)
    cg1 = 5.09e-5 * elevation_m + 0.868
    cg2 = 3.92e-5 * elevation_m + 0.0387
    ghi = cg1 * i0 * cz * math.exp(-cg2 * am * (fh1 + fh2 * (linke - 1.0))) * math.exp(0.01 * am ** 1.8)
    ghi = max(ghi, 0.0)
    b = 0.664 + 0.163 / fh1
    dni = b * i0 * math.exp(-0.09 * am * (linke - 1.0))
    cap = (1.0 - (0.1 - 0.2 * math.exp(-linke)) / (0.1 + 0.882 / fh1)) / cz
    dni = max(0.0, min(dni, ghi * max(cap, 0.0)))
    dhi = max(ghi - dni * cz, 0.0)
    return ghi, dni, dhi


def clearness(alt_deg, dni, dhi):
    """Perez sky clearness epsilon (1 = overcast … above 6.2 = clear)."""
    z = math.radians(90.0 - max(alt_deg, 0.0))
    k = 1.041 * z ** 3
    return ((dhi + dni) / max(dhi, 0.1) + k) / (1.0 + k)


def efficacy_lux(alt_deg, dni, dhi, dew_point_c=10.0, doy=172):
    """(direct normal lux, diffuse horizontal lux, clearness) from irradiance, Perez 1990."""
    if alt_deg <= 0.0 or (dni <= 0.0 and dhi <= 0.0):
        return 0.0, 0.0, 1.0
    z = math.radians(90.0 - alt_deg)
    eps = clearness(alt_deg, dni, dhi)
    delta = max(dhi, 0.1) * relative_airmass(alt_deg) / extraterrestrial(doy)       # sky brightness
    w = math.exp(0.07 * dew_point_c - 0.075)                                        # precipitable water, cm

    def direct(k):
        a, b, c, d = _DIRECT[k]
        return max(0.0, a + b * w + c * math.exp(5.73 * z - 5.0) + d * delta)

    def diffuse(k):
        a, b, c, d = _DIFFUSE[k]
        return max(0.0, a + b * w + c * math.cos(z) + d * math.log(max(delta, 1e-4)))
    # Perez's eight clearness classes, blended across class borders so the light does not jump
    k, k2, u = _bin_blend(eps)
    kd = direct(k) + (direct(k2) - direct(k)) * u
    kf = diffuse(k) + (diffuse(k2) - diffuse(k)) * u
    return max(dni, 0.0) * kd, max(dhi, 0.0) * kf, eps


_CENTRES = [math.log(v) for v in (1.03, 1.15, 1.36, 1.72, 2.37, 3.65, 5.35, 8.0)]


def _bin_blend(eps):
    """(class, next class, share of the next) by the position of log(eps) between class centres."""
    x = math.log(max(eps, 1.0))
    if x <= _CENTRES[0]:
        return 0, 0, 0.0
    for k in range(7):
        if x <= _CENTRES[k + 1]:
            return k, k + 1, (x - _CENTRES[k]) / (_CENTRES[k + 1] - _CENTRES[k])
    return 7, 7, 0.0


def clear_fraction(eps):
    """0 for an overcast sky (eps 1) … 1 for a clear one (eps ≥ 6.2), even on a log scale."""
    return max(0.0, min(1.0, math.log(max(eps, 1.0)) / math.log(6.2)))
