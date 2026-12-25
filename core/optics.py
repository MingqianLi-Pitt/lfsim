# SPDX-License-Identifier: GPL-3.0-or-later
"""View-camera optics: bodies, lenses, formats, focus, depth of field, movement limits. No Blender."""
from .vec import Vector
import math


FORMATS = {
    # id: (label, long side mm, short side mm)
    "4X5": ("4×5 in (120×95 mm image)", 120.0, 95.0),
    "5X7": ("5×7 in (170×120 mm image)", 170.0, 120.0),
    "8X10": ("8×10 in (245×194 mm image)", 245.0, 194.0),
    "6X9": ("6×9 cm roll film", 84.0, 56.0),
    "6X7": ("6×7 cm roll film", 70.0, 56.0),
}


# No camera bodies: the add-on doesn't model a particular camera. Each film format
# brings generic defaults (longest bellows, movement limits) that you can edit.
# id: (label, film format, longest bellows mm, note)
BODIES = {
    "CUSTOM": ("自定义", None, 0.0, ""),
    "GENERIC_45": ("4×5", "4X5", 500.0, ""),
    "GENERIC_57": ("5×7", "5X7", 550.0, ""),
    "GENERIC_810": ("8×10", "8X10", 650.0, ""),
    "ROLL_69_ON_45": ("4×5 + 6×9 胶卷后背", "6X9", 500.0, "画幅变小，同样的镜头看起来更长"),
    "ROLL_67_ON_45": ("4×5 + 6×7 胶卷后背", "6X7", 500.0, "画幅变小，同样的镜头看起来更长"),
}
FORMAT_BODY = {"4X5": "GENERIC_45", "5X7": "GENERIC_57", "8X10": "GENERIC_810",
               "6X9": "ROLL_69_ON_45", "6X7": "ROLL_67_ON_45"}


# Generic movement limits per format (loose; edit them for your camera).
# (front rise up, front fall, front shift ±, front tilt ±, front swing ±,
#  rear rise ±, rear shift ±, rear tilt ±, rear swing ±)  mm / degrees
BODY_LIMITS = {
    "CUSTOM": (100, 100, 100, 45, 45, 100, 100, 45, 45),
    "GENERIC_45": (60, 40, 50, 30, 30, 40, 40, 30, 30),
    "GENERIC_57": (60, 40, 50, 30, 30, 40, 40, 30, 30),
    "GENERIC_810": (70, 50, 60, 30, 30, 50, 50, 30, 30),
    "ROLL_69_ON_45": (60, 40, 50, 30, 30, 40, 40, 30, 30),
    "ROLL_67_ON_45": (60, 40, 50, 30, 30, 40, 40, 30, 30),
}


COC_DEFAULT = {"4X5": 0.10, "5X7": 0.15, "8X10": 0.20, "6X9": 0.05, "6X7": 0.045}


# Lens presets: a starting point. Focal length, maximum aperture and image
# circle can all be edited in ③ after choosing one (the plan then calls it custom).
# id: (label, focal mm, max aperture, image circle mm at infinity)
LENSES = {
    "CUSTOM": ("自定义", None, None, None),
    "GEN_47": ("47 mm · 超广 (f/5.6, 像场 166)", 47.0, 5.6, 166.0),
    "GEN_58": ("58 mm · 超广 (f/5.6, 像场 166)", 58.0, 5.6, 166.0),
    "GEN_65": ("65 mm · 超广 (f/5.6, 像场 170)", 65.0, 5.6, 170.0),
    "GEN_72": ("72 mm · 超广 (f/5.6, 像场 194)", 72.0, 5.6, 194.0),
    "GEN_75": ("75 mm · 广角 (f/5.6, 像场 190)", 75.0, 5.6, 190.0),
    "GEN_80": ("80 mm · 广角 (f/4.5, 像场 200)", 80.0, 4.5, 200.0),
    "GEN_90": ("90 mm · 广角 (f/5.6, 像场 220)", 90.0, 5.6, 220.0),
    "GEN_100": ("100 mm · 广角 (f/5.6, 像场 230)", 100.0, 5.6, 230.0),
    "GEN_110": ("110 mm · 广角 (大像场) (f/5.6, 像场 288)", 110.0, 5.6, 288.0),
    "GEN_115": ("115 mm · 广角 (f/6.8, 像场 240)", 115.0, 6.8, 240.0),
    "GEN_120": ("120 mm · 小广 (f/5.6, 像场 250)", 120.0, 5.6, 250.0),
    "GEN_135": ("135 mm · 标准偏广 (f/5.6, 像场 200)", 135.0, 5.6, 200.0),
    "GEN_150": ("150 mm · 标准 (f/5.6, 像场 230)", 150.0, 5.6, 230.0),
    "GEN_165": ("165 mm · 标准 (f/5.6, 像场 270)", 165.0, 5.6, 270.0),
    "GEN_180": ("180 mm · 标准偏长 (f/5.6, 像场 260)", 180.0, 5.6, 260.0),
    "GEN_200": ("200 mm · 标准偏长 (f/5.6, 像场 280)", 200.0, 5.6, 280.0),
    "GEN_210": ("210 mm · 人像 (f/5.6, 像场 300)", 210.0, 5.6, 300.0),
    "GEN_240": ("240 mm · 人像 (f/5.6, 像场 340)", 240.0, 5.6, 340.0),
    "GEN_250": ("250 mm · 人像 (f/6.3, 像场 340)", 250.0, 6.3, 340.0),
    "GEN_270": ("270 mm · 人像 (f/6.8, 像场 360)", 270.0, 6.8, 360.0),
    "GEN_300": ("300 mm · 长焦 (f/5.6, 像场 380)", 300.0, 5.6, 380.0),
    "GEN_305": ("305 mm · 长焦 (小巧) (f/9, 像场 300)", 305.0, 9, 300.0),
    "GEN_360": ("360 mm · 长焦 (f/6.5, 像场 400)", 360.0, 6.5, 400.0),
    "GEN_400": ("400 mm · 长焦 (f/8, 像场 380)", 400.0, 8, 380.0),
    "GEN_450": ("450 mm · 长焦 (小巧) (f/9, 像场 380)", 450.0, 9, 380.0),
    "GEN_480": ("480 mm · 长焦 (f/8.4, 像场 440)", 480.0, 8.4, 440.0),
    "GEN_500": ("500 mm · 长焦 (f/8, 像场 420)", 500.0, 8, 420.0),
    "GEN_600": ("600 mm · 超长焦 (f/9, 像场 490)", 600.0, 9, 490.0),
    "GEN_720": ("720 mm · 超长焦 (望远型) (f/12, 像场 400)", 720.0, 12, 400.0),
    "GEN_800": ("800 mm · 超长焦 (望远型) (f/12, 像场 420)", 800.0, 12, 420.0),
    # --- types with a character of their own ---
    "SOFT_150": ("150 mm · 柔焦镜头 (f/5.6, 像场 220)", 150.0, 5.6, 220.0),
    "SOFT_250": ("250 mm · 柔焦镜头 (f/5.6, 像场 330)", 250.0, 5.6, 330.0),
    "PORTRAIT_FAST_180": ("180 mm · 大光圈老人像镜 (f/2.5, 像场 180)", 180.0, 2.5, 180.0),
    "PORTRAIT_FAST_300": ("300 mm · 大光圈老人像镜 (f/4.5, 像场 330)", 300.0, 4.5, 330.0),
    "TESSAR_135": ("135 mm · 天塞型老镜头 (f/4.7, 像场 175)", 135.0, 4.7, 175.0),
    "TESSAR_150": ("150 mm · 天塞型老镜头 (f/4.5, 像场 190)", 150.0, 4.5, 190.0),
    "DAGOR_240": ("240 mm · 对称型老镜头 (f/6.8, 像场 360)", 240.0, 6.8, 360.0),
    "MACRO_120": ("120 mm · 微距 (f/5.6, 像场 160)", 120.0, 5.6, 160.0),
    "MACRO_210": ("210 mm · 微距 (f/5.6, 像场 240)", 210.0, 5.6, 240.0),
    # --- convertible plasmats: tick "rear cell only" for the longer focal length ---
    "CONV_150": ("150 mm · 可拆镜头 (后组 265 mm) (f/5.6, 像场 210)", 150.0, 5.6, 210.0),
    "CONV_180": ("180 mm · 可拆镜头 (后组 315 mm) (f/5.6, 像场 250)", 180.0, 5.6, 250.0),
    "CONV_210": ("210 mm · 可拆镜头 (后组 370 mm) (f/5.6, 像场 300)", 210.0, 5.6, 300.0),
    "CONV_240": ("240 mm · 可拆镜头 (后组 420 mm) (f/5.6, 像场 330)", 240.0, 5.6, 330.0),
    "CONV_300": ("300 mm · 可拆镜头 (后组 500 mm) (f/5.6, 像场 380)", 300.0, 5.6, 380.0),
    "CONV_360": ("360 mm · 可拆镜头 (后组 630 mm) (f/6.8, 像场 420)", 360.0, 6.8, 420.0),
}


# Convertible lenses: rear cell alone. (focal, max aperture, image circle, note)
CONVERTIBLE = {
    "CONV_150": (265.0, 12.0, 300.0, "后组单独 = 265 mm：光圈读第二套刻度 (f/12 起)"),
    "CONV_180": (315.0, 12.0, 340.0, "后组单独 = 315 mm：光圈读第二套刻度 (f/12 起)"),
    "CONV_210": (370.0, 12.0, 380.0, "后组单独 = 370 mm：光圈读第二套刻度 (f/12 起)"),
    "CONV_240": (420.0, 12.0, 420.0, "后组单独 = 420 mm：光圈读第二套刻度 (f/12 起)"),
    "CONV_300": (500.0, 12.0, 420.0, "后组单独 = 500 mm：光圈读第二套刻度 (f/12 起)"),
    "CONV_360": (630.0, 12.0, 480.0, "后组单独 = 630 mm：光圈读第二套刻度 (f/12 起)"),
}


def film_size(s):
    _label, long_side, short_side = FORMATS[s.film_format]
    if s.orientation == 'PORTRAIT':
        return short_side, long_side
    return long_side, short_side


def bellows_draw(s):
    if s.bellows_override > 0.0:
        return s.bellows_override
    f = s.focal_length
    d = max(s.focus_distance * 1000.0, f * 1.001)
    return 1.0 / (1.0 / f - 1.0 / d)


FAR_LIMIT_MM = 300000.0


def _conjugate(s, q):
    """Object point (cycles mm) of image point q, or a far point if at/after infinity."""
    f = s.focal_length
    lens = Vector((s.front_shift, s.front_rise, 0.0))
    n = _rts((0, 0, 1), s.front_tilt, s.front_swing)
    si = (lens - q).dot(n)
    d = (lens - q)
    if si <= f * 1.0005:
        return lens + d.normalized() * FAR_LIMIT_MM, True
    so = 1.0 / (1.0 / f - 1.0 / si)
    p = lens + d * (so / si)
    if (p - lens).length > FAR_LIMIT_MM:
        return lens + d.normalized() * FAR_LIMIT_MM, True
    return p, False


def dof_delta(s):
    return s.f_number * s.coc * bellows_draw(s) / s.focal_length


def dof_center(s):
    """Near, focus and far distances (m) along the centre chief ray; None = infinity."""
    w, h, e, ex, ey, nf, s0 = _film_frame(s)
    lens = Vector((s.front_shift, s.front_rise, 0.0))
    res = []
    for off in (-dof_delta(s), 0.0, dof_delta(s)):
        p, inf = _conjugate(s, s0 + nf * off)
        res.append(None if inf else (p - lens).length / 1000.0)
    return res


def hyperfocal_m(s):
    f = s.focal_length
    return (f * f / (s.f_number * s.coc) + f) / 1000.0


def diffraction_mm(s):
    n_eff = s.f_number * bellows_draw(s) / s.focal_length
    return 2.44 * 0.00055 * n_eff


def limit_violations(s):
    out = []
    checks = (
        ("前组升", s.front_rise, s.lim_front_rise, "mm", True),
        ("前组降", -s.front_rise, s.lim_front_fall, "mm", True),
        ("前组移", abs(s.front_shift), s.lim_front_shift, "mm", False),
        ("前组俯仰", abs(s.front_tilt), s.lim_front_tilt, "°", False),
        ("前组摇摆", abs(s.front_swing), s.lim_front_swing, "°", False),
        ("后组升降", abs(s.rear_rise), s.lim_rear_rise, "mm", False),
        ("后组移", abs(s.rear_shift), s.lim_rear_shift, "mm", False),
        ("后组俯仰", abs(s.rear_tilt), s.lim_rear_tilt, "°", False),
        ("后组摇摆", abs(s.rear_swing), s.lim_rear_swing, "°", False),
    )
    for name, val, lim, unit, _signed in checks:
        if val > lim + 1e-6:
            out.append("%s %.1f%s > %.0f%s" % (name, val, unit, lim, unit))
    return out


def lens_preset_values(s):
    """(focal, max aperture, image circle) the chosen preset would give, or None."""
    if s.lens not in LENSES or LENSES[s.lens][1] is None:
        return None
    if getattr(s, "lens_rear_only", False) and s.lens in CONVERTIBLE:
        return CONVERTIBLE[s.lens][:3]
    return LENSES[s.lens][1:4]


def lens_edited(s):
    v = lens_preset_values(s)
    return v is None or any(abs(a - b) > 0.05 for a, b in zip(v, (s.focal_length, s.max_aperture, s.image_circle)))


def lens_label(s):
    if s.lens == "CUSTOM" or lens_edited(s):
        base = s.lens_name or "自定义"
        return "%s %.0f mm f/%g (像场 %.0f)" % (base, s.focal_length, round(s.max_aperture, 1), s.image_circle)
    if getattr(s, "lens_rear_only", False) and s.lens in CONVERTIBLE:
        f, n, _ic, _note = CONVERTIBLE[s.lens]
        return "%s · 只用后组 %.0f mm f/%g" % (LENSES[s.lens][0], f, n)
    return LENSES[s.lens][0]


def camera_warnings(s):
    out = []
    e = bellows_draw(s)
    w, h = film_size(s)
    if s.max_bellows > 0 and e > s.max_bellows:
        out.append("皮腔 %.0f mm 超过最长 %.0f mm" % (e, s.max_bellows))
    ox = abs(s.front_shift - s.rear_shift) + w / 2.0
    oy = abs(s.front_rise - s.rear_rise) + h / 2.0
    need = 2.0 * math.hypot(ox, oy)
    have = s.image_circle * e / s.focal_length
    if need > have:
        out.append("像场不够：需要 %.0f mm，镜头只有 %.0f mm (四角会黑)" % (need, have))
    if s.f_number < s.max_aperture - 1e-3:
        out.append("光圈比镜头最大光圈 f/%.1f 还大" % s.max_aperture)
    if diffraction_mm(s) > s.coc:
        out.append("衍射斑 %.3f mm 大于弥散圆，会变软" % diffraction_mm(s))
    out += ["超出机身极限：" + b for b in limit_violations(s)]
    return out


def _rts(v, tilt_deg, swing_deg):
    a = math.radians(tilt_deg)
    b = math.radians(swing_deg)
    x, y, z = v
    y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
    x, z = x * math.cos(b) + z * math.sin(b), -x * math.sin(b) + z * math.cos(b)
    return Vector((x, y, z))


def _film_frame(s):
    w, h = film_size(s)
    e = bellows_draw(s)
    ex = _rts((1, 0, 0), -s.rear_tilt, s.rear_swing)
    ey = _rts((0, 1, 0), -s.rear_tilt, s.rear_swing)
    s0 = Vector((s.rear_shift, s.rear_rise, -e))
    return w, h, e, ex, ey, ex.cross(ey), s0
