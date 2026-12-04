import json
from datetime import timedelta

import httpx
import pytest
from app.db import Appel, Audit, Cours, SessionWeb, Utilisateur, maintenant, ouvrir_base
from app.main import COOKIE, creer_app
from app.securite import Limiteur, hacher, verifier
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

MDP = "motdepasse-solide"


class Monde:
    def __init__(self):
        self.appels, self.publie, self.panne, self.statut = [], True, False, 200
        self.base = ouvrir_base("sqlite://")

        def ia(req: httpx.Request) -> httpx.Response:
            if self.panne:
                raise httpx.ConnectError("arrêté")
            self.appels.append(req)
            if req.url.path.endswith("/resume"):
                return httpx.Response(self.statut, json=[{"texte": "r", "source": None}])
            if req.url.path.endswith("/risques"):
                etudiants = json.loads(req.content)["etudiants"]
                return httpx.Response(self.statut, json={x["id"]: {
                    "niveau": "a_risque" if not x["connexions"] else "ok", "probabilite": 0.9 if not x["connexions"] else 0.2,
                    "raisons": ["aucune activité ces derniers jours"] if not x["connexions"] else [],
                    "jours_actifs": len(x["connexions"]), "reponses": 0, "derniere_activite": None} for x in etudiants})
            if req.url.path.endswith("/heatmap"):
                ids = json.loads(req.content)["etudiants"]
                case = {"p": 0.2, "niveau": "fragile", "reponses": 2, "erreurs": [], "prerequis_fragiles": []}
                return httpx.Response(self.statut, json={
                    "notions": [{"id": "a", "label": "A", "chapitre": "c", "prerequis": []}],
                    "classe": {"a": {**case, "evalues": len(ids), "fragiles": len(ids), "prerequis_faibles": []}},
                    "etudiants": {x: {"a": case} for x in ids},
                    "groupes": {"assez": True, "k": 1, "silhouette": 0.5, "sans_reponse": [],
                                "profils": {x: {"maitrise": 0.2} for x in ids},
                                "groupes": [{"nom": "En difficulté", "membres": ids, "centre": {}, "conseil": "c"}]}})
            if req.url.path == "/datasets":
                return httpx.Response(self.statut, json={"oulad": {"source": "OULAD"}, "mbpp": None})
            if req.url.path.endswith("/questions"):
                return httpx.Response(self.statut, json=[{"id": "q1", "enonce": "E ?", "code": ""}])
            etats = {"brouillon": 1, "validée": 2, "modifiée": 0, "rejetée": 1}
            corps = {"publie": self.publie, "chemin": req.url.path, "notions": 3, "fichiers": ["a.pdf"], "questions": etats}
            if req.url.path.endswith("/publication"):
                self.publie = corps["publie"] = json.loads(req.content or b'{"publie": true}')["publie"]
            return httpx.Response(self.statut, json=corps)
        self.app = creer_app(self.base, httpx.Client(transport=httpx.MockTransport(ia), base_url="http://ia",
                                                     headers={"X-Service-Key": "cle"}))

    def client(self):
        return TestClient(self.app)

    def compte(self, role, email=None):
        email = email or f"{role}@x.tn"
        with self.base.begin() as db:
            u = Utilisateur(email=email, nom=role, mot_de_passe=hacher(MDP), role=role)
            db.add(u)
            db.flush()
            if role == "professeur" and db.get(Cours, "python").professeur_id is None:
                db.get(Cours, "python").professeur_id = u.id
        c = self.client()
        assert c.post("/api/connexion", json={"email": email, "mot_de_passe": MDP}).status_code == 200
        return c

    def etudiant(self, email="e@x.tn"):
        c = self.client()
        assert c.post("/api/inscription", json={"email": email, "nom": "Élève", "mot_de_passe": MDP}).status_code == 201
        assert c.post("/api/cours/python/inscription").status_code == 201
        self.appels.clear()
        return c


@pytest.fixture
def m():
    return Monde()


def test_mots_de_passe():
    h = hacher(MDP)
    assert MDP not in h and h != hacher(MDP) and verifier(MDP, h) and not verifier("autre", h)


def test_inscription_toujours_etudiant(m):
    c = m.client()
    r = c.post("/api/inscription", json={"email": " A@X.tn ", "nom": "Ali", "mot_de_passe": MDP, "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "etudiant" and r.json()["email"] == "a@x.tn"
    assert "mot_de_passe" not in r.text and c.get("/api/moi").json()["nom"] == "Ali"
    assert m.client().post("/api/inscription", json={"email": "a@x.tn", "nom": "Bob", "mot_de_passe": MDP}).status_code == 409
    for faux in ({"email": "pas-un-mail"}, {"mot_de_passe": "court"}, {"nom": " "}):
        corps = {"email": "b@x.tn", "nom": "Bob", "mot_de_passe": MDP, **faux}
        assert m.client().post("/api/inscription", json=corps).status_code == 422


def test_cookie_et_deconnexion(m):
    c = m.client()
    r = c.post("/api/inscription", json={"email": "e@x.tn", "nom": "Eve", "mot_de_passe": MDP})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    jeton = c.cookies[COOKIE]
    with m.base() as db:  # la base ne contient pas le jeton lui-même
        assert jeton not in [s.empreinte for s in db.scalars(select(SessionWeb))]
    assert c.post("/api/deconnexion").status_code == 200
    c.cookies.set(COOKIE, jeton)
    assert c.get("/api/moi").status_code == 401


def test_session_expiree(m):
    c = m.etudiant()
    with m.base.begin() as db:
        db.execute(update(SessionWeb).values(expire_le=maintenant() - timedelta(seconds=1)))
    assert c.get("/api/moi").status_code == 401


def test_connexion_limitee(m):
    m.etudiant()
    c = m.client()
    for _ in range(5):
        assert c.post("/api/connexion", json={"email": "e@x.tn", "mot_de_passe": "faux"}).status_code == 401
    assert c.post("/api/connexion", json={"email": "e@x.tn", "mot_de_passe": MDP}).status_code == 429


def test_limiteur_oublie():
    li = Limiteur(1, fenetre=0)
    li.echec("a")
    assert not li.bloque("a") and li.echecs == {}


def test_changement_mot_de_passe_ferme_les_sessions(m):
    a, b = m.etudiant(), m.client()
    b.post("/api/connexion", json={"email": "e@x.tn", "mot_de_passe": MDP})
    assert a.put("/api/moi/mot-de-passe", json={"actuel": "faux", "nouveau": "nouveau-mdp-1"}).status_code == 422
    assert a.put("/api/moi/mot-de-passe", json={"actuel": MDP, "nouveau": "nouveau-mdp-1"}).status_code == 200
    assert a.get("/api/moi").status_code == 200 and b.get("/api/moi").status_code == 401


def test_csrf(m):
    c = m.etudiant()
    for h in ({"origin": "http://mechant.tn"}, {"sec-fetch-site": "cross-site"}, {"origin": "null"}):
        assert c.post("/api/deconnexion", headers=h).status_code == 403
    assert c.post("/api/deconnexion", headers={"origin": "http://testserver"}).status_code == 200


def test_anonyme_refuse(m):
    for ch in ("/api/moi", "/api/admin/utilisateurs", "/api/courses/python/graph"):
        assert m.client().get(ch).status_code == 401
    assert m.client().post("/api/courses/python/import", content=b"x").status_code == 401 and not m.appels


def test_pseudonyme_seul_transmis(m):
    c = m.etudiant("secret@x.tn")
    assert c.get("/api/courses/python/etudiants/moi/maitrise").status_code == 200
    req = m.appels[-1]
    with m.base() as db:
        p = db.scalar(select(Utilisateur.pseudonyme))
    assert req.url.path == f"/courses/python/etudiants/{p}/maitrise" and req.headers["x-service-key"] == "cle"
    assert "secret" not in str(req.url) + str(req.headers) and "cookie" not in req.headers


def test_etudiant_ne_voit_que_lui(m):
    c = m.etudiant()
    for ch in ("etudiants/autre/maitrise", "etudiants/moi/../autre/maitrise", "etudiants/moi%2f..%2fautre/maitrise",
               "etudiants/moi/maitrise/x"):
        assert c.get("/api/courses/python/" + ch).status_code == 404, ch
    assert not m.appels


@pytest.mark.parametrize("methode,chemin", [
    ("GET", ""), ("GET", "/questions"), ("GET", "/class-stats"), ("POST", "/import"), ("PUT", "/publication"),
    ("DELETE", "/notions/a"), ("PATCH", "/questions/q"), ("POST", "/questions/valider-brouillons"),
    ("GET", "/notions/a/points"), ("PUT", "/notions/a/points"), ("POST", "/liens"), ("DELETE", "/liens/a/b"),
    ("PATCH", "/notions/a"), ("POST", "/notions/a/fusion")])
def test_routes_professeur_interdites_aux_autres(m, methode, chemin):
    for c in (m.etudiant(), m.compte("admin")):
        assert c.request(methode, "/api/courses/python" + chemin).status_code == 403
    assert not m.appels
    assert m.compte("professeur").request(methode, "/api/courses/python" + chemin).status_code == 200


def test_professeur_sans_donnees_individuelles_ni_autre_cours(m):
    p, autre = m.compte("professeur"), m.compte("professeur", "autre@x.tn")
    assert p.get("/api/courses/python/etudiants/moi/maitrise").status_code == 403
    assert autre.get("/api/courses/python/class-stats").status_code == 403
    assert p.get("/api/courses/inconnu/graph").status_code == 403 and not m.appels


def test_graphe_cache_avant_publication(m):
    m.publie = False
    assert m.etudiant().get("/api/courses/python/graph").status_code == 409
    assert m.compte("professeur").get("/api/courses/python/graph").status_code == 200


def test_parametres_et_corps_transmis(m):
    c = m.etudiant()
    c.get("/api/courses/python/etudiants/moi/question-suivante?notion=a&pirate=1")
    assert dict(m.appels[-1].url.params) == {"notion": "a"}
    c.post("/api/courses/python/etudiants/moi/reponses", json={"choix": 1})
    assert json.loads(m.appels[-1].content) == {"choix": 1}


def test_ia_en_panne_ou_cle_fausse(m):
    c = m.etudiant()
    m.panne = True
    assert c.get("/api/courses/python/feynman").status_code == 503
    m.panne, m.statut = False, 401
    assert c.get("/api/courses/python/feynman").status_code == 503  # et non 401 : pas de déconnexion
    m.statut = 422
    assert c.get("/api/courses/python/feynman").status_code == 422


def test_admin(m):
    a, e = m.compte("admin"), m.etudiant()
    assert e.get("/api/admin/utilisateurs").status_code == 403
    r = a.post("/api/admin/utilisateurs", json={"email": "p@x.tn", "nom": "Prof", "role": "professeur"})
    mdp, pid = r.json()["mot_de_passe_provisoire"], r.json()["id"]
    p = m.client()
    assert p.post("/api/connexion", json={"email": "p@x.tn", "mot_de_passe": mdp}).status_code == 200
    ids = {u["email"]: u["id"] for u in a.get("/api/admin/utilisateurs").json()}
    u = "/api/admin/cours/python/professeur"
    assert a.put(u, json={"professeur_id": ids["e@x.tn"]}).status_code == 422
    assert a.put(u, json={"professeur_id": pid}).status_code == 200
    assert p.get("/api/courses/python/class-stats").status_code == 200
    assert a.patch(f"/api/admin/utilisateurs/{pid}", json={"role": "etudiant"}).status_code == 409
    moi = ids["admin@x.tn"]
    assert a.patch(f"/api/admin/utilisateurs/{moi}", json={"role": "etudiant"}).status_code == 409
    assert a.patch(f"/api/admin/utilisateurs/{ids['e@x.tn']}", json={"actif": False}).status_code == 200
    assert e.get("/api/moi").status_code == 401
    nouveau = a.post(f"/api/admin/utilisateurs/{pid}/mot-de-passe").json()["mot_de_passe_provisoire"]
    assert p.get("/api/moi").status_code == 401 and nouveau != mdp
    assert a.get("/api/admin/cours").json()[0]["inscrits"] == 0  # compte désactivé
    with m.base() as db:
        assert db.scalars(select(Audit)).all() and mdp not in str([x.action for x in db.scalars(select(Audit))])


def test_plusieurs_cours(m):
    p, e = m.compte("professeur"), m.etudiant()
    r = p.post("/api/cours", json={"nom": "Bases de données", "examen": "2026-12-20T09:00", "etablissement": "EPI"})
    assert r.status_code == 201 and r.json()["id"] == "bases-de-donnees"
    assert p.post("/api/cours", json={"nom": "Bases de donnees"}).json()["id"] == "bases-de-donnees-2"
    assert {c["id"] for c in p.get("/api/cours").json()} == {"python", "bases-de-donnees", "bases-de-donnees-2"}
    assert [c["id"] for c in e.get("/api/cours").json()] == ["python"]
    u = "/api/courses/bases-de-donnees/etudiants/moi/maitrise"
    assert e.get(u).status_code == 403
    assert "bases-de-donnees" in {c["id"] for c in e.get("/api/cours/catalogue").json()}
    assert e.post("/api/cours/bases-de-donnees/inscription").status_code == 201 and e.get(u).status_code == 200
    assert e.delete("/api/cours/bases-de-donnees/inscription").status_code == 200 and e.get(u).status_code == 403
    corps = {"nom": "BDD", "inscription_ouverte": False}
    assert p.put("/api/cours/bases-de-donnees", json=corps).json()["nom"] == "BDD"
    assert e.post("/api/cours/bases-de-donnees/inscription").status_code == 409
    assert e.put("/api/cours/python", json=corps).status_code == 403 and e.post("/api/cours", json=corps).status_code == 403
    assert m.compte("professeur", "p2@x.tn").put("/api/cours/python", json=corps).status_code == 403
    m.publie = False
    assert e.get("/api/cours/catalogue").json() == []


def test_archive_ferme_le_cours(m):
    a, e = m.compte("admin"), m.etudiant()
    assert a.patch("/api/admin/cours/python", json={"archive": True}).status_code == 200
    assert e.get("/api/cours").json() == [] and e.get("/api/courses/python/graph").status_code == 403
    assert e.patch("/api/admin/cours/python", json={"archive": False}).status_code == 403
    a.patch("/api/admin/cours/python", json={"archive": False})
    assert e.get("/api/courses/python/graph").status_code == 200


def test_signalement_complet(m):
    p, e, a = m.compte("professeur"), m.etudiant(), m.compte("admin")
    u, corps = "/api/cours/python/signalements", {"question": "q1", "motif": "Réponse fausse"}
    assert e.post(u, json={**corps, "question": "zzz"}).status_code == 404
    assert e.post(u, json={**corps, "question": "../x"}).status_code == 422
    assert e.post(u, json=corps).status_code == 201 and e.post(u, json=corps).status_code == 409
    assert "signalée" in p.get("/api/notifications").json()[0]["texte"]
    vus = p.get("/api/signalements")
    assert vus.json()[0]["motif"] == "Réponse fausse" and "e@x.tn" not in vus.text and "auteur" not in vus.text
    assert e.get("/api/signalements").status_code == 403 and len(a.get("/api/signalements").json()) == 1
    s = f"/api/signalements/{vus.json()[0]['id']}"
    autre = m.compte("professeur", "p2@x.tn")
    assert autre.get("/api/signalements").json() == [] and autre.patch(s, json={"decision": "masquer"}).status_code == 404
    m.appels.clear()
    assert p.patch(s, json={"decision": "masquer"}).json()["etat"] == "masquée"
    assert m.appels[-1].method == "PATCH" and json.loads(m.appels[-1].content) == {"etat": "rejetée"}
    assert p.patch(s, json={"decision": "conserver"}).status_code == 409
    assert "masquée" in e.get("/api/notifications").json()[0]["texte"]
    e.post("/api/notifications/lues")
    assert all(n["lue"] for n in e.get("/api/notifications").json())
    assert p.get("/api/notifications").json()[0]["lue"] is False


def test_publication_notifie_une_fois(m):
    m.publie = False
    p, e = m.compte("professeur"), m.etudiant()
    for _ in range(2):
        assert p.put("/api/courses/python/publication", json={"publie": True}).status_code == 200
    assert len(e.get("/api/notifications").json()) == 1


def test_statistiques_reelles(m):
    a, e = m.compte("admin"), m.etudiant()
    e.get("/api/courses/python/etudiants/moi/maitrise")
    e.get("/api/courses/python/search?q=x")
    s = a.get("/api/admin/statistiques?jours=7").json()
    assert s["comptes"] == {"admin": 1, "etudiant": 1} and s["actifs"] == 2
    assert {x["moteur"]: x["appels"] for x in s["moteurs"]} == {"BKT": 1, "BM25": 1}
    assert len(s["activite"]) == 8 and s["activite"][-1]["utilisateurs"] == 2
    assert s["ia"] == {"pdf": 1, "notions": 3, "questions": 4, "rejetees": 1, "publies": 1}
    assert e.get("/api/admin/statistiques").status_code == 403
    assert a.get("/api/admin/statistiques?jours=9").status_code == 422
    with m.base() as db:
        assert len(db.scalars(select(Appel)).all()) == 2


def test_mise_a_niveau_d_une_ancienne_base(tmp_path):
    import sqlite3
    f = tmp_path / "v1.db"
    c = sqlite3.connect(f)
    c.execute("CREATE TABLE cours (id VARCHAR(64) PRIMARY KEY, nom VARCHAR(120) NOT NULL, professeur_id INTEGER, inscription_ouverte BOOLEAN NOT NULL)")
    c.execute("INSERT INTO cours VALUES ('python', 'Ancien', NULL, 1)")
    c.commit()
    c.close()
    with ouvrir_base(f"sqlite:///{f.as_posix()}")() as db:
        x = db.get(Cours, "python")
        assert (x.nom, x.etablissement, x.examen, x.archive) == ("Ancien", "", None, False)


def test_api_inconnue(m):
    assert m.client().get("/api/nimporte").status_code == 404
    assert m.client().get("/openapi.json").status_code == 404


def test_risques_noms_pour_le_prof_pseudonymes_pour_l_ia(m):
    prof = m.compte("professeur")
    e = m.etudiant()                               # connecté aujourd'hui
    m.etudiant("absent@x.tn")
    with m.base.begin() as db:                     # « absent » : aucune connexion enregistrée
        from app.db import Presence
        absent = db.scalar(select(Utilisateur).where(Utilisateur.email == "absent@x.tn"))
        db.query(Presence).filter(Presence.utilisateur_id == absent.id).delete()
        pseudos = {u.pseudonyme for u in db.scalars(select(Utilisateur).where(Utilisateur.role == "etudiant"))}
    m.appels.clear()
    r = prof.get("/api/cours/python/risques")
    assert r.status_code == 200
    lignes = r.json()["etudiants"]
    assert [x["niveau"] for x in lignes] == ["a_risque", "ok"]       # le plus à risque en premier
    assert lignes[0]["raisons"] == ["aucune activité ces derniers jours"]
    envoye = m.appels[-1].content.decode()
    assert all(p in envoye for p in pseudos) and "Élève" not in envoye and "@x.tn" not in envoye
    with m.base.begin() as db:
        assert db.scalar(select(Appel.moteur).order_by(Appel.id.desc())) == "Risque"
    # l'étudiant ne voit que lui, sans probabilité ; les autres rôles et cours sont refusés
    moi = e.get("/api/cours/python/mon-risque").json()
    assert moi == {"niveau": "ok", "raisons": []}
    assert e.get("/api/cours/python/risques").status_code == 403
    assert m.compte("professeur", "autre@x.tn").get("/api/cours/python/risques").status_code == 403
    m.panne = True
    assert prof.get("/api/cours/python/risques").status_code == 503


def test_heatmap_noms_pour_le_prof_pseudonymes_pour_l_ia(m):
    prof = m.compte("professeur")
    e = m.etudiant()
    with m.base.begin() as db:
        pseudo = db.scalar(select(Utilisateur.pseudonyme).where(Utilisateur.role == "etudiant"))
    r = prof.get("/api/cours/python/heatmap")
    assert r.status_code == 200
    d = r.json()
    assert d["etudiants"] == [{"nom": "Élève", "cases": {"a": {"p": 0.2, "niveau": "fragile", "reponses": 2,
                                                               "erreurs": [], "prerequis_fragiles": []}},
                               "groupe": "En difficulté", "profil": {"maitrise": 0.2}}]
    assert d["groupes"]["groupes"][0]["membres"] == ["Élève"] and pseudo not in r.text
    envoye = m.appels[-1].content.decode()
    assert pseudo in envoye and "Élève" not in envoye and "@x.tn" not in envoye
    with m.base.begin() as db:
        assert db.scalar(select(Appel.moteur).order_by(Appel.id.desc())) == "Heatmap"
    assert e.get("/api/cours/python/heatmap").status_code == 403
    assert m.compte("professeur", "autre@x.tn").get("/api/cours/python/heatmap").status_code == 403
    m.panne = True
    assert prof.get("/api/cours/python/heatmap").status_code == 503


def test_exercices_de_code_python_seulement(m):
    prof = m.compte("professeur")
    e = m.etudiant()
    assert e.get("/api/courses/python/etudiants/moi/exercice", params={"nouveau": "true", "x": "1"}).status_code == 200
    appel = m.appels[-1]
    assert "/etudiants/" in appel.url.path and "/moi/" not in appel.url.path      # pseudonyme
    assert appel.url.params.get("nouveau") == "true" and "x" not in appel.url.params
    assert e.post("/api/courses/python/etudiants/moi/exercice/12/verifier", json={"code": "x"}).status_code == 200
    assert e.post("/api/courses/python/etudiants/moi/exercice/abc/verifier", json={}).status_code == 404
    assert prof.get("/api/courses/python/etudiants/moi/exercice").status_code == 403
    with m.base.begin() as db:
        assert db.scalar(select(Appel.moteur).order_by(Appel.id.desc())) == "Exercices"
    # un cours « autre » : pas d'exercices de code
    c = prof.put("/api/cours/python", json={"nom": "Programmation Python", "langage": "autre"}).json()
    assert c["langage"] == "autre"
    assert e.get("/api/courses/python/etudiants/moi/exercice").status_code == 409
    assert prof.put("/api/cours/python", json={"nom": "P", "langage": "cobol"}).status_code == 422
    assert prof.post("/api/cours", json={"nom": "Réseaux"}).json()["langage"] == "python"


def test_datasets_admin_seulement(m):
    admin = m.compte("admin")
    assert admin.get("/api/admin/datasets").json()["oulad"]["source"] == "OULAD"
    assert m.compte("professeur").get("/api/admin/datasets").status_code == 403
    m.panne = True
    assert admin.get("/api/admin/datasets").status_code == 503


def test_documentation_seulement_sur_demande(m):
    assert m.client().get("/api/docs").status_code == 404
    app = creer_app(m.base, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200)),
                                         base_url="http://ia"), documentation=True)
    c = TestClient(app)
    assert c.get("/api/docs").status_code == 200
    chemins = c.get("/api/openapi.json").json()["paths"]
    assert "/api/connexion" in chemins and "/api/cours/{id_}/risques" in chemins


def test_comptes_de_demo(tmp_path, monkeypatch):
    from app import demo
    from app.db import Inscription, Presence
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'demo.db').as_posix()}")
    demo.creer("python")
    with pytest.raises(SystemExit):
        demo.creer("python")                       # pas deux fois
    base = ouvrir_base(f"sqlite:///{(tmp_path / 'demo.db').as_posix()}")
    with base.begin() as db:
        comptes = list(db.scalars(select(Utilisateur).where(Utilisateur.email.like("%@demo.mentora.tn"))))
        assert len(comptes) == 6 and all(u.nom.startswith("Démo ") and u.role == "etudiant" for u in comptes)
        assert db.scalar(select(func.count()).select_from(Presence)) == 28 + 14 + 4 + 10 + 0 + 2
        assert db.scalar(select(func.count()).select_from(Inscription)) == 6
    demo.supprimer()
    with base.begin() as db:
        assert db.scalar(select(func.count()).select_from(Utilisateur)) == 0
        assert db.scalar(select(func.count()).select_from(Presence)) == 0
