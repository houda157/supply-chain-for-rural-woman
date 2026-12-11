"""Fairness first: strong equity weight with a tight per-producer share cap.
python scenarios/08_fairness_weight.py"""
from _common import go

go("08 · Fairness first — strong equity weight, tight share cap",
   "The equity trade-off is priced high (lambda_equite_dt=3) and no producer may "
   "supply more than 40% of a grouped order. Compare sourcing cost and unserved "
   "kg against scenario 01: fairness is bought with logistics cost and spread "
   "over more producers.",
   ["parametres.csv overrides: lambda_equite_dt=3.0, s_max=0.4, alpha_max=1.0"],
   over={"lambda_equite_dt": 3.0, "s_max": 0.4, "alpha_max": 1.0})
