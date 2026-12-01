import json

import pytest
from fastapi.testclient import TestClient
from mentora.api import creer_app
from mentora.classe import agreger, arrondi
from mentora.depot import Depot
from mentora.etudiant import Etudiant
from mentora.mesures import CORPUS, COURS
from mentora.notions import Graphe, Notion
from mentora.questions import Option, Question
from mentora.tuteur import SessionTuteur


def notion(i, pre=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(pre))


def question(i, n="a"):
    return Question(i, "sortie", n, 1, "?", "", [Option("v", True)] + [Option(x, False, f"Indice {x}") for x in "xyz"], "f", 1)


@pytest.fixture
def graphe():
    return Graphe([notion("a"), notion("b", ["a"])])


def classe(nb, choix=1, n="a"):
    es = [Etudiant(f"secret-{i}") for i in range(nb)]
    for e in es:
        e.repondre(question("q", n), choix)
    return es


def test_arrondi():
    assert [arrondi(x) for x in (0, 0.024, 0.025, 0.5, 0.98, 1)] == [0, 0, 5, 50, 100, 100]


def test_rien_sous_le_seuil(graphe):
    r = agreger(classe(4), graphe)
    assert not r["assez"] and r["actifs"] is None and r["notions"] == r["familles"] == []


def test_notion_masquee_et_erreurs_rares(graphe):
    es = classe(5) + classe(3, choix=2)
    es[0].repondre(question("q2", "b"), 1)
    r = {x["notion"]: x for x in agreger(es, graphe)["notions"]}
    assert r["b"] == {"notion": "b", "masquee": True}
    # 5 étudiants ont l'erreur x ; 3 seulement l'erreur y : elle est cachée.
    assert [x["erreur"] for x in r["a"]["erreurs"]] == ["Indice x"]
    assert r["a"]["fragiles"] == 100 and r["a"]["maitrise"] % 5 == 0


def test_aucun_identifiant_ni_texte(graphe):
    es = classe(6)
    s = {e.id: SessionTuteur(questions=[{"notion": "a", "type": "confusion"}]) for e in es}
    r = agreger(es, graphe, s)
    assert r["tuteur"] == [{"notion": "a", "type": "confusion"}]
    assert "secret" not in json.dumps(r)
    s = dict(list(s.items())[:4])
    assert agreger(es, graphe, s)["tuteur"] == []


def test_a_reprendre_ignore_les_maitrisees(graphe):
    es = classe(6)
    assert agreger(es, graphe)["a_reprendre"] == ["a"]
    for e in es:
        e.maitrise["a"] = 0.95
    assert agreger(es, graphe)["a_reprendre"] == []


def test_notion_supprimee_ignoree(graphe):
    es = classe(6)
    graphe.supprimer("a")
    assert not agreger(es, graphe)["assez"]


@pytest.mark.skipif(not list(COURS.glob("Chapitre 4*.pdf")), reason="PDF absents")
def test_api(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTORA_KEY", raising=False)
    depot = Depot(tmp_path, CORPUS)
    c = TestClient(creer_app(depot))
    f = next(COURS.glob("Chapitre 4*.pdf"))
    c.post("/courses/py/import", files=[("fichiers", (f.name, f.read_bytes(), "application/pdf"))])
    c.post("/courses/py/questions/valider-brouillons")
    c.put("/courses/py/publication", json={"publie": True})
    assert c.get("/courses/py/class-stats").json()["assez"] is False
    # Une question réelle au tuteur n'enregistre que notion et type.
    c.post("/courses/py/etudiants/vrai/tuteur", json={"texte": "Je suis Zorglub, qu'est-ce qu'un tuple ?"})
    s = depot.session_tuteur("py", "vrai")
    if s.proposition:
        c.post("/courses/py/etudiants/vrai/tuteur", json={"texte": "oui"})
        assert "Zorglub" not in str(s)
        s = depot.session_tuteur("py", "vrai")
    assert s.questions and set(s.questions[0]) == {"notion", "type"} and "Zorglub" not in str(s)
    c.put("/courses/py/notions/tuples/points", json={"points": ["Un tuple est non mutable.", "Il a des parenthèses."]})
    c.post("/courses/py/etudiants/vrai/planning", json={"examen": "2099-01-01T10:00", "disponibilites": {}})
    q = c.get("/courses/py/etudiants/vrai/question-suivante").json()["question"]["id"]
    for i in range(6):
        c.post(f"/courses/py/etudiants/eleve{i}/reponses", json={"question": q, "choix": 0})
        c.post(f"/courses/py/etudiants/eleve{i}/reponses", json={"question": q, "choix": 1})
    r = c.get("/courses/py/class-stats").json()
    assert r["assez"] and r["actifs"] == 6 and "eleve" not in json.dumps(r)
    assert depot.session_tuteur("py", "vrai").questions
