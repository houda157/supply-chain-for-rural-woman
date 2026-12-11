"""A very cheap but tiny postal channel: M4 saturates it and prices its capacity. python scenarios/03_postal_squeeze.py"""
from _common import go
from _ui import edit_csv


def mutate(d, stage, t):
    if stage == "fixed":
        def f(df):
            df.loc[df.canal_id == "POSTE", ["cout_fixe_dt", "cout_dt_kg_km", "capacite_kg_semaine"]] = ["0.02", "0", "40"]
            return df
        edit_csv(d, "canaux.csv", f)


go("03 · Cheap post, tiny capacity",
   "A promotional postal rate makes La Poste cheaper than our own trucks, but only 40 kg per week "
   "fit. The M4 LP fills the channel to the brim and the shadow price tells what one more kg of "
   "postal capacity would save. Fresh thyme can never go by post.",
   ["POSTE: fixed cost 0.02 DT per parcel, 0 per km, capacity 40 kg/week"], mutate=mutate)
