import sys, time
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
from bl_ext.user_default.lfsim.scene import sky
from bl_ext.user_default.lfsim.ui import overview as ui
from bl_ext.user_default.lfsim.scene import meter
from bl_ext.user_default.lfsim.scene import gear
import bl_ext.user_default.lfsim.core.sun as LF_sun
print("TEST project", bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="A", person="P", height=1.6))
sc = bpy.context.scene; s = sc.lfsim_sky
s.latitude, s.longitude, s.tz_name = 37.8029, -122.4484, "America/Los_Angeles"
for (m, d) in ((3, 20), (10, 15), (12, 15)):
    s.month, s.day, s.hour = m, d, 12.0
    ev = LF_sun.sun_events(s.latitude, s.longitude, LF_sun.current_datetime(s).date(), LF_sun.utc_offset(s))
    print("TEST SF %d/%d offset %+.0f dst %s events %s" % (m, d, LF_sun.utc_offset(s), LF_sun.is_dst(s),
          {k: (LF_sun.hm(v) if isinstance(v, float) else v) for k, v in list(ev.items())[:3]}))
s.tz_name = ""; s.utc_offset = -8
print("TEST manual offset", LF_sun.utc_offset(s))
print("TEST gpu line", sc.get("lfsim_gpu"))
sc.render.resolution_x, sc.render.resolution_y = 400, 500; sc.cycles.samples = 4
for look in ("RENDER", "FILM", "FALSE", "GG"):
    t = time.time(); r = bpy.ops.lfsim.preview_render(look=look, long_side=200)
    print("TEST preview", look, r, "%.1fs" % (time.time()-t), "restored pct", sc.render.resolution_percentage, "look", sc.lfsim_preview, "gg", sc.lfsim_gg.enabled, "film", sc.lfsim_film.enabled)
print("TEST view enum", sc.lfsim_view)
ld = bpy.data.lights.new("x", 'AREA'); ld.size = 0.6
t = time.time(); a = meter.light_irradiance_per_watt(ld, 1.0); t1 = time.time() - t
t = time.time(); b = meter.light_irradiance_per_watt(ld, 1.0); t2 = time.time() - t
print("TEST calib %.4g %.4g first %.2fs second %.4fs" % (a, b, t1, t2))
