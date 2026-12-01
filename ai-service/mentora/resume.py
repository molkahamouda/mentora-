"""Résumé extractif d'un live : TextRank sur des phrases, codé à la main.

ressemblance(a, b) = mots communs / (ln|a| + ln|b|)   (Mihalcea et Tarau, 2004)
Les phrases les mieux classées sont rendues dans leur ordre d'origine.
"""
from __future__ import annotations

import math

from .bm25 import IndexBM25
from .pagerank import pagerank
from .texte import tokens

COUVERTURE_SOURCE = 0.6  # en dessous, on n'affirme pas que la page correspond


def ressemblance(a: set[str], b: set[str]) -> float:
    if len(a) < 2 or len(b) < 2:
        return 0.0
    return len(a & b) / (math.log(len(a)) + math.log(len(b)))


def classer(phrases: list[str]) -> list[float]:
    sacs = [set(tokens(p)) for p in phrases]
    score = pagerank({i: {j: w for j, b in enumerate(sacs) if i != j and (w := ressemblance(a, b))}
                      for i, a in enumerate(sacs)})
    return list(score.values())


def resumer(phrases: list[str], k: int, index: IndexBM25 | None = None) -> list[dict]:
    propres = list(dict.fromkeys(" ".join(p.split()) for p in phrases if p.strip()))
    scores = classer(propres)
    # À score égal, la première phrase dite l'emporte.
    gardes: list[int] = []
    for i in sorted(range(len(propres)), key=lambda i: (-round(scores[i], 9), i)):
        sac = set(tokens(propres[i]))
        doublon = any(len(sac & set(tokens(propres[j]))) >= 0.8 * max(1, len(sac)) for j in gardes) if sac else False
        if len(gardes) < k and not doublon:
            gardes.append(i)
    resultat = []
    for i in sorted(gardes):
        r = index.chercher(propres[i], 1) if index else []
        source = {"fichier": r[0].passage.fichier, "page": r[0].passage.page} \
            if r and r[0].couverture >= COUVERTURE_SOURCE else None
        resultat.append({"texte": propres[i], "source": source})
    return resultat
