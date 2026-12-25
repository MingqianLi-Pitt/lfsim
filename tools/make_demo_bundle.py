# SPDX-License-Identifier: GPL-3.0-or-later
"""Developer tool, not part of the add-on: bundle the demo site for offline use.

1. In Blender, open the demo (LFSim > 示例) while online, wait for the site to download.
2. Run this file in Blender's Text Editor (or: blender --python tools/make_demo_bundle.py).
It writes data/demo/palace_site.json.gz inside the installed add-on; copy that file
into the repository's data/demo/ folder.
"""
import gzip
import importlib
import json
import os

import bpy

site = importlib.import_module("bl_ext.user_default.lfsim.scene.site")
paths = importlib.import_module("bl_ext.user_default.lfsim.paths")

cache = site.load_cache(bpy.context.scene)
if cache is None:
    raise SystemExit("No downloaded site in this scene.")
out = paths.data("demo", "palace_site.json.gz")
os.makedirs(os.path.dirname(out), exist_ok=True)
with gzip.open(out, "wt", encoding="utf-8") as fh:
    json.dump(cache, fh, separators=(",", ":"))
print("wrote", out)
