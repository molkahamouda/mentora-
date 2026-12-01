import sqlite3
from datetime import datetime

import pytest
from mentora.depot import Depot, Introuvable
from mentora.etudiant import Etudiant
from mentora.extraction import Passage
from mentora.mesures import CORPUS, mesurer_reelles
from mentora.notions import Graphe, Notion
from mentora.planning import Session
from mentora.questions import Option, Question


def notion(i, pre=()):
    return Notion(i, i, [i], "c", "f.pdf", "1 x", 1, "src", 0.5, list(pre))


def question(i, n):
    return Question(i, "sortie", n, 1, "é ?", "x", [Option("v", True)] + [Option(x, False, "E", "ex") for x in "abc"], "f.pdf", 1)


PASSAGES = [Passage("f#1", "f.pdf", "c", "1 x", 1, 1, "texte", "code", [{"code": "1", "sortie": "", "page": 1, "n": "[1]:"}])]


@pytest.fixture
def depot(tmp_path):
    d = Depot(tmp_path, CORPUS)
    d._ecrire_cours("py", PASSAGES, Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b", "a"])]),
                    [question("q1", "a"), question("q2", "b")], {"b": [["point un", 3], ["point deux", 4]]}, True, False)
    return d


def test_aller_retour(depot, tmp_path):
    d = Depot(tmp_path, CORPUS)  # nouvelle ouverture du même fichier
    assert d.index("py").passages == PASSAGES
    assert list(d.graphe("py").notions) == ["a", "b", "c"] and d.graphe("py").notions["c"].prerequis == ["b", "a"]
    assert d.questions("py") == [question("q1", "a"), question("q2", "b")]
    assert d.points("py") == {"b": [["point un", 3], ["point deux", 4]]} and d.etat("py") == {"publie": True, "modifie": False}


def test_etudiant_plan_preferences(depot):
    e = Etudiant("x")
    e.repondre(question("q1", "a"), 1, duree=3.5)
    e.repondre(question("q1", "a"), 0)
    depot.sauver_etudiant("py", e)
    assert depot.etudiant("py", "x") == e and [y.id for y in depot.etudiants("py")] == ["x"]
    s = [Session(datetime(2026, 12, 1, 18), 12, "a", "revision", True)]
    depot.sauver_plan("py", "x", s)
    depot.sauver_preferences("py", "x", {"examen": "é"})
    assert depot.plan("py", "x") == s and depot.preferences("py", "x") == {"examen": "é"}
    assert depot.plan("py", "y") == [] and depot.preferences("py", "y") is None
    for f in (depot.etudiant, depot.plan, depot.preferences, depot.session_tuteur):
        with pytest.raises(ValueError):
            f("py", "a' OR 1=1 --")


def test_cours_inconnu(depot):
    with pytest.raises(Introuvable):
        depot.graphe("zzz")
    with pytest.raises(ValueError):
        depot.graphe("../py")
    for mauvais in ("../x", "", "a/b"):
        with pytest.raises(ValueError):
            depot.etudiant("py", mauvais)


def test_transaction_annulee_en_entier(depot, monkeypatch):
    """Une panne au milieu d'une suppression ne laisse rien à moitié fait."""
    def panne(*a):
        raise RuntimeError("panne")
    monkeypatch.setattr(depot, "_sauver_points", panne)
    with pytest.raises(RuntimeError):
        depot.supprimer("py", "b")
    assert "b" in depot.graphe("py").notions and len(depot.questions("py")) == 2


def test_cles_etrangeres(depot):
    with pytest.raises(sqlite3.IntegrityError):
        depot._sauver_questions("py", [question("q", "notion-inexistante")])
    assert len(depot.questions("py")) == 2
    with pytest.raises(sqlite3.IntegrityError), depot.base.transaction() as c:
        c.execute("UPDATE maitrise SET p=2")
        c.execute("INSERT INTO maitrise VALUES ('py','x','a',1.5,0)")


def test_supprimer_et_fusionner(depot):
    depot.fusionner("py", "b", "a")
    assert {q.notion for q in depot.questions("py")} == {"a"} and list(depot.points("py")) == ["a"]
    depot.supprimer("py", "a")
    assert depot.questions("py") == [] and depot.points("py") == {}




def test_mesures_reelles(depot):
    vide = mesurer_reelles(depot, "py")
    assert vide["reponses"] == 0 and vide["auc_bkt"] is None and vide["acceptees_sans_changement"] is None
    qs = [question(f"q{i}", "a") for i in range(4)]
    for id_, justes in (("bon", (1, 1, 1)), ("faible", (0, 0, 0))):
        e = Etudiant(id_)
        for q, juste in zip(qs, justes, strict=False):
            e.repondre(q, 0 if juste else 1)
        e.repondre(qs[0], 0)  # déjà vue : ne compte pas
        depot.sauver_etudiant("py", e)
    depot.modifier_question("py", "q1", "validée", None)
    depot.modifier_question("py", "q2", "rejetée", None)
    m = mesurer_reelles(depot, "py")
    assert m["reponses"] == 6 and m["predictions"] == 4 and m["auc_bkt"] == 1
    assert m["acceptees_sans_changement"] == 0.5 and m["rejetees"] == 1
