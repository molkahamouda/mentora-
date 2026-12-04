"""API du service IA.

    .venv\\Scripts\\python.exe -m uvicorn mentora.api:app --port 8001
    documentation interactive : http://127.0.0.1:8001/docs

Le service fait confiance au backend, qui gère comptes et rôles : ne pas
l'exposer sur Internet. MENTORA_KEY, si définie, est exigée dans X-Service-Key.
"""
from __future__ import annotations

import hmac
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import exercices as ex_code
from . import planning as pl
from .bac_a_sable import executer
from . import risque
from .classe import agreger
from .depot import Conflit, Depot, Introuvable
from .etudiant import diagnostic, priorites, prochaine_question
from .feynman import Feynman
from .groupes import regrouper
from .heatmap import carte
from .questions import Question
from .resume import resumer
from .tuteur import Message, SessionTuteur

RACINE = Path(__file__).resolve().parent.parent
TAILLE_MAX = 50 * 1024 * 1024


class Lien(BaseModel):
    avant: str
    apres: str


class NotionModif(BaseModel):
    label: str = Field(max_length=120)


class Fusion(BaseModel):
    cible: str


class QuestionModif(BaseModel):
    etat: Literal["validée", "rejetée", "brouillon"] | None = None
    enonce: str | None = Field(default=None, max_length=2000)


class Publication(BaseModel):
    publie: bool


class ReponseEntree(BaseModel):
    question: str
    choix: int = Field(ge=0, le=3)
    duree: float | None = Field(default=None, ge=0, le=3600)


class CreneauEntree(BaseModel):
    heure: str
    minutes: int = Field(ge=pl.BLOC, le=600)


class PlanningEntree(BaseModel):
    examen: datetime
    # 0 = lundi ... 6 = dimanche
    disponibilites: dict[Annotated[int, Field(ge=0, le=6)], list[CreneauEntree]]


class Deplacement(BaseModel):
    notion: str
    debut: datetime
    nouveau: datetime


class TuteurEntree(BaseModel):
    texte: str = Field(max_length=1000)


class PointsEntree(BaseModel):
    points: list[Annotated[str, Field(max_length=400)]] = Field(max_length=6)


class FeynmanEntree(BaseModel):
    notion: str
    texte: str = Field(max_length=3000)


class EtudiantSuivi(BaseModel):
    id: str = Field(max_length=64)
    depuis: date                       # création du compte
    connexions: list[date] = Field(default_factory=list, max_length=60)


class RisquesEntree(BaseModel):
    aujourdhui: date
    etudiants: list[EtudiantSuivi] = Field(max_length=2000)


class HeatmapEntree(BaseModel):
    etudiants: list[Annotated[str, Field(max_length=64)]] = Field(max_length=2000)  # pseudonymes


class CodeEntree(BaseModel):
    code: str = Field(max_length=5000)


class ResumeEntree(BaseModel):
    phrases: list[Annotated[str, Field(max_length=500)]] = Field(max_length=200)
    k: int = Field(default=5, ge=1, le=20)


def question_publique(q: Question) -> dict:
    """Sans bonne réponse, ni type d'erreur, ni explication."""
    return {"id": q.id, "type": q.type, "notion": q.notion, "difficulte": q.difficulte,
            "enonce": q.enonce, "code": q.code, "options": [o.texte for o in q.options]}


def message_public(m: Message, s: SessionTuteur) -> dict:
    return {"genre": m.genre, "texte": m.texte, "fichier": m.fichier, "page": m.page,
            "etat": s.etat, "notion": s.notion, "type": s.type, "indices": s.indices}


def verifier_cle(x_service_key: str = Header(default="")) -> None:
    cle = os.environ.get("MENTORA_KEY", "")
    if cle and not hmac.compare_digest(cle.encode(), x_service_key.encode()):
        raise HTTPException(401, "clé de service invalide")


def creer_app(depot: Depot, modele_risque: risque.Modele | None = None) -> FastAPI:
    app = FastAPI(title="Mentora - service IA")
    modele_risque = modele_risque or risque.charger()
    exercices = ex_code.charger()
    par_id = {e["id"]: e for e in exercices}
    idf = ex_code.rarete(exercices) if exercices else {}
    app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
                       allow_methods=["*"], allow_headers=["*"])
    r = APIRouter(dependencies=[Depends(verifier_cle)])

    for erreur, code in ((Introuvable, 404), (Conflit, 409), (ValueError, 422)):
        def gerer(request: Request, e: Exception, code: int = code):
            return JSONResponse({"detail": str(e)}, status_code=code)
        app.add_exception_handler(erreur, gerer)

    @app.get("/sante")
    def sante():
        return {"etat": "ok"}

    # ---------------------------------------------- professeur
    @r.post("/courses/{cours}/import", tags=["professeur"])
    def importer(cours: str, fichiers: list[UploadFile], remplacer: bool = False):
        contenus, total = [], 0
        for f in fichiers:
            donnees = f.file.read(TAILLE_MAX - total + 1)
            total += len(donnees)
            if total > TAILLE_MAX:
                raise HTTPException(413, "50 Mo maximum")
            contenus.append((f.filename or "cours.pdf", donnees))
        return depot.importer(cours, contenus, remplacer)

    @r.get("/courses/{cours}", tags=["professeur"])
    def etat(cours: str):
        qs = depot.questions(cours)
        return {**depot.etat(cours), "fichiers": depot.fichiers(cours), "notions": len(depot.graphe(cours).notions),
                "questions": {e: sum(q.etat == e for q in qs)
                              for e in ("brouillon", "validée", "modifiée", "rejetée")}}

    @r.patch("/courses/{cours}/notions/{notion}", tags=["professeur"])
    def renommer(cours: str, notion: str, corps: NotionModif):
        depot.renommer(cours, notion, corps.label)
        return {"ok": True}

    @r.delete("/courses/{cours}/notions/{notion}", tags=["professeur"])
    def supprimer(cours: str, notion: str):
        depot.supprimer(cours, notion)
        return {"ok": True}

    @r.post("/courses/{cours}/notions/{notion}/fusion", tags=["professeur"])
    def fusionner(cours: str, notion: str, corps: Fusion):
        depot.fusionner(cours, notion, corps.cible)
        return {"ok": True}

    @r.post("/courses/{cours}/liens", tags=["professeur"])
    def ajouter_lien(cours: str, corps: Lien):
        depot.lier(cours, corps.avant, corps.apres, True)
        return {"ok": True}

    @r.delete("/courses/{cours}/liens/{avant}/{apres}", tags=["professeur"])
    def retirer_lien(cours: str, avant: str, apres: str):
        depot.lier(cours, avant, apres, False)
        return {"ok": True}

    @r.get("/courses/{cours}/notions/{notion}/points", tags=["professeur"])
    def lire_points(cours: str, notion: str):
        g = depot.graphe(cours)
        if notion not in g.notions:
            raise Introuvable("notion inconnue")
        proposes = Feynman(depot.index(cours), g).points(g.notions[notion])
        return {"valides": [p for p, _ in depot.points(cours).get(notion, [])],
                "proposes": [p for p, _ in proposes]}

    @r.put("/courses/{cours}/notions/{notion}/points", tags=["professeur"])
    def valider_points(cours: str, notion: str, corps: PointsEntree):
        depot.valider_points(cours, notion, corps.points)
        return {"ok": True}

    @r.get("/courses/{cours}/questions", tags=["professeur"])
    def questions(cours: str, etat: str | None = None):
        return [q for q in depot.questions(cours) if etat is None or q.etat == etat]

    @r.patch("/courses/{cours}/questions/{id_}", tags=["professeur"])
    def modifier_question(cours: str, id_: str, corps: QuestionModif):
        return depot.modifier_question(cours, id_, corps.etat, corps.enonce)

    @r.post("/courses/{cours}/questions/valider-brouillons", tags=["professeur"])
    def valider_brouillons(cours: str):
        return {"validees": depot.valider_brouillons(cours)}

    @r.put("/courses/{cours}/publication", tags=["professeur"])
    def publier(cours: str, corps: Publication):
        depot.publier(cours, corps.publie)
        return {"publie": corps.publie}

    @r.get("/courses/{cours}/class-stats", tags=["professeur"])
    def classe(cours: str):
        return agreger(depot.etudiants(cours), depot.graphe(cours), depot.sessions_tuteur(cours))

    @r.post("/courses/{cours}/heatmap", tags=["professeur"])
    def heatmap(cours: str, corps: HeatmapEntree):
        """Carte de chaleur (maîtrise BKT par notion) et groupes d'étudiants (K-means), par pseudonyme."""
        etudiants, g = [depot.etudiant(cours, x) for x in corps.etudiants], depot.graphe(cours)
        return {**carte(etudiants, g), "groupes": regrouper(etudiants, g, date.today())}

    @r.post("/courses/{cours}/risques", tags=["professeur"])
    def risques(cours: str, corps: RisquesEntree):
        """Modèle appris sur OULAD : niveau de risque et raisons, par pseudonyme."""
        if modele_risque is None:
            raise HTTPException(503, "modèle de risque absent : lancer python -m mentora.risque")
        importe = depot.existe(cours)  # cours sans PDF : connexions seulement, pas de quiz
        return {x.id: risque.evaluer_etudiant(modele_risque, risque.variables_mentora(
                    set(x.connexions), depot.etudiant(cours, x.id).reponses if importe else [],
                    corps.aujourdhui, x.depuis))
                for x in corps.etudiants}

    # ---------------------------------------------- commun
    @r.get("/courses/{cours}/graph", tags=["cours"])
    def graphe(cours: str):
        g = depot.graphe(cours)
        niveaux = g.niveaux()
        return [{"id": n.id, "label": n.label, "chapitre": n.chapitre, "page": n.page,
                 "source": n.source, "importance": n.importance, "prerequis": n.prerequis,
                 "niveau": niveaux[n.id], "debloque": len(g.dependants(n.id))}
                for n in g.notions.values()]

    @r.get("/courses/{cours}/search", tags=["cours"])
    def chercher(cours: str, q: str, k: int = 3):
        return [{"fichier": x.passage.fichier, "section": x.passage.section, "page": x.passage.page,
                 "texte": x.passage.texte, "score": round(x.score, 3),
                 "couverture": round(x.couverture, 3)}
                for x in depot.index(cours).chercher(q, max(1, min(k, 20)))]

    @r.post("/courses/{cours}/resume", tags=["cours"])
    def resume(cours: str, corps: ResumeEntree):
        return resumer(corps.phrases, corps.k, depot.index(cours) if depot.existe(cours) else None)

    # ---------------------------------------------- étudiant
    e_ = "/courses/{cours}/etudiants/{id_}"

    @r.get(e_ + "/question-suivante", tags=["étudiant"])
    def question_suivante(cours: str, id_: str, notion: str | None = None):
        depot.exiger_publie(cours)
        e, banque = depot.etudiant(cours, id_), depot.questions(cours, visibles=True)
        if notion is None:
            q = prochaine_question(e, depot.graphe(cours), banque)
        else:  # quiz ciblé : même si la notion est déjà maîtrisée
            vues = {r.question for r in e.reponses}
            vise = 1 + 2 * e.p(notion)
            q = min((q for q in banque if q.notion == notion and q.id not in vues),
                    key=lambda q: (abs(q.difficulte - vise), q.id), default=None)
        return {"question": question_publique(q) if q else None}

    @r.post(e_ + "/reponses", tags=["étudiant"])
    def repondre(cours: str, id_: str, corps: ReponseEntree):
        depot.exiger_publie(cours)
        with depot.verrou:
            q = next((q for q in depot.questions(cours, visibles=True) if q.id == corps.question), None)
            if q is None:
                raise Introuvable("question inconnue")
            e = depot.etudiant(cours, id_)
            bilan = e.repondre(q, corps.choix, duree=corps.duree)
            depot.sauver_etudiant(cours, e)
        bonne = next(i for i, o in enumerate(q.options) if o.correct)
        return {**bilan, "bonne_reponse": bonne,
                "diagnostic": diagnostic(e, depot.graphe(cours), q.notion)}

    @r.get(e_ + "/maitrise", tags=["étudiant"])
    def maitrise(cours: str, id_: str):
        depot.exiger_publie(cours)
        e, g = depot.etudiant(cours, id_), depot.graphe(cours)
        evaluables = {q.notion for q in depot.questions(cours, visibles=True)}
        return {"notions": {n: diagnostic(e, g, n) for n in g.notions},
                "priorites": [{"notion": n, "score": round(s, 3)}
                              for n, s in priorites(e, g, evaluables)]}

    @r.post(e_ + "/planning", tags=["étudiant"])
    def planifier(cours: str, id_: str, corps: PlanningEntree):
        depot.exiger_publie(cours)
        examen = corps.examen
        if examen.tzinfo:  # tout le planning est en heure locale
            examen = examen.astimezone().replace(tzinfo=None)
        dispo = {j: [pl.Creneau(c.heure, c.minutes) for c in cs] for j, cs in corps.disponibilites.items()}
        with depot.verrou:
            plan = pl.planifier(depot.etudiant(cours, id_), depot.graphe(cours),
                                {q.notion for q in depot.questions(cours, visibles=True)},
                                examen, dispo, datetime.now(),
                                [s for s in depot.plan(cours, id_) if s.epinglee])
            depot.sauver_preferences(cours, id_, {
                "examen": examen.isoformat(timespec="minutes"),
                "disponibilites": {str(j): [c.model_dump() for c in cs] for j, cs in corps.disponibilites.items()}})
            depot.sauver_plan(cours, id_, plan["sessions"])
        return {**plan, "sessions": [s.to_dict() for s in plan["sessions"]]}

    @r.get(e_ + "/planning", tags=["étudiant"])
    def lire_planning(cours: str, id_: str):
        depot.exiger_publie(cours)
        plan = depot.plan(cours, id_)
        rate = pl.manquees(plan, depot.etudiant(cours, id_), datetime.now())
        return {"sessions": [{**s.to_dict(), "manquee": s in rate} for s in plan],
                "preferences": depot.preferences(cours, id_)}

    @r.patch(e_ + "/planning", tags=["étudiant"])
    def deplacer_session(cours: str, id_: str, corps: Deplacement):
        depot.exiger_publie(cours)
        if corps.debut.tzinfo or corps.nouveau.tzinfo:
            raise ValueError("heures locales attendues")
        with depot.verrou:
            prefs = depot.preferences(cours, id_)
            examen = datetime.fromisoformat(prefs["examen"]) if prefs else None
            depot.sauver_plan(cours, id_, pl.deplacer(depot.plan(cours, id_), corps.notion, corps.debut,
                                                      corps.nouveau, datetime.now(), examen))
        return {"ok": True}

    @r.get(e_ + "/courbe", tags=["étudiant"])
    def courbe(cours: str, id_: str):
        depot.exiger_publie(cours)
        return pl.courbe(depot.etudiant(cours, id_))

    @r.get("/courses/{cours}/feynman", tags=["étudiant"])
    def notions_feynman(cours: str):
        depot.exiger_publie(cours)
        return list(depot.points(cours))

    @r.post(e_ + "/feynman", tags=["étudiant"])
    def feynman(cours: str, id_: str, corps: FeynmanEntree):
        depot.exiger_publie(cours)
        points = depot.points(cours).get(corps.notion)
        if not points:
            raise Introuvable("aucun point clé validé pour cette notion")
        return Feynman(depot.index(cours), depot.graphe(cours)).analyser(
            corps.notion, corps.texte, [(p, page) for p, page in points])

    # ---------------------------------------------- datasets (écran admin)
    @r.get("/datasets", tags=["admin"])
    def datasets():
        """Ce que les deux datasets apportent : nettoyage, modèle de risque, exercices retenus."""
        risque_json = json.loads(risque.FICHIER_MODELE.read_text(encoding="utf-8")) \
            if risque.FICHIER_MODELE.exists() else None
        mbpp_json = json.loads(ex_code.FICHIER.read_text(encoding="utf-8")) if ex_code.FICHIER.exists() else None
        return {
            "oulad": risque_json and {"source": risque_json["source"], "nettoyage": risque_json.get("nettoyage", []),
                                      "mesures": risque_json["mesures"], "seuil": risque_json["modele"]["seuil"],
                                      "variables": risque_json["modele"]["variables"]},
            "mbpp": mbpp_json and {"source": mbpp_json["source"], "nettoyage": mbpp_json.get("nettoyage", []),
                                   "exclus": mbpp_json["exclus"], "retenus": len(mbpp_json["exercices"]),
                                   "niveaux": {str(n): sum(e["niveau"] == n for e in mbpp_json["exercices"])
                                               for n in (1, 2, 3)}}}

    # ---------------------------------------------- exercices de code (MBPP)
    def exercice_public(e: dict, notions: list[str], suivi: dict) -> dict:
        """Sans la solution."""
        return {"id": e["id"], "enonce": e["enonce"], "squelette": e["squelette"], "tests": e["tests"],
                "niveau": e["niveau"], "notions": notions[:3], "tentatives": suivi["tentatives"].get(str(e["id"]), 0),
                "brouillon": suivi["brouillons"].get(str(e["id"])), "reussi": e["id"] in suivi["reussis"],
                "solution_vue": e["id"] in suivi["solutions_vues"]}

    def exercice_du_cours(cours: str, id_ex: int) -> tuple[dict, list[str]]:
        e = par_id.get(id_ex)
        if e is None:
            raise Introuvable("exercice inconnu")
        return e, ex_code.notions_exercees(set(e["mots_cles"]), depot.graphe(cours), idf)

    @r.get(e_ + "/exercice", tags=["étudiant"])
    def exercice(cours: str, id_: str, notion: str | None = None, nouveau: bool = False):
        """L'exercice en cours, ou un nouvel exercice adapté à la maîtrise de l'étudiant."""
        depot.exiger_publie(cours)
        suivi, g = depot.suivi_code(cours, id_), depot.graphe(cours)
        if notion is not None and notion not in g.notions:
            raise Introuvable("notion inconnue")
        if suivi["courant"] in par_id and not nouveau and notion is None:
            e, ns = exercice_du_cours(cours, suivi["courant"])
            return {"exercice": exercice_public(e, ns, suivi), "reussis": len(suivi["reussis"])}
        et = depot.etudiant(cours, id_)
        evaluables = {ns[0] for e in exercices if (ns := ex_code.notions_exercees(set(e["mots_cles"]), g, idf))}
        prio = [n for n, _ in priorites(et, g, evaluables)]
        deja = set(suivi["reussis"]) | set(suivi["solutions_vues"]) | ({suivi["courant"]} if nouveau else set())
        choix = ex_code.choisir(exercices, g, idf, et.p, notion, prio, deja)
        if choix is None:
            return {"exercice": None, "reussis": len(suivi["reussis"])}
        e, ns = choix
        if notion and notion not in ns[:3]:  # la notion demandée doit être visible
            ns = ns[:2] + [notion]
        suivi["courant"] = e["id"]
        depot.sauver_suivi_code(cours, id_, suivi)
        return {"exercice": exercice_public(e, ns, suivi), "reussis": len(suivi["reussis"])}

    @r.post(e_ + "/exercice/{id_ex}/verifier", tags=["étudiant"])
    def verifier(cours: str, id_: str, id_ex: int, corps: CodeEntree):
        """Exécute le code dans le bac à sable ; première réussite = observation juste pour le BKT."""
        depot.exiger_publie(cours)
        e, ns = exercice_du_cours(cours, id_ex)
        res = executer(corps.code, e["tests"])
        maitrise = None
        with depot.verrou:
            suivi = depot.suivi_code(cours, id_)
            cle = str(id_ex)
            suivi["brouillons"][cle] = corps.code
            suivi["tentatives"][cle] = suivi["tentatives"].get(cle, 0) + 1
            if res.reussi and id_ex not in suivi["reussis"]:
                suivi["reussis"].append(id_ex)
                if ns and id_ex not in suivi["solutions_vues"]:
                    et = depot.etudiant(cours, id_)
                    maitrise = et.observer(f"code-{id_ex}", ns[0], True)
                    depot.sauver_etudiant(cours, et)
            depot.sauver_suivi_code(cours, id_, suivi)
        return {"reussi": res.reussi, "refuse": res.refuse, "erreur": res.erreur, "delai_depasse": res.delai_depasse,
                "tests": [{"test": t, **x} for t, x in zip(e["tests"], res.tests)], "maitrise": maitrise,
                "tentatives": suivi["tentatives"][cle]}

    @r.post(e_ + "/exercice/{id_ex}/solution", tags=["étudiant"])
    def solution(cours: str, id_: str, id_ex: int):
        """Montre la solution officielle ; sans réussite avant, compte comme une erreur pour le BKT."""
        depot.exiger_publie(cours)
        e, ns = exercice_du_cours(cours, id_ex)
        maitrise = None
        with depot.verrou:
            suivi = depot.suivi_code(cours, id_)
            if id_ex not in suivi["solutions_vues"]:
                suivi["solutions_vues"].append(id_ex)
                if ns and id_ex not in suivi["reussis"]:
                    et = depot.etudiant(cours, id_)
                    maitrise = et.observer(f"code-{id_ex}", ns[0], False)
                    depot.sauver_etudiant(cours, et)
                depot.sauver_suivi_code(cours, id_, suivi)
        return {"solution": e["solution"], "maitrise": maitrise}

    def dialoguer(cours: str, id_: str, action) -> dict:
        depot.exiger_publie(cours)
        with depot.verrou:
            s = depot.session_tuteur(cours, id_)
            m = action(depot.tuteur(cours), s)
            depot.sauver_tuteur(cours, id_, s)
        return message_public(m, s)

    @r.post(e_ + "/tuteur", tags=["étudiant"])
    def tuteur(cours: str, id_: str, corps: TuteurEntree):
        return dialoguer(cours, id_, lambda t, s: t.message(s, corps.texte))

    @r.post(e_ + "/tuteur/indice", tags=["étudiant"])
    def indice(cours: str, id_: str):
        return dialoguer(cours, id_, lambda t, s: t.avancer(s))

    app.include_router(r)
    return app


def __getattr__(nom: str):
    # « app » n'est construite (et la base ouverte) que si uvicorn la demande.
    if nom == "app":
        dossier = Path(os.environ.get("MENTORA_DATA") or RACINE / "data" / "courses")
        globals()["app"] = creer_app(Depot(dossier, RACINE / "eval" / "tuteur_corpus.json"))
        return globals()["app"]
    raise AttributeError(nom)
