"""Filtre du graphe de l'étape 2 (note M5 3.2) et économies de l'étape 1 (note M5 3.1).

- économies Clarke-Wright ;
- voisins les plus proches en minutes ;
- vallées en cul-de-sac (arêtes-ponts de reseau.graphml non orienté, networkx.bridges) ;
- retrait des liens inaccessibles, impossibles en temps ou en charge.
"""
from __future__ import annotations

import math
import os

import networkx as nx

from .io_m5 import DEPART, RETOUR, TYPE_4X4, TYPE_CAMIONNETTE, Instance, Matrices


# ---------------------------------------------------------------------------
# Étape 1 : économies entre lignes (M5 3.1)
# ---------------------------------------------------------------------------
def km_etape1(mat: Matrices, i: str, j: str):
    """km de la ligne camionnette ; ligne 4x4 si la camionnette n'a pas d'accès (M5 3.1). None si aucun accès."""
    if mat.accessible(i, j, TYPE_CAMIONNETTE):
        return mat.km(i, j, TYPE_CAMIONNETTE)
    if mat.accessible(i, j, TYPE_4X4):
        return mat.km(i, j, TYPE_4X4)
    return None


def economie_etape1(mat: Matrices, hub: str, p1: str, p2: str):
    """sav = km_0l + km_0l' - km_ll' (M5 3.1).

    Les matrices ne sont pas symétriques : on prend le meilleur des deux sens de passage
    (km_ll' = min(km p1->p2, km p2->p1)) ; voir hypotheses_codeur.md (H3)."""
    k01 = km_etape1(mat, hub, p1)
    k02 = km_etape1(mat, hub, p2)
    sens = [k for k in (km_etape1(mat, p1, p2), km_etape1(mat, p2, p1)) if k is not None]
    if k01 is None or k02 is None or not sens:
        return None
    return k01 + k02 - min(sens)


def paires_gardees(lignes: list, mat: Matrices, hub: str, k: int) -> dict:
    """Paires (l, l') gardées pour l'étape 1 et leur économie (M5 3.1) :
    pour chaque ligne, les k paires de plus fortes économies (même hub, même instance),
    plus toutes les paires de lignes d'un même point."""
    sav = {}
    par_instance = {}
    for l in lignes:
        par_instance.setdefault(l.instance, []).append(l)
    gardees = {}
    for m, ls in par_instance.items():
        ls = sorted(ls, key=lambda x: x.ligne_id)
        for a in range(len(ls)):
            for b in range(a + 1, len(ls)):
                la, lb = ls[a], ls[b]
                s = economie_etape1(mat, hub, la.point_id, lb.point_id)
                if s is not None:
                    sav[(la.ligne_id, lb.ligne_id)] = s
        for l in ls:
            cand = []
            for l2 in ls:
                if l2.ligne_id == l.ligne_id:
                    continue
                cle = tuple(sorted((l.ligne_id, l2.ligne_id)))
                if cle in sav:
                    cand.append((-sav[cle], l2.ligne_id, cle))
            cand.sort()
            for _, _, cle in cand[:k]:
                gardees[cle] = sav[cle]
            # toutes les paires de lignes d'un même point
            for l2 in ls:
                if l2.ligne_id != l.ligne_id and l2.point_id == l.point_id:
                    cle = tuple(sorted((l.ligne_id, l2.ligne_id)))
                    if cle in sav:
                        gardees[cle] = sav[cle]
    return gardees


# ---------------------------------------------------------------------------
# Graphe routier et vallées en cul-de-sac (M5 3.2, 3.)
# ---------------------------------------------------------------------------
class GrapheRoutier:
    """reseau.graphml non orienté, arêtes-ponts (networkx.bridges) et rattachement des points aux nœuds."""

    def __init__(self, chemin: str, points: dict):
        G = nx.read_graphml(chemin)
        U = G.to_undirected() if G.is_directed() else G.copy()
        U.remove_edges_from(list(nx.selfloop_edges(U)))
        # M5 3.2 : networkx.bridges sur reseau.graphml non orienté
        self.ponts = set(frozenset(e) for e in nx.bridges(U))
        self.simple = nx.Graph(U)
        self.points = points
        self._noeud = {}
        self._parents = {}
        coords = []
        for n, attr in self.simple.nodes(data=True):
            try:
                coords.append((n, float(attr.get("y")), float(attr.get("x"))))
            except (TypeError, ValueError):
                pass
        self._coords = coords

    def noeud(self, pid: str):
        """Nœud du graphe d'un point : le nœud de même identifiant s'il existe, sinon le plus proche
        en lat/lon (attributs y/x d'osmnx). Voir hypotheses_codeur.md (H9)."""
        if pid in self._noeud:
            return self._noeud[pid]
        n = None
        if pid in self.simple:
            n = pid
        else:
            pt = self.points.get(pid)
            if pt is not None and self._coords:
                cl = math.cos(math.radians(pt.lat))
                n = min(self._coords, key=lambda c: ((c[1] - pt.lat) ** 2 + ((c[2] - pt.lon) * cl) ** 2, str(c[0])))[0]
        self._noeud[pid] = n
        return n

    def _arbre(self, racine):
        if racine not in self._parents:
            self._parents[racine] = {t: s for (s, t) in nx.bfs_edges(self.simple, racine)}
        return self._parents[racine]

    def ponts_sur_chemin(self, hub_id: str, pid: str) -> set:
        """Arêtes-ponts traversées par le plus court chemin hub -> point.

        Un chemin simple traverse un pont si et seulement si ce pont sépare ses deux extrémités :
        l'ensemble ne dépend donc pas du plus court chemin choisi ; on lit le chemin dans un arbre BFS."""
        r, n = self.noeud(hub_id), self.noeud(pid)
        if r is None or n is None or r == n:
            return set()
        par = self._arbre(r)
        if n not in par:
            return set()  # point non relié au hub dans le graphe
        out = set()
        while n != r:
            p = par[n]
            e = frozenset((p, n))
            if e in self.ponts:
                out.add(e)
            n = p
        return out


def groupes_vallees(graphe: GrapheRoutier | None, hub_id: str, pids: list) -> list:
    """Visites dont le chemin depuis le hub traverse la même arête-pont (M5 3.2, 3., 4e puce)."""
    if graphe is None:
        return []
    par_pont = {}
    for p in pids:
        for e in graphe.ponts_sur_chemin(hub_id, p):
            par_pont.setdefault(e, set()).add(p)
    return [g for g in par_pont.values() if len(g) >= 2]


def charger_graphe(data_dir: str, points: dict):
    chemin = os.path.join(data_dir, "reseau.graphml")
    if not os.path.exists(chemin):
        print("[M5] avertissement : reseau.graphml absent, pas de liens « vallée » dans le filtre")
        return None
    return GrapheRoutier(chemin, points)


# ---------------------------------------------------------------------------
# Liens de l'étape 2 (M5 3.2, 3. et 4.)
# ---------------------------------------------------------------------------
def visites_valides(inst: Instance) -> list:
    """Visites dont la fenêtre est non vide (a_i <= b_i) ; les autres n'ont aucun lien et sont omises."""
    return [v for v in inst.visites if v.a <= v.b]


def _pid(inst: Instance, n: str) -> str:
    return inst.hub_id if n in (DEPART, RETOUR) else n


def liens_possibles(inst: Instance, typ: str, mat: Matrices) -> set:
    """Tous les liens (i, j) moins ceux retirés (M5 3.2, 4.) : non accessibles au type de véhicule,
    impossibles en temps (a_i + s_i + t_ij > b_j), impossibles en charge (q_i + q_j > max_v Q_v)."""
    vehs_typ = [v for v in inst.vehicules if v.type_matrice == typ]
    if not vehs_typ:
        return set()
    qmax = max(v.capacite_kg for v in inst.vehicules)
    vis = {v.point_id: v for v in visites_valides(inst)}
    # hub : a_0 = départ au plus tôt des véhicules du type, s_0 = service du hub, b_0' = retour au plus tard
    a = {DEPART: min(v.heure_debut_min for v in vehs_typ)}
    s = {DEPART: inst.s0}
    b = {RETOUR: max(v.heure_fin_min for v in vehs_typ)}
    q = {DEPART: 0.0, RETOUR: 0.0}
    for p, v in vis.items():
        a[p], b[p], s[p], q[p] = v.a, v.b, v.s, v.q
    origines = [DEPART] + list(vis)
    destinations = list(vis) + [RETOUR]
    out = set()
    for i in origines:
        for j in destinations:
            if i == j or (i == DEPART and j == RETOUR):
                continue
            pi, pj = _pid(inst, i), _pid(inst, j)
            if not mat.accessible(pi, pj, typ):  # M5 3.2 retrait : non accessible
                continue
            if a[i] + s[i] + mat.t(pi, pj, typ) > b[j]:  # M5 3.2 retrait : impossible en temps
                continue
            if q[i] + q[j] > qmax + 1e-9:  # M5 3.2 retrait : impossible en charge
                continue
            out.add((i, j))
    return out


def liens_gardes(inst: Instance, typ: str, mat: Matrices, params: dict, vallees: list,
                 sans_filtre: bool = False) -> tuple:
    """Liens gardés pour un type de véhicule (M5 3.2, 3.) puis retrait (M5 3.2, 4.).

    Renvoie (liens gardés, liens possibles). Avec sans_filtre=True, tous les liens possibles sont gardés."""
    possibles = liens_possibles(inst, typ, mat)
    if sans_filtre:
        return set(possibles), possibles
    hub = inst.hub_id
    pids = [v.point_id for v in visites_valides(inst)]
    k = int(params["k_min_liens"])
    seuil = params["seuil_economie_km"]
    garde = set()
    # tous les liens hub -> visite et visite -> hub
    for p in pids:
        garde.add((DEPART, p))
        garde.add((p, RETOUR))
    # pour chaque visite, ses k plus proches voisines en minutes, dans les deux sens
    for i in pids:
        voisins = [(mat.minutes(i, j, typ), j) for j in pids if j != i and mat.accessible(i, j, typ)]
        voisins.sort()
        for _, j in voisins[:k]:
            garde.add((i, j))
            garde.add((j, i))
    # liens dont l'économie km_0i + km_0j - km_ij >= seuil_economie_km
    for i in pids:
        for j in pids:
            if i == j or not (mat.accessible(hub, i, typ) and mat.accessible(hub, j, typ)
                              and mat.accessible(i, j, typ)):
                continue
            if mat.km(hub, i, typ) + mat.km(hub, j, typ) - mat.km(i, j, typ) >= seuil - 1e-9:
                garde.add((i, j))
    # tous les liens entre visites d'une même vallée en cul-de-sac
    for g in vallees:
        for i in g:
            for j in g:
                if i != j:
                    garde.add((i, j))
    return garde & possibles, possibles
