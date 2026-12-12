"""Region-parameterized rich demo data (same vault format as data_gen.build_rich).

`build_sousse` / `build_sfax` reuse the NW generator's logic (seasonality,
quotas, demand cover, sites, fleet, channels, price levels) with different
geography: Sahel hintelands (Sousse/Monastir/Mahdia/Kairouan/Zaghouan) and
the south-east (Sfax/Gabès/Gafsa/Sidi Bouzid). Demo data only — plausible,
seeded, not official statistics.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_gen import PARAMS, PRODUCTS, WEEKS, _km, _w  # noqa: E402

SEASON = {"PR01": [0.6, 1.0, 1.3, 1.3, 1.0, 0.7], "PR02": [1.0, 1.0, 1.1, 1.1, 1.0, 1.0],
          "PR03": [0.8, 0.9, 1.0, 1.2, 1.2, 1.0], "PR04": [0.7, 0.8, 1.0, 1.2, 1.3, 1.3],
          "PR05": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]}

_LAND_CACHE: list | None = None


def _land_tiles():
    """Slope rasters as a land mask (sea samples are exactly 0.0)."""
    global _LAND_CACHE
    if _LAND_CACHE is None:
        import rasterio

        root = Path(__file__).resolve().parents[1]
        _LAND_CACHE = []
        for p in sorted((root / "data" / "processed" / "tiles").glob("tile_*_*.slope_pct.tif")):
            ds = rasterio.open(p)
            _LAND_CACHE.append(ds)
    return _LAND_CACHE


def _coast_cap(lat: float) -> float:
    """Approx. easternmost land longitude by latitude band (demo-grade).

    Fallback when no slope rasters are present (clean checkout): a point is
    'on land' when west of the cap for its latitude band. Bands follow the
    Tunisian shoreline (Mahdia peninsula bulges east near lat 35.5).
    """
    if lat >= 36.9:
        return 10.35
    if lat >= 36.3:
        return 10.70
    if lat >= 35.75:
        return 10.55
    if lat >= 35.4:
        return 11.10  # Mahdia peninsula
    if lat >= 34.7:
        return 10.90  # Sfax coast
    if lat >= 34.2:
        return 10.85
    if lat >= 33.4:
        return 10.20  # Gabès coast
    return 11.10


def on_land(lat: float, lon: float) -> bool:
    """True if the slope raster at (lat, lon) is land (>0); coastline-cap fallback."""
    import numpy as np

    for ds in _land_tiles():
        if ds.bounds.left <= lon <= ds.bounds.right and ds.bounds.bottom <= lat <= ds.bounds.top:
            v = float(list(ds.sample([(lon, lat)]))[0][0])
            return bool(np.isfinite(v) and v > 0)
    return lon <= _coast_cap(lat)


def clamp_on_land(lat: float, lon: float) -> tuple[float, float]:
    """Shift west (~1 km steps, max ~40 km) until on land; deterministic."""
    for _ in range(40):
        if on_land(lat, lon):
            return lat, lon
        lon -= 0.01
    return lat, lon


def ensure_on_land(pts: pd.DataFrame) -> pd.DataFrame:
    """Apply clamp_on_land to every row with lat/lon columns (copy returned)."""
    out = pts.copy()
    fixed = [clamp_on_land(float(r.lat), float(r.lon)) for r in out.itertuples(index=False)]
    out["lat"] = [round(a, 5) for a, _ in fixed]
    out["lon"] = [round(b, 5) for _, b in fixed]
    return out
BASE_KG = {"PR01": 50, "PR02": 58, "PR03": 52, "PR04": 30, "PR05": 44}
COVER = {"PR01": 0.95, "PR02": 0.8, "PR03": 0.8, "PR04": 0.95, "PR05": 0.85}
SITE_OPTS = {"H01": [("retrofit", 40000, 3500, 4000, 450, 1, 1, 1, 18),
                     ("neuf_petit", 90000, 5000, 6000, 700, 1, 1, 1, 18)],
             "H02": [("retrofit", 35000, 3000, 3500, 400, 1, 1, 1, 22),
                     ("neuf_petit", 85000, 4500, 5000, 650, 1, 1, 1, 22)],
             "H03": [("neuf_petit", 85000, 4500, 5000, 650, 1, 1, 1, 15),
                     ("neuf_grand", 150000, 7000, 9000, 1200, 1, 1, 1, 15)],
             "H04": [("retrofit", 30000, 2800, 2500, 350, 1, 1, 1, 25),
                     ("neuf_grand", 150000, 7000, 9000, 1200, 1, 1, 1, 25)],
             "H05": [("retrofit", 55000, 4200, 4000, 600, 1, 1, 1, 20)]}


def build_region(d: Path, *, hub_sites, zones_cueillette, producer_products,
                 client_zones, weights, grouped, seed: int) -> None:
    rnd = random.Random(seed)
    pts, alt = [], {}
    for h, (nom, la, lo, al) in hub_sites.items():
        la, lo = clamp_on_land(la, lo)
        pts.append([h, "hub", "", nom, la, lo, "", "", 480, 1080, 0, "1;2;3;4;5;6"])
        alt[h] = al
    prods = {}
    n = 0
    for f, zc in zones_cueillette.items():
        la, lo, al, spread = zc[:4]
        east = zc[4] if len(zc) > 4 else spread  # max eastward jitter (coastal caps keep points on land)
        for k in range(rnd.choice([4, 5]) if f in ("F01", "F03") else 4):
            n += 1
            pid = f"P{n:03d}"
            lat, lon = la + rnd.uniform(-spread, spread), lo + rnd.uniform(-spread, east)
            lat, lon = clamp_on_land(lat, lon)
            piste = f in ("F01", "F03") and k == 0
            prods[pid] = (lat, lon, f, producer_products[f], piste)
            alt[pid] = al + rnd.randint(-80, 150)
            days = rnd.choice(["1;3;5", "2;4;6", "1;2;3;4;5", "1;3;4;6"])
            pts.append([pid, "productrice", "", f"Cooperative {pid}", round(lat, 5), round(lon, 5),
                        "", f, 480, 780, 12, days])
    clients = {}
    cn = 0
    for z, zc in client_zones.items():
        nom, la, lo = zc[:3]
        east_c = zc[3] if len(zc) > 3 else 0.02  # coastal clients: cap eastward jitter
        for k in range(4):
            cn += 1
            cid = f"C{cn:04d}"
            lat, lon = la + rnd.uniform(-.02, .02), lo + rnd.uniform(-.02, east_c)
            lat, lon = clamp_on_land(lat, lon)
            sous = "labo" if (z == "Z04" and k == 0) else "marche" if k == 0 else "particulier"
            clients[cid] = (lat, lon, z)
            alt[cid] = 100
            pts.append([cid, "client", sous, f"{nom} client {k + 1}", round(lat, 5), round(lon, 5), z, "",
                        480, 1020, 6, rnd.choice(["1;2;3;4;5;6", "1;2;3;4;5", "2;3;4;5;6"])])
    _w(d, "points.csv", ["point_id", "type_point", "sous_type", "nom", "lat", "lon", "zone_id",
                         "zone_cueillette_id", "fenetre_debut_min", "fenetre_fin_min",
                         "temps_service_min", "jours_disponibles"], pts)
    _w(d, "produits.csv", ["produit_id", "nom", "categorie", "kg_par_unite", "stockable", "duree_vie_semaines",
                           "taux_perte_reception", "cout_stockage_dt_kg_semaine", "valeur_perte_dt_kg",
                           "stock_securite_kg", "delai_max_frais_h", "prix_catalogue_dt_kg", "coef_volume"],
       [[p[0], p[1], p[2], 1, p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11]] for p in PRODUCTS])

    offres, grades = [], []
    for pid, (_la, _lo, f, plist, _piste) in prods.items():
        for pr in rnd.sample(plist, 2):
            grades.append([pid, pr, rnd.choice([1, 2, 2, 3, 3])])
            b = BASE_KG[pr] * rnd.uniform(0.7, 1.4)
            for i, t in enumerate(WEEKS):
                offres.append([pid, pr, t, round(b * SEASON[pr][i] * rnd.uniform(0.9, 1.1), 1)])
    _w(d, "offres.csv", ["productrice_id", "produit_id", "semaine", "kg_declares"], offres)
    _w(d, "grades.csv", ["productrice_id", "produit_id", "grade"], grades)

    quotas = []
    for f, plist in producer_products.items():
        for pr in plist:
            if pr in ("PR01", "PR02", "PR03"):
                tot = {}
                for o in offres:
                    if prods[o[0]][2] == f and o[1] == pr:
                        tot[o[2]] = tot.get(o[2], 0) + o[3]
                for t in WEEKS:
                    quotas.append([f, pr, t, round(tot.get(t, 0) * (0.8 if pr == "PR01" else 1.2), 1)])
    _w(d, "quotas.csv", ["zone_cueillette_id", "produit_id", "semaine", "quota_kg"], quotas)

    bump = [1.0, 1.0, 1.25, 1.35, 1.1, 1.0]
    dem = []
    for pr in [p[0] for p in PRODUCTS]:
        tot = {t: sum(o[3] for o in offres if o[1] == pr and o[2] == t) for t in WEEKS}
        for z, wz in weights.items():
            for i, t in enumerate(WEEKS):
                dem.append([z, pr, t, round(tot[t] * COVER[pr] * wz * bump[i] * rnd.uniform(0.9, 1.1), 1)])
    _w(d, "demande_base.csv", ["zone_id", "produit_id", "semaine", "kg"], dem)
    _w(d, "commandes_groupees.csv", ["commande_id", "client_id", "produit_id", "quantite_kg", "semaine",
                                     "delai_max_jours", "grade_min"], grouped)

    sh = []
    for h, lst in SITE_OPTS.items():
        if h not in hub_sites:
            continue
        for (o, capex, opex, stock, trait, af, as_, ai, tf) in lst:
            sh.append([h, o, round(capex * 0.35), round(opex * 0.35), stock, trait, af, as_, ai, tf,
                       6 + rnd.random() * 6, 0, rnd.randint(300, 1500), 0, 0, rnd.randint(50, 800), 1])
    _w(d, "sites_hubs.csv", ["hub_id", "option_construction", "capex_dt", "opex_fixe_dt_an", "capacite_stockage_kg",
                             "capacite_traitement_kg_semaine", "accepte_frais", "accepte_seche", "accepte_fini",
                             "cout_fixe_transfert_dt", "pente_p90_pct", "eau", "distance_oued_m",
                             "occupation_sol_exclue", "zone_protegee", "distance_route_m", "batiment_verifie"], sh)

    fl = []
    v = 0
    for h in hub_sites:
        v += 1
        fl.append([f"V{v:02d}", h, "camionnette", 900, 1800, 85, 0.55, 360, 1080, 1])
        v += 1
        fl.append([f"V{v:02d}", h, "4x4", 450, 2100, 70, 0.8, 360, 1080, 1])
        v += 1
        fl.append([f"V{v:02d}", h, "location", 1200, 2000, 220, 1.1, 360, 1080, 1])
    _w(d, "flotte.csv", ["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "poids_vide_kg", "cout_fixe_dt",
                         "cout_km_dt", "heure_debut_min", "heure_fin_min", "disponible"], fl)

    coords = {**{h: (v[1], v[2]) for h, v in hub_sites.items()},
              **{p: v[:2] for p, v in prods.items()},
              **{c: v[:2] for c, v in clients.items()}}
    mat = []
    for a, ca in coords.items():
        for b, cb in coords.items():
            if a == b:
                continue
            km = _km(ca, cb)
            up, down = max(0.0, alt[b] - alt[a]), max(0.0, alt[a] - alt[b])
            piste = (b in prods and prods[b][4]) or (a in prods and prods[a][4])
            speed = 28 if piste else (55 if km > 25 else 40)
            for vt in ("camionnette", "4x4"):
                acc = 0 if (vt == "camionnette" and piste) else 1
                mat.append([a, b, vt, round(km, 3), round(km / (speed if vt == "camionnette" else min(speed, 32)) * 60, 1),
                            round(up, 1), round(down, 1), acc])
    _w(d, "matrices.csv", ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m", "descente_m",
                           "accessible"], mat)
    _w(d, "canaux.csv", ["canal_id", "cout_fixe_dt", "cout_dt_kg_km", "capacite_kg_semaine", "delai_jours",
                         "poids_max_kg", "frais_autorise", "vers_client", "entre_hubs"],
       [("POSTE", 7, 0.002, 250, 3, 30, 0, 1, 0), ("TRANSP", 35, 0.006, 900, 2, "", 1, 1, 0),
        ("LOUAGE", 12, 0.004, 400, 1, "", 1, 0, 1)])

    _w(d, "scenarios_M1.csv", ["scenario_id", "nom", "probabilite", "facteur_demande"],
       [["S0", "base", 0.7, 1.0], ["S1", "secheresse", 0.3, 1.15]])
    _w(d, "scenarios_offre_M1.csv", ["scenario_id", "zone_cueillette_id", "produit_id", "facteur_offre"],
       [["S1", "F01", "PR01", 0.5], ["S1", "F02", "PR01", 0.6], ["S1", "F04", "PR05", 0.7]])
    _w(d, "scenarios_hubs_M1.csv", ["scenario_id", "hub_id", "disponible"], [])
    _w(d, "parametres.csv", ["cle", "valeur", "unite", "utilise_par"], [[k, v, "", "all"] for k, v in PARAMS.items()])

    _w(d, "niveaux_prix.csv", ["type_prix", "niveau_id", "valeur", "reference"], [
        ("frais", "NF1", 0, 0), ("frais", "NF2", 3, 0), ("frais", "NF3", 5, 1), ("frais", "NF4", 8, 0),
        ("commission", "NC1", 0.04, 0), ("commission", "NC2", 0.08, 0), ("commission", "NC3", 0.12, 1),
        ("commission", "NC4", 0.18, 0),
        ("remise", "NR1", 0, 1), ("remise", "NR2", 0.05, 0), ("remise", "NR3", 0.10, 0)])
    cf = {"NF1": 1.25, "NF2": 1.12, "NF3": 1.0, "NF4": 0.82}
    _w(d, "reponse_frais.csv", ["zone_id", "niveau_frais_id", "coef_demande"],
       [(z, n, round(k * (0.9 if z == "Z04" else 1.0), 3) if n != "NF3" else 1.0)
        for z in client_zones for n, k in cf.items()])
    cr = {"NR1": 1.0, "NR2": 1.05, "NR3": 1.11}
    _w(d, "reponse_remise.csv", ["produit_id", "niveau_remise_id", "coef_demande"],
       [(p[0], n, k) for p in PRODUCTS for n, k in cr.items()])
    _w(d, "calendrier.csv", ["semaine", "budget_promo_dt", "remise_max"],
       [(1, 0, 0)] + [(t, 120, 0.10) for t in WEEKS[1:]])


def build_sousse(d: Path) -> None:
    """Sahel + Zaghouan hills, mirroring the rich NW layout shifted south-east.

    Topology deliberately mirrors data_gen.build_rich (hub at each client zone,
    fresh zones F01/F02 by the mountain hubs, Tunis as far Z04 with its own
    hub) so M1 feasibility carries over; only geography/names change.
    """
    build_region(
        d,
        hub_sites={"H01": ("Zaghouan", 36.402, 10.145, 120), "H02": ("Kairouan", 35.678, 10.096, 130),
                   "H03": ("Sousse", 35.825, 10.638, 40), "H04": ("Sousse hinterland", 36.05, 10.55, 300),
                   "H05": ("Tunis sud", 36.70, 10.05, 30)},
        zones_cueillette={"F01": (36.05, 10.55, 300, 0.05, -0.01), "F02": (36.25, 10.60, 60, 0.04, -0.02),
                          "F03": (35.65, 10.10, 130, 0.06), "F04": (35.95, 10.45, 120, 0.05)},
        producer_products={"F01": ["PR01", "PR02", "PR04"], "F02": ["PR01", "PR03", "PR04"],
                           "F03": ["PR02", "PR03", "PR05"], "F04": ["PR02", "PR04", "PR05"]},
        client_zones={"Z01": ("Zaghouan", 36.40, 10.145), "Z02": ("Kairouan", 35.68, 10.10),
                      "Z03": ("Sousse", 35.83, 10.64, 0.005), "Z04": ("Tunis", 36.81, 10.18)},
        weights={"Z01": 0.22, "Z02": 0.18, "Z03": 0.20, "Z04": 0.40},
        grouped=[["GRP001", "C0013", "PR04", 80, 2, 4, 2], ["GRP002", "C0013", "PR02", 120, 3, 4, 2],
                 ["GRP003", "C0005", "PR05", 90, 4, 5, 1], ["GRP004", "C0014", "PR03", 100, 5, 4, 2]],
        seed=11)


def build_sfax(d: Path) -> None:
    """South-east mirror of the rich layout: Gabès/Gafsa/Sfax hubs, Sidi Bouzid hills.

    NOTE: this from-scratch geography proved M1-infeasible (fresh/storage
    interactions); scenario 10 instead transplants the proven rich data set
    (see scenarios/10_sfax.py). Kept as the documented attempt.
    """
    build_region(
        d,
        hub_sites={"H01": ("Gabès", 33.90, 10.10, 15), "H02": ("Gafsa", 34.425, 8.784, 300),
                   "H03": ("Sfax", 34.740, 10.760, 30), "H04": ("Sidi Bouzid", 35.037, 9.486, 316),
                   "H05": ("Tunis sud", 36.70, 10.05, 30)},
        zones_cueillette={"F01": (35.037, 9.486, 316, 0.04), "F02": (35.10, 9.50, 200, 0.04),
                          "F03": (34.45, 8.80, 320, 0.06), "F04": (34.90, 10.20, 80, 0.05, 0.0)},
        producer_products={"F01": ["PR01", "PR02", "PR04"], "F02": ["PR01", "PR03", "PR04"],
                           "F03": ["PR02", "PR03", "PR05"], "F04": ["PR02", "PR04", "PR05"]},
        client_zones={"Z01": ("Gabès", 33.88, 10.10, 0.0), "Z02": ("Gafsa", 34.42, 8.78),
                      "Z03": ("Sfax", 34.74, 10.76, 0.005), "Z04": ("Tunis", 36.81, 10.18)},
        weights={"Z01": 0.22, "Z02": 0.18, "Z03": 0.20, "Z04": 0.40},
        grouped=[["GRP001", "C0013", "PR04", 80, 2, 4, 2], ["GRP002", "C0013", "PR02", 120, 3, 4, 2],
                 ["GRP003", "C0005", "PR05", 90, 4, 5, 1], ["GRP004", "C0014", "PR03", 100, 5, 4, 2]],
        seed=11)
