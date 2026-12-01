"""M3 - Notions (TextRank) et graphe de prérequis, codés à la main.

Candidats : titres de section et termes définis (« Un X est ... »).
Importance : TextRank sur le graphe de co-occurrence des mots.
Prérequis : A -> B si A vient avant B dans le cours et si l'explication de B
            emploie A, ou si A est la section parente de B.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .extraction import Passage
from .pagerank import pagerank
from .texte import sans_accents, tokens

FENETRE = 4            # co-occurrence : mots distants de moins de 4
MIN_DEFINI = 3         # un terme défini doit revenir au moins 3 fois
MAX_PREREQUIS = 4
MIN_LIEN = 0.1         # force minimale : écarte les mentions anecdotiques

TITRES_EXCLUS = {"introduction", "conclusion", "exemple", "exemples", "remarque"}
RE_DEBUT = re.compile(
    r"^(qu[’']est-ce qu[’'e]\s*(une?|le|la)?\s*|notions?\s+d(e\s+|[’'])|"
    r"(les?|la|une?|des)\s+|l[’']|différents?\s+|fonctions?\s+(?=\w+\(\)))", re.I)
RE_DEFINITION = re.compile(
    r"(?:^|(?<=[.!?:]\s)|(?<=\n))(?:Une?|Les?|La|L[’'])\s*"
    r"([a-zà-ÿ-]+(?:\s(?!est\b|sont\b)[a-zà-ÿ-]+){0,2})\s+(?:est|sont|peut être défini)", re.M)
RE_APPELLE = re.compile(r"\bon appelle\s+([a-zà-ÿ-]+)")
RE_FIN = re.compile(r"\s*\([^()]{2,}\)$|\s+en\s+\w+$", re.I)  # « (slicing) », « en Python »
MOTS_CLES = {"if", "else", "elif", "for", "while", "and", "or", "not", "in", "is"}


@dataclass
class Notion:
    id: str
    label: str
    termes: list[str]          # racines servant à repérer la notion
    chapitre: str
    fichier: str
    section: str
    page: int
    source: str                # phrase du cours
    importance: float = 0.0    # TextRank, 0 à 1
    prerequis: list[str] = field(default_factory=list)


class Graphe:
    def __init__(self, notions: list[Notion]):
        self.notions = {n.id: n for n in notions}

    def ancetres(self, id_: str) -> set[str]:
        vus: set[str] = set()
        pile = list(self.notions[id_].prerequis)
        while pile:
            x = pile.pop()
            if x not in vus:
                vus.add(x)
                pile += self.notions[x].prerequis
        return vus

    def dependants(self, id_: str) -> set[str]:
        return {n for n in self.notions if id_ in self.ancetres(n)}

    def ajouter_lien(self, avant: str, apres: str) -> None:
        """Utilisé aussi par la validation du professeur : refuse tout cycle."""
        if avant == apres or apres in self.ancetres(avant):
            raise ValueError(f"cycle : {avant} -> {apres}")
        if avant not in self.notions[apres].prerequis:
            self.notions[apres].prerequis.append(avant)

    def supprimer(self, id_: str) -> None:
        del self.notions[id_]
        for n in self.notions.values():
            n.prerequis = [p for p in n.prerequis if p != id_]

    def fusionner(self, source: str, cible: str) -> None:
        """Rattache liens entrants et sortants de source à cible."""
        if source == cible:
            raise ValueError("une notion ne peut pas fusionner avec elle-même")
        for haut, bas in ((source, cible), (cible, source)):
            # Un chemin passant par une 3e notion deviendrait un cycle.
            if any(haut in self.ancetres(p) for p in self.notions[bas].prerequis if p != haut):
                raise ValueError("fusion impossible : elle créerait un cycle")
        for n in self.notions.values():
            pre = [cible if p == source else p for p in n.prerequis]
            n.prerequis = list(dict.fromkeys(p for p in pre if p != n.id))
        herite = [p for p in self.notions[source].prerequis if p != cible]
        garde = [p for p in self.notions[cible].prerequis if p != source]
        self.notions[cible].prerequis = list(dict.fromkeys(garde + herite))
        del self.notions[source]

    def reduire(self) -> None:
        """Retire A -> C quand A -> B -> C existe déjà."""
        for n in self.notions.values():
            n.prerequis = [p for p in n.prerequis
                           if not any(p in self.ancetres(q) for q in n.prerequis if q != p)]

    def niveaux(self) -> dict[str, int]:
        memo: dict[str, int] = {}

        def niveau(i: str) -> int:
            if i not in memo:
                memo[i] = 1 + max((niveau(p) for p in self.notions[i].prerequis), default=0)
            return memo[i]
        return {i: niveau(i) for i in self.notions}


def textrank(documents: list[list[str]]) -> dict[str, float]:
    """PageRank sur la co-occurrence des mots."""
    poids: dict[str, Counter] = defaultdict(Counter)
    for mots in documents:
        for i, a in enumerate(mots):
            for b in mots[i + 1:i + FENETRE]:
                if a != b:
                    poids[a][b] += 1
                    poids[b][a] += 1
    return pagerank(poids)


def nettoyer_titre(section: str) -> str:
    titre = re.sub(r"^\d+(\.\d+)*\s+", "", section).strip(" .?!:")
    titre = RE_FIN.sub("", titre) or titre
    while True:
        court = RE_DEBUT.sub("", titre, count=1).strip()
        if court == titre or not court:
            return titre
        titre = court


def numero(section: str) -> str:
    m = re.match(r"^\d+(\.\d+)*", section)
    return m.group(0) if m else ""


def contient(mots: list[str], termes: list[str]) -> bool:
    k = len(termes)
    return any(mots[i:i + k] == termes for i in range(len(mots) - k + 1))


def phrases(texte: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n", texte) if len(p.split()) >= 4]


def phrase_source(textes: list[str], termes: list[str]) -> str:
    toutes = [p for t in textes for p in phrases(t)]
    avec = [p for p in toutes if contient(tokens(p), termes)]
    definies = [p for p in avec if re.search(r"\b(est|sont|permet|consiste|renvoie|symbolis)", p)]
    return next(iter(definies or avec or toutes), "")


def extraire_notions(passages: list[Passage]) -> tuple[list[Notion], dict[str, list[Passage]]]:
    """Renvoie les notions dans l'ordre du cours et les passages de chacune."""
    sections: dict[tuple[str, str], list[Passage]] = {}
    for p in passages:
        sections.setdefault((p.fichier, p.section), []).append(p)
    titres = {(f, numero(s)): nettoyer_titre(s) for f, s in sections if numero(s)}

    notions: list[Notion] = []
    maison: dict[str, list[Passage]] = {}
    par_cle: dict[tuple[str, ...], Notion] = {}

    def ajouter(label: str, termes: list[str], ps: list[Passage]) -> None:
        cle = tuple(sorted(set(termes)))
        if cle in par_cle:  # même notion revue plus loin dans le cours
            maison[par_cle[cle].id] += [p for p in ps if p not in maison[par_cle[cle].id]]
            return
        base = "-".join(re.findall(r"[a-z0-9]+", sans_accents(label))) or "notion"
        id_, i = base, 2
        while id_ in maison:
            id_, i = f"{base}-{i}", i + 1
        n = Notion(id_, label, termes, ps[0].chapitre, ps[0].fichier, ps[0].section, ps[0].page,
                   phrase_source([p.texte for p in ps], termes))
        notions.append(n)
        maison[id_] = list(ps)
        par_cle[cle] = n

    tous = [tokens(p.texte) for p in passages]
    for (fichier, section), ps in sections.items():
        titre = nettoyer_titre(section)
        termes = tokens(titre)
        if sans_accents(titre) not in TITRES_EXCLUS and termes:
            label = titre[0].upper() + titre[1:]
            parent = titres.get((fichier, numero(section).rpartition(".")[0]))
            generique = sans_accents(titre).split()[0] in ("autres", "instructions")
            if parent and (sans_accents(titre) in MOTS_CLES or generique):
                label = f"{titre.lower()} ({parent.lower()})"
            ajouter(label, termes, ps)
        for p in ps:
            trouves = [m.group(1) for r in (RE_DEFINITION, RE_APPELLE) for m in r.finditer(p.texte)]
            for terme in trouves:
                defini = tokens(terme)
                # « Opérateur and » dans la section « And » : déjà connue.
                if termes and set(termes) <= set(defini):
                    continue
                # Le terme entier doit être un vrai terme récurrent du cours.
                if defini and sum(contient(d, defini) for d in tous) >= MIN_DEFINI:
                    ajouter(terme.capitalize(), defini, [p])
    return notions, maison


def construire(passages: list[Passage]) -> Graphe:
    notions, maison = extraire_notions(passages)
    rang = textrank([tokens(p.texte) for p in passages])
    for n in notions:
        n.importance = sum(rang.get(t, 0) for t in n.termes) / len(n.termes)
    maxi = max((n.importance for n in notions), default=0) or 1
    for n in notions:
        n.importance = round(n.importance / maxi, 3)

    graphe = Graphe(notions)
    position = {n.id: i for i, n in enumerate(notions)}
    mots = {n.id: [tokens(ph) for p in maison[n.id] for ph in phrases(p.texte)] for n in notions}
    for b in notions:
        num_b = numero(b.section)
        liens: list[tuple[float, str]] = []
        for a in notions:
            if position[a.id] >= position[b.id] or a.termes == b.termes:
                continue
            num_a = numero(a.section)
            parent = (a.fichier == b.fichier and a.section != b.section and num_a
                      and num_a == num_b.rpartition(".")[0])
            # Part des phrases de B qui emploient A, et l'inverse.
            ab = sum(contient(m, a.termes) for m in mots[b.id]) / (len(mots[b.id]) or 1)
            ba = sum(contient(m, b.termes) for m in mots[a.id]) / (len(mots[a.id]) or 1)
            if parent:
                liens.append((2.0, a.id))
            elif ab - ba >= MIN_LIEN:
                liens.append((ab - ba, a.id))
        for _, a_id in sorted(liens, reverse=True)[:MAX_PREREQUIS]:
            graphe.ajouter_lien(a_id, b.id)
    graphe.reduire()
    return graphe
