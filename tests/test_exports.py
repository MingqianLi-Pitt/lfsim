"""Every exporter runs and writes a complete page (plan, project plan, shot sheet, all shots, contact sheet, sweep)."""
import sys, os, glob, time
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="地点 A", person="P", height=1.6)
sc = bpy.context.scene; s = sc.lfsim_sky
s.latitude, s.longitude, s.tz_name = 37.8, -122.45, "America/Los_Angeles"
s.year, s.month, s.day, s.hour = 2027, 10, 15, 16.0
sc.render.resolution_x, sc.render.resolution_y = 240, 300; sc.cycles.samples = 4
bpy.ops.lfsim.measure()
bpy.ops.lfsim.shot_add(); s.hour = 17.5; bpy.ops.lfsim.shot_add()
OUT = "/tmp/lfsim_shots"

def newest(before):
    fs = [f for f in glob.glob(OUT + "/**/*.html", recursive=True) if os.path.getmtime(f) >= before]
    return max(fs, key=os.path.getmtime) if fs else None

def check(label, call):
    t0 = time.time() - 1
    try:
        r = call()
    except Exception as ex:
        print("TEST FAIL", label, repr(ex)); return
    f = newest(t0) or sc.get("lfsim_compare_path") or sc.get("lfsim_plan_path")
    txt = open(f, encoding="utf-8").read() if f and os.path.exists(f) else ""
    ok = r == {'FINISHED'} and txt.startswith("<!DOCTYPE html>") and txt.rstrip().endswith("</html>") and txt.count("<style>") == 1 and "<h1>" in txt
    print("TEST", "ok  " if ok else "FAIL", label, r, os.path.basename(f or "-"), len(txt), "bytes, imgs", txt.count("<img"))

check("plan", lambda: bpy.ops.lfsim.export_plan(long_side=200, open_browser=False))
check("project plan", lambda: bpy.ops.lfsim.export_project_plan(long_side=200, open_browser=False))
check("shot sheet", lambda: bpy.ops.lfsim.export_shot(open_browser=False))
check("all shots", lambda: bpy.ops.lfsim.shot_export_all(open_browser=False, meter=False))
check("compare", lambda: bpy.ops.lfsim.compare(mode="TIME", start_hour=16.0, end_hour=16.5, step_minutes=30, long_side=120, samples=4))
check("sweep", lambda: bpy.ops.lfsim.time_sweep(days=1, hour_from=16.0, hour_to=17.0, step_min=60, long_side=120, weather="SCENE"))
