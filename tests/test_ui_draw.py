import sys
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", body="4X5", lens="KEEP", person="P", height=1.6)
OUT = []
FOLDED = True
class L:
    def __init__(s, d=0): s.d = d; s.enabled = True; s.active = True; s.alert = False; s.scale_y = 1; s.use_property_split = False; s.use_property_decorate = False; s.alignment = 'EXPAND'; s.operator_context = 'INVOKE_DEFAULT'
    def _w(s, t): OUT.append("  " * s.d + t)
    def row(s, **k): return L(s.d)
    def column(s, **k): return L(s.d)
    def split(s, **k): return L(s.d)
    def grid_flow(s, **k): return L(s.d)
    def column_flow(s, **k): return L(s.d)
    def box(s): s._w("[box]"); return L(s.d + 1)
    def separator(s, **k): pass
    def separator_spacer(s): pass
    def label(s, text="", **k): s._w("· " + text)
    def prop(s, data, attr, text=None, **k):
        try:
            p = data.bl_rna.properties[attr]; nm = p.name; 
            v = getattr(data, attr)
        except Exception: nm = attr; v = "?"
        if isinstance(v, float): v = round(v, 3)
        s._w("◇ %s = %s" % (text if text is not None else nm, v if not hasattr(v, "bl_rna") else "<obj>"))
    def prop_enum(s, data, attr, value, text=None, **k): s._w("◆ " + str(text or value))
    def operator(s, op, text=None, **k):
        try:
            mod, name = op.split("."); cls = getattr(getattr(bpy.ops, mod), name); lab = cls.get_rna_type().name
        except Exception: lab = op
        s._w("▶ %s" % (text if text is not None else lab)); 
        class O: 
            def __setattr__(self, k, v): pass
        return O()
    def menu(s, m, text="", **k): s._w("☰ " + (text or m))
    def popover(s, *a, **k): s._w("☰ popover")
    def template_list(s, *a, **k): s._w("[list]")
    def prop_search(s, data, attr, *a, text=None, **k): s._w("◇ search " + (text or attr))
    def template_ID(s, *a, **k): s._w("[ID]")
    def panel(s, idname, default_closed=False):
        s._w("▸ subpanel " + idname); return (L(s.d), None if FOLDED else L(s.d+1))
    def context_pointer_set(s, *a): pass
    def __getattr__(s, k):
        def f(*a, **kw): s._w("? " + k); return L(s.d)
        return f
panels = [c for c in bpy.types.Panel.__subclasses__() if c.__name__.startswith("LFSIM_PT") and getattr(c, "bl_category", "") == "LFSim" and c.is_registered]
byid = {c.__name__: c for c in panels}
kids = {}
for c in panels: kids.setdefault(getattr(c, "bl_parent_id", ""), []).append(c)
ctx = bpy.context
class P: pass
def show(c, d):
    if not hasattr(c, "draw"): return
    try:
        if hasattr(c, "poll") and not c.poll(ctx): OUT.append("  "*d + "## %s (hidden: poll)" % c.bl_label); return
    except Exception as e: OUT.append("  "*d + "## %s (poll err %s)" % (c.bl_label, e)); return
    closed = "DEFAULT_CLOSED" in getattr(c, "bl_options", set())
    OUT.append("  "*d + "## %s%s   [%s]" % (c.bl_label, " (折叠)" if closed else "", c.__name__))
    p = P(); p.layout = L(d + 1); p.bl_label = c.bl_label
    try: c.draw(p, ctx)
    except Exception as e: OUT.append("  "*(d+1) + "!! draw error: %r" % e)
    for k in sorted(kids.get(c.__name__, []), key=lambda k: getattr(k, "bl_order", 0)):
        show(k, d + 1)
import importlib
sc = bpy.context.scene
P_ = "bl_ext.user_default.lfsim."
person = next(o for o in sc.objects if o.get("lfsim_role") == "PERSON")
def sel(ob):
    for o in sc.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
def dump(title, names):
    OUT.append("\n######## " + title)
    for n in names:
        c = byid.get(n)
        if c: show(c, 0)
# state 1: light selected
sel(person)
bpy.ops.lfsim.add_light()
light = bpy.context.view_layer.objects.active
bpy.ops.lfsim.add_reflector()
refl = bpy.context.view_layer.objects.active
sel(person); bpy.ops.lfsim.add_panel()
sel(person); bpy.ops.lfsim.measure()
sel(light); dump("light selected", ["LFSIM_PT_gear", "LFSIM_PT_meter"])
sel(refl); dump("reflector selected", ["LFSIM_PT_gear"])
sel(person); dump("person selected", ["LFSIM_PT_site", "LFSIM_PT_meter", "LFSIM_PT_side_camera"])
bpy.ops.lfsim.shot_add()
try:
    bpy.ops.lfsim.record_sheet()
except Exception as e: OUT.append("record err %r" % e)
dump("after record", ["LFSIM_PT_project_review", "LFSIM_PT_shots"])


# every panel, with folded sections closed and then open, nothing selected and with each kind selected
def all_panels():
    for c in sorted(kids.get("", []), key=lambda k: getattr(k, "bl_order", 0)):
        show(c, 0)
sel(person); bpy.ops.lfsim.add_light(head="rgb_panel_1x1", modifier="none")
rgb = bpy.context.view_layer.objects.active
rgb.data.lfsim.rgb_mode = 'COLOR'
sel(person); bpy.ops.lfsim.add_light(head="fresnel_650", modifier="none")
tung = bpy.context.view_layer.objects.active
tung.data.lfsim.power_stops = -1.0
sel(person); bpy.ops.lfsim.add_hazer()
hazer = bpy.context.view_layer.objects.active
for FOLDED in (True, False):
    for o in sc.objects: o.select_set(False)
    all_panels()
    for ob in (light, refl, person, sc.camera, rgb, tung, hazer):
        sel(ob); all_panels()
errs = [l for l in OUT if "draw error" in l or "poll err" in l]
print("TEST", "ok  " if not errs else "FAIL", "every panel draws (%d lines)" % len(OUT))
for e in errs[:10]: print("   ", e.strip())
