"""Groupes d'étudiants : K-means écrit à la main (NumPy).

Chaque étudiant devient un point à 6 coordonnées (toutes entre 0 et 1) :
    maitrise     : P moyenne (BKT) sur les notions évaluées
    fragiles     : part des notions évaluées qui sont fragiles
    prerequis    : part des notions fragiles dont un prérequis est AUSSI fragile (blocage en cascade)
    couverture   : part des notions du cours déjà évaluées
    activite     : volume de réponses sur les 28 derniers jours (échelle log)
    inactivite   : jours depuis la dernière réponse / 28

K-means range ces points en k groupes : chaque point va au centre le plus proche, puis chaque
centre se déplace à la moyenne de ses points, jusqu'à stabilité. k (2 à 5) est choisi par le
score de silhouette. Chaque groupe reçoit un nom lisible d'après son centre.

Les étudiants sans aucune réponse ne sont pas regroupés : on ne sait rien d'eux.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np

from .bkt import niveau
from .etudiant import Etudiant
from .notions import Graphe

VARIABLES = ["maitrise", "fragiles", "prerequis", "couverture", "activite", "inactivite"]
JOURS = 28
REPONSES_PLEINES = 60   # 60 réponses en 28 jours = activité « pleine » (1.0)
MIN_ETUDIANTS = 4       # en dessous, pas de groupes (trop peu de points)
K_MAX = 5
GRAINE = 7

# nom -> conseil affiché au professeur
CONSEILS = {
    "Décrocheurs": "Plus d’activité depuis des semaines : prendre des nouvelles avant de parler du cours.",
    "Bloqués par les prérequis": "Leurs notions fragiles reposent sur des prérequis fragiles : reprendre les bases d’abord.",
    "En difficulté": "Actifs mais peu de notions maîtrisées : exercices guidés et tuteur sur les notions rouges.",
    "En progression": "Sur la bonne voie : continuer le quiz adaptatif et le planning de révision.",
    "À l’aise": "La plupart des notions sont maîtrisées : proposer des exercices de code plus difficiles.",
}


# ------------------------------------------------------------------ variables
def profil(e: Etudiant, graphe: Graphe, aujourdhui: date) -> dict[str, float] | None:
    """Les 6 coordonnées d'un étudiant, ou None s'il n'a jamais répondu."""
    evaluees = [n for n in graphe.notions if n in e.maitrise]
    if not evaluees:
        return None
    fragiles = [n for n in evaluees if niveau(e.maitrise[n]) == "fragile"]
    en_cascade = [n for n in fragiles
                  if any(p in e.maitrise and niveau(e.maitrise[p]) == "fragile" for p in graphe.notions[n].prerequis)]
    # Toute réponse est une activité, même une question déjà vue (elle ne compte plus pour BKT).
    dates = [date.fromisoformat(r.date[:10]) for r in e.reponses if r.date]
    recentes = sum(1 for d in dates if 0 <= (aujourdhui - d).days < JOURS)
    derniere = max(dates, default=None)
    return {
        "maitrise": sum(e.maitrise[n] for n in evaluees) / len(evaluees),
        "fragiles": len(fragiles) / len(evaluees),
        "prerequis": len(en_cascade) / len(fragiles) if fragiles else 0.0,
        "couverture": len(evaluees) / len(graphe.notions),
        "activite": min(1.0, math.log1p(recentes) / math.log1p(REPONSES_PLEINES)),
        "inactivite": min(1.0, (aujourdhui - derniere).days / JOURS) if derniere else 1.0,
    }


# --------------------------------------------------------------------- K-means
def kmeans(X: np.ndarray, k: int, essais: int = 10, tours: int = 100, graine: int = GRAINE) -> tuple[np.ndarray, np.ndarray, float]:
    """Renvoie (étiquettes, centres, inertie). Initialisation k-means++ ; on garde le meilleur essai."""
    rng = np.random.default_rng(graine)
    meilleur = None
    for _ in range(essais):
        # k-means++ : premier centre au hasard, les suivants loin des centres déjà choisis
        centres = [X[rng.integers(len(X))]]
        for _ in range(1, k):
            d2 = np.min(((X[:, None, :] - np.array(centres)[None]) ** 2).sum(-1), axis=1)
            centres.append(X[rng.choice(len(X), p=d2 / d2.sum())] if d2.sum() > 0 else X[rng.integers(len(X))])
        centres = np.array(centres, dtype=float)
        for _ in range(tours):
            etiquettes = ((X[:, None, :] - centres[None]) ** 2).sum(-1).argmin(1)
            nouveaux = np.array([X[etiquettes == j].mean(0) if (etiquettes == j).any() else centres[j]
                                 for j in range(k)])
            if np.allclose(nouveaux, centres):
                break
            centres = nouveaux
        inertie = float(((X - centres[etiquettes]) ** 2).sum())
        if meilleur is None or inertie < meilleur[2] - 1e-12:
            meilleur = (etiquettes, centres, inertie)
    return meilleur


def silhouette(X: np.ndarray, etiquettes: np.ndarray) -> float:
    """Moyenne de (b - a) / max(a, b) : 1 = groupes bien séparés, 0 = chevauchement."""
    groupes = np.unique(etiquettes)
    if len(groupes) < 2:
        return 0.0
    D = np.sqrt(((X[:, None, :] - X[None]) ** 2).sum(-1))
    s = []
    for i in range(len(X)):
        meme = (etiquettes == etiquettes[i]) & (np.arange(len(X)) != i)
        if not meme.any():          # seul dans son groupe : silhouette 0 par convention
            s.append(0.0)
            continue
        a = D[i, meme].mean()
        b = min(D[i, etiquettes == g].mean() for g in groupes if g != etiquettes[i])
        s.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(s))


def choisir_k(X: np.ndarray) -> tuple[int, np.ndarray, np.ndarray, float]:
    """Essaie k = 2 … K_MAX et garde la meilleure silhouette."""
    meilleur = None
    for k in range(2, min(K_MAX, len(X) - 1) + 1):
        etiquettes, centres, _ = kmeans(X, k)
        if len(np.unique(etiquettes)) < k:
            continue
        s = silhouette(X, etiquettes)
        if meilleur is None or s > meilleur[3] + 1e-9:
            meilleur = (k, etiquettes, centres, s)
    if meilleur is None:  # points tous identiques
        return 1, np.zeros(len(X), dtype=int), X.mean(0, keepdims=True), 0.0
    return meilleur


# --------------------------------------------------------------------- noms
def nommer(c: dict[str, float]) -> str:
    """Nom d'un groupe d'après son centre (valeurs d'origine, entre 0 et 1)."""
    if c["inactivite"] >= 0.5:
        return "Décrocheurs"
    if c["maitrise"] >= 0.75 and c["fragiles"] < 0.2:
        return "À l’aise"
    if c["fragiles"] >= 0.3 and c["prerequis"] >= 0.5:
        return "Bloqués par les prérequis"
    if c["maitrise"] < 0.45 or c["fragiles"] >= 0.5:
        return "En difficulté"
    return "En progression"


def regrouper(etudiants: list[Etudiant], graphe: Graphe, aujourdhui: date) -> dict:
    """Groupes (par pseudonyme), centres lisibles, k et silhouette."""
    profils = {e.id: profil(e, graphe, aujourdhui) for e in etudiants}
    actifs = [i for i, p in profils.items() if p is not None]
    sans = [i for i, p in profils.items() if p is None]
    base = {"variables": VARIABLES, "min": MIN_ETUDIANTS, "sans_reponse": sans, "profils": profils}
    if len(actifs) < MIN_ETUDIANTS:
        return {**base, "assez": False, "k": 0, "silhouette": None, "groupes": []}

    brut = np.array([[profils[i][v] for v in VARIABLES] for i in actifs])
    # Centrer-réduire : chaque variable pèse autant dans la distance.
    ecart = brut.std(0)
    X = (brut - brut.mean(0)) / np.where(ecart > 1e-9, ecart, 1.0)
    k, etiquettes, _, s = choisir_k(X)

    groupes = []
    for j in range(k):
        membres = [actifs[i] for i in range(len(actifs)) if etiquettes[i] == j]
        centre = {v: round(float(brut[etiquettes == j, n].mean()), 3) for n, v in enumerate(VARIABLES)}
        groupes.append({"nom": nommer(centre), "membres": membres, "centre": centre})
    # Deux groupes du même nom : on les numérote (K-means les a quand même séparés).
    for nom in {g["nom"] for g in groupes}:
        memes = [g for g in groupes if g["nom"] == nom]
        if len(memes) > 1:
            for n, g in enumerate(sorted(memes, key=lambda g: -g["centre"]["maitrise"]), 1):
                g["nom"] = f"{nom} · {n}"
    for g in groupes:
        g["conseil"] = CONSEILS[g["nom"].split(" · ")[0]]
    ordre = list(CONSEILS)
    groupes.sort(key=lambda g: (ordre.index(g["nom"].split(" · ")[0]), g["nom"]))
    return {**base, "assez": True, "k": k, "silhouette": round(s, 3), "groupes": groupes}
