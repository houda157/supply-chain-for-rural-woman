"""Fabrique de petites données de test pour M5 (écrites dans un dossier temporaire).

Graphe routier planaire (coordonnées en km, lat/lon = coordonnées / 100) :
- un anneau principal autour du hub H01 ;
- une vallée en cul-de-sac derrière l'arête-pont P001 - J (P005, P006) ;
- une piste (4x4 seulement) vers P007 ;
- P008 isolé (aucun accès) ; H02 (second hub) relié à P003.
Les matrices sont les plus courts chemins de ce graphe (camionnette sans pistes, 4x4 toutes routes).
"""
import csv
import math
import os

import networkx as nx

NOEUDS = {  # id: (x km, y km, altitude m)
    "H01": (0, 0, 100), "P001": (5, 0, 120), "P002": (5, 5, 150), "C0001": (0, 5, 110),
    "P003": (-5, 0, 90), "C0002": (-5, -5, 80), "C0003": (0, -5, 95), "P004": (5, -5, 130),
    "J": (10, 0, 200), "P005": (15, 2, 400), "P006": (15, -2, 380), "P007": (0, 10, 300),
    "H02": (-10, 0, 85), "P008": (30, 30, 50),
}
ARETES = [  # (u, v, piste)
    ("H01", "P001", 0), ("P001", "P002", 0), ("P002", "C0001", 0), ("C0001", "H01", 0),
    ("H01", "P003", 0), ("P003", "C0002", 0), ("C0002", "C0003", 0), ("C0003", "H01", 0),
    ("C0003", "P004", 0), ("P004", "P001", 0),
    ("P001", "J", 0), ("J", "P005", 0), ("J", "P006", 0), ("P005", "P006", 0),
    ("C0001", "P007", 1), ("P003", "H02", 0),
]
VITESSE = {0: 60.0, 1: 30.0}  # km/h

PARAMS = {"jours_ouvres": 6, "prix_gasoil_dt_l": 2.0, "beta_l_kg_m": 0.0001, "seuil_economie_km": 3,
          "k_min_liens": 2, "penalite_non_servi_M5_dt": 1000, "heure_cueillette_min": 360,
          "time_limit_s": 30, "mip_gap": 0.0, "activer_charge_pente": 0}

FLOTTE = [
    # vehicule_id, hub_id, type, capacite, poids_vide, fixe, km, debut, fin, disponible
    ("V01", "H01", "camionnette", 500, 1500, 50, 0.5, 420, 1080, 1),
    ("V02", "H01", "4x4", 300, 1800, 40, 0.7, 420, 1080, 1),
    ("V03", "H01", "location", 400, 1500, 120, 1.0, 420, 1080, 1),
    ("V04", "H01", "camionnette", 500, 1500, 50, 0.5, 420, 1080, 0),
]

COLS_PM4 = ["semaine", "ligne_id", "point_id", "type_arret", "hub_id", "produit_id", "commande_ids",
            "quantite_kg", "jour_min", "jour_max", "plante_fraiche"]

LIGNES = [
    # ligne_id, point, type, hub, produit, commandes, kg, jmin, jmax, frais
    ("L0001", "P001", "collecte", "H01", "PR02", "CMD00001", 100, 1, 2, 0),
    ("L0002", "P002", "collecte", "H01", "PR02", "CMD00002;CMD00003", 120, 1, 2, 0),
    ("L0003", "P005", "collecte", "H01", "PR02", "CMD00004", 80, 1, 2, 0),
    ("L0004", "P006", "collecte", "H01", "PR02", "CMD00005", 90, 1, 2, 0),
    ("L0005", "P005", "collecte", "H01", "PR01", "CMD00006", 30, 1, 2, 1),
    ("L0006", "P007", "collecte", "H01", "PR02", "CMD00007", 60, 1, 3, 0),
    ("L0007", "P004", "collecte", "H01", "PR01", "CMD00008", 40, 1, 1, 1),
    ("L0008", "C0001", "livraison", "H01", "PR02", "CMD00001", 100, 4, 5, 0),
    ("L0009", "C0002", "livraison", "H01", "PR02", "CMD00002", 70, 4, 5, 0),
    ("L0010", "C0003", "livraison", "H01", "PR02", "CMD00003;DEPOT-P001-PR02", 50, 4, 5, 0),
    ("L0011", "H02", "navette", "H01", "PR02", "CMD00009", 150, 4, 5, 0),
    ("L0012", "P003", "collecte", "H01", "PR02", "CMD00010", 50, 3, 3, 0),   # jour 3 indisponible
    ("L0013", "P008", "collecte", "H01", "PR02", "CMD00011", 20, 1, 2, 0),   # acces
    ("L0014", "P002", "collecte", "H01", "PR01", "CMD00012", 10, 3, 3, 1),   # fraicheur (fenêtre P002 >= 650)
]


def graphe():
    G = nx.Graph()
    for n, (x, y, z) in NOEUDS.items():
        G.add_node(n, x=x / 100, y=y / 100, z=z)
    for u, v, piste in ARETES:
        (x1, y1, _), (x2, y2, _) = NOEUDS[u][:3], NOEUDS[v][:3]
        km = math.hypot(x2 - x1, y2 - y1)
        G.add_edge(u, v, km=km, minutes=km / VITESSE[piste] * 60, piste=piste)
    return G


def ecrire_csv(chemin, colonnes, lignes):
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(colonnes)
        for r in lignes:
            w.writerow(r)


def fabriquer(dossier, params=None, lignes=None, semaine=1, fenetres=None):
    os.makedirs(dossier, exist_ok=True)
    p = dict(PARAMS)
    if params:
        p.update(params)
    G = graphe()
    # reseau.graphml (orienté, deux sens, comme osmnx)
    D = nx.MultiDiGraph()
    for n, attr in G.nodes(data=True):
        D.add_node(n, x=attr["x"], y=attr["y"])
    for u, v, attr in G.edges(data=True):
        for a, b in ((u, v), (v, u)):
            D.add_edge(a, b, length=attr["km"] * 1000, travel_time=attr["minutes"] * 60,
                       piste=attr["piste"], ouvert=1, montee=max(0, NOEUDS[b][2] - NOEUDS[a][2]),
                       descente=max(0, NOEUDS[a][2] - NOEUDS[b][2]), highway="track" if attr["piste"] else "secondary")
    nx.write_graphml(D, os.path.join(dossier, "reseau.graphml"))
    # matrices.csv
    rows = []
    for typ in ("camionnette", "4x4"):
        H = G if typ == "4x4" else G.edge_subgraph([(u, v) for u, v, a in G.edges(data=True) if a["piste"] == 0]).copy()
        for i in NOEUDS:
            for j in NOEUDS:
                if i == j or i == "J" or j == "J":
                    continue
                if i in H and j in H and nx.has_path(H, i, j):
                    ch = nx.shortest_path(H, i, j, weight="km")
                    km = sum(H[a][b]["km"] for a, b in zip(ch, ch[1:]))
                    mn = sum(H[a][b]["minutes"] for a, b in zip(ch, ch[1:]))
                    mo = sum(max(0, NOEUDS[b][2] - NOEUDS[a][2]) for a, b in zip(ch, ch[1:]))
                    de = sum(max(0, NOEUDS[a][2] - NOEUDS[b][2]) for a, b in zip(ch, ch[1:]))
                    rows.append((i, j, typ, round(km, 4), round(mn, 4), mo, de, 1))
                else:
                    rows.append((i, j, typ, "", "", "", "", 0))
    ecrire_csv(os.path.join(dossier, "matrices.csv"),
               ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m", "descente_m", "accessible"], rows)
    # points.csv
    fen = {"P002": (650, 1000), "P003": (420, 1080)}
    if fenetres:
        fen.update(fenetres)
    jours = {"P003": "1;2;4"}
    pts = []
    for n, (x, y, z) in NOEUDS.items():
        if n == "J":
            continue
        tp = "hub" if n.startswith("H") else ("productrice" if n.startswith("P") else "client")
        a, b = fen.get(n, (420, 1080))
        pts.append((n, tp, "particulier" if tp == "client" else "", n, y / 100, x / 100,
                    "Z01" if x >= 0 else "Z02", "F01" if tp == "productrice" else "", a, b,
                    15 if n.startswith("H") else 10, jours.get(n, "1;2;3;4;5;6")))
    ecrire_csv(os.path.join(dossier, "points.csv"),
               ["point_id", "type_point", "sous_type", "nom", "lat", "lon", "zone_id", "zone_cueillette_id",
                "fenetre_debut_min", "fenetre_fin_min", "temps_service_min", "jours_disponibles"], pts)
    ecrire_csv(os.path.join(dossier, "produits.csv"),
               ["produit_id", "nom", "categorie", "kg_par_unite", "stockable", "duree_vie_semaines",
                "taux_perte_reception", "cout_stockage_dt_kg_semaine", "valeur_perte_dt_kg", "stock_securite_kg",
                "delai_max_frais_h", "prix_catalogue_dt_kg", "coef_volume"],
               [("PR01", "menthe fraîche", "frais", 1, 0, 1, 0, 0, 5, 0, 4, 10, 1),
                ("PR02", "romarin séché", "seche", 1, 1, 8, 0.02, 0.1, 5, 20, "", 15, 1)])
    ecrire_csv(os.path.join(dossier, "flotte.csv"),
               ["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "poids_vide_kg", "cout_fixe_dt",
                "cout_km_dt", "heure_debut_min", "heure_fin_min", "disponible"], FLOTTE)
    ecrire_csv(os.path.join(dossier, "parametres.csv"), ["cle", "valeur", "unite", "utilise_par"],
               [(k, v, "", "M5") for k, v in p.items()])
    ls = LIGNES if lignes is None else lignes
    ecrire_csv(os.path.join(dossier, "points_M4.csv"), COLS_PM4, [(semaine,) + tuple(l) for l in ls])
    return dossier
