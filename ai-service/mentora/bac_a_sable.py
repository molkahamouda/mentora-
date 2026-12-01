"""Exécution prudente d'un petit programme Python et de ses tests (assert).

Trois protections :
1. avant d'exécuter, l'arbre syntaxique est contrôlé : pas d'import, pas d'accès aux
   fichiers, pas d'eval/exec, pas d'attribut « __x__ » ;
2. le code tourne dans un AUTRE processus Python (mode isolé -I), dans un dossier vide,
   avec une liste fermée de fonctions de base ;
3. ce processus est tué au bout de quelques secondes (boucle infinie) et sa sortie est bornée.

Ce n'est pas une sécurité parfaite (pas de limite mémoire sous Windows) : suffisant pour des
exercices de débutants sur un serveur de cours, pas pour du code hostile sur Internet.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
import warnings
from dataclasses import dataclass

DELAI = 4            # secondes pour l'ensemble des tests
SORTIE_MAX = 20_000  # caractères lus au plus

INTERDITS = {"open", "exec", "eval", "compile", "__import__", "input", "globals", "locals", "vars",
             "getattr", "setattr", "delattr", "breakpoint", "help", "exit", "quit", "memoryview", "type",
             "object", "super", "classmethod", "staticmethod", "property"}

# Exécuté dans le processus enfant : lit {code, tests} sur l'entrée standard.
LANCEUR = r"""
import builtins, json, sys
AUTORISES = %s
donnees = json.loads(sys.stdin.read())
sures = {n: getattr(builtins, n) for n in AUTORISES if hasattr(builtins, n)}
sures["print"] = lambda *a, **k: None  # pas d'affichage : la sortie reste petite
espace = {"__builtins__": sures, "__name__": "exercice"}
res = {"compile": None, "tests": []}
try:
    exec(compile(donnees["code"], "<ton code>", "exec"), espace)
except BaseException as e:
    res["compile"] = f"{type(e).__name__}: {e}"
if res["compile"] is None:
    for t in donnees["tests"]:
        try:
            exec(compile(t, "<test>", "exec"), espace)
            res["tests"].append({"ok": True})
        except AssertionError:
            res["tests"].append({"ok": False, "erreur": "résultat différent de celui attendu"})
        except BaseException as e:
            res["tests"].append({"ok": False, "erreur": f"{type(e).__name__}: {e}"[:300]})
print(json.dumps(res))
"""

AUTORISES = sorted({
    "abs", "all", "any", "bin", "bool", "chr", "dict", "divmod", "enumerate", "filter", "float", "format",
    "frozenset", "hex", "int", "isinstance", "iter", "len", "list", "map", "max", "min", "next", "oct",
    "ord", "pow", "print", "range", "repr", "reversed", "round", "set", "slice", "sorted", "str", "sum",
    "tuple", "zip", "True", "False", "None",
    "Exception", "ValueError", "TypeError", "IndexError", "KeyError", "ZeroDivisionError", "AssertionError",
    "StopIteration", "ArithmeticError", "RecursionError"})


@dataclass
class Resultat:
    refuse: str | None          # raison du refus avant exécution
    erreur: str | None          # erreur à l'exécution du code lui-même
    tests: list[dict]           # [{"ok": bool, "erreur": str}]
    delai_depasse: bool = False

    @property
    def reussi(self) -> bool:
        return not self.refuse and not self.erreur and not self.delai_depasse and bool(self.tests) \
            and all(t["ok"] for t in self.tests)


def controler(code: str) -> str | None:
    """Renvoie la raison d'un refus, ou None si le code peut être exécuté."""
    try:
        with warnings.catch_warnings():  # « \d » hors chaîne r"" : simple avertissement
            warnings.simplefilter("ignore", SyntaxWarning)
            arbre = ast.parse(code)
    except SyntaxError as e:
        return f"erreur de syntaxe ligne {e.lineno} : {e.msg}"
    for n in ast.walk(arbre):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            return "les import ne sont pas autorisés dans les exercices"
        if isinstance(n, ast.Name) and n.id in INTERDITS:
            return f"« {n.id} » n'est pas autorisé dans les exercices"
        if isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            return "les attributs « __…__ » ne sont pas autorisés"
        if isinstance(n, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await)):
            return "construction non autorisée dans les exercices"
    return None


def executer(code: str, tests: list[str], delai: float = DELAI) -> Resultat:
    raison = controler(code) or next((controler(t) for t in tests if controler(t)), None)
    if raison:
        return Resultat(raison, None, [])
    with tempfile.TemporaryDirectory() as vide:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-c", LANCEUR % AUTORISES],
                               input=json.dumps({"code": code, "tests": tests}), capture_output=True,
                               text=True, timeout=delai, cwd=vide, env={"PYTHONIOENCODING": "utf-8", "SYSTEMROOT": _racine()})
        except subprocess.TimeoutExpired:
            return Resultat(None, None, [], delai_depasse=True)
    try:
        sortie = json.loads(p.stdout[-SORTIE_MAX:].strip().splitlines()[-1])
    except (IndexError, ValueError):
        return Resultat(None, (p.stderr or "le programme s'est arrêté")[-300:], [])
    return Resultat(None, sortie["compile"], sortie["tests"])


def _racine() -> str:
    import os
    return os.environ.get("SYSTEMROOT", "")  # nécessaire à Python sous Windows
