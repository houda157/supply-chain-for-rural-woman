"""All vehicles of the biggest hub are broken in week 1. python scenarios/05_fleet_breakdown.py"""
from _common import go
from _ui import edit_csv, rd


def mutate(d, stage, t):
    if stage == "week" and t == 2:  # repaired
        import shutil
        shutil.copy(d / "flotte.orig", d / "flotte.csv")
    if stage == "week" and t == 1:
        import shutil
        shutil.copy(d / "flotte.csv", d / "flotte.orig")
        hubs = rd(d, "hubs.csv")
        ap = rd(d, "affectation_productrices.csv")
        top = ap.groupby("hub_id").size().idxmax()

        def f(df):
            df.loc[df.hub_id == top, "disponible"] = "0"
            return df
        edit_csv(d, "flotte.csv", f)
        print(f"[scenario] hub {top} has no vehicle in week 1", flush=True)


go("05 · Fleet breakdown in week 1",
   "Every vehicle of the hub with the most producers is out of order for week 1 only (rental "
   "vehicles are M5's emergency, not M4's). Own-fleet capacity of that hub drops to 0: M4 can only "
   "ship what already sits in its stock through external channels, the rest is unserved. Week 2 "
   "recovers.",
   ["flotte.csv: all vehicles of the busiest hub disponible = 0 in week 1"], mutate=mutate)
