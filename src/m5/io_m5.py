"""Lecture, validation et écriture des fichiers de M5, structures de données communes.

Références : note M5 §2 (entrées), §4 (sorties) ; Catalogue des fichiers (colonnes exactes) ;
Conventions §5 (format CSV, listes « ; », fichiers cumulatifs).

Ce fichier contient aussi les fonctions communes aux étapes (temps de trajet arrondis,
fenêtre d'une visite, coût d'un lien, évaluation d'une route), pour que l'étape 2,
le balayage et le post-traitement calculent les coûts avec exactement la même formule.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import pandas as pd

MINUTES_PAR_HEURE = 60  # constante de définition

# ---------------------------------------------------------------------------
# Colonnes exactes (Catalogue des fichiers)
# ---------------------------------------------------------------------------
COLONNES_CATALOGUE = {
    "points_M4.csv": ["semaine", "ligne_id", "point_id", "type_arret", "hub_id", "produit_id",
                      "commande_ids", "quantite_kg", "jour_min", "jour_max", "plante_fraiche"],
    "points.csv": ["point_id", "type_point", "sous_type", "nom", "lat", "lon", "zone_id",
                   "zone_cueillette_id", "fenetre_debut_min", "fenetre_fin_min",
                   "temps_service_min", "jours_disponibles"],
    "produits.csv": ["produit_id", "nom", "categorie", "kg_par_unite", "stockable",
                     "duree_vie_semaines", "taux_perte_reception", "cout_stockage_dt_kg_semaine",
                     "valeur_perte_dt_kg", "stock_securite_kg", "delai_max_frais_h",
                     "prix_catalogue_dt_kg", "coef_volume"],
    "flotte.csv": ["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "poids_vide_kg",
                   "cout_fixe_dt", "cout_km_dt", "heure_debut_min", "heure_fin_min", "disponible"],
    "matrices.csv": ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m",
                     "descente_m", "accessible"],
    "parametres.csv": ["cle", "valeur", "unite", "utilise_par"],
    "tournees.csv": ["semaine", "jour", "hub_id", "vehicule_id", "instance", "rang", "point_id",
                     "ligne_ids", "heure_arrivee_min", "charge_apres_kg"],
    "non_servis_M5.csv": ["semaine", "ligne_id", "point_id", "hub_id", "type_arret", "produit_id",
                          "commande_ids", "quantite_kg", "raison"],
    "cout_reel_points.csv": ["semaine", "jour", "point_id", "hub_id", "type_arret", "zone_id",
                             "ligne_ids", "commande_ids", "quantite_kg", "cout_detour_dt"],
    "kpi_M5.csv": ["semaine", "indicateur", "element_id", "valeur", "unite"],
}

# Colonnes réellement utilisées par M5 (note M5 §2.1) : elles sont obligatoires.
COLONNES_REQUISES = {
    "points_M4.csv": COLONNES_CATALOGUE["points_M4.csv"],
    "points.csv": ["point_id", "lat", "lon", "zone_id", "fenetre_debut_min", "fenetre_fin_min",
                   "temps_service_min", "jours_disponibles"],
    "produits.csv": ["produit_id", "delai_max_frais_h"],
    "flotte.csv": COLONNES_CATALOGUE["flotte.csv"],
    "matrices.csv": ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m", "accessible"],
    "parametres.csv": ["cle", "valeur"],
}

# Paramètres lus dans parametres.csv (note M5 §2.1)
PARAMETRES_M5 = ["prix_gasoil_dt_l", "beta_l_kg_m", "seuil_economie_km", "k_min_liens",
                 "penalite_non_servi_M5_dt", "heure_cueillette_min", "time_limit_s", "mip_gap",
                 "activer_charge_pente"]

INSTANCES = ("collecte", "livraison")
TYPE_LOCATION = "location"
TYPE_CAMIONNETTE = "camionnette"
TYPE_4X4 = "4x4"

# Nœuds fictifs de l'étape 2 : départ 0 et retour 0' (M5 3.2, 1.)
DEPART = "__0__"
RETOUR = "__0p__"


# ---------------------------------------------------------------------------
# Outils de lecture
# ---------------------------------------------------------------------------
def lire_csv(chemin: str, nom_fichier: str | None = None) -> pd.DataFrame:
    """Lit un CSV du projet (UTF-8, « , ») en texte, et vérifie les colonnes requises."""
    nom = nom_fichier or os.path.basename(chemin)
    if not os.path.exists(chemin):
        raise FileNotFoundError(f"M5 : fichier d'entrée manquant : {chemin}")
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].str.strip()
    verifier_colonnes(df, nom)
    return df


def verifier_colonnes(df: pd.DataFrame, nom: str) -> None:
    """Colonnes requises absentes -> erreur ; autres colonnes du catalogue absentes -> avertissement."""
    requises = COLONNES_REQUISES.get(nom, COLONNES_CATALOGUE.get(nom, []))
    manquantes = [c for c in requises if c not in df.columns]
    if manquantes:
        raise ValueError(f"M5 : colonnes manquantes dans {nom} : {manquantes}")
    autres = [c for c in COLONNES_CATALOGUE.get(nom, []) if c not in df.columns]
    if autres:
        print(f"[M5] avertissement : {nom} n'a pas les colonnes du catalogue {autres} (non utilisées par M5)")


def liste(cellule) -> list[str]:
    """Liste « ; » dans une cellule (Conventions §5)."""
    if cellule is None:
        return []
    s = str(cellule).strip()
    if not s:
        return []
    return [x.strip() for x in s.split(";") if x.strip()]


def flottant(cellule, defaut=None):
    s = "" if cellule is None else str(cellule).strip()
    if s == "" or s.lower() == "nan":
        return defaut
    return float(s)


def entier(cellule, defaut=None):
    v = flottant(cellule, None)
    if v is None:
        return defaut
    return int(round(v))


def t_entier(minutes: float) -> int:
    """Temps de trajet en minutes arrondi à l'entier supérieur (consigne M5 étape 2)."""
    return int(math.ceil(float(minutes) - 1e-9))


# ---------------------------------------------------------------------------
# Structures
# ---------------------------------------------------------------------------
@dataclass
class Ligne:
    """Une ligne de points_M4.csv (M5 2.2)."""
    ligne_id: str
    point_id: str
    type_arret: str
    hub_id: str
    produit_id: str
    commande_ids: list
    quantite_kg: float
    jour_min: int
    jour_max: int
    plante_fraiche: int

    @property
    def instance(self) -> str:
        # M5 2.2 : collecte -> instance collecte ; livraison et navette -> instance livraison
        return "collecte" if self.type_arret == "collecte" else "livraison"


@dataclass
class Point:
    point_id: str
    zone_id: str
    lat: float
    lon: float
    a: int  # fenetre_debut_min
    b: int  # fenetre_fin_min
    s: int  # temps_service_min
    jours: set


@dataclass
class Vehicule:
    vehicule_id: str
    hub_id: str
    type_vehicule: str
    capacite_kg: float
    poids_vide_kg: float
    cout_fixe_dt: float
    cout_km_dt: float
    heure_debut_min: int
    heure_fin_min: int
    disponible: int

    @property
    def type_matrice(self) -> str:
        # M5 2.2 : la location utilise les lignes « camionnette » de matrices.csv
        return TYPE_CAMIONNETTE if self.type_vehicule == TYPE_LOCATION else self.type_vehicule


class Matrices:
    """Accès à matrices.csv : (from, to, type) -> (km, minutes, montee_m, accessible)."""

    def __init__(self, d: dict):
        self.d = d

    def ligne(self, i, j, typ):
        if i == j:
            return (0.0, 0.0, 0.0, True)
        return self.d.get((i, j, typ))

    def accessible(self, i, j, typ) -> bool:
        r = self.ligne(i, j, typ)
        return r is not None and bool(r[3]) and r[0] is not None and r[1] is not None

    def km(self, i, j, typ):
        r = self.ligne(i, j, typ)
        return None if r is None else r[0]

    def minutes(self, i, j, typ):
        r = self.ligne(i, j, typ)
        return None if r is None else r[1]

    def t(self, i, j, typ) -> int:
        """t_ij en minutes entières (arrondi supérieur)."""
        return t_entier(self.ligne(i, j, typ)[1])

    def montee(self, i, j, typ) -> float:
        r = self.ligne(i, j, typ)
        return 0.0 if r is None or r[2] is None else r[2]


@dataclass
class Donnees:
    semaine: int
    data_dir: str
    params: dict
    points: dict
    produits: dict  # produit_id -> delai_max_frais_h (None si vide)
    vehicules: list  # véhicules disponible = 1
    flotte_complete: list  # toutes les lignes de flotte.csv
    matrices: Matrices
    lignes: list


@dataclass
class Visite:
    """Visite de l'étape 2 : lignes d'un même point, même jour, même instance (M5 3.2, 1.)."""
    point_id: str
    lignes: list
    q: float
    a: int
    b: int
    s: int


@dataclass
class Instance:
    """Instance de l'étape 2 (hub h, jour d, type m)."""
    hub_id: str
    jour: int
    instance: str
    visites: list
    vehicules: list
    s0: int  # temps de service du hub (voir hypotheses_codeur.md, H5)

    def visite(self, pid) -> Visite:
        for v in self.visites:
            if v.point_id == pid:
                return v
        raise KeyError(pid)


# ---------------------------------------------------------------------------
# Lecture des entrées (M5 2.1)
# ---------------------------------------------------------------------------
def lire_parametres(data_dir: str) -> dict:
    df = lire_csv(os.path.join(data_dir, "parametres.csv"), "parametres.csv")
    p = {}
    for _, r in df.iterrows():
        v = flottant(r["valeur"], None)
        p[r["cle"]] = v if v is not None else r["valeur"]
    manquants = [k for k in PARAMETRES_M5 if k not in p or p[k] is None or isinstance(p[k], str)]
    if manquants:
        raise ValueError(f"M5 : paramètres manquants ou non numériques dans parametres.csv : {manquants}")
    return p


def lire_points(data_dir: str) -> dict:
    df = lire_csv(os.path.join(data_dir, "points.csv"), "points.csv")
    pts = {}
    for _, r in df.iterrows():
        jours = set(int(round(float(x))) for x in liste(r["jours_disponibles"]))
        pts[r["point_id"]] = Point(
            point_id=r["point_id"], zone_id=r["zone_id"],
            lat=flottant(r["lat"], 0.0), lon=flottant(r["lon"], 0.0),
            a=entier(r["fenetre_debut_min"], 0), b=entier(r["fenetre_fin_min"], 0),
            s=entier(r["temps_service_min"], 0), jours=jours)
    return pts


def lire_produits(data_dir: str) -> dict:
    df = lire_csv(os.path.join(data_dir, "produits.csv"), "produits.csv")
    return {r["produit_id"]: flottant(r["delai_max_frais_h"], None) for _, r in df.iterrows()}


def lire_flotte(data_dir: str) -> list:
    df = lire_csv(os.path.join(data_dir, "flotte.csv"), "flotte.csv")
    out = []
    for _, r in df.iterrows():
        out.append(Vehicule(
            vehicule_id=r["vehicule_id"], hub_id=r["hub_id"], type_vehicule=r["type_vehicule"],
            capacite_kg=flottant(r["capacite_kg"], 0.0), poids_vide_kg=flottant(r["poids_vide_kg"], 0.0),
            cout_fixe_dt=flottant(r["cout_fixe_dt"], 0.0), cout_km_dt=flottant(r["cout_km_dt"], 0.0),
            heure_debut_min=entier(r["heure_debut_min"], 0), heure_fin_min=entier(r["heure_fin_min"], 0),
            disponible=entier(r["disponible"], 0)))
    return out


def lire_matrices(data_dir: str) -> Matrices:
    df = lire_csv(os.path.join(data_dir, "matrices.csv"), "matrices.csv")
    d = {}
    for r in df.itertuples(index=False):
        rr = r._asdict()
        acc = entier(rr["accessible"], 0) == 1
        d[(rr["from_id"], rr["to_id"], rr["type_vehicule"])] = (
            flottant(rr["km"], None), flottant(rr["minutes"], None), flottant(rr["montee_m"], 0.0), acc)
    return Matrices(d)


def lire_points_M4(data_dir: str, semaine: int) -> list:
    df = lire_csv(os.path.join(data_dir, "points_M4.csv"), "points_M4.csv")
    out = []
    for _, r in df.iterrows():
        if entier(r["semaine"], None) != semaine:
            continue
        out.append(Ligne(
            ligne_id=r["ligne_id"], point_id=r["point_id"], type_arret=r["type_arret"],
            hub_id=r["hub_id"], produit_id=r["produit_id"], commande_ids=liste(r["commande_ids"]),
            quantite_kg=flottant(r["quantite_kg"], 0.0), jour_min=entier(r["jour_min"]),
            jour_max=entier(r["jour_max"]), plante_fraiche=entier(r["plante_fraiche"], 0)))
    return out


def charger_donnees(data_dir: str, semaine: int) -> Donnees:
    flotte = lire_flotte(data_dir)
    return Donnees(
        semaine=semaine, data_dir=data_dir, params=lire_parametres(data_dir),
        points=lire_points(data_dir), produits=lire_produits(data_dir),
        vehicules=[v for v in flotte if v.disponible == 1],  # M5 2.1 : lignes disponible = 1
        flotte_complete=flotte, matrices=lire_matrices(data_dir),
        lignes=lire_points_M4(data_dir, semaine))


# ---------------------------------------------------------------------------
# Fonctions communes du modèle
# ---------------------------------------------------------------------------
def jours_possibles(ligne: Ligne, points: dict) -> list:
    """D_l = [jour_min, jour_max] ∩ jours_disponibles du point (M5 2.2)."""
    pt = points.get(ligne.point_id)
    if pt is None or ligne.jour_min is None or ligne.jour_max is None:
        return []
    return [d for d in range(ligne.jour_min, ligne.jour_max + 1) if d in pt.jours]


def borne_fraicheur(ligne: Ligne, produits: dict, params: dict):
    """heure_cueillette_min + 60 · delai_max_frais_h pour une collecte de plante fraîche, sinon None (M5 3.2, 2.)."""
    if ligne.type_arret != "collecte" or ligne.plante_fraiche != 1:
        return None
    delai = produits.get(ligne.produit_id)
    if delai is None:
        return None
    return params["heure_cueillette_min"] + MINUTES_PAR_HEURE * delai


def fenetre(point: Point, lignes: list, produits: dict, params: dict) -> tuple:
    """Fenêtre [a_i, b_i] d'une visite : celle du point, coupée par la fraîcheur (M5 3.2, 2.).

    b_i est ramené à l'entier inférieur (les heures T_iv sont entières)."""
    a, b = point.a, float(point.b)
    for l in lignes:
        bf = borne_fraicheur(l, produits, params)
        if bf is not None:
            b = min(b, bf)
    return int(a), int(math.floor(b + 1e-9))


def cout_lien(v: Vehicule, i: str, j: str, charge: float, mat: Matrices, params: dict) -> float:
    """Coût d'un lien = κ_v · km (+ p · β · m_ij · (W_v + charge) si activer_charge_pente = 1) (M5 3.4, 3.7)."""
    typ = v.type_matrice
    c = v.cout_km_dt * mat.km(i, j, typ)
    if int(params["activer_charge_pente"]) == 1:
        c += params["prix_gasoil_dt_l"] * params["beta_l_kg_m"] * mat.montee(i, j, typ) * (v.poids_vide_kg + charge)
    return c


def charges_route(instance: str, qs: list) -> list:
    """Charge après chaque nœud [hub, visites..., hub] (collecte : monte ; livraison : descend)."""
    if instance == "collecte":
        c = 0.0
        out = [c]
        for q in qs:
            c += q
            out.append(c)
        out.append(c)
    else:
        c = float(sum(qs))
        out = [c]
        for q in qs:
            c -= q
            out.append(c)
        out.append(c)
    return out


def evaluer_route(inst: Instance, v: Vehicule, seq: list, mat: Matrices, params: dict, t0=None) -> dict:
    """Rejoue une route (au plus tôt) et calcule son coût avec la formule de l'objectif M5 3.4.

    seq : liste des point_id des visites, dans l'ordre. Renvoie heures, charges, coût, km, litres,
    et la liste des problèmes rencontrés (route non admissible si non vide)."""
    typ = v.type_matrice
    hub = inst.hub_id
    visites = [inst.visite(p) for p in seq]
    noeuds = [hub] + list(seq) + [hub]
    charges = charges_route(inst.instance, [vi.q for vi in visites])
    T = [v.heure_debut_min if t0 is None else int(t0)]
    problemes = []
    km = 0.0
    cout = v.cout_fixe_dt if seq else 0.0
    litres = 0.0
    actif = int(params["activer_charge_pente"]) == 1
    for k in range(1, len(noeuds)):
        i, j = noeuds[k - 1], noeuds[k]
        if not mat.accessible(i, j, typ):
            problemes.append(f"lien {i}->{j} inaccessible pour {typ}")
            T.append(10 ** 9)
            continue
        s_i = inst.s0 if k - 1 == 0 else visites[k - 2].s
        arr = T[-1] + s_i + mat.t(i, j, typ)
        if k < len(noeuds) - 1:
            vis = visites[k - 1]
            arr = max(arr, vis.a)
            if arr > vis.b:
                problemes.append(f"arrivée {arr} après b={vis.b} en {j}")
        T.append(arr)
        km += mat.km(i, j, typ)
        cout += cout_lien(v, i, j, charges[k - 1], mat, params)
        if actif:
            litres += params["beta_l_kg_m"] * mat.montee(i, j, typ) * (v.poids_vide_kg + charges[k - 1])
    if seq and T[-1] > v.heure_fin_min:
        problemes.append(f"retour {T[-1]} après heure_fin_min={v.heure_fin_min}")
    if max(charges) > v.capacite_kg + 1e-6:
        problemes.append(f"charge {max(charges)} > capacité {v.capacite_kg}")
    return {"heures": T, "charges": charges, "cout": cout if seq else 0.0, "km": km if seq else 0.0,
            "litres": litres if seq else 0.0, "problemes": problemes, "noeuds": noeuds}


# ---------------------------------------------------------------------------
# Écriture (Conventions §5)
# ---------------------------------------------------------------------------
def fmt(x, nd: int = 6) -> str:
    """Nombre -> texte avec « . », sans zéros inutiles ; None -> cellule vide."""
    if x is None:
        return ""
    if isinstance(x, bool):
        return "1" if x else "0"
    if isinstance(x, int):
        return str(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if math.isnan(v) or math.isinf(v):
        return ""
    v = round(v, nd)
    if v == 0:
        v = 0.0
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-") else "0"


def joindre(elements) -> str:
    return ";".join(str(e) for e in elements)


def ecrire_cumulatif(chemin: str, nom: str, semaine: int, lignes: list) -> None:
    """Fichier hebdomadaire cumulatif (Conventions §5) : supprime les lignes semaine = s,
    ajoute les nouvelles, ne touche pas aux autres semaines ; crée le fichier avec en-têtes s'il manque."""
    colonnes = COLONNES_CATALOGUE[nom]
    nouv = pd.DataFrame([{c: ("" if r.get(c) is None else str(r.get(c))) for c in colonnes} for r in lignes],
                        columns=colonnes, dtype=str)
    if os.path.exists(chemin) and os.path.getsize(chemin) > 0:
        anc = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        anc.columns = [c.strip() for c in anc.columns]
        if "semaine" in anc.columns:
            sem = anc["semaine"].map(lambda s: entier(s, None) if str(s).strip() else None)
            anc = anc[sem != semaine]
        for c in colonnes:
            if c not in anc.columns:
                anc[c] = ""
        anc = anc[colonnes]
        out = pd.concat([anc, nouv], ignore_index=True) if len(nouv) else anc
    else:
        out = nouv
    out.to_csv(chemin, index=False, encoding="utf-8", lineterminator="\n")
