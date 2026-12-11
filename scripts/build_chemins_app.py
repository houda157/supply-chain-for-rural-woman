"""Tracés routiers OSM entre les points d'un run, pour la carte de l'interface (affichage seulement).

    python scripts/build_chemins_app.py --pbf tunisia.osm.pbf --run runs/01_baseline

Écrit app/donnees/chemins_osm.json : points (pour vérifier que le jeu de données est le même) et un
tracé encodé (format « polyline », précision 5) par paire ordonnée. Plus court chemin en temps sur le
graphe orienté OSM. Les modules M1 à M6 ne lisent pas ce fichier : leurs distances ne changent pas.
Dépendances : osmium, scipy, numpy, shapely, pandas.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import osmium
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString

RACINE = Path(__file__).resolve().parents[1]
VITESSES = {"motorway": 100, "trunk": 80, "primary": 70, "secondary": 60, "tertiary": 50,
            "unclassified": 35, "residential": 30, "service": 20, "living_street": 20, "track": 15}


def encoder(coords) -> str:
    out, prec = [], (0, 0)
    for la, lo in coords:
        cur = (round(la * 1e5), round(lo * 1e5))
        for v in (cur[0] - prec[0], cur[1] - prec[1]):
            v = ~(v << 1) if v < 0 else v << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        prec = cur
    return "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pbf", required=True)
    ap.add_argument("--run", default=str(RACINE / "runs" / "01_baseline"))
    ap.add_argument("--source", default="OpenStreetMap (ODbL)")
    ap.add_argument("--sortie", default=str(RACINE / "app" / "donnees" / "chemins_osm.json"), help="un fichier par région : chemins_osm_<region>.json")
    a = ap.parse_args()
    p = pd.read_csv(Path(a.run) / "points.csv", dtype=str)
    pts = {r.point_id: (float(r.lat), float(r.lon)) for r in p.itertuples()}
    la = [v[0] for v in pts.values()]
    lo = [v[1] for v in pts.values()]
    b = (min(la) - .2, max(la) + .2, min(lo) - .2, max(lo) + .2)

    idx, xy, arcs = {}, [], []
    fp = osmium.FileProcessor(a.pbf).with_locations().with_filter(osmium.filter.KeyFilter("highway"))
    for o in fp:
        if not o.is_way():
            continue
        cl = o.tags.get("highway", "").removesuffix("_link")
        if cl not in VITESSES or o.tags.get("access") in ("no", "private"):
            continue
        nds = [(n.ref, n.lat, n.lon) for n in o.nodes if n.location.valid()]
        if not any(b[0] <= n[1] <= b[1] and b[2] <= n[2] <= b[3] for n in nds):
            continue
        ow = o.tags.get("oneway", "")
        ow = "yes" if not ow and (cl == "motorway" or o.tags.get("junction") == "roundabout") else ow
        for n in nds:
            if n[0] not in idx:
                idx[n[0]] = len(xy)
                xy.append(n[1:])
        for m, n in zip(nds, nds[1:]):
            i, j = idx[m[0]], idx[n[0]]
            km = 111.32 * np.hypot(m[1] - n[1], (m[2] - n[2]) * np.cos(np.radians(m[1])))
            if i == j or km == 0:
                continue
            h = km / VITESSES[cl]
            if ow != "-1":
                arcs.append((i, j, h, km))
            if ow not in ("yes", "1", "true"):
                arcs.append((j, i, h, km))
    xy, n = np.array(xy), len(xy)
    best = {}
    for i, j, h, km in arcs:
        if (i, j) not in best or h < best[i, j][0]:
            best[i, j] = (h, km)
    I, J = np.array(list(best)).T
    W = np.array([v[0] for v in best.values()])
    g = csr_matrix((W, (I, J)), shape=(n, n))
    _, lab = connected_components(g, directed=True, connection="strong")
    keep = np.flatnonzero(lab == np.bincount(lab).argmax())
    k = np.array([1, np.cos(np.radians(36.5))])
    d, q = cKDTree(xy[keep] * k).query(np.array(list(pts.values())) * k)
    noeud = dict(zip(pts, keep[q]))
    print(f"{n} noeuds ; accrochage max {d.max() * 111.32:.2f} km")
    routes, ids = {}, list(pts)
    _, pred = dijkstra(g, indices=[noeud[i] for i in ids], return_predecessors=True)
    for s, x in enumerate(ids):
        for y in ids:
            if x == y:
                continue
            ch, c, km = [], noeud[y], 0.0
            while c != noeud[x]:
                ch.append(c)
                pr = pred[s, c]
                assert pr >= 0, (x, y)
                km += best[pr, c][1]
                c = pr
            ch.append(c)
            co = [pts[x], *map(tuple, xy[ch[::-1]]), pts[y]]
            co = list(LineString(co).simplify(0.0006).coords)
            routes[f"{x}>{y}"] = [encoder(co), round(km, 2)]
    out = Path(a.sortie)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"source": a.source, "points": pts, "routes": routes}, separators=(",", ":")))
    print(out, out.stat().st_size // 1024, "Ko")


if __name__ == "__main__":
    main()
