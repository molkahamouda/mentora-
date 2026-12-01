"""Import et nettoyage des deux datasets publics dans une base SQLite à part.

    python -m mentora.import_datasets              # lit ../datasets/brut, écrit ../datasets/mentora_datasets.db

OULAD (Open University, 32 593 inscriptions) sert au modèle « étudiant à risque ».
MBPP (Google, 974 exercices Python) sert aux exercices de code.

Chaque étape de nettoyage écrit une ligne dans `journal_nettoyage` (lignes avant /
après, raison) : on peut montrer exactement ce qui a été retiré et pourquoi.
Bibliothèque standard seulement ; SQLite fait le regroupement des 10 millions de clics.
"""
from __future__ import annotations

import ast
import csv
import json
import sqlite3
import sys
import time
import warnings
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2] / "datasets"

SCHEMA = """
CREATE TABLE journal_nettoyage (
  ordre INTEGER PRIMARY KEY, dataset TEXT NOT NULL, table_cible TEXT NOT NULL, etape TEXT NOT NULL,
  avant INTEGER NOT NULL, apres INTEGER NOT NULL, raison TEXT NOT NULL);
CREATE TABLE oulad_cours (
  module TEXT NOT NULL, presentation TEXT NOT NULL, duree INTEGER NOT NULL,
  PRIMARY KEY (module, presentation));
CREATE TABLE oulad_etudiant (
  module TEXT NOT NULL, presentation TEXT NOT NULL, etudiant INTEGER NOT NULL,
  genre TEXT NOT NULL, region TEXT NOT NULL, education TEXT NOT NULL, imd TEXT NOT NULL, age TEXT NOT NULL,
  tentatives INTEGER NOT NULL, credits INTEGER NOT NULL, handicap INTEGER NOT NULL,
  resultat TEXT NOT NULL CHECK (resultat IN ('distinction','reussi','echec','abandon')),
  a_risque INTEGER NOT NULL CHECK (a_risque IN (0, 1)),
  date_inscription INTEGER, date_desinscription INTEGER,
  PRIMARY KEY (module, presentation, etudiant),
  FOREIGN KEY (module, presentation) REFERENCES oulad_cours(module, presentation));
CREATE TABLE oulad_evaluation (
  id INTEGER PRIMARY KEY, module TEXT NOT NULL, presentation TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('TMA','CMA','Exam')), date_limite INTEGER NOT NULL, poids REAL NOT NULL,
  FOREIGN KEY (module, presentation) REFERENCES oulad_cours(module, presentation));
CREATE TABLE oulad_remise (
  evaluation INTEGER NOT NULL REFERENCES oulad_evaluation(id), etudiant INTEGER NOT NULL,
  date_remise INTEGER NOT NULL, retard INTEGER NOT NULL, score REAL NOT NULL CHECK (score BETWEEN 0 AND 100),
  PRIMARY KEY (evaluation, etudiant));
CREATE TABLE oulad_activite (
  module TEXT NOT NULL, presentation TEXT NOT NULL, etudiant INTEGER NOT NULL, semaine INTEGER NOT NULL,
  jours INTEGER NOT NULL, clics INTEGER NOT NULL, clics_quiz INTEGER NOT NULL,
  clics_forum INTEGER NOT NULL, clics_contenu INTEGER NOT NULL,
  PRIMARY KEY (module, presentation, etudiant, semaine));
CREATE TABLE mbpp_exercice (
  id INTEGER PRIMARY KEY, enonce TEXT NOT NULL, solution TEXT NOT NULL, tests TEXT NOT NULL,
  preparation TEXT NOT NULL, lignes INTEGER NOT NULL, imports TEXT NOT NULL,
  utilise_classe INTEGER NOT NULL);
"""

RESULTATS = {"Distinction": "distinction", "Pass": "reussi", "Fail": "echec", "Withdrawn": "abandon"}

# Les 20 types de pages de la plateforme OU, ramenés à ce que Mentora sait mesurer.
QUIZ = {"quiz", "externalquiz", "questionnaire"}
FORUM = {"forumng", "oucollaborate", "ouelluminate", "ouwiki"}


class Journal:
    def __init__(self, db: sqlite3.Connection, bavard: bool):
        self.db, self.bavard = db, bavard

    def __call__(self, dataset, table, etape, avant, apres, raison):
        self.db.execute("INSERT INTO journal_nettoyage (dataset, table_cible, etape, avant, apres, raison) "
                        "VALUES (?,?,?,?,?,?)", (dataset, table, etape, avant, apres, raison))
        if self.bavard:
            nb = lambda n: f"{n:,}".replace(",", " ")
            print(f"  {table:<16} {etape:<36} {nb(avant):>10} -> {nb(apres):>10}  {raison}")


def entier(v: str) -> int | None:
    v = v.strip()
    return int(float(v)) if v not in ("", "?") else None


def lire(chemin: Path):
    with open(chemin, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


# ------------------------------------------------------------------ OULAD
def importer_oulad(db: sqlite3.Connection, dossier: Path, j: Journal) -> None:
    cours = {}
    for r in lire(dossier / "courses.csv"):
        cours[(r["code_module"], r["code_presentation"])] = int(r["module_presentation_length"])
    db.executemany("INSERT INTO oulad_cours VALUES (?,?,?)", [(m, p, d) for (m, p), d in cours.items()])
    j("OULAD", "oulad_cours", "lecture", len(cours), len(cours), "aucun nettoyage nécessaire")

    inscriptions = {}
    for r in lire(dossier / "studentRegistration.csv"):
        inscriptions[(r["code_module"], r["code_presentation"], int(r["id_student"]))] = (
            entier(r["date_registration"]), entier(r["date_unregistration"]))

    brut, vus, lignes, sans_resultat, imd_manquant = 0, set(), [], 0, 0
    for r in lire(dossier / "studentInfo.csv"):
        brut += 1
        cle = (r["code_module"], r["code_presentation"], int(r["id_student"]))
        resultat = RESULTATS.get(r["final_result"])
        if resultat is None:
            sans_resultat += 1
            continue
        if cle in vus:
            continue
        vus.add(cle)
        imd = r["imd_band"].strip() or "inconnu"
        imd_manquant += imd == "inconnu"
        if imd == "10-20":
            imd = "10-20%"
        lignes.append((*cle, r["gender"], r["region"], r["highest_education"], imd,
                       r["age_band"], int(r["num_of_prev_attempts"]), int(r["studied_credits"]),
                       int(r["disability"] == "Y"), resultat, int(resultat in ("echec", "abandon")),
                       *inscriptions.get(cle, (None, None))))
    j("OULAD", "oulad_etudiant", "lecture studentInfo.csv", brut, brut, "")
    j("OULAD", "oulad_etudiant", "retirer résultat inconnu", brut, brut - sans_resultat,
      "final_result hors Pass/Fail/Withdrawn/Distinction")
    j("OULAD", "oulad_etudiant", "retirer doublons", brut - sans_resultat, len(lignes),
      "même étudiant, même module, même session")
    j("OULAD", "oulad_etudiant", "imd_band vide -> « inconnu »", len(lignes), len(lignes),
      f"{imd_manquant} valeurs remplacées (ligne gardée)")
    j("OULAD", "oulad_etudiant", "« 10-20 » -> « 10-20% »", len(lignes), len(lignes),
      "harmoniser l'écriture de la tranche")
    db.executemany("INSERT INTO oulad_etudiant VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", lignes)
    n = len(lignes)
    j("OULAD", "oulad_etudiant", "signalé : date d'inscription vide", n, n,
      f"{sum(x[13] is None for x in lignes)} lignes (gardées)")
    j("OULAD", "oulad_etudiant", "signalé : désinscrit avant le début", n, n,
      f"{sum(x[14] is not None and x[14] <= 0 for x in lignes)} lignes, à écarter du modèle (rien à observer)")

    evaluations, sans_date = {}, 0
    for r in lire(dossier / "assessments.csv"):
        m, p = r["code_module"], r["code_presentation"]
        date = entier(r["date"])
        if date is None:  # examens finaux sans date : la fin du module
            sans_date += 1
            date = cours[(m, p)]
        evaluations[int(r["id_assessment"])] = (m, p, r["assessment_type"], date, float(r["weight"]))
    db.executemany("INSERT INTO oulad_evaluation VALUES (?,?,?,?,?,?)",
                   [(i, *v) for i, v in evaluations.items()])
    j("OULAD", "oulad_evaluation", "date vide -> fin du module", len(evaluations), len(evaluations),
      f"{sans_date} examens finaux sans date")

    brut, remises, sans_score, orphelins = 0, [], 0, 0
    for r in lire(dossier / "studentAssessment.csv"):
        brut += 1
        ev, score = int(r["id_assessment"]), r["score"].strip()
        if not score:
            sans_score += 1
            continue
        m, p, _, limite, _ = evaluations[ev]
        etu = int(r["id_student"])
        if (m, p, etu) not in vus:
            orphelins += 1
            continue
        remise = int(r["date_submitted"])
        remises.append((ev, etu, remise, max(0, remise - limite), float(score)))
    j("OULAD", "oulad_remise", "lecture studentAssessment.csv", brut, brut, "")
    j("OULAD", "oulad_remise", "retirer score vide", brut, brut - sans_score, "devoir rendu mais non noté")
    j("OULAD", "oulad_remise", "retirer étudiant inconnu", brut - sans_score, len(remises),
      "absent de studentInfo")
    j("OULAD", "oulad_remise", "calcul du retard (jours)", len(remises), len(remises),
      "date_remise - date_limite, 0 si en avance")
    db.executemany("INSERT INTO oulad_remise VALUES (?,?,?,?,?)", remises)

    importer_clics(db, dossier, vus, j)


def importer_clics(db: sqlite3.Connection, dossier: Path, vus: set, j: Journal) -> None:
    """10 millions de lignes : chargées dans une table temporaire puis regroupées par semaine en SQL."""
    categorie = {}
    for r in lire(dossier / "vle.csv"):
        t = r["activity_type"]
        categorie[int(r["id_site"])] = 1 if t in QUIZ else 2 if t in FORUM else 3
    db.execute("CREATE TEMP TABLE clic (module TEXT, presentation TEXT, etudiant INTEGER, "
               "date INTEGER, clics INTEGER, cat INTEGER)")
    parties = sorted(dossier.glob("studentVle*.csv"))
    brut = gardes = negatifs = orphelins = 0
    for partie in parties:
        paquet = []
        for r in lire(partie):
            brut += 1
            n = int(r["sum_click"])
            if n <= 0:
                negatifs += 1
                continue
            etu = int(r["id_student"])
            if (r["code_module"], r["code_presentation"], etu) not in vus:
                orphelins += 1
                continue
            paquet.append((r["code_module"], r["code_presentation"], etu, int(r["date"]), n,
                           categorie.get(int(r["id_site"]), 3)))
            if len(paquet) == 200_000:
                db.executemany("INSERT INTO clic VALUES (?,?,?,?,?,?)", paquet)
                gardes += len(paquet)
                paquet.clear()
        db.executemany("INSERT INTO clic VALUES (?,?,?,?,?,?)", paquet)
        gardes += len(paquet)
    j("OULAD", "oulad_activite", f"lecture {len(parties)} fichiers studentVle", brut, brut, "")
    j("OULAD", "oulad_activite", "retirer clics <= 0", brut, brut - negatifs, "valeur impossible")
    j("OULAD", "oulad_activite", "retirer étudiant inconnu", brut - negatifs, gardes, "absent de studentInfo")
    # (date + 700) / 7 - 100 = semaine arrondie vers le bas, même pour les jours avant le début (date < 0).
    db.execute("""
        INSERT INTO oulad_activite
        SELECT module, presentation, etudiant, (date + 700) / 7 - 100 AS semaine,
               COUNT(DISTINCT date), SUM(clics),
               SUM(CASE cat WHEN 1 THEN clics ELSE 0 END),
               SUM(CASE cat WHEN 2 THEN clics ELSE 0 END),
               SUM(CASE cat WHEN 3 THEN clics ELSE 0 END)
        FROM clic GROUP BY module, presentation, etudiant, semaine""")
    n = db.execute("SELECT COUNT(*) FROM oulad_activite").fetchone()[0]
    j("OULAD", "oulad_activite", "regrouper par étudiant et semaine", gardes, n,
      "clics, jours actifs, clics quiz / forum / contenu")
    db.execute("DROP TABLE clic")
    e = db.execute("SELECT COUNT(*) FROM oulad_etudiant").fetchone()[0]
    sans = db.execute("""SELECT COUNT(*) FROM oulad_etudiant e WHERE NOT EXISTS (SELECT 1 FROM oulad_activite a
        WHERE a.module = e.module AND a.presentation = e.presentation AND a.etudiant = e.etudiant)""").fetchone()[0]
    j("OULAD", "oulad_etudiant", "signalé : aucun clic", e, e, f"{sans} étudiants jamais connectés (gardés)")


# ------------------------------------------------------------------- MBPP
def tabs(ligne: str) -> str:
    """Tabulations d'indentation -> 4 espaces (celles dans les chaînes ne bougent pas)."""
    corps = ligne.lstrip(" \t")
    return ligne[: len(ligne) - len(corps)].replace("\t", "    ") + corps


def importer_mbpp(db: sqlite3.Connection, fichier: Path, j: Journal) -> None:
    brut, vus, lignes, invalides, sans_test = 0, set(), [], 0, 0
    with open(fichier, encoding="utf-8") as f:
        for ligne in f:
            if not ligne.strip():
                continue
            brut += 1
            x = json.loads(ligne)
            if x["task_id"] in vus:
                continue
            vus.add(x["task_id"])
            code = "\n".join(tabs(l) for l in x["code"].replace("\r\n", "\n").split("\n")).strip()
            if not x["test_list"]:
                sans_test += 1
                continue
            try:
                with warnings.catch_warnings():  # « \d » dans des regex sans r"" : accepté par Python
                    warnings.simplefilter("ignore", SyntaxWarning)
                    arbre = ast.parse(code)
            except SyntaxError:
                invalides += 1
                continue
            imports = sorted({a.name.split(".")[0] for n in ast.walk(arbre) if isinstance(n, ast.Import)
                              for a in n.names} |
                             {n.module.split(".")[0] for n in ast.walk(arbre)
                              if isinstance(n, ast.ImportFrom) and n.module})
            classe = any(isinstance(n, ast.ClassDef) for n in ast.walk(arbre))
            lignes.append((x["task_id"], " ".join(x["text"].split()), code, json.dumps(x["test_list"]),
                           x.get("test_setup_code", "").strip(), code.count("\n") + 1,
                           json.dumps(imports), int(classe)))
    j("MBPP", "mbpp_exercice", "lecture mbpp.jsonl", brut, brut, "")
    j("MBPP", "mbpp_exercice", "retirer doublons de task_id", brut, len(vus), "")
    j("MBPP", "mbpp_exercice", "retirer sans test", len(vus), len(vus) - sans_test, "impossible à corriger")
    j("MBPP", "mbpp_exercice", "retirer solution illisible", len(vus) - sans_test, len(lignes),
      "erreur de syntaxe Python 3")
    j("MBPP", "mbpp_exercice", "normaliser le code", len(lignes), len(lignes),
      "fins de ligne Windows ; tabulations d'indentation -> 4 espaces")
    n = len(lignes)
    j("MBPP", "mbpp_exercice", "signalé : utilise un module", n, n,
      f"{sum(x[6] != '[]' for x in lignes)} exercices (re, math…), tri à l'étape exercices")
    j("MBPP", "mbpp_exercice", "signalé : utilise une classe", n, n,
      f"{sum(x[7] for x in lignes)} exercices, hors programme du cours")
    db.executemany("INSERT INTO mbpp_exercice VALUES (?,?,?,?,?,?,?,?)", lignes)


def journal(dataset: str, base: Path = RACINE / "mentora_datasets.db") -> list[dict]:
    db = sqlite3.connect(base)
    try:
        return [{"table": t, "etape": e, "avant": a, "apres": p, "raison": r} for t, e, a, p, r in db.execute(
            "SELECT table_cible, etape, avant, apres, raison FROM journal_nettoyage WHERE dataset = ? ORDER BY ordre",
            (dataset,))]
    finally:
        db.close()


# ------------------------------------------------------------------ entrée
def importer(brut: Path = RACINE / "brut", sortie: Path = RACINE / "mentora_datasets.db",
             bavard: bool = False) -> Path:
    oulad, mbpp = brut / "oulad", brut / "mbpp.jsonl"
    for f in (oulad / "studentInfo.csv", mbpp):
        if not f.exists():
            raise FileNotFoundError(f"{f} introuvable : voir datasets/LISEZMOI.md")
    provisoire = sortie.with_suffix(".tmp")
    provisoire.unlink(missing_ok=True)
    db = sqlite3.connect(provisoire)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA journal_mode = OFF")
        db.execute("PRAGMA synchronous = OFF")
        db.executescript(SCHEMA)
        j = Journal(db, bavard)
        with db:
            importer_oulad(db, oulad, j)
            importer_mbpp(db, mbpp, j)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("clé étrangère cassée après import")
        db.execute("VACUUM")
    finally:
        db.close()
    provisoire.replace(sortie)  # la base n'est remplacée que si tout a réussi
    return sortie


if __name__ == "__main__":
    t = time.time()
    print("Import des datasets…")
    chemin = importer(bavard=True)
    print(f"Fini en {time.time() - t:.0f} s : {chemin} ({chemin.stat().st_size / 1e6:.0f} Mo)")
    sys.exit(0)
