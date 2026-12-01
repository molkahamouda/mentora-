"""Activité de DÉMONSTRATION des comptes « Démo … » (créés par le backend : python -m app.demo creer).

    python -m mentora.demo remplir [cours] [base_backend]     # réponses aux quiz et exercices de code
    python -m mentora.demo vider   [cours] [base_backend]     # retire cette activité

Sans cela, le jour de la soutenance, le tableau de classe serait masqué (moins de 5 étudiants
actifs), la vue d'ensemble vide et le suivi sans réponses. Les réponses sont datées sur les jours
de connexion de chaque profil (assidu, irrégulier, décrocheur…), avec un taux de réussite propre
à chacun. Tout passe par le vrai code (BKT, bac à sable) : seul l'historique est INVENTÉ.
"""
from __future__ import annotations

import os
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import exercices as ex_code
from .bac_a_sable import executer
from .depot import Depot
from .mesures import CORPUS

RACINE = Path(__file__).resolve().parents[1]
BACKEND = RACINE.parent / "backend" / "mentora.db"
DOMAINE = "demo.mentora.tn"
DONNEES = Path(os.environ.get("MENTORA_DATA") or RACINE / "data" / "courses")

# préfixe du nom -> (jours actifs : il y a n jours, réponses par jour actif, part de bonnes réponses,
#                   exercices de code réussis, solutions vues sans réussir)
PROFILS = {
    "Démo Amira": (range(0, 28, 1), 2, 0.85, 3, 0),
    "Démo Emna": (range(0, 28, 2), 2, 0.70, 1, 0),
    "Démo Dali": ([1, 9, 16, 24], 3, 0.45, 0, 1),
    "Démo Bilel": (range(18, 28), 2, 0.40, 0, 1),
    "Démo Chaima": ([], 0, 0.0, 0, 0),
    "Démo Farès": ([0, 1], 3, 0.60, 1, 0),
}


def comptes_demo(base: Path) -> dict[str, str]:
    """Nom -> pseudonyme des comptes de démo (le service IA ne connaît que les pseudonymes)."""
    db = sqlite3.connect(base)
    try:
        return dict(db.execute("SELECT nom, pseudonyme FROM utilisateur WHERE email LIKE ?", (f"%@{DOMAINE}",)))
    finally:
        db.close()


def profil(nom: str):
    return next((p for prefixe, p in PROFILS.items() if nom.startswith(prefixe)), None)


def remplir(cours: str, base: Path) -> None:
    depot = Depot(DONNEES, CORPUS)
    depot.exiger_publie(cours)
    comptes = comptes_demo(base)
    if not comptes:
        sys.exit("Aucun compte de démo : d'abord, côté backend, python -m app.demo creer")
    banque = depot.questions(cours, visibles=True)
    # Les mêmes questions pour tous : le tableau de classe affiche une notion dès 5 étudiants.
    communes = sorted(banque, key=lambda q: (q.difficulte, q.id))[:40]
    tronc, vues = [], set()
    for q in communes:
        if q.notion not in vues and len(tronc) < 6:
            tronc.append(q)
            vues.add(q.notion)
    exercices = ex_code.charger()
    idf = ex_code.rarete(exercices)
    g = depot.graphe(cours)
    faciles = [e for e in sorted(exercices, key=lambda e: (e["niveau"], e["id"]))
               if ex_code.notions_exercees(set(e["mots_cles"]), g, idf)][:10]
    auj = date.today()
    for nom, pseudo in sorted(comptes.items()):
        p = profil(nom)
        if p is None:
            continue
        jours, par_jour, reussite, codes_ok, solutions = p
        rng = random.Random(nom)
        e = depot.etudiant(cours, pseudo)
        if e.reponses:
            print(f"  {nom} : déjà rempli, ignoré")
            continue
        # D'abord les 6 mêmes questions pour tous (6 notions différentes), puis un ordre propre à chacun.
        reste = [q for q in communes if q not in tronc]
        questions = iter(tronc + rng.sample(reste, len(reste)))
        total = min(len(list(jours)) * par_jour, len(communes))
        justes = set(rng.sample(range(total), round(total * reussite)))  # proportion exacte du profil
        n = 0
        for j in sorted(jours, reverse=True):  # du plus ancien au plus récent
            for k in range(par_jour):
                q = next(questions, None)
                if q is None:
                    break
                bonne = next(i for i, o in enumerate(q.options) if o.correct)
                choix = bonne if n in justes else next(i for i, o in enumerate(q.options) if not o.correct)
                n += 1
                quand = datetime.combine(auj - timedelta(days=j), datetime.min.time()) + timedelta(hours=18, minutes=7 * k)
                e.repondre(q, choix, quand=quand, duree=rng.randint(15, 90))
        suivi = depot.suivi_code(cours, pseudo)
        dernier = datetime.combine(auj - timedelta(days=min(jours, default=0)), datetime.min.time()) + timedelta(hours=19)
        for ex in faciles[:codes_ok]:
            if executer(ex["solution"], ex["tests"]).reussi:  # la vraie correction, dans le bac à sable
                n = ex_code.notions_exercees(set(ex["mots_cles"]), g, idf)
                e.observer(f"code-{ex['id']}", n[0], True, quand=dernier)
                suivi["reussis"].append(ex["id"])
                suivi["tentatives"][str(ex["id"])] = rng.randint(1, 3)
        for ex in faciles[codes_ok:codes_ok + solutions]:
            n = ex_code.notions_exercees(set(ex["mots_cles"]), g, idf)
            e.observer(f"code-{ex['id']}", n[0], False, quand=dernier)
            suivi["solutions_vues"].append(ex["id"])
        depot.sauver_etudiant(cours, e)
        depot.sauver_suivi_code(cours, pseudo, suivi)
        justes = sum(r.correct for r in e.reponses if r.choix >= 0)
        quiz = sum(r.choix >= 0 for r in e.reponses)
        print(f"  {nom:<26} {quiz:>3} réponses ({justes} justes), {len(suivi['reussis'])} exercice(s) réussi(s)")


def vider(cours: str, base: Path) -> None:
    depot = Depot(DONNEES, CORPUS)
    pseudos = list(comptes_demo(base).values())
    with depot._cours(cours) as c:
        for table in ("reponse", "maitrise", "exercice_code", "session_revision", "preference", "session_tuteur"):
            c.executemany(f"DELETE FROM {table} WHERE cours=? AND etudiant=?", [(cours, p) for p in pseudos])
    print(f"Activité de {len(pseudos)} compte(s) de démo retirée du cours « {cours} »")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("remplir", "vider"):
        sys.exit(__doc__)
    cours_id = sys.argv[2] if len(sys.argv) > 2 else "python"
    base_backend = Path(sys.argv[3]) if len(sys.argv) > 3 else BACKEND
    (remplir if sys.argv[1] == "remplir" else vider)(cours_id, base_backend)
