"""Carte de chaleur de la classe : maîtrise BKT de chaque étudiant pour chaque notion.

Pour le professeur seulement. Le service IA ne reçoit que des pseudonymes : c'est le
backend qui remet les noms. Une case = la probabilité P (BKT) que l'étudiant maîtrise
la notion, avec le même code couleur que l'étudiant voit (fragile / à consolider / maîtrisée).
"""
from __future__ import annotations

from .bkt import niveau
from .etudiant import Etudiant, diagnostic
from .notions import Graphe


def case(e: Etudiant, graphe: Graphe, notion: str) -> dict:
    """Une case : P, niveau, nombre de réponses comptées et ce qui bloque."""
    reponses = sum(1 for r in e.reponses if r.notion == notion and r.compte)
    if notion not in e.maitrise:
        return {"p": None, "niveau": "non_evaluee", "reponses": 0, "erreurs": [], "prerequis_fragiles": []}
    d = diagnostic(e, graphe, notion)
    return {"p": round(e.maitrise[notion], 3), "niveau": d["niveau"], "reponses": reponses,
            "erreurs": [x for x, _ in d["erreurs"]], "prerequis_fragiles": d["prerequis_fragiles"]}


def carte(etudiants: list[Etudiant], graphe: Graphe) -> dict:
    """notions (colonnes), etudiants (lignes, par pseudonyme) et ligne « Classe »."""
    notions = list(graphe.notions.values())
    lignes = {e.id: {n.id: case(e, graphe, n.id) for n in notions} for e in etudiants}

    classe = {}
    for n in notions:
        ps = [l[n.id]["p"] for l in lignes.values() if l[n.id]["p"] is not None]
        moyenne = sum(ps) / len(ps) if ps else None
        classe[n.id] = {"p": round(moyenne, 3) if ps else None,
                        "niveau": niveau(moyenne) if ps else "non_evaluee",
                        "evalues": len(ps), "fragiles": sum(niveau(p) == "fragile" for p in ps)}

    # Effet en cascade : une notion faible dont un prérequis est lui-même faible pour la classe.
    for n in notions:
        classe[n.id]["prerequis_faibles"] = [p for p in n.prerequis if p in classe and
                                             classe[p]["niveau"] == "fragile"]

    return {"notions": [{"id": n.id, "label": n.label, "chapitre": n.chapitre, "prerequis": n.prerequis}
                        for n in notions],
            "etudiants": lignes, "classe": classe}
