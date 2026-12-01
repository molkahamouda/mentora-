"""M8 - Mode Feynman : l'explication couvre-t-elle les points clés du cours ?

Espace LSA : TF-IDF sur les phrases du cours, puis SVD tronquée (numpy).
Un point est couvert si une phrase de l'étudiant lui ressemble assez :
    ressemblance = POIDS_LSA * cosinus LSA + (1 - POIDS_LSA) * mots clés retrouvés
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .bm25 import IndexBM25
from .extraction import Passage
from .notions import Graphe, Notion, contient, phrases
from .texte import sans_accents, tokens

DIMENSIONS = 60
MAX_POINTS = 4
# Réglés sur eval/feynman.json « reglage ». LSA seule y fait moins bien que les
# mots clés seuls : un cours unique est un trop petit corpus.
POIDS_LSA = 0.25
SEUIL = 0.36
MIN_MOTS = 8          # explication trop courte pour être analysée
SUITE_RECOPIEE = 9    # mots consécutifs identiques au cours

RE_NEGATION = re.compile(r"\b(non|pas|jamais|aucune?|sans|ni|impossible)\b|immuable|immutable"
                         r"|\bn(e\s|')\w+(\s\w+)?\s+plus\b|\bn(e\s|')\w+\s+plus\b")
RE_VAGUE = re.compile(r"^(dans|ce|cet|cette|ces|il|elle|ils|elles|celle|celui|ceci|on verra|nous|en effet|par exemple|"
                      r"remarque|mais|par contre|par ailleurs|revenons|notez|l’exemple|exemple|explication)\b"
                      r"|paragraphe|\bobjectif\b|tr[eè]s (simple|important)|exemple (suivant|precedant|precedent)|voici|:$|\?$", re.I)
RE_DEFINIT = re.compile(r"\b(est|sont|permet|permettent|renvoie|consiste|contient|commence|agit|utilise|doit|doivent|appelle|prend|peut|peuvent)\b")


def phrases_etudiant(texte: str) -> list[str]:
    return [p.strip() for p in re.split(r"[.!?;\n]+", texte) if tokens(p)]


class EspaceLSA:
    def __init__(self, textes: list[str], k: int = DIMENSIONS):
        sacs = [Counter(tokens(t)) for t in textes]
        self.vocabulaire = {t: i for i, t in enumerate(sorted(set().union(*sacs)))} if sacs else {}
        n, df = len(sacs), Counter(t for s in sacs for t in s)
        self.idf = {t: float(np.log((1 + n) / (1 + df[t])) + 1) for t in self.vocabulaire}
        self.idf_inconnu = float(np.log(1 + n) + 1)
        x = np.array([self._tfidf(s) for s in sacs]).reshape(n, len(self.vocabulaire))
        _, s, vt = np.linalg.svd(x, full_matrices=False) if x.size else (None, np.array([]), np.zeros((0, 0)))
        self.axes = vt[:min(k, int((s > 1e-9).sum()))]

    def _tfidf(self, sac: Counter) -> np.ndarray:
        v = np.zeros(len(self.vocabulaire))
        for t, tf in sac.items():
            if t in self.vocabulaire:
                v[self.vocabulaire[t]] = (1 + np.log(tf)) * self.idf[t]
        norme = np.linalg.norm(v)
        return v / norme if norme else v

    def cosinus(self, a: str, b: str) -> float:
        va, vb = (self.axes @ self._tfidf(Counter(tokens(x))) for x in (a, b))
        d = np.linalg.norm(va) * np.linalg.norm(vb)
        return float(va @ vb / d) if d > 1e-12 else 0.0

    def rappel(self, point: str, texte: str, ignorer: set[str] = frozenset()) -> float:
        """Part (pondérée par idf) des mots du point présents dans le texte."""
        mots, dits = set(tokens(point)) - set(ignorer), set(tokens(texte))
        total = sum(self.idf.get(t, self.idf_inconnu) for t in mots)
        return sum(self.idf.get(t, self.idf_inconnu) for t in mots & dits) / total if total else 0.0


def negation(texte: str) -> bool:
    return RE_NEGATION.search(sans_accents(texte)) is not None


@dataclass
class Verdict:
    point: str
    page: int
    etat: str       # couvert, contradiction, manquant
    score: float
    phrase: str     # phrase de l'étudiant la plus proche


class Feynman:
    def __init__(self, index: IndexBM25, graphe: Graphe):
        self.graphe = graphe
        self.passages = index.passages
        self.espace = EspaceLSA([ph for p in index.passages for ph in phrases(p.texte)])
        self.cours = [sans_accents(p.texte) for p in index.passages]

    def maison(self, n: Notion) -> list[Passage]:
        return [p for p in self.passages if (p.fichier, p.section) == (n.fichier, n.section)]

    def points(self, n: Notion) -> list[tuple[str, int]]:
        """Phrases d'explication les plus centrales de la section, sans doublon."""
        candidats = [(ph, p.page) for p in self.maison(n) for ph in phrases(p.texte)
                     if 5 <= len(ph.split()) <= 45 and len(set(tokens(ph))) >= 3
                     and not RE_VAGUE.search(ph) and RE_DEFINIT.search(ph)]
        ensemble = " ".join(ph for ph, _ in candidats)

        def interet(c: tuple[str, int]) -> float:
            ph = c[0]
            return (self.espace.cosinus(ph, ensemble) + 0.5 * contient(tokens(ph), n.termes)
                    + 1.0 * (ph == n.source))
        choisis: list[tuple[str, int]] = []
        for c in sorted(candidats, key=lambda c: -interet(c)):
            if len(choisis) < MAX_POINTS and all(self.espace.cosinus(c[0], x[0]) < 0.75 for x in choisis):
                choisis.append(c)
        return [c for c in candidats if c in choisis]  # ordre du cours

    def ressemblance(self, point: str, phrase: str, ignorer: set[str] = frozenset()) -> float:
        cos = max(0.0, self.espace.cosinus(point, phrase))
        return POIDS_LSA * cos + (1 - POIDS_LSA) * self.espace.rappel(point, phrase, ignorer)

    def verdict(self, point: str, page: int, dites: list[str], ignorer: set[str]) -> Verdict:
        def meilleure(blocs: list[str]) -> tuple[float, str]:
            return max(((self.ressemblance(point, b, ignorer), b) for b in blocs),
                       default=(0.0, ""), key=lambda x: x[0])
        score, phrase = meilleure(dites)
        if score < SEUIL:
            # Idée étalée sur deux phrases : en dernier recours seulement, car la
            # négation de l'une fausserait le jugement de l'autre.
            score, phrase = max((score, phrase), meilleure([f"{a} {b}" for a, b in zip(dites, dites[1:])]))
        if score < SEUIL:
            etat = "manquant"
        else:
            etat = "couvert" if negation(point) == negation(phrase) else "contradiction"
        return Verdict(point, page, etat, round(score, 3), phrase)

    def recopie(self, texte: str) -> bool:
        mots = re.findall(r"\w+", sans_accents(texte))
        source = [" ".join(re.findall(r"\w+", t)) for t in self.cours]
        return any(" ".join(mots[i:i + SUITE_RECOPIEE]) in s
                   for i in range(len(mots) - SUITE_RECOPIEE + 1) for s in source)

    def analyser(self, notion: str, texte: str, points: list[tuple[str, int]]) -> dict:
        n = self.graphe.notions[notion]
        if len(re.findall(r"\w+", texte)) < MIN_MOTS:
            raise ValueError(f"explication trop courte : au moins {MIN_MOTS} mots")
        dites, ignorer = phrases_etudiant(texte), set(n.termes)
        verdicts = [self.verdict(p, page, dites, ignorer) for p, page in points]
        couverts = sum(v.etat == "couvert" for v in verdicts)
        return {"notion": notion, "score": round(100 * couverts / len(verdicts)),
                "recopie": self.recopie(texte), "points": [self._public(v, n) for v in verdicts],
                "questions": list(dict.fromkeys(
                    self.question(v, n) for v in verdicts if v.etat != "couvert"))[:3]}

    def mots_cles(self, v: Verdict, n: Notion) -> list[str]:
        dits = set(tokens(v.phrase)) | set(n.termes)
        mots = [m.lower() for m in re.findall(r"[^\W\d_]{4,}", v.point)]
        utiles = [m for m in dict.fromkeys(mots) if tokens(m) and tokens(m)[0] not in dits]
        return sorted(utiles, key=lambda m: -self.espace.idf.get(tokens(m)[0], 0))

    def _public(self, v: Verdict, n: Notion) -> dict:
        # Le texte d'un point manquant n'est pas montré : seulement où chercher.
        return {"etat": v.etat, "page": v.page, "score": v.score, "phrase": v.phrase,
                "point": v.point if v.etat == "couvert" else "",
                "indice": "" if v.etat == "couvert" else ", ".join(self.mots_cles(v, n)[:2])}

    def question(self, v: Verdict, n: Notion) -> str:
        """Question naïve de l'élève, sur ce qui n'a pas été expliqué."""
        if v.etat == "contradiction":
            return f"Tu dis « {v.phrase} ». Tu es sûr ? Relis la page {v.page} : est-ce vrai, ou le contraire ?"
        cles = self.mots_cles(v, n)
        if not cles:
            return f"Je ne vois pas bien à quoi sert « {n.label} ». Tu as un exemple ?"
        return f"Et « {cles[0]} », quel rapport avec « {n.label} » ? Tu n'en as pas parlé."
