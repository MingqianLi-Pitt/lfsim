import sys
import bpy, sys, math, time, json, os
import _env
T0=time.time()
def log(*a): print("TEST:", *a, "(%.1fs)"%(time.time()-T0), flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc0=bpy.context.scene; sc0.render.engine="CYCLES"; sc0.cycles.device="CPU"
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
U = importlib.import_module('bl_ext.user_default.lfsim.core.units')
L="bl_ext.user_default.lfsim"
W=importlib.import_module(L+".ui.wizard"); M=importlib.import_module(L+".scene.meter"); S=importlib.import_module(L+".scene.site")
F=importlib.import_module(L+".scene.farenv"); C=importlib.import_module(L+".scene.camera"); G=importlib.import_module(L+".scene.gear")
sc=bpy.context.scene
r=bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="地点 A", body="4X5", lens="GEN_210", film="PORTRA400", person="P", height=1.6, year=2027, month=1, day=8, hour=15.0)
log("new project", r, sc.camera.data.lfsim.lens, sc.camera.data.lfsim.body)
# synthetic site: buildings near and far, trees
fr=S.Frame(10.0,20.0); els=[]; nid=[0]
def node(x,y,t=None):
    nid[0]+=1; la,lo=fr.latlon(x,y); e={"type":"node","id":nid[0],"lat":la,"lon":lo}
    if t: e["tags"]=t
    els.append(e); return nid[0]
wid=0
import random; random.seed(1)
for k in range(40):
    cx,cy=random.uniform(-300,300),random.uniform(-300,300)
    if abs(cx)<20 and abs(cy)<20: continue
    ids=[node(cx-8,cy-6),node(cx+8,cy-6),node(cx+8,cy+6),node(cx-8,cy+6)]; ids.append(ids[0]); wid+=1
    els.append({"type":"way","id":wid,"nodes":ids,"tags":{"building":"yes","building:levels":str(random.randint(2,8))}})
for k in range(150):
    node(random.uniform(-300,300),random.uniform(-300,300),{"natural":"tree"})
json.dump({"elements":els},open("/tmp/osm_perf.json","w"))
sc.lfsim_site.site="CUSTOM"; sc.lfsim_site.latitude=10.0; sc.lfsim_site.longitude=20.0; sc.lfsim_site.terrain=False; sc.lfsim_site.radius=350
t=time.time(); r=bpy.ops.lfsim.import_site_file(filepath="/tmp/osm_perf.json"); log("site file", r, "objects", len(sc.objects), "%.2fs"%(time.time()-t))
# terrain build speed with fake dem
import numpy as np
n=351; xs=np.linspace(-350,350,n); gx,gy=np.meshgrid(xs,xs); h=(5*np.sin(gx/60)+3*np.cos(gy/45)+0.0).ravel().tolist()
t=time.time(); terr=S.Terrain(350,2.0); terr.n=n; terr.r=350; terr.h=[h[j*n:(j+1)*n] for j in range(n)]
coll=S._site_collection(sc); ob=S.build_terrain(coll, terr, S._materials()); log("terrain", len(ob.data.vertices), "verts", len(ob.data.polygons), "faces", "%.2fs"%(time.time()-t))
bpy.data.objects.remove(ob)
t=time.time(); sm=S._smooth([row[:50] for row in terr.h[:50]],50); log("smooth ok %.3fs"%(time.time()-t), round(sm[10][10],3))
# light
person=[o for o in sc.objects if o.get('lfsim_role')=='PERSON'][0]
for o in sc.objects: o.select_set(False)
person.select_set(True); bpy.context.view_layer.objects.active=person
heads=[k for k in G.db()["heads"]]; mods=[k for k in G.db()["modifiers"]]
r=bpy.ops.lfsim.add_light(head=heads[0], modifier=mods[0], azimuth=-40, elevation=25, distance=1.6)
light=bpy.context.active_object; log("light", r, light.name, light.data.type, "calib", light.data.lfsim.calib, light.data.lfsim.calib_key)
sc.cycles.samples=64
pts=M.meter_points(sc); log("meters", [p.name for p in pts])
sc.lfsim_real.far_env=False
t=time.time(); res=M.measure_all(sc, pts, 128); log("measure_all (bakes) %.2fs"%(time.time()-t), {o.name:(round(v[0],1),round(v[1],2),round(v[2],2)) for o,v in res.items()})
# compare with old tiny render method for natural light only
mp=pts[0]; loc,nor=M.meter_normal(sc, mp)
arts=M.artificial_light_objects(sc)
t=time.time(); e_b=M.irradiance_many(sc,[(loc,nor)],128,hidden=arts)[0]; tb=time.time()-t
log("bake nat lux", round(U.w_to_lux(e_b),1), "%.2fs"%tb, "contrib nat lux", round(U.w_to_lux(sc["lfsim_contrib"]["nat"][0]),1))
# power change: should be instant
light.data.lfsim.power_stops -= 1.0
t=time.time(); res2=M.measure_all(sc, pts, 128); log("measure after power change %.3fs"%(time.time()-t), {o.name:round(v[0],1) for o,v in res2.items()})
light.hide_render=True
t=time.time(); res3=M.measure_all(sc, pts, 128); log("measure light off %.3fs"%(time.time()-t), {o.name:round(v[0],1) for o,v in res3.items()})
light.hide_render=False

# benchmark: 4 meter points, old (3 tiny renders each) vs new (shared bakes)
for k in range(3):
    M.add_meter_point(bpy.context, location=person.matrix_world.translation+__import__('mathutils').Vector((k-1,0.5,1.5)), name="测光点 extra %d"%k)
pts=M.meter_points(sc)
# the retired metering method (one tiny sensor render per reading), kept here as the benchmark reference
import mathutils
def _make_sensor(collection, loc, normal):
    me = bpy.data.meshes.new("lfsim_sensor")
    h = M.SENSOR_SIZE / 2
    me.from_pydata([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [], [(0, 1, 2, 3)])
    me.materials.append(M._white_material())
    ob = bpy.data.objects.new("lfsim_sensor", me)
    collection.objects.link(ob)
    q = mathutils.Vector(normal).normalized().to_track_quat('Z', 'Y')
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = q
    ob.location = loc
    ob.visible_shadow = False
    ob.visible_diffuse = False
    ob.visible_glossy = False
    ob.visible_transmission = False
    ob.visible_volume_scatter = False
    cd = bpy.data.cameras.new("lfsim_meter_cam")
    cd.type = 'ORTHO'
    cd.ortho_scale = M.SENSOR_SIZE * 0.5
    cd.clip_start = 0.0005
    cd.clip_end = 0.05
    co = bpy.data.objects.new("lfsim_meter_cam", cd)
    collection.objects.link(co)
    co.rotation_mode = 'QUATERNION'
    co.rotation_quaternion = q
    co.location = mathutils.Vector(loc) + mathutils.Vector(normal).normalized() * 0.01
    return ob, co


def _remove(objs):
    for ob in objs:
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Camera):
                bpy.data.cameras.remove(data)
            elif isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data)


def old_render(loc,n,hidden=()):
    sensor,mcam=_make_sensor(sc.collection,loc,n)
    rest=[(o,o.hide_render) for o in hidden]
    for o in hidden: o.hide_render=True
    try:
        with importlib.import_module(L + ".scene.renderstate")._RenderState(sc):
            sc.camera=mcam; sc.render.resolution_x=sc.render.resolution_y=4; sc.cycles.samples=128
            a=M._render(sc, M._tmp("old"))
    finally:
        for o,v in rest: o.hide_render=v
        _remove([sensor,mcam])
    return math.pi*float(np.dot(a[:,:,:3].reshape(-1,3).mean(0), U.LUMA))
arts=M.artificial_light_objects(sc); fl=M.flash_light_objects(sc)
t=time.time(); olds=[]
for p in pts:
    loc,nor=M.meter_normal(sc,p)
    olds.append((old_render(loc,nor), old_render(loc,nor,fl), old_render(loc,nor,arts)))
t_old=time.time()-t
sc.pop("lfsim_contrib",None)
t=time.time(); res=M.measure_all(sc, pts, 128); t_new=time.time()-t
log("BENCH 4 points: old 12 renders %.2fs, new %.2fs"%(t_old,t_new))
log("BENCH old nat lux", [round(U.w_to_lux(o[2]),1) for o in olds], "new nat lux", [round(p["lfsim_nat_lux"],1) for p in pts])

# analysis cache
sc.render.resolution_x, sc.render.resolution_y = 300, 380
t=time.time(); st,_=M.analyze_frame(sc); t1=time.time()-t
t=time.time(); st2,_=M.analyze_frame(sc); t2=time.time()-t
log("analyze %.2fs, cached %.3fs"%(t1,t2), {k:round(v,2) for k,v in st.items()})
# far env
sc.lfsim_real.far_env=True; sc.lfsim_real.far_radius=60
t=time.time(); n_,f_=F.bake(sc, width=256, samples=8); log("far bake near/far", n_, f_, "%.2fs"%(time.time()-t), "fresh", F.is_fresh(sc))
w=sc.world.node_tree; log("world far nodes", [n.name for n in w.nodes if n.name.startswith("FAR")], w.nodes["FAR_OFF"].inputs[1].default_value)
far_obs=[o for o in sc.objects if o.get("lfsim_far_flags") is not None]; log("far flagged", len(far_obs))
t=time.time(); res4=M.measure_all(sc, pts, 128); log("measure with far env %.2fs"%(time.time()-t), {o.name:round(v[0],1) for o,v in res4.items()})
sc.lfsim_real.far_env=False; log("released", len([o for o in sc.objects if o.get("lfsim_far_flags") is not None]), w.nodes["FAR_OFF"].inputs[1].default_value)
# haze fog
sc.lfsim_real.haze=True
log("fog group", sc.compositing_node_group.name if sc.compositing_node_group else None, [o.name for o in sc.objects if o.get("lfsim_role")=="HAZE"])
sc.lfsim_preview="FILM"
fg=sc.compositing_node_group; log("film group", fg.name, fg.nodes["FOG_SIGMA"].inputs[1].default_value, [n.name for n in fg.nodes if n.name.startswith("LOOK")])
sc.lfsim_exp.film="TRIX400"; sc.lfsim_preview="FILM"; log("trix sat", fg.nodes["LOOK_SAT"].inputs[0].default_value)
sc.lfsim_preview="QUICK"; log("quick base", sc.get("lfsim_preview_base"), "shift", sc.camera.data.shift_x, sc.camera.data.shift_y)
sc.camera.data.lfsim.front_rise=20; C.push_params(sc.camera.data); log("quick shift after rise", round(sc.camera.data.shift_y,4))
sc.lfsim_preview="FILM"; C.push_params(sc.camera.data); log("film shift", sc.camera.data.shift_y)
# plan export with previews
bpy.ops.lfsim.shot_add()
t=time.time(); r=bpy.ops.lfsim.export_plan(previews=True, alternatives=False, long_side=200, open_browser=False); log("plan", r, "%.1fs"%(time.time()-t))
log("timing", dict(sc.get("lfsim_timing",{})))
log("done")
