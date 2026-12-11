"""Noms des fichiers du catalogue et lecture tolérante des CSV d'un run.

C'est le seul endroit de l'interface où les noms de fichiers sont écrits. Les colonnes viennent du
catalogue du vault (`docs/vault/00 - Récapitulatif/Catalogue des fichiers.md`), lu une fois.

La lecture se fait en texte (`dtype=str`), puis chaque colonne entièrement numérique est convertie ;
les identifiants et les listes restent du texte. Une valeur vide d'une colonne numérique devient NaN,
jamais 0. Un fichier absent donne un DataFrame vide : la page affiche alors « indisponible ».
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parents[1]
DOSSIER_RUNS = RACINE / "runs"
CATALOGUE = RACINE / "docs" / "vault" / "00 - Récapitulatif" / "Catalogue des fichiers.md"
DOSSIER_SCENARIOS = RACINE / "scenarios"

# --------------------------------------------------------------------------- noms des fichiers
POINTS = "points.csv"
PRODUITS = "produits.csv"
GRADES = "grades.csv"
OFFRES = "offres.csv"
QUOTAS = "quotas.csv"
SITES_HUBS = "sites_hubs.csv"
FLOTTE = "flotte.csv"
CANAUX = "canaux.csv"
COMMANDES_GROUPEES = "commandes_groupees.csv"
DEMANDE_BASE = "demande_base.csv"
REPONSE_FRAIS = "reponse_frais.csv"
REPONSE_REMISE = "reponse_remise.csv"
NIVEAUX_PRIX = "niveaux_prix.csv"
CALENDRIER = "calendrier.csv"
PARAMETRES = "parametres.csv"
MATRICES = "matrices.csv"
CHEMINS = "chemins.json"
SCENARIOS_M1 = "scenarios_M1.csv"
SCENARIOS_OFFRE_M1 = "scenarios_offre_M1.csv"
SCENARIOS_HUBS_M1 = "scenarios_hubs_M1.csv"
MATRICES_SCENARIOS_M1 = "matrices_scenarios_M1.csv"

HUBS = "hubs.csv"
AFFECTATION_PRODUCTRICES = "affectation_productrices.csv"
AFFECTATION_ZONES = "affectation_zones.csv"
AFFECTATION_SCENARIOS_M1 = "affectation_scenarios_M1.csv"

COMMANDES = "commandes.csv"
AFFECTATIONS_M2 = "affectations_M2.csv"
NON_SERVIS_M2 = "non_servis_M2.csv"
TRANSFERTS_M3 = "transferts_M3.csv"
STOCK_HUBS = "stock_hubs.csv"
POINTS_M4 = "points_M4.csv"
CANAUX_EXTERNES = "canaux_externes.csv"
NON_SERVIS_M4 = "non_servis_M4.csv"
PRIX_OMBRE = "prix_ombre.csv"
TOURNEES = "tournees.csv"
NON_SERVIS_M5 = "non_servis_M5.csv"
COUT_REEL_POINTS = "cout_reel_points.csv"
COUTS_NAVETTE = "couts_navette.csv"
PRIX_SEMAINE = "prix_semaine.csv"

SCENARIO_JSON = "scenario.json"  # écrit par l'interface (page Scénarios), pas un fichier du catalogue


def kpi(module: str) -> str:
    """Nom du fichier d'indicateurs d'un module : kpi("M4") -> "kpi_M4.csv"."""
    return f"kpi_{module}.csv"


MODULES = ("M1", "M2", "M3", "M4", "M5", "M6")

# Données fixes (sections 1 et 2 du catalogue) : les seules que la page Import accepte.
FIXES = [POINTS, PRODUITS, GRADES, OFFRES, QUOTAS, SITES_HUBS, FLOTTE, CANAUX, COMMANDES_GROUPEES,
         DEMANDE_BASE, REPONSE_FRAIS, REPONSE_REMISE, NIVEAUX_PRIX, CALENDRIER, PARAMETRES, MATRICES,
         SCENARIOS_M1, SCENARIOS_OFFRE_M1, SCENARIOS_HUBS_M1, MATRICES_SCENARIOS_M1]

# Colonnes texte même si leurs valeurs ressemblent à des nombres.
_TEXTE = {"ligne_ids", "commande_ids", "jours_disponibles", "niveau_id", "niveau_frais_id",
          "niveau_remise_id", "type_point", "sous_type", "nom", "option_construction", "instance",
          "type_arret", "raison", "contrainte", "type_prix", "unite", "indicateur", "cle",
          "utilise_par", "type_element", "source_type", "type_commande", "type_vehicule", "categorie"}
_ENTIERS = {"semaine", "jour", "rang", "classe_age", "jour_commande", "jour_min", "jour_max"}


# --------------------------------------------------------------------------- catalogue
@st.cache_data(show_spinner=False)
def colonnes_catalogue() -> dict[str, list[str]]:
    """{fichier: colonnes} lus dans le catalogue (premier tableau de chaque section ###)."""
    if not CATALOGUE.exists():
        return {}
    cols: dict[str, list[str]] = {}
    cur = None
    lignes = CATALOGUE.read_text(encoding="utf-8").splitlines()
    for ligne in lignes:
        m = re.match(r"^### (\S+\.csv)\s*$", ligne)
        if m:
            cur = m.group(1)
            continue
        if cur and ligne.startswith("| `"):
            cols.setdefault(cur, []).extend(re.findall(r"`([a-z_0-9]+)`", ligne.split("|")[1]))
        elif cur and ligne.startswith("#"):
            cur = None
    # matrices_scenarios_M1.csv : « mêmes colonnes que matrices.csv plus scenario_id »
    if MATRICES in cols and MATRICES_SCENARIOS_M1 not in cols:
        cols[MATRICES_SCENARIOS_M1] = cols[MATRICES] + ["scenario_id"]
    return cols


# --------------------------------------------------------------------------- lecture
def _typer(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if c in _TEXTE or c.endswith("_id"):
            continue
        vals = df[c]
        non_vides = vals[vals.str.strip() != ""]
        if non_vides.empty:
            continue
        n = pd.to_numeric(vals.where(vals.str.strip() != ""), errors="coerce")
        if n[non_vides.index].notna().all():
            if c in _ENTIERS and (n.dropna() % 1 == 0).all():
                df[c] = n.astype("Int64")
            else:
                df[c] = n
    return df


@st.cache_data(show_spinner=False, max_entries=512)
def _lire_cache(chemin: str, mtime: float) -> pd.DataFrame:  # mtime : clé du cache
    try:
        df = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8")
    except (pd.errors.EmptyDataError, UnicodeDecodeError, pd.errors.ParserError):
        return pd.DataFrame()
    return _typer(df)


def chemin(run: Path | str | None, nom: str) -> Path | None:
    return None if run is None else Path(run) / nom


def existe(run: Path | str | None, nom: str) -> bool:
    p = chemin(run, nom)
    return p is not None and p.exists()


def lire(run: Path | str | None, nom: str, semaine: int | None = None) -> pd.DataFrame:
    """CSV du run (DataFrame vide si absent), filtré sur `semaine` si demandé et si la colonne existe."""
    p = chemin(run, nom)
    if p is None or not p.exists():
        return pd.DataFrame()
    df = _lire_cache(str(p), p.stat().st_mtime)
    if semaine is not None and "semaine" in df.columns and len(df):
        df = df[df["semaine"] == int(semaine)]
    return df.copy()


def signature(run: Path | str | None) -> tuple:
    """Dates de modification des fichiers du run : clé de cache pour la carte."""
    if run is None or not Path(run).exists():
        return ()
    return tuple(sorted((p.name, p.stat().st_mtime) for p in Path(run).iterdir() if p.is_file()))


def parametre(run: Path | str | None, cle: str) -> float | None:
    par = lire(run, PARAMETRES)
    if par.empty or "cle" not in par.columns:
        return None
    v = pd.to_numeric(par.loc[par["cle"] == cle, "valeur"], errors="coerce").dropna()
    return float(v.iloc[0]) if len(v) else None


def fichiers_csv(run: Path | str | None) -> list[str]:
    if run is None or not Path(run).exists():
        return []
    return sorted(p.name for p in Path(run).glob("*.csv"))
