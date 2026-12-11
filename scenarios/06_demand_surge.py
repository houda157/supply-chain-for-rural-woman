"""Ramadan-like surge: demand x1.8. python scenarios/06_demand_surge.py"""
from _common import go
from _ui import edit_csv


def mutate(d, stage, t):
    if stage == "week" and t == 1:
        def f(df):
            for tt in ("2", "3"):
                m = df.semaine == tt
                df.loc[m, "kg"] = (df.loc[m, "kg"].astype(float) * 1.8).round(1).astype(str)
            return df
        edit_csv(d, "demande_base.csv", f)


go("06 · Demand surge of ×1.8 in weeks 2-3",
   "Demand jumps for two weeks while supply does not. M2 cannot serve every order, M6 reacts in "
   "its prices for the following weeks (delivery fee, commission, discounts), and M3 draws on the stock.",
   ["demande_base.csv: weeks 2 and 3 multiplied by 1.8 (M1 was already solved on the normal demand)"],
   mutate=mutate)
