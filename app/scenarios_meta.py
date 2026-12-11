"""Textes de présentation des scénarios de scenarios/ (titre, histoire, ce qu'il faut regarder).

Aucun chiffre de résultat ici : les résultats viennent toujours des fichiers du run.
`semaine` : semaine la plus parlante (vignette) ; `preuve` : graphique propre au scénario.
"""
from __future__ import annotations

REFERENCE = "01_baseline"

SCENARIOS = {
    "01_baseline": dict(
        titre="Semaine normale", semaine=1, preuve="modes",
        resume="Le fonctionnement courant, sans incident. Tous les autres scénarios s'y comparent.",
        histoire="Les productrices de thym, romarin, origan, miel et huile d'olive vendent par trois hubs à des "
                 "clients de Jendouba, du Kef, de Béja et de Tunis.",
        changement="Rien : ce sont les données de départ.",
        regarder="Le choix des hubs par M1, puis la part de chaque moyen de transport."),
    "02_one_hub_only": dict(
        titre="Deux hubs au lieu de trois", semaine=1, preuve="hubs",
        resume="Le budget ne permet d'ouvrir que deux hubs. Quelles zones paient le trajet plus long ?",
        histoire="Mêmes productrices, mêmes clients, un hub de moins. Les productrices éloignées doivent livrer plus loin.",
        changement="Nombre maximal de hubs : 2 au lieu de 3.",
        regarder="Le hub abandonné par M1, la distance moyenne vers le hub et les commandes perdues."),
    "03_postal_squeeze": dict(
        titre="La poste presque gratuite", semaine=3, preuve="poste",
        resume="Un tarif postal bradé, mais 40 kg par semaine seulement. Combien vaut un kilo de place en plus ?",
        histoire="La Poste devient moins chère que les camions, avec très peu de place. Le thym frais ne peut jamais "
                 "partir par la poste.",
        changement="Poste : 0,02 DT par colis, 0 DT au km, 40 kg par semaine.",
        regarder="Le canal postal rempli au maximum et son prix d'ombre : le gain d'un kilo de capacité en plus."),
    "04_hub_processing_bottleneck": dict(
        titre="Les hubs saturés", semaine=3, preuve="promesse",
        resume="Tri et emballage ralentis : les hubs ne traitent plus que 60 % du volume prévu.",
        histoire="M2 et M3 ignorent le ralentissement et continuent d'accepter des commandes. Seul M4 vérifie la capacité "
                 "de traitement.",
        changement="Capacité de traitement des hubs × 0,6 pendant les trois semaines.",
        regarder="L'écart entre ce que M2 accepte et ce qui est vraiment livré."),
    "05_fleet_breakdown": dict(
        titre="Panne de camions", semaine=1, preuve="pertes",
        resume="Tous les véhicules du plus gros hub sont en panne la première semaine.",
        histoire="La flotte du hub le plus chargé est immobilisée, véhicule de location compris. Elle est réparée en semaine 2.",
        changement="Véhicules du hub principal indisponibles en semaine 1.",
        regarder="La chute des livraisons en semaine 1, puis la reprise."),
    "06_demand_surge": dict(
        titre="Le pic de demande", semaine=3, preuve="demande",
        resume="La demande grimpe de 80 % en semaines 2 et 3, comme avant le Ramadan. L'offre ne suit pas.",
        histoire="Les commandes bondissent deux semaines de suite alors que les récoltes restent les mêmes.",
        changement="Demande de base × 1,8 en semaines 2 et 3.",
        regarder="Les commandes refusées faute d'offre, et les prix que M6 choisit en réponse."),
    "07_dry_year": dict(
        titre="L'année sèche", semaine=3, preuve="offre",
        resume="Après une première semaine normale, les récoltes chutent de 40 %. Les commandes, elles, ne baissent pas.",
        histoire="La sécheresse réduit ce que les productrices peuvent vendre et cueillir en semaines 2 et 3. Les hubs, "
                 "choisis pour une année normale, restent les mêmes.",
        changement="Offres des productrices et quotas de cueillette × 0,6 en semaines 2 et 3.",
        regarder="Les commandes refusées faute d'offre (M2) et la hausse du coût par kg livré."),
    "08_fairness_weight": dict(
        titre="L'équité d'abord", semaine=3, preuve="equite",
        resume="On demande au calcul de mieux partager les ventes entre productrices. Qu'est-ce que cela change vraiment ?",
        histoire="M2 donne plus de poids à l'équité, et une productrice ne peut plus fournir qu'une part limitée d'une commande groupée.",
        changement="Poids de l'équité : 3 au lieu de 0,5. Part maximale d'une productrice dans une commande groupée : 40 % au lieu "
                   "de 60 %. Plafond de l'équité : 100 % au lieu de 50 %.",
        regarder="Les ventes de chaque productrice, presque inchangées, face au coût de transport."),
    "09_sousse": dict(
        titre="Une autre région, le Sahel", semaine=1, preuve="region", autre_region=True,
        resume="La même méthode autour de Sousse, Kairouan et Zaghouan. Fonctionne-t-elle ailleurs sans changer le code ?",
        histoire="17 productrices, 5 sites de hubs possibles et 16 clients à Zaghouan, Kairouan, Sousse et Tunis. Les produits et "
                 "les règles sont ceux du Nord-Ouest.",
        changement="Tout le jeu de données : lieux, distances, offres et demandes.",
        regarder="Les hubs choisis par M1, la distance jusqu'au hub et les commandes livrées."),
}


def infos(nom: str, doc: str = "") -> dict:
    """Textes d'un scénario ; un run inconnu garde son nom et la docstring de son script."""
    num = nom.split("_")[0] if nom[:2].isdigit() else ""
    base = SCENARIOS.get(nom) or dict(titre=nom, semaine=1, preuve=None, resume=doc, histoire=doc,
                                      changement="indisponible", regarder="indisponible")
    return {"nom": nom, "num": num, **base}
