"""Outdoor haze: the sky keeps its own atmosphere, distant ground gets hazier, nothing speckles."""
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
import numpy as np
api = importlib.import_module("bl_ext.user_default.lfsim.agent.api")
refresh = importlib.import_module("bl_ext.user_default.lfsim.scene.refresh")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(person="模特 A", hour=11.0, film="PORTRA400")
sc = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=3000)
api.set_camera(position={"relative_to": "模特 A", "distance": 5, "height": 1.5}, aim_at="模特 A", focus_on="模特 A",
               movements={"front_rise": 25})
api.meter(set_exposure_to_suggestion=True)
sc.cycles.samples = 16


def shot(tag):
    r = api.render(look="PHOTO", long_side=200, file_name="haze_%s.png" % tag)
    img = bpy.data.images.load(r["path"])
    return np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1, :, :3]   # row 0 = top


sc.lfsim_real.haze = False
refresh.exposure(sc)
a = shot("off")
sc.lfsim_real.haze = True
sc.lfsim_real.visibility_km = 0.4
refresh.exposure(sc)
b = shot("on")
h = a.shape[0]
sky = slice(0, h // 5)
t(np.abs(a[sky] - b[sky]).mean() < 0.02, "sky unchanged by haze", round(float(np.abs(a[sky] - b[sky]).mean()), 4))
# just below the horizon: far ground, hazier = closer to the air colour (less contrast to the sky)
row = next(i for i in range(h // 5, h) if np.abs(a[i] - a[0]).mean() > 0.05)   # first ground row
far = slice(row + 1, row + 4)
t(np.abs(b[far] - b[0]).mean() < np.abs(a[far] - a[0]).mean(), "far ground fades toward the sky",
  round(float(np.abs(a[far] - a[0]).mean()), 3), round(float(np.abs(b[far] - b[0]).mean()), 3))
nb = (np.roll(b, 1, 0) + np.roll(b, -1, 0) + np.roll(b, 1, 1) + np.roll(b, -1, 1)) / 4
spk = (np.abs(b - nb).max(2)[2:-2, 2:-2] > 0.15).mean()
t(spk < 0.002, "no speckles", round(float(spk) * 100, 3), "%")
