"""Exercices de code tirés du dataset MBPP (Google, 974 problèmes Python, CC BY 4.0).

    python -m mentora.exercices      # lit datasets/mentora_datasets.db, écrit data/exercices/mbpp.json

1. Filtrer : garder ce qu'un étudiant du cours peut écrire (une seule fonction, sans import,
   sans classe, sans récursion…) et dont la solution officielle passe ses propres tests.
2. Analyser le code de la solution (arbre syntaxique) : quelles constructions il utilise
   (while, liste, .split(), range…) -> des mots-clés du cours.
3. Pour un cours donné, relier chaque exercice aux notions dont TOUS les termes sont
   couverts par ces mots-clés (« Boucles while » = {boucl, whil}), classées par rareté des
   termes (comme l'IDF de BM25) : « while » est rare donc parlant, « + » est partout.

Seul le langage Python est géré : MBPP est en Python et le bac à sable exécute du Python.
"""
from __future__ import annotations

import ast
import json
import math
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from typing import TYPE_CHECKING

from .bac_a_sable import controler, executer

if TYPE_CHECKING:  # annotation seulement : pas besoin du lecteur de PDF ici
    from .notions import Graphe

BASE_DATASETS = Path(__file__).resolve().parents[2] / "datasets" / "mentora_datasets.db"
FICHIER = Path(__file__).resolve().parents[1] / "data" / "exercices" / "mbpp.json"
LIGNES_MAX = 12
# Techniques absentes du cours : refusées dans la solution (appels) ou imposées par l'énoncé (mots).
HORS_COURS_APPELS = {"map", "filter"}
HORS_COURS_ENONCE = ("lambda", "regex", "map function", "filter function", "heap", "recursion", "recursive",
                     "class ", "module", "itertools", "collections", "bitwise", "bit ")

METHODES = {
    "list": {"append", "extend", "insert", "remove", "pop", "sort", "reverse", "index", "count", "clear", "copy"},
    "chain": {"split", "join", "upper", "lower", "replace", "strip", "lstrip", "rstrip", "startswith",
              "endswith", "find", "isdigit", "isalpha", "isupper", "islower", "title", "capitalize", "swapcase",
              "isspace", "isalnum", "zfill"},
    "dictionnair": {"items", "keys", "values", "get", "setdefault", "update"},
    "ensembl": {"add", "union", "intersection", "difference", "symmetric_difference", "issubset", "issuperset",
                "discard"},
}
FONCTIONS = {"len": {"len"}, "max": {"max", "min", "sum"}, "min": {"max", "min", "sum"},
             "sum": {"max", "min", "sum"}, "range": {"rang"}, "int": {"convers", "typ"},
             "float": {"convers", "typ"}, "str": {"convers", "typ", "chain", "caracter"},
             "list": {"list"}, "tuple": {"tupl", "sequenc"}, "set": {"ensembl"}, "dict": {"dictionnair"}}


# --------------------------------------------------------------- analyse du code
def constructions(code: str) -> set[str]:
    """Mots-clés (racines des termes du cours) exercés par ce code."""
    k: set[str] = {"variabl", "affect"}
    arbre = ast.parse(code)
    # Une chaîne seulement renvoyée (« return 'Yes' ») n'exerce pas la notion de chaîne.
    renvoyees = {id(x) for r in ast.walk(arbre) if isinstance(r, ast.Return) and r.value is not None
                 for x in ([r.value.body, r.value.orelse] if isinstance(r.value, ast.IfExp) else [r.value])}
    for n in ast.walk(arbre):
        if isinstance(n, ast.While):
            k |= {"boucl", "whil", "structur", "iter"}
        elif isinstance(n, ast.For):
            k |= {"boucl", "for", "iter"}
            it = n.iter
            if isinstance(it, ast.Call) and getattr(it.func, "id", "") == "range" and any(
                    isinstance(a, ast.Call) and getattr(a.func, "id", "") == "len" for a in it.args):
                k |= {"indic"}
            if isinstance(it, ast.Call) and getattr(it.func, "attr", "") in ("items", "keys", "values"):
                k |= {"parcour", "dictionnair"}
        elif isinstance(n, ast.If):
            k |= {"if", "structur", "conditionnel", "indent"}
            if n.orelse:
                k |= {"elif"} if isinstance(n.orelse[0], ast.If) else {"else"}
        elif isinstance(n, ast.IfExp):
            k |= {"if", "else"}
        elif isinstance(n, ast.ListComp):
            k |= {"list", "comprehens"}
        elif isinstance(n, (ast.List,)):
            k |= {"list", "sequenc"}
        elif isinstance(n, ast.Tuple) and not isinstance(getattr(n, "ctx", None), ast.Store):
            k |= {"tupl", "sequenc"}
        elif isinstance(n, (ast.Dict, ast.DictComp)):
            k |= {"dictionnair"}
        elif isinstance(n, (ast.Set, ast.SetComp)):
            k |= {"ensembl"}
        elif isinstance(n, ast.Subscript):
            k |= {"tranch", "sequenc"} if isinstance(n.slice, ast.Slice) else {"indic", "sequenc"}
        elif isinstance(n, ast.Call):
            nom = getattr(n.func, "id", None)
            if nom in FONCTIONS:
                k |= FONCTIONS[nom]
            meth = getattr(n.func, "attr", None)
            for genre, noms in METHODES.items():
                if meth in noms:
                    k |= {genre, "method", "associe"} | ({"caracter"} if genre == "chain" else set())
        elif isinstance(n, ast.BoolOp):
            k |= {"oper", "booleen", "logiqu", "express", "and" if isinstance(n.op, ast.And) else "or"}
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            k |= {"oper", "booleen", "not"}
        elif isinstance(n, ast.Compare):
            k |= {"oper", "relationnel", "comparaison"}
            if any(isinstance(c, ast.Constant) and type(c.value) in (int, float) for c in [n.left, *n.comparators]):
                k |= {"valeur", "numer"}
            if any(isinstance(c, ast.Constant) and isinstance(c.value, str) for c in [n.left, *n.comparators]):
                k |= {"valeur", "non", "numer", "chain", "caracter"}
            if any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops):
                k |= {"apparten"}
            if any(isinstance(o, (ast.Is, ast.IsNot)) for o in n.ops):
                k |= {"identit"}
        elif isinstance(n, ast.AugAssign):
            k |= {"raccourc", "auto", "affect"}
        elif isinstance(n, ast.BinOp):
            k |= {"oper", "bas", "mathemat"}
            if isinstance(n.op, ast.Add) and any(isinstance(x, (ast.List, ast.ListComp)) for x in (n.left, n.right)):
                k |= {"list"}
        elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            k |= {"chain", "caracter", "declar"}
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in renvoyees:
            k |= {"chain", "caracter"}
    return k


def raison_exclusion(code: str, tests: list[str], preparation: str, enonce: str = "") -> str | None:
    """Pourquoi un exercice MBPP n'est pas adapté au cours (None = gardé)."""
    if preparation:
        return "code de préparation"
    if any(m in enonce.lower() for m in HORS_COURS_ENONCE):
        return "énoncé qui impose une technique hors cours"
    if controler(code):
        return "import ou fonction interdite"
    arbre = ast.parse(code)
    fonctions = [n for n in arbre.body if isinstance(n, ast.FunctionDef)]
    autres = [n for n in arbre.body if not isinstance(n, ast.FunctionDef)]
    if len(fonctions) != 1 or autres:
        return "plusieurs fonctions ou code hors fonction"
    f = fonctions[0]
    for n in ast.walk(f):
        if isinstance(n, ast.ClassDef):
            return "classe"
        if isinstance(n, (ast.Lambda, ast.GeneratorExp, ast.Yield, ast.Try, ast.With, ast.FunctionDef)) and n is not f:
            return "lambda, générateur, try ou fonction imbriquée"
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == f.name:
            return "récursion"
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) in HORS_COURS_APPELS:
            return "map ou filter (hors cours)"
    if len(code.splitlines()) > LIGNES_MAX:
        return f"plus de {LIGNES_MAX} lignes"
    if not all(f.name in t for t in tests):
        return "tests qui n'appellent pas la fonction"
    return None


def niveau(code: str, k: set[str]) -> int:
    lignes = len(code.splitlines())
    return 1 if lignes <= 4 and "boucl" not in k else 2 if lignes <= 8 else 3


def squelette(code: str) -> str:
    """La ligne « def … » de la solution, et un corps à compléter."""
    f = next(n for n in ast.parse(code).body if isinstance(n, ast.FunctionDef))
    return f"def {f.name}({ast.unparse(f.args)}):\n    # ton code ici\n    pass\n"


# --------------------------------------------------------------------- préparation
def preparer(base: Path = BASE_DATASETS, bavard: bool = True) -> tuple[list[dict], Counter]:
    db = sqlite3.connect(base)
    try:
        brut = db.execute("SELECT id, enonce, solution, tests, preparation FROM mbpp_exercice ORDER BY id").fetchall()
    finally:
        db.close()
    exclus: Counter = Counter()
    candidats = []
    for id_, enonce, code, tests, prep in brut:
        tests = json.loads(tests)
        r = raison_exclusion(code, tests, prep, enonce)
        if r:
            exclus[r] += 1
        else:
            candidats.append((id_, enonce, code, tests))
    with ThreadPoolExecutor(8) as pool:  # chaque exécution = un processus Python
        verdicts = list(pool.map(lambda c: executer(c[2], c[3]), candidats))
    gardes = []
    for (id_, enonce, code, tests), v in zip(candidats, verdicts):
        if not v.reussi:
            exclus["solution officielle qui échoue au bac à sable"] += 1
            continue
        k = constructions(code)
        gardes.append({"id": id_, "enonce": enonce, "squelette": squelette(code), "solution": code,
                       "tests": tests, "mots_cles": sorted(k), "niveau": niveau(code, k),
                       "lignes": len(code.splitlines())})
    if bavard:
        print(f"{len(brut)} exercices MBPP")
        for r, n in exclus.most_common():
            print(f"  - {n:>4}  {r}")
        print(f"= {len(gardes)} exercices gardés")
    return gardes, exclus


# ------------------------------------------------------------ lien avec un cours
def rarete(exercices: list[dict]) -> dict[str, float]:
    """IDF de chaque mot-clé sur l'ensemble des exercices : log(N / (1 + nb d'exercices qui l'ont))."""
    df = Counter(m for e in exercices for m in set(e["mots_cles"]))
    return {m: math.log(len(exercices) / (1 + d)) for m, d in df.items()}


def notions_exercees(mots_cles: set[str], graphe: Graphe, idf: dict[str, float]) -> list[str]:
    """Notions du cours dont tous les termes sont couverts, de la plus spécifique à la plus générale."""
    ok = [n for n in graphe.notions.values() if n.termes and set(n.termes) <= mots_cles]
    poids = {n.id: sum(max(idf.get(t, 0.0), 0.0) for t in n.termes) for n in ok}
    return [n.id for n in sorted(ok, key=lambda n: (-poids[n.id], n.id))]


def niveau_vise(p: float) -> int:
    """Maîtrise faible : exercice court ; maîtrise solide : exercice plus long."""
    return 1 if p < 0.45 else 2 if p < 0.75 else 3


def choisir(exercices: list[dict], graphe: "Graphe", idf: dict[str, float], maitrise, notion: str | None,
            priorites: list[str], exclus: set[int]) -> tuple[dict, list[str]] | None:
    """Un exercice pas encore fait, sur la notion demandée (ou la plus prioritaire qui a des exercices)."""
    liens = {e["id"]: notions_exercees(set(e["mots_cles"]), graphe, idf) for e in exercices}
    libres = [e for e in exercices if e["id"] not in exclus and liens[e["id"]]]
    if notion:
        cibles = [notion]
    else:
        cibles = [n for n in priorites if any(n in liens[e["id"]] for e in libres)]
        cibles += [liens[e["id"]][0] for e in libres]
    for n in cibles:
        sur_n = [e for e in libres if n in liens[e["id"]]]
        if sur_n:
            vise = niveau_vise(maitrise(n))
            # d'abord les exercices dont c'est la notion principale, puis le niveau visé
            e = min(sur_n, key=lambda e: (liens[e["id"]].index(n) > 0, abs(e["niveau"] - vise), e["id"]))
            return e, liens[e["id"]]
    return None


def charger(fichier: Path = FICHIER) -> list[dict]:
    try:
        return json.loads(fichier.read_text(encoding="utf-8"))["exercices"]
    except FileNotFoundError:
        return []


if __name__ == "__main__":
    from .import_datasets import journal
    gardes, exclus = preparer()
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(json.dumps({
        "source": "MBPP (Google Research), licence CC BY 4.0, https://github.com/google-research/google-research/tree/master/mbpp",
        "exclus": dict(exclus), "nettoyage": journal("MBPP", BASE_DATASETS), "exercices": gardes},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Écrit : {FICHIER}")
    sys.exit(0)
