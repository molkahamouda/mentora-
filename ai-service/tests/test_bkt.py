import numpy as np
import pytest
from mentora.bkt import Parametres, ajuster, auc, mise_a_jour, niveau, predictions, proba_juste
from mentora.etudiant import Etudiant, diagnostic, famille, priorites, prochaine_question
from mentora.gabarits import GABARITS
from mentora.notions import Graphe, Notion
from mentora.questions import Option, Question


def notion(i, prerequis=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(prerequis))


def question(i, n="a", difficulte=1):
    return Question(i, "sortie", n, difficulte, "?", "",
                    [Option("v", True)] + [Option(x, False, f"Indice {x}") for x in "xyz"], "f", 1)


@pytest.fixture
def graphe():
    return Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b"])])


def test_bkt_calcule_a_la_main():
    # P=0,34 : juste -> 0,306/0,471 ; faux -> 0,034/0,529 ; puis T=0,1.
    assert mise_a_jour(0.34, True) == pytest.approx(0.306 / 0.471 * 0.9 + 0.1)
    assert mise_a_jour(0.34, False) == pytest.approx(0.034 / 0.529 * 0.9 + 0.1)
    assert proba_juste(0.34) == pytest.approx(0.471)


def test_bkt_reste_une_probabilite():
    for juste in (True, False):
        p = 0.3
        for _ in range(200):
            p = mise_a_jour(p, juste)
            assert 0 < p <= 1


def test_parametres_refuses():
    with pytest.raises(ValueError):
        Parametres(g=0.95)
    with pytest.raises(ValueError):
        Parametres(t=0)


def test_predictions_vectorisees():
    rep = np.array([[1, 0, 1]])
    p, attendu = 0.3, []
    for x in rep[0]:
        attendu.append(proba_juste(p))
        p = mise_a_jour(p, bool(x))
    assert predictions(rep, Parametres())[0] == pytest.approx(attendu)


def test_auc():
    assert auc([0, 0, 1, 1], [1, 2, 3, 4]) == 1
    assert auc([1, 1, 0, 0], [1, 2, 3, 4]) == 0
    assert auc([0, 1, 0, 1], [5, 5, 5, 5]) == 0.5


def test_ajustement_retrouve_les_parametres():
    rng = np.random.default_rng(1)
    vrai = Parametres(0.4, 0.1, 0.2, 0.1)
    sait = rng.random(4000) < vrai.init
    rep = np.empty((4000, 8), dtype=int)
    for j in range(8):
        rep[:, j] = rng.random(4000) < np.where(sait, 1 - vrai.s, vrai.g)
        sait = sait | (rng.random(4000) < vrai.t)
    k = ajuster(rep)
    assert abs(k.init - vrai.init) <= 0.1 and abs(k.t - vrai.t) <= 0.05
    assert abs(k.g - vrai.g) <= 0.05 and abs(k.s - vrai.s) <= 0.05


def test_niveaux():
    assert [niveau(x) for x in (0.39, 0.40, 0.74, 0.75)] == [
        "fragile", "a_consolider", "a_consolider", "maitrisee"]


def test_repondre_et_question_deja_vue():
    e = Etudiant("x")
    r = e.repondre(question("q1"), 0)
    assert r["correct"] and e.p("a") == pytest.approx(mise_a_jour(0.3, True))
    avant = e.p("a")
    assert e.repondre(question("q1"), 0)["compte"] is False
    assert e.p("a") == avant
    with pytest.raises(ValueError):
        e.repondre(question("q2"), 7)
    assert len(e.reponses) == 2


def test_diagnostic(graphe):
    e = Etudiant("x")
    e.repondre(question("q1", "a"), 1)
    e.repondre(question("q2", "c"), 2)
    d = diagnostic(e, graphe, "c")
    assert d["prerequis_fragiles"] == ["a"] and d["prerequis_non_evalues"] == ["b"]
    assert d["erreurs"] == [("Indice y", 1)] and d["familles"] == [("Indices et bornes", 1)]
    assert diagnostic(e, graphe, "b")["niveau"] == "non_evaluee"


def test_priorites(graphe):
    e = Etudiant("x")
    assert [n for n, _ in priorites(e, graphe, {"a", "b", "c"})] == ["a", "b", "c"]
    e.maitrise["a"] = 0.97  # maîtrisée : disparaît malgré ses 2 dépendants
    assert [n for n, _ in priorites(e, graphe, {"a", "b", "c"})] == ["b", "c"]


def test_prochaine_question(graphe):
    e = Etudiant("x")
    banque = [question("q1", "a", 3), question("q2", "a", 1), question("q3", "b")]
    assert prochaine_question(e, graphe, banque).id == "q2"
    e.repondre(banque[1], 1)
    assert prochaine_question(e, graphe, banque).id == "q1"
    banque[0].etat = "rejetée"
    assert prochaine_question(e, graphe, banque).id == "q3"
    assert prochaine_question(e, graphe, []) is None


def test_toutes_les_erreurs_des_gabarits_ont_une_famille():
    import random
    sans = {d[1] for g in GABARITS for d in g.produire(random.Random(0))[1] if famille(d[1]) == "Autre"}
    assert not sans, sans
