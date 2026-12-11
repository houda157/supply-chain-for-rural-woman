"""Baseline: the platform on a normal 3-week run. python scenarios/01_baseline.py"""
from _common import go

go("01 · Baseline — north-west Tunisia, normal operations",
   "18 forest producers (thyme, rosemary, oregano, honey, olive oil) sell through up to 3 hubs to "
   "16 clients in Jendouba, Le Kef, Beja and Tunis. Watch M1 pick the hubs, then each week flow "
   "M2 → M3 → M4 → M5 → M6.",
   ["no change to the data: this is the reference every other scenario is compared with"])
