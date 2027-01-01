"""AI control: the command API builds a shot, and a request goes MCP server -> bridge -> LFSim."""
import json
import os
import subprocess
import sys
import threading
import time
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
api = importlib.import_module("bl_ext.user_default.lfsim.agent.api")
bridge = importlib.import_module("bl_ext.user_default.lfsim.agent.bridge")
paths = importlib.import_module("bl_ext.user_default.lfsim.paths")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=16.0)
st = api.status()
t(st["people"] and st["people"][0]["name"].startswith("模特 A"), "project with a person", [p["name"] for p in st["people"]])
p = st["people"][0]["name"]
cam = api.set_camera(position={"relative_to": p, "distance": 4, "angle": 0, "height": 1.4}, aim_at=p, focus_on=p)
t(abs(cam["height_above_ground"] - 1.4) < 0.05 and 3.0 < cam["focus_distance"] < 4.5, "camera 4 m in front, 1.4 m up",
  cam["height_above_ground"], cam["focus_distance"])
b = api.add_person(name="模特 B", position={"relative_to": p, "distance": 1.0, "angle": 90}, face_toward="camera")
t(abs(b["z"]) < 0.05, "second person on the ground", b)
L = api.add_light(preset="cob_300", modifier="softbox_60x90", subject=p, azimuth=45, distance=1.8)
t(L["type"] == "continuous" and L["preset"] == "cob_300", "light added", L["name"])
L2 = api.set_light(L["name"], watts=150, cct=4500)
t(abs(L2["watts"] - 150) < 1e-6 and abs(L2["cct"] - 4500) < 1, "light edited", L2["watts"], L2["cct"])
api.move(L["name"], {"relative_to": p, "distance": 2.0, "angle": -45, "angle_from": "camera", "height": 2.0})
t(abs(api.light_info(L["name"])["height_above_ground"] - 2.0) < 0.1, "light moved to camera-left, 2 m up")
for bad, args in (("move", {"name": "nobody", "position": {"x": 0, "y": 0}}), ("add_light", {"preset": "nope"})):
    try:
        api.call(bad, args)
        t(False, "bad request should fail", bad)
    except api.Error as ex:
        t(True, "plain error:", ex)
pr = api.list_presets("lenses")
t(len(pr["lenses"]) > 30, "presets listed", len(pr["lenses"]))

# MCP server -> bridge -> api, with timers pumped by hand (no event loop here)
port = bridge.start()
mcp = os.path.join(paths.ROOT, "mcp", "lfsim_mcp.py")
msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "turn", "arguments": {"name": "模特 B", "bearing": 90}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "status", "arguments": {}}}]
out = {}


def client():
    r = subprocess.run([sys.executable if "python" in os.path.basename(sys.executable) else "python3", mcp],
                       input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                       capture_output=True, text=True, timeout=60)
    out["stdout"], out["stderr"] = r.stdout, r.stderr


th = threading.Thread(target=client)
th.start()
t0 = time.time()
while th.is_alive() and time.time() - t0 < 60:
    bridge._pump()
    time.sleep(0.02)
replies = {r["id"]: r for r in map(json.loads, out.get("stdout", "").splitlines())}
t(replies.get(1, {}).get("result", {}).get("serverInfo", {}).get("name") == "lfsim", "MCP initialize", out.get("stderr", "")[-300:])
t(len(replies.get(2, {}).get("result", {}).get("tools", [])) > 20, "MCP tools listed")
r3 = replies.get(3, {}).get("result", {})
t(not r3.get("isError") and '"facing_bearing": 90' in r3["content"][0]["text"], "MCP call reached Blender", r3)
t("模特 A" in replies.get(4, {}).get("result", {}).get("content", [{}])[0].get("text", ""), "status through MCP")
bridge.stop()
t(not os.path.exists(bridge.config_path()), "bridge off removes its token file")

# third-stop aperture and shutter, true values, the unmetered warning
units = importlib.import_module("bl_ext.user_default.lfsim.core.units")
expo = importlib.import_module("bl_ext.user_default.lfsim.scene.exposure")
ov = importlib.import_module("bl_ext.user_default.lfsim.ui.overview")
sc = bpy.context.scene
s = sc.camera.data.lfsim
s.max_aperture = 5.6
s.f_number = 5.6
bpy.ops.lfsim.aperture_step(step=1)
t(abs(s.f_number - 6.3) < 1e-6, "aperture +1/3 stop: 5.6 -> 6.3", s.f_number)
for _ in range(5):
    bpy.ops.lfsim.aperture_step(step=1)
t(abs(s.f_number - 11) < 1e-6, "five more thirds -> f/11", s.f_number)
t(abs(expo.aperture(sc)[0] - 11.314) < 0.01, "f/11 counts as 11.31", expo.aperture(sc)[0])
for _ in range(10):
    bpy.ops.lfsim.aperture_step(step=-1)
t(abs(s.f_number - 5.6) < 1e-6, "never wider than the lens maximum", s.f_number)
sc.lfsim_exp.use_custom_shutter = False
sc.lfsim_exp.shutter = "%g" % (1 / 60)
t(abs(expo.shutter_seconds(sc.lfsim_exp) - 1 / 64) < 1e-9 and units.shutter_str(expo.shutter_seconds(sc.lfsim_exp)) == "1/60",
  "1/60 counts as 1/64, shows 1/60")
t(len(sc.lfsim_exp.bl_rna.properties["shutter"].enum_items) == 49, "shutter menu in third stops")
api.add_person(name="模特 C", position={"x": 5, "y": 5})
bpy.ops.lfsim.add_meter()
t(ov.exposure_warning(sc) is not None and "测光" in ov.exposure_warning(sc), "unmetered warning", ov.exposure_warning(sc))

# a flash is a flash: its part of the exposure ignores the shutter and reciprocity failure
gear = importlib.import_module("bl_ext.user_default.lfsim.scene.gear")
expocalc = importlib.import_module("bl_ext.user_default.lfsim.core.expocalc")
F = api.add_light(preset="studio_500", modifier="octa_120", subject="模特 A", azimuth=30, distance=2.0)
fl = bpy.data.objects[F["name"]]
es = sc.lfsim_exp
es.include_reciprocity = True
es.film = "PORTRA400"
vals = []
for t_ in (1 / 125, 1 / 8, 4.0):
    es.use_custom_shutter = True
    es.custom_shutter = t_
    gear.update_light(fl.data, sc)
    # what reaches the film from the flash: render energy × shutter × reciprocity loss
    vals.append(fl.data.energy * t_ * 2.0 ** -expocalc.reciprocity(es))
t(max(vals) / min(vals) < 1.001, "flash on film is the same at 1/125, 1/8 and 4 s", [round(v, 4) for v in vals])
n_fast = expo.recommended_aperture(sc, 0.0, 50.0)
es.custom_shutter = 1 / 125
n_slow = expo.recommended_aperture(sc, 0.0, 50.0)
t(abs(n_fast - n_slow) < 1e-6, "flash-only suggestion ignores the shutter", n_fast, n_slow)

# the meter's flash part follows the shutter/reciprocity change without a new bake
M = importlib.import_module("bl_ext.user_default.lfsim.scene.meter")
api.set_person(name="模特 A", hold_height=False)
bpy.ops.object.select_all(action='DESELECT')
pa = bpy.data.objects[api._obj("模特 A").name]
pa.select_set(True); bpy.context.view_layer.objects.active = pa
bpy.ops.lfsim.add_meter()
es.custom_shutter = 1 / 125
api.meter()
mp = max(M.meter_points(sc), key=lambda o: o.get("lfsim_flash_lxs", 0.0))
f1 = mp["lfsim_flash_lxs"]
es.custom_shutter = 4.0
api.meter()
f2 = mp["lfsim_flash_lxs"]
t(f1 > 0 and abs(f2 / f1 - 1) < 0.02, "flash reading unchanged after shutter 1/125 -> 4 s (reciprocity on)", f1, f2)
# "meter and set the shutter" with a flash in the mix lands on the right exposure
es.custom_shutter = 1 / 60
api.set_exposure(f_number=22)
r = api.meter(set_exposure_to_suggestion=True, keep="aperture")
dev = mp.get("lfsim_dev_stops", 9)
t(r.get("notes") and dev > 0.3, "flash alone over: the AI is told shutter can't fix it", round(dev, 3), r.get("notes"))
fl.data.lfsim.power_stops = -5.0
api.set_exposure(f_number=16)
r = api.meter(set_exposure_to_suggestion=True, keep="aperture")
dev = mp.get("lfsim_dev_stops", 9)
t(abs(dev) < 0.2 and not r.get("notes"), "AI shutter suggestion with flash + ambient lands right", round(dev, 3),
  sc.lfsim_exp.shutter, sc.lfsim_exp.custom_shutter, mp.get("lfsim_flash_lxs"), mp.get("lfsim_amb_lux"))
# a seated person moved by the AI keeps her height above the ground
api.move("模特 A", {"x": 0.0, "y": 0.0, "height": 0.45})
api.move("模特 A", {"x": 1.0, "y": 0.5})
t(abs(api._obj("模特 A").matrix_world.translation.z - 0.45) < 0.03, "seated person keeps 0.45 m when moved",
  api._obj("模特 A").matrix_world.translation.z)
