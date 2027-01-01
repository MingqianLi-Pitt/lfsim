# SPDX-License-Identifier: GPL-3.0-or-later
"""Real site import: buildings, trees, paths and lawns from OpenStreetMap
(Overpass API) and terrain from the Copernicus 90 m DEM (Open-Meteo
elevation API), in a local metric frame: origin = chosen lat/lon,
+X = east, +Y = north, Z = metres above the origin's ground.

Data: (c) OpenStreetMap contributors, ODbL. Heights missing in OSM are
estimated and marked so you can correct them from photos or LiDAR."""

import json
import os
import math

import bpy
from . import materials

from .. import i18n

from .colls import ROLE, active as _colls_active, selected as _colls_selected

import bmesh
from bpy.props import BoolProperty, FloatProperty, StringProperty
from mathutils import Vector
from ..core.osm import (
    Frame,
    LEVEL_M,
    ROAD_W,
    Terrain,
    _ccw,
    _smooth,
    building_height,
    fetch_elevations,
    fetch_osm,
    geocode,
    parse,
    parse_length,
    download_dem,
)


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


def decode_dem(data, n, step):
    """Main thread only: Blender reads the TIFF."""
    import tempfile
    import numpy as np
    p = os.path.join(tempfile.gettempdir(), "lfsim_dem_%d.tif" % os.getpid())
    with open(p, "wb") as fh:
        fh.write(data)
    img = bpy.data.images.load(p, check_existing=False)
    try:
        img.colorspace_settings.name = 'Non-Color'
        img.reload()
        w, h = img.size
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)[:, :, 0]
    finally:
        bpy.data.images.remove(img)
        try:
            os.remove(p)
        except OSError:
            pass
    if w != n or h != n or not np.isfinite(a).all() or a.min() < -500 or a.max() > 9000:
        raise ValueError("unexpected elevation raster")
    return {"step": step, "n": n, "h": [float(v) for v in a.reshape(-1)]}


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Terrain
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


def _materials():
    return {
        "brick": materials.flat("LFSim 黄砖", (0.42, 0.33, 0.22)),
        "brick_est": materials.flat("LFSim 黄砖 · 高度估计", (0.50, 0.30, 0.22)),
        "glass": materials.flat("LFSim 玻璃幕墙", (0.10, 0.12, 0.14), 0.15),
        "stone": materials.flat("LFSim 石材", (0.45, 0.43, 0.40)),
        "roof": materials.flat("LFSim 屋顶", (0.15, 0.15, 0.15)),
        "road": materials.flat("LFSim 沥青", (0.09, 0.09, 0.09), 0.9),
        "path": materials.flat("LFSim 步道", (0.30, 0.29, 0.27), 0.9),
        "lawn": materials.flat("LFSim 草坪 (冬)", (0.13, 0.13, 0.07), 0.95),
        "paved": materials.flat("LFSim 铺地", (0.24, 0.23, 0.21), 0.85),
        "water": materials.flat("LFSim 水面", (0.02, 0.03, 0.035), 0.05),
        "wall": materials.flat("LFSim 挡土墙", (0.36, 0.34, 0.31), 0.9),
        "bark": materials.flat("LFSim 树干", (0.10, 0.08, 0.06)),
        "crown_winter": materials.flat("LFSim 冬季树冠 (落叶)", (0.12, 0.09, 0.07), 0.9, 0.25),
        "crown_ever": materials.flat("LFSim 常绿树冠", (0.05, 0.09, 0.04), 0.9),
    }


def _wall_material(tags, est, mats):
    m = (tags.get("building:material") or "").lower()
    if m == "glass" or tags.get("building:facade:material") == "glass":
        return mats["glass"]
    if m in ("stone", "concrete", "limestone", "sandstone"):
        return mats["stone"]
    return mats["brick_est"] if est else mats["brick"]


def build_buildings(coll, items, terrain, mats):
    """One object per building, origin at its lowest ground point."""
    made = []
    for b in items:
        ring = _ccw(b["ring"])
        base, top, est = building_height(b["tags"])
        if top <= base + 0.5:
            continue
        g = min(terrain.z(x, y) for x, y in ring)
        bm = bmesh.new()
        lo = [bm.verts.new((x, y, (base if base > 0 else -1.5))) for x, y in ring]
        hi = [bm.verts.new((x, y, top)) for x, y in ring]
        try:
            fb = bm.faces.new(lo[::-1])
            ft = bm.faces.new(hi)
        except ValueError:
            bm.free()
            continue
        n = len(ring)
        walls = []
        uvl = bm.loops.layers.uv.new("lfsim_facade")
        acc = 0.0
        for i in range(n):
            pa, pb = ring[i], ring[(i + 1) % n]
            seg = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
            try:
                f = bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
                walls.append(f)
                # u = metres along the façade, v = height above the ground
                for loop, (u, v) in zip(f.loops, ((acc, lo[i].co.z), (acc + seg, lo[i].co.z),
                                                  (acc + seg, top), (acc, top))):
                    loop[uvl].uv = (u, v)
            except ValueError:
                pass
            acc += seg
        for f in (fb, ft):
            for loop in f.loops:
                loop[uvl].uv = (loop.vert.co.x, loop.vert.co.y - 1000.0)  # roofs: no windows
        ft.material_index = 1
        fb.material_index = 1
        me = bpy.data.meshes.new("lfsim_bld")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(_wall_material(b["tags"], est, mats))
        me.materials.append(mats["roof"])
        name = b["tags"].get("name") or b["tags"].get("addr:housename") or ("建筑 " + b["id"])
        if est:
            name += " (高度估计)"
        ob = bpy.data.objects.new(name, me)
        ob[ROLE] = "SITE_BUILDING"
        ob["lfsim_osm"] = b["id"]
        ob["lfsim_height"] = top
        ob["lfsim_height_estimated"] = est
        ob["lfsim_osm_tags"] = json.dumps(b["tags"], ensure_ascii=False)
        ob.location = (0, 0, g)
        coll.objects.link(ob)
        made.append(ob)
    return made


SURFACE_ORDER = ("grass", "paved", "water")        # later kinds win where areas overlap


def _inside(px, py, ring):
    """Which of the points (numpy arrays) are inside the polygon ring."""
    import numpy as np
    c = np.zeros(px.shape, dtype=bool)
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[i - 1]
        hit = ((y1 > py) != (y2 > py)) & (px < (x2 - x1) * (py - y1) / ((y2 - y1) or 1e-12) + x1)
        c ^= hit
    return c


def build_terrain(coll, terrain, mats, surfaces=()):
    """Grid built with numpy in one go; lawns, paving and water are the terrain's own faces (they follow
    every slope, unlike flat polygons laid over it), then flat stretches of one kind are merged
    (limited dissolve, 0.5°): slopes keep full detail. No cracks, unlike stitched LOD rings."""
    import numpy as np
    n, st, r = terrain.n, terrain.step, terrain.r
    xs = -r + np.arange(n) * st
    gx, gy = np.meshgrid(xs, xs)
    hz = np.asarray(terrain.h, dtype=np.float64).reshape(n, n)
    co = np.stack([gx, gy, hz], axis=-1).reshape(-1, 3).astype(np.float32)
    j, i = np.mgrid[0:n - 1, 0:n - 1]
    a = (j * n + i).ravel()
    quads = np.stack([a, a + 1, a + n + 1, a + n], axis=1).astype(np.int32)
    me = bpy.data.meshes.new("lfsim_terrain")
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    gm = bpy.data.materials.get("LFSim 地面") or materials.flat("LFSim 地面", (0.12, 0.13, 0.08), 0.95)
    me.materials.append(gm)
    slot = {}
    if surfaces:
        cx = (-r + (i.ravel() + 0.5) * st)
        cy = (-r + (j.ravel() + 0.5) * st)
        mi = np.zeros(len(quads), dtype=np.int32)
        for kind in SURFACE_ORDER:
            for sf in (x for x in surfaces if x["kind"] == kind):
                ring = sf["ring"]
                xs_ = [p[0] for p in ring]
                ys_ = [p[1] for p in ring]
                box = (cx >= min(xs_)) & (cx <= max(xs_)) & (cy >= min(ys_)) & (cy <= max(ys_))
                if not box.any():
                    continue
                idx = np.nonzero(box)[0]
                inside = _inside(cx[idx], cy[idx], ring)
                if not inside.any():
                    continue
                if kind not in slot:
                    me.materials.append(mats["lawn" if kind == "grass" else kind])
                    slot[kind] = len(me.materials) - 1
                mi[idx[inside]] = slot[kind]
        me.polygons.foreach_set("material_index", mi)
    if n > 60:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts, edges=bm.edges,
                                 delimit={'MATERIAL'})
        bm.to_mesh(me)
        bm.free()
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    ob = bpy.data.objects.new("地形" if not terrain.is_flat() else "地面 (平)", me)
    ob[ROLE] = "SITE_GROUND"
    coll.objects.link(ob)
    return ob


def _densify(line, step):
    """Extra points along a polyline every `step` metres, so it can follow the ground between its nodes."""
    out = [line[0]]
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        d = math.hypot(x1 - x0, y1 - y0)
        k = max(1, int(math.ceil(d / step)))
        for m in range(1, k + 1):
            out.append((x0 + (x1 - x0) * m / k, y0 + (y1 - y0) * m / k))
    return out


def _is_bridge(tags):
    return tags.get("bridge") not in (None, "no")


def _ribbon(bm, line, width, zf):
    """A strip along line; zf(point index, x, y) gives its height."""
    pts = [Vector((x, y, 0)) for x, y in line]
    left, right = [], []
    for i, p in enumerate(pts):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        d = (b - a)
        if d.length < 1e-6:
            d = Vector((1, 0, 0))
        d.normalize()
        nrm = Vector((-d.y, d.x, 0)) * (width / 2)
        for side, lst in ((nrm, left), (-nrm, right)):
            q = p + side
            lst.append(bm.verts.new((q.x, q.y, zf(i, q.x, q.y))))
    for i in range(len(pts) - 1):
        try:
            bm.faces.new((right[i], right[i + 1], left[i + 1], left[i]))
        except ValueError:
            pass


def _stairs(bm, line, width, terrain, lift):
    """Steps that climb from the ground at one end to the ground at the other: risers of about 16 cm."""
    total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:]))
    if total < 0.3:
        return
    z0 = terrain.z(*line[0]) + lift
    z1 = terrain.z(*line[-1]) + lift
    n = max(1, int(round(abs(z1 - z0) / 0.16)))
    pts = _densify(line, total / (n * 4))           # four points per tread
    dist = [0.0]
    for a, b in zip(pts, pts[1:]):
        dist.append(dist[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))

    def zf(i, x, y):
        k = min(n - 1, int(dist[i] / total * n))
        return z0 + (z1 - z0) * (k + (1 if z1 > z0 else 0)) / n if n > 1 else max(z0, z1)
    _ribbon(bm, pts, width, zf)


def build_roads(coll, roads, terrain, mats):
    bm_r, bm_p = bmesh.new(), bmesh.new()
    step = max(terrain.step, 0.5)
    for r in roads:
        tags = r["tags"]
        hw = tags.get("highway", "")
        w = parse_length(tags.get("width")) or ROAD_W.get(hw)
        if w is None:
            continue
        foot = hw in ("footway", "path", "cycleway", "steps", "pedestrian")
        lift = 0.03 if foot else 0.02
        bm = bm_p if foot else bm_r
        if hw == "steps" and not _is_bridge(tags):
            _stairs(bm, r["line"], w, terrain, lift)
            continue
        line = _densify(r["line"], step)
        if _is_bridge(tags):
            # a deck straight from ground to ground, not draped into the valley it crosses
            za = terrain.z(*line[0]) + lift
            zb = terrain.z(*line[-1]) + lift
            lens = [0.0]
            for a, b in zip(line, line[1:]):
                lens.append(lens[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
            tot = lens[-1] or 1.0
            _ribbon(bm, line, w, lambda i, x, y: za + (zb - za) * lens[i] / tot)
        else:
            _ribbon(bm, line, w, lambda i, x, y: terrain.z(x, y) + lift)
    obs = []
    for bm, nm, mat in ((bm_r, "道路", mats["road"]), (bm_p, "步道", mats["path"])):
        me = bpy.data.meshes.new("lfsim_" + nm)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        ob = bpy.data.objects.new(nm, me)
        ob[ROLE] = "SITE_GROUND"
        coll.objects.link(ob)
        obs.append(ob)
    return obs


def build_walls(coll, walls, terrain, mats):
    """Retaining walls stand from below the low side to just above the high side; other walls stand
    their height (tagged, or a default) above the ground."""
    from ..core.osm import WALL_H
    if not walls:
        return None
    bm = bmesh.new()
    step = max(terrain.step, 0.5)
    for wl in walls:
        tags = wl["tags"]
        kind = tags.get("barrier")
        h = parse_length(tags.get("height")) or WALL_H.get(kind, 1.5)
        t = parse_length(tags.get("width")) or (0.35 if kind == "retaining_wall" else 0.25)
        line = _densify(wl["line"], step)
        tops, bots = [], []
        for i, (x, y) in enumerate(line):
            a = line[max(i - 1, 0)]
            b = line[min(i + 1, len(line) - 1)]
            d = Vector((b[0] - a[0], b[1] - a[1], 0))
            d = d.normalized() if d.length > 1e-6 else Vector((1, 0, 0))
            nrm = Vector((-d.y, d.x, 0)) * 0.8
            zl = terrain.z(x + nrm.x, y + nrm.y)
            zr = terrain.z(x - nrm.x, y - nrm.y)
            zc = terrain.z(x, y)
            lo = min(zl, zr, zc) - 0.3
            hi = (max(zl, zr, zc) + 0.15) if kind == "retaining_wall" and not tags.get("height") else zc + h
            bots.append(lo)
            tops.append(max(hi, lo + 0.3))
        left, right = [], []
        for i, (x, y) in enumerate(line):
            a = line[max(i - 1, 0)]
            b = line[min(i + 1, len(line) - 1)]
            d = Vector((b[0] - a[0], b[1] - a[1], 0))
            d = d.normalized() if d.length > 1e-6 else Vector((1, 0, 0))
            o = Vector((-d.y, d.x, 0)) * (t / 2)
            left.append((bm.verts.new((x + o.x, y + o.y, bots[i])), bm.verts.new((x + o.x, y + o.y, tops[i]))))
            right.append((bm.verts.new((x - o.x, y - o.y, bots[i])), bm.verts.new((x - o.x, y - o.y, tops[i]))))
        for i in range(len(line) - 1):
            for q in ((left[i][0], left[i + 1][0], left[i + 1][1], left[i][1]),
                      (right[i + 1][0], right[i][0], right[i][1], right[i + 1][1]),
                      (left[i][1], left[i + 1][1], right[i + 1][1], right[i][1])):
                try:
                    bm.faces.new(q)
                except ValueError:
                    pass
        for end in (0, len(line) - 1):
            try:
                bm.faces.new((left[end][0], left[end][1], right[end][1], right[end][0]))
            except ValueError:
                pass
    me = bpy.data.meshes.new("lfsim_walls")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["wall"])
    ob = bpy.data.objects.new("墙和挡土墙", me)
    ob[ROLE] = "SITE_BUILDING"
    coll.objects.link(ob)
    return ob


TREE_TILE = 100.0


def build_trees(coll, trees, terrain, mats, winter=True):
    """Trees merged per 100 m tile into one object (trunks and crowns as
    material slots): few objects, and far tiles can take their light from the
    baked far environment instead of taking part in bounced light."""
    tiles = {}
    for t in trees:
        x, y = t["xy"]
        tiles.setdefault((int(math.floor(x / TREE_TILE)), int(math.floor(y / TREE_TILE))), []).append(t)
    obs = []
    for (tx, ty), group in sorted(tiles.items()):
        ob = _build_tree_tile(coll, group, terrain, mats, winter, "树 %d,%d" % (tx, ty))
        if ob is not None:
            obs.append(ob)
    return obs


def _build_tree_tile(coll, trees, terrain, mats, winter, name):
    bm = bmesh.new()
    for t in trees:
        tags = t["tags"]
        x, y = t["xy"]
        h = parse_length(tags.get("height")) or 11.0
        cd = parse_length(tags.get("diameter_crown")) or max(4.0, h * 0.55)
        ever = tags.get("leaf_type") == "needleleaved" or tags.get("leaf_cycle") == "evergreen"
        z = terrain.z(x, y)
        trunk_h = h * 0.4
        before = set(bm.faces)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.18, radius2=0.12,
                              depth=trunk_h, matrix=Matrixf(x, y, z + trunk_h / 2, 1.0))
        for f in set(bm.faces) - before:
            f.material_index = 0
        cm = Matrixf(x, y, z + trunk_h + (h - trunk_h) / 2, 1.0)
        before = set(bm.faces)
        res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.5, matrix=cm)
        for f in set(bm.faces) - before:
            f.material_index = 2 if (ever or not winter) else 1
        sx, sz = cd, (h - trunk_h)
        for v in res["verts"]:
            v.co.x = x + (v.co.x - x) * sx
            v.co.y = y + (v.co.y - y) * sx
            v.co.z = cm.translation.z + (v.co.z - cm.translation.z) * sz
    if not bm.verts:
        bm.free()
        return None
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("lfsim_trees")
    bm.to_mesh(me)
    bm.free()
    for m in (mats["bark"], mats["crown_winter"], mats["crown_ever"]):
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob[ROLE] = "SITE_TREE"
    coll.objects.link(ob)
    return ob


def Matrixf(x, y, z, s):
    from mathutils import Matrix
    return Matrix.Translation((x, y, z)) @ Matrix.Scale(s, 4)


def _site_collection(scene):
    from .colls import scene_coll
    return scene_coll(scene, "LFSim 场地")


def clear_site(scene):
    from .colls import scene_coll
    c = scene_coll(scene, "LFSim 场地", create=False)
    if c is None:
        return
    for ob in list(c.objects):
        me = ob.data if ob.type == 'MESH' else None
        bpy.data.objects.remove(ob, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def build_site(scene, osm_json, lat0, lon0, radius, elevations=None, terrain_step=20.0, winter=True, dem=None):
    """Build everything from a downloaded Overpass answer. elevations: list in
    Terrain.grid_points() order (metres a.s.l.) plus the origin's elevation last.
    dem: a fetch_dem() raster, used instead of elevations when given."""
    frame = Frame(lat0, lon0)
    data = parse(osm_json, frame)
    terrain = Terrain(radius, terrain_step)
    src = "平地 (没有高程数据)"
    if isinstance(elevations, dict):
        src = elevations.get("src") or src
        elevations = elevations.get("h")
    if dem:
        src = "USGS 3DEP %.1f m" % dem["step"]
        terrain = Terrain(radius, dem["step"])
        nn, hh = dem["n"], dem["h"]
        terrain.n = nn
        terrain.r = (nn - 1) * dem["step"] / 2.0
        terrain.h = [hh[j * nn:(j + 1) * nn] for j in range(nn)]
        z0 = terrain.z(0, 0)
        terrain.h = [[v - z0 for v in row] for row in terrain.h]
    elif elevations:
        origin = elevations[-1]
        terrain.set_flat(elevations[:-1], origin)
        terrain.h = _smooth(terrain.h, terrain.n)
        # keep the origin at exactly z = 0
        z0 = terrain.z(0, 0)
        terrain.h = [[v - z0 for v in row] for row in terrain.h]
    if not dem and not elevations:
        src = "平地 (没有高程数据)"
    clear_site(scene)
    coll = _site_collection(scene)
    mats = _materials()
    blds = build_buildings(coll, data["buildings"], terrain, mats)
    build_terrain(coll, terrain, mats, data.get("surfaces", ()))
    build_roads(coll, data["roads"], terrain, mats)
    build_walls(coll, data.get("walls", ()), terrain, mats)
    build_trees(coll, data["trees"], terrain, mats, winter)
    scene["lat"], scene["lon"] = lat0, lon0
    from . import sky
    sky.set_location(scene, lat0, lon0)
    scene.lfsim_sky.north_offset = 0.0
    est = sum(1 for b in blds if b["lfsim_height_estimated"])
    stats = {"buildings": len(blds), "estimated": est, "trees": len(data["trees"]),
             "roads": len(data["roads"]), "lawns": len(data["lawns"]),
             "surfaces": len(data.get("surfaces", ())), "walls": len(data.get("walls", ())),
             "artworks": [(a["tags"].get("name", ""), a["xy"]) for a in data["artworks"]],
             "terrain_range": (min(min(r) for r in terrain.h), max(max(r) for r in terrain.h)),
             "terrain_source": src}
    scene["lfsim_site_stats"] = json.dumps(stats, ensure_ascii=False)
    scene["lfsim_site_origin"] = (lat0, lon0)
    return stats, terrain


def hide_placeholders(scene):
    """Hide the flat placeholder ground and building of the scene kit."""
    n = 0
    for ob in scene.objects:
        if ob.get(ROLE) == "SET" and (ob.name.startswith("示意建筑") or ob.name == "地面"):
            ob.hide_render = True
            ob.hide_viewport = True
            n += 1
    return n


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

CACHE_TEXT = "LFSim 场地数据 (OSM)"
OSM_CREDIT = "地图数据 © OpenStreetMap contributors (ODbL)"


def save_cache(d, scene=None):
    """Downloaded site data stays in the .blend (to rebuild without the
    network), compressed into a custom property. Earlier versions wrote it into
    a Text block: a multi-megabyte single-line text takes Blender minutes to
    write and was what froze the UI after a download."""
    import base64
    import zlib
    scene = scene or bpy.context.scene
    raw = json.dumps(d, separators=(",", ":")).encode("utf-8")
    scene["lfsim_site_blob"] = base64.b64encode(zlib.compress(raw, 6)).decode("ascii")
    t = bpy.data.texts.get(CACHE_TEXT)
    if t is not None:
        bpy.data.texts.remove(t)


def load_cache(scene=None):
    import base64
    import zlib
    scene = scene or bpy.context.scene
    blob = scene.get("lfsim_site_blob")
    if blob:
        try:
            return json.loads(zlib.decompress(base64.b64decode(blob)).decode("utf-8"))
        except Exception:
            return None
    t = bpy.data.texts.get(CACHE_TEXT)   # files from earlier versions
    if t is None:
        return None
    try:
        return json.loads(t.as_string())
    except ValueError:
        return None


class LFSimSiteSettings(bpy.types.PropertyGroup):
    query: bpy.props.StringProperty(name="地址或坐标", default="",
                                    description="地址 / 地名 / 「纬度, 经度」/ 地图链接")
    found: bpy.props.StringProperty(name="找到", default="")
    latitude: FloatProperty(name="纬度", default=0.0, precision=5)
    longitude: FloatProperty(name="经度", default=0.0, precision=5)
    radius: FloatProperty(name="半径 (m)", default=350.0, min=50.0, max=1500.0)
    terrain: BoolProperty(name="地形高度", default=True)
    winter: BoolProperty(name="冬季 (落叶树半透光)", default=True)
    cache: StringProperty(name="缓存", default="", options={'HIDDEN'})


class LFSIM_OT_geocode(bpy.types.Operator):
    bl_idname = "lfsim.geocode"
    bl_label = "找地点"
    bl_description = ("输入地址、地名，或粘贴「纬度, 经度」/ Google 地图链接，找到坐标 "
                      "(地址搜索用 OpenStreetMap Nominatim，需要联网)")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        st = context.scene.lfsim_site
        if not st.query.strip():
            i18n.report(self, {'ERROR'}, "先在上面的框里输入地址或坐标")
            return {'CANCELLED'}
        try:
            lat, lon, name = geocode(st.query)
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "找地点失败：%s" % ex)
            return {'CANCELLED'}
        self._apply(context.scene, lat, lon, name)
        return {'FINISHED'}

    def _apply(self, scene, lat, lon, name):
        st = scene.lfsim_site
        st.latitude, st.longitude = lat, lon
        st.found = name[:200]
        from . import sky
        sky.set_location(scene, lat, lon)
        i18n.report(self, {'INFO'}, "%s (%.5f, %.5f)" % (name, lat, lon))

    def invoke(self, context, event):
        # address lookups go to a server: in the background, the UI keeps running
        import threading
        st = context.scene.lfsim_site
        if not st.query.strip():
            i18n.report(self, {'ERROR'}, "先在上面的框里输入地址或坐标")
            return {'CANCELLED'}
        q = st.query
        self._res = {}

        def work():
            try:
                self._res["ok"] = geocode(q)
            except Exception as ex:
                self._res["err"] = ex
        self._th = threading.Thread(target=work, daemon=True)
        self._th.start()
        self._scene = context.scene.name
        self._timer = context.window_manager.event_timer_add(0.25, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            context.window_manager.event_timer_remove(self._timer)
            return {'CANCELLED'}
        if event.type != 'TIMER' or self._th.is_alive():
            return {'PASS_THROUGH'}
        context.window_manager.event_timer_remove(self._timer)
        if "err" in self._res:
            i18n.report(self, {'ERROR'}, "找地点失败：%s" % self._res["err"])
            return {'CANCELLED'}
        lat, lon, name = self._res["ok"]
        self._apply(bpy.data.scenes.get(self._scene) or context.scene, lat, lon, name)
        return {'FINISHED'}


def site_cache_dir():
    """Main thread only (asks Blender where the user config lives)."""
    from . import library
    d = os.path.join(library.lib_dir(), "site_cache")
    os.makedirs(d, exist_ok=True)
    return d


def _cache_name(lat, lon, radius, terrain):
    # v2: finer ground (1 m) and more map features than sites cached before 1.6
    return "%.5f_%.5f_%d_%d_v2" % (lat, lon, int(round(radius)), 1 if terrain else 0)


def download_site(lat, lon, radius, terrain, stage=None, cache_dir=None):
    """Network part of a site import (no bpy: safe in a background thread).
    Buildings and terrain download at the same time; a place downloaded once
    is read from disk next time."""
    import concurrent.futures
    import gzip

    def say(t):
        if stage is not None:
            stage[0] = t

    base = os.path.join(cache_dir, _cache_name(lat, lon, radius, terrain)) if cache_dir else None
    if base and os.path.exists(base + ".json.gz"):
        say("读取已下载的场地 (本地)")
        with gzip.open(base + ".json.gz", "rt", encoding="utf-8") as fh:
            d = json.load(fh)
        dem = None
        if os.path.exists(base + ".tif"):
            with open(base + ".tif", "rb") as fh:
                dem = (fh.read(), d["dem_n"], d["dem_step"])
        return d["osm"], d.get("elev"), dem, None

    def get_dem():
        try:
            return download_dem(lat, lon, radius), None
        except Exception as ex:
            print("LFSim terrain: 3DEP:", ex)
        t = Terrain(radius, 20.0)
        fr = Frame(lat, lon)
        pts = [fr.latlon(x, y) for x, y in t.grid_points()] + [(lat, lon)]
        vals, src = fetch_elevations(pts, with_source=True)
        return None, {"h": vals, "src": src + " · 20 m 网格"}

    say("下载建筑、树、道路和地形 (同时进行)")
    warn = None
    elev = dem = None
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f_osm = ex.submit(fetch_osm, lat, lon, radius)
        f_dem = ex.submit(get_dem) if terrain else None
        js = f_osm.result()
        if f_dem is not None:
            say("等地形下载完")
            try:
                dem, elev = f_dem.result()
            except Exception as e:
                warn = "地形下载失败，用平地：%s" % e
    if base:
        try:
            d = {"osm": js, "elev": elev}
            if dem is not None:
                with open(base + ".tif", "wb") as fh:
                    fh.write(dem[0])
                d["dem_n"], d["dem_step"] = dem[1], dem[2]
            with gzip.open(base + ".json.gz", "wt", encoding="utf-8") as fh:
                json.dump(d, fh)
        except Exception as e:
            print("LFSim site cache:", e)
    return js, elev, dem, warn


AFTER_BUILD = []   # one-shot callbacks run after a site is built (used by the demo)


def build_downloaded(scene, lat, lon, radius, winter, js, elev, dem):
    from . import perf
    if isinstance(dem, tuple):
        try:
            dem = decode_dem(*dem)
        except Exception as ex:
            print("LFSim terrain: decode:", ex)
            dem = None
    with perf.timed(scene, "存场地数据"):
        save_cache({"lat": lat, "lon": lon, "radius": radius, "osm": js, "elev": elev, "dem": dem}, scene)
    scene.lfsim_site.cache = CACHE_TEXT
    with perf.timed(scene, "建场地"):
        stats, terrain = build_site(scene, js, lat, lon, radius, elev, 20.0, winter, dem=dem)
    hide_placeholders(scene)
    msg = "建筑 %d 栋 (其中 %d 栋高度为估计)，树 %d 棵，道路 %d 条" % (
        stats["buildings"], stats["estimated"], stats["trees"], stats["roads"])
    lo, hi = stats["terrain_range"]
    if hi - lo > 0.5:
        msg += "，地形高差 %.0f m" % (hi - lo)
    while AFTER_BUILD:
        try:
            AFTER_BUILD.pop(0)(scene)
        except Exception as ex:
            print("LFSim after site build:", ex)
    return msg


class LFSIM_OT_import_site(bpy.types.Operator):
    bl_idname = "lfsim.import_site"
    bl_label = "导入真实场地"
    bl_description = ("下载这个地点周围的建筑、树、道路、草坪和地形 (OpenStreetMap + USGS)。"
                      "在后台下载，Blender 不会卡住；Esc 取消")
    bl_options = {'REGISTER'}   # no undo step: Blender's undo would copy the whole site

    def _where(self, context):
        st = context.scene.lfsim_site
        return st.latitude, st.longitude

    def execute(self, context):
        # scripted use: download in the foreground
        scene = context.scene
        st = scene.lfsim_site
        if not getattr(bpy.app, "online_access", True):
            i18n.report(self, {'ERROR'}, "Blender 禁止联网：偏好设置 → 系统 → 网络 → 允许在线访问")
            return {'CANCELLED'}
        lat, lon = self._where(context)
        try:
            js, elev, dem, warn = download_site(lat, lon, st.radius, st.terrain, cache_dir=site_cache_dir())
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "下载失败：%s" % ex)
            return {'CANCELLED'}
        if warn:
            i18n.report(self, {'WARNING'}, warn)
        i18n.report(self, {'INFO'}, build_downloaded(scene, lat, lon, st.radius, st.winter, js, elev, dem))
        return {'FINISHED'}

    def invoke(self, context, event):
        import threading
        import time
        st = context.scene.lfsim_site
        if not getattr(bpy.app, "online_access", True):
            i18n.report(self, {'ERROR'}, "Blender 禁止联网：偏好设置 → 系统 → 网络 → 允许在线访问")
            return {'CANCELLED'}
        self._lat, self._lon = self._where(context)
        self._args = (st.radius, st.terrain, st.winter)
        self._stage = ["开始"]
        self._result = {}
        self._t0 = time.time()
        self._scene_name = context.scene.name
        cache_dir = site_cache_dir()

        def work():
            try:
                self._result["data"] = download_site(self._lat, self._lon, self._args[0], self._args[1],
                                                     self._stage, cache_dir)
            except Exception as ex:
                self._result["error"] = ex
        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.5, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _status(self, context, text):
        try:
            context.workspace.status_text_set(text)
        except Exception:
            pass

    def _finish(self, context):
        context.window_manager.event_timer_remove(self._timer)
        self._status(context, None)

    def modal(self, context, event):
        import time
        if event.type == 'ESC':
            self._finish(context)
            i18n.report(self, {'WARNING'}, "已取消下载场地")
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        if self._thread.is_alive():
            self._status(context, "LFSim：%s … %d 秒 (Esc 取消；可以继续操作)" % (
                self._stage[0], time.time() - self._t0))
            return {'PASS_THROUGH'}
        self._finish(context)
        if "error" in self._result:
            i18n.report(self, {'ERROR'}, "下载失败：%s (可以稍后重试，或用「从文件导入」)" % self._result["error"])
            return {'CANCELLED'}
        js, elev, dem, warn = self._result["data"]
        scene = bpy.data.scenes.get(self._scene_name) or context.scene
        if warn:
            i18n.report(self, {'WARNING'}, warn)
        r, _t, winter = self._args
        i18n.report(self, {'INFO'}, build_downloaded(scene, self._lat, self._lon, r, winter, js, elev, dem))
        return {'FINISHED'}


class LFSIM_OT_rebuild_site(bpy.types.Operator):
    bl_idname = "lfsim.rebuild_site"
    bl_label = "重建 (不重新下载)"
    bl_description = "Rebuild the site from the saved download, e.g. after switching winter/summer trees"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        st = scene.lfsim_site
        if not st.cache:
            return {'CANCELLED'}
        c = load_cache()
        if c is None:
            return {'CANCELLED'}
        build_site(scene, c["osm"], c["lat"], c["lon"], c["radius"], c["elev"], 20.0, st.winter, dem=c.get("dem"))
        return {'FINISHED'}


class LFSIM_OT_set_building_height(bpy.types.Operator):
    bl_idname = "lfsim.set_building_height"
    bl_label = "设建筑高度"
    bl_description = "Set the real height of the selected site building (from a photo, drawing or LiDAR)"
    bl_options = {'REGISTER', 'UNDO'}

    height: FloatProperty(name="高度 (m)", default=15.0, min=1.0, max=400.0)
    floors: bpy.props.IntProperty(name="或层数", default=0, min=0, max=100,
                                  description="If set, height = floors × 3.6 m + 1 m")

    def invoke(self, context, event):
        ob = _colls_active(context)
        if ob is not None and "lfsim_height" in ob:
            self.height = ob["lfsim_height"] * ob.scale.z
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        h = self.floors * LEVEL_M + 1.0 if self.floors else self.height
        n = 0
        for ob in _colls_selected(context):
            if ob.get(ROLE) != "SITE_BUILDING":
                continue
            ob.scale.z = h / ob["lfsim_height"]
            if ob.get("lfsim_height_estimated"):
                ob["lfsim_height_estimated"] = False
                ob.name = ob.name.replace(" (高度估计)", "")
                mats = _materials()
                if ob.data.materials[0] == mats["brick_est"]:
                    ob.data.materials[0] = mats["brick"]
            n += 1
        i18n.report(self, {'INFO'}, "%d 栋建筑设为 %.1f m" % (n, h))
        return {'FINISHED'}


class LFSIM_OT_cursor_latlon(bpy.types.Operator):
    bl_idname = "lfsim.cursor_latlon"
    bl_label = "3D 游标的经纬度"
    bl_description = "Show the latitude/longitude of the 3D cursor (to compare with Google Maps)"

    def execute(self, context):
        scene = context.scene
        o = scene.get("lfsim_site_origin")
        if not o:
            i18n.report(self, {'ERROR'}, "还没有导入场地")
            return {'CANCELLED'}
        c = scene.cursor.location
        lat, lon = Frame(o[0], o[1]).latlon(c.x, c.y)
        context.window_manager.clipboard = "%.6f, %.6f" % (lat, lon)
        i18n.report(self, {'INFO'}, "%.6f, %.6f (已复制，可粘贴到地图核对)" % (lat, lon))
        return {'FINISHED'}


classes = (
    LFSimSiteSettings,
    LFSIM_OT_geocode,
    LFSIM_OT_import_site,
    LFSIM_OT_rebuild_site,
    LFSIM_OT_set_building_height,
    LFSIM_OT_cursor_latlon,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_site = bpy.props.PointerProperty(type=LFSimSiteSettings)


def unregister():
    del bpy.types.Scene.lfsim_site
    for c in reversed(classes):
        bpy.utils.unregister_class(c)


def fetch_dem(lat0, lon0, radius, step=2.0):
    """USGS 3DEP elevation raster (1 m lidar where available, resampled to
    `step` metres) for the square around the origin, in one request.
    Returns {"step": step, "n": n, "h": [...]} rows from south to north."""
    return decode_dem(*download_dem(lat0, lon0, radius, step))
