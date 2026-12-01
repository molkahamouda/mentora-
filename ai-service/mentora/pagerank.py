"""PageRank pondéré, codé à la main : base de TextRank (mots et phrases).

score(i) = (1 - d)/n + d * somme sur les voisins j de  score(j) * poids(j, i) / total(j)
"""
from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import TypeVar

Noeud = TypeVar("Noeud", bound=Hashable)

AMORTISSEMENT = 0.85


def pagerank(poids: Mapping[Noeud, Mapping[Noeud, float]], iterations: int = 60,
             eps: float = 1e-10) -> dict[Noeud, float]:
    """poids : graphe non orienté, {noeud: {voisin: poids}}."""
    if not poids:
        return {}
    n = len(poids)
    total = {a: sum(voisins.values()) for a, voisins in poids.items()}
    score = {a: 1 / n for a in poids}
    for _ in range(iterations):
        nouveau = {a: (1 - AMORTISSEMENT) / n + AMORTISSEMENT * sum(
            score[b] * w / total[b] for b, w in voisins.items()) for a, voisins in poids.items()}
        ecart = sum(abs(nouveau[a] - score[a]) for a in poids)
        score = nouveau
        if ecart < eps:
            break
    return score
