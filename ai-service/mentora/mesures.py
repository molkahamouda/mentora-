"""Mesures de qualité de chaque moteur, pour le rapport.

    python -m mentora.mesures recherche | graphe | questions | bkt | tuteur | feynman
    python -m mentora.mesures reelles [cours]     (données des vrais utilisateurs)

Sauf « reelles », tout est recalculé à partir des PDF de data/cours et des
jeux de référence de eval/.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np

from . import feynman as module_feynman
from .bayes import NaiveBayes, f1_macro, validation_croisee
from .bkt import auc, proba_juste
from .bm25 import IndexBM25
from .depot import Depot, ordre_naturel
from .extraction import extraire_pdf
from .feynman import Feynman
from .notions import Graphe, construire
from .questions import Question, generer
from .simulation import evaluer as evaluer_simulation
from .texte import tokens
from .tuteur import Tuteur

RACINE = Path(__file__).resolve().parent.parent
COURS = RACINE / "data" / "cours"
DONNEES = RACINE / "data" / "courses"
EVAL = RACINE / "eval"
CORPUS = EVAL / "tuteur_corpus.json"


def lire(nom: str) -> dict:
    return json.loads((EVAL / nom).read_text(encoding="utf-8"))


@cache
def cours() -> tuple[IndexBM25, Graphe, list[Question]]:
    """Le cours de test, recalculé depuis les PDF (une fois par exécution)."""
    passages = [p for pdf in sorted(COURS.glob("*.pdf"), key=ordre_naturel) for p in extraire_pdf(pdf)]
    if not passages:
        sys.exit(f"Aucun PDF dans {COURS}")
    graphe = construire(passages)
    return IndexBM25(passages), graphe, generer(graphe, passages)


def creer_tuteur() -> Tuteur:
    index, graphe, banque = cours()
    return Tuteur(index, graphe, NaiveBayes([(t, c) for c, ts in lire("tuteur_corpus.json").items() for t in ts]),
                  banque)


def mesurer_recherche() -> dict:
    """Hit@k et MRR : un résultat est bon si le fichier ET la section correspondent."""
    index = cours()[0]
    questions = lire("questions.json")
    dans, hors = questions["dans_le_cours"], questions["hors_cours"]
    hit1 = hit3 = mrr = 0.0
    couv_dans = []
    for q in dans:
        res = index.chercher(q["question"], k=10)
        rang = next((i for i, r in enumerate(res, 1)
                     if r.passage.fichier.startswith(q["chapitre"])
                     and r.passage.section in q["sections"]), 0)
        hit1 += rang == 1
        hit3 += 1 <= rang <= 3
        mrr += 1 / rang if rang else 0
        couv_dans.append(res[0].couverture if res else 0.0)
        if not 1 <= rang <= 3:
            print(f"  raté (rang {rang or '-'}) : {q['question']}")
    couv_hors = [res[0].couverture if (res := index.chercher(q, k=1)) else 0.0 for q in hors]
    n = len(dans)
    bilan = {"questions": n, "hit@1": hit1 / n, "hit@3": hit3 / n, "mrr": mrr / n,
             "couverture_dans": sorted(couv_dans), "couverture_hors": sorted(couv_hors)}
    for cle, v in bilan.items():
        print(f"{cle} : {[round(x, 2) for x in v] if isinstance(v, list) else round(v, 3)}")
    return bilan


def mesurer_graphe() -> dict:
    """Comparaison à la référence manuelle.

    Une notion correspond si ses racines sont les mêmes (ordre indifférent).
    Un lien est jugé seulement si ses deux notions sont dans la référence ; il
    est correct s'il figure dans la référence, directement ou par transitivité.
    """
    ref, g = lire("notions.json"), cours()[1]
    cles = {frozenset(tokens(x)): x for x in ref["notions"]}
    vers_ref = {n.id: cles[frozenset(n.termes)] for n in g.notions.values()
                if frozenset(n.termes) in cles}
    trouvees = set(vers_ref.values())
    directs = [tuple(x) for x in ref["prerequis"]]
    fermes = set(directs)  # fermeture transitive
    while plus := {(a, d) for a, b in fermes for c, d in fermes if b == c} - fermes:
        fermes |= plus
    juges = [(vers_ref[p], vers_ref[n.id]) for n in g.notions.values() for p in n.prerequis
             if p in vers_ref and n.id in vers_ref]
    obtenus = {(vers_ref[a], vers_ref[n]) for n in vers_ref for a in g.ancetres(n) if a in vers_ref}
    bilan = {
        "notions": len(g.notions),
        "precision_notions": len(vers_ref) / len(g.notions),
        "rappel_notions": len(trouvees) / len(ref["notions"]),
        "liens_juges": len(juges),
        "precision_prerequis": sum(j in fermes for j in juges) / (len(juges) or 1),
        "rappel_prerequis": sum(d in obtenus for d in directs) / len(directs),
    }
    print("notions manquées :", sorted(set(ref["notions"]) - trouvees))
    print("notions en plus  :", [n.label for n in g.notions.values() if n.id not in vers_ref])
    print("liens faux       :", [j for j in juges if j not in fermes])
    for cle, v in bilan.items():
        print(f"{cle} : {round(v, 3)}")
    return bilan


def mesurer_questions() -> None:
    """Quantité et variété ; la qualité vient de la relecture (voir « reelles »)."""
    _, g, qs = cours()
    couvertes = {q.notion for q in qs}
    print(f"{len(qs)} questions, {dict(Counter(q.type for q in qs))}")
    print(f"{len({o.erreur for q in qs for o in q.options if o.erreur})} types d'erreur")
    print(f"notions couvertes : {len(couvertes)}/{len(g.notions)}")
    print("sans question :", ", ".join(n for n in g.notions if n not in couvertes))


def mesurer_bkt() -> None:
    r = evaluer_simulation(cours()[1])
    print("étudiants simulés ; paramètres ajustés :", r["parametres"])
    for nom, m in r["modeles"].items():
        print(f"  {nom:18} AUC {m['auc']:.3f}   RMSE {m['rmse']:.3f}")


def mesurer_tuteur() -> None:
    corpus, test, neuf = lire("tuteur_corpus.json"), lire("tuteur_test.json"), lire("tuteur_test2.json")
    f1, confusion = validation_croisee(corpus)
    print(f"Naive Bayes, validation croisée 5 blocs : F1 macro {f1:.3f}")
    print("  erreurs :", {k: v for k, v in confusion.items() if k[0] != k[1]})
    t = creer_tuteur()
    cas = [(x, c, t.modele.predire(x)) for c, xs in test["types"].items() for x in xs]
    f1 = f1_macro([c for _, c, _ in cas], [p for _, _, p in cas])
    print(f"Naive Bayes, jeu de test séparé ({len(cas)}) : F1 macro {f1:.3f}")
    print("  ratés :", [(x, p) for x, c, p in cas if p != c])

    def decision(x: str) -> str:
        r = t.trouver(x)
        return r[0] if r else "non"
    q = lire("questions.json")
    jeux = {"réglage": ([x["question"] for x in q["dans_le_cours"]], q["hors_cours"]),
            "test": ([x for xs in test["types"].values() for x in xs], test["hors_cours"]),
            "test 2, neuf": (neuf["dans_le_cours"], neuf["hors_cours"])}
    for nom, (dans, hors) in jeux.items():
        print(f"Périmètre ({nom}) : du cours {dict(Counter(map(decision, dans)))}, "
              f"hors cours {dict(Counter(map(decision, hors)))}")
        print("  refusées à tort :", [x for x in dans if decision(x) == "non"])
        print("  acceptées à tort :", [x for x in hors if decision(x) == "oui"])


def mesurer_feynman() -> None:
    donnees = lire("feynman.json")
    f = Feynman(*cours()[:2])
    retenu = (module_feynman.POIDS_LSA, module_feynman.SEUIL)
    for jeu in ("reglage", "test"):
        cas = donnees[jeu]
        print(jeu, len(cas), "cas")
        # Seuils de comparaison : les meilleurs du jeu de réglage.
        for titre, (poids, seuil) in {"retenu": retenu, "mots clés seuls": (0, 0.24), "LSA seule": (1, 0.42)}.items():
            module_feynman.POIDS_LSA, module_feynman.SEUIL = poids, seuil
            resultats = [(f.verdict(point, 1, [texte], set()), point, texte, attendu) for point, texte, attendu in cas]
            exact = sum(v.etat == a for v, _, _, a in resultats) / len(cas)
            sujet = sum((v.etat != "manquant") == (a != "manquant") for v, _, _, a in resultats) / len(cas)
            print(f"  {titre:16} verdict exact {exact:.2f}   idée abordée ou non {sujet:.2f}")
            if titre == "retenu":
                for v, point, texte, attendu in resultats:
                    if v.etat != attendu:
                        print(f"     attendu {attendu}, obtenu {v.etat} ({v.score}) : {point} <- {texte}")
        module_feynman.POIDS_LSA, module_feynman.SEUIL = retenu


def mesurer_reelles(depot: Depot, id_cours: str) -> dict:
    """Relecture du professeur, prédictions du BKT et usage du tuteur, sans simulation."""
    etats = Counter(q.etat for q in depot.questions(id_cours))
    relues = etats["validée"] + etats["modifiée"] + etats["rejetée"]
    verite, p_bkt, p_moyenne = [], [], []
    etudiants = depot.etudiants(id_cours)
    for e in etudiants:
        passe: dict[str, list[bool]] = defaultdict(list)
        for r in (r for r in e.reponses if r.compte):
            vues = passe[r.notion]
            if vues:  # à la première réponse, aucun modèle n'a d'information
                verite.append(r.correct)
                p_bkt.append(proba_juste(r.avant))
                p_moyenne.append((sum(vues) + 1) / (len(vues) + 2))
            vues.append(r.correct)
    sessions = list(depot.sessions_tuteur(id_cours).values())
    mesurable = len(set(verite)) == 2
    return {
        "questions_relues": relues,
        "acceptees_sans_changement": etats["validée"] / relues if relues else None,
        "modifiees": etats["modifiée"], "rejetees": etats["rejetée"], "a_relire": etats["brouillon"],
        "etudiants": len(etudiants),
        "reponses": sum(r.compte for e in etudiants for r in e.reponses),
        "predictions": len(verite),
        "auc_bkt": auc(np.array(verite), np.array(p_bkt)) if mesurable else None,
        "auc_moyenne_passee": auc(np.array(verite), np.array(p_moyenne)) if mesurable else None,
        "etudiants_tuteur": len(sessions),
        "questions_tuteur": sum(len(s.questions) for s in sessions),
        "refus_anti_triche": sum(len(s.journal) for s in sessions),
    }


def afficher_reelles(id_cours: str = "python") -> None:
    for cle, v in mesurer_reelles(Depot(DONNEES, CORPUS), id_cours).items():
        print(f"{cle} : {'pas assez de données' if v is None else round(v, 3)}")
    print("Attention : « Accepter les restantes » compte aussi comme accepté, et sous 100 prédictions l'AUC est fragile.")


COMMANDES = {"recherche": mesurer_recherche, "graphe": mesurer_graphe, "questions": mesurer_questions,
             "bkt": mesurer_bkt, "tuteur": mesurer_tuteur, "feynman": mesurer_feynman, "reelles": afficher_reelles}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDES:
        sys.exit(__doc__)
    COMMANDES[sys.argv[1]](*(sys.argv[2:3] if sys.argv[1] == "reelles" else []))
