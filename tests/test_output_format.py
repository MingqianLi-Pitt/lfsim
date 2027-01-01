"""Meter and setup pictures work whatever the user's output is (video, multilayer EXR), and leave it as it was."""
import importlib, os
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
api = importlib.import_module("bl_ext.user_default.lfsim.agent.api")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=16.0)
sc = bpy.context.scene
im = sc.render.image_settings
for media, fmt in (("VIDEO", "FFMPEG"), ("MULTI_LAYER_IMAGE", "OPEN_EXR_MULTILAYER")):
    im.media_type = media
    before = (im.media_type, im.file_format, sc.render.engine, sc.render.use_compositing)
    try:
        api.meter()
        ok = True
    except Exception as ex:
        ok = repr(ex)
    t(ok is True, "meter works with a %s output" % media, ok)
    t((im.media_type, im.file_format, sc.render.engine, sc.render.use_compositing) == before,
      "output settings restored after metering", before, (im.media_type, im.file_format))
    res = api.render_setup(long_side=300)
    t(os.path.exists(res["png"]) and open(res["png"], "rb").read(4) == b"\x89PNG", "setup picture is a PNG", res["png"])
    t((im.media_type, im.file_format) == before[:2], "output format restored after the setup picture",
      (im.media_type, im.file_format))
im.media_type = "IMAGE"
