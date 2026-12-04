"""Build public/map-data.js from the files in tools/data (see download.py) and boundary.geojson.

Drive times are worked out once here, per 40 m road cell, so the page only has to look them up.
Takes a few minutes.
"""
import collections
import heapq
import json
import math
import pathlib

HERE = pathlib.Path(__file__).parent
OUT = HERE.parent / "public" / "map-data.js"

MOSQUE, WORK = (39.6111, 24.4672), (39.60057, 24.45960)
KX, KY = 111320 * math.cos(math.radians(24.47)), 110750
# assumed km/h; DELAY covers signals and ordinary traffic. Tune against a real trip.
SPEED = {"motorway": 70, "trunk": 55, "primary": 45, "secondary": 40, "tertiary": 35,
         "unclassified": 30, "residential": 25, "living_street": 15, "service": 15}
DELAY = 1.3


def dist(a, b):
    return math.hypot((a[0] - b[0]) * KX, (a[1] - b[1]) * KY)


def inside(p, ring):
    x, y = p
    return sum((y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1
               for (x1, y1), (x2, y2) in zip(ring, ring[1:])) % 2 == 1


def near(graph, pt, radius):
    found = {n: 0 for n in graph if dist(n, pt) <= radius}
    return found or {min(graph, key=lambda n: dist(n, pt)): 0}


def tree(graph, sources):
    """Dijkstra from the destinations; nxt[n] is the next node on the way there."""
    best, nxt = dict(sources), {}
    q = [(v, k) for k, v in best.items()]
    heapq.heapify(q)
    while q:
        d, u = heapq.heappop(q)
        if d > best[u]:
            continue
        for v, w in graph.get(u, ()):
            if d + w < best.get(v, math.inf):
                best[v], nxt[v] = d + w, u
                heapq.heappush(q, (d + w, v))
    return best, nxt


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def road_graph(features):
    graph = collections.defaultdict(list)  # holds REVERSED edges: the search runs from the destination
    for f in features:
        p, c = f["properties"], [tuple(x) for x in f["geometry"]["coordinates"]]
        hw = p["highway"]
        kind = hw.removesuffix("_link")
        if kind not in SPEED:
            continue
        one = p["oneway"] or ("yes" if hw in ("motorway", "motorway_link") else "no")
        for a, b in zip(c, c[1:]):
            s = dist(a, b) / (SPEED[kind] / 3.6) * DELAY
            if one != "-1":
                graph[b].append((a, s))
            if one != "yes":
                graph[a].append((b, s))
    return graph


def park_outlines(elements):
    for e in elements:
        t = e.get("tags", {})
        if not t.get("leisure") or t.get("access") in ("private", "no") or "geometry" not in e:
            continue
        g = [(p["lon"], p["lat"]) for p in e["geometry"]]
        area = abs(sum(a[0] * KX * b[1] * KY - b[0] * KX * a[1] * KY for a, b in zip(g, g[1:]))) / 2
        if area >= 2000:  # skip pocket planting
            yield g


def main():
    graph = road_graph(load(HERE / "data" / "roads.geojson")["features"])
    haram = load(HERE / "boundary.geojson")["features"][0]["geometry"]["coordinates"][0]
    districts = []
    for f in load(HERE / "data" / "districts.geojson")["features"]:
        g = f["geometry"]
        outers = [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]
        districts.append((f["properties"]["name_en"], f["properties"]["name_ar"] or f["properties"]["name"], outers))

    # same order as the page draws them: drive to Mosque, drive to work.
    # The first destination is reached at the edge of its central area, not its centre.
    trees = [tree(graph, near(graph, MOSQUE, 400)), tree(graph, near(graph, WORK, 120))]
    ids = {n: i for i, n in enumerate(sorted(set().union(*(best for best, _ in trees))))}
    cells = {}
    for n in graph:
        if all(n in best for best, _ in trees):
            cells.setdefault((int(n[0] * KX // 40), int(n[1] * KY // 40)), n)

    data = {"haram": haram,
            "parks": [[[y, x] for x, y in g] for g in park_outlines(load(HERE / "data" / "parks.json"))],
            "pts": [[round(n[0], 5), round(n[1], 5)] for n in ids],
            "next": [[ids[nxt[n]] if n in nxt else -1 for n in ids] for _, nxt in trees],
            "nodes": [[round(n[0], 5), round(n[1], 5)] + [round(best[n] / 60, 1) for best, _ in trees] + [ids[n]]
                      for n in cells.values()]}

    drive_m, drive_w = trees[0][0], trees[1][0]
    stats = []
    for en, ar, outers in districts:
        ns = [n for n in cells.values() if any(inside(n, r) for r in outers)]
        if not ns:
            continue
        mid = lambda g: round(sorted(g[n] / 60 for n in ns)[len(ns) // 2])
        at = [sum(n[i] for n in ns) / len(ns) for i in (0, 1)]
        at = min(ns, key=lambda n: dist(n, at))  # a road point near the middle of the district
        stats.append({"at": [round(at[1], 5), round(at[0], 5)], "ar": ar, "en": en,
                      "share": sum(inside(n, haram) for n in ns) / len(ns),
                      "drive": mid(drive_m), "work": mid(drive_w)})

    # Not a district in the OpenStreetMap layer: placed at one point, outside the boundary.
    # ponytail: one point stands for the whole district; use its polygon if one turns up.
    p = (39.5211, 24.38)
    n = min(cells.values(), key=lambda c: dist(c, p))
    assert not inside(p, haram)
    stats.append({"at": [p[1], p[0]], "ar": "حمراء الأسد", "en": "Hamra Al Asad", "share": 0,
                  "drive": round(drive_m[n] / 60), "work": round(drive_w[n] / 60)})
    data["districts"] = stats
    data["shapes"] = [[en, [[[round(y, 5), round(x, 5)] for x, y in r] for r in outers]]
                      for en, ar, outers in districts]
    OUT.write_text("const DATA = " + json.dumps(data, separators=(",", ":")) + ";\n",
                   encoding="utf-8", newline="\n")
    print(len(data["nodes"]), "road cells,", round(OUT.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
