"""Cours, inscriptions, signalements, notifications et statistiques réelles."""
import re
import statistics
import time
import unicodedata
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select, update

from .db import Appel, Audit, Cours, Inscription, Notification, Presence, Signalement, Utilisateur, maintenant

Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class CoursEntree(BaseModel):
    nom: Texte
    etablissement: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    examen: datetime | None = None  # heure locale
    inscription_ouverte: bool = True
    langage: Literal["python", "autre"] = "python"


class SignalementEntree(BaseModel):
    question: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,120}$")]
    motif: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class Decision(BaseModel):
    decision: Literal["masquer", "conserver"]


class Archive(BaseModel):
    archive: bool


# Moteur sollicité par chaque appel transmis au service IA.
MOTEURS = [(re.compile(m), nom) for m, nom in [
    (r"/search", "BM25"), (r"/etudiants/moi/(question-suivante|reponses|maitrise|courbe)", "BKT"),
    (r"/etudiants/moi/planning", "SM-2"), (r"/etudiants/moi/tuteur", "Tuteur"),
    (r"(/etudiants/moi)?/feynman|/notions/[^/]+/points", "Feynman"), (r"/import", "Import"),
    (r"/class-stats", "Classe"), (r"/graph", "Graphe"), (r"/etudiants/moi/exercice", "Exercices")]]


JOURS_RISQUE = 28  # fenêtre observée par le modèle de risque


def moteur(reste: str) -> str:
    return next((nom for m, nom in MOTEURS if m.match(reste)), "Édition")


def slug(nom: str) -> str:
    sans = unicodedata.normalize("NFD", nom.lower()).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", sans))[:50] or "cours"


def notifier(db, ids, texte: str, lien: str) -> None:
    for i in set(ids):
        db.add(Notification(utilisateur_id=i, texte=texte, lien=lien))


def inscrits(db, cours: str) -> list[int]:
    return list(db.scalars(select(Inscription.utilisateur_id).join(
        Utilisateur, Utilisateur.id == Inscription.utilisateur_id).where(
        Inscription.cours_id == cours, Utilisateur.role == "etudiant", Utilisateur.actif)))


def ajouter(api, Bdd, Moi, Admin, appeler, est_responsable) -> None:
    def role(u, *roles):
        if u.role not in roles:
            raise HTTPException(403, "réservé à un autre rôle")

    def trouver(db, id_: str) -> Cours:
        c = db.get(Cours, id_)
        if c is None:
            raise HTTPException(404, "cours inconnu")
        return c

    def mien(db, u, id_: str) -> Cours:
        role(u, "professeur")
        c = trouver(db, id_)
        if c.professeur_id != u.id:
            raise HTTPException(403, "ce cours ne t'est pas attribué")
        return c

    def vue(db, c: Cours) -> dict:
        prof = db.get(Utilisateur, c.professeur_id) if c.professeur_id else None
        return {"id": c.id, "nom": c.nom, "etablissement": c.etablissement, "archive": c.archive,
                "examen": c.examen.isoformat(timespec="minutes") if c.examen else None,
                "inscription_ouverte": c.inscription_ouverte, "professeur": prof.nom if prof else None,
                "langage": c.langage,
                "professeur_id": c.professeur_id, "inscrits": len(inscrits(db, c.id))}

    def etat_ia(id_: str) -> dict | None:
        r = appeler("GET", f"/courses/{id_}")
        return r.json() if r.status_code == 200 else None

    def locale(d: datetime | None) -> datetime | None:
        return d.astimezone().replace(tzinfo=None) if d and d.tzinfo else d

    # ---------------------------------------------- cours
    @api.get("/cours")
    def mes_cours(u: Moi, db: Bdd):
        if u.role == "professeur":
            req = select(Cours).where(Cours.professeur_id == u.id)
        elif u.role == "etudiant":
            req = select(Cours).join(Inscription, Inscription.cours_id == Cours.id).where(
                Inscription.utilisateur_id == u.id, ~Cours.archive)
        else:
            return []
        return [vue(db, c) for c in db.scalars(req.order_by(Cours.nom))]

    @api.post("/cours", status_code=201)
    def creer_cours(corps: CoursEntree, u: Moi, db: Bdd):
        role(u, "professeur")
        base, id_, n = slug(corps.nom), slug(corps.nom), 2
        while db.get(Cours, id_):
            id_, n = f"{base}-{n}", n + 1
        c = Cours(id=id_, professeur_id=u.id, **{**corps.model_dump(), "examen": locale(corps.examen)})
        db.add(c)
        db.add(Audit(acteur_id=u.id, action=f"création du cours {id_}"))
        db.commit()
        return vue(db, c)

    @api.put("/cours/{id_}")
    def modifier_cours(id_: str, corps: CoursEntree, u: Moi, db: Bdd):
        c = mien(db, u, id_)
        for k, v in {**corps.model_dump(), "examen": locale(corps.examen)}.items():
            setattr(c, k, v)
        db.commit()
        return vue(db, c)

    @api.get("/cours/catalogue")
    def catalogue(u: Moi, db: Bdd):
        role(u, "etudiant")
        deja = set(db.scalars(select(Inscription.cours_id).where(Inscription.utilisateur_id == u.id)))
        ouverts = db.scalars(select(Cours).where(Cours.inscription_ouverte, ~Cours.archive).order_by(Cours.nom))
        return [vue(db, c) for c in ouverts if c.id not in deja and (etat_ia(c.id) or {}).get("publie")]

    @api.post("/cours/{id_}/inscription", status_code=201)
    def s_inscrire(id_: str, u: Moi, db: Bdd):
        role(u, "etudiant")
        c = trouver(db, id_)
        if c.archive or not c.inscription_ouverte:
            raise HTTPException(409, "les inscriptions à ce cours sont fermées")
        if not db.scalar(select(Inscription.id).where(Inscription.utilisateur_id == u.id, Inscription.cours_id == id_)):
            db.add(Inscription(utilisateur_id=u.id, cours_id=id_))
            db.commit()
        return vue(db, c)

    @api.delete("/cours/{id_}/inscription")
    def se_desinscrire(id_: str, u: Moi, db: Bdd):
        role(u, "etudiant")
        i = db.scalar(select(Inscription).where(Inscription.utilisateur_id == u.id, Inscription.cours_id == id_))
        if i is None:
            raise HTTPException(404, "tu n'es pas inscrit à ce cours")
        db.delete(i)
        db.commit()
        return {"ok": True}

    # ---------------------------------------------- signalements
    @api.post("/cours/{id_}/signalements", status_code=201)
    def signaler(id_: str, corps: SignalementEntree, u: Moi, db: Bdd):
        role(u, "etudiant")
        c = trouver(db, id_)
        if not db.scalar(select(Inscription.id).where(Inscription.utilisateur_id == u.id, Inscription.cours_id == id_)):
            raise HTTPException(403, "ce cours ne t'est pas attribué")
        r = appeler("GET", f"/courses/{id_}/questions")
        q = next((q for q in r.json() if q["id"] == corps.question), None) if r.status_code == 200 else None
        if q is None:
            raise HTTPException(404, "question inconnue")
        if db.scalar(select(Signalement.id).where(
                Signalement.auteur_id == u.id, Signalement.cours_id == id_,
                Signalement.question == corps.question, Signalement.etat == "ouvert")):
            raise HTTPException(409, "tu as déjà signalé cette question")
        db.add(Signalement(auteur_id=u.id, cours_id=id_, question=corps.question,
                           enonce=f"{q['enonce']}\n{q['code']}".strip()[:1500], motif=corps.motif))
        if c.professeur_id:
            notifier(db, [c.professeur_id], f"Question signalée dans « {c.nom} »", "teacher/moderation")
        db.commit()
        return {"ok": True}

    @api.get("/signalements")
    def signalements(u: Moi, db: Bdd):
        role(u, "professeur", "admin")
        req = select(Signalement, Cours).join(Cours, Cours.id == Signalement.cours_id)
        if u.role == "professeur":
            req = req.where(Cours.professeur_id == u.id)
        # L'auteur n'est jamais révélé.
        return [{"id": s.id, "cours": c.nom, "question": s.question, "enonce": s.enonce, "motif": s.motif,
                 "etat": s.etat, "date": s.date.isoformat() + "Z"}
                for s, c in db.execute(req.order_by(Signalement.id.desc()).limit(200))]

    @api.patch("/signalements/{id_}")
    def decider(id_: int, corps: Decision, u: Moi, db: Bdd):
        role(u, "professeur", "admin")
        s = db.get(Signalement, id_)
        if s is None or (u.role == "professeur" and not est_responsable(u, s.cours_id, db)):
            raise HTTPException(404, "signalement inconnu")
        if s.etat != "ouvert":
            raise HTTPException(409, "ce signalement est déjà traité")
        if corps.decision == "masquer":
            r = appeler("PATCH", f"/courses/{s.cours_id}/questions/{s.question}", json={"etat": "rejetée"})
            if r.status_code not in (200, 404):  # 404 : déjà supprimée
                raise HTTPException(503, "le service IA a refusé la demande")
        s.etat = "masquée" if corps.decision == "masquer" else "conservée"
        db.add(Audit(acteur_id=u.id, action=f"signalement {id_} : question {s.etat}"))
        notifier(db, [s.auteur_id], f"Ton signalement a été traité : question {s.etat}.", "student/overview")
        db.commit()
        return {"etat": s.etat}

    # ---------------------------------------------- étudiants à risque (modèle appris sur OULAD)
    def evaluer_risques(db, cours: str, comptes: list[Utilisateur]) -> dict[int, dict]:
        """Envoie au service IA les pseudonymes et les jours de connexion ; jamais de nom."""
        auj = maintenant().date()
        connexions: dict[int, list[str]] = {u.id: [] for u in comptes}
        for uid, jour in db.execute(select(Presence.utilisateur_id, Presence.jour).where(
                Presence.utilisateur_id.in_(connexions), Presence.jour >= auj - timedelta(days=JOURS_RISQUE))):
            connexions[uid].append(jour.isoformat())
        t0 = time.monotonic()
        r = appeler("POST", f"/courses/{cours}/risques", json={
            "aujourdhui": auj.isoformat(),
            "etudiants": [{"id": u.pseudonyme, "depuis": u.cree_le.date().isoformat(), "connexions": connexions[u.id]}
                          for u in comptes]})
        db.add(Appel(cours_id=cours, moteur="Risque", statut=r.status_code,
                     duree_ms=round(1000 * (time.monotonic() - t0))))
        db.commit()
        if r.status_code != 200:
            raise HTTPException(503, "le modèle de risque ne répond pas")
        par_pseudo = r.json()
        return {u.id: par_pseudo[u.pseudonyme] for u in comptes}

    @api.get("/cours/{id_}/risques")
    def risques(id_: str, u: Moi, db: Bdd):
        """Pour le professeur : nom, niveau et raisons (le service IA n'a vu que des pseudonymes)."""
        mien(db, u, id_)
        comptes = list(db.scalars(select(Utilisateur).where(Utilisateur.id.in_(inscrits(db, id_)))))
        res = evaluer_risques(db, id_, comptes) if comptes else {}
        ordre = {"a_risque": 0, "a_surveiller": 1, "ok": 2, "trop_tot": 3}
        lignes = sorted(({"nom": c.nom, **res[c.id]} for c in comptes),
                        key=lambda x: (ordre[x["niveau"]], -(x["probabilite"] or 0), x["nom"]))
        return {"etudiants": lignes, "modele": "OULAD, 29 496 inscriptions, AUC 0,73"}

    # ---------------------------------------------- carte de chaleur (maîtrise BKT notions × étudiants)
    @api.get("/cours/{id_}/heatmap")
    def heatmap(id_: str, u: Moi, db: Bdd):
        """Pour le professeur du cours : le service IA ne voit que les pseudonymes, les noms sont remis ici."""
        mien(db, u, id_)
        comptes = sorted(db.scalars(select(Utilisateur).where(Utilisateur.id.in_(inscrits(db, id_)))),
                         key=lambda c: c.nom.lower())
        t0 = time.monotonic()
        r = appeler("POST", f"/courses/{id_}/heatmap", json={"etudiants": [c.pseudonyme for c in comptes]})
        db.add(Appel(cours_id=id_, moteur="Heatmap", statut=r.status_code,
                     duree_ms=round(1000 * (time.monotonic() - t0))))
        db.commit()
        if r.status_code == 404:
            raise HTTPException(404, "aucun cours importé")
        if r.status_code != 200:
            raise HTTPException(503, "le service IA ne répond pas")
        d = r.json()
        noms = {c.pseudonyme: c.nom for c in comptes}
        gr = d.get("groupes") or {"assez": False, "groupes": [], "sans_reponse": [], "profils": {}}
        groupes = {**{k: v for k, v in gr.items() if k not in ("sans_reponse", "profils")},
                   "groupes": [{**g, "membres": [noms[m] for m in g["membres"]]} for g in gr["groupes"]],
                   "sans_reponse": [noms[m] for m in gr["sans_reponse"]]}
        groupe_de = {m: g["nom"] for g in groupes["groupes"] for m in g["membres"]}
        return {"notions": d["notions"], "classe": d["classe"], "groupes": groupes,
                "etudiants": [{"nom": c.nom, "cases": d["etudiants"][c.pseudonyme], "groupe": groupe_de.get(c.nom),
                               "profil": gr.get("profils", {}).get(c.pseudonyme)} for c in comptes]}

    @api.get("/cours/{id_}/mon-risque")
    def mon_risque(id_: str, u: Moi, db: Bdd):
        """Pour l'étudiant : son propre niveau et ses raisons, sans probabilité."""
        role(u, "etudiant")
        if not db.scalar(select(Inscription.id).where(Inscription.utilisateur_id == u.id, Inscription.cours_id == id_)):
            raise HTTPException(403, "ce cours ne t'est pas attribué")
        x = evaluer_risques(db, id_, [u])[u.id]
        return {"niveau": x["niveau"], "raisons": x["raisons"]}

    # ---------------------------------------------- notifications
    @api.get("/notifications")
    def notifications(u: Moi, db: Bdd):
        lignes = db.scalars(select(Notification).where(Notification.utilisateur_id == u.id)
                            .order_by(Notification.id.desc()).limit(30))
        return [{"id": n.id, "texte": n.texte, "lien": n.lien, "lue": n.lue, "date": n.date.isoformat() + "Z"}
                for n in lignes]

    @api.post("/notifications/lues")
    def marquer_lues(u: Moi, db: Bdd):
        db.execute(update(Notification).where(Notification.utilisateur_id == u.id).values(lue=True))
        db.commit()
        return {"ok": True}

    # ---------------------------------------------- administration
    @api.get("/admin/cours")
    def cours_admin(_: Admin, db: Bdd):
        resultat = []
        for c in db.scalars(select(Cours).order_by(Cours.nom)):
            e = etat_ia(c.id) or {}
            resultat.append({**vue(db, c), "notions": e.get("notions", 0), "fichiers": len(e.get("fichiers", [])),
                             "publie": e.get("publie", False)})
        return resultat

    @api.patch("/admin/cours/{id_}")
    def archiver(id_: str, corps: Archive, a: Admin, db: Bdd):
        c = trouver(db, id_)
        c.archive = corps.archive
        db.add(Audit(acteur_id=a.id, action=f"cours {id_} : archivé {c.archive}"))
        db.commit()
        return vue(db, c)

    @api.get("/admin/datasets")
    def datasets(_: Admin):
        """OULAD et MBPP : nettoyage, modèle de risque, exercices retenus (calculés par le service IA)."""
        r = appeler("GET", "/datasets")
        if r.status_code != 200:
            raise HTTPException(503, "le service IA ne répond pas")
        return r.json()

    @api.get("/admin/statistiques")
    def statistiques(_: Admin, db: Bdd, jours: int = 30):
        if jours not in (7, 30, 365):
            raise HTTPException(422, "période : 7, 30 ou 365 jours")
        depuis = maintenant() - timedelta(days=jours)
        roles = dict(db.execute(select(Utilisateur.role, func.count()).where(Utilisateur.actif)
                                .group_by(Utilisateur.role)).all())
        presences = dict(db.execute(select(Presence.jour, func.count()).where(
            Presence.jour >= depuis.date()).group_by(Presence.jour)).all())
        actifs = db.scalar(select(func.count(func.distinct(Presence.utilisateur_id))).where(
            Presence.jour >= depuis.date()))
        par_moteur: dict[str, list[int]] = {}
        erreurs: dict[str, int] = {}
        for nom, ms, statut in db.execute(select(Appel.moteur, Appel.duree_ms, Appel.statut).where(Appel.date >= depuis)):
            par_moteur.setdefault(nom, []).append(ms)
            erreurs[nom] = erreurs.get(nom, 0) + (statut >= 500)
        total = {"pdf": 0, "notions": 0, "questions": 0, "rejetees": 0, "publies": 0}
        for id_ in db.scalars(select(Cours.id)):
            e = etat_ia(id_)
            if e:
                total["pdf"] += len(e["fichiers"])
                total["notions"] += e["notions"]
                total["questions"] += sum(e["questions"].values())
                total["rejetees"] += e["questions"]["rejetée"]
                total["publies"] += e["publie"]
        debut = depuis.date()
        points = [debut + timedelta(days=i) for i in range(jours + 1)]
        return {
            "jours": jours, "comptes": roles, "actifs": actifs, "cours": db.scalar(select(func.count()).select_from(Cours)),
            "ia": total, "signalements": db.scalar(select(func.count()).select_from(Signalement).where(Signalement.etat == "ouvert")),
            "activite": [{"jour": j.isoformat(), "utilisateurs": presences.get(j, 0)} for j in points],
            "moteurs": sorted(({"moteur": m, "appels": len(d), "median_ms": round(statistics.median(d)),
                                "erreurs": erreurs[m]} for m, d in par_moteur.items()), key=lambda x: -x["appels"]),
            "journal": [{"date": a.date.isoformat() + "Z", "action": a.action}
                        for a in db.scalars(select(Audit).order_by(Audit.id.desc()).limit(15))]}
