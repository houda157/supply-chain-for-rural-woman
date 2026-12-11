---
title: M1 - Localisation des hubs
tags:
  - projet-ro
  - module
module: M1
classe: PLM
aliases:
  - M1
  - Localisation des hubs
---

# M1 · Localisation des hubs

> [!abstract] En une phrase
> Une seule fois, avant le premier cycle, M1 choisit **quels sites ouvrir comme hubs et avec quelle option de construction**, puis **rattache chaque productrice et chaque zone client à un hub**, au moindre coût attendu sur plusieurs scénarios (année normale, sécheresse, incendie, route coupée, hub hors service). Classe : **PLM** (localisation avec capacités, scénarios et stock stratégique).

## 1. Rôle dans le cycle

- **Quand** : dans `run_initialisation()`, après R2 (données, contrôles, couche routière) et avant l'initialisation de la semaine 1. Voir [[Architecture et cycle#3. Le cycle hebdomadaire]].
- **Avant lui** : R2 a écrit les données fixes, les fichiers de scénarios de M1 et les matrices de distances.
- **Après lui** : M2, M3, M4 et M6 lisent les hubs ouverts et les rattachements **du scénario de base `S0`** ; ces décisions ne changent plus pendant les semaines simulées.
- **Ce que M1 garantit aux autres modules** :
  1. chaque productrice est rattachée à exactement un hub ouvert qui accepte toutes les catégories qu'elle produit ;
  2. chaque zone client est rattachée à exactement un hub ouvert qui accepte toutes les catégories demandées dans la zone ;
  3. chaque hub ouvert garde les capacités, les catégories acceptées et le coût fixe de transfert de l'option choisie.
- **Ce que M1 ne fait pas** : pas de transport semaine par semaine (M4, M5), pas de stock opérationnel (M3). Le stock et les capacités de M1 servent seulement à choisir les hubs ([[Conventions#4. Règles d'organisation]], règle 10).

## 2. Variables entrantes

### 2.1 Fichiers lus

| Fichier | Colonnes utilisées | Fourni par |
|---|---|---|
| [[Catalogue des fichiers#sites_hubs.csv\|sites_hubs.csv]] | toutes | R2 |
| [[Catalogue des fichiers#points.csv\|points.csv]] | `point_id`, `type_point`, `zone_id`, `zone_cueillette_id`, `lat`, `lon` | R2 |
| [[Catalogue des fichiers#produits.csv\|produits.csv]] | `categorie`, `stockable`, `duree_vie_semaines`, `cout_stockage_dt_kg_semaine`, `coef_volume` | R2 |
| [[Catalogue des fichiers#offres.csv\|offres.csv]] | toutes | R2 |
| [[Catalogue des fichiers#quotas.csv\|quotas.csv]] | toutes | R2 |
| [[Catalogue des fichiers#demande_base.csv\|demande_base.csv]] | toutes | R2 |
| [[Catalogue des fichiers#commandes_groupees.csv\|commandes_groupees.csv]] | `client_id`, `produit_id`, `quantite_kg`, `semaine` | R2 |
| [[Catalogue des fichiers#flotte.csv\|flotte.csv]] | `type_vehicule`, `capacite_kg`, `poids_vide_kg`, `cout_fixe_dt`, `cout_km_dt` | R2 |
| [[Catalogue des fichiers#matrices.csv\|matrices.csv]] | `from_id`, `to_id`, `type_vehicule`, `km`, `minutes`, `montee_m`, `accessible` | R2 |
| [[Catalogue des fichiers#scenarios_M1.csv\|scenarios_M1.csv]] | toutes | R2 |
| [[Catalogue des fichiers#scenarios_offre_M1.csv\|scenarios_offre_M1.csv]] | toutes | R2 |
| [[Catalogue des fichiers#scenarios_hubs_M1.csv\|scenarios_hubs_M1.csv]] | toutes | R2 |
| [[Catalogue des fichiers#matrices_scenarios_M1.csv\|matrices_scenarios_M1.csv]] | toutes | R2 |
| [[Catalogue des fichiers#recalage_M1.csv\|recalage_M1.csv]] | toutes (seulement pour la relance d'analyse M5 → M1, si le fichier existe) | R3 |
| [[Catalogue des fichiers#parametres.csv\|parametres.csv]] | voir 2.2 | R2 |

### 2.2 Ensembles et paramètres

**Ensembles**

- $b \in \mathcal{B}$ : points de collecte. Par défaut un point = une productrice. Si `rayon_agregation_m` > 0, les productrices d'une même cellule carrée de ce côté forment un **bloc**, représenté par sa productrice de plus grande offre (son `point_id` sert pour les distances).
- $h \in \mathcal{H}$ : sites candidats ; $m \in M_h$ : options de construction du site (`retrofit`, `neuf_petit`, `neuf_grand`), une ligne de `sites_hubs.csv` chacune.
- $z \in \mathcal{Z}$ : zones clients ; $p \in \mathcal{P}$ : produits ; $f$ : zones de cueillette.
- $t \in \mathcal{T}$ : les semaines des données (`semaine` de `offres.csv`), $N_S = |\mathcal{T}|$. M1 utilise donc la même numérotation de semaines que le cycle.
- $s \in \mathcal{S}$ : scénarios de `scenarios_M1.csv`, de probabilités $\text{prob}_s$ ($\sum_s \text{prob}_s = 1$). Le scénario `S0` est le scénario de base.
- $v$ : types de véhicule `camionnette` et `4x4`.

**Paramètres de `parametres.csv`**

| Symbole | Clé | Rôle |
|---|---|---|
| $\mu$ | `cout_manutention_hub_dt_kg` | Passage au hub |
| $\psi$ | `penalite_offre_non_collectee_dt_kg` | kg d'offre non collectés (scénarios autres que `S0`) |
| $\phi$ | `penalite_non_servi_dt_kg` | kg de demande non servis |
| $p^{g}$, $\beta$ | `prix_gasoil_dt_l`, `beta_l_kg_m` | Carburant de montée (même règle que R2 et M5) |
| $n^{trip}$ | `n_trajets_jour_M1` | Trajets par véhicule et par jour |
| $w^{drv}$ | `salaire_chauffeur_dt_h` | Coût horaire du chauffeur |
| $lf$ | `taux_remplissage_M1` | Remplissage moyen d'un véhicule |
| $L^{max}$ | `distance_max_rattachement_km` | Distance maximale productrice → hub |
| $T^{frais}$ | `temps_max_frais_min` | Temps maximal productrice → hub pour les plantes fraîches |
| $K^{nn}$ | `k_hubs_candidats` | Nombre de hubs candidats gardés par point |
| | `pente_max_pct`, `distance_oued_min_m`, `distance_route_max_m`, `autoriser_construction_neuve` | Filtres des sites |
| $r$, $n$ | `taux_actualisation`, `duree_amortissement_ans` | Annualisation de l'investissement |
| $B^{inv}$ | `budget_investissement_dt` | Budget total d'investissement |
| $H^{max}$ | `n_max_hubs` | Nombre maximal de hubs ouverts |
| $V^{min}$ | `volume_min_hub_kg` | Offre minimale d'un hub ouvert (scénario `S0`, sur l'horizon) |
| $d^{min}$ | `distance_min_hubs_km` | Distance minimale entre deux hubs ouverts (0 = sans contrainte) |
| | `variante_risque_M1`, `niveau_cvar`, `poids_risque` | Variante de l'objectif (3.6) |
| | `seuil_couverture_offre`, `seuil_couverture_demande` | Seuils de couverture (3.6, 0 = sans contrainte) |
| | `tolerance_recalage_M1` | Seuil de la relance M5 → M1 (3.7) |

**Véhicules** : pour chaque type $v$, $Q_v$, $W_v$, $F_v$ et $\kappa_v$ sont les moyennes de `capacite_kg`, `poids_vide_kg`, `cout_fixe_dt` et `cout_km_dt` des lignes de ce type dans `flotte.csv` (le type `location` n'est pas utilisé).

**Produits** : $\eta_p$ = `cout_stockage_dt_kg_semaine` ; $e_p$ = `coef_volume` ; perte de stock par semaine $\delta_p = 1/\text{duree\_vie\_semaines}_p$.

## 3. Optimisation

### 3.1 Prétraitement

Tous ces calculs sont faits avant le modèle ; leurs résultats sont des paramètres.

**P1 · Offre et demande par scénario**

- Offre déclarée du point $b$ : $O_{b,p,t}$ = somme des `kg_declares` de ses productrices.
- Offre du scénario : $\tilde O^s_{b,p,t} = O_{b,p,t} \cdot \varphi^s_{f(b),p}$, avec $\varphi$ = `facteur_offre` de `scenarios_offre_M1.csv` (1 si la ligne est absente).
- **Plafond durable** (produits sous quota) : si $\sum_{b \in f} \tilde O^s_{b,p,t} > \text{quota}_{f,p,t}$, toutes les offres de la zone $f$ sont réduites dans le même rapport :
$$
sup^s_{b,p,t} = \tilde O^s_{b,p,t} \cdot \min\!\left(1,\ \frac{\text{quota}_{f(b),p,t}}{\sum_{b' \in f(b)} \tilde O^s_{b',p,t}}\right)
$$
(si le dénominateur est nul, $sup = 0$). $S^{tot,s}_b = \sum_{p,t} sup^s_{b,p,t}$.
- Demande : $dem^s_{z,p,t} = \zeta_s \cdot \text{demande\_base}_{z,p,t} + G_{z,p,t}$, avec $\zeta_s$ = `facteur_demande` du scénario et $G$ = kg des commandes groupées des clients de la zone (non multipliés). $D^s_z = \sum_{p,t} dem^s_{z,p,t}$.

**P2 · Coûts estimés par kg** (exception autorisée par [[Conventions#4. Règles d'organisation]], règle 8)

Distances, temps et montées viennent de `matrices_scenarios_M1.csv` pour le scénario $s$ (de `matrices.csv` si le scénario n'y a pas de ligne). Les deux sens sont lus séparément (les matrices ne sont pas symétriques). Pour un trajet aller-retour $o \to d \to o$ fait par un véhicule de type $v$, accessible dans les deux sens, avec la jambe chargée $\ell$ :
$$
K^s_{v,o,d} = \frac{F_v}{n^{trip}} + \kappa_v\,(\text{km}_{od} + \text{km}_{do}) + p^{g}\beta\left[ W_v\,(m_{od} + m_{do}) + lf\,Q_v\, m_{\ell} \right] + w^{drv}\,\frac{\text{min}_{od} + \text{min}_{do}}{60}
$$
où $m$ = `montee_m`. Le coût par kg est celui du meilleur type de véhicule :

- **collecte** (jambe chargée $b \to h$) : $\tau^s_{b,h} = \min_v K^s_{v,h,b} / (lf\,Q_v)$ ;
- **livraison** (jambe chargée $h \to c$) : $\tau^{del,s}_{h,z}$ = moyenne, sur les clients $c$ de la zone $z$, de $\min_v K^s_{v,h,c} / (lf\,Q_v)$.

Si `recalage_M1.csv` existe, $\tau^s_{b,h}$ est multiplié par le `facteur` du hub $h$ quand $|\text{facteur} - 1| >$ `tolerance_recalage_M1`.

**P3 · Sites admissibles et coût fixe**

Une option $(h,m)$ est admissible si `pente_p90_pct` ≤ `pente_max_pct`, `eau = 0`, `distance_oued_m` ≥ `distance_oued_min_m`, `occupation_sol_exclue = 0`, `zone_protegee = 0`, `distance_route_m` ≤ `distance_route_max_m` ; de plus, une option `retrofit` exige `batiment_verifie = 1`, et une option `neuf_*` exige `autoriser_construction_neuve = 1`. Les options non admissibles sont retirées.

Coût fixe annualisé puis ramené à l'horizon des données :
$$
CRF = \frac{r(1+r)^n}{(1+r)^n - 1}\ \left(CRF = \tfrac{1}{n}\ \text{si}\ r = 0\right), \qquad
F_{h,m} = \left(\text{capex}_{h,m}\, CRF + \text{opex}_{h,m}\right) \frac{N_S}{52}
$$
avec `capex_dt` et `opex_fixe_dt_an` de `sites_hubs.csv`.

**P4 · Rattachements possibles (arcs creux)**

- $H^s_b$ : sites $h$ ayant au moins une option admissible, disponibles dans le scénario (`scenarios_hubs_M1.csv`, disponible = 1 par défaut), qui acceptent toutes les catégories produites par $b$, accessibles, avec $\text{km}_{b,h} \leq L^{max}$ et, si $b$ offre une plante fraîche, $\text{min}_{b,h} \leq T^{frais}$. On garde les $K^{nn}$ sites de plus petit $\tau^s_{b,h}$.
- $H^s_z$ : sites disponibles, accessibles depuis les clients de $z$, qui acceptent toutes les catégories demandées dans $z$ (demande de base et commandes groupées).
- **Scénario `S0`** : si $H^0_b$ ou $H^0_z$ est vide, on garde le site compatible et accessible le moins cher sans les limites $L^{max}$ et $T^{frais}$. S'il n'en existe aucun, M1 s'arrête avec une erreur de données.

### 3.2 Variables de décision

| Variable | Domaine | Sens |
|---|---|---|
| $y_{h,m}$ | $\{0,1\}$ | site $h$ ouvert avec l'option $m$ ; $Y_h = \sum_m y_{h,m}$ |
| $x^s_{b,h}$ | $\{0,1\}$ | point $b$ rattaché au hub $h$ dans le scénario $s$ ($h \in H^s_b$) |
| $u^s_b$ | $\{0,1\}$ | point $b$ non collecté dans le scénario $s$ (fixé à 0 pour `S0`) |
| $a^s_{z,h}$ | $\{0,1\}$ | zone $z$ rattachée au hub $h$ dans le scénario $s$ ($h \in H^s_z$) |
| $\bar a^s_z$ | $\{0,1\}$ | zone $z$ non servie dans le scénario $s$ (fixé à 0 pour `S0`) |
| $I^s_{h,p,t}$ | $\geq 0$ | stock en fin de semaine $t$ (0 pour un produit non stockable) |
| $q^s_{h,p,t}$ | $\geq 0$ | kg expédiés par le hub vers ses zones |
| $r^s_{h,p,t}$ | $\geq 0$ | demande des zones du hub non servie |

### 3.3 Objectif

$$
\min\ \sum_{h,m} F_{h,m}\, y_{h,m} + \sum_s \text{prob}_s\, R_s
$$
$$
\begin{aligned}
R_s ={} & \sum_{b,\,h \in H^s_b} (\tau^s_{b,h} + \mu)\, S^{tot,s}_b\, x^s_{b,h}
+ \sum_b \psi\, S^{tot,s}_b\, u^s_b
+ \sum_{z,\,h \in H^s_z} \tau^{del,s}_{h,z}\, D^s_z\, a^s_{z,h} \\
& + \sum_{h,p,t} \eta_p\, I^s_{h,p,t}
+ \sum_{h,p,t} \phi\, r^s_{h,p,t}
+ \sum_z \phi\, D^s_z\, \bar a^s_z
\end{aligned}
$$

Fixe + (collecte et manutention + offre non collectée + livraison + stockage + demande non servie), en espérance sur les scénarios.

### 3.4 Contraintes

**(C1) Rattachement des points** :
$$
\sum_{h \in H^s_b} x^s_{b,h} + u^s_b = 1 \qquad \forall s, b
$$

**(C2) Hub ouvert et disponible** ($\text{disp}_{s,h}$ de `scenarios_hubs_M1.csv`) :
$$
x^s_{b,h} \leq \text{disp}_{s,h}\, Y_h \quad \forall s,b,h \in H^s_b, \qquad a^s_{z,h} \leq \text{disp}_{s,h}\, Y_h \quad \forall s,z,h \in H^s_z
$$

**(C3) Une seule option par site** :
$$
\sum_{m} y_{h,m} \leq 1 \qquad \forall h
$$

**(C4) Capacité de traitement, semaine par semaine** ($K^{tr}_{h,m}$ = `capacite_traitement_kg_semaine`) :
$$
\sum_{b} \Big( \sum_p sup^s_{b,p,t} \Big) x^s_{b,h} \leq \sum_m K^{tr}_{h,m}\, y_{h,m} \qquad \forall s,h,t
$$

**(C5) Rattachement des zones** :
$$
\sum_{h \in H^s_z} a^s_{z,h} + \bar a^s_z = 1 \qquad \forall s, z
$$

**(C6) Bilan du stock** (semaine précédant la première = dernière semaine, horizon cyclique) :
$$
I^s_{h,p,t} = (1-\delta_p)\, I^s_{h,p,t-1} + \sum_b sup^s_{b,p,t}\, x^s_{b,h} - q^s_{h,p,t} \qquad \forall s,h,p,t
$$

**(C7) Service des zones** :
$$
q^s_{h,p,t} + r^s_{h,p,t} = \sum_{z} dem^s_{z,p,t}\, a^s_{z,h} \qquad \forall s,h,p,t
$$

**(C8) Capacité de stockage** ($C^{st}_{h,m}$ = `capacite_stockage_kg`, même règle que M3) :
$$
\sum_p e_p\, I^s_{h,p,t} \leq \sum_m C^{st}_{h,m}\, y_{h,m} \qquad \forall s,h,t
$$

**(C9) Offre minimale d'un hub ouvert** (scénario `S0`) :
$$
\sum_b S^{tot,0}_b\, x^0_{b,h} \geq V^{min}\, Y_h \qquad \forall h
$$

**(C10) Budget et (C11) nombre de hubs** :
$$
\sum_{h,m} \text{capex}_{h,m}\, y_{h,m} \leq B^{inv}, \qquad \sum_h Y_h \leq H^{max}
$$

**(C12) Espacement** (si $d^{min} > 0$, km de `matrices.csv` entre sites) :
$$
Y_h + Y_{h'} \leq 1 \qquad \forall (h,h') : \text{km}_{h,h'} < d^{min}
$$

### 3.5 Classe

Variables binaires (ouverture, rattachements) et continues (stock, expéditions, manque) : **PLM**. Gurobi : `TimeLimit` = `time_limit_s`, `MIPGap` = `mip_gap` (mêmes clés que M5).

### 3.6 Variantes de l'objectif

Choisies par `variante_risque_M1` :

- **0 · espérance** (par défaut) : l'objectif de 3.3.
- **1 · pire cas** : $\min \sum F y + \eta^{w}$ avec $\eta^{w} \geq R_s$ pour tout $s$.
- **2 · CVaR** (niveau $a$ = `niveau_cvar`, poids $\lambda$ = `poids_risque`) :
$$
\min \sum F y + (1-\lambda)\sum_s \text{prob}_s R_s + \lambda\Big(\xi + \frac{1}{1-a}\sum_s \text{prob}_s\, w_s\Big), \qquad w_s \geq R_s - \xi,\ w_s \geq 0
$$

**Couverture** (étude coût / couverture par ε-contrainte) : si les seuils sont positifs, on ajoute $SupCov \geq$ `seuil_couverture_offre` et $DemCov \geq$ `seuil_couverture_demande`, avec
$$
SupCov = \sum_s \text{prob}_s \frac{\sum_b S^{tot,s}_b (1-u^s_b)}{\sum_b S^{tot,s}_b}, \qquad
DemCov = \sum_s \text{prob}_s \frac{\sum_{h,p,t} q^s_{h,p,t}}{\sum_{z,p,t} dem^s_{z,p,t}}
$$
(les dénominateurs sont des données : contraintes linéaires).

### 3.7 Post-traitement

1. **Hubs ouverts** : chaque site avec $Y_h = 1$, avec les capacités, catégories acceptées et coût fixe de transfert de l'option choisie → `hubs.csv`.
2. **Rattachements opérationnels = scénario `S0`** : chaque productrice prend le hub de son point (ou de son bloc) → `affectation_productrices.csv` ; chaque zone son hub → `affectation_zones.csv`.
3. **Rattachements de secours** des autres scénarios → `affectation_scenarios_M1.csv` (rapport et carte seulement ; le cycle hebdomadaire ne les lit pas).
4. **Relance d'analyse M5 → M1** ([[Architecture et cycle#5. Boucles de rétroaction]]) : R3 écrit `recalage_M1.csv` ; M1 est relancé une fois avec les coûts recalés (P2) et R3 compare les deux solutions.

## 4. Variables sortantes

| Fichier | Colonnes | Utilisé par |
|---|---|---|
| [[Catalogue des fichiers#hubs.csv\|hubs.csv]] | `hub_id`, `option_construction`, `capacite_stockage_kg`, `capacite_traitement_kg_semaine`, `accepte_frais`, `accepte_seche`, `accepte_fini`, `cout_fixe_transfert_dt` | M2, M3, M4, R1, R2 |
| [[Catalogue des fichiers#affectation_productrices.csv\|affectation_productrices.csv]] | `productrice_id`, `hub_id` (scénario `S0`) | M2, M3, M4, R1, R2 |
| [[Catalogue des fichiers#affectation_zones.csv\|affectation_zones.csv]] | `zone_id`, `hub_id` (scénario `S0`) | M2, M3, M4, M6, R1, R2 |
| [[Catalogue des fichiers#affectation_scenarios_M1.csv\|affectation_scenarios_M1.csv]] | `scenario_id`, `type_element`, `element_id`, `hub_id` | R1, R3 |
| `kpi_M1.csv` | indicateurs ci-dessous (colonne `semaine` vide) | R1, R3 |

| `indicateur` | `element_id` | Unité |
|---|---|---|
| `cout_total_dt`, `cout_fixe_dt`, `cout_attendu_scenarios_dt` | | DT |
| `cout_scenario_dt` | `scenario_id` | DT |
| `regret_scenario_dt` | `scenario_id` | DT |
| `nb_hubs` | | |
| `couverture_offre`, `couverture_demande` | | 0–1 |
| `km_moyen_productrice_hub` | | km |
| `temps_p90_productrice_hub_min` | | minutes |
| `utilisation_traitement`, `utilisation_stockage` | `hub_id` | 0–1 |
| `cout_par_kg_livre` | | DT/kg |
| `cout_collecte_estime_kg` | `hub_id` | DT/kg |
| `objectif`, `borne`, `mip_gap`, `temps_calcul_s` | | |

`regret_scenario_dt` = coût du scénario avec les hubs choisis − coût du scénario résolu seul. `cout_collecte_estime_kg` = moyenne de $\tau^0_{b,h}$ des points rattachés au hub en `S0`, pondérée par leur offre (R3 s'en sert pour `recalage_M1.csv`).

## 5. Hypothèses et limites

- Les hubs et les rattachements de `S0` sont fixés pour toute la simulation ; les rattachements des autres scénarios ne servent qu'à l'analyse de robustesse.
- Toute productrice passe par un hub (pas d'envoi direct par la poste depuis la productrice) : en `S0`, aucune offre n'est laissée sans hub.
- Les coûts par kg sont des **estimations stratégiques** ; dans le cycle, seuls les coûts de R2 et les coûts réels de M5 sont utilisés. Ne pas additionner le coût de M1 et les coûts de M4/M5 comme deux dépenses.
- Un seul chemin par paire de points (celui de `matrices.csv`, plus rapide en temps) : km, minutes et montée décrivent toujours le même trajet.
- Le stock de M1 est un stock moyen par hub (perte uniforme $\delta_p$), plus simple que le stock par classe d'âge de M3.
- Les probabilités des scénarios et les filtres des sites sont des hypothèses de données ; le scénario `S0` doit exister.

## 6. Tests de validation

1. **Petit cas à la main** (3 sites, 5 productrices, 2 zones, 1 scénario) : même solution que Gurobi.
2. **Contrat** : en `S0`, chaque productrice et chaque zone a exactement un hub ouvert ; aucune incompatibilité de catégorie.
3. **Comparaison avec deux modèles simples** sur les mêmes données : p-médiane ($\min \sum_{b,h} S_b \tau_{b,h} x_{b,h}$, $\sum_h x_{b,h} = 1$, $x \leq Y$, $\sum Y = p$) et couverture maximale avec capacités ; leurs choix de sites doivent être proches quand les capacités et les scénarios sont relâchés.
4. **Sensibilité** : en baissant `n_max_hubs` ou le budget, le coût augmente ; en ajoutant un scénario « hub hors service », les rattachements de secours changent.
5. **Recalcul** : l'objectif recalculé à partir des variables est égal à `ObjVal` (à la tolérance près) ; en cas d'infaisabilité, `computeIIS()`.

---

## Annexe · Méthode de génération des données de M1

Ces fichiers sont écrits par R2 au format du [[Catalogue des fichiers]] ; voici la méthode retenue pour les générer.

**Offre des productrices** (`offres.csv`)

- Femmes en âge de cueillir d'une cellule $b$ : $W_b = \sum_{a=15\text{–}64} F_{b,a}$ (WorldPop, ou registre GDA/CRDA si disponible) ; cueilleuses potentielles $M^{pot}_b = \varepsilon_0\, \mathbb{1}[d^{forêt}_b \leq D^{forêt}]\, W_b$.
- Capacité d'une cueilleuse : $c_i = \rho_i H_i D_i$ kg/saison (a priori ≈ 10 kg/jour × 44 jours).
- Croissance du nombre de cueilleuses (diffusion de Bass) : $N_{b,y+1} = N_{b,y} + (p_b + q_B \bar n_{b,y})(M^{pot}_b - N_{b,y})$, avec $p_b = p_0 e^{-\beta_A A_b}$, $A_b$ = temps de marche jusqu'à la route + temps jusqu'au site le plus proche, et $\bar n_{b,y}$ la moyenne des taux d'adoption voisins pondérés par $e^{-d/\ell}$.
- Offre annuelle $\hat S_{b,p,y} = N_{b,y}\, cap_b\, mix_{b,p}$, répartie par semaine avec le calendrier du produit ($\sum_t sea_{p,t} = 1$), puis entre les productrices de la cellule.
- Temps de marche : vitesse $6\,e^{-3{,}5|S + 0{,}05|}$ km/h selon la pente $S$.

**Quotas durables** (`quotas.csv`) : $Q^{nat}_{f,p} = acc_f \cdot rot_f \cdot Aire_{f,p} \cdot rdt_p$, réparti par semaine avec le même calendrier. Les facteurs climatiques et d'incendie des scénarios ($\varepsilon^s$, $1 - burn^s$) vont dans `scenarios_offre_M1.csv`.

**Demande** (`demande_base.csv`) : $dem_{z,p,t} = pop_z\, pen_z\, cons_p\, sd_{z,t}$ (sans les commandes groupées, déjà dans `commandes_groupees.csv`), avec $\sum_t sd_{z,t} = 1$ (Ramadan, Aïd, saison touristique) et une pénétration $pen_z$ qui suit une diffusion de Bass entre zones.

**Scénarios routiers** (`matrices_scenarios_M1.csv`) : probabilité de fermeture d'un tronçon $\text{logit}(p_e) = \beta_0 + \beta_1 g_e + \beta_2 alt_e + \beta_3 piste_e + \beta_4 oued_e + \beta_5 glissement_e$, multipliée par la sévérité du scénario ; on tire un grand nombre de scénarios, on les regroupe en 3 à 6 scénarios représentatifs avec leurs probabilités, et R2 recalcule les matrices du graphe modifié pour chacun.

**Investissement** (`sites_hubs.csv`) : construction neuve $\text{capex}_{h,m} = A_m\big(terrain_h + bat_m (1 + a_g\, g_h + a_a\, alt_h/1000)\big) + c^{acc} d^{route}_h + c^{el} d^{élec}_h$ ; rénovation $\text{capex}_{h,R} = A_R\, bat_R$.
