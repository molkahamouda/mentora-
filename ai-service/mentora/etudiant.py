"""M5 - Maîtrise, diagnostic et priorités d'un étudiant."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from .bkt import Parametres, mise_a_jour, niveau
from .notions import Graphe
from .questions import Question
from .texte import sans_accents

# Familles d'erreur, testées dans l'ordre. Sert au diagnostic et au tableau de classe.
FAMILLES = [
    ("Type d'erreur Python", r"^confusion \w+error|type d'erreur|erreur imaginee|absence d'erreur"),
    ("Confusion de notions", r"^confusion avec «"),
    ("Indices et bornes", r"indice|borne|decal|circulaire|pas ignore|debut ignoree|tour|decoupage|boucle arretee"),
    ("Priorité et logique", r"priorite|\band\b|\bor\b|negation|not |operande|comparaison|ordre|inverse|> et >=|accumulation"),
    ("Types et conversions", r"\btype\b|conversion|concatenation|/ et //|// et %|casse|arrondi|\*\*|espace|caracteres"),
    ("Mutabilité et affectation", r"mutabilite|alias|affectation|\+=|= et ==|mise a jour"),
    ("Structures de contrôle", r"indentation|elif|branche|condition|suite du programme"),
    ("Conteneurs et méthodes", r"methode|cle|doublon|valeur|append|pop|items|upper|maxsplit|chaine|in limite|lettres|dictionnaire|somme|transformation"),
]


def famille(erreur: str) -> str:
    texte = sans_accents(erreur)
    return next((nom for nom, motif in FAMILLES if re.search(motif, texte)), "Autre")


@dataclass
class Reponse:
    question: str
    notion: str
    choix: int
    correct: bool
    erreur: str
    avant: float
    apres: float
    compte: bool  # faux si la question avait déjà été vue
    date: str = ""  # ISO ; vide pour les réponses antérieures à M6
    duree: float | None = None  # secondes


@dataclass
class Etudiant:
    id: str
    maitrise: dict[str, float] = field(default_factory=dict)  # notions évaluées seulement
    reponses: list[Reponse] = field(default_factory=list)

    def p(self, notion: str, k: Parametres = Parametres()) -> float:
        return self.maitrise.get(notion, k.init)

    def repondre(self, q: Question, choix: int, k: Parametres = Parametres(),
                 quand: datetime | None = None, duree: float | None = None) -> dict:
        bilan = q.corriger(choix)
        avant = self.p(q.notion, k)
        # Revoir une question dont la réponse est connue ne prouve rien.
        compte = all(r.question != q.id for r in self.reponses)
        apres = mise_a_jour(avant, bilan["correct"], k) if compte else avant
        if compte:
            self.maitrise[q.notion] = apres
        self.reponses.append(Reponse(q.id, q.notion, choix, bilan["correct"], bilan["erreur"],
                                     avant, apres, compte,
                                     (quand or datetime.now()).isoformat(timespec="seconds"), duree))
        return {**bilan, "avant": avant, "apres": apres, "compte": compte}


    def observer(self, cle: str, notion: str, juste: bool, k: Parametres = Parametres(),
                 quand: datetime | None = None) -> dict:
        """Exercice de code : une seule observation par exercice (cle), comme une question de quiz."""
        avant = self.p(notion, k)
        compte = all(r.question != cle for r in self.reponses)
        apres = mise_a_jour(avant, juste, k) if compte else avant
        if compte:
            self.maitrise[notion] = apres
        self.reponses.append(Reponse(cle, notion, -1, juste, "" if juste else "exercice de code non réussi",
                                     avant, apres, compte, (quand or datetime.now()).isoformat(timespec="seconds")))
        return {"notion": notion, "avant": avant, "apres": apres, "compte": compte}


def verifier_id(id_: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", id_):
        raise ValueError("identifiant invalide")


def diagnostic(e: Etudiant, graphe: Graphe, notion: str) -> dict:
    """Pourquoi l'étudiant bloque : erreurs dominantes et prérequis en cause."""
    erreurs = [r.erreur for r in e.reponses if r.notion == notion and r.compte and not r.correct]
    ancetres = sorted(graphe.ancetres(notion))
    return {
        "notion": notion,
        "evaluee": notion in e.maitrise,
        "p": e.p(notion),
        "niveau": niveau(e.p(notion)) if notion in e.maitrise else "non_evaluee",
        "erreurs": Counter(erreurs).most_common(3),
        "familles": Counter(famille(x) for x in erreurs).most_common(3),
        # On n'accuse que des prérequis réellement évalués.
        "prerequis_fragiles": [a for a in ancetres if a in e.maitrise and niveau(e.p(a)) == "fragile"],
        "prerequis_non_evalues": [a for a in ancetres if a not in e.maitrise],
    }


def priorites(e: Etudiant, graphe: Graphe, evaluables: set[str],
              k: Parametres = Parametres()) -> list[tuple[str, float]]:
    """(1 - P) x poids x (1 + log2(1 + notions débloquées)), hors notions maîtrisées."""
    scores = []
    for n in graphe.notions.values():
        p = e.p(n.id, k)
        if n.id not in evaluables or niveau(p) == "maitrisee":
            continue
        poids = 1 + n.importance
        scores.append((n.id, (1 - p) * poids * (1 + math.log2(1 + len(graphe.dependants(n.id))))))
    return sorted(scores, key=lambda x: (-x[1], x[0]))


def prochaine_question(e: Etudiant, graphe: Graphe, banque: list[Question],
                       k: Parametres = Parametres()) -> Question | None:
    """Question inédite de la notion prioritaire, de difficulté adaptée à P."""
    vues = {r.question for r in e.reponses}
    libres = [q for q in banque if q.id not in vues and q.etat != "rejetée"]
    for notion, _ in priorites(e, graphe, {q.notion for q in libres}, k):
        vise = 1 + 2 * e.p(notion, k)  # P = 0 -> facile, P = 1 -> difficile
        return min((q for q in libres if q.notion == notion),
                   key=lambda q: (abs(q.difficulte - vise), q.id))
    return None
