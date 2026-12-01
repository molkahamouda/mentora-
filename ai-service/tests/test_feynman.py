import pytest
from fastapi.testclient import TestClient
from mentora.api import creer_app
from mentora.bm25 import IndexBM25
from mentora.depot import Depot
from mentora.extraction import Passage
from mentora.feynman import EspaceLSA, Feynman, negation, phrases_etudiant
from mentora.mesures import CORPUS, COURS
from mentora.notions import construire

PASSAGES = [Passage("1", "f", "c", "1 Les listes", 1, 1,
                    "Une liste est une suite de valeurs. Une liste peut être modifiée après sa création.", ""),
            Passage("2", "f", "c", "2 Les tuples", 2, 2,
                    "Un tuple est une suite figée. Un tuple ne peut pas être modifié après sa création.", "")]
POINTS = [("Un tuple est une suite figée.", 2), ("Un tuple ne peut pas être modifié après sa création.", 2)]


@pytest.fixture
def feynman():
    return Feynman(IndexBM25(PASSAGES), construire(PASSAGES))


def test_lsa():
    e = EspaceLSA(["chat noir", "chien blanc", "chat blanc"])
    assert e.cosinus("chat noir", "chat noir") == pytest.approx(1)
    assert e.cosinus("chat", "inconnu") == 0
    assert e.rappel("chat noir", "chat noir") == pytest.approx(1)
    assert EspaceLSA([]).cosinus("a", "b") == 0


def test_negation():
    for t in ("n'est pas modifiable", "séquence non mutable", "on ne peut plus changer"):
        assert negation(t), t
    for t in ("une suite de valeurs", "il y en a plus que trois"):
        assert not negation(t), t


def test_phrases():
    assert phrases_etudiant("Un. Deux tuples ! \n\n liste") == ["Deux tuples", "liste"]


def test_couvert_manquant_contradiction(feynman):
    def etats(t):
        return [p["etat"] for p in feynman.analyser("tuples", t, POINTS)["points"]]
    assert etats("c'est une suite figée de valeurs. après sa création on ne peut pas le modifier") == ["couvert"] * 2
    assert etats("le tuple peut être modifié après sa création comme on veut")[1] == "contradiction"
    assert etats("je ne sais vraiment rien dire à propos de ce sujet") == ["manquant"] * 2


def test_point_manquant_jamais_montre(feynman):
    r = feynman.analyser("tuples", "je raconte autre chose qui parle du beau temps aujourd'hui", POINTS)
    assert r["score"] == 0 and all(p["point"] == "" for p in r["points"])
    assert all(p[0] not in str(r) for p in POINTS) and len(r["questions"]) == 2


def test_recopie_et_texte_court(feynman):
    assert feynman.analyser("tuples", "Un tuple ne peut pas être modifié après sa création.", POINTS)["recopie"]
    assert not feynman.analyser("tuples", "je dirais que le tuple reste tel quel une fois fait", POINTS)["recopie"]
    with pytest.raises(ValueError):
        feynman.analyser("tuples", "trop court", POINTS)


@pytest.mark.skipif(not list(COURS.glob("Chapitre 4*.pdf")), reason="PDF absents")
def test_api_points_puis_feynman(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTORA_KEY", raising=False)
    c = TestClient(creer_app(Depot(tmp_path, CORPUS)))
    f = next(COURS.glob("Chapitre 4*.pdf"))
    c.post("/courses/py/import", files=[("fichiers", (f.name, f.read_bytes(), "application/pdf"))])
    c.post("/courses/py/questions/valider-brouillons")
    u, e = "/courses/py/notions/tuples/points", "/courses/py/etudiants/x/feynman"
    corps = {"notion": "tuples", "texte": "un tuple est une séquence non mutable, on ne peut pas le modifier"}
    assert c.get("/courses/py/feynman").status_code == 409
    c.put("/courses/py/publication", json={"publie": True})
    r = c.get(u).json()
    assert r["valides"] == [] and len(r["proposes"]) >= 2
    assert c.get("/courses/py/feynman").json() == [] and c.post(e, json=corps).status_code == 404
    assert c.put(u, json={"points": ["un seul point clé"]}).status_code == 422
    assert c.put(u, json={"points": ["Un tuple est une séquence non mutable.", "  "]}).status_code == 422
    points = ["Un tuple est une séquence non mutable.", "Un tuple se déclare avec des parenthèses."]
    assert c.put(u, json={"points": points}).status_code == 200
    assert c.get("/courses/py/feynman").json() == ["tuples"]
    r = c.post(e, json=corps).json()
    assert [p["etat"] for p in r["points"]] == ["couvert", "manquant"] and r["score"] == 50
    assert c.post(e, json={**corps, "texte": "court"}).status_code == 422
    c.post("/courses/py/notions/tuples/fusion", json={"cible": "listes"})
    assert c.get("/courses/py/feynman").json() == ["listes"]
    assert c.put("/courses/py/notions/listes/points", json={"points": []}).status_code == 200
    assert c.get("/courses/py/feynman").json() == []
