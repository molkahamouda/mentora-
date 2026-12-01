"""Cours en direct : salle en mémoire, signalisation WebRTC, mini-questions, résumé.

La vidéo ne passe pas par ce serveur : il transmet seulement les messages de mise
en relation entre le professeur et chaque étudiant. Aucun nom n'est envoyé.
"""
import asyncio
import json
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select, update

from . import gestion
from .db import Cours, Live, maintenant

TAILLE_MAX = 64 * 1024      # un message (les offres WebRTC sont les plus longues)
DEBIT, FENETRE = 120, 10.0  # messages par fenêtre de secondes
ATTENTE_PROF = 600          # sans professeur, le live est clos après 10 min
MAX_POINTS, MAX_MINIS, MAX_QUESTIONS = 200, 20, 200


@dataclass
class Salle:
    cours: str
    live_id: int
    titre: str
    debut: float = field(default_factory=time.time)
    prof: WebSocket | None = None
    eleves: dict[str, tuple[WebSocket, int]] = field(default_factory=dict)
    vus: set[int] = field(default_factory=set)
    points: list[dict] = field(default_factory=list)
    minis: list[dict] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)
    prof_parti: float | None = None
    fermeture: bool = False

    def seconde(self) -> int:
        return int(time.time() - self.debut)

    def connectes(self) -> int:
        return len({uid for _, uid in self.eleves.values()})

    def mini_publique(self, m: dict, uid: int | None = None) -> dict:
        d = {"id": m["id"], "texte": m["texte"], "options": m["options"], "ouverte": m["ouverte"],
             "reponses": len(m["reponses"])}
        if uid is None or not m["ouverte"]:
            d["bonne"] = m["bonne"]
            d["comptes"] = [list(m["reponses"].values()).count(i) for i in range(len(m["options"]))]
        if uid is not None:
            d["mon_choix"] = m["reponses"].get(uid)
        return d

    def etat(self, uid: int | None) -> dict:
        d = {"type": "etat", "titre": self.titre, "seconde": self.seconde(), "connectes": self.connectes(),
             "points": self.points, "minis": [self.mini_publique(m, uid) for m in self.minis]}
        if uid is None:
            d["questions"] = self.questions
            d["eleves"] = list(self.eleves)
        return d


async def envoyer(ws: WebSocket | None, message: dict) -> None:
    if ws is not None:
        try:
            await asyncio.wait_for(ws.send_text(json.dumps(message, ensure_ascii=False)), 5)
        except Exception:  # connexion perdue : sa propre boucle la retirera
            pass


def texte(v, maximum: int = 300) -> str:
    v = " ".join(v.split()) if isinstance(v, str) else ""
    if not 1 <= len(v) <= maximum:
        raise ValueError(f"texte de 1 à {maximum} caractères attendu")
    return v


def ajouter(app, api, base, Bdd, Moi, appeler, compte_du_jeton, autoriser_cours, COOKIE) -> None:
    salles: dict[str, Salle] = {}
    app.state.salles = salles
    verrou_creation = asyncio.Lock()
    taches: set[asyncio.Task] = set()

    def lancer(coroutine) -> None:
        tache = asyncio.create_task(coroutine)
        taches.add(tache)  # asyncio ne garde pas lui-même de référence
        tache.add_done_callback(taches.discard)

    with base.begin() as db:  # lives coupés par un arrêt du serveur
        db.execute(update(Live).where(Live.fin.is_(None)).values(fin=maintenant()))

    async def diffuser(s: Salle, message: dict, prof: bool = True) -> None:
        cibles = [ws for ws, _ in s.eleves.values()] + ([s.prof] if prof else [])
        await asyncio.gather(*(envoyer(ws, message) for ws in cibles))

    async def diffuser_mini(s: Salle, m: dict) -> None:
        await asyncio.gather(envoyer(s.prof, {"type": "mini", "mini": s.mini_publique(m)}),
                             *(envoyer(ws, {"type": "mini", "mini": s.mini_publique(m, uid)})
                               for ws, uid in s.eleves.values()))

    async def diffuser_presence(s: Salle) -> None:
        await diffuser(s, {"type": "presence", "connectes": s.connectes()})

    def creer_live(cours: str, titre: str) -> int:
        with base.begin() as db:
            live = Live(cours_id=cours, titre=titre)
            db.add(live)
            db.flush()
            gestion.notifier(db, gestion.inscrits(db, cours),
                             f"Live en cours : « {titre} » ({db.get(Cours, cours).nom})", "student/live")
            return live.id

    def enregistrer(s: Salle, fin: bool, resume: list | None = None) -> None:
        minis = [{"texte": m["texte"], "options": m["options"], "bonne": m["bonne"],
                  "comptes": s.mini_publique({**m, "ouverte": False})["comptes"]} for m in s.minis]
        with base.begin() as db:
            live = db.get(Live, s.live_id)
            live.points, live.minis, live.participants = s.points, minis, len(s.vus)
            if fin:
                live.fin, live.resume = maintenant(), resume or []

    def calculer_resume(s: Salle) -> list:
        try:
            r = appeler("POST", f"/courses/{s.cours}/resume",
                        json={"phrases": [p["texte"] for p in s.points], "k": min(5, (len(s.points) + 1) // 2)})
            return r.json() if r.status_code == 200 else []
        except HTTPException:  # service IA arrêté : le live est gardé sans résumé
            return []

    async def terminer(s: Salle) -> None:
        if s.fermeture:
            return
        s.fermeture = True
        resume = await asyncio.to_thread(calculer_resume, s) if s.points else []
        await asyncio.to_thread(enregistrer, s, True, resume)
        salles.pop(s.cours, None)
        await diffuser(s, {"type": "fin"})

    async def surveiller(s: Salle) -> None:
        await asyncio.sleep(ATTENTE_PROF)
        if salles.get(s.cours) is s and s.prof is None and s.prof_parti and \
                time.time() - s.prof_parti >= ATTENTE_PROF - 1:
            await terminer(s)

    # ---------------------------------------------- HTTP
    @api.get("/cours/{id_}/live")
    def live_en_cours(id_: str, u: Moi, db: Bdd):
        autoriser_cours(u, id_, db)
        s = salles.get(id_)
        return {"en_cours": s is not None, "titre": s.titre if s else None}

    @api.get("/cours/{id_}/lives")
    def lives(id_: str, u: Moi, db: Bdd):
        autoriser_cours(u, id_, db)
        return [{"id": x.id, "titre": x.titre, "debut": x.debut.isoformat() + "Z", "fin": x.fin.isoformat() + "Z",
                 "points": x.points, "minis": x.minis, "resume": x.resume, "participants": x.participants}
                for x in db.scalars(select(Live).where(Live.cours_id == id_, Live.fin.is_not(None))
                                    .order_by(Live.id.desc()).limit(30))]

    # ---------------------------------------------- WebSocket
    def identifier(jeton: str, cours: str):
        with base() as db:
            u = compte_du_jeton(db, jeton)
            if u is None:
                return None
            try:
                autoriser_cours(u, cours, db)
            except HTTPException:
                return None
            return (u.id, u.role) if u.role in ("etudiant", "professeur") else None

    @app.websocket("/api/live/{cours}")
    async def direct(ws: WebSocket, cours: str):
        # Un WebSocket n'est pas couvert par le contrôle CSRF HTTP.
        if urlsplit(ws.headers.get("origin", "")).netloc != ws.headers.get("host"):
            await ws.close(4403)
            return
        qui = await asyncio.to_thread(identifier, ws.cookies.get(COOKIE, ""), cours)
        if qui is None:
            await ws.close(4401)
            return
        uid, role = qui
        await ws.accept()
        pid = secrets.token_hex(8)  # identifiant de cette connexion, sans lien avec le compte
        prof = role == "professeur"
        s = salles.get(cours)
        if s is None:
            await envoyer(ws, {"type": "aucun"})
        else:
            await rejoindre(s, ws, pid, uid, prof)
        recents: list[float] = []
        try:
            while True:
                brut = await ws.receive_text()
                t = time.monotonic()
                recents = [x for x in recents if t - x < FENETRE] + [t]
                if len(brut) > TAILLE_MAX or len(recents) > DEBIT:
                    await ws.close(4429)
                    break
                try:
                    m = json.loads(brut)
                    if not isinstance(m, dict):
                        raise ValueError("message invalide")
                    if prof and m.get("type") == "demarrer":
                        titre = texte(m.get("titre"), 120)
                        async with verrou_creation:
                            if cours in salles:
                                raise ValueError("un live est déjà en cours")
                            salles[cours] = Salle(cours, await asyncio.to_thread(creer_live, cours, titre), titre)
                        await rejoindre(salles[cours], ws, pid, uid, True)
                        continue
                    s = salles.get(cours)
                    if s is None:
                        await envoyer(ws, {"type": "aucun"})
                    elif prof and s.prof is ws:
                        await action_prof(s, m)
                    elif not prof:
                        if pid not in s.eleves:  # le live a commencé après la connexion
                            await rejoindre(s, ws, pid, uid, False)
                        if m.get("type") != "rejoindre":
                            await action_eleve(s, m, pid, uid)
                except (ValueError, TypeError, KeyError) as e:
                    await envoyer(ws, {"type": "erreur", "texte": str(e) if isinstance(e, ValueError) else "message invalide"})
        except WebSocketDisconnect:
            pass
        finally:
            # Tâche séparée : si cette connexion est annulée, la salle est quand même prévenue.
            lancer(partir(cours, ws, pid))

    async def partir(cours: str, ws: WebSocket, pid: str) -> None:
        s = salles.get(cours)
        if s is None:
            return
        if s.prof is ws:
            s.prof, s.prof_parti = None, time.time()
            await diffuser(s, {"type": "prof_absent"}, prof=False)
            lancer(surveiller(s))
        elif s.eleves.pop(pid, None):
            await envoyer(s.prof, {"type": "depart", "pid": pid})
            await diffuser_presence(s)

    async def rejoindre(s: Salle, ws: WebSocket, pid: str, uid: int, prof: bool) -> None:
        if prof:
            ancien, s.prof, s.prof_parti = s.prof, ws, None
            if ancien is not None and ancien is not ws:  # autre onglet du professeur
                await envoyer(ancien, {"type": "remplace"})
            await envoyer(ws, s.etat(None))
        else:
            s.eleves[pid] = (ws, uid)
            s.vus.add(uid)
            await envoyer(ws, s.etat(uid))
            await envoyer(s.prof, {"type": "arrivee", "pid": pid})
            await diffuser_presence(s)

    async def action_prof(s: Salle, m: dict) -> None:
        t = m.get("type")
        if t == "signal":
            cible = s.eleves.get(str(m.get("vers")))
            if cible:
                await envoyer(cible[0], {"type": "signal", "data": m.get("data")})
        elif t == "point":
            if len(s.points) >= MAX_POINTS:
                raise ValueError("trop de points")
            p = {"t": s.seconde(), "texte": texte(m.get("texte"), 400)}
            s.points.append(p)
            await diffuser(s, {"type": "point", "point": p})
            await asyncio.to_thread(enregistrer, s, False)
        elif t == "mini":
            options = [texte(o, 150) for o in m.get("options", [])]
            bonne = m.get("bonne")
            if not 2 <= len(options) <= 6 or len(set(options)) < len(options) or \
                    type(bonne) is not int or not 0 <= bonne < len(options):
                raise ValueError("2 à 6 options différentes et une bonne réponse")
            if len(s.minis) >= MAX_MINIS or any(x["ouverte"] for x in s.minis):
                raise ValueError("ferme d'abord la mini-question en cours")
            mini = {"id": len(s.minis) + 1, "texte": texte(m.get("texte")), "options": options, "bonne": bonne,
                    "ouverte": True, "reponses": {}}
            s.minis.append(mini)
            await diffuser_mini(s, mini)
        elif t == "fermer_mini":
            for mini in s.minis:
                if mini["ouverte"]:
                    mini["ouverte"] = False
                    await diffuser_mini(s, mini)
            await asyncio.to_thread(enregistrer, s, False)
        elif t == "terminer":
            await terminer(s)
        else:
            raise ValueError("action inconnue")

    async def action_eleve(s: Salle, m: dict, pid: str, uid: int) -> None:
        t = m.get("type")
        if t == "signal":
            await envoyer(s.prof, {"type": "signal", "de": pid, "data": m.get("data")})
        elif t == "question":
            if len(s.questions) >= MAX_QUESTIONS:
                raise ValueError("trop de questions")
            q = {"t": s.seconde(), "texte": texte(m.get("texte"))}
            s.questions.append(q)
            await envoyer(s.prof, {"type": "question", "question": q})
            await envoyer(s.eleves[pid][0], {"type": "question_recue"})
        elif t == "repondre":
            mini = next((x for x in s.minis if x["id"] == m.get("id")), None)
            choix = m.get("choix")
            if mini is None or not mini["ouverte"]:
                raise ValueError("cette mini-question est fermée")
            if type(choix) is not int or not 0 <= choix < len(mini["options"]):
                raise ValueError("choix invalide")
            if uid in mini["reponses"]:
                raise ValueError("tu as déjà répondu")
            mini["reponses"][uid] = choix
            await envoyer(s.prof, {"type": "mini", "mini": s.mini_publique(mini)})
            await asyncio.gather(*(envoyer(w, {"type": "mini", "mini": s.mini_publique(mini, u)})
                                   for w, u in s.eleves.values() if u == uid))
        else:
            raise ValueError("action inconnue")
