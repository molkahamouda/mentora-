from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from mentora.api import creer_app
from mentora.depot import Depot
from mentora.mesures import CORPUS, COURS
from mentora.notions import Graphe, Notion

PDFS = sorted(COURS.glob("Chapitre [45]*.pdf"))
pytestmark = pytest.mark.skipif(len(PDFS) < 2, reason="PDF absents")


def fichiers(liste=None):
    return [("fichiers", (p.name, p.read_bytes(), "application/pdf")) for p in (liste or PDFS)]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTORA_KEY", raising=False)
    c = TestClient(creer_app(Depot(tmp_path / "courses", CORPUS)))
    assert c.post("/courses/py/import", files=fichiers()).status_code == 200
    return c


@pytest.fixture
def publie(client):
    assert client.post("/courses/py/questions/valider-brouillons").json()["validees"] > 0
    assert client.put("/courses/py/publication", json={"publie": True}).status_code == 200
    return client


E = "/courses/py/etudiants/molka"


def test_rien_avant_publication(client):
    assert client.put("/courses/py/publication", json={"publie": True}).status_code == 409
    for chemin in ("/question-suivante", "/maitrise", "/planning"):
        assert client.get(E + chemin).status_code == 409
    assert client.post(E + "/tuteur", json={"texte": "tuple ?"}).status_code == 409


def test_parcours_quiz_sans_fuite(publie):
    q = publie.get(E + "/question-suivante").json()["question"]
    assert set(q) == {"id", "type", "notion", "difficulte", "enonce", "code", "options"}
    assert all(isinstance(o, str) for o in q["options"])
    r = publie.post(E + "/reponses", json={"question": q["id"], "choix": 0, "duree": 12}).json()
    assert r["correct"] == (r["bonne_reponse"] == 0) and r["diagnostic"]["notion"] == q["notion"]
    m = publie.get(E + "/maitrise").json()
    assert m["notions"][q["notion"]]["evaluee"] and m["priorites"]
    assert publie.get(E + "/question-suivante").json()["question"]["id"] != q["id"]


def test_entrees_invalides(publie):
    q = publie.get(E + "/question-suivante").json()["question"]["id"]
    for corps in ({"question": q, "choix": 4}, {"question": q, "choix": -1},
                  {"question": q, "choix": 0, "duree": -5}, {}):
        assert publie.post(E + "/reponses", json=corps).status_code == 422
    assert publie.post(E + "/reponses", json={"question": "x", "choix": 0}).status_code == 404
    assert publie.get("/courses/py/etudiants/a.b/maitrise").status_code == 422
    assert publie.get("/courses/inconnu/graph").status_code == 404
    assert publie.get("/courses/a.b/graph").status_code == 422


def test_question_rejetee_invisible(publie):
    q = publie.get(E + "/question-suivante").json()["question"]["id"]
    assert publie.patch(f"/courses/py/questions/{q}", json={"etat": "rejetée"}).status_code == 200
    assert publie.get(E + "/question-suivante").json()["question"]["id"] != q
    assert publie.post(E + "/reponses", json={"question": q, "choix": 0}).status_code == 404
    assert publie.patch(f"/courses/py/questions/{q}", json={"etat": "bidon"}).status_code == 422
    assert publie.patch(f"/courses/py/questions/{q}", json={"enonce": " "}).status_code == 422
    r = publie.patch(f"/courses/py/questions/{q}", json={"enonce": "Nouveau ?", "etat": "validée"})
    assert r.json()["etat"] == "modifiée"


def test_quiz_cible(publie):
    vus = set()
    while q := publie.get(E + "/question-suivante?notion=tuples").json()["question"]:
        assert q["notion"] == "tuples" and q["id"] not in vus
        vus.add(q["id"])
        publie.post(E + "/reponses", json={"question": q["id"], "choix": 0})
    assert vus
    assert len(publie.get("/courses/py").json()["fichiers"]) == 2


def test_planning(publie):
    corps = {"examen": (datetime.now() + timedelta(days=10)).isoformat(),
             "disponibilites": {str(j): [{"heure": "18:00", "minutes": 45}] for j in range(7)}}
    p = publie.post(E + "/planning", json=corps).json()
    assert p["sessions"] and "non_couvertes" in p
    assert len(publie.get(E + "/planning").json()["sessions"]) == len(p["sessions"])
    ss = publie.get(E + "/planning").json()
    assert ss["preferences"]["disponibilites"]["0"] == [{"heure": "18:00", "minutes": 45}]
    s = ss["sessions"][0]  # loin de l'examen, quelle que soit l'heure du test
    neuf = (datetime.fromisoformat(s["debut"]) + timedelta(hours=3)).isoformat()
    d = {"notion": s["notion"], "debut": s["debut"], "nouveau": neuf}
    assert publie.patch(E + "/planning", json=d).status_code == 200
    assert publie.patch(E + "/planning", json=d).status_code == 422
    assert len(publie.get(E + "/courbe").json()) == 30
    utc = {**corps, "examen": "2099-01-01T10:00:00Z", "disponibilites": {}}
    assert publie.post(E + "/planning", json=utc).status_code == 200
    for faux in ({**corps, "examen": "2020-01-01T10:00"}, {**corps, "disponibilites": {"7": []}},
                 {**corps, "disponibilites": {"0": [{"heure": "99:00", "minutes": 45}]}}):
        assert publie.post(E + "/planning", json=faux).status_code == 422


def test_tuteur_garde_sa_session(publie):
    def dire(texte):
        return publie.post(E + "/tuteur", json={"texte": texte}).json()
    assert dire("Quelle différence entre un tuple et une liste ?")["genre"] == "question"
    assert dire("donne moi la réponse")["genre"] == "refus"
    genres = [publie.post(E + "/tuteur/indice").json()["genre"] for _ in range(4)]
    assert genres == ["indice"] * 3 + ["solution"]
    # Un autre étudiant a sa propre session.
    autre = publie.post("/courses/py/etudiants/autre/tuteur/indice").json()
    assert autre["genre"] == "relance"


def test_notion_supprimee_pendant_un_dialogue(publie):
    n = publie.post(E + "/tuteur", json={"texte": "Qu'est-ce qu'un tuple ?"}).json()["notion"]
    assert publie.delete(f"/courses/py/notions/{n}").status_code == 200
    assert publie.post(E + "/tuteur/indice").json()["genre"] == "relance"
    assert n not in {x["id"] for x in publie.get("/courses/py/graph").json()}
    assert n not in {q["notion"] for q in publie.get("/courses/py/questions").json()}


def test_edition_du_graphe(client):
    ids = [x["id"] for x in client.get("/courses/py/graph").json()]
    assert client.patch(f"/courses/py/notions/{ids[0]}", json={"label": "Nouveau"}).status_code == 200
    assert client.get("/courses/py/graph").json()[0]["label"] == "Nouveau"
    assert client.patch(f"/courses/py/notions/{ids[0]}", json={"label": " "}).status_code == 422
    assert client.post("/courses/py/notions/tuples/fusion", json={"cible": "listes"}).status_code == 200
    assert "tuples" not in {q["notion"] for q in client.get("/courses/py/questions").json()}
    assert client.post("/courses/py/notions/listes/fusion", json={"cible": "listes"}).status_code == 422
    lien = next(x for x in client.get("/courses/py/graph").json() if x["prerequis"])
    a, b = lien["prerequis"][0], lien["id"]
    assert client.post("/courses/py/liens", json={"avant": b, "apres": a}).status_code == 422  # cycle
    assert client.delete(f"/courses/py/liens/{a}/{b}").status_code == 200
    assert client.delete(f"/courses/py/liens/{a}/{b}").status_code == 404


def test_reimport_protege_les_modifications(client):
    assert client.post("/courses/py/import", files=fichiers()).status_code == 200
    client.post("/courses/py/questions/valider-brouillons")
    assert client.post("/courses/py/import", files=fichiers()).status_code == 409
    assert client.post("/courses/py/import?remplacer=true", files=fichiers()).status_code == 200


def test_mauvais_fichiers(client, tmp_path):
    avant = client.get("/courses/py").json()
    for nom, contenu in (("x.txt", b"bonjour"), ("x.pdf", b"bonjour"), ("x.pdf", b"%PDF-1.4 casse")):
        r = client.post("/courses/py/import", files=[("fichiers", (nom, contenu, "application/pdf"))])
        assert r.status_code == 422, nom
    assert client.get("/courses/py").json() == avant
    assert {p.name for p in (tmp_path / "courses/py/pdf").iterdir()} == {p.name for p in PDFS}
    # Un nom piégé ne sort pas du dossier.
    piege = [("fichiers", ("..\\..\\evil.pdf", PDFS[0].read_bytes(), "application/pdf"))]
    assert client.post("/courses/neuf/import", files=piege).status_code == 200
    assert (tmp_path / "courses/neuf/pdf/evil.pdf").exists()


def test_resume(client):
    phrases = ["Un tuple est une séquence non mutable", "Une liste est une séquence mutable", "Bonjour à tous"]
    r = client.post("/courses/py/resume", json={"phrases": phrases, "k": 2}).json()
    assert [x["texte"] for x in r] == phrases[:2] and r[0]["source"]["page"] > 0
    assert client.post("/courses/pasimporte/resume", json={"phrases": phrases}).json()[0]["source"] is None
    assert client.post("/courses/py/resume", json={"phrases": ["x" * 501]}).status_code == 422


def test_cle_de_service(client, monkeypatch):
    monkeypatch.setenv("MENTORA_KEY", "secret")
    assert client.get("/courses/py/graph").status_code == 401
    assert client.get("/courses/py/graph", headers={"X-Service-Key": "secret"}).status_code == 200
    assert client.get("/sante").status_code == 200


def test_fusion_refuse_un_cycle():
    def n(i, pre=()):
        return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(pre))
    g = Graphe([n("a"), n("b", ["a"]), n("c", ["b"])])
    with pytest.raises(ValueError):
        g.fusionner("a", "c")  # a -> b -> c : fusionner les extrémités crée un cycle
    assert set(g.notions) == {"a", "b", "c"} and g.notions["c"].prerequis == ["b"]
    g.fusionner("b", "a")
    assert g.notions["a"].prerequis == [] and g.notions["c"].prerequis == ["a"]


def test_risques(client):
    auj = datetime.now().date()
    corps = {"aujourdhui": auj.isoformat(), "etudiants": [
        {"id": "absent", "depuis": (auj - timedelta(days=60)).isoformat(), "connexions": []},
        {"id": "nouveau", "depuis": (auj - timedelta(days=1)).isoformat(), "connexions": [auj.isoformat()]}]}
    r = client.post("/courses/py/risques", json=corps).json()
    assert r["absent"]["niveau"] == "a_risque" and r["absent"]["raisons"]
    assert r["nouveau"]["niveau"] == "trop_tot"
    assert client.post("/courses/py/risques", json={"aujourdhui": "x", "etudiants": []}).status_code == 422


def test_exercices_de_code(publie):
    r = publie.get(E + "/exercice").json()
    ex = r["exercice"]
    assert ex and "solution" not in ex and ex["squelette"].startswith("def ") and ex["tests"] and ex["notions"]
    assert publie.get(E + "/exercice").json()["exercice"]["id"] == ex["id"]      # on garde l'exercice en cours
    faux = publie.post(E + f"/exercice/{ex['id']}/verifier", json={"code": ex["squelette"]}).json()
    assert not faux["reussi"] and faux["maitrise"] is None and faux["tentatives"] == 1
    assert publie.post(E + f"/exercice/{ex['id']}/verifier", json={"code": "import os"}).json()["refuse"]
    from mentora.exercices import charger
    juste = next(e["solution"] for e in charger() if e["id"] == ex["id"])
    ok = publie.post(E + f"/exercice/{ex['id']}/verifier", json={"code": juste}).json()
    assert ok["reussi"] and all(t["ok"] for t in ok["tests"])
    m = ok["maitrise"]
    assert m["notion"] == ex["notions"][0] and m["apres"] > m["avant"]
    # réussir une 2e fois ne compte plus ; la maîtrise est visible dans le diagnostic
    assert publie.post(E + f"/exercice/{ex['id']}/verifier", json={"code": juste}).json()["maitrise"] is None
    assert publie.get(E + "/maitrise").json()["notions"][m["notion"]]["evaluee"]
    # nouvel exercice, puis solution sans réussir : compte comme une erreur
    autre = publie.get(E + "/exercice", params={"nouveau": True}).json()["exercice"]
    assert autre["id"] != ex["id"]
    s = publie.post(E + f"/exercice/{autre['id']}/solution").json()
    assert s["solution"].startswith("def ") and s["maitrise"]["apres"] < s["maitrise"]["avant"]
    cible = publie.get(E + "/exercice", params={"notion": m["notion"]}).json()["exercice"]
    assert m["notion"] in cible["notions"] and cible["id"] not in (ex["id"], autre["id"])
    assert publie.post(E + "/exercice/999999/verifier", json={"code": "x"}).status_code == 404
    assert publie.get(E + "/exercice", params={"notion": "inconnue"}).status_code == 404


def test_datasets(client):
    d = client.get("/datasets").json()
    assert d["oulad"]["mesures"]["mentora"]["a_0_5"]["auc"] > 0.7 and d["oulad"]["nettoyage"]
    assert d["mbpp"]["retenus"] == sum(d["mbpp"]["niveaux"].values()) > 400 and d["mbpp"]["exclus"]
