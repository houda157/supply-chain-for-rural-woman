"""Dry year: declared supply and harvest quotas fall 40% in weeks 2-3.
python scenarios/07_dry_year.py"""
from _common import go
from _ui import edit_csv


def mutate(d, stage, t):
    if stage == "week" and t == 1:  # M1 already solved on the normal year
        def _scale(col):
            def f(df):
                m = df.semaine.astype(str).isin(["2", "3"])
                df.loc[m, col] = (df.loc[m, col].astype(float) * 0.6).round(1).astype(str)
                return df
            return f

        edit_csv(d, "offres.csv", _scale("kg_declares"))
        edit_csv(d, "quotas.csv", _scale("quota_kg"))


go("07 · Dry year — supply and quotas ×0.6 in weeks 2-3",
   "Declared offers and harvest quotas drop 40% after a normal week 1. M2 cannot "
   "serve every order (watch unserved kg and fairness), M3 deposits shrink, "
   "and M6 prices react the following weeks.",
   ["offres.csv + quotas.csv: weeks 2 and 3 multiplied by 0.6 (M1 was already "
    "solved on the normal year)"], mutate=mutate)
