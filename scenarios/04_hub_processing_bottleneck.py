"""Hub processing capacity is the bottleneck: only M4 checks it. python scenarios/04_hub_processing_bottleneck.py"""
from _common import go
from _ui import edit_csv


def mutate(d, stage, t):
    if stage == "week" and t == 1:  # hubs.csv stays changed: once is enough
        def f(df):
            df["capacite_traitement_kg_semaine"] = (df["capacite_traitement_kg_semaine"].astype(float) * 0.6).round(0).astype(int)
            return df
        edit_csv(d, "hubs.csv", f)


go("04 · Hubs can only process 60% of their nominal capacity",
   "Sorting, quality control and packing slow down (staff shortage). M2 and M3 do not know: they "
   "keep allocating. M4 is the only module that checks hub processing capacity, so it moves what it "
   "can, prices the bottleneck (shadow price) and reports the rest as unserved.",
   ["hubs.csv: capacite_traitement_kg_semaine × 0.6 after M1"], mutate=mutate)
