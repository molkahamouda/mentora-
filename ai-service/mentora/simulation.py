"""Étudiants SIMULÉS pour évaluer le BKT (aucune donnée réelle).

Pour ne pas tester le modèle sur sa propre hypothèse, le simulateur s'en écarte :
G, S et T varient selon l'étudiant, la maîtrise initiale dépend des prérequis et
un étudiant peut oublier.
"""
from __future__ import annotations

import numpy as np

from .bkt import Parametres, ajuster, auc, predictions
from .notions import Graphe

OUBLI = 0.03


def simuler(graphe: Graphe, etudiants: int, essais: int, graine: int) -> np.ndarray:
    """Matrice (étudiants x notions x essais) de 0/1."""
    rng = np.random.default_rng(graine)
    ids = list(graphe.notions)
    niveaux = graphe.niveaux()
    ordre = sorted(ids, key=lambda i: niveaux[i])
    rep = np.zeros((etudiants, len(ids), essais), dtype=int)
    for e in range(etudiants):
        talent = rng.beta(2, 2)
        g, s, t = rng.uniform(0.15, 0.35), rng.uniform(0.03, 0.2), rng.uniform(0.02, 0.25)
        sait: dict[str, bool] = {}
        for i in ordre:
            pre = graphe.notions[i].prerequis
            facteur = 1.0 if all(sait[p] for p in pre) else 0.4
            sait[i] = rng.random() < talent * facteur
        for j, i in enumerate(ids):
            etat = sait[i]
            for x in range(essais):
                rep[e, j, x] = rng.random() < ((1 - s) if etat else g)
                etat = (rng.random() >= OUBLI) if etat else (rng.random() < t)
    return rep


def moyenne_passee(rep: np.ndarray) -> np.ndarray:
    """Référence simple : part de réponses justes jusque-là (lissage de Laplace)."""
    avant = np.cumsum(rep, axis=1) - rep
    return (avant + 1) / (np.arange(rep.shape[1]) + 2)


def derniere_reponse(rep: np.ndarray) -> np.ndarray:
    return np.concatenate([np.full((len(rep), 1), 0.5), rep[:, :-1]], axis=1)


def rmse(verite: np.ndarray, score: np.ndarray) -> float:
    return float(np.sqrt(np.mean((verite - score) ** 2)))


def evaluer(graphe: Graphe, etudiants: int = 200, essais: int = 8, graine: int = 2026) -> dict:
    """Ajuste sur la moitié des étudiants, mesure sur l'autre moitié."""
    rep = simuler(graphe, etudiants, essais, graine)
    moitie = etudiants // 2
    train = rep[:moitie].reshape(-1, essais)
    test = rep[moitie:].reshape(-1, essais)
    k = ajuster(train)
    modeles = {"BKT ajusté": predictions(test, k), "BKT par défaut": predictions(test, Parametres()),
               "moyenne passée": moyenne_passee(test), "dernière réponse": derniere_reponse(test)}
    # Le premier essai est exclu : aucun modèle n'a encore d'information.
    return {"parametres": k, "modeles": {
        nom: {"auc": auc(test[:, 1:], q[:, 1:]), "rmse": rmse(test[:, 1:], q[:, 1:])}
        for nom, q in modeles.items()}}
