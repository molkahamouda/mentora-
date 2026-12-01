import json
from contextlib import contextmanager

import pytest
from app.db import Live
from app.main import creer_app
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_backend import Monde

O = {"origin": "http://testserver"}


@pytest.fixture
def m():
    """Comme un vrai serveur : une seule boucle d'événements pour tous les clients."""
    monde = Monde()
    with TestClient(monde.app) as principal:
        def client():
            c = TestClient(monde.app)
            c.portal = principal.portal
            return c
        monde.client = client
        yield monde


@contextmanager
def ws(client, cours="python", entetes=O):
    with client.websocket_connect(f"/api/live/{cours}", headers=entetes) as w:
        yield w


def lire(w, type_, n=30):
    for _ in range(n):
        x = w.receive_json()
        if x["type"] == type_:
            return x
    raise AssertionError(type_)


def test_acces_refuse(m):
    e, p = m.etudiant(), m.compte("professeur")
    autre, admin = m.compte("professeur", "p2@x.tn"), m.compte("admin")
    cas = [(m.client(), "python", O), (autre, "python", O), (admin, "python", O), (e, "inconnu", O),
           (e, "python", {"origin": "http://mechant.tn"}), (e, "python", {}), (p, "python", {"origin": "null"})]
    for c, cours, h in cas:
        with pytest.raises(WebSocketDisconnect), ws(c, cours, h) as w:
            w.receive_json()


def test_seul_le_professeur_demarre(m):
    with ws(m.etudiant()) as e:
        assert e.receive_json()["type"] == "aucun"
        e.send_json({"type": "demarrer", "titre": "x"})
        assert e.receive_json()["type"] == "aucun"
    assert not m.app.state.salles


def test_parcours_complet(m):
    p, e = m.compte("professeur"), m.etudiant()
    assert e.get("/api/cours/python/live").json() == {"en_cours": False, "titre": None}
    with ws(p) as wp:
        lire(wp, "aucun")
        wp.send_json({"type": "demarrer", "titre": "Les listes"})
        assert lire(wp, "etat")["titre"] == "Les listes"
        assert e.get("/api/cours/python/live").json()["en_cours"]
        assert "Live en cours" in e.get("/api/notifications").json()[0]["texte"]
        with ws(e) as we:
            etat = lire(we, "etat")
            assert "questions" not in etat and "eleves" not in etat
            pid = lire(wp, "arrivee")["pid"]
            assert lire(wp, "presence")["connectes"] == 1
            # mise en relation WebRTC dans les deux sens
            wp.send_json({"type": "signal", "vers": pid, "data": {"sdp": 1}})
            assert lire(we, "signal")["data"] == {"sdp": 1}
            we.send_json({"type": "signal", "data": {"sdp": 2}})
            assert lire(wp, "signal") == {"type": "signal", "de": pid, "data": {"sdp": 2}}
            # point, question
            wp.send_json({"type": "point", "texte": "Une liste est mutable"})
            assert lire(we, "point")["point"]["texte"] == "Une liste est mutable"
            we.send_json({"type": "question", "texte": "Pourquoi ?"})
            q = lire(wp, "question")
            assert q["question"]["texte"] == "Pourquoi ?" and "e@x.tn" not in json.dumps(q) and set(q["question"]) == {"t", "texte"}
            lire(we, "question_recue")
            # mini-question : la bonne réponse reste cachée tant qu'elle est ouverte
            wp.send_json({"type": "mini", "texte": "2+2 ?", "options": ["3", "4"], "bonne": 1})
            mini = lire(we, "mini")["mini"]
            assert "bonne" not in mini and "comptes" not in mini
            we.send_json({"type": "repondre", "id": 1, "choix": 0})
            assert lire(we, "mini")["mini"]["mon_choix"] == 0
            we.send_json({"type": "repondre", "id": 1, "choix": 1})
            assert "déjà" in lire(we, "erreur")["texte"]
            wp.send_json({"type": "fermer_mini"})
            mini = lire(we, "mini")["mini"]
            assert mini["bonne"] == 1 and mini["comptes"] == [1, 0]
            # un étudiant ne peut pas agir en professeur
            for t in ("point", "mini", "terminer", "fermer_mini"):
                we.send_json({"type": t, "texte": "x"})
                assert lire(we, "erreur")["texte"] == "action inconnue"
            wp.send_json({"type": "terminer"})
            lire(we, "fin")
            lire(wp, "fin")
    assert not m.app.state.salles
    live = e.get("/api/cours/python/lives").json()[0]
    assert live["participants"] == 1 and live["points"][0]["texte"] == "Une liste est mutable"
    assert live["minis"][0]["comptes"] == [1, 0] and live["resume"]
    assert "e@x.tn" not in json.dumps(live)


def test_entrees_invalides(m):
    with ws(m.compte("professeur")) as w:
        lire(w, "aucun")
        for x in ("", "x" * 200, None, 5):
            w.send_json({"type": "demarrer", "titre": x})
            lire(w, "erreur")
        w.send_json({"type": "demarrer", "titre": "ok"})
        lire(w, "etat")
        for mini in ({"options": ["a"]}, {"options": ["a", "a"], "bonne": 0}, {"options": ["a", "b"], "bonne": 2},
                     {"options": ["a", "b"], "bonne": True}, {"options": 5, "bonne": 0}, {}):
            w.send_json({"type": "mini", "texte": "t", **mini})
            lire(w, "erreur")
        for brut in ("pas du json", "[]", "5"):
            w.send_text(brut)
            lire(w, "erreur")
        w.send_json({"type": "demarrer", "titre": "bis"})
        assert "déjà" in lire(w, "erreur")["texte"]
        w.send_text("x" * 70000)
        with pytest.raises(WebSocketDisconnect):
            lire(w, "jamais")


def test_debit_limite(m):
    with ws(m.etudiant()) as w, pytest.raises(WebSocketDisconnect):
        for _ in range(200):
            w.send_json({"type": "x"})
        lire(w, "jamais", 400)


def test_professeur_revient_et_remplace(m):
    p, e = m.compte("professeur"), m.etudiant()
    with ws(e) as we:
        lire(we, "aucun")
        with ws(p) as w1:
            lire(w1, "aucun")
            w1.send_json({"type": "demarrer", "titre": "t"})
            lire(w1, "etat")
            we.send_json({"type": "rejoindre"})  # connecté avant le début
            lire(we, "etat")
            with ws(p) as w2:
                lire(w1, "remplace")
                assert len(lire(w2, "etat")["eleves"]) == 1
                w2.send_json({"type": "point", "texte": "gardé"})
                lire(we, "point")
        lire(we, "prof_absent")
        with ws(p) as w3:
            assert lire(w3, "etat")["points"][0]["texte"] == "gardé"


def test_panne_ia_garde_le_live(m):
    p = m.compte("professeur")
    with ws(p) as w:
        lire(w, "aucun")
        w.send_json({"type": "demarrer", "titre": "t"})
        lire(w, "etat")
        w.send_json({"type": "point", "texte": "point"})
        lire(w, "point")
        m.panne = True
        w.send_json({"type": "terminer"})
        lire(w, "fin")
    live = p.get("/api/cours/python/lives").json()[0]
    assert live["points"] and live["resume"] == []


def test_live_interrompu_clos_au_redemarrage(m):
    with m.base.begin() as db:
        db.add(Live(cours_id="python", titre="coupé", points=[{"t": 1, "texte": "x"}]))
    creer_app(m.base, None)
    assert m.compte("professeur").get("/api/cours/python/lives").json()[0]["titre"] == "coupé"


def test_lives_reserves_au_cours(m):
    assert m.compte("professeur", "autre@x.tn").get("/api/cours/python/lives").status_code == 200
    assert m.compte("professeur", "p2@x.tn").get("/api/cours/python/lives").status_code == 403
    assert m.compte("admin").get("/api/cours/python/live").status_code == 403
