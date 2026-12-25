# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared HTML for every export: page shell, style, credits, embedded images, output folder."""
import base64
import bpy
import html
import os
import tempfile


def image_png(img):
    if img is None:
        return None
    path = os.path.join(tempfile.gettempdir(), "lfsim_img_%d.png" % os.getpid())
    old = img.filepath_raw, img.file_format
    try:
        img.filepath_raw = path
        img.file_format = 'PNG'
        img.save()
    except Exception:
        return None
    finally:
        img.filepath_raw, img.file_format = old
    return path


def b64(path):
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


CSS = """
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:24px;color:#222;max-width:1100px}
h1{font-size:22px;margin:0 0 4px} .sub{color:#666;margin-bottom:16px}
h2{font-size:15px;border-bottom:1px solid #ccc;padding-bottom:3px;margin-top:22px}
table{border-collapse:collapse;width:100%;font-size:13px} th,td{border:1px solid #ddd;padding:5px 7px;vertical-align:top;text-align:left}
th{background:#f4f2ee;width:150px;font-weight:600} .grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.lt th{width:auto} figure{margin:0} img{width:100%;border:1px solid #ccc} img.zone{image-rendering:pixelated}
.chip{display:inline-block;width:11px;height:11px;margin:0 2px 0 6px;vertical-align:-1px;border:1px solid #999}
figcaption{font-size:12px;color:#666} ul{font-size:13px;padding-left:18px} .imgs{display:grid;grid-template-columns:1fr 1fr;gap:16px}
section.shot{margin-bottom:48px} section.shot+section.shot{border-top:3px solid #333;padding-top:24px}
.toc{font-size:14px} .toc li{margin:2px 0} ol.ck{font-size:13px;list-style:none;padding-left:4px} ol.ck li{margin:3px 0}
@media print{body{margin:10mm} h2{break-after:avoid} .imgs,.grid{break-inside:avoid} section.shot+section.shot{break-before:page;border:0}}
"""


def credit_html():
    """Data credits for pages that show an imported site (OpenStreetMap's licence asks for it)."""
    from ..scene.colls import scene_coll
    if any(scene_coll(sc, "LFSim 场地", create=False) is not None for sc in bpy.data.scenes):
        from ..scene.site import OSM_CREDIT
        return '<p class="credit" style="color:#888;font-size:11px;margin-top:24px">%s</p>' % html.escape(OSM_CREDIT)
    return ""


def output_dir():
    if bpy.data.filepath:
        d = os.path.join(os.path.dirname(bpy.data.filepath), "lfsim_shots")
    else:
        d = os.path.join(tempfile.gettempdir(), "lfsim_shots")
    os.makedirs(d, exist_ok=True)
    return d


E = html.escape


def document(title, body, css_extra=""):
    """One HTML page: every export (plan, shot sheet, contact sheet, sweep) uses this shell."""
    return ("<!DOCTYPE html><html lang=\"zh\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>%s</title>"
            "<style>%s%s</style></head><body>%s%s</body></html>" % (E(title), CSS, css_extra, body, credit_html()))
