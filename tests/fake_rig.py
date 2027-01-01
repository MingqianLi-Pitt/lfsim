"""Stand-in for a rigging tool (SkinTokens / UniRig) in the tests: reads a .glb, adds a four-bone
spine-to-head chain with generic names (as UniRig's bone_0…), writes a rigged .glb."""
import argparse
import os
import sys

sys.path.insert(0, os.environ.get("BPY_PATH", ""))
import bpy  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--input")
ap.add_argument("--output")
ap.add_argument("--fail", action="store_true")
a = ap.parse_args()
if a.fail:
    print("out of GPU memory (pretend)")
    sys.exit(3)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.input)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
lo = min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in meshes)
hi = max(max((o.matrix_world @ v.co).z for v in o.data.vertices) for o in meshes)
h = hi - lo
cx = sum(sum((o.matrix_world @ v.co).x for v in o.data.vertices) / len(o.data.vertices) for o in meshes) / len(meshes)
cy = sum(sum((o.matrix_world @ v.co).y for v in o.data.vertices) / len(o.data.vertices) for o in meshes) / len(meshes)
arm = bpy.data.armatures.new("Armature")
ob = bpy.data.objects.new("Armature", arm)
bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
bpy.ops.object.mode_set(mode='EDIT')
prev = None
for i, (z0, z1) in enumerate(((0.50, 0.70), (0.70, 0.82), (0.82, 0.88), (0.88, 1.0))):
    b = arm.edit_bones.new("bone_%d" % i)
    b.head = (cx, cy, lo + z0 * h)
    b.tail = (cx, cy, lo + z1 * h)
    if prev is not None:
        b.parent = prev
        b.use_connect = True
    prev = b
bpy.ops.object.mode_set(mode='OBJECT')
for m in meshes:
    m.parent = ob
    md = m.modifiers.new("Armature", 'ARMATURE')
    md.object = ob
    g = m.vertex_groups.new(name="bone_3")
    g.add([v.index for v in m.data.vertices if (m.matrix_world @ v.co).z > lo + 0.86 * h], 1.0, 'REPLACE')
    g2 = m.vertex_groups.new(name="bone_0")
    g2.add([v.index for v in m.data.vertices if (m.matrix_world @ v.co).z <= lo + 0.86 * h], 1.0, 'REPLACE')
bpy.ops.export_scene.gltf(filepath=a.output, export_format='GLB')
print("rigged", a.output)
