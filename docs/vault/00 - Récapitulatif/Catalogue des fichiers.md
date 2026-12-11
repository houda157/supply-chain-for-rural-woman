---
title: Catalogue des fichiers
tags:
  - projet-ro
  - recap
  - donnees
aliases:
  - Fichiers
  - Contrat de données
---

# Catalogue des fichiers

Ce catalogue est le **contrat de données** du projet. Pour chaque fichier : qui le produit, qui le lit, et ses colonnes exactes. Un module ne lit que les fichiers listés dans sa note, et n'écrit que les fichiers dont il est le producteur. Les règles de format (séparateurs, unités, identifiants) sont dans [[Conventions]].

## Vue d'ensemble

L = lu, **É** = écrit (producteur).  É¹ = R2 écrit seulement les lignes de la semaine 1 (initialisation).  É² = R3 corrige les lignes de la semaine t + 1 à l'étape 4c du cycle.  É³ = R3 lit le fichier pendant la boucle M4 ↔ M5 puis y réécrit les lignes de la semaine t du passage retenu.

Les fichiers fixes (section 1) peuvent aussi être remplacés par l'écran « Import et scénarios » de R1, au même format.

| Fichier | Fréquence | M1 | M2 | M3 | M4 | M5 | M6 | R1 | R2 | R3 |
|---|---|---|---|---|---|---|---|---|---|---|
| [[#points.csv]] | fixe | L | L | L | L | L |  | L | **É** |  |
| [[#produits.csv]] | fixe | L | L | L | L | L | L | L | **É** | L |
| [[#grades.csv]] | fixe |  | L |  |  |  |  | L | **É** |  |
| [[#offres.csv]] | fixe | L | L | L |  |  | L | L | **É** |  |
| [[#quotas.csv]] | fixe | L | L |  |  |  |  | L | **É** |  |
| [[#sites_hubs.csv]] | fixe | L |  |  |  |  |  | L | **É** |  |
| [[#flotte.csv]] | fixe | L |  |  | L | L |  | L | **É** |  |
| [[#canaux.csv]] | fixe |  |  |  | L |  |  | L | **É** |  |
| [[#commandes_groupees.csv]] | fixe | L |  | L |  |  | L | L | **É** |  |
| [[#demande_base.csv]] | fixe | L |  | L |  |  | L | L | **É** |  |
| [[#reponse_frais.csv]] | fixe |  |  |  |  |  | L | L | **É** |  |
| [[#reponse_remise.csv]] | fixe |  |  |  |  |  | L | L | **É** |  |
| [[#niveaux_prix.csv]] | fixe |  |  |  |  |  | L | L | **É** |  |
| [[#calendrier.csv]] | fixe |  |  |  |  |  | L | L | **É** |  |
| [[#parametres.csv]] | fixe | L | L | L | L | L | L | L | **É** | L |
| [[#reseau.graphml]] | fixe |  |  |  |  | L |  | L | **É** |  |
| [[#matrices.csv]] | fixe | L |  |  | L | L |  | L | **É** |  |
| [[#chemins.json]] | fixe |  |  |  |  |  |  | L | **É** |  |
| [[#scenarios_M1.csv]] | fixe | L |  |  |  |  |  | L | **É** |  |
| [[#scenarios_offre_M1.csv]] | fixe | L |  |  |  |  |  | L | **É** |  |
| [[#scenarios_hubs_M1.csv]] | fixe | L |  |  |  |  |  | L | **É** |  |
| [[#matrices_scenarios_M1.csv]] | fixe | L |  |  |  |  |  | L | **É** |  |
| [[#hubs.csv]] | une fois | **É** | L | L | L |  |  | L | L |  |
| [[#affectation_productrices.csv]] | une fois | **É** | L | L | L |  |  | L | L |  |
| [[#affectation_zones.csv]] | une fois | **É** | L | L | L |  | L | L | L |  |
| [[#affectation_scenarios_M1.csv]] | une fois | **É** |  |  |  |  |  | L |  | L |
| [[#recalage_M1.csv]] | analyse | L |  |  |  |  |  |  |  | **É** |
| [[#couts_collecte.csv]] | semaine |  | L | L | L |  |  |  | **É** |  |
| [[#couts_livraison.csv]] | semaine |  | L |  | L |  |  |  | **É** |  |
| [[#couts_navette.csv]] | semaine |  | L |  | L |  |  |  | **É** |  |
| [[#commandes.csv]] | semaine |  | L |  | L |  | L | L | **É** | L |
| [[#affectations_M2.csv]] | semaine |  | **É** | L | L |  |  | L |  | L |
| [[#offre_restante.csv]] | semaine |  | **É** | L |  |  |  |  |  |  |
| [[#quota_restant.csv]] | semaine |  | **É** | L |  |  |  |  |  |  |
| [[#non_servis_M2.csv]] | semaine |  | **É** |  |  |  |  | L |  | L |
| [[#transferts_M3.csv]] | semaine |  |  | **É** | L |  |  | L |  | L |
| [[#stock_hubs.csv]] | semaine |  | L | **É** |  |  | L | L | É¹ | É² |
| [[#stock_peremption.csv]] | semaine |  |  | **É** |  |  | L | L |  | É² |
| [[#points_M4.csv]] | semaine |  |  |  | **É** | L |  |  |  | É³ |
| [[#troncons_M4.csv]] | semaine |  |  |  | **É** |  | L |  |  | É³ |
| [[#canaux_externes.csv]] | semaine |  |  |  | **É** |  | L | L |  | É³ |
| [[#non_servis_M4.csv]] | semaine |  |  |  | **É** |  |  | L |  | É³ |
| [[#prix_ombre.csv]] | semaine |  |  |  | **É** |  |  | L |  | É³ |
| [[#tournees.csv]] | semaine |  |  |  |  | **É** |  | L |  | É³ |
| [[#non_servis_M5.csv]] | semaine |  |  |  |  | **É** |  | L |  | É³ |
| [[#cout_reel_points.csv]] | semaine |  |  |  |  | **É** | L |  | L | É³ |
| [[#couts_corriges.csv]] | semaine |  |  |  | L |  |  |  |  | **É** |
| [[#interdits_flotte.csv]] | semaine |  |  |  | L |  |  |  |  | **É** |
| [[#prix_semaine.csv]] | semaine |  |  |  |  |  | **É** | L | É¹ | L |
| [[#demande_attendue.csv]] | semaine |  |  | L |  |  | **É** | L | É¹ |  |
| `kpi_Mx.csv` (un par module) | semaine | **É** M1 | **É** M2 | **É** M3 | **É** M4 | **É** M5 | **É** M6 | L | | L (et É³ pour `kpi_M4`, `kpi_M5`) |

---

## 1. Données fixes (produites par R2 avant le premier cycle)

### points.csv

Tous les lieux physiques : productrices, hubs candidats, clients.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `point_id` | texte | | `productrice_id`, `hub_id` ou `client_id` |
| `type_point` | texte | | `productrice`, `hub` ou `client` |
| `sous_type` | texte | | Pour un client : `particulier`, `marche` ou `labo` ; vide sinon |
| `nom` | texte | | Nom lisible |
| `lat`, `lon` | réel | degrés | Position |
| `zone_id` | texte | | Zone client où se trouve le point |
| `zone_cueillette_id` | texte | | Pour une productrice : sa zone de cueillette ; vide sinon |
| `fenetre_debut_min`, `fenetre_fin_min` | entier | minutes | Fenêtre horaire de passage (productrice : disponibilité ; client : réception ; hub : ouverture) |
| `temps_service_min` | entier | minutes | Temps d'arrêt (chargement ou déchargement) |
| `jours_disponibles` | liste | jours | Jours où le point peut être visité, ex. `1;3;5` |

### produits.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `produit_id` | texte | | |
| `nom` | texte | | |
| `categorie` | texte | | `frais`, `seche` ou `fini` |
| `kg_par_unite` | réel | kg | Conversion (1 pour les produits en kg ; densité pour les huiles en litres) |
| `stockable` | 0/1 | | 0 si et seulement si `categorie = frais` (plantes fraîches, jamais en dépôt-vente) |
| `duree_vie_semaines` | entier | semaines | Nombre de semaines qu'un produit peut passer en stock ; c'est aussi le nombre de classes d'âge |
| `taux_perte_reception` | réel | 0–1 | Part d'un dépôt-vente perdue au contrôle qualité à l'arrivée au hub (M3 seulement) |
| `cout_stockage_dt_kg_semaine` | réel | DT/kg/semaine | |
| `valeur_perte_dt_kg` | réel | DT/kg | Valeur d'un kg perdu (périmé ou rejeté) |
| `stock_securite_kg` | réel | kg | Stock de sécurité visé par hub |
| `delai_max_frais_h` | réel | heures | Délai maximal entre cueillette et collecte (frais seulement ; vide sinon) |
| `prix_catalogue_dt_kg` | réel | DT/kg | Prix unique affiché au client, avant frais et remise |
| `coef_volume` | réel | | Encombrement relatif d'un kg, pour la capacité de stockage des hubs seulement (1 par défaut) |

### grades.csv

| Colonne | Type | Description |
|---|---|---|
| `productrice_id` | texte | |
| `produit_id` | texte | |
| `grade` | entier | Grade de qualité, 1 (bas) à 3 (haut) |

### offres.csv

Offre déclarée par chaque productrice sur le site, pour toutes les semaines de l'horizon.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `productrice_id` | texte | | |
| `produit_id` | texte | | |
| `semaine` | entier | | |
| `kg_declares` | réel | kg | 0 hors saison |

### quotas.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `zone_cueillette_id` | texte | | |
| `produit_id` | texte | | Produits de catégorie `frais` ou `seche` seulement |
| `semaine` | entier | | |
| `quota_kg` | réel | kg | Quantité maximale cueillie dans la zone cette semaine |

Un produit `frais` ou `seche` sans ligne pour une (zone, semaine) a un quota de 0 kg. Les produits `fini` n'ont jamais de quota.

### sites_hubs.csv

Sites candidats et leurs options de construction, entrée de M1 : une ligne par (`hub_id`, `option_construction`). Le site lui-même est un point de [[#points.csv]] (`type_point = hub`).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `hub_id` | texte | | |
| `option_construction` | texte | | `retrofit` (rénovation d'un bâtiment existant), `neuf_petit` ou `neuf_grand` |
| `capex_dt` | réel | DT | Investissement de l'option |
| `opex_fixe_dt_an` | réel | DT/an | Frais fixes annuels de fonctionnement |
| `capacite_stockage_kg` | réel | kg | Capacité de stockage (kg pondérés par `coef_volume`) |
| `capacite_traitement_kg_semaine` | réel | kg/semaine | Tri, contrôle, emballage |
| `accepte_frais`, `accepte_seche`, `accepte_fini` | 0/1 | | Catégories de produits que le site peut traiter |
| `cout_fixe_transfert_dt` | réel | DT | Coût fixe d'un transfert de dépôt-vente vers ce hub (M3) |
| `pente_p90_pct` | réel | % | 90e centile de la pente du terrain (en pourcentage, pas en degrés) |
| `eau` | 0/1 | | 1 si le site est sur une surface en eau |
| `distance_oued_m` | réel | m | Distance au cours d'eau le plus proche (risque d'inondation) |
| `occupation_sol_exclue` | 0/1 | | 1 si l'occupation du sol interdit le site |
| `zone_protegee` | 0/1 | | 1 si le site est en zone protégée |
| `distance_route_m` | réel | m | Distance à la route la plus proche |
| `batiment_verifie` | 0/1 | | 1 si un bâtiment existant utilisable a été vérifié (exigé pour `retrofit`) |

### flotte.csv

Véhicules propres, rattachés à un site de hub (utilisés seulement si le hub est ouvert).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `vehicule_id` | texte | | |
| `hub_id` | texte | | Hub d'attache |
| `type_vehicule` | texte | | `camionnette`, `4x4` ou `location` (véhicule de secours, coût élevé) |
| `capacite_kg` | réel | kg | |
| `poids_vide_kg` | réel | kg | |
| `cout_fixe_dt` | réel | DT/jour | Coût d'utilisation du véhicule pour une journée |
| `cout_km_dt` | réel | DT/km | |
| `heure_debut_min`, `heure_fin_min` | entier | minutes | Départ au plus tôt, retour au plus tard |
| `disponible` | 0/1 | | 0 = en panne (scénario) |

### canaux.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `canal_id` | texte | | `POSTE`, `TRANSP`, `LOUAGE` |
| `cout_fixe_dt` | réel | DT/envoi | |
| `cout_dt_kg_km` | réel | DT/kg/km | Appliqué à la distance routière (camionnette) hub → destination |
| `capacite_kg_semaine` | réel | kg/semaine | |
| `delai_jours` | entier | jours | |
| `poids_max_kg` | réel | kg | Par envoi (30 pour la poste) ; un flux plus lourd part en ⌈kg / poids_max⌉ envois ; vide = pas de limite |
| `frais_autorise` | 0/1 | | 0 : interdit pour les plantes fraîches |
| `vers_client`, `entre_hubs` | 0/1 | | Usages autorisés |

### commandes_groupees.csv

Contrats avec les laboratoires et marchés, connus à l'avance.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `commande_id` | texte | | `GRP…` |
| `client_id` | texte | | Laboratoire ou marché |
| `produit_id` | texte | | |
| `quantite_kg` | réel | kg | |
| `semaine` | entier | | Semaine de livraison |
| `delai_max_jours` | entier | jours | |
| `grade_min` | entier | | Grade minimal exigé |

### demande_base.csv

Demande des particuliers aux prix de référence, calendrier commercial inclus (Ramadan, Aïd, saison touristique).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `zone_id` | texte | | |
| `produit_id` | texte | | |
| `semaine` | entier | | |
| `kg` | réel | kg | |

### reponse_frais.csv

Réaction de la demande d'une zone au niveau des frais de livraison. `coef_demande` = 1 pour le niveau marqué `reference = 1` dans [[#niveaux_prix.csv]].

| Colonne | Type | Description |
|---|---|---|
| `zone_id` | texte | |
| `niveau_frais_id` | texte | |
| `coef_demande` | réel | Multiplicateur de la demande de base |

### reponse_remise.csv

| Colonne | Type | Description |
|---|---|---|
| `produit_id` | texte | |
| `niveau_remise_id` | texte | |
| `coef_demande` | réel | Multiplicateur de la demande ; 1 pour le niveau de référence (remise 0) |

### niveaux_prix.csv

Niveaux possibles pour M6, tous dans un seul fichier.

| Colonne | Type | Description |
|---|---|---|
| `type_prix` | texte | `frais`, `commission` ou `remise` |
| `niveau_id` | texte | `NF…`, `NC…` ou `NR…` |
| `valeur` | réel | Frais en DT par commande ; commission et remise en taux (0–1) |
| `reference` | 0/1 | 1 pour le niveau utilisé en semaine 1 ; exactement un niveau de référence par `type_prix` |

Un niveau de remise de taux 0 existe toujours (c'est le niveau de référence des remises).

### calendrier.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `budget_promo_dt` | réel | DT | Budget des remises de la semaine |
| `remise_max` | réel | 0–1 | Remise maximale autorisée cette semaine |

### parametres.csv

Toutes les valeurs scalaires. Une ligne par paramètre.

| Colonne | Type | Description |
|---|---|---|
| `cle` | texte | Nom du paramètre (liste ci-dessous) |
| `valeur` | réel | |
| `unite` | texte | |
| `utilise_par` | texte | Modules concernés |

| `cle` | Unité | Utilisé par | Rôle |
|---|---|---|---|
| `jours_ouvres` | jours | tous | Jours ouvrés par semaine (6) |
| `delai_hub_jours` | jours | M4, R2 | Passage au hub (contrôle qualité) ; ≥ 1 |
| `prix_gasoil_dt_l` | DT/L | R2, M1, M5 | |
| `beta_l_kg_m` | L/(kg·m) | R2, M1, M5 | Carburant pour monter 1 kg de 1 m |
| `cout_km_reference_dt` | DT/km | R2 | Coût au km utilisé pour les coûts estimés |
| `charge_moyenne_kg` | kg | R2 | Remplissage moyen supposé d'un camion |
| `n_max_hubs` | | M1 | Nombre maximal de hubs ouverts |
| `budget_investissement_dt` | DT | M1 | Budget total d'investissement (somme des `capex_dt` choisis) |
| `taux_actualisation` | 0–1 | M1 | Taux pour annualiser l'investissement (0 = amortissement linéaire) |
| `duree_amortissement_ans` | ans | M1 | Durée d'amortissement de l'investissement |
| `autoriser_construction_neuve` | 0/1 | M1 | 0 = seules les options `retrofit` sont admissibles |
| `pente_max_pct` | % | M1 | Pente maximale d'un site |
| `distance_oued_min_m` | m | M1 | Distance minimale d'un site à un cours d'eau |
| `distance_route_max_m` | m | M1 | Distance maximale d'un site à la route |
| `volume_min_hub_kg` | kg | M1 | Offre minimale d'un hub ouvert sur l'horizon (scénario `S0`) |
| `distance_min_hubs_km` | km | M1 | Distance minimale entre deux hubs ouverts (0 = sans contrainte) |
| `distance_max_rattachement_km` | km | M1 | Distance maximale productrice → hub |
| `temps_max_frais_min` | minutes | M1 | Temps maximal productrice → hub pour les plantes fraîches |
| `k_hubs_candidats` | | M1 | Hubs candidats gardés par productrice (les moins chers) |
| `rayon_agregation_m` | m | M1 | Côté des cellules de regroupement des productrices (0 = pas de regroupement) |
| `n_trajets_jour_M1` | | M1 | Trajets par véhicule et par jour pour répartir le coût fixe |
| `salaire_chauffeur_dt_h` | DT/h | M1 | Coût horaire du chauffeur |
| `taux_remplissage_M1` | 0–1 | M1 | Remplissage moyen d'un véhicule |
| `penalite_offre_non_collectee_dt_kg` | DT/kg | M1 | kg d'offre non collectés dans un scénario autre que `S0` |
| `variante_risque_M1` | | M1 | 0 = espérance, 1 = pire cas, 2 = CVaR |
| `niveau_cvar` | 0–1 | M1 | Niveau de la CVaR (exemple 0,9) |
| `poids_risque` | 0–1 | M1 | Poids de la CVaR dans l'objectif |
| `seuil_couverture_offre` | 0–1 | M1 | Couverture minimale de l'offre (0 = sans contrainte) |
| `seuil_couverture_demande` | 0–1 | M1 | Couverture minimale de la demande (0 = sans contrainte) |
| `tolerance_recalage_M1` | 0–1 | M1, R3 | Écart coût réel / coût estimé au-delà duquel M1 est relancé (0,15) |
| `vitesse_principale_kmh` | km/h | R2 | Routes `motorway`, `trunk`, `primary` |
| `vitesse_secondaire_kmh` | km/h | R2 | Routes `secondary`, `tertiary` |
| `vitesse_locale_kmh` | km/h | R2 | Routes `residential`, `unclassified`, `service` |
| `vitesse_piste_kmh` | km/h | R2 | Pistes `track` |
| `seuil_accrochage_m` | m | R2 | Distance point → nœud du graphe au-delà de laquelle R2 signale le point |
| `seuil_navette_1j_min` | minutes | R2 | Durée de trajet jusqu'à laquelle une navette prend 1 jour (2 au-delà) |
| `kg_moyen_commande` | kg | R2, M6 | Taille moyenne d'une commande individuelle |
| `alpha_max` | 0–1 | M2 | Plafond de l'équité |
| `lambda_equite_dt` | DT | M2 | Poids de l'équité dans l'objectif |
| `s_max` | 0–1 | M2 | Part maximale d'une productrice dans une commande groupée |
| `rho_marge_offre` | | M2 | Marge de sécurité sur l'offre éligible (1,5) |
| `n_max_hubs_demande` | | M2 | Nombre maximal de hubs sources par demande |
| `bonus_peremption_dt_kg` | DT/kg | M2 | Avantage donné à la vente du stock proche de la péremption |
| `penalite_non_servi_dt_kg` | DT/kg | M1, M2, M4, R3 | Pénalité d'un kg de demande non servi |
| `horizon_M3_semaines` | semaines | M3 | Longueur de l'horizon glissant (12) |
| `penalite_rupture_dt_kg` | DT/kg | M3 | Demande prévue non couverte par le stock |
| `penalite_stock_securite_dt_kg` | DT/kg | M3 | Manque par rapport au stock de sécurité |
| `n_max_transferts_semaine` | | M3 | Transferts de dépôt-vente au plus par semaine (tous hubs) |
| `cout_manutention_hub_dt_kg` | DT/kg | M1, M2, M4 | Passage au hub |
| `seuil_economie_km` | km | M5 | Seuil du filtre sur le graphe |
| `k_min_liens` | | M5 | Nombre minimal de liens gardés par arrêt |
| `penalite_non_servi_M5_dt` | DT | M5 | Pénalité d'une ligne non servie (étape 1) ou d'une visite non servie (étape 2) |
| `heure_cueillette_min` | minutes | M5 | Heure de cueillette supposée des plantes fraîches |
| `time_limit_s` | s | M1, M5 | Limite de temps Gurobi par instance |
| `mip_gap` | 0–1 | M1, M5 | Écart accepté |
| `activer_charge_pente` | 0/1 | M5 | 1 : coût dépendant de la charge et de la pente |
| `frais_max_dt` | DT | M6 | Frais maximaux par commande, toute zone |
| `ecart_frais_max_dt` | DT | M6 | Écart maximal de frais entre deux zones |
| `taux_commission_max` | 0–1 | M6 | Commission maximale |
| `frais_fixes_plateforme_dt_semaine` | DT | M6 | Frais fixes de la plateforme que la commission doit aussi couvrir |
| `delai_commande_min_jours` | jours | R2 | Délai minimal tiré pour une commande individuelle (≥ `delai_hub_jours`) |
| `delai_commande_max_jours` | jours | R2 | Délai maximal tiré pour une commande individuelle (≤ `jours_ouvres` − 1) |
| `graine_aleatoire` | | R2 | Graine de la simulation des commandes |
| `iterations_max_boucle` | | R3 | Tours au plus de la boucle M4 ↔ M5 |
| `tolerance_boucle` | 0–1 | R3 | Variation de coût sous laquelle la boucle s'arrête (0,01) |

---

## 2. Couche routière (produite par R2, régénérée pour un scénario routier)

### reseau.graphml

Graphe routier OpenStreetMap de la zone (osmnx), mis en cache. Attributs des tronçons : `length` (m), `travel_time` (s), `highway`, `piste` (0/1), `montee` (m), `descente` (m), `ouvert` (0/1).

### matrices.csv

Plus courts chemins entre tous les points de [[#points.csv]], par type de véhicule.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `from_id`, `to_id` | texte | | `point_id` |
| `type_vehicule` | texte | | `camionnette` (sans pistes) ou `4x4` (toutes routes) ; `location` utilise la ligne `camionnette` |
| `km` | réel | km | |
| `minutes` | réel | minutes | |
| `montee_m`, `descente_m` | réel | m | Cumulées le long du chemin |
| `accessible` | 0/1 | | 0 si aucun chemin pour ce type de véhicule |

Les matrices ne sont pas symétriques (sens uniques, pente).

### chemins.json

Liste d'objets `{from_id, to_id, type_vehicule, coords: [[lat, lon], …]}` : tracé de chaque chemin, pour la carte (R1).

---

### Fichiers de scénarios de M1

Produits par R2 avant M1 ; lus seulement par M1 (et R1 pour l'affichage). Méthode : [[M1 - Localisation des hubs#Annexe · Méthode de génération des données de M1]].

### scenarios_M1.csv

| Colonne | Type | Description |
|---|---|---|
| `scenario_id` | texte | `S0` (base, obligatoire), `S1`, … |
| `nom` | texte | Exemple : `secheresse`, `incendie`, `route_coupee`, `hub_hors_service` |
| `probabilite` | réel | 0–1 ; la somme sur les scénarios vaut 1 |
| `facteur_demande` | réel | Multiplicateur de `demande_base` dans ce scénario (1 en `S0`) |

### scenarios_offre_M1.csv

| Colonne | Type | Description |
|---|---|---|
| `scenario_id` | texte | |
| `zone_cueillette_id` | texte | |
| `produit_id` | texte | |
| `facteur_offre` | réel | Multiplicateur de l'offre déclarée (climat, incendie) ; ligne absente = 1 |

### scenarios_hubs_M1.csv

| Colonne | Type | Description |
|---|---|---|
| `scenario_id` | texte | |
| `hub_id` | texte | Site candidat |
| `disponible` | 0/1 | 0 = site hors service dans ce scénario ; ligne absente = 1 |

### matrices_scenarios_M1.csv

Mêmes colonnes que [[#matrices.csv]] plus `scenario_id`, recalculées par R2 sur le graphe modifié du scénario (routes coupées). Un scénario sans ligne utilise [[#matrices.csv]].

---

## 3. Sorties de M1 (une fois)

### hubs.csv

Hubs ouverts seulement, avec les caractéristiques de l'option choisie.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `hub_id` | texte | | |
| `option_construction` | texte | | Option choisie par M1 |
| `capacite_stockage_kg` | réel | kg | Repris de [[#sites_hubs.csv]] |
| `capacite_traitement_kg_semaine` | réel | kg/semaine | |
| `accepte_frais`, `accepte_seche`, `accepte_fini` | 0/1 | | |
| `cout_fixe_transfert_dt` | réel | DT | |

### affectation_productrices.csv

| Colonne | Type | Description |
|---|---|---|
| `productrice_id` | texte | Toutes les productrices, sans exception |
| `hub_id` | texte | Son hub (unique), scénario de base `S0` |

### affectation_zones.csv

| Colonne | Type | Description |
|---|---|---|
| `zone_id` | texte | Toutes les zones clients |
| `hub_id` | texte | Hub qui livre cette zone avec la flotte propre (scénario de base `S0`) |

### affectation_scenarios_M1.csv

Rattachements de secours de M1 pour les scénarios autres que `S0` (analyse de robustesse seulement ; le cycle hebdomadaire ne les lit pas).

| Colonne | Type | Description |
|---|---|---|
| `scenario_id` | texte | |
| `type_element` | texte | `productrice` ou `zone` |
| `element_id` | texte | `productrice_id` ou `zone_id` |
| `hub_id` | texte | Hub de rattachement ; vide = non collectée (productrice) ou non servie (zone) |

### recalage_M1.csv

Écrit par R3 pour la relance d'analyse M5 → M1 seulement.

| Colonne | Type | Description |
|---|---|---|
| `hub_id` | texte | |
| `facteur` | réel | Coût réel de collecte par kg du hub (somme des `cout_detour_dt` des collectes du hub ÷ leurs kg, sur les semaines simulées) ÷ `cout_collecte_estime_kg` du hub dans `kpi_M1.csv` |

---

## 4. Fichiers hebdomadaires de R2 (début de la semaine t)

### couts_collecte.csv

Coût estimé de collecte par kg, calculé le long de l'arbre des plus courts chemins depuis le hub (route partagée répartie entre les productrices qui l'utilisent, pondérée par `kg_declares` de la semaine). Méthode : [[Rôles transverses et M1#Calcul des coûts estimés]].

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `productrice_id` | texte | | |
| `hub_id` | texte | | Son hub |
| `cout_dt_kg` | réel | DT/kg | |

### couts_livraison.csv

Coût estimé de livraison par kg, flotte propre, du hub vers les clients d'une zone (même méthode, pondérée par la demande attendue).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `hub_id` | texte | | Hub de la zone |
| `zone_id` | texte | | |
| `cout_dt_kg` | réel | DT/kg | |

### couts_navette.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `hub_origine_id`, `hub_destination_id` | texte | | |
| `cout_dt_kg` | réel | DT/kg | Flotte propre |
| `delai_jours` | entier | jours | |

### commandes.csv

Toutes les commandes de la semaine : commandes individuelles simulées à partir de [[#demande_attendue.csv]] (semaine t), plus les commandes groupées de la semaine copiées depuis [[#commandes_groupees.csv]]. Pour toute commande, `jour_commande + delai_max_jours ≤ jours_ouvres` (R2 le vérifie aussi pour les commandes groupées).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `commande_id` | texte | | `CMD…` ou `GRP…` |
| `type_commande` | texte | | `individuelle` ou `groupee` |
| `client_id` | texte | | |
| `zone_id` | texte | | Zone du client |
| `produit_id` | texte | | |
| `quantite_kg` | réel | kg | |
| `semaine` | entier | | |
| `jour_commande` | entier | | |
| `delai_max_jours` | entier | jours | Livraison au plus tard le jour `jour_commande + delai_max_jours` |
| `grade_min` | entier | | 1 pour une commande individuelle |

---

## 5. Sorties de M2

### affectations_M2.csv

D'où vient chaque kg de chaque commande. Une commande peut avoir plusieurs lignes (commande groupée, ou commande individuelle servie par deux sources).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `commande_id` | texte | | |
| `source_type` | texte | | `productrice` ou `stock` |
| `source_id` | texte | | `productrice_id` ou `hub_id` du stock |
| `hub_source_id` | texte | | Hub par lequel passe le produit (hub de la productrice, ou hub du stock) |
| `produit_id` | texte | | |
| `classe_age` | entier | | Pour une source stock : classe d'âge prélevée ; vide sinon |
| `quantite_kg` | réel | kg | |

### offre_restante.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `productrice_id` | texte | | |
| `produit_id` | texte | | |
| `kg_restant` | réel | kg | `kg_declares` de la semaine − quantités affectées par M2 |

### quota_restant.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `zone_cueillette_id` | texte | | |
| `produit_id` | texte | | |
| `quota_restant_kg` | réel | kg | |

### non_servis_M2.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `commande_id` | texte | | |
| `kg_non_servis` | réel | kg | |
| `raison` | texte | | `offre_insuffisante`, `aucune_source_eligible` |

---

## 6. Sorties de M3

### transferts_M3.csv

Dépôts à collecter cette semaine (seule la première semaine de l'horizon glissant est écrite).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `productrice_id` | texte | | |
| `hub_id` | texte | | Son hub |
| `produit_id` | texte | | |
| `quantite_kg` | réel | kg | |

### stock_hubs.csv

Stock vendable **au début** de la semaine indiquée, par classe d'âge. La classe d'âge est l'âge en semaines : un dépôt collecté en semaine t est en classe 1 en semaine t + 1 ; un produit de classe `duree_vie_semaines` non vendu est perdu à la fin de la semaine. R2 écrit les lignes de la semaine 1 (stock initial) ; ensuite M3 écrit les lignes de la semaine t + 1, et R3 les corrige à l'étape 4c si une collecte ou une livraison prévue n'a pas été faite. Une ligne absente vaut 0 kg.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `hub_id` | texte | | |
| `produit_id` | texte | | |
| `classe_age` | entier | | 1 à `duree_vie_semaines` |
| `kg` | réel | kg | |

### stock_peremption.csv

Partie du stock de la semaine t + 1 dont `classe_age` ≥ `duree_vie_semaines` − 1 : elle sera perdue au plus tard à la fin de la semaine t + 2 si elle n'est pas vendue. Écrit par M3, corrigé par R3 à l'étape 4c en même temps que `stock_hubs.csv`.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | t + 1 |
| `hub_id` | texte | | |
| `produit_id` | texte | | |
| `kg` | réel | kg | |

---

## 7. Sorties de M4

### points_M4.csv

Arrêts confiés à la flotte propre pour la semaine. Une ligne regroupe des tronçons d'un même (`point_id`, `type_arret`, `hub_id`, `produit_id`) dont les fenêtres de jours ont une intersection non vide (regroupement glouton décrit dans [[M4 - Flux et canaux#3.6 Post-traitement : arrêts pour M5]]) ; sa fenêtre est cette intersection. Pour une navette, `point_id` est le hub d'arrivée et `hub_id` le hub de départ.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `ligne_id` | texte | | Identifiant unique de la ligne dans la semaine (`L0001`, …) |
| `point_id` | texte | | Productrice (collecte), client (livraison) ou hub d'arrivée (navette) |
| `type_arret` | texte | | `collecte`, `livraison` ou `navette` |
| `hub_id` | texte | | Hub d'où part et où revient le camion |
| `produit_id` | texte | | |
| `commande_ids` | liste | | Commandes concernées ; `DEPOT-<productrice_id>-<produit_id>` pour un dépôt-vente de M3 |
| `quantite_kg` | réel | kg | |
| `jour_min`, `jour_max` | entier | | Jours possibles pour cet arrêt ; les fenêtres des tronçons successifs d'un même flux ne se recoupent jamais (car `delai_hub_jours` ≥ 1) et contiennent au moins un jour de `jours_disponibles` du point |
| `plante_fraiche` | 0/1 | | 1 si le produit est de catégorie `frais` |

### troncons_M4.csv

Détail de chaque ligne de [[#points_M4.csv]] : une ligne par tronçon de flotte propre d'un flux (commande × source) regroupé dans la ligne. La somme des `quantite_kg` d'un `ligne_id` est égale à la `quantite_kg` de la ligne.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `ligne_id` | texte | | Ligne de [[#points_M4.csv]] |
| `type_arret` | texte | | `collecte`, `livraison` ou `navette` |
| `commande_id` | texte | | Commande, ou `DEPOT-<productrice_id>-<produit_id>` |
| `source_type` | texte | | `productrice` ou `stock` (dépôt : `productrice`) |
| `source_id` | texte | | `productrice_id` ou `hub_id` du stock |
| `classe_age` | entier | | Pour une source stock ; vide sinon |
| `produit_id` | texte | | |
| `quantite_kg` | réel | kg | kg de ce flux dans la ligne |

### canaux_externes.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `commande_id` | texte | | |
| `canal_id` | texte | | |
| `hub_id` | texte | | Hub d'expédition |
| `quantite_kg` | réel | kg | |
| `cout_dt` | réel | DT | |

### non_servis_M4.csv

Une ligne par flux (commande × source) non transporté, en tout ou en partie.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `commande_id` | texte | | `DEPOT-<productrice_id>-<produit_id>` pour un dépôt (alors `source_type = productrice`, `source_id` = la productrice, `classe_age` vide) |
| `source_type` | texte | | `productrice` ou `stock` |
| `source_id` | texte | | `productrice_id` ou `hub_id` du stock |
| `produit_id` | texte | | |
| `classe_age` | entier | | Pour une source stock ; vide sinon |
| `kg_non_servis` | réel | kg | |
| `raison` | texte | | `capacite`, `delai`, `aucun_chemin`, `collecte_impossible` |

### prix_ombre.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `contrainte` | texte | | `canal`, `flotte_hub`, `traitement_hub` |
| `element_id` | texte | | `canal_id` ou `hub_id` |
| `valeur_dt_kg` | réel | DT/kg | Gain d'un kg de capacité en plus |

---

## 8. Sorties de M5

### tournees.csv

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `jour` | entier | | |
| `hub_id` | texte | | |
| `vehicule_id` | texte | | |
| `instance` | texte | | `collecte` ou `livraison` |
| `rang` | entier | | Ordre de l'arrêt (0 = départ du hub) |
| `point_id` | texte | | |
| `ligne_ids` | liste | | Lignes de [[#points_M4.csv]] servies à cette visite (vide pour le départ et le retour) |
| `heure_arrivee_min` | entier | minutes | |
| `charge_apres_kg` | réel | kg | |

### non_servis_M5.csv

Une ligne par ligne de [[#points_M4.csv]] non servie.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `ligne_id` | texte | | |
| `point_id` | texte | | |
| `hub_id` | texte | | |
| `type_arret` | texte | | |
| `produit_id` | texte | | |
| `commande_ids` | liste | | Repris de [[#points_M4.csv]] |
| `quantite_kg` | réel | kg | |
| `raison` | texte | | `jour_indisponible`, `acces`, `fraicheur`, `fenetre`, `capacite` |

### cout_reel_points.csv

Une ligne par visite servie.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `jour` | entier | | |
| `point_id` | texte | | |
| `hub_id` | texte | | |
| `type_arret` | texte | | |
| `zone_id` | texte | | Zone du point |
| `ligne_ids` | liste | | Lignes de [[#points_M4.csv]] servies à cette visite |
| `commande_ids` | liste | | Union des commandes de ces lignes |
| `quantite_kg` | réel | kg | |
| `cout_detour_dt` | réel | DT | Pour une visite $i$ entre la visite précédente $i^-$ et la suivante $i^+$ de la tournée : coût($i^-$, $i$) + coût($i$, $i^+$) − coût($i^-$, $i^+$), plus sa part du coût fixe du véhicule au prorata des kg |

---

## 8 bis. Fichiers de la boucle M4 ↔ M5 (écrits par R3)

### couts_corriges.csv

Remplace, pour M4, les coûts estimés de R2 de la même semaine.

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | |
| `type_cout` | texte | | `collecte` ou `livraison` |
| `hub_id` | texte | | |
| `element_id` | texte | | `productrice_id` (collecte) ou `zone_id` (livraison) |
| `cout_dt_kg` | réel | DT/kg | Coût réel de M5 ÷ kg |

### interdits_flotte.csv

Cumulatif pendant la boucle : au début de `run_cycle(t)` R3 supprime les lignes `semaine = t`, puis ajoute des lignes à chaque passage sans jamais en retirer.

| Colonne | Type | Description |
|---|---|---|
| `semaine` | entier | |
| `commande_id` | texte | Commande (ou `DEPOT-<productrice_id>-<produit_id>`) d'une ligne non servie par M5 |
| `type_arret` | texte | Type de la ligne non servie : `collecte`, `livraison` ou `navette` |
| `point_id` | texte | Point de la ligne non servie |
| `produit_id` | texte | Produit de la ligne non servie |

---

## 9. Sorties de M6

### prix_semaine.csv

Prix de la semaine t + 1 (lignes de la semaine 1 écrites par R2 avec les niveaux de référence). Le fichier garde toutes les semaines.

| Colonne | Type | Description |
|---|---|---|
| `semaine` | entier | t + 1 |
| `type_prix` | texte | `frais`, `commission` ou `remise` |
| `element_id` | texte | `zone_id` (frais) ou `produit_id` (commission, remise) |
| `niveau_id` | texte | |
| `valeur` | réel | DT par commande (frais) ou taux (commission, remise) |

### demande_attendue.csv

Demande des particuliers attendue en semaine t + 1 aux prix choisis (lignes de la semaine 1 écrites par R2 : `demande_base` de la semaine 1).

| Colonne | Type | Unité | Description |
|---|---|---|---|
| `semaine` | entier | | t + 1 |
| `zone_id` | texte | | |
| `produit_id` | texte | | |
| `kg` | réel | kg | |

---

## 10. Fichiers d'indicateurs

Chaque module écrit `kpi_Mx.csv` au format long : `semaine, indicateur, element_id, valeur, unite`. Quand un indicateur porte sur plusieurs éléments, `element_id` les joint avec `-` (exemple : `P007-PR04`), jamais avec `;`. La liste des indicateurs est dans la section « Variables sortantes » de chaque module.
