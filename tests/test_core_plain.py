"""Core package works in plain Python (no Blender)."""
import sys, types, datetime, importlib.util, os
import _env
root = _env.ROOT
pkg = types.ModuleType("lfsim"); pkg.__path__ = [root]; sys.modules["lfsim"] = pkg
from lfsim.core import units, optics, sun, expocalc, planning, osm, weather
assert "bpy" not in sys.modules, "core pulled in bpy"
rise, set_ = sun.sun_events(37.80286, -122.44836, datetime.date(2027, 10, 15), -7)["sunrise"]
assert (sun.hm(rise), sun.hm(set_)) == ("07:17", "18:33"), (sun.hm(rise), sun.hm(set_))
print("SF 2027-10-15 sunrise/sunset:", sun.hm(rise), sun.hm(set_))
v = optics.Vector((3, 4, 0)); assert abs(v.length - 5) < 1e-9
print("zone V:", expocalc.zone_name(0))
print("OK core plain, mathutils loaded:", "mathutils" in sys.modules)
