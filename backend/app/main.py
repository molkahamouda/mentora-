"""Backend Mentora : comptes, rôles, et passerelle vers le service IA.

Le navigateur ne parle jamais au service IA. Chaque appel est autorisé par une
liste fermée (ROUTES_IA) ; « moi » est remplacé par le pseudonyme du compte.
"""
import os
import re
import secrets
import time
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from . import gestion, live
from .db import Appel, Audit, Cours, Inscription, Presence, SessionWeb, Utilisateur, maintenant, ouvrir_base
from .securite import LEURRE, Limiteur, empreinte, hacher, nouveau_jeton, verifier

RACINE = Path(__file__).resolve().parent.parent
COOKIE = "mentora_session"
DUREE = timedelta(hours=12)
CORPS_MAX = 52 * 1024 * 1024

Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
MotDePasse = Annotated[str, Field(min_length=10, max_length=128)]
Role = Literal["etudiant", "professeur", "admin"]

ID = r"[A-Za-z0-9_-]{1,120}"
# (méthode, chemin après /courses/{cours}, rôles). Tout le reste est refusé.
ROUTES_IA = [(m, re.compile(c), r) for m, c, r in [
    ("GET", r"/graph", {"etudiant", "professeur"}),
    ("GET", r"/search", {"etudiant", "professeur"}),
    ("GET", r"/feynman", {"etudiant"}),
    ("GET", r"/etudiants/moi/(question-suivante|maitrise|planning|courbe)", {"etudiant"}),
    ("POST", r"/etudiants/moi/(reponses|planning|feynman|tuteur|tuteur/indice)", {"etudiant"}),
    ("PATCH", r"/etudiants/moi/planning", {"etudiant"}),
    ("GET", r"/etudiants/moi/exercice", {"etudiant"}),
    ("POST", r"/etudiants/moi/exercice/\d{1,6}/(verifier|solution)", {"etudiant"}),
    ("GET", r"", {"professeur"}),
    ("POST", r"/import", {"professeur"}),
    ("PATCH", rf"/notions/{ID}", {"professeur"}),
    ("DELETE", rf"/notions/{ID}", {"professeur"}),
    ("POST", rf"/notions/{ID}/fusion", {"professeur"}),
    ("GET", rf"/notions/{ID}/points", {"professeur"}),
    ("PUT", rf"/notions/{ID}/points", {"professeur"}),
    ("POST", r"/liens", {"professeur"}),
    ("DELETE", rf"/liens/{ID}/{ID}", {"professeur"}),
    ("GET", r"/questions", {"professeur"}),
    ("PATCH", rf"/questions/{ID}", {"professeur"}),
    ("POST", r"/questions/valider-brouillons", {"professeur"}),
    ("PUT", r"/publication", {"professeur"}),
    ("GET", r"/class-stats", {"professeur"}),
]]
PARAMETRES_IA = {"remplacer", "notion", "q", "k", "etat", "nouveau"}


class Connexion(BaseModel):
    email: Email
    mot_de_passe: Annotated[str, Field(max_length=128)]


class NouveauCompte(BaseModel):
    email: Email
    nom: Nom
    mot_de_passe: MotDePasse


class CompteAdmin(BaseModel):
    email: Email
    nom: Nom
    role: Role


class ModifCompte(BaseModel):
    role: Role | None = None
    actif: bool | None = None


class ChangementMotDePasse(BaseModel):
    actuel: Annotated[str, Field(max_length=128)]
    nouveau: MotDePasse


class ProfesseurCours(BaseModel):
    professeur_id: int | None


def public(u: Utilisateur) -> dict:
    return {"id": u.id, "email": u.email, "nom": u.nom, "role": u.role, "actif": u.actif}


def creer_app(base: sessionmaker, ia: httpx.Client, frontend: Path | None = None,
              cookie_securise: bool = False, documentation: bool = False) -> FastAPI:
    # Documentation interactive (Swagger) sur /api/docs, seulement si demandée (lancer.ps1 -Docs).
    app = FastAPI(title="Mentora - backend", redoc_url=None,
                  description="API appelée par le front (fetch). Les routes /api/courses/… sont relayées au service IA.",
                  docs_url="/api/docs" if documentation else None,
                  openapi_url="/api/openapi.json" if documentation else None)
    api = APIRouter(prefix="/api")
    par_compte, par_ip = Limiteur(5), Limiteur(30)
    app.state.limiteurs = (par_compte, par_ip)

    @app.middleware("http")
    async def garde(request: Request, suite):
        # CSRF : en plus du cookie SameSite=Strict, refuser une autre origine.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origine = request.headers.get("origin")
            if (origine and urlsplit(origine).netloc != request.headers.get("host")) or \
                    request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                return JSONResponse({"detail": "origine refusée"}, 403)
        reponse: Response = await suite(request)
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["X-Frame-Options"] = "DENY"
        reponse.headers["Referrer-Policy"] = "same-origin"
        # Toujours revalider : une mise à jour de l'interface est vue tout de suite.
        reponse.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
        return reponse

    def bdd():
        with base() as db:
            yield db
    Bdd = Annotated[Session, Depends(bdd)]

    def compte_du_jeton(db: Session, jeton: str) -> Utilisateur | None:
        s = db.get(SessionWeb, empreinte(jeton)) if jeton else None
        u = db.get(Utilisateur, s.utilisateur_id) if s and s.expire_le > maintenant() else None
        return u if u is not None and u.actif else None

    def utilisateur(request: Request, db: Bdd) -> Utilisateur:
        u = compte_du_jeton(db, request.cookies.get(COOKIE, ""))
        if u is None:
            raise HTTPException(401, "connexion requise")
        jour = maintenant().date()
        if db.get(Presence, (u.id, jour)) is None:
            db.add(Presence(utilisateur_id=u.id, jour=jour))
            try:
                db.commit()
            except IntegrityError:  # requête simultanée
                db.rollback()
        return u
    Moi = Annotated[Utilisateur, Depends(utilisateur)]

    def admin(u: Moi) -> Utilisateur:
        if u.role != "admin":
            raise HTTPException(403, "réservé aux administrateurs")
        return u
    Admin = Annotated[Utilisateur, Depends(admin)]

    def ouvrir_session(db: Session, u: Utilisateur, reponse: Response) -> None:
        jeton = nouveau_jeton()
        db.execute(delete(SessionWeb).where(SessionWeb.expire_le < maintenant()))
        db.add(SessionWeb(empreinte=empreinte(jeton), utilisateur_id=u.id, expire_le=maintenant() + DUREE))
        db.commit()
        reponse.set_cookie(COOKIE, jeton, max_age=int(DUREE.total_seconds()), httponly=True,
                           samesite="strict", secure=cookie_securise)

    def creer(db: Session, email: str, nom: str, mdp: str, role: str) -> Utilisateur:
        u = Utilisateur(email=email, nom=nom, mot_de_passe=hacher(mdp), role=role)
        db.add(u)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "un compte existe déjà avec cet e-mail") from None
        return u

    # ---------------------------------------------- comptes
    @api.post("/inscription", status_code=201)
    def inscription(corps: NouveauCompte, request: Request, reponse: Response, db: Bdd):
        cle = "inscription " + (request.client.host if request.client else "")
        if par_ip.bloque(cle):
            raise HTTPException(429, "trop de comptes créés, réessaie plus tard")
        # Toujours étudiant : les autres rôles sont donnés par un administrateur.
        u = creer(db, corps.email, corps.nom, corps.mot_de_passe, "etudiant")
        par_ip.echec(cle)
        ouvrir_session(db, u, reponse)
        return public(u)

    @api.post("/connexion")
    def connexion(corps: Connexion, request: Request, reponse: Response, db: Bdd):
        ip = request.client.host if request.client else ""
        cle = f"{ip} {corps.email}"
        if par_compte.bloque(cle) or par_ip.bloque(ip):
            raise HTTPException(429, "trop de tentatives, réessaie dans 15 minutes")
        u = db.scalar(select(Utilisateur).where(Utilisateur.email == corps.email))
        bon = verifier(corps.mot_de_passe, u.mot_de_passe if u else LEURRE)
        if not (u and bon and u.actif):
            par_compte.echec(cle)
            par_ip.echec(ip)
            raise HTTPException(401, "e-mail ou mot de passe incorrect")
        par_compte.succes(cle)
        ouvrir_session(db, u, reponse)
        return public(u)

    @api.post("/deconnexion")
    def deconnexion(request: Request, reponse: Response, db: Bdd):
        db.execute(delete(SessionWeb).where(SessionWeb.empreinte == empreinte(request.cookies.get(COOKIE, ""))))
        db.commit()
        reponse.delete_cookie(COOKIE)
        return {"ok": True}

    @api.get("/moi")
    def moi(u: Moi):
        return public(u)

    @api.put("/moi/mot-de-passe")
    def changer_mot_de_passe(corps: ChangementMotDePasse, reponse: Response, u: Moi, db: Bdd):
        cle = f"mdp {u.id}"
        if par_compte.bloque(cle):
            raise HTTPException(429, "trop de tentatives, réessaie dans 15 minutes")
        if not verifier(corps.actuel, u.mot_de_passe):
            par_compte.echec(cle)
            raise HTTPException(422, "mot de passe actuel incorrect")
        u.mot_de_passe = hacher(corps.nouveau)
        db.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == u.id))  # toutes les sessions
        ouvrir_session(db, u, reponse)
        return {"ok": True}

    # ---------------------------------------------- administration
    @api.get("/admin/utilisateurs")
    def utilisateurs(_: Admin, db: Bdd):
        return [public(u) for u in db.scalars(select(Utilisateur).order_by(Utilisateur.nom))]

    @api.post("/admin/utilisateurs", status_code=201)
    def creer_utilisateur(corps: CompteAdmin, a: Admin, db: Bdd):
        mdp = secrets.token_urlsafe(12)
        u = creer(db, corps.email, corps.nom, mdp, corps.role)
        db.add(Audit(acteur_id=a.id, action=f"création du compte {u.id} ({u.role})"))
        db.commit()
        return {**public(u), "mot_de_passe_provisoire": mdp}  # affiché une seule fois

    def cible(db: Session, id_: int) -> Utilisateur:
        u = db.get(Utilisateur, id_)
        if u is None:
            raise HTTPException(404, "compte inconnu")
        return u

    @api.patch("/admin/utilisateurs/{id_}")
    def modifier_utilisateur(id_: int, corps: ModifCompte, a: Admin, db: Bdd):
        u = cible(db, id_)
        if u.id == a.id:
            raise HTTPException(409, "tu ne peux pas modifier ton propre rôle ou statut")
        if corps.role and corps.role != u.role:
            if db.scalar(select(func.count()).select_from(Cours).where(Cours.professeur_id == u.id)):
                raise HTTPException(409, "ce professeur est responsable d'un cours")
            u.role = corps.role
        if corps.actif is not None:
            u.actif = corps.actif
        db.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == u.id))
        db.add(Audit(acteur_id=a.id, action=f"compte {u.id} : rôle {u.role}, actif {u.actif}"))
        db.commit()
        return public(u)

    @api.post("/admin/utilisateurs/{id_}/mot-de-passe")
    def reinitialiser(id_: int, a: Admin, db: Bdd):
        u = cible(db, id_)
        if u.id == a.id:
            raise HTTPException(409, "utilise ton profil pour changer ton mot de passe")
        mdp = secrets.token_urlsafe(12)
        u.mot_de_passe = hacher(mdp)
        db.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == u.id))
        db.add(Audit(acteur_id=a.id, action=f"mot de passe réinitialisé pour le compte {u.id}"))
        db.commit()
        return {"mot_de_passe_provisoire": mdp}

    @api.put("/admin/cours/{id_}/professeur")
    def affecter(id_: str, corps: ProfesseurCours, a: Admin, db: Bdd):
        c = db.get(Cours, id_)
        if c is None:
            raise HTTPException(404, "cours inconnu")
        if corps.professeur_id is not None and cible(db, corps.professeur_id).role != "professeur":
            raise HTTPException(422, "ce compte n'est pas professeur")
        c.professeur_id = corps.professeur_id
        db.add(Audit(acteur_id=a.id, action=f"cours {id_} : professeur {corps.professeur_id}"))
        db.commit()
        return {"ok": True}

    # ---------------------------------------------- passerelle IA
    def autoriser_cours(u: Utilisateur, cours: str, db: Session) -> None:
        c = db.get(Cours, cours)
        if u.role == "professeur":
            ok = c is not None and c.professeur_id == u.id
        else:
            ok = c is not None and not c.archive and db.scalar(select(Inscription.id).where(
                Inscription.utilisateur_id == u.id, Inscription.cours_id == cours)) is not None
        if not ok:
            raise HTTPException(403, "ce cours ne t'est pas attribué")

    async def lire_corps(request: Request, _: Moi) -> bytes:  # après l'authentification
        morceaux, total = [], 0
        async for m in request.stream():
            total += len(m)
            if total > CORPS_MAX:
                raise HTTPException(413, "50 Mo maximum")
            morceaux.append(m)
        return b"".join(morceaux)

    def appeler(methode: str, chemin: str, **options) -> httpx.Response:
        try:
            return ia.request(methode, chemin, **options)
        except httpx.HTTPError:
            raise HTTPException(503, "le service IA ne répond pas") from None

    @api.api_route("/courses/{cours}{reste:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def passerelle(cours: str, reste: str, request: Request, u: Moi, db: Bdd,
                   corps: Annotated[bytes, Depends(lire_corps)]):
        if not re.fullmatch(ID, cours):
            raise HTTPException(404, "inconnu")
        regles = [r for m, c, r in ROUTES_IA if m == request.method and c.fullmatch(reste)]
        if not regles:
            raise HTTPException(404, "inconnu")
        if not any(u.role in r for r in regles):
            raise HTTPException(403, "réservé à un autre rôle")
        autoriser_cours(u, cours, db)
        if reste.startswith("/etudiants/moi/exercice") and db.get(Cours, cours).langage != "python":
            raise HTTPException(409, "les exercices de code n'existent que pour les cours de Python")
        if u.role == "etudiant" and reste in ("/graph", "/search"):
            etat = appeler("GET", f"/courses/{cours}")
            if etat.status_code == 200 and not etat.json().get("publie"):
                raise HTTPException(409, "cours non publié")
        chemin = f"/courses/{cours}" + re.sub(r"^/etudiants/moi/", f"/etudiants/{u.pseudonyme}/", reste)
        entetes = {"content-type": request.headers["content-type"]} if corps and "content-type" in request.headers else {}
        publication = request.method == "PUT" and reste == "/publication"
        avant = appeler("GET", f"/courses/{cours}") if publication else None
        t0 = time.monotonic()
        r = appeler(request.method, chemin, content=corps, headers=entetes,
                    params={k: v for k, v in request.query_params.items() if k in PARAMETRES_IA})
        db.add(Appel(cours_id=cours, moteur=gestion.moteur(reste), statut=r.status_code,
                     duree_ms=round(1000 * (time.monotonic() - t0))))
        if publication and r.status_code == 200 and r.json().get("publie") and not avant.json().get("publie"):
            gestion.notifier(db, gestion.inscrits(db, cours),
                             f"Le cours « {db.get(Cours, cours).nom} » est publié.", "student/overview")
        db.commit()
        if r.status_code == 401 or r.status_code >= 500:
            raise HTTPException(503, "le service IA a refusé la demande")
        return Response(r.content, r.status_code, media_type=r.headers.get("content-type", "application/json"))

    gestion.ajouter(api, Bdd, Moi, Admin, appeler,
                    lambda u, cours, db: (c := db.get(Cours, cours)) is not None and c.professeur_id == u.id)

    live.ajouter(app, api, base, Bdd, Moi, appeler, compte_du_jeton, autoriser_cours, COOKIE)

    @api.api_route("/{reste:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def inconnu(reste: str):
        raise HTTPException(404, "inconnu")

    app.include_router(api)
    if frontend and (frontend / "index.html").exists():
        app.mount("/", StaticFiles(directory=frontend, html=True))
    return app


def depuis_environnement() -> FastAPI:
    client = httpx.Client(base_url=os.environ.get("MENTORA_IA", "http://127.0.0.1:8001"), timeout=60,
                          headers={"X-Service-Key": os.environ.get("MENTORA_KEY", "")}, trust_env=False)
    return creer_app(ouvrir_base(url_base()), client, RACINE.parent / "frontend",
                     os.environ.get("COOKIE_SECURE") == "1", os.environ.get("MENTORA_DOCS") == "1")


def url_base() -> str:
    return os.environ.get("DATABASE_URL") or f"sqlite:///{(RACINE / 'mentora.db').as_posix()}"
