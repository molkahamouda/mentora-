"""M5 - Bayesian Knowledge Tracing, codé à la main.

P = probabilité que l'étudiant maîtrise la notion.
  juste : P' = P(1-S) / [P(1-S) + (1-P)G]
  faux  : P' = P*S    / [P*S    + (1-P)(1-G)]
  puis  : P  = P' + (1-P')T
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Parametres:
    init: float = 0.30  # maîtrise avant toute réponse
    t: float = 0.10     # apprendre en répondant
    g: float = 0.25     # deviner (QCM à 4 options)
    s: float = 0.10     # se tromper en sachant

    def __post_init__(self):
        if not all(0 < x < 1 for x in (self.init, self.t, self.g, self.s)):
            raise ValueError("paramètres BKT hors de ]0, 1[")
        if self.g >= 1 - self.s:
            raise ValueError("G doit rester inférieur à 1 - S")


def mise_a_jour(p: float, juste: bool, k: Parametres = Parametres()) -> float:
    if juste:
        apres = p * (1 - k.s) / (p * (1 - k.s) + (1 - p) * k.g)
    else:
        apres = p * k.s / (p * k.s + (1 - p) * (1 - k.g))
    return apres + (1 - apres) * k.t


def proba_juste(p: float, k: Parametres = Parametres()) -> float:
    """Probabilité de répondre juste à la prochaine question."""
    return p * (1 - k.s) + (1 - p) * k.g


def niveau(p: float) -> str:
    """Seuils de la maquette."""
    return "fragile" if p < 0.40 else "a_consolider" if p < 0.75 else "maitrisee"


def predictions(reponses: np.ndarray, k: Parametres) -> np.ndarray:
    """reponses : matrice (séquences x essais) de 0/1. Prédit chaque essai
    à partir des seuls essais précédents."""
    p = np.full(len(reponses), k.init)
    sortie = np.empty(reponses.shape)
    for j in range(reponses.shape[1]):
        sortie[:, j] = proba_juste(p, k)
        p = np.where(reponses[:, j] == 1, mise_a_jour(p, True, k), mise_a_jour(p, False, k))
    return sortie


def log_vraisemblance(reponses: np.ndarray, k: Parametres) -> float:
    q = predictions(reponses, k)
    return float(np.sum(np.where(reponses == 1, np.log(q), np.log(1 - q))))


def ajuster(reponses: np.ndarray) -> Parametres:
    """Maximum de vraisemblance par recherche sur grille."""
    grille = itertools.product((0.1, 0.2, 0.3, 0.4, 0.5, 0.6), (0.02, 0.05, 0.1, 0.15, 0.2, 0.3),
                               (0.1, 0.15, 0.2, 0.25, 0.3), (0.05, 0.1, 0.15, 0.2, 0.25))
    return max((Parametres(*x) for x in grille), key=lambda k: log_vraisemblance(reponses, k))


def auc(verite: np.ndarray, score: np.ndarray) -> float:
    """Probabilité qu'un cas positif soit classé avant un négatif (ex æquo = 1/2)."""
    v = np.asarray(verite).ravel().astype(bool)
    s = np.asarray(score).ravel()
    if v.all() or not v.any():
        return math.nan
    _, inverse, effectifs = np.unique(s, return_inverse=True, return_counts=True)
    fin = np.cumsum(effectifs)
    rangs = (fin - (effectifs - 1) / 2)[inverse]  # rang moyen des ex æquo
    n1 = v.sum()
    return float((rangs[v].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(v) - n1)))
