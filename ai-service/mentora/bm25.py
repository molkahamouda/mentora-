"""M2 - Moteur de recherche BM25 (index inversé), sans bibliothèque d'IA.

score(q, d) = somme sur t de  idf(t) * tf*(k1+1) / (tf + k1*(1 - b + b*|d|/moy))
idf(t)      = ln(1 + (N - df + 0,5) / (df + 0,5))
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .extraction import Passage
from .texte import tokens

POIDS_TITRE = 2  # un mot du titre de section compte double


@dataclass
class Resultat:
    passage: Passage
    score: float
    couverture: float  # part (pondérée par idf) de la question retrouvée, 0 à 1


class IndexBM25:
    def __init__(self, passages: list[Passage], k1: float = 1.5, b: float = 0.75):
        self.passages, self.k1, self.b = passages, k1, b
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.longueurs: list[int] = []
        for i, p in enumerate(passages):
            # Le code compte une fois par mot : un long exemple ne doit pas
            # noyer l'explication.
            sac = tokens(p.texte) + tokens(p.section) * POIDS_TITRE + sorted(set(tokens(p.code)))
            self.longueurs.append(len(sac))
            for terme, tf in Counter(sac).items():
                self.postings[terme].append((i, tf))
        self.moyenne = sum(self.longueurs) / len(passages) if passages else 0.0

    def idf(self, terme: str) -> float:
        df = len(self.postings.get(terme, ()))
        return math.log(1 + (len(self.passages) - df + 0.5) / (df + 0.5))

    def chercher(self, question: str, k: int = 3) -> list[Resultat]:
        termes = sorted(set(tokens(question)))
        total = sum(self.idf(t) for t in termes)
        scores: dict[int, float] = defaultdict(float)
        couvert: dict[int, float] = defaultdict(float)
        for t in termes:
            idf = self.idf(t)
            for i, tf in self.postings.get(t, ()):
                norme = 1 - self.b + self.b * self.longueurs[i] / self.moyenne
                scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norme)
                couvert[i] += idf
        ordre = sorted(scores, key=lambda i: (-scores[i], i))[:k]
        return [Resultat(self.passages[i], scores[i], couvert[i] / total) for i in ordre]
