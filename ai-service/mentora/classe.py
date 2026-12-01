"""M9 - Tableau de classe : agrégats anonymes pour le professeur.

Règles : rien sous SEUIL étudiants, pourcentages arrondis à PAS, jamais
d'identifiant ni de texte écrit par un étudiant.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .bkt import niveau
from .etudiant import Etudiant, famille
from .notions import Graphe
from .tuteur import SessionTuteur

SEUIL = 5
PAS = 5


def arrondi(part: float) -> int:
    """Pourcentage arrondi au multiple de PAS (demi vers le haut)."""
    return int(PAS * math.floor(100 * part / PAS + 0.5))


def agreger(etudiants: list[Etudiant], graphe: Graphe,
            sessions: dict[str, SessionTuteur] | None = None, seuil: int = SEUIL) -> dict:
    actifs = [e for e in etudiants if any(r.compte and r.notion in graphe.notions for r in e.reponses)]
    base = {"seuil": seuil, "assez": len(actifs) >= seuil}
    if not base["assez"]:
        return {**base, "actifs": None, "notions": [], "familles": [], "tuteur": [], "a_reprendre": []}

    notions = []
    for n in graphe.notions.values():
        ps = [e.maitrise[n.id] for e in actifs if n.id in e.maitrise]
        if len(ps) < seuil:
            notions.append({"notion": n.id, "masquee": True})
            continue
        par_erreur: dict[str, set[str]] = defaultdict(set)
        for e in actifs:
            for r in e.reponses:
                if r.notion == n.id and r.compte and not r.correct:
                    par_erreur[r.erreur].add(e.id)
        erreurs = [(x, len(ids)) for x, ids in par_erreur.items() if len(ids) >= seuil]
        notions.append({
            "notion": n.id, "masquee": False, "maitrise": arrondi(sum(ps) / len(ps)),
            "fragiles": arrondi(sum(niveau(p) == "fragile" for p in ps) / len(ps)),
            "erreurs": [{"erreur": x, "part": arrondi(k / len(ps))}
                        for x, k in sorted(erreurs, key=lambda y: (-y[1], y[0]))[:4]]})

    par_famille: dict[str, set[str]] = defaultdict(set)
    nombre: dict[str, int] = defaultdict(int)
    for e in actifs:
        for r in e.reponses:
            if r.compte and not r.correct and r.notion in graphe.notions:
                par_famille[famille(r.erreur)].add(e.id)
                nombre[famille(r.erreur)] += 1
    # Part de toutes les erreurs, pour les familles touchant assez d'étudiants.
    total = sum(nombre.values())
    familles = [{"famille": f, "part": arrondi(nombre[f] / total)}
                for f, ids in par_famille.items() if len(ids) >= seuil]

    demandes: dict[tuple[str, str], set[str]] = defaultdict(set)
    for id_, s in (sessions or {}).items():
        for q in s.questions:
            if q["notion"] in graphe.notions:
                demandes[(q["notion"], q["type"])].add(id_)
    tuteur = [{"notion": n, "type": t} for (n, t), ids in
              sorted(demandes.items(), key=lambda x: (-len(x[1]), x[0])) if len(ids) >= seuil]

    # À reprendre : notions peu maîtrisées qui en débloquent beaucoup d'autres.
    def urgence(x: dict) -> float:
        return (100 - x["maitrise"]) * (1 + math.log2(1 + len(graphe.dependants(x["notion"]))))
    visibles = [x for x in notions if not x["masquee"] and x["maitrise"] < 75]
    return {**base, "actifs": len(actifs), "notions": notions,
            "familles": sorted(familles, key=lambda x: (-x["part"], x["famille"])), "tuteur": tuteur,
            "a_reprendre": [x["notion"] for x in sorted(visibles, key=urgence, reverse=True)[:5]]}
