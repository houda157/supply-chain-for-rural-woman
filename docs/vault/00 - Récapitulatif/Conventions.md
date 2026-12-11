---
title: Conventions
tags:
  - projet-ro
  - recap
aliases:
  - Conventions du projet
---

# Conventions

Règles communes à tous les modules. Tout fichier, toute colonne et toute unité utilisés dans le code doivent respecter cette note. Le contenu des fichiers est décrit dans [[Catalogue des fichiers]], l'enchaînement dans [[Architecture et cycle]].

## 1. Identifiants

Tous les identifiants sont des chaînes uniques sur l'ensemble du projet (deux objets de types différents n'ont jamais le même identifiant).

| Objet | Colonne | Format | Exemple |
|---|---|---|---|
| Productrice | `productrice_id` | `P` + 3 chiffres | `P007` |
| Hub (site candidat ou ouvert) | `hub_id` | `H` + 2 chiffres | `H03` |
| Client (particulier, marché, laboratoire) | `client_id` | `C` + 4 chiffres | `C0142` |
| Zone client | `zone_id` | `Z` + 2 chiffres | `Z05` |
| Zone de cueillette | `zone_cueillette_id` | `F` + 2 chiffres | `F02` |
| Produit | `produit_id` | `PR` + 2 chiffres | `PR04` |
| Véhicule | `vehicule_id` | `V` + 2 chiffres | `V11` |
| Commande individuelle | `commande_id` | `CMD` + 5 chiffres | `CMD00031` |
| Commande groupée | `commande_id` | `GRP` + 3 chiffres | `GRP004` |
| Canal externe | `canal_id` | texte fixe | `POSTE`, `TRANSP`, `LOUAGE` |
| Niveau de prix (M6) | `niveau_id` (`niveau_frais_id`, `niveau_remise_id` dans les fichiers de réponse de la demande) | `NF`, `NC`, `NR` + 1 chiffre | `NF2` |
| Dépôt-vente (M3 → M4) | `commande_id` | `DEPOT-` + `productrice_id` + `-` + `produit_id` | `DEPOT-P007-PR04` |
| Ligne d'arrêt (M4 → M5) | `ligne_id` | `L` + 4 chiffres, unique dans la semaine | `L0031` |

`point_id` désigne n'importe quel lieu physique : un `productrice_id`, un `hub_id` ou un `client_id`. Les trois partagent le même espace de noms dans [[Catalogue des fichiers#points.csv|points.csv]] et [[Catalogue des fichiers#matrices.csv|matrices.csv]].

## 2. Unités

| Grandeur | Unité | Remarque |
|---|---|---|
| Quantité de produit | kg | Les produits vendus en litres (huiles) sont convertis avec `kg_par_unite` de [[Catalogue des fichiers#produits.csv\|produits.csv]]. Aucun module ne manipule de litres. |
| Argent | DT (dinar tunisien) | Deux décimales |
| Distance | km | Toujours la distance routière du plus court chemin (couche routière de R2), jamais à vol d'oiseau |
| Durée de trajet | minutes | |
| Heure de la journée | minutes depuis minuit | 8 h 30 = 510 |
| Dénivelé | m | Montée cumulée le long du chemin |
| Taux (commission, remise, part) | nombre entre 0 et 1 | 12 % = 0,12 |

## 3. Temps

- **Semaine** : entier `semaine` = 1, 2, …, N. C'est le numéro de cycle de la simulation, jamais une date système. Rejouer un scénario redonne donc les mêmes résultats.
- **Jour** : entier `jour` = 1, …, `jours_ouvres` (paramètre, 6 par défaut : lundi à samedi).
- **Commandes de la semaine t** : toutes connues au début de la semaine t (simulation) et livrées pendant la semaine t. R2 les génère avec `jour_commande + delai_max_jours ≤ jours_ouvres`.
- **Prix de la semaine t** : fixés par M6 à la fin de la semaine t − 1, affichés pendant la semaine t, payés par les clients qui commandent en semaine t.
- **Dépôt-vente** : un produit collecté pour le stock pendant la semaine t est vendable à partir de la semaine t + 1.
- **Semaine 1** (initialisation par R2) : R2 écrit les lignes `semaine = 1` de [[Catalogue des fichiers#stock_hubs.csv|stock_hubs.csv]] (stock initial), de [[Catalogue des fichiers#prix_semaine.csv|prix_semaine.csv]] (niveaux marqués `reference = 1` dans [[Catalogue des fichiers#niveaux_prix.csv|niveaux_prix.csv]]) et de [[Catalogue des fichiers#demande_attendue.csv|demande_attendue.csv]] (= `demande_base`, car le coefficient de demande des niveaux de référence vaut 1).

## 4. Règles d'organisation

1. **Le client ne choisit pas sa productrice.** Il commande un produit ; la plateforme (M2) décide d'où vient chaque kilo : une productrice ou le stock d'un hub.
2. **Prix catalogue unique par produit** (`prix_catalogue_dt_kg`), le même pour toutes les productrices. La productrice reçoit `prix_catalogue × (1 − taux de commission)` pour chaque kg vendu.
3. **Tout passe par un hub** : chaque produit est collecté, contrôlé au hub, puis expédié. Pas de livraison directe productrice → client.
4. **Chaque productrice est rattachée à exactement un hub**, et chaque zone client à exactement un hub ([[M1 - Localisation des hubs|M1]]).
5. **Nos camions ne travaillent que pour leur hub** : ils collectent les productrices rattachées à leur hub et livrent les clients des zones rattachées à leur hub. Un client d'une autre zone est servi par une navette entre hubs, ou par un canal externe.
6. **Plantes fraîches** : un produit est une plante fraîche si et seulement si `categorie = frais` (R2 vérifie que `stockable = 0` exactement pour ces produits). Jamais stockées, jamais envoyées par un canal avec `frais_autorise = 0`, collectées dans le délai maximal après cueillette.
7. **Qui paie quoi** :
	- les **frais de livraison** payés par le client couvrent les coûts hub → client (livraison, navettes, canaux externes) ;
	- la **commission** prélevée sur les ventes couvre les coûts de collecte productrice → hub ;
	- les **remises** sont financées par le budget promotionnel de la plateforme : la productrice touche le même montant avec ou sans remise.
8. **Une seule source pour chaque coût** : les coûts estimés de collecte, de livraison et de navette sont calculés une fois par semaine par R2 ([[Rôles transverses et M1#R2 · Données, couche routière et simulation|R2]]) et lus par tous les modules. Aucun module ne recalcule un coût à sa façon. Deux exceptions seulement : M1, qui tourne avant le premier cycle (sa formule est dans [[M1 - Localisation des hubs#3.1 Prétraitement]]), et les coûts réels de M5, que R3 transmet à M4 dans `couts_corriges.csv` pendant la boucle M4 ↔ M5.
9. **Aucune donnée codée en dur** : toute valeur numérique (coût au km, pénalités, poids, seuils) est lue dans un fichier CSV, en général [[Catalogue des fichiers#parametres.csv|parametres.csv]].
10. **Capacités des hubs dans le cycle hebdomadaire** : la capacité de traitement est vérifiée uniquement dans M4, la capacité de stockage uniquement dans M3 (M1 les utilise une fois pour choisir les hubs).
11. **Pertes à la réception** : `taux_perte_reception` ne s'applique qu'aux dépôts-ventes (M3). Pour une vente, le kg collecté est le kg livré.
12. **Quotas** : les produits de catégorie `frais` et `seche` (plantes) sont sous quota ; pour eux, une ligne absente de `quotas.csv` vaut 0 kg. Les produits `fini` (miel, huiles) n'ont jamais de quota.

## 5. Format des fichiers

- CSV, séparateur `,`, encodage UTF-8, première ligne = noms de colonnes exactement comme dans [[Catalogue des fichiers]].
- Décimales avec un point (`12.5`).
- Listes dans une cellule séparées par `;` (exemple : `jours_disponibles = 1;3;5`, `commande_ids = CMD00012;CMD00040`).
- Booléens : `0` ou `1`.
- Une cellule vide signifie « sans objet » (exemple : `classe_age` pour une source productrice).
- Tous les fichiers de la simulation sont dans le dossier `data/` du dépôt.
- **Fichiers hebdomadaires cumulatifs** : ils portent une colonne `semaine` et gardent toutes les semaines. Quand un module écrit la semaine s, il supprime d'abord ses anciennes lignes `semaine = s` (s'il y en a), puis ajoute les nouvelles ; il ne touche jamais aux autres semaines. Un lecteur filtre toujours sur la semaine dont il a besoin. Ainsi les prix de la semaine t restent lisibles après que M6 a écrit ceux de t + 1. Seule exception : `interdits_flotte.csv`, cumulatif pendant la boucle M4 ↔ M5 (voir [[Rôles transverses et M1#Boucle M4 ↔ M5]]).
- Un scénario complet est sauvegardé par R3 en copiant le dossier `data/` dans `scenarios/<nom_du_scenario>/`.

## 6. Solveur et code

- Python + **gurobipy** pour tous les modèles d'optimisation (imposé par le cahier des charges). networkx et osmnx pour la couche routière.
- Chaque module expose une fonction `run_Mx(semaine)` qui lit ses fichiers d'entrée dans `data/`, résout, et écrit ses fichiers de sortie dans `data/`. Aucun module n'appelle directement la fonction d'un autre : l'enchaînement est fait par R3.
- Chaque module écrit son propre fichier `kpi_Mx.csv` et ne modifie jamais un fichier dont il n'est pas le producteur (voir la vue d'ensemble du [[Catalogue des fichiers]], où le producteur de chaque fichier est marqué **É**). Les seules exceptions, marquées dans la vue d'ensemble, sont : les lignes de la semaine 1 écrites par R2 (É¹, voir 3. Temps) ; les corrections de `stock_hubs.csv` et `stock_peremption.csv` faites par R3 à l'étape 4c (É²) ; la réécriture par R3 des sorties de M4 et M5 du passage retenu de la boucle (É³) ; l'import de fichiers fixes par l'écran « Import et scénarios » de R1.
- **Licence Gurobi** : la licence installée avec pip est limitée à 2 000 variables et 2 000 contraintes. Chaque membre installe une **licence académique** gratuite, sinon M2, M4 et M5 échouent sur les données réelles.
