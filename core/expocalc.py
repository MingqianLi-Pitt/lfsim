# SPDX-License-Identifier: GPL-3.0-or-later
"""Exposure arithmetic: shutter, filters, reciprocity, zones, lighting ratios. No Blender."""

from . import units


def shutter_seconds(s):
    return s.custom_shutter if s.use_custom_shutter else units.true_shutter(float(s.shutter))


def filters(s):
    out = []
    for fid in (s.filter1, s.filter2):
        if fid != "NONE":
            out.append(units.LENS_FILTERS[fid])
    return out


def filter_loss_stops(s):
    return sum(f[2] for f in filters(s))


def filter_mired(s):
    return sum(f[1] for f in filters(s))


def reciprocity(s):
    if not s.include_reciprocity:
        return 0.0
    return units.reciprocity_stops(s.film, shutter_seconds(s))


LATITUDE = {
    # film reversal: (shadow limit, highlight limit) in stops from mid grey
    True: (-3.0, 2.3),
    False: (-4.0, 5.0),
    None: (-6.0, 3.0),
}


ROMAN = ("0", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")


def zone_name(stops):
    z = max(0, min(10, int(round(5 + stops))))
    return ROMAN[z] + " 区"


def ratio_advice(stops):
    if stops < 0.7:
        return "很平 (1:1~1:1.6)：阴天感、证件照感"
    if stops < 1.3:
        return "柔和 (约 1:2)：人像的安全区"
    if stops < 2.3:
        return "有立体感 (约 1:3~1:4)：正片上暗部还有细节"
    if stops < 3.3:
        return "强烈 (约 1:8)：正片暗部会很深"
    return "极强：E100 暗部基本没有细节"


ZONE_COLOURS = [
    # (upper bound in stops from mid grey, colour, label)
    (-4.0, (0.05, 0.0, 0.10), "< −4"),
    (-3.0, (0.35, 0.05, 0.55), "−4~−3"),
    (-2.0, (0.10, 0.20, 0.85), "−3~−2"),
    (-1.0, (0.10, 0.65, 0.90), "−2~−1"),
    (-0.33, (0.10, 0.55, 0.35), "−1~−⅓"),
    (0.33, (0.25, 0.80, 0.25), "中灰 ±⅓"),
    (1.0, (0.65, 0.88, 0.30), "+⅓~+1"),
    (2.0, (0.98, 0.85, 0.15), "+1~+2"),
    (2.5, (1.00, 0.45, 0.05), "+2~+2.5"),
    (99.0, (0.95, 0.0, 0.10), "> +2.5"),
]
