# SPDX-License-Identifier: GPL-3.0-or-later
"""Photometric constants, colour temperature and exposure helpers.

Unit convention used throughout LFSim (same as most photometric Blender
tools): Blender irradiance in W/m^2 times 683 lm/W is illuminance in lux,
and Blender radiance in W/(m^2 sr) times 683 is luminance in cd/m^2.
"""

import math

LM_PER_W = 683.0
MID_GREY = 0.18
# Incident meter calibration constant (flat diffuser ~250, dome ~330-340).
DEFAULT_C = 250.0
LUMA = (0.2126, 0.7152, 0.0722)


def lux_to_w(lux):
    return lux / LM_PER_W


def w_to_lux(w):
    return w * LM_PER_W


def ev100_from_lux(lux, c=DEFAULT_C):
    """Incident EV at ISO 100."""
    return math.log2(max(lux, 1e-9) * 100.0 / c)


def lux_from_ev100(ev, c=DEFAULT_C):
    return (2.0 ** ev) * c / 100.0


def fraction_str(stops):
    """0 -> '1/1', -1 -> '1/2', -2.3 -> '1/4 -0.3'"""
    n = int(math.floor(-stops + 1e-6))
    rest = -stops - n
    s = "1/%d" % (2 ** n)
    if rest > 0.05:
        s += " −%.1f" % rest
    return s


def _plain_shutter_str(t):
    if t >= 0.39:       # 0.4, 0.5, 0.6, 0.8 s are marked as decimals
        return ("%g s" % round(t, 1))
    return "1/%d" % round(1.0 / t)


def shutter_str(t):
    """A time as it is marked on shutters and meters: 1/64 s shows as 1/60, 16 s as 15 s."""
    m = marked_shutter(t, 0.02)     # only a marked speed's own true time; a typed 1/37 stays 1/37
    return _plain_shutter_str(m if m is not None else t)


# marked shutter speeds in third stops, as on light meters
THIRD_SHUTTERS = [1 / 1000, 1 / 800, 1 / 640, 1 / 500, 1 / 400, 1 / 320, 1 / 250, 1 / 200, 1 / 160, 1 / 125,
                  1 / 100, 1 / 80, 1 / 60, 1 / 50, 1 / 40, 1 / 30, 1 / 25, 1 / 20, 1 / 15, 1 / 13, 1 / 10,
                  1 / 8, 1 / 6, 1 / 5, 1 / 4, 1 / 3, 0.4, 0.5, 0.6, 0.8, 1, 1.3, 1.6, 2, 2.5, 3.2, 4, 5, 6,
                  8, 10, 13, 15, 20, 25, 30, 40, 50, 60]


def true_time(t):
    """A time as exposed: a marked speed (1/60) counts as its true time (1/64); any other time as given."""
    for m in THIRD_SHUTTERS:
        if abs(t - m) <= 0.01 * m:
            return true_shutter(m)
    return t


def marked_shutter(t, tolerance=0.17):
    """The marked third-stop speed whose true time is t (within ~1/6 stop), else None."""
    import math
    if t <= 0:
        return None
    best = min(THIRD_SHUTTERS, key=lambda m: abs(math.log2(true_shutter(m) / t)))
    return best if abs(math.log2(true_shutter(best) / t)) <= tolerance else None


def nominal_shutter_str(t):
    """Nearest marked third-stop speed (1/38 s → 1/40)."""
    m = marked_shutter(t, 0.2)
    return _plain_shutter_str(m if m is not None else t) if t > 0 else _plain_shutter_str(t)


def fstop_str(n):
    """As marked on the lens: true 11.31 shows as f/11; a value off the scale shows as it is."""
    m = marked_aperture(n, 0.02)
    v = m if m is not None else n
    return "f/%g" % v if m is not None else ("f/%.1f" % v if v < 10 else "f/%.0f" % v)


# ---------------------------------------------------------------------------
# Colour temperature -> linear Rec.709 (scene linear), luminance normalised.
# CIE 1931 2-degree observer from the multi-lobe fit of Wyman, Sloan and
# Shirley (2013), integrated against Planck's law.
# ---------------------------------------------------------------------------

def _g(x, mu, s1, s2):
    t = (x - mu) / (s1 if x < mu else s2)
    return math.exp(-0.5 * t * t)


def _cmf(lam):
    x = (1.056 * _g(lam, 599.8, 37.9, 31.0) + 0.362 * _g(lam, 442.0, 16.0, 26.7)
         - 0.065 * _g(lam, 501.1, 20.4, 26.2))
    y = 0.821 * _g(lam, 568.8, 46.9, 40.5) + 0.286 * _g(lam, 530.9, 16.3, 31.1)
    z = 1.217 * _g(lam, 437.0, 11.8, 36.0) + 0.681 * _g(lam, 459.0, 26.0, 13.8)
    return x, y, z


_CMF = [(lam, _cmf(lam)) for lam in range(380, 781, 5)]
_C2 = 1.4388e7  # nm K
_cache = {}


def kelvin_to_rgb(kelvin):
    """Linear Rec.709 colour of a blackbody, with luminance 1."""
    k = max(1000.0, min(40000.0, float(kelvin)))
    key = round(k)
    if key in _cache:
        return _cache[key]
    X = Y = Z = 0.0
    for lam, (xb, yb, zb) in _CMF:
        b = (lam ** -5) / (math.exp(_C2 / (lam * k)) - 1.0)
        X += b * xb
        Y += b * yb
        Z += b * zb
    X, Z = X / Y, Z / Y
    Y = 1.0
    r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z
    g = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
    bb = 0.0557 * X - 0.2040 * Y + 1.0570 * Z
    r, g, bb = max(r, 0.0), max(g, 0.0), max(bb, 0.0)
    lum = LUMA[0] * r + LUMA[1] * g + LUMA[2] * bb
    out = (r / lum, g / lum, bb / lum)
    _cache[key] = out
    return out


def mired(kelvin):
    return 1e6 / kelvin


def shift_kelvin(kelvin, delta_mired):
    m = 1e6 / kelvin + delta_mired
    return 1e6 / max(m, 25.0)


def rgb_to_cct(rgb):
    """Colour of light (linear Rec.709) as (kelvin, tint_cc): the blackbody with the same warm/cool
    balance, and how much greener (+) or more magenta (-) it is, in CC filter units
    (CC10 = 0.10 density of green). None for no light."""
    r, g, b = (max(float(c), 1e-9) for c in rgb)
    if r + g + b < 1e-6:
        return None
    want = math.log(r / b)
    lo, hi = 20.0, 1000.0           # mired: 50 000 K … 1000 K
    for _ in range(40):             # r/b rises with mired
        mid = (lo + hi) / 2
        fr, _fg, fb = kelvin_to_rgb(1e6 / mid)
        if math.log(fr / fb) < want:
            lo = mid
        else:
            hi = mid
    k = 1e6 / ((lo + hi) / 2)
    fr, fg, fb = kelvin_to_rgb(k)
    tint = math.log10((g / math.sqrt(r * b)) / (fg / math.sqrt(fr * fb)))
    return k, 100.0 * tint


def colour_advice(light_k, tint_cc, film_k, filter_mired=0.0):
    """What the film sees and what fixes it.
    Returns (delta_mired, lens filter id or None, tint advice or None):
    delta > 0 = warmer than the film is balanced for."""
    delta = mired(light_k) + filter_mired - mired(film_k)
    fid = None
    if abs(delta) >= 9.0:
        colour = {k: v for k, v in LENS_FILTERS.items() if v[1] != 0.0}
        fid = min(colour, key=lambda k: abs(delta + colour[k][1]))
        if abs(delta + colour[fid][1]) >= abs(delta):
            fid = None
    tint = None
    if tint_cc >= 7.5:
        tint = "偏绿 · 镜头前约 CC%02dM，或灯上加减绿 (minus green) 色片" % (5 * round(tint_cc / 5))
    elif tint_cc <= -7.5:
        tint = "偏品 · 镜头前约 CC%02dG，或灯上加加绿 (plus green) 色片" % (5 * round(-tint_cc / 5))
    return delta, fid, tint


def gel_to_match(light_k, target_k):
    """The CTO/CTB gel that brings a light nearest to a target colour, or None if within ~15 mired."""
    need = mired(target_k) - mired(light_k)
    if abs(need) < 15.0:
        return None
    colour = {k: v for k, v in GELS.items() if v[1] != 0.0}
    gid = min(colour, key=lambda k: abs(need - colour[k][1]))
    return gid if abs(need - colour[gid][1]) < abs(need) else None


def mired_filter_rgb(delta_mired, ref_kelvin=5500.0):
    """Multiplicative RGB of a colour-conversion filter (luminance neutral)."""
    a = kelvin_to_rgb(ref_kelvin)
    b = kelvin_to_rgb(shift_kelvin(ref_kelvin, delta_mired))
    return tuple(b[i] / a[i] for i in range(3))


# ---------------------------------------------------------------------------
# Gels and lens filters
# ---------------------------------------------------------------------------

GELS = {
    # id: (label, mired shift, light loss in stops)
    "NONE": ("无", 0.0, 0.0),
    "CTO_FULL": ("CTO 全", 159.0, 0.86),
    "CTO_HALF": ("CTO 1/2", 81.0, 0.53),
    "CTO_QUARTER": ("CTO 1/4", 42.0, 0.30),
    "CTO_EIGHTH": ("CTO 1/8", 20.0, 0.12),
    "CTB_FULL": ("CTB 全", -131.0, 1.56),
    "CTB_HALF": ("CTB 1/2", -68.0, 0.94),
    "CTB_QUARTER": ("CTB 1/4", -30.0, 0.50),
    "ND3": ("ND 0.3", 0.0, 1.0),
    "ND6": ("ND 0.6", 0.0, 2.0),
}

LENS_FILTERS = {
    # id: (label, mired shift, loss in stops)
    "81A": ("81A", 18.0, 1.0 / 3.0),
    "81B": ("81B", 27.0, 1.0 / 3.0),
    "81C": ("81C", 35.0, 0.5),
    "81EF": ("81EF", 53.0, 2.0 / 3.0),
    "85C": ("85C", 81.0, 1.0 / 3.0),
    "85": ("85", 112.0, 2.0 / 3.0),
    "85B": ("85B", 131.0, 2.0 / 3.0),
    "82": ("82", -10.0, 1.0 / 3.0),
    "82A": ("82A", -21.0, 1.0 / 3.0),
    "82B": ("82B", -32.0, 2.0 / 3.0),
    "82C": ("82C", -45.0, 2.0 / 3.0),
    "80C": ("80C", -81.0, 1.0),
    "80B": ("80B", -112.0, 5.0 / 3.0),
    "80A": ("80A", -131.0, 2.0),
    "ND3": ("ND 0.3", 0.0, 1.0),
    "ND6": ("ND 0.6", 0.0, 2.0),
    "ND9": ("ND 0.9", 0.0, 3.0),
    "POL": ("偏振镜", 0.0, 1.5),
}

# ---------------------------------------------------------------------------
# Films. Curve: density D(s) = dmin + (dmax-dmin) * logistic(k (s0 - s)),
# s = stops from mid grey. Reversal films go darker with less exposure;
# negatives are shown as a scanned, inverted positive with a gentle curve.
# Values are approximate fits to published curves, good for previews.
# ---------------------------------------------------------------------------

FILMS = {
    # id: (label, ISO, balance K, reversal, dmin, dmax, k, s0, recip list)
    # recip list: (seconds, extra stops) pairs, linear interpolation in log t
    "E100": ("Kodak Ektachrome E100", 100, 5500, True, 0.12, 3.6, 0.854, -1.36,
             [(1.0, 0.0), (120.0, 0.0)]),
    "PROVIA100F": ("Fujichrome Provia 100F", 100, 5500, True, 0.15, 3.5, 0.85, -1.35,
                   [(128.0, 0.0), (240.0, 1.0 / 3.0), (480.0, 0.5)]),
    "VELVIA50": ("Fujichrome Velvia 50", 50, 5500, True, 0.15, 3.8, 1.0, -1.25,
                 [(1.0, 0.0), (4.0, 1.0 / 3.0), (8.0, 0.5), (16.0, 2.0 / 3.0), (32.0, 1.0)]),
    "PORTRA400": ("Kodak Portra 400 (扫描)", 400, 5500, False, 0.0, 2.6, 0.42, -1.9,
                  [(1.0, 0.0), (10.0, 0.5), (100.0, 1.5)]),
    "HP5": ("Ilford HP5+ (扫描)", 400, 5500, False, 0.0, 2.4, 0.5, -1.7,
            [(1.0, 0.0), (10.0, 1.2), (100.0, 2.8)]),
    "DIGITAL": ("数码 / 无胶片曲线", 100, 5500, None, 0, 0, 0, 0, [(1.0, 0.0)]),
    # --- more films (appended: saved files store the list position) ---
    # reciprocity: manufacturer data where published, otherwise conservative estimates
    "VELVIA100": ("Fujichrome Velvia 100", 100, 5500, True, 0.15, 3.7, 0.95, -1.28,
                  [(60.0, 0.0), (240.0, 1.0 / 3.0), (480.0, 0.5)]),
    "PORTRA160": ("Kodak Portra 160 (扫描)", 160, 5500, False, 0.0, 2.6, 0.40, -1.95,
                  [(1.0, 0.0), (10.0, 0.5), (100.0, 1.5)]),
    "PORTRA800": ("Kodak Portra 800 (扫描)", 800, 5500, False, 0.0, 2.6, 0.45, -1.85,
                  [(1.0, 0.0), (10.0, 0.5), (100.0, 1.5)]),
    "EKTAR100": ("Kodak Ektar 100 (扫描)", 100, 5500, False, 0.0, 2.8, 0.50, -1.75,
                 [(1.0, 0.0), (10.0, 0.5), (100.0, 1.5)]),
    "GOLD200": ("Kodak Gold 200 (扫描)", 200, 5500, False, 0.0, 2.6, 0.48, -1.8,
                [(1.0, 0.0), (10.0, 1.0), (100.0, 2.0)]),
    "ULTRAMAX400": ("Kodak UltraMax 400 (扫描)", 400, 5500, False, 0.0, 2.6, 0.48, -1.8,
                    [(1.0, 0.0), (10.0, 1.0), (100.0, 2.0)]),
    "C200": ("Fujifilm 200 / C200 (扫描)", 200, 5500, False, 0.0, 2.6, 0.47, -1.8,
             [(2.0, 0.0), (16.0, 0.5), (64.0, 1.0)]),
    "SUPERIA400": ("Fujicolor Superia X-TRA 400 (扫描)", 400, 5500, False, 0.0, 2.6, 0.48, -1.8,
                   [(4.0, 0.0), (16.0, 0.5), (64.0, 1.0)]),
    "CINESTILL800T": ("CineStill 800T (灯光片, 扫描)", 800, 3200, False, 0.0, 2.5, 0.47, -1.8,
                      [(1.0, 0.0), (2.0, 1.0 / 3.0), (10.0, 1.0), (30.0, 1.5)]),
    "VISION3_500T": ("Kodak Vision3 500T 电影负片 (灯光片, 扫描)", 500, 3200, False, 0.0, 2.7, 0.40, -2.0,
                     [(1.0, 0.0), (10.0, 0.5), (100.0, 1.5)]),
    "TRIX400": ("Kodak Tri-X 400 (黑白, 扫描)", 400, 5500, False, 0.0, 2.4, 0.52, -1.7,
                [(0.1, 0.0), (1.0, 1.0), (10.0, 2.0), (100.0, 3.0)]),
    "TMAX100": ("Kodak T-Max 100 (黑白, 扫描)", 100, 5500, False, 0.0, 2.5, 0.50, -1.75,
                [(0.1, 0.0), (1.0, 1.0 / 3.0), (10.0, 0.5), (100.0, 1.0)]),
    "TMAX400": ("Kodak T-Max 400 (黑白, 扫描)", 400, 5500, False, 0.0, 2.5, 0.50, -1.75,
                [(0.1, 0.0), (1.0, 1.0 / 3.0), (10.0, 0.5), (100.0, 1.5)]),
    "FP4": ("Ilford FP4+ 125 (黑白, 扫描)", 125, 5500, False, 0.0, 2.4, 0.50, -1.75, [(1.0, 0.0), (10.0, 0.86), (100.0, 1.73)]),
    "DELTA100": ("Ilford Delta 100 (黑白, 扫描)", 100, 5500, False, 0.0, 2.5, 0.50, -1.75, [(1.0, 0.0), (10.0, 0.86), (100.0, 1.73)]),
    "DELTA400": ("Ilford Delta 400 (黑白, 扫描)", 400, 5500, False, 0.0, 2.4, 0.50, -1.72, [(1.0, 0.0), (10.0, 1.36), (100.0, 2.72)]),
    "DELTA3200": ("Ilford Delta 3200 (黑白, 扫描)", 3200, 5500, False, 0.0, 2.2, 0.55, -1.6, [(1.0, 0.0), (10.0, 1.1), (100.0, 2.19)]),
    "PANF50": ("Ilford Pan F+ 50 (黑白, 扫描)", 50, 5500, False, 0.0, 2.6, 0.55, -1.75, [(1.0, 0.0), (10.0, 1.1), (100.0, 2.19)]),
    "ACROS100": ("Fujifilm Neopan Acros 100 II (黑白, 扫描)", 100, 5500, False, 0.0, 2.5, 0.50, -1.75,
                 [(120.0, 0.0), (1000.0, 0.5)]),
    "FOMAPAN100": ("Fomapan 100 (黑白, 扫描)", 100, 5500, False, 0.0, 2.4, 0.52, -1.7,
                   [(0.5, 0.0), (1.0, 1.0), (10.0, 2.0), (100.0, 3.3)]),
    "FOMAPAN400": ("Fomapan 400 (黑白, 扫描)", 400, 5500, False, 0.0, 2.3, 0.52, -1.7,
                   [(0.5, 0.0), (1.0, 1.0), (10.0, 2.0), (100.0, 3.3)]),
}

# Colour character after the curve: (saturation, RGB gain). Black-and-white = 0 saturation.
# Rough looks for a preview, not colour science.
FILM_LOOK = {
    "E100": (1.05, (1.0, 1.0, 1.0)), "PROVIA100F": (1.0, (1.0, 1.0, 1.0)),
    "VELVIA50": (1.35, (1.0, 0.98, 1.02)), "VELVIA100": (1.25, (1.0, 0.99, 1.01)),
    "PORTRA160": (0.85, (1.02, 1.0, 0.97)), "PORTRA400": (0.9, (1.02, 1.0, 0.97)),
    "PORTRA800": (0.95, (1.03, 1.0, 0.96)), "EKTAR100": (1.2, (1.03, 1.0, 0.98)),
    "GOLD200": (1.05, (1.06, 1.0, 0.9)), "ULTRAMAX400": (1.05, (1.04, 1.0, 0.93)),
    "C200": (0.95, (0.98, 1.02, 1.0)), "SUPERIA400": (1.05, (0.97, 1.02, 0.99)),
    "CINESTILL800T": (1.0, (1.0, 0.99, 1.02)), "VISION3_500T": (0.9, (1.0, 1.0, 1.0)),
    "HP5": (0.0, (1, 1, 1)), "TRIX400": (0.0, (1, 1, 1)), "TMAX100": (0.0, (1, 1, 1)),
    "TMAX400": (0.0, (1, 1, 1)), "FP4": (0.0, (1, 1, 1)), "DELTA100": (0.0, (1, 1, 1)),
    "DELTA400": (0.0, (1, 1, 1)), "DELTA3200": (0.0, (1, 1, 1)), "PANF50": (0.0, (1, 1, 1)),
    "ACROS100": (0.0, (1, 1, 1)), "FOMAPAN100": (0.0, (1, 1, 1)), "FOMAPAN400": (0.0, (1, 1, 1)),
}


# Split toning: (shadow RGB gain, highlight RGB gain), blended by brightness.
# Rough characters of each stock for the preview: not colour science.
FILM_TONE = {
    "E100": ((0.98, 1.0, 1.03), (1.0, 1.0, 0.99)),          # clean, slightly cool shadows
    "PROVIA100F": ((0.99, 1.0, 1.02), (1.0, 1.0, 1.0)),
    "VELVIA50": ((1.03, 0.96, 1.04), (1.02, 1.0, 0.97)),    # magenta shadows, warm highlights
    "VELVIA100": ((1.02, 0.97, 1.03), (1.02, 1.0, 0.98)),
    "PORTRA160": ((0.97, 1.0, 1.02), (1.03, 1.0, 0.96)),    # cyan-ish shadows, warm skin highlights
    "PORTRA400": ((0.97, 1.0, 1.02), (1.03, 1.01, 0.96)),
    "PORTRA800": ((0.96, 1.0, 1.03), (1.04, 1.01, 0.95)),
    "EKTAR100": ((0.98, 0.99, 1.03), (1.03, 1.0, 0.97)),    # deep blues, punchy reds
    "GOLD200": ((1.0, 0.99, 0.96), (1.06, 1.02, 0.9)),      # warm all over, yellow highlights
    "ULTRAMAX400": ((0.99, 1.0, 0.98), (1.04, 1.01, 0.93)),
    "C200": ((0.97, 1.02, 1.0), (1.0, 1.02, 0.98)),         # Fuji greens
    "SUPERIA400": ((0.96, 1.03, 1.01), (1.0, 1.01, 0.99)),
    "CINESTILL800T": ((0.95, 1.0, 1.06), (1.04, 0.99, 0.98)),  # tungsten film: teal shadows, warm glows
    "VISION3_500T": ((0.97, 1.0, 1.03), (1.02, 1.0, 0.98)),
}


def film_tone(film):
    return FILM_TONE.get(film, ((1.0, 1.0, 1.0), (1.0, 1.0, 1.0)))


def film_look(film_id):
    return FILM_LOOK.get(film_id, (1.0, (1.0, 1.0, 1.0)))


def reciprocity_stops(film_id, t):
    recip = FILMS[film_id][8]
    if t <= recip[0][0]:
        return recip[0][1]
    for (t0, s0), (t1, s1) in zip(recip, recip[1:]):
        if t <= t1:
            u = (math.log(t) - math.log(t0)) / (math.log(t1) - math.log(t0))
            return s0 + u * (s1 - s0)
    # beyond the table: extrapolate the last segment
    if len(recip) >= 2:
        (t0, s0), (t1, s1) = recip[-2], recip[-1]
        if t1 > t0:
            u = (math.log(t) - math.log(t0)) / (math.log(t1) - math.log(t0))
            return s0 + u * (s1 - s0)
    return recip[-1][1]


SHUTTERS = THIRD_SHUTTERS       # the shutter menu: marked speeds in third stops


def true_shutter(marked):
    """The time a marked speed really stands for: speeds are rounded labels of 2^(n/3) s
    (1/60 is 1/64, 1/125 is 1/128, 15 s is 16 s), as light meters count them."""
    import math
    if marked <= 0:
        return marked
    return 2.0 ** (round(3.0 * math.log2(marked)) / 3.0)
# marked f-numbers in third stops, as on lenses and light meters; true value = 2^(k/6)
APERTURES = [1.0, 1.1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.5, 2.8, 3.2, 3.5, 4, 4.5, 5, 5.6, 6.3, 7.1, 8, 9, 10,
             11, 13, 14, 16, 18, 20, 22, 25, 29, 32, 36, 40, 45, 51, 57, 64, 72, 80, 90, 101, 114, 128,
             144, 161, 180, 203, 228, 256]


def _true_marked_aperture(m):
    import math
    return 2.0 ** (round(6.0 * math.log2(m)) / 6.0)


def true_aperture(n):
    """The f-number a marked one stands for (f/11 is 11.3, f/22 is 22.6); any other value is kept."""
    for m in APERTURES:
        if abs(n - m) <= 0.006 * m:
            return _true_marked_aperture(m)
    return n


def marked_aperture(n, tolerance=0.17):
    """The marked third-stop f-number whose true value is n (within tolerance stops), else None."""
    import math
    if n <= 0:
        return None
    best = min(APERTURES, key=lambda m: abs(math.log2(_true_marked_aperture(m) / n)))
    return best if 2.0 * abs(math.log2(_true_marked_aperture(best) / n)) <= tolerance else None


def snap_aperture(n):
    """Nearest marked third stop, for setting the lens."""
    m = marked_aperture(n, 1.0)
    return float(m) if m is not None else n
