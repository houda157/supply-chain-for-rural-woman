"""Integration run M1 -> M6 on one consistent demo data set (R2/R3 stand-ins).

R2 and R3 are not implemented in the repo yet, so this script plays their minimal role:
it writes the fixed files and the weekly files R2 owes (costs, orders, initial stock and
prices), then chains M2 -> M3 -> M4 -> M5 -> M6 each week (no M4<->M5 loop, no stock
correction 4c). After every module it checks that each CSV it wrote has exactly the columns
of the vault catalogue, and before every module that its input files exist with catalogue
columns.

    python scripts/run_demo_cycle.py --data-dir /tmp/demo --weeks 3
"""
from __future__ import annotations

import argparse
import random
import re
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "module6_tarification")]

CATALOGUE = ROOT / "docs/vault/00 - Récapitulatif/Catalogue des fichiers.md"

# R2 / simulation parameters absent from the M1 test data
EXTRA_PARAMS = {
    "jours_ouvres": 6, "delai_hub_jours": 1, "cout_km_reference_dt": 0.6, "charge_moyenne_kg": 400,
    "seuil_navette_1j_min": 90, "kg_moyen_commande": 5, "delai_commande_min_jours": 2,
    "delai_commande_max_jours": 5, "graine_aleatoire": 7,
    "alpha_max": 0.5, "lambda_equite_dt": 0.5, "s_max": 0.6, "rho_marge_offre": 1.5,
    "n_max_hubs_demande": 2, "bonus_peremption_dt_kg": 1.0,
    "horizon_M3_semaines": 4, "penalite_rupture_dt_kg": 6, "penalite_stock_securite_dt_kg": 1,
    "n_max_transferts_semaine": 3,
    "seuil_economie_km": 3, "k_min_liens": 2, "penalite_non_servi_M5_dt": 1000,
    "heure_cueillette_min": 360, "activer_charge_pente": 0,
    "frais_max_dt": 8, "ecart_frais_max_dt": 3, "taux_commission_max": 0.2,
    "frais_fixes_plateforme_dt_semaine": 10, "iterations_max_boucle": 3, "tolerance_boucle": 0.01,
}


def catalogue_columns() -> dict[str, list[str]]:
    """{file name: columns} parsed from the vault catalogue (first table of each ### section)."""
    cols, cur = {}, None
    for line in CATALOGUE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^### (\S+\.csv)\s*$", line)
        if m:
            cur = m.group(1)
            continue
        if cur and line.startswith("| `"):
            cols.setdefault(cur, []).extend(re.findall(r"`([a-z_0-9]+)`", line.split("|")[1]))
        elif cur and line.startswith("#"):
            cur = None
    return cols


def w(d: Path, name: str, cols: list[str], rows: list) -> None:
    pd.DataFrame(rows, columns=cols).to_csv(d / name, index=False)


def read(d: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(d / name, dtype=str, keep_default_na=False)


def check_files(d: Path, names: list[str], cat: dict, what: str, problems: list) -> None:
    for n in names:
        if not (d / n).exists():
            problems.append(f"{what}: missing {n}")
            continue
        if n in cat:
            got = list(read(d, n).columns)
            if got != cat[n]:
                problems.append(f"{what}: {n} columns {got} != catalogue {cat[n]}")


# --------------------------------------------------------------------------- fixed data
def build_fixed(d: Path) -> None:
    import test_m1_vault as t1  # hand-written vault data set of the M1 adapter tests
    t1._make_data(d)
    par = read(d, "parametres.csv")
    have = set(par["cle"])
    extra = [[k, v, "", "R2"] for k, v in EXTRA_PARAMS.items() if k not in have]
    pd.concat([par, pd.DataFrame(extra, columns=par.columns)]).to_csv(d / "parametres.csv", index=False)

    prods = [("P001", "PR01"), ("P002", "PR01"), ("P003", "PR01"),
             ("P004", "PR02"), ("P005", "PR02"), ("P006", "PR02")]
    w(d, "grades.csv", ["productrice_id", "produit_id", "grade"],
      [(p, pr, 2 if i % 2 else 3) for i, (p, pr) in enumerate(prods)])
    w(d, "canaux.csv", ["canal_id", "cout_fixe_dt", "cout_dt_kg_km", "capacite_kg_semaine", "delai_jours",
                        "poids_max_kg", "frais_autorise", "vers_client", "entre_hubs"],
      [("POSTE", 6, 0.004, 300, 3, 30, 0, 1, 0), ("TRANSP", 30, 0.01, 800, 2, "", 1, 1, 0),
       ("LOUAGE", 15, 0.006, 500, 1, "", 1, 0, 1)])
    w(d, "niveaux_prix.csv", ["type_prix", "niveau_id", "valeur", "reference"], [
        ("frais", "NF1", 0, 0), ("frais", "NF2", 3, 0), ("frais", "NF3", 5, 1), ("frais", "NF4", 8, 0),
        ("commission", "NC1", 0.02, 0), ("commission", "NC2", 0.04, 0), ("commission", "NC3", 0.08, 1),
        ("commission", "NC4", 0.2, 0),
        ("remise", "NR1", 0, 1), ("remise", "NR2", 0.05, 0), ("remise", "NR3", 0.1, 0)])
    cf = {"NF1": 1.3, "NF2": 1.15, "NF3": 1.0, "NF4": 0.8}
    w(d, "reponse_frais.csv", ["zone_id", "niveau_frais_id", "coef_demande"],
      [(z, n, k) for z in ("Z01", "Z02") for n, k in cf.items()])
    cr = {"NR1": 1.0, "NR2": 1.04, "NR3": 1.08}
    w(d, "reponse_remise.csv", ["produit_id", "niveau_remise_id", "coef_demande"],
      [(p, n, k) for p in ("PR01", "PR02") for n, k in cr.items()])
    w(d, "calendrier.csv", ["semaine", "budget_promo_dt", "remise_max"],
      [(1, 0, 0)] + [(t, 30, 0.1) for t in (2, 3, 4)])
    # M1 test data only declares quotas for F01 (PR01); F02/PR02 is 'fini' (no quota)


# --------------------------------------------------------------------------- R2 weekly
def r2_init_week1(d: Path) -> None:
    hubs = list(read(d, "hubs.csv")["hub_id"])
    w(d, "stock_hubs.csv", ["semaine", "hub_id", "produit_id", "classe_age", "kg"],
      [(1, hubs[0], "PR02", 1, 20)])
    nv = read(d, "niveaux_prix.csv")
    ref = nv[nv.reference == "1"].set_index("type_prix")
    rows = [(1, "frais", z, ref.loc["frais", "niveau_id"], ref.loc["frais", "valeur"]) for z in ("Z01", "Z02")]
    rows += [(1, tp, p, ref.loc[tp, "niveau_id"], ref.loc[tp, "valeur"])
             for tp in ("commission", "remise") for p in ("PR01", "PR02")]
    w(d, "prix_semaine.csv", ["semaine", "type_prix", "element_id", "niveau_id", "valeur"], rows)
    db = read(d, "demande_base.csv")
    db[db.semaine == "1"][["semaine", "zone_id", "produit_id", "kg"]].to_csv(d / "demande_attendue.csv", index=False)


def _upsert(d: Path, name: str, df: pd.DataFrame, t: int) -> None:
    if (d / name).exists():
        old = read(d, name)
        old = old[old.semaine.astype(int) != t]
        df = pd.concat([old, df.astype(str)], ignore_index=True)
    df.to_csv(d / name, index=False)


def r2_week(d: Path, t: int) -> None:
    P = {r.cle: float(r.valeur) for r in read(d, "parametres.csv").itertuples()}
    pts = read(d, "points.csv").set_index("point_id")
    mat = read(d, "matrices.csv")
    mat = mat[mat.type_vehicule == "camionnette"].set_index(["from_id", "to_id"])
    kmc = P["cout_km_reference_dt"] / P["charge_moyenne_kg"]
    hubs = list(read(d, "hubs.csv")["hub_id"])
    hp = read(d, "affectation_productrices.csv")
    hz = read(d, "affectation_zones.csv")
    _upsert(d, "couts_collecte.csv", pd.DataFrame(
        [(t, r.productrice_id, r.hub_id, round(2 * float(mat.loc[(r.hub_id, r.productrice_id), "km"]) * kmc, 4))
         for r in hp.itertuples()], columns=["semaine", "productrice_id", "hub_id", "cout_dt_kg"]), t)
    rows = []
    for r in hz.itertuples():
        cl = [c for c in pts.index if pts.loc[c, "type_point"] == "client" and pts.loc[c, "zone_id"] == r.zone_id]
        km = sum(float(mat.loc[(r.hub_id, c), "km"]) for c in cl) / len(cl)
        rows.append((t, r.hub_id, r.zone_id, round(2 * km * kmc, 4)))
    _upsert(d, "couts_livraison.csv", pd.DataFrame(rows, columns=["semaine", "hub_id", "zone_id", "cout_dt_kg"]), t)
    rows = [(t, a, b, round(float(mat.loc[(a, b), "km"]) * kmc, 4),
             1 if float(mat.loc[(a, b), "minutes"]) <= P["seuil_navette_1j_min"] else 2)
            for a in hubs for b in hubs if a != b]
    _upsert(d, "couts_navette.csv", pd.DataFrame(
        rows, columns=["semaine", "hub_origine_id", "hub_destination_id", "cout_dt_kg", "delai_jours"]), t)

    # orders: individual from demande_attendue(t) + grouped contracts of the week
    rnd = random.Random(int(P["graine_aleatoire"]) + t)
    J, kg_o = int(P["jours_ouvres"]), P["kg_moyen_commande"]
    clients = {z: [c for c in pts.index if pts.loc[c, "type_point"] == "client" and pts.loc[c, "zone_id"] == z]
               for z in ("Z01", "Z02")}
    att = read(d, "demande_attendue.csv")
    att = att[att.semaine == str(t)]
    orders, n = [], 0
    for r in att.itertuples():
        left = float(r.kg)
        while left > 1e-9:
            q = min(kg_o, left)
            left -= q
            n += 1
            dl = rnd.randint(int(P["delai_commande_min_jours"]), min(int(P["delai_commande_max_jours"]), J - 1))
            orders.append((f"CMD{n:05d}", "individuelle", rnd.choice(clients[r.zone_id]), r.zone_id,
                           r.produit_id, q, t, rnd.randint(1, J - dl), dl, 1))
    gr = read(d, "commandes_groupees.csv")
    for r in gr[gr.semaine == str(t)].itertuples():
        orders.append((r.commande_id, "groupee", r.client_id, pts.loc[r.client_id, "zone_id"], r.produit_id,
                       float(r.quantite_kg), t, 1, int(r.delai_max_jours), int(r.grade_min)))
    _upsert(d, "commandes.csv", pd.DataFrame(orders, columns=[
        "commande_id", "type_commande", "client_id", "zone_id", "produit_id", "quantite_kg", "semaine",
        "jour_commande", "delai_max_jours", "grade_min"]), t)



# --------------------------------------------------------------------------- semantic checks
def coherence(d: Path, t: int, problems: list) -> None:
    """Cross-module checks of week t: what one module writes must add up with what the next reads."""
    def wk(name):
        df = read(d, name)
        return df[df.semaine.astype(int) == t] if "semaine" in df else df

    def near(a, b):
        return abs(a - b) < 1e-4

    cmd, aff, ns2 = wk("commandes.csv"), wk("affectations_M2.csv"), wk("non_servis_M2.csv")
    for r in cmd.itertuples():  # M2: every ordered kg is allocated or declared unserved
        got = aff[aff.commande_id == r.commande_id].quantite_kg.astype(float).sum() \
            + ns2[ns2.commande_id == r.commande_id].kg_non_servis.astype(float).sum()
        if not near(got, float(r.quantite_kg)):
            problems.append(f"week {t} M2 conservation {r.commande_id}: {got} != {r.quantite_kg}")
    tr3, off = wk("transferts_M3.csv"), wk("offre_restante.csv")
    for r in tr3.itertuples():  # M3 only deposits what M2 left
        left = off[(off.productrice_id == r.productrice_id) & (off.produit_id == r.produit_id)]
        if left.empty or float(r.quantite_kg) > float(left.kg_restant.iloc[0]) + 1e-6:
            problems.append(f"week {t} M3 deposit {r.productrice_id}/{r.produit_id} exceeds offre_restante")
    tro, ce, ns4 = wk("troncons_M4.csv"), wk("canaux_externes.csv"), wk("non_servis_M4.csv")
    flows = {}
    for r in aff.itertuples():
        flows[r.commande_id] = flows.get(r.commande_id, 0) + float(r.quantite_kg)
    for r in tr3.itertuples():
        flows[f"DEPOT-{r.productrice_id}-{r.produit_id}"] = float(r.quantite_kg)
    for cid, q in flows.items():  # M4: kg leaving the system (delivered / channel / deposit) + unserved
        dep = cid.startswith("DEPOT-")
        out = tro[(tro.commande_id == cid) & (tro.type_arret == ("collecte" if dep else "livraison"))].quantite_kg.astype(float).sum()
        out += 0 if dep else ce[(ce.commande_id == cid) & (ce.canal_id != "LOUAGE")].quantite_kg.astype(float).sum()
        lost = ns4[ns4.commande_id == cid].kg_non_servis.astype(float).sum()
        if not near(out + lost, q):
            problems.append(f"week {t} M4 conservation {cid}: {out}+{lost} != {q}")
    pts, tou, ns5 = wk("points_M4.csv"), wk("tournees.csv"), wk("non_servis_M5.csv")
    visited = {l for x in tou.ligne_ids for l in x.split(";") if l}
    for lid in pts.ligne_id:  # M5: each line is toured xor reported unserved
        a, b = lid in visited, lid in set(ns5.ligne_id)
        if a == b:
            problems.append(f"week {t} M5 line {lid}: toured={a} unserved={b}")
    for r in ns5.itertuples():  # M4 promised a window with an available day: M5 must not say jour_indisponible
        if r.raison == "jour_indisponible":
            problems.append(f"week {t} M4->M5 line {r.ligne_id} unserved as jour_indisponible (window has no available day)")
    nxt = read(d, "prix_semaine.csv")
    nxt = nxt[nxt.semaine.astype(int) == t + 1]
    lv = set(read(d, "niveaux_prix.csv").niveau_id)
    if nxt.empty and (read(d, "calendrier.csv").semaine.astype(int) == t + 1).any():
        problems.append(f"week {t} M6 wrote no prix_semaine for week {t + 1}")
    if not set(nxt.niveau_id) <= lv:
        problems.append(f"week {t} M6 unknown price level")

# --------------------------------------------------------------------------- chain
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--weeks", type=int, default=3)
    ap.add_argument("--set", nargs="*", default=[], metavar="CLE=VAL", help="override parametres.csv values")
    a = ap.parse_args()
    d = Path(a.data_dir)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    cat, problems = catalogue_columns(), []

    from projetro.m1.vault_io import run_M1
    from m2_affectation import run_M2
    from m3_stock_tampon import run_M3
    from m4_flux_canaux import run_M4
    from m5.run_M5 import run_M5
    from src.m6_tarification import run_M6

    build_fixed(d)
    over = dict(kv.split("=") for kv in a.set)
    if over:
        par = read(d, "parametres.csv")
        par.loc[par.cle.isin(over), "valeur"] = par.cle.map(over)
        par.to_csv(d / "parametres.csv", index=False)
    # the demo data set carries M1's scenario files; they are M1-only inputs
    rep = run_M1(str(d))
    print("M1", rep["status_name"], [(h["hub_id"], h["build_option"]) for h in rep["solution"]["hubs_open"]])
    check_files(d, ["hubs.csv", "affectation_productrices.csv", "affectation_zones.csv"], cat, "M1 out", problems)
    r2_init_week1(d)

    steps = {
        "M2": (lambda t: run_M2(t, d), ["commandes.csv", "offres.csv", "grades.csv", "quotas.csv", "stock_hubs.csv",
                                        "couts_collecte.csv", "couts_livraison.csv", "couts_navette.csv", "hubs.csv"],
               ["affectations_M2.csv", "offre_restante.csv", "quota_restant.csv", "non_servis_M2.csv", "kpi_M2.csv"]),
        "M3": (lambda t: run_M3(t, d), ["offre_restante.csv", "quota_restant.csv", "affectations_M2.csv",
                                        "stock_hubs.csv", "demande_attendue.csv", "couts_collecte.csv"],
               ["transferts_M3.csv", "stock_hubs.csv", "stock_peremption.csv", "kpi_M3.csv"]),
        "M4": (lambda t: run_M4(t, d), ["affectations_M2.csv", "transferts_M3.csv", "commandes.csv", "canaux.csv",
                                        "flotte.csv", "matrices.csv", "couts_navette.csv"],
               ["points_M4.csv", "troncons_M4.csv", "canaux_externes.csv", "non_servis_M4.csv", "prix_ombre.csv",
                "kpi_M4.csv"]),
        "M5": (lambda t: run_M5(t, str(d), sans_filtre=True), ["points_M4.csv", "points.csv", "flotte.csv",
                                                              "matrices.csv"],
               ["tournees.csv", "non_servis_M5.csv", "cout_reel_points.csv", "kpi_M5.csv"]),
        "M6": (lambda t: run_M6(t, d), ["commandes.csv", "canaux_externes.csv", "cout_reel_points.csv",
                                        "stock_hubs.csv", "stock_peremption.csv", "niveaux_prix.csv",
                                        "reponse_frais.csv", "reponse_remise.csv", "calendrier.csv"],
               ["prix_semaine.csv", "demande_attendue.csv", "kpi_M6.csv"]),
    }
    for t in range(1, a.weeks + 1):
        r2_week(d, t)
        for name, (fn, ins, outs) in steps.items():
            check_files(d, ins, cat, f"week {t} {name} in", problems)
            try:
                fn(t)
            except Exception as e:  # report and stop: later modules depend on this one
                problems.append(f"week {t} {name} CRASH: {type(e).__name__}: {e}")
                print("\n".join(problems))
                return 1
            check_files(d, outs, cat, f"week {t} {name} out", problems)
            print(f"week {t} {name} ok")
        coherence(d, t, problems)
    print("\nPROBLEMS:" if problems else "\nno contract problem")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
