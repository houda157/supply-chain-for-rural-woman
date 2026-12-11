"""Terminal viewer for the M1 -> M6 cycle: for each module, what goes in, what the optimiser
decided, what comes out. Shared by the scenario scripts (`python scenarios/01_baseline.py`).

Needs `rich` (pip install rich) and gurobipy. Data is the demo set of scripts/run_demo_cycle.py
(R2/R3 stand-ins); each scenario changes it through `over` (parameter overrides) and `mutate`.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
from rich import box
from rich.columns import Columns
from rich.console import Console, Group
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_demo_cycle as cyc  # noqa: E402

con = Console()
COLORS = {"M1": "magenta", "M2": "cyan", "M3": "blue", "M4": "green", "M5": "yellow", "M6": "red"}
TITLES = {"M1": "Hub location", "M2": "Order allocation", "M3": "Buffer stock",
          "M4": "Flows & channels", "M5": "Routing", "M6": "Pricing"}
INPUTS = {  # shown on the left of each module panel
    "M1": ["sites_hubs.csv", "offres.csv", "demande_base.csv", "points.csv", "flotte.csv"],
    "M2": ["commandes.csv", "offres.csv", "stock_hubs.csv", "couts_collecte.csv", "couts_livraison.csv"],
    "M3": ["offre_restante.csv", "quota_restant.csv", "stock_hubs.csv", "demande_attendue.csv"],
    "M4": ["affectations_M2.csv", "transferts_M3.csv", "flotte.csv", "canaux.csv", "hubs.csv"],
    "M5": ["points_M4.csv", "flotte.csv", "matrices.csv"],
    "M6": ["cout_reel_points.csv", "canaux_externes.csv", "stock_peremption.csv", "reponse_frais.csv",
           "niveaux_prix.csv"],
}
OUTPUTS = {
    "M1": ["hubs.csv", "affectation_productrices.csv", "affectation_zones.csv"],
    "M2": ["affectations_M2.csv", "offre_restante.csv", "non_servis_M2.csv"],
    "M3": ["transferts_M3.csv", "stock_hubs.csv", "stock_peremption.csv"],
    "M4": ["points_M4.csv", "troncons_M4.csv", "canaux_externes.csv", "non_servis_M4.csv", "prix_ombre.csv"],
    "M5": ["tournees.csv", "cout_reel_points.csv", "non_servis_M5.csv"],
    "M6": ["prix_semaine.csv", "demande_attendue.csv"],
}


# ----------------------------------------------------------------------------- helpers
def rd(d: Path, name: str, t: int | None = None, week_col: str = "semaine") -> pd.DataFrame:
    p = d / name
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    if t is not None and week_col in df.columns:
        df = df[df[week_col].astype(float).astype(int) == t]
    for c in df.columns:
        n = pd.to_numeric(df[c], errors="coerce")
        if len(df) and n.notna().all() and not c.endswith("_id") and c not in ("ligne_ids", "commande_ids"):
            df[c] = n
    return df


def kg(df: pd.DataFrame, col: str = "quantite_kg") -> float:
    return float(df[col].sum()) if len(df) and col in df else 0.0


def bar(frac: float, width: int = 18, color: str = "green") -> Text:
    frac = max(0.0, min(1.0, frac))
    n = int(round(frac * width))
    col = "red" if frac > 0.95 else "yellow" if frac > 0.75 else color
    return Text("█" * n, style=col) + Text("░" * (width - n), style="grey30") + Text(f" {frac:4.0%}")


def table(title: str | None, cols: list[str], rows: list, left: tuple = (0,), **kw) -> Table:
    t = Table(title=title, box=box.SIMPLE_HEAD, header_style="bold", title_justify="left",
              pad_edge=False, **kw)
    for i, c in enumerate(cols):
        t.add_column(c, justify="left" if i in left else "right")
    for r in rows:
        t.add_row(*[x if isinstance(x, (Text, Table)) else (f"{x:,.1f}" if isinstance(x, float) else str(x)) for x in r])
    return t


def files_table(d: Path, names: list[str], t: int, arrow: str, color: str) -> Table:
    rows = []
    for n in names:
        df = rd(d, n, t or None)  # t = 0: once-only module (M1), whole files
        k = ""
        for c in ("quantite_kg", "kg", "kg_restant", "kg_declares", "kg_non_servis"):
            if len(df) and c in df and pd.api.types.is_numeric_dtype(df[c]):
                k = f"{df[c].sum():,.0f} kg"
                break
        rows.append((f"[{color}]{arrow}[/] {n}", len(df), k))
    return table(None, ["file", "rows", "total"], rows)


# ----------------------------------------------------------------------------- per-module detail
def detail_M1(d: Path, t: int):
    hubs, ap, az = rd(d, "hubs.csv"), rd(d, "affectation_productrices.csv"), rd(d, "affectation_zones.csv")
    rows = [(r.hub_id, r.option_construction, f"{r.capacite_traitement_kg_semaine:,.0f}",
             f"{r.capacite_stockage_kg:,.0f}", int((ap.hub_id == r.hub_id).sum()),
             ", ".join(az[az.hub_id == r.hub_id].zone_id) or "-") for r in hubs.itertuples()]
    k = rd(d, "kpi_M1.csv").set_index("indicateur").valeur
    g = Text(f"objective {float(k.get('objectif', 0)):,.0f} DT · hubs {int(float(k.get('nb_hubs', 0)))} · "
             f"gap {float(k.get('mip_gap', 0)):.2%}", style="dim")
    return [table("Hubs opened (the MILP choice)", ["hub", "option", "process kg/wk", "storage kg",
                                                     "producers", "zones"], rows, left=(0, 1, 5)), g]


def detail_M2(d: Path, t: int):
    a, ns = rd(d, "affectations_M2.csv", t), rd(d, "non_servis_M2.csv", t)
    cmd = rd(d, "commandes.csv", t)
    rows = []
    for (st, hub), g in a.groupby(["source_type", "hub_source_id"]):
        rows.append((f"{st} → {hub}", kg(g), len(g)))
    out = [table("Where each ordered kg comes from", ["source → hub", "kg", "lines"], rows)]
    ordered = kg(cmd)
    out.append(Text.assemble(("served  ", "dim"), bar(kg(a) / ordered if ordered else 0, 24, "cyan"),
                             (f"   {kg(a):,.0f} of {ordered:,.0f} kg ordered", "dim")))
    if len(ns):
        out.append(Text(f"unserved by M2: {ns.kg_non_servis.sum():,.0f} kg "
                        f"({', '.join(sorted(set(ns.raison)))})", style="red"))
    k = rd(d, "kpi_M2.csv", t)
    if len(k):
        out.append(Text(" · ".join(f"{r.indicateur}={r.valeur:,.2f}" for r in k.itertuples()
                                   if r.element_id == "" or pd.isna(r.element_id))[:160], style="dim"))
    return out


def detail_M3(d: Path, t: int):
    tr, st = rd(d, "transferts_M3.csv", t), rd(d, "stock_hubs.csv", t + 1)
    rows = [(f"{r.productrice_id} → {r.hub_id}", r.produit_id, float(r.quantite_kg)) for r in tr.itertuples()]
    out = [table("Deposits decided this week", ["producer → hub", "product", "kg"], rows, left=(0, 1))
           if rows else Text("no deposit this week", style="dim")]
    out.append(Text(f"stock available next week: {kg(st, 'kg'):,.0f} kg", style="dim"))
    return out


def detail_M4(d: Path, t: int):
    tro, ce = rd(d, "troncons_M4.csv", t), rd(d, "canaux_externes.csv", t)
    pts, ns, po = rd(d, "points_M4.csv", t), rd(d, "non_servis_M4.csv", t), rd(d, "prix_ombre.csv", t)
    k = rd(d, "kpi_M4.csv", t)
    out = []
    mode = k[k.indicateur == "kg_par_mode"]
    tot = max(float(mode.valeur.sum()), 1e-9)
    rows = [(r.element_id, float(r.valeur), bar(float(r.valeur) / tot, 20, "green")) for r in mode.itertuples()]
    out.append(table("kg carried per mode (per leg)", ["mode", "kg", "share"], rows))
    use = k[k.indicateur.str.startswith("utilisation")]
    rows = [(f"{r.indicateur.replace('utilisation_', '')} {r.element_id}", bar(float(r.valeur), 20)) for r in use.itertuples()]
    out.append(table("Capacity use (what the LP is up against)", ["constraint", "use"], rows))
    if len(po) and (po.valeur_dt_kg > 1e-6).any():
        rows = [(f"{r.contrainte} {r.element_id}", f"{r.valeur_dt_kg:.3f} DT/kg")
                for r in po[po.valeur_dt_kg > 1e-6].itertuples()]
        out.append(table("Shadow prices: value of +1 kg capacity", ["binding constraint", "gain"], rows))
    else:
        out.append(Text("no capacity binds: every shadow price is 0", style="dim"))
    if len(ns):
        out.append(table("Unserved", ["flow", "kg", "reason"],
                         [(r.commande_id, float(r.kg_non_servis), r.raison) for r in ns.itertuples()][:6],
                         left=(0, 2)))
    c = k[k.indicateur == "cout_estime_total"]
    n_st = pts.groupby("type_arret").size().to_dict()
    out.append(Text(f"estimated cost {float(c.valeur.iloc[0]):,.1f} DT · stops for M5: "
                    + ", ".join(f"{v} {k_}" for k_, v in n_st.items())
                    + (f" · channel shipments: {len(ce)} ({ce.cout_dt.sum():,.1f} DT)" if len(ce) else ""),
                    style="dim"))
    return out


def detail_M5(d: Path, t: int):
    tou, ns, cr = rd(d, "tournees.csv", t), rd(d, "non_servis_M5.csv", t), rd(d, "cout_reel_points.csv", t)
    rows = []
    for (j, h, v, ins), g in tou.groupby(["jour", "hub_id", "vehicule_id", "instance"]):
        g = g.sort_values("rang")
        stops = [p for p in g.point_id]
        rows.append((f"day {j} · {h}/{v}", ins, " → ".join(stops) if len(stops) < 8 else
                     " → ".join(stops[:3] + ["…"] + stops[-2:]), float(g.charge_apres_kg.max())))
    out = [table("Tours built (VRPTW)", ["day · vehicle", "kind", "route", "max load kg"], rows[:12],
                       left=(0, 1, 2))]
    out.append(Text(f"{len(rows)} tours · real detour cost {cr.cout_detour_dt.astype(float).sum():,.1f} DT"
                    f" · unserved lines {len(ns)}", style="dim"))
    if len(ns):
        out.append(Text("unserved: " + ", ".join(f"{r.ligne_id}({r.raison})" for r in ns.itertuples())[:150], style="red"))
    return out


def detail_M6(d: Path, t: int):
    p = rd(d, "prix_semaine.csv", t + 1)
    if p.empty:
        return [Text(f"week {t + 1} is not in the data: M6 does not run", style="dim")]
    ref = rd(d, "prix_semaine.csv", 1).set_index(["type_prix", "element_id"]).valeur
    rows = []
    for r in p.itertuples():
        base = ref.get((r.type_prix, r.element_id))
        arrow = "" if base is None or base == r.valeur else ("▲" if r.valeur > base else "▼")
        rows.append((f"{r.type_prix} {r.element_id}", r.niveau_id,
                     f"{r.valeur:g}" if r.type_prix == "frais" else f"{r.valeur:.0%}", arrow))
    da = rd(d, "demande_attendue.csv", t + 1)
    return [table(f"Prices for week {t + 1} (▲▼ vs ref.)", ["price", "level", "value", ""], rows, left=(0, 1)),
            Text(f"expected demand week {t + 1}: {kg(da, 'kg'):,.0f} kg", style="dim")]


DETAIL = {"M1": detail_M1, "M2": detail_M2, "M3": detail_M3, "M4": detail_M4, "M5": detail_M5, "M6": detail_M6}


def module_panel(name: str, t: int, d: Path):
    col = COLORS[name]
    head = Columns([Panel(files_table(d, INPUTS[name], t, "▶", col), title="IN", border_style="grey50", box=box.ROUNDED),
                    Panel(files_table(d, OUTPUTS[name], t, "◀", col), title="OUT", border_style=col, box=box.ROUNDED)],
                   equal=True, expand=True)
    body = Group(head, *DETAIL[name](d, t))
    wk = "once" if name == "M1" else f"week {t}"
    return Panel(body, title=f"[bold {col}]{name} · {TITLES[name]}[/]  [dim]({wk})[/]", border_style=col)


def loop_panel(t: int):
    log = cyc.LOOP_LOG
    if not log:
        return Text("M4 ↔ M5 loop disabled", style="dim")
    passes = [x for x in log if "passe" in x]
    kept = next((x["retenu"] for x in log if "retenu" in x), None)
    worst = max(x["cout"] for x in passes)
    rows = [(f"pass {x['passe']}" + ("  ◀ kept" if x["passe"] == kept else ""), bar(x["cout"] / worst, 20, "yellow"),
             f"{x['cout']:,.0f}", x["lignes_non_servies_M5"], f"{x['kg_non_servis_M5']:,.0f}",
             f"{x['kg_non_servis_M4']:,.0f}", x["nouveaux_interdits"]) for x in passes]
    return Panel(table("R3 stand-in: forbid the fleet for stops M5 could not serve, correct costs, rerun M4 → M5",
                       ["", "pass cost", "DT", "M5 lines lost", "M5 kg lost", "M4 kg lost", "new bans"], rows,
                       left=(0,)), title=f"[bold]M4 ↔ M5 loop (week {t})", border_style="grey70")


# ----------------------------------------------------------------------------- weekly summary
def week_summary(d: Path, weeks: int) -> Table:
    rows = []
    for t in range(1, weeks + 1):
        cmd, a = rd(d, "commandes.csv", t), rd(d, "affectations_M2.csv", t)
        k4, ns4 = rd(d, "kpi_M4.csv", t), rd(d, "non_servis_M4.csv", t)
        ns5, tou = rd(d, "non_servis_M5.csv", t), rd(d, "tournees.csv", t)
        c4 = k4[k4.indicateur == "cout_estime_total"].valeur.astype(float).sum()
        cr = rd(d, "cout_reel_points.csv", t).get("cout_detour_dt", pd.Series(dtype=float)).astype(float).sum()
        rows.append((f"week {t}", kg(cmd), kg(a), kg(ns4, "kg_non_servis"), kg(ns5),
                     len(tou[["jour", "hub_id", "vehicule_id", "instance"]].drop_duplicates()) if len(tou) else 0,
                     c4, float(cr)))
    return table("The whole cycle, week by week",
                 ["", "ordered kg", "allocated (M2)", "M4 unserved", "M5 unserved kg", "tours", "M4 est. DT", "M5 real DT"], rows)


# ----------------------------------------------------------------------------- runner
def run_scenario(title: str, story: str, changes: list[str], *, over: dict | None = None, mutate=None,
                 weeks: int = 3, detail_week: int = 1, build=None, modules: tuple = ("M1", "M2", "M3", "M4", "M5", "M6")) -> int:
    con.print(Panel(Group(Text(story), Text(""), *[Text(f"• {c}", style="bold yellow") for c in changes]),
                    title=f"[bold]{title}[/]", border_style="white", box=box.DOUBLE, padding=(1, 2)))
    d = Path(os.environ["PROJETRO_RUN_DIR"]) if os.environ.get("PROJETRO_RUN_DIR") else Path(tempfile.mkdtemp(prefix="scenario_"))

    def observe(ev, name, t, dd):
        if ev != "after" or not (t == detail_week or name == "M1"):
            return
        if name == "LOOP":  # M4/M5 are shown now: their files hold the retained pass of the loop
            for m in ("M4", "M5"):
                if m in modules:
                    con.print(module_panel(m, t, dd))
            con.print(loop_panel(t))
        elif name in modules and name not in ("M4", "M5"):
            con.print(module_panel(name, t if name != "M1" else 0, dd))

    with con.status("[bold]solving M1 → M6 with Gurobi…"):
        problems = cyc.run_cycle(d, weeks, over, mutate, observe, build=build)
    con.print(Rule())
    con.print(week_summary(d, weeks))
    if problems:
        con.print(Panel("\n".join(problems), title="[red]contract / coherence problems", border_style="red"))
    else:
        con.print("[green]✔ every file matches the catalogue, every kg is accounted for across M2 → M5[/]")
    con.print(f"[dim]data written in {d}[/]")
    return 1 if problems else 0


def edit_csv(d: Path, name: str, fn) -> None:
    """Apply fn(DataFrame) -> DataFrame to a CSV (all columns kept as text)."""
    df = pd.read_csv(d / name, dtype=str, keep_default_na=False)
    fn(df).to_csv(d / name, index=False)
