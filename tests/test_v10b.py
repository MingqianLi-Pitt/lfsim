import bpy, sys, math, time, json, os
import _env
T0=time.time()
def log(*a): print("TEST:", *a, "(%.1fs)"%(time.time()-T0), flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc0=bpy.context.scene; sc0.render.engine="CYCLES"; sc0.cycles.device="CPU"; sc0.cycles.shading_system=True
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
from bl_ext.user_default.lfsim.ui import wizard as W
from bl_ext.user_default.lfsim.scene import project as P
from bl_ext.user_default.lfsim.scene import library as LB
from bl_ext.user_default.lfsim.scene import gear as G
from bl_ext.user_default.lfsim.scene import camera as C
from bl_ext.user_default.lfsim.scene import site as S
from bl_ext.user_default.lfsim.scene import exposure as E
import bl_ext.user_default.lfsim.core.optics as LF_optics
import bl_ext.user_default.lfsim.core.osm as LF_osm
sc=bpy.context.scene; sc.cycles.samples=8
r=bpy.ops.lfsim.env_check(); log("env", r, json.loads(sc["lfsim_env"]))
r=bpy.ops.lfsim.new_project(title="项目 A", client="客户 A", purpose="人像", deliverables=6, year=2027, month=1, day=8, hour=16.5,
    location="EMPTY", loc_name="地点 A", body="4X5", lens="CONV_210", film="E100", person="模特 A", height=1.68, sheets=16)
log("new project", r, sc.name, sc.camera.name if sc.camera else None, C.is_lfsim(sc.camera.data), sc.camera.data.lfsim.lens, sc.camera.data.lfsim.focus_distance)
log("objects", [(o.name, o.get('lfsim_role')) for o in sc.objects])
log("warnings", __import__('bl_ext.user_default.lfsim.scene.checks', fromlist=['x']).collect_warnings(sc))
r=bpy.ops.lfsim.env_check(); log("env2", [t for ok,t in json.loads(sc["lfsim_env"]) if not ok])
# site preset without network -> handled
r=bpy.ops.lfsim.new_location(name="The Cut"); sc2=bpy.context.window.scene if bpy.context.window else bpy.data.scenes["The Cut"]
log("new loc", r, [s.name for s in bpy.data.scenes])
# my gear
r=bpy.ops.lfsim.gear_add_head(name="My flash", kind="flash", gn=40, cct=5600, power_min=-7, count=2); log("add head", r, [k for k in G.db()["heads"] if k.startswith("my_")])
r=bpy.ops.lfsim.gear_add_modifier(name="My octa 80", kind="area", shape="DISK", size_x=0.8, loss=2.2); log("add mod", r, [k for k in G.db()["modifiers"] if k.startswith("my_")])
bpy.context.window.scene=sc if bpy.context.window else None
person=[o for o in sc.objects if o.get('lfsim_role')=='PERSON'][0]
for o in sc.objects: o.select_set(False)
person.select_set(True); bpy.context.view_layer.objects.active=person
r=bpy.ops.lfsim.add_light(head="my_my_flash", modifier="my_my_octa_80", stand="stand_260", azimuth=-40, elevation=25, distance=1.6)
light=bpy.context.active_object; log("light", r, light.name, G.light_summary(light.data, sc))
ref0=G.reference_output(light.data, sc)
light.data.lfsim.measured_ref=11.0
r=bpy.ops.lfsim.gear_save_measured(); log("save measured", r, G.db().get("measured"))
light.data.lfsim.measured_ref=0.0
log("ref before/after(db measured)", ref0, G.reference_output(light.data, sc))
# lenses
s=sc.camera.data.lfsim; s.lens="CUSTOM"; s.focal_length=150; s.max_aperture=5.6; s.image_circle=220
r=bpy.ops.lfsim.lens_save(name="My 150"); s.lens="CONV_210"
r=bpy.ops.lfsim.lens_use(lens="My 150"); log("lens use", r, s.lens, s.lens_name, s.focal_length, LF_optics.lens_label(s))
# site file import
fr=LF_osm.Frame(10.0, 20.0)
els=[]; nid=[0]
def node(x,y,t=None):
    nid[0]+=1; la,lo=fr.latlon(x,y); e={"type":"node","id":nid[0],"lat":la,"lon":lo}
    if t: e["tags"]=t
    els.append(e); return nid[0]
ids=[node(*p) for p in [(-45,-20),(-15,-20),(-15,25),(-45,25)]]; ids.append(ids[0])
els.append({"type":"way","id":1,"nodes":ids,"tags":{"building":"university","name":"楼 A","building:levels":"6"}})
json.dump({"elements":els}, open("/tmp/osm_test.json","w"))
sc.lfsim_site.site="CUSTOM"; sc.lfsim_site.latitude=10.0; sc.lfsim_site.longitude=20.0; sc.lfsim_site.terrain=False
r=bpy.ops.lfsim.import_site_file(filepath="/tmp/osm_test.json"); log("site file", r, sc.get("lfsim_site_stats"))
r=bpy.ops.lfsim.copy_overpass_query(); log("query", r, bpy.context.window_manager.clipboard[:60])
r=bpy.ops.lfsim.open_manual(); log("manual", r, os.path.exists(os.path.join(os.path.dirname(W.__file__),"docs","manual.html")))
# plan of the wizard project
sc.render.resolution_x, sc.render.resolution_y = 300, 380
bpy.ops.lfsim.shot_add()
r=bpy.ops.lfsim.export_plan(previews=True, alternatives=True, long_side=260, open_browser=False); log("plan", r, sc.get("lfsim_plan_path"))
import shutil; shutil.copy(sc.get("lfsim_plan_path"), os.path.join(_env.TMP, "v10_plan.html"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(_env.TMP, "v10_test.blend"))
log("done")
