"""M4 - Génération de questions à distracteurs typés.

Trois sources :
- sortie     : gabarits de code (gabarits.py), réponse obtenue par exécution ;
- erreur     : cellules du cours qui plantent, réponse lue dans la trace ;
- definition : phrase source d'une notion, terme à retrouver (tout cours).

La cause d'une erreur est le type du distracteur choisi : aucun apprentissage.
"""
from __future__ import annotations

import ast
import builtins
import random
import re
from dataclasses import dataclass

from .extraction import Passage
from .gabarits import GABARITS, executer
from .notions import Graphe, Notion
from .texte import sans_accents, tokens

ERREURS = {
    "SyntaxError": "l'écriture ne respecte pas la grammaire de Python",
    "NameError": "une variable est utilisée sans avoir été définie",
    "TypeError": "l'opération n'est pas permise pour ce type",
    "ValueError": "le type convient mais pas la valeur",
    "IndexError": "l'indice est hors des limites",
    "KeyError": "la clé n'existe pas dans le dictionnaire",
}


@dataclass
class Option:
    texte: str
    correct: bool
    erreur: str = ""       # type d'erreur, vide pour la bonne réponse
    explication: str = ""


@dataclass
class Question:
    id: str
    type: str
    notion: str
    difficulte: int
    enonce: str
    code: str
    options: list[Option]
    fichier: str
    page: int
    etat: str = "brouillon"  # validée, modifiée ou rejetée par le professeur

    def corriger(self, choix: int) -> dict:
        if not 0 <= choix < len(self.options):
            raise ValueError("option inexistante")
        o = self.options[choix]
        return {"correct": o.correct, "erreur": o.erreur, "explication": o.explication,
                "notion": self.notion}


def controler(q: Question) -> list[str]:
    """Contrôle qualité automatique ; une liste vide = question acceptable."""
    defauts = []
    textes = [" ".join(o.texte.split()) for o in q.options]
    if len(q.options) != 4:
        defauts.append("il faut 4 options")
    if sum(o.correct for o in q.options) != 1:
        defauts.append("il faut exactement une bonne réponse")
    if len(set(textes)) != len(textes):
        defauts.append("options en double")
    if any(not o.correct and not o.erreur for o in q.options):
        defauts.append("distracteur sans type d'erreur")
    if not q.enonce.strip() or any(not t for t in textes):
        defauts.append("texte vide")
    return defauts


def creer(prefixe: str, type_: str, notion: Notion, difficulte: int, enonce: str, code: str,
          bonne: str, distracteurs: list[tuple[str, str, str]], page: int, fichier: str,
          rng: random.Random) -> Question | None:
    options = [Option(bonne, True)] + [Option(t, False, e, x) for t, e, x in distracteurs]
    rng.shuffle(options)
    q = Question(prefixe, type_, notion.id, difficulte, enonce, code, options, fichier, page)
    return None if controler(q) else q


def questions_sortie(graphe: Graphe, rng: random.Random, variantes: int) -> list[Question]:
    par_termes = {frozenset(n.termes): n for n in graphe.notions.values()}
    resultat = []
    for g in GABARITS:
        notion = par_termes.get(frozenset(tokens(g.notion)))
        if notion is None:  # notion absente de ce cours
            continue
        vus: set[str] = set()
        for _ in range(variantes * 10):
            if len(vus) == variantes:
                break
            code, distracteurs = g.produire(rng)
            if code in vus:
                continue
            q = creer(f"sortie-{g.nom}-{len(vus) + 1}", "sortie", notion, g.difficulte,
                      "Qu'affiche ce programme ?", code, executer(code).strip(), distracteurs,
                      notion.page, notion.fichier, rng)
            if q:
                vus.add(code)
                resultat.append(q)
    return resultat


def autonome(code: str) -> bool:
    """Vrai si le code n'utilise aucun nom défini dans une cellule précédente."""
    try:
        arbre = ast.parse(code)
    except SyntaxError:
        return True
    noms = [n for n in ast.walk(arbre) if isinstance(n, ast.Name)]
    definis = {n.id for n in noms if isinstance(n.ctx, ast.Store)} | set(dir(builtins))
    return all(n.id in definis for n in noms)


def questions_erreur(graphe: Graphe, passages: list[Passage], rng: random.Random) -> list[Question]:
    resultat = []
    for p in passages:
        notion = next((n for n in graphe.notions.values()
                       if n.fichier == p.fichier and n.section == p.section), None)
        if notion is None:
            continue
        for c in p.cellules:
            noms = re.findall(r"^\s*(\w+Error)\b", c["sortie"], re.M)
            if not noms or noms[-1] not in ERREURS or c["code"].count("\n") > 10:
                continue
            bonne = noms[-1]
            if bonne == "SyntaxError":
                try:  # cohérence : le code extrait doit vraiment être invalide
                    ast.parse(c["code"])
                    continue
                except SyntaxError:
                    pass
            elif bonne == "NameError" or not autonome(c["code"]):
                # NameError dépend des cellules précédentes : trop ambigu.
                continue
            autres = rng.sample([e for e in ERREURS if e != bonne], 3)
            q = creer(f"erreur-{len(resultat) + 1}", "erreur", notion, 2,
                      "Ce programme du cours provoque une erreur. Laquelle ?", c["code"], bonne,
                      [(e, f"Confusion {bonne} / {e}", f"{e} : {ERREURS[e]}. {bonne} : {ERREURS[bonne]}.")
                       for e in autres], c["page"], p.fichier, rng)
            if q:
                resultat.append(q)
    return resultat


RE_MOT = re.compile(r"[\w’'-]+(?:\(\))?")


def masquer(phrase: str, termes: list[str]) -> str | None:
    """Remplace chaque occurrence du terme par « ____ » ; None si absent."""
    mots = [(m.start(), m.end(), tokens(m.group(0))) for m in RE_MOT.finditer(phrase)]
    utiles = [(d, f, t) for d, f, t in mots if t]
    k = len(termes)
    zones, i = [], 0
    while i + k <= len(utiles):
        if [x for _, _, t in utiles[i:i + k] for x in t] == termes:
            zones.append((utiles[i][0], utiles[i + k - 1][1]))
            i += k
        else:
            i += 1
    if not zones:
        return None
    for d, f in reversed(zones):
        elision = re.match(r"[ldLD][’']", phrase[d:f])
        phrase = phrase[:d + (elision.end() if elision else 0)] + "____" + phrase[f:]
    return phrase


RE_DEFINIT = re.compile(r"\b(est une?|est l|est équivalente|renvoie|consiste|agit sur|contient|vérifient|symbolis|permet de)")
RE_ANAPHORE = re.compile(r"^(ce|cet|cette|ces|il|elle|ils|elles|celle-ci|dans|par exemple|remarque|mais)\b", re.I)


def meme_mot(forme: str, label: str) -> bool:
    """Écarte les racines trop larges : « opération » n'est pas « opérateurs »."""
    a, b = re.sub(r"^\w{1,2}'", "", sans_accents(forme)), sans_accents(label)
    court = min(len(a), len(b))
    commun = next((i for i in range(court) if a[i] != b[i]), court)
    return commun >= court - 3 or commun >= 8


def questions_definition(graphe: Graphe, rng: random.Random) -> list[Question]:
    notions = list(graphe.notions.values())
    resultat = []
    for n in notions:
        if not 6 <= len(n.source.split()) <= 40 or RE_ANAPHORE.match(n.source):
            continue
        if not RE_DEFINIT.search(n.source):
            continue
        trou = masquer(n.source, n.termes)
        if trou is None or len(tokens(trou.replace("____", ""))) < 3:
            continue
        if set(tokens(trou.replace("____", ""))) & set(n.termes):
            continue  # une partie de la réponse reste visible
        formes = [m.group(0) for m in RE_MOT.finditer(n.source) if tokens(m.group(0)) == n.termes]
        if any(not meme_mot(f, n.label) for f in formes):
            continue
        mots = set(tokens(trou))
        proches = graphe.ancetres(n.id) | graphe.dependants(n.id)

        def distance(a: Notion, n: Notion = n, proches: set[str] = proches) -> tuple:
            return (a.fichier != n.fichier, a.id not in proches, abs(a.page - n.page), a.id)
        candidats = [a for a in notions if a.id != n.id
                     and not set(a.termes) <= set(n.termes)
                     and not set(n.termes) <= set(a.termes)
                     and not set(a.termes) <= mots]
        choisis = sorted(candidats, key=distance)[:3]
        q = creer(f"def-{n.id}", "definition", n, 1,
                  f"Quel terme complète cette phrase du cours ?\n« {trou} »", "", n.label,
                  [(a.label, f"Confusion avec « {a.label} »",
                    f"« {a.label} » : {a.source}") for a in choisis], n.page, n.fichier, rng)
        if q:
            resultat.append(q)
    return resultat


# Titres de diapositives qui ne sont pas des notions à apprendre.
TITRES_VIDES = {"plan", "sommaire", "references", "reference", "bibliographie", "organisation", "introduction",
                "conclusion", "objectif", "objectifs", "exemple", "exemples", "remarque", "remarques", "rappel",
                "rappels", "resume", "annexe", "questions", "exercice", "exercices", "cours"}


def titre_propre(label: str) -> bool:
    """Un vrai nom de notion : commence par une lettre, ne finit pas par « = , : - », 6 mots au plus,
    et n'est pas un titre de plan (« Plan », « Références »…)."""
    t = label.strip()
    mots = sans_accents(t.lower()).split()
    return (bool(re.match(r"[A-Za-zÀ-ÿ]", t)) and not re.search(r"[=,:;\-–(]$", t) and 1 <= len(mots) <= 6
            and mots[0].strip(":()") not in TITRES_VIDES)


def questions_description(graphe: Graphe, rng: random.Random, deja: set[str]) -> list[Question]:
    """Tout cours, même un diaporama « Titre : description » : de quelle notion parle cette phrase ?

    Pour les notions sans question « définition ». La description ne doit pas contenir le nom
    de la notion (sinon la réponse se lit), et deux notions de même description sont écartées.
    """
    notions = list(graphe.notions.values())
    par_source: dict[str, int] = {}
    for n in notions:
        par_source[n.source.strip()] = par_source.get(n.source.strip(), 0) + 1
    resultat = []
    for n in notions:
        source = n.source.strip()
        if n.id in deja or par_source[source] > 1 or not 5 <= len(source.split()) <= 40:
            continue
        if not titre_propre(n.label) or RE_ANAPHORE.match(source) or not re.match(r"[A-Za-zÀ-ÿ]", source):
            continue
        if set(tokens(source)) & set(n.termes) or sans_accents(source.lower()).startswith(sans_accents(n.label.lower())):
            continue  # la réponse se lirait dans la description
        proches = graphe.ancetres(n.id) | graphe.dependants(n.id)

        def distance(a: Notion, n: Notion = n, proches: set[str] = proches) -> tuple:
            return (a.fichier != n.fichier, a.id not in proches, abs(a.page - n.page), a.id)
        candidats = [a for a in notions if a.id != n.id and a.source.strip() != source
                     and not set(a.termes) <= set(n.termes) and not set(n.termes) <= set(a.termes)
                     and titre_propre(a.label)]
        choisis = sorted(candidats, key=distance)[:3]
        q = creer(f"desc-{n.id}", "description", n, 1,
                  f"De quelle notion parle cette phrase du cours ?\n« {source} »", "", n.label,
                  [(a.label, f"Confusion avec « {a.label} »", f"« {a.label} » : {a.source}") for a in choisis],
                  n.page, n.fichier, rng)
        if q:
            resultat.append(q)
    return resultat


def generer(graphe: Graphe, passages: list[Passage], graine: int = 2026,
            variantes: int = 2) -> list[Question]:
    rng = random.Random(graine)
    definitions = questions_definition(graphe, rng)
    deja = {q.notion for q in definitions}
    return (questions_sortie(graphe, rng, variantes) + questions_erreur(graphe, passages, rng)
            + definitions + questions_description(graphe, rng, deja))
