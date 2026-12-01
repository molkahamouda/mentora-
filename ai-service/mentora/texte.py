"""Normalisation des mots, identique pour le cours et pour les questions."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from nltk.stem.snowball import FrenchStemmer

_stemmer = FrenchStemmer()

# Écrite à la main, sans accents. Volontairement absents : « non », « or »,
# « if », « for », « in », « is »... qui ont un sens dans un cours Python.
MOTS_VIDES = set("""
a afin ai ainsi alors apres au aucun aussi autre autres aux avant avec avoir
avons bien c ca car ce ceci cela celle celles celui ces cet cette ceux chaque
ci comme comment d dans de depuis des deux doit donc dont du elle elles en
encore entre est et etait etc etre eu eux faire fait faut ici il ils j je
jusqu l la le les leur leurs lors lorsqu lorsque lui m ma mais me meme mes moi
mon n ne ni nos notre nous on ont ou par parce pas permet peut peuvent plus
pour pourquoi puis qu quand que quel quelle quelles quels quelque quelques qui
quoi s sa sans se sera ses si soit son sont sous sur t ta te tel telle tels
tes toi ton tous tout toute toutes tres tu un une utilise utiliser utilisent
vers voici vos votre vous y
""".split())

RE_TOKEN = re.compile(r"[a-z_][a-z0-9_]*|\d+|==|!=|<=|>=|[-+*/%]=|//|\*\*")


def sans_accents(texte: str) -> str:
    texte = texte.lower().replace("œ", "oe").replace("’", "'")
    return "".join(c for c in unicodedata.normalize("NFD", texte)
                   if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=20_000)
def racine(mot: str) -> str:
    # Sans accents, Snowball ne relie plus « mutabilité » et « mutable ».
    mot = re.sub(r"([ai])bilites?$", r"\1ble", mot)
    return _stemmer.stem(mot) if mot.isalpha() else mot


def tokens(texte: str) -> list[str]:
    """« Les opérateurs logiques » -> racines sans accents ni mots vides."""
    return [racine(m) for m in RE_TOKEN.findall(sans_accents(texte))
            if m not in MOTS_VIDES]
