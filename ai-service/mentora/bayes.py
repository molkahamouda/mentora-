"""M7 - Naive Bayes multinomial, codé à la main, pour le type de question.

score(c) = ln P(c) + somme ln[(n(mot, c) + alpha) / (n(c) + alpha |V|)]
Ici « pourquoi », « comment »... sont des indices : on garde les mots vides.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .texte import sans_accents

RE = re.compile(r"[a-z_]+|\d+|[-+*/%<>=!]+|[\[\](){}]")


def traits(texte: str) -> list[str]:
    """Mots et paires de mots ; nombres et opérateurs sont regroupés."""
    mots = []
    for m in RE.findall(sans_accents(texte)):
        mots.append("<nb>" if m.isdigit() else "<op>" if re.fullmatch(r"[-+*/%<>=!]+", m) else m)
    return mots + [f"{a} {b}" for a, b in zip(mots, mots[1:])]


class NaiveBayes:
    def __init__(self, exemples: list[tuple[str, str]], alpha: float = 0.5):
        if not exemples:
            raise ValueError("aucun exemple")
        self.alpha = alpha
        self.docs = Counter(c for _, c in exemples)
        self.comptes: dict[str, Counter] = {c: Counter() for c in self.docs}
        for texte, c in exemples:
            self.comptes[c].update(set(traits(texte)))
        self.total = {c: sum(v.values()) for c, v in self.comptes.items()}
        self.vocabulaire = set().union(*self.comptes.values())

    def probabilites(self, texte: str) -> dict[str, float]:
        connus = [t for t in set(traits(texte)) if t in self.vocabulaire]
        n, v = sum(self.docs.values()), len(self.vocabulaire)
        logs = {c: math.log(self.docs[c] / n) + sum(
            math.log((self.comptes[c][t] + self.alpha) / (self.total[c] + self.alpha * v))
            for t in connus) for c in self.docs}
        m = max(logs.values())
        bruts = {c: math.exp(x - m) for c, x in logs.items()}
        s = sum(bruts.values())
        return {c: x / s for c, x in bruts.items()}

    def predire(self, texte: str) -> str:
        p = self.probabilites(texte)
        return max(sorted(p), key=p.get)


def f1_macro(verite: list[str], predit: list[str]) -> float:
    f = []
    for c in sorted(set(verite)):
        vp = sum(a == b == c for a, b in zip(verite, predit))
        fp = sum(b == c != a for a, b in zip(verite, predit))
        fn = sum(a == c != b for a, b in zip(verite, predit))
        f.append(2 * vp / (2 * vp + fp + fn) if vp else 0.0)
    return sum(f) / len(f)


def validation_croisee(corpus: dict[str, list[str]], k: int = 5) -> tuple[float, dict]:
    """Blocs stratifiés (i modulo k). Renvoie F1 macro et matrice de confusion."""
    verite, predit = [], []
    for bloc in range(k):
        modele = NaiveBayes([(t, c) for c, ts in corpus.items()
                             for i, t in enumerate(ts) if i % k != bloc])
        for c, ts in corpus.items():
            for i, t in enumerate(ts):
                if i % k == bloc:
                    verite.append(c)
                    predit.append(modele.predire(t))
    return f1_macro(verite, predit), dict(Counter(zip(verite, predit)))
