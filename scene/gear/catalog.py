# SPDX-License-Identifier: GPL-3.0-or-later
"""The gear library (built-in plus the user's own file), menus and presets."""

import json
import math
import os
import bpy
from ... import paths
from ...core import units


DB_FILE = paths.data("gear_db.json")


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


def gear_enum(section, filt=None):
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
    return gear_enum("heads")


def modifier_items(self, context):
    return gear_enum("modifiers")


def reflector_items(self, context):
    return gear_enum("reflectors")


def face_items(self, context):
    return gear_enum("reflector_faces")


def stand_items(self, context):
    return gear_enum("stands")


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


EMITTERS = (('LED', "LED", "Same colour at any power"),
            ('TUNGSTEN', "钨丝灯", "Gets warmer when dimmed (about 8% lower K per stop)"),
            ('HMI', "镝灯 (HMI)", "Daylight; same colour at any power"),
            ('RGB', "RGB 灯", "White at any colour temperature, or coloured light"))
