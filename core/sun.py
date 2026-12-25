# SPDX-License-Identifier: GPL-3.0-or-later
"""Sun position, twilight times, sky illuminance model and local time zones. No Blender."""
from .vec import Vector
import datetime

from . import units
import math


CONDITIONS = [
    ("CLEAR", "晴", ""),
    ("LIGHT_OVERCAST", "薄云 (太阳隐约)", ""),
    ("OVERCAST", "阴天", ""),
    ("HEAVY_OVERCAST", "厚阴天", ""),
]


GROUNDS = {
    # id: (label, albedo, colour of the LFSim ground material)
    "GRASS": ("草地 (冬季)", 0.15, (0.12, 0.13, 0.08)),
    "ASPHALT": ("沥青 / 石板", 0.12, (0.11, 0.11, 0.11)),
    "CONCRETE": ("水泥 / 浅色铺地", 0.30, (0.31, 0.30, 0.28)),
    "SNOW": ("积雪", 0.80, (0.80, 0.81, 0.83)),
}


def _julian(dt_utc):
    a = (14 - dt_utc.month) // 12
    y = dt_utc.year + 4800 - a
    m = dt_utc.month + 12 * a - 3
    jdn = dt_utc.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    frac = (dt_utc.hour - 12) / 24.0 + dt_utc.minute / 1440.0 + dt_utc.second / 86400.0
    return jdn + frac


def solar_position(lat, lon, dt_local, tz):
    """Altitude and azimuth (degrees, azimuth clockwise from north)."""
    dt_utc = dt_local - datetime.timedelta(hours=tz)
    jd = _julian(dt_utc)
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + math.sin(2 * mr) * (0.019993 - 0.000101 * t) + math.sin(3 * mr) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    eps0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
    eps = math.radians(eps0 + 0.00256 * math.cos(math.radians(omega)))
    decl = math.asin(math.sin(eps) * math.sin(math.radians(app_long)))
    y = math.tan(eps / 2) ** 2
    l0r = math.radians(l0)
    eqt = 4 * math.degrees(y * math.sin(2 * l0r) - 2 * e * math.sin(mr)
                           + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
                           - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    minutes_utc = dt_utc.hour * 60 + dt_utc.minute + dt_utc.second / 60.0
    tst = (minutes_utc + eqt + 4 * lon) % 1440.0
    ha = math.radians(tst / 4.0 - 180.0)
    latr = math.radians(lat)
    cosz = math.sin(latr) * math.sin(decl) + math.cos(latr) * math.cos(decl) * math.cos(ha)
    cosz = max(-1.0, min(1.0, cosz))
    zen = math.acos(cosz)
    alt = 90.0 - math.degrees(zen)
    az = math.degrees(math.atan2(math.sin(ha),
                                 math.cos(ha) * math.sin(latr) - math.tan(decl) * math.cos(latr))) + 180.0
    # atmospheric refraction (Bennett), small near the horizon
    if alt > -1.0:
        alt += 1.02 / math.tan(math.radians(alt + 10.3 / (alt + 5.11))) / 60.0
    return alt, az % 360.0


def sun_events(lat, lon, date, tz):
    """Local times (hours) for sunrise/sunset and twilight limits."""
    alts = []
    for i in range(0, 24 * 60 + 1, 2):
        dt = datetime.datetime(date.year, date.month, date.day) + datetime.timedelta(minutes=i)
        alts.append((i / 60.0, solar_position(lat, lon, dt, tz)[0]))
    out = {}
    for name, level in (("sunrise", -0.833), ("golden_end", 6.0), ("bh_start", -4.0),
                        ("civil", -6.0), ("bh_end", -8.0)):
        rises, sets = [], []
        for (h0, a0), (h1, a1) in zip(alts, alts[1:]):
            if (a0 - level) * (a1 - level) < 0:
                hh = h0 + (level - a0) / (a1 - a0) * (h1 - h0)
                (rises if a1 > a0 else sets).append(hh)
        out[name] = (rises[0] if rises else None, sets[0] if sets else None)
    noon = max(alts, key=lambda p: p[1])
    out["noon"] = noon
    return out


def hm(h):
    if h is None:
        return "--:--"
    m = int(round(h * 60))
    return "%02d:%02d" % (m // 60, m % 60)


_TWILIGHT = [(-18, 0.0008), (-12, 0.012), (-10, 0.12), (-8, 1.0), (-6, 8.0),
             (-4, 55.0), (-2, 220.0), (0, 700.0), (2, 2200.0), (4, 4900.0)]


def _clear_diffuse(h):
    if h >= 4.0:
        return 800.0 + 15500.0 * math.sqrt(math.sin(math.radians(h)))
    if h <= _TWILIGHT[0][0]:
        return _TWILIGHT[0][1]
    for (h0, e0), (h1, e1) in zip(_TWILIGHT, _TWILIGHT[1:]):
        if h <= h1:
            u = (h - h0) / (h1 - h0)
            return 10 ** (math.log10(e0) + u * (math.log10(e1) - math.log10(e0)))
    return _TWILIGHT[-1][1]


def _clear_beam(h):
    if h <= 0.3:
        return 0.0
    s = math.sin(math.radians(h))
    return 127500.0 * math.exp(-0.21 / s)


def _overcast_diffuse(h, factor):
    f4 = 300.0 + 21000.0 * math.sin(math.radians(4.0))
    if h >= 4.0:
        e = 300.0 + 21000.0 * math.sin(math.radians(h))
    else:
        e = _clear_diffuse(h) * f4 / _clear_diffuse(4.0)
    return e * factor


def _lerp(a, b, u):
    u = max(0.0, min(1.0, u))
    return a + (b - a) * u


def sun_cct(h):
    return 2000.0 + 3700.0 * (1.0 - math.exp(-max(h, 0.0) / 9.0))


def sky_model(h, condition):
    """Return a dict of photometric targets and shape parameters."""
    if condition == "CLEAR":
        ed = _clear_diffuse(h)
        beam = _clear_beam(h)
        zen = _lerp(20000.0, 12000.0, (h + 8.0) / 18.0)
        hor = _lerp(9000.0, 7000.0, h / 20.0)
        glow_frac = _lerp(0.35, 0.10, h / 25.0) if h > -8 else 0.1
        glow_cct = sun_cct(max(h, 0.5)) if h > -2 else _lerp(2400.0, 3200.0, (h + 2.0) / 2.0)
        b = -0.5
        angle = 0.53
        sat_z, sat_h = (0.55, 0.2) if h > 0 else (0.7, 0.3)
    else:
        factor = {"LIGHT_OVERCAST": 1.7, "OVERCAST": 1.0, "HEAVY_OVERCAST": 0.45}[condition]
        ed = _overcast_diffuse(h, factor)
        beam = _clear_beam(h) * (0.15 if condition == "LIGHT_OVERCAST" else 0.0)
        zen = _lerp(9500.0, 6500.0, (h + 4.0) / 14.0)
        hor = _lerp(8500.0, 6800.0, (h + 4.0) / 14.0)
        glow_frac = {"LIGHT_OVERCAST": 0.12, "OVERCAST": 0.05, "HEAVY_OVERCAST": 0.02}[condition]
        glow_cct = _lerp(4500.0, 6000.0, h / 15.0)
        b = 2.0 if condition != "LIGHT_OVERCAST" else 1.2
        angle = 12.0
        sat_z, sat_h = (0.08, 0.03) if condition == "LIGHT_OVERCAST" else (0.0, 0.0)
        if h < 0:
            sat_z, sat_h = sat_z + 0.15, sat_h + 0.05
    return dict(sat_z=sat_z, sat_h=sat_h, diffuse_lux=ed, beam_lux=beam, sun_cct=sun_cct(h), zenith_cct=zen,
                horizon_cct=hor, glow_frac=glow_frac, glow_cct=glow_cct, glow_pow=4.0,
                b=b, sun_angle=angle)


_SKY_BLUE = (0.10, 0.27, 1.0)


def _saturate(rgb, amount):
    """Mix a luminance-normalised colour toward clear-sky blue (Rayleigh
    skies lie well beyond the blackbody locus)."""
    lb = sum(units.LUMA[i] * _SKY_BLUE[i] for i in range(3))
    blue = [c / lb for c in _SKY_BLUE]
    c = [rgb[i] * (1 - amount) + blue[i] * amount for i in range(3)]
    lum = sum(units.LUMA[i] * c[i] for i in range(3))
    return tuple(x / lum for x in c)


def _sky_shape_integrals(b, glow_pow, sun_dir):
    """Horizontal irradiance for Lz = 1 (base) and G = 1 (glow)."""
    c = Vector((sun_dir.x, sun_dir.y, max(sun_dir.z, 0.0) + 0.05)).normalized()
    nt, npz = 30, 72
    eb = eg = 0.0
    for i in range(nt):
        th = (i + 0.5) / nt * (math.pi / 2)
        z = math.cos(th)
        st = math.sin(th)
        dw = (math.pi / 2 / nt) * (2 * math.pi / npz) * st
        base = (1.0 + b * z) / (1.0 + b)
        for j in range(npz):
            ph = (j + 0.5) / npz * 2 * math.pi
            d = Vector((st * math.cos(ph), st * math.sin(ph), z))
            g = max(d.dot(c), 0.0) ** glow_pow
            eb += base * z * dw
            eg += g * z * dw
    return eb, eg, c


def current_datetime(s):
    h = int(s.hour) % 24
    m = int(round((s.hour - int(s.hour)) * 60))
    if m >= 60:
        h, m = h + 1, m - 60
    day = max(1, min(s.day, 28 if s.month == 2 else 30 if s.month in (4, 6, 9, 11) else 31))
    return datetime.datetime(s.year, s.month, day, h % 24, m)


def _zone(s):
    if not s.tz_name:
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(s.tz_name)
    except Exception:
        return None


def utc_offset(s, when=None):
    """Hours from UTC at the local date/time of the settings (or `when`):
    daylight saving included when the time zone is known."""
    z = _zone(s)
    if z is None:
        return s.utc_offset
    d = (when or current_datetime(s)).replace(tzinfo=z)
    return d.utcoffset().total_seconds() / 3600.0


def is_dst(s):
    z = _zone(s)
    if z is None:
        return False
    d = current_datetime(s).replace(tzinfo=z).dst()
    return bool(d and d.total_seconds())
