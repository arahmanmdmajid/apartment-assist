"""Download districts, roads and parks from OpenStreetMap (Overpass) into tools/data."""
import json, pathlib, sys, time, collections, urllib.request, urllib.parse

sys.stdout.reconfigure(encoding="utf-8")
here = pathlib.Path(__file__).parent / "data"
here.mkdir(exist_ok=True)
BOX = "(24.30,39.40,24.65,39.80)"

def overpass(query):
    data = urllib.parse.urlencode({"data": f"[out:json][timeout:180];{query}"}).encode()
    for attempt in range(6):
        try:
            req = urllib.request.Request("https://overpass-api.de/api/interpreter", data, {"User-Agent": "generic-client"})
            r = json.load(urllib.request.urlopen(req, timeout=240))
            assert "remark" not in r, r.get("remark")  # remark = truncated result
            return r["elements"]
        except Exception as ex:
            print("retry", attempt, ex)
            time.sleep(20)
    sys.exit("Overpass unavailable")

def stitch(segs):
    """Join way pieces end to end into closed rings; returns (rings, unclosed count)."""
    rings, bad, segs = [], 0, list(segs)
    while segs:
        ring = segs.pop()
        while ring[0] != ring[-1]:
            for i, s in enumerate(segs):
                if ring[-1] in (s[0], s[-1]):
                    s = segs.pop(i)
                    ring = ring + (s if s[0] == ring[-1] else s[::-1])[1:]
                    break
            else:
                break
        if ring[0] == ring[-1] and len(ring) > 3:
            rings.append(ring)
        else:
            bad += 1
    return rings, bad

assert stitch([[1, 2], [3, 2], [3, 4, 1]])[0][0][0] == stitch([[1, 2], [3, 2], [3, 4, 1]])[0][0][-1]

def inside(p, r):
    x, y = p
    return sum((y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1
               for (x1, y1), (x2, y2) in zip(r, r[1:])) % 2 == 1

def ccw(r):
    return sum((x2 - x1) * (y2 + y1) for (x1, y1), (x2, y2) in zip(r, r[1:])) < 0

coords = lambda g: [[p["lon"], p["lat"]] for p in g]

def save(name, features):
    path = here / name
    path.write_text(json.dumps({"type": "FeatureCollection",
                                "attribution": "© OpenStreetMap contributors, ODbL",
                                "features": features}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(name, len(features), "features", round(path.stat().st_size / 1e6, 1), "MB")

districts, problems = [], []
for rel in overpass(f"relation[boundary=administrative][admin_level=10]{BOX};out geom;"):
    parts = {"outer": [], "inner": []}
    for m in rel["members"]:
        if m["type"] == "way" and "geometry" in m:
            parts["inner" if m["role"] == "inner" else "outer"].append(coords(m["geometry"]))
    outers, bad = stitch(parts["outer"])
    inners, bad_in = stitch(parts["inner"])
    t = rel["tags"]
    label = t.get("name:en") or t.get("name") or str(rel["id"])
    if bad or bad_in or not outers:
        problems.append((label, rel["id"]))
    if not outers:
        continue
    polys = [[o if ccw(o) else o[::-1]] + [i[::-1] if ccw(i) else i for i in inners if inside(i[0], o)] for o in outers]
    districts.append({"type": "Feature",
                      "properties": {"osm_id": rel["id"], "name": t.get("name"), "name_ar": t.get("name:ar"),
                                     "name_en": t.get("name:en")},
                      "geometry": {"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1
                      else {"type": "MultiPolygon", "coordinates": polys}})
save("districts.geojson", districts)
print("unclosed:", problems)
print("missing name_en:", sum(not f["properties"]["name_en"] for f in districts))

keys = ["name", "name:ar", "name:en", "highway", "ref", "oneway", "lanes", "maxspeed", "surface", "bridge", "tunnel"]
roads = [{"type": "Feature",
          "properties": {"osm_id": w["id"], **{k.replace(":", "_"): w["tags"].get(k) for k in keys}},
          "geometry": {"type": "LineString", "coordinates": coords(w["geometry"])}}
         for w in overpass(f"way[highway]{BOX};out geom;")]
save("roads.geojson", roads)
print(collections.Counter(f["properties"]["highway"] for f in roads).most_common())

parks = overpass('(nwr[leisure~"^(park|garden)$"](24.34,39.50,24.56,39.70););out geom;')
(here / "parks.json").write_text(json.dumps(parks, ensure_ascii=False), encoding="utf-8")
print("parks.json", len(parks), "elements")
