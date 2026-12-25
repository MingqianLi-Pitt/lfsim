import sys, os, glob, re
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="地点 A", person="P", height=1.6)
sc = bpy.context.scene; s = sc.lfsim_sky
s.latitude, s.longitude, s.tz_name = 37.8, -122.45, "America/Los_Angeles"
s.year, s.month, s.day, s.hour = 2027, 10, 15, 16.0
sc.render.resolution_x, sc.render.resolution_y = 300, 375; sc.cycles.samples = 4
bpy.ops.lfsim.measure()
r = bpy.ops.lfsim.time_sweep(days=2, hour_from=16.0, hour_to=18.0, step_min=60, long_side=120, weather="BOTH")
f = sorted(glob.glob("/tmp/lfsim_shots/*扫描*.html") + glob.glob("/tmp/lfsim_shots/time_sweep*.html"), key=os.path.getmtime)[-1]
t = open(f, encoding="utf-8").read()
print("TEST sweep", r, os.path.basename(f), "imgs", t.count("<img"), "rows", t.count("<tr>"), "restored", s.hour, s.day)
print("TEST cell", re.findall(r"<div>([^<]*<br>[^<]*)</div>", t)[:2])
from bl_ext.user_default.lfsim.scene import shots
import bl_ext.user_default.lfsim.core.planning as LF_planning
e1 = {"name": "a", "scene": "A", "lat": 37.80, "lon": -122.45, "date": "2027-10-15", "hour": 17.0, "cond": "", "exp": "", "sheets": 2, "sunset": 18.5, "bh_end": 19.0, "bh_start": 18.6}
e2 = dict(e1, name="b", scene="B", lat=37.81, hour=17.3)
e3 = dict(e1, name="c", hour=18.7); e4 = dict(e1, name="d", hour=18.8)
print("TEST schedule", re.findall(r"<td>([^<]*(?:步行|蓝调|walk|blue)[^<]*)</td>", LF_planning.schedule_html([e1, e2, e3, e4])))
sc.lfsim_shot.name = "镜头 1"; bpy.ops.lfsim.shot_add()
sc.lfsim_shot.render_preview = False
r = bpy.ops.lfsim.export_plan()
f = sorted(glob.glob("/tmp/lfsim_shots/*.html"), key=os.path.getmtime)[-1]
t = open(f, encoding="utf-8").read()
print("TEST plan", r, os.path.basename(f), "conversion" , re.findall(r"(?:现场读数不一样时|When the reading differs)[^<]*</th><td>[^<]{0,120}", t)[:1], "credit", "OpenStreetMap" in t)
