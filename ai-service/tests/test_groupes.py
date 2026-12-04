from datetime import date, datetime, timedelta

import numpy as np
from mentora.etudiant import Etudiant
from mentora.groupes import kmeans, nommer, profil, regrouper, silhouette
from mentora.notions import Graphe, Notion
from mentora.questions import Option, Question

AUJ = date(2026, 12, 2)


def notion(i, pre=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(pre))


def question(i, n):
    return Question(i, "sortie", n, 1, "?", "", [Option("v", True)] + [Option(x, False, f"err {x}") for x in "xyz"], "f", 1)


GRAPHE = Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b"])])


def etudiant(id_, juste, il_y_a=0, par_notion=4):
    """juste : part de bonnes réponses ; il_y_a : jours depuis la dernière activité."""
    e = Etudiant(id_)
    quand = datetime.combine(AUJ - timedelta(days=il_y_a), datetime.min.time())
    for n in "abc":
        for k in range(par_notion):
            e.repondre(question(f"{n}{k}", n), 0 if k < juste * par_notion else 1, quand=quand)
    return e


def test_kmeans_retrouve_deux_nuages():
    rng = np.random.default_rng(0)
    X = np.vstack([rng.normal(0, 0.1, (10, 2)), rng.normal(5, 0.1, (10, 2))])
    etiquettes, centres, _ = kmeans(X, 2)
    assert len(set(etiquettes[:10])) == 1 and len(set(etiquettes[10:])) == 1
    assert etiquettes[0] != etiquettes[10]
    assert silhouette(X, etiquettes) > 0.9


def test_profil():
    p = profil(etudiant("x", 0.0), GRAPHE, AUJ)
    assert p["fragiles"] == 1 and abs(p["prerequis"] - 2 / 3) < 1e-9 and p["couverture"] == 1 and p["inactivite"] == 0
    assert profil(Etudiant("vide"), GRAPHE, AUJ) is None


def test_noms():
    base = {"maitrise": 0.5, "fragiles": 0.3, "prerequis": 0.0, "couverture": 1, "activite": 0.5, "inactivite": 0}
    assert nommer({**base, "inactivite": 0.8}) == "Décrocheurs"
    assert nommer({**base, "maitrise": 0.9, "fragiles": 0.0}) == "À l’aise"
    assert nommer({**base, "prerequis": 0.8}) == "Bloqués par les prérequis"
    assert nommer({**base, "maitrise": 0.3}) == "En difficulté"
    assert nommer(base) == "En progression"


def test_regrouper_classe():
    es = [etudiant(f"fort{i}", 1.0) for i in range(3)] + \
         [etudiant(f"parti{i}", 0.5, il_y_a=25) for i in range(3)] + [Etudiant("jamais")]
    r = regrouper(es, GRAPHE, AUJ)
    assert r["assez"] and r["sans_reponse"] == ["jamais"]
    par_membre = {m: g["nom"] for g in r["groupes"] for m in g["membres"]}
    assert all(par_membre[f"fort{i}"] == "À l’aise" for i in range(3))
    assert all(par_membre[f"parti{i}"] == "Décrocheurs" for i in range(3))
    assert all(g["conseil"] for g in r["groupes"])


def test_trop_peu_d_etudiants():
    r = regrouper([etudiant("a", 1.0), etudiant("b", 0.0)], GRAPHE, AUJ)
    assert not r["assez"] and r["groupes"] == []
