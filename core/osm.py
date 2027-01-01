# SPDX-License-Identifier: GPL-3.0-or-later
"""OpenStreetMap and terrain data: download, parse, heights, geocoding. No Blender."""
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request


UA = "LFSim Blender add-on (photography pre-visualisation)"


OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")


R_EARTH = 6371008.8


LEVEL_M = 3.6


DEFAULT_H = {"house": 8.0, "garage": 3.5, "shed": 3.0, "roof": 4.0, "church": 18.0,
             "university": 16.0, "dormitory": 14.0, "parking": 12.0}


ROAD_W = {"motorway": 14, "trunk": 12, "primary": 12, "secondary": 10, "tertiary": 8,
          "residential": 7, "unclassified": 6, "service": 4, "living_street": 5,
          "pedestrian": 6, "footway": 2.2, "path": 1.8, "cycleway": 2.0, "steps": 2.0}


class Frame:
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        self.k = math.cos(math.radians(lat0))

    def xy(self, lat, lon):
        return (math.radians(lon - self.lon0) * R_EARTH * self.k,
                math.radians(lat - self.lat0) * R_EARTH)

    def latlon(self, x, y):
        return (self.lat0 + math.degrees(y / R_EARTH),
                self.lon0 + math.degrees(x / (R_EARTH * self.k)))


def overpass_query(lat, lon, radius):
    a = "(around:%d,%.6f,%.6f)" % (radius, lat, lon)
    return ("[out:json][timeout:90];("
            "way[\"building\"]{a};relation[\"building\"]{a};way[\"building:part\"]{a};"
            "node[\"natural\"=\"tree\"]{a};way[\"natural\"=\"tree_row\"]{a};"
            "way[\"highway\"]{a};"
            "way[\"landuse\"~\"grass|meadow|recreation_ground\"]{a};"
            "relation[\"landuse\"~\"grass|meadow|recreation_ground\"]{a};"
            "way[\"leisure\"~\"park|garden|pitch\"]{a};relation[\"leisure\"~\"park|garden|pitch\"]{a};"
            "way[\"amenity\"=\"parking\"]{a};way[\"place\"=\"square\"]{a};way[\"area:highway\"]{a};"
            "way[\"natural\"=\"water\"]{a};relation[\"natural\"=\"water\"]{a};"
            "way[\"barrier\"~\"^(retaining_wall|wall|city_wall)$\"]{a};"
            "node[\"tourism\"=\"artwork\"]{a};way[\"tourism\"=\"artwork\"]{a};"
            ");out body;>;out skel qt;").replace("{a}", a)


def _post(url, data, timeout=60):
    req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": data}).encode(),
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_osm(lat, lon, radius):
    q = overpass_query(lat, lon, radius)
    err = None
    for url in OVERPASS:
        try:
            return _post(url, q)
        except Exception as ex:  # try the mirror
            err = ex
    raise err


def fetch_elevations(points, with_source=False):
    """points: [(lat, lon)] -> [metres]. USGS 10 m NED through OpenTopoData
    (US, 100 points per request, 1 request per second); elsewhere or on
    failure the Copernicus 90 m DEM through Open-Meteo. with_source: also say which."""
    try:
        v = _fetch_opentopodata(points, "ned10m")
        return (v, "USGS NED 10 m") if with_source else v
    except Exception as ex:
        print("LFSim terrain: OpenTopoData:", ex)
    v = _fetch_open_meteo(points)
    return (v, "Copernicus DEM 90 m") if with_source else v


def _fetch_opentopodata(points, dataset):
    import time
    out = []
    for i in range(0, len(points), 100):
        chunk = points[i:i + 100]
        loc = "|".join("%.6f,%.6f" % p for p in chunk)
        req = urllib.request.Request("https://api.opentopodata.org/v1/%s?locations=%s" % (dataset, loc),
                                     headers={"User-Agent": UA})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    js = json.loads(r.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as ex:
                if ex.code != 429 or attempt == 3:
                    raise
                time.sleep(2.0 * (attempt + 1))
        vals = [x.get("elevation") for x in js["results"]]
        if any(v is None for v in vals):
            raise ValueError("no data here (outside the US?)")
        out += vals
        time.sleep(1.1)
    return out


def _fetch_open_meteo(points):
    import time
    out = []
    for i in range(0, len(points), 100):
        chunk = points[i:i + 100]
        q = urllib.parse.urlencode({"latitude": ",".join("%.6f" % p[0] for p in chunk),
                                    "longitude": ",".join("%.6f" % p[1] for p in chunk)})
        req = urllib.request.Request("https://api.open-meteo.com/v1/elevation?" + q, headers={"User-Agent": UA})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    out += json.loads(r.read().decode("utf-8"))["elevation"]
                break
            except urllib.error.HTTPError as ex:
                if ex.code != 429 or attempt == 4:
                    raise
                time.sleep(3.0 * (attempt + 1))
        time.sleep(1.0)
    return out


def parse_length(v):
    """'12', '12 m', '40 ft', "40'" -> metres or None."""
    if v is None:
        return None
    v = str(v).strip().lower().replace(",", ".")
    m = re.match(r"^([0-9.]+)\s*(m|meters?|metres?|ft|feet|')?", v)
    if not m:
        return None
    try:
        x = float(m.group(1))
    except ValueError:
        return None
    if m.group(2) in ("ft", "feet", "'"):
        x *= 0.3048
    return x


def building_height(tags):
    """(base, top, estimated?)"""
    h = parse_length(tags.get("height"))
    base = parse_length(tags.get("min_height"))
    lv = tags.get("building:levels")
    mlv = tags.get("building:min_level")
    try:
        lv = float(lv) if lv is not None else None
    except ValueError:
        lv = None
    try:
        mlv = float(mlv) if mlv is not None else None
    except ValueError:
        mlv = None
    if base is None:
        base = mlv * LEVEL_M if mlv is not None else 0.0
    if h is not None:
        return base, h, False
    roof = parse_length(tags.get("roof:height")) or 0.0
    if lv is not None:
        return base, lv * LEVEL_M + roof + 1.0, False
    return base, DEFAULT_H.get(tags.get("building", ""), 12.0), True


def _join_rings(ways):
    """Join open way segments (lists of node ids) into closed rings."""
    segs = [list(w) for w in ways if len(w) >= 2]
    rings = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == cur[-1]:
                    cur += s[1:]
                elif s[-1] == cur[-1]:
                    cur += s[-2::-1]
                elif s[-1] == cur[0]:
                    cur = s[:-1] + cur
                elif s[0] == cur[0]:
                    cur = s[::-1][:-1] + cur
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if cur[0] == cur[-1] and len(cur) >= 4:
            rings.append(cur)
    return rings


def surface_kind(tags):
    """What covers the ground inside an area: grass, paved, water, or None."""
    if tags.get("natural") == "water":
        return "water"
    if tags.get("amenity") == "parking" or tags.get("place") == "square" or "area:highway" in tags or (
            tags.get("highway") and tags.get("area") == "yes"):
        return "paved"
    if tags.get("leisure") == "pitch":
        surf = tags.get("surface", "grass")
        return "grass" if surf in ("grass", "artificial_turf", "dirt") else "paved"
    if tags.get("landuse") in ("grass", "meadow", "recreation_ground") or tags.get("leisure") in ("park", "garden"):
        return "grass"
    return None


WALL_H = {"retaining_wall": 1.2, "wall": 1.5, "city_wall": 4.0}


def parse(js, frame):
    nodes, ways, rels = {}, {}, []
    for e in js.get("elements", []):
        t = e["type"]
        if t == "node":
            nodes[e["id"]] = e
        elif t == "way":
            ways[e["id"]] = e
        elif t == "relation":
            rels.append(e)

    def ring_xy(ids):
        pts = []
        for i in ids:
            n = nodes.get(i)
            if n is None or "lat" not in n:
                return None
            pts.append(frame.xy(n["lat"], n["lon"]))
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return pts if len(pts) >= 3 else None

    out = {"buildings": [], "trees": [], "roads": [], "lawns": [], "artworks": [], "surfaces": [], "walls": []}
    used_ways = set()
    for r in rels:
        tags = r.get("tags", {})
        kind = surface_kind(tags)
        if kind and tags.get("type") == "multipolygon":
            outers = [ways[m["ref"]]["nodes"] for m in r.get("members", [])
                      if m["type"] == "way" and m.get("role") in ("outer", "") and m["ref"] in ways]
            for ring in _join_rings(outers):
                pts = ring_xy(ring)
                if pts:
                    out["surfaces"].append({"kind": kind, "tags": tags, "ring": pts})
            continue
        if "building" not in tags and "building:part" not in tags:
            continue
        outers = [ways[m["ref"]]["nodes"] for m in r.get("members", [])
                  if m["type"] == "way" and m.get("role") in ("outer", "") and m["ref"] in ways]
        for m in r.get("members", []):
            if m["type"] == "way":
                used_ways.add(m["ref"])
        for ring in _join_rings(outers):
            pts = ring_xy(ring)
            if pts:
                out["buildings"].append({"id": "r%d" % r["id"], "tags": tags, "ring": pts})
    has_parts = any("building:part" in w.get("tags", {}) for w in ways.values())
    for w in ways.values():
        tags = w.get("tags", {})
        if not tags:
            continue
        ids = w.get("nodes", [])
        closed = len(ids) > 3 and ids[0] == ids[-1]
        if ("building" in tags or "building:part" in tags) and closed and w["id"] not in used_ways:
            pts = ring_xy(ids)
            if pts:
                out["buildings"].append({"id": "w%d" % w["id"], "tags": tags, "ring": pts})
        elif "highway" in tags and tags.get("area") != "yes":
            if tags.get("tunnel") in ("yes", "building_passage", "culvert") or tags.get("covered") == "yes":
                continue                      # under the ground or under a roof: not on the surface
            pts = [frame.xy(nodes[i]["lat"], nodes[i]["lon"]) for i in ids if i in nodes]
            if len(pts) >= 2:
                out["roads"].append({"tags": tags, "line": pts})
        elif tags.get("barrier") in WALL_H:
            pts = [frame.xy(nodes[i]["lat"], nodes[i]["lon"]) for i in ids if i in nodes]
            if len(pts) >= 2:
                out["walls"].append({"tags": tags, "line": pts})
        elif closed and surface_kind(tags):
            pts = ring_xy(ids)
            if pts:
                kind = surface_kind(tags)
                out["surfaces"].append({"kind": kind, "tags": tags, "ring": pts})
                if kind == "grass":
                    out["lawns"].append({"tags": tags, "ring": pts})
        elif tags.get("natural") == "tree_row":
            for i in ids[::2]:
                if i in nodes:
                    out["trees"].append({"tags": tags, "xy": frame.xy(nodes[i]["lat"], nodes[i]["lon"])})
        elif tags.get("tourism") == "artwork":
            pts = ring_xy(ids)
            if pts:
                cx = sum(p[0] for p in pts) / len(pts)
                cy = sum(p[1] for p in pts) / len(pts)
                out["artworks"].append({"tags": tags, "xy": (cx, cy)})
    # a building outline that has building:part children is drawn by its parts
    if has_parts:
        parts = [b for b in out["buildings"] if "building:part" in b["tags"]]
        if parts:
            def inside(pt, ring):
                x, y = pt
                c = False
                for i in range(len(ring)):
                    x1, y1 = ring[i]
                    x2, y2 = ring[i - 1]
                    if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
                        c = not c
                return c
            keep = []
            for b in out["buildings"]:
                if "building:part" not in b["tags"] and any(
                        inside((sum(p[0] for p in q["ring"]) / len(q["ring"]),
                                sum(p[1] for p in q["ring"]) / len(q["ring"])), b["ring"]) for q in parts):
                    continue
                keep.append(b)
            out["buildings"] = keep
    for n in nodes.values():
        tags = n.get("tags", {})
        if tags.get("natural") == "tree":
            out["trees"].append({"tags": tags, "xy": frame.xy(n["lat"], n["lon"])})
        elif tags.get("tourism") == "artwork":
            out["artworks"].append({"tags": tags, "xy": frame.xy(n["lat"], n["lon"])})
    return out


class Terrain:
    def __init__(self, radius, step, heights=None):
        self.r, self.step = radius, step
        self.n = int(math.ceil(2 * radius / step)) + 1
        self.h = heights or [[0.0] * self.n for _ in range(self.n)]

    def grid_points(self):
        return [(-self.r + i * self.step, -self.r + j * self.step) for j in range(self.n) for i in range(self.n)]

    def set_flat(self, values, origin):
        for j in range(self.n):
            for i in range(self.n):
                self.h[j][i] = values[j * self.n + i] - origin

    def z(self, x, y):
        fx = (x + self.r) / self.step
        fy = (y + self.r) / self.step
        i = max(0, min(self.n - 2, int(math.floor(fx))))
        j = max(0, min(self.n - 2, int(math.floor(fy))))
        u = max(0.0, min(1.0, fx - i))
        v = max(0.0, min(1.0, fy - j))
        h = self.h
        return ((1 - u) * (1 - v) * h[j][i] + u * (1 - v) * h[j][i + 1]
                + (1 - u) * v * h[j + 1][i] + u * v * h[j + 1][i + 1])

    def is_flat(self):
        return all(abs(v) < 1e-6 for row in self.h for v in row)


def _smooth(h, n):
    import numpy as np
    a = np.asarray(h, dtype=np.float64).reshape(n, n)
    p = np.pad(a, 1, mode="edge")
    k = np.zeros_like(a)
    w = np.zeros_like(a)
    ones = np.pad(np.ones_like(a), 1)
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            wt = 2.0 if dj == di == 0 else 1.0
            sl = (slice(1 + dj, 1 + dj + n), slice(1 + di, 1 + di + n))
            k += p[sl] * ones[sl] * wt
            w += ones[sl] * wt
    return (k / w).tolist()


def _ccw(ring):
    a = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i - 1]
        x2, y2 = ring[i]
        a += x1 * y2 - x2 * y1
    return ring if a > 0 else ring[::-1]


def geocode(query):
    """Coordinates from "lat, lon", a Google/Apple/OSM map link, or an address (OSM Nominatim)."""
    import re
    import urllib.parse
    import urllib.request
    q = query.strip()
    pats = [r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", r"@(-?\d+\.\d+),(-?\d+\.\d+)",
            r"[?&](?:q|ll|query|center)=(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)",
            r"#map=\d+/(-?\d+\.\d+)/(-?\d+\.\d+)",
            r"^\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)\s*$"]
    for p in pats:
        m = re.search(p, q)
        if m:
            lat, lon = float(m.group(1)), float(m.group(2))
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon, "%.6f, %.6f" % (lat, lon)
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1})
    req = urllib.request.Request(url, headers={"User-Agent": "LFSim/1.0 (Blender add-on)",
                                               "Accept-Language": "zh-CN,en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode("utf-8"))
    if not res:
        raise ValueError("没找到：换个写法，或从地图复制坐标")
    return float(res[0]["lat"]), float(res[0]["lon"]), res[0].get("display_name", q)


def dem_step(radius):
    """Ground grid spacing: 1 m for sites up to 300 m across a radius, coarser beyond (at most 601 points a
    side, so the terrain stays light). USGS 3DEP serves lidar at 1 m in most of the US."""
    return max(1.0, round(radius / 300.0, 2))


def download_dem(lat0, lon0, radius, step=None):
    """Network part only (no bpy): the raw TIFF bytes."""
    step = step or dem_step(radius)
    n = int(round(2 * radius / step)) + 1
    half = radius + step / 2.0
    dlat = math.degrees(half / R_EARTH)
    dlon = math.degrees(half / (R_EARTH * math.cos(math.radians(lat0))))
    q = {"bbox": "%.7f,%.7f,%.7f,%.7f" % (lon0 - dlon, lat0 - dlat, lon0 + dlon, lat0 + dlat),
         "bboxSR": 4326, "imageSR": 4326, "size": "%d,%d" % (n, n), "format": "tiff", "pixelType": "F32",
         "interpolation": "RSP_BilinearInterpolation", "f": "image"}
    url = ("https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?"
           + urllib.parse.urlencode(q))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read()
    if not data.startswith((b"II*", b"MM\x00*")):
        raise ValueError("no elevation raster here (outside the US?)")
    return data, n, step
