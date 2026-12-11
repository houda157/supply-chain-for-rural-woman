"""Budget for two hubs: long trips, channels and shuttles matter. python scenarios/02_one_hub_only.py"""
from _common import go

go("02 · Only two hubs can be opened",
   "Same producers and clients, but the investment budget allows two hubs (instead of three). Far producers and "
   "Tunis customers now cost more to reach: see how M1 compromises and how M4 / M5 absorb it.",
   ["n_max_hubs = 2"], over={"n_max_hubs": 2})
