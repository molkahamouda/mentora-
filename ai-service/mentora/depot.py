"""Stockage par cours (base SQL) et opérations du professeur.

data/courses/mentora_ia.db : toutes les données ; data/courses/<id>/pdf/ : les PDF.
"""
from __future__ import annotations

import json
import re
import threading
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .base import Base
from .bayes import NaiveBayes
from .bm25 import IndexBM25
from .etudiant import Etudiant, Reponse, verifier_id
from .extraction import Passage, extraire_pdf
from .feynman import Feynman
from .notions import Graphe, Notion, construire
from .planning import Session
from .questions import Option, Question, controler, generer
from .tuteur import SessionTuteur, Tuteur

VISIBLES = ("validée", "modifiée")


class Introuvable(Exception):
    pass


class Conflit(Exception):
    pass


def ordre_naturel(chemin: Path) -> list:
    """« Chapitre1 » avant « Chapitre 2 » avant « Chapitre 10 »."""
    return [int(x) if x.isdigit() else x.strip().lower()
            for x in re.split(r"(\d+)", chemin.stem)]


class Depot:
    def __init__(self, racine: Path, corpus: Path):
        self.racine, self.corpus = Path(racine), Path(corpus)
        self.verrou = threading.RLock()  # un seul processus écrit
        self.base = Base(self.racine / "mentora_ia.db")

    def dossier(self, cours: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", cours):
            raise ValueError("identifiant de cours invalide")
        return self.racine / cours

    @contextmanager
    def _cours(self, cours: str):
        """Transaction sur un cours existant."""
        self.dossier(cours)
        with self.base.transaction() as c:
            if c.execute("SELECT 1 FROM cours WHERE id=?", (cours,)).fetchone() is None:
                raise Introuvable("cours inconnu")
            yield c

    def existe(self, cours: str) -> bool:
        self.dossier(cours)
        with self.base.transaction() as c:
            return c.execute("SELECT 1 FROM cours WHERE id=?", (cours,)).fetchone() is not None

    # ------------------------------------------------ lecture
    def index(self, cours: str) -> IndexBM25:
        with self._cours(cours) as c:
            lignes = c.execute("SELECT * FROM passage WHERE cours=? ORDER BY ordre", (cours,)).fetchall()
        return IndexBM25([Passage(x["id"], x["fichier"], x["chapitre"], x["section"], x["page"], x["page_fin"],
                                  x["texte"], x["code"], json.loads(x["cellules"])) for x in lignes])

    def graphe(self, cours: str) -> Graphe:
        with self._cours(cours) as c:
            ns = c.execute("SELECT * FROM notion WHERE cours=? ORDER BY ordre", (cours,)).fetchall()
            pre: dict[str, list[str]] = {}
            for x in c.execute("SELECT avant, apres FROM prerequis WHERE cours=? ORDER BY apres, ordre", (cours,)):
                pre.setdefault(x["apres"], []).append(x["avant"])
        return Graphe([Notion(x["id"], x["label"], json.loads(x["termes"]), x["chapitre"], x["fichier"], x["section"],
                              x["page"], x["source"], x["importance"], pre.get(x["id"], [])) for x in ns])

    def questions(self, cours: str, visibles: bool = False) -> list[Question]:
        with self._cours(cours) as c:
            qs = c.execute("SELECT * FROM question WHERE cours=? ORDER BY ordre", (cours,)).fetchall()
            choix: dict[str, list[Option]] = {}
            for x in c.execute("SELECT * FROM choix_question WHERE cours=? ORDER BY question, ordre", (cours,)):
                choix.setdefault(x["question"], []).append(
                    Option(x["texte"], bool(x["correct"]), x["erreur"], x["explication"]))
        return [Question(x["id"], x["type"], x["notion"], x["difficulte"], x["enonce"], x["code"],
                         choix.get(x["id"], []), x["fichier"], x["page"], x["etat"])
                for x in qs if not visibles or x["etat"] in VISIBLES]

    def etat(self, cours: str) -> dict:
        with self._cours(cours) as c:
            x = c.execute("SELECT publie, modifie FROM cours WHERE id=?", (cours,)).fetchone()
            return {"publie": bool(x["publie"]), "modifie": bool(x["modifie"])}

    def fichiers(self, cours: str) -> list[str]:
        with self._cours(cours) as c:
            noms = {x[0] for x in c.execute("SELECT DISTINCT fichier FROM passage WHERE cours=?", (cours,))}
        return sorted(noms, key=lambda n: ordre_naturel(Path(n)))

    def exiger_publie(self, cours: str) -> None:
        if not self.etat(cours)["publie"]:
            raise Conflit("cours non publié")

    def tuteur(self, cours: str) -> Tuteur:
        corpus = json.loads(self.corpus.read_text(encoding="utf-8"))
        return Tuteur(self.index(cours), self.graphe(cours),
                      NaiveBayes([(t, c) for c, ts in corpus.items() for t in ts]),
                      self.questions(cours, visibles=True))

    # ------------------------------------------------ écriture
    def _marquer(self, cours: str, publie: bool | None = None, modifie: bool | None = None) -> None:
        with self._cours(cours) as c:
            if publie is not None:
                c.execute("UPDATE cours SET publie=? WHERE id=?", (publie, cours))
            if modifie is not None:
                c.execute("UPDATE cours SET modifie=? WHERE id=?", (modifie, cours))

    def _ecrire_graphe(self, c, cours: str, g: Graphe) -> None:
        c.execute("DELETE FROM prerequis WHERE cours=?", (cours,))
        c.execute("DELETE FROM notion WHERE cours=?", (cours,))
        ns = list(g.notions.values())
        self.base.inserer(c, "notion", [
            {"cours": cours, "id": n.id, "ordre": i, "label": n.label,
             "termes": json.dumps(n.termes, ensure_ascii=False), "chapitre": n.chapitre, "fichier": n.fichier,
             "section": n.section, "page": n.page, "source": n.source, "importance": n.importance}
            for i, n in enumerate(ns)])
        self.base.inserer(c, "prerequis", [{"cours": cours, "avant": p, "apres": n.id, "ordre": i}
                                           for n in ns for i, p in enumerate(n.prerequis)])

    def _ecrire_questions(self, c, cours: str, qs: list[Question]) -> None:
        c.execute("DELETE FROM question WHERE cours=?", (cours,))  # et ses choix (CASCADE)
        self.base.inserer(c, "question", [
            {"cours": cours, "id": q.id, "ordre": i, "type": q.type, "notion": q.notion, "difficulte": q.difficulte,
             "enonce": q.enonce, "code": q.code, "fichier": q.fichier, "page": q.page, "etat": q.etat}
            for i, q in enumerate(qs)])
        self.base.inserer(c, "choix_question", [
            {"cours": cours, "question": q.id, "ordre": i, "texte": o.texte, "correct": o.correct,
             "erreur": o.erreur, "explication": o.explication} for q in qs for i, o in enumerate(q.options)])

    def _ecrire_points(self, c, cours: str, points: dict) -> None:
        c.execute("DELETE FROM point_cle WHERE cours=?", (cours,))
        self.base.inserer(c, "point_cle", [{"cours": cours, "notion": n, "ordre": i, "texte": t, "page": p}
                                           for n, ps in points.items() for i, (t, p) in enumerate(ps)])

    def _ecrire_cours(self, cours: str, passages: list[Passage], g: Graphe, qs: list[Question],
                      points: dict, publie: bool, modifie: bool) -> None:
        with self.base.transaction() as c:
            c.execute("INSERT INTO cours VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET publie=excluded.publie, "
                      "modifie=excluded.modifie", (cours, publie, modifie))
            c.execute("DELETE FROM passage WHERE cours=?", (cours,))
            self.base.inserer(c, "passage", [
                {**p.to_dict(), "cours": cours, "ordre": i, "cellules": json.dumps(p.cellules, ensure_ascii=False)}
                for i, p in enumerate(passages)])
            self._ecrire_points(c, cours, {})
            self._ecrire_graphe(c, cours, g)
            self._ecrire_questions(c, cours, qs)
            self._ecrire_points(c, cours, points)

    def _sauver_graphe(self, cours: str, g: Graphe) -> None:
        with self._cours(cours) as c:
            self._ecrire_graphe(c, cours, g)
            self._marquer(cours, modifie=True)

    def _sauver_questions(self, cours: str, qs: list[Question]) -> None:
        with self._cours(cours) as c:
            self._ecrire_questions(c, cours, qs)
            self._marquer(cours, modifie=True)

    def importer(self, cours: str, fichiers: list[tuple[str, bytes]], remplacer: bool = False) -> dict:
        """Ajoute des PDF puis recalcule notions et questions."""
        with self.verrou:
            d = self.dossier(cours)
            if self.existe(cours) and not remplacer:
                etat = self.etat(cours)
                if etat["modifie"] or etat["publie"]:
                    raise Conflit("ce cours a été modifié ou publié : réimporter avec remplacer=true")
            pdf = d / "pdf"
            # Tout est lu en mémoire avant la première écriture.
            contenus = {p.name: p.read_bytes() for p in pdf.glob("*.pdf")}
            nouveaux: dict[str, bytes] = {}
            for nom, contenu in fichiers:
                base = re.sub(r"[^\w .()-]", "_", Path(nom.replace("\\", "/")).name)
                if not base.lower().endswith(".pdf") or not contenu.startswith(b"%PDF"):
                    raise ValueError(f"{base} : ce n'est pas un PDF")
                nouveaux[base] = contenu
            contenus |= nouveaux
            passages = []
            for nom in sorted(contenus, key=lambda n: ordre_naturel(Path(n))):
                try:
                    passages += extraire_pdf(nom, contenus[nom])
                except Exception as e:
                    raise ValueError(f"{nom} : lecture impossible ({e})") from e
            if not passages:
                raise ValueError("aucun PDF")
            pdf.mkdir(parents=True, exist_ok=True)
            for nom, contenu in nouveaux.items():
                (pdf / nom).write_bytes(contenu)
            g = construire(passages)
            qs = generer(g, passages)
            self._ecrire_cours(cours, passages, g, qs, {}, publie=False, modifie=False)
            return {"fichiers": sorted(contenus), "passages": len(passages), "notions": len(g.notions),
                    "prerequis": sum(len(n.prerequis) for n in g.notions.values()), "questions": len(qs)}

    def points(self, cours: str) -> dict[str, list[list]]:
        """Points clés Feynman validés par le professeur : {notion: [[texte, page]]}."""
        resultat: dict[str, list[list]] = {}
        with self._cours(cours) as c:
            for x in c.execute("SELECT * FROM point_cle WHERE cours=? ORDER BY rowid", (cours,)):
                resultat.setdefault(x["notion"], []).append([x["texte"], x["page"]])
        return resultat

    def valider_points(self, cours: str, notion: str, points: list[str]) -> None:
        with self.verrou:
            g = self.graphe(cours)
            self._notion(g, notion)
            propres = [" ".join(p.split()) for p in points]
            if propres and (len(propres) < 2 or any(len(p) < 10 for p in propres)
                            or len(set(propres)) < len(propres)):
                raise ValueError("il faut au moins 2 points différents, de 10 caractères ou plus")
            pages = dict(Feynman(self.index(cours), g).points(g.notions[notion]))
            tous = self.points(cours)
            tous.pop(notion, None)
            if propres:
                tous[notion] = [[p, pages.get(p, g.notions[notion].page)] for p in propres]
            self._sauver_points(cours, tous)

    def _sauver_points(self, cours: str, points: dict) -> None:
        with self._cours(cours) as c:
            self._ecrire_points(c, cours, points)
            self._marquer(cours, modifie=True)

    def _notion(self, g: Graphe, *ids: str) -> None:
        for i in ids:
            if i not in g.notions:
                raise Introuvable(f"notion inconnue : {i}")

    def renommer(self, cours: str, notion: str, label: str) -> None:
        with self.verrou:
            g = self.graphe(cours)
            self._notion(g, notion)
            if not label.strip():
                raise ValueError("nom vide")
            g.notions[notion].label = label.strip()
            self._sauver_graphe(cours, g)

    def supprimer(self, cours: str, notion: str) -> None:
        with self.verrou, self._cours(cours):
            g = self.graphe(cours)
            self._notion(g, notion)
            g.supprimer(notion)
            self._sauver_graphe(cours, g)
            self._sauver_questions(cours, [q for q in self.questions(cours) if q.notion != notion])
            self._sauver_points(cours, {n: p for n, p in self.points(cours).items() if n != notion})

    def fusionner(self, cours: str, source: str, cible: str) -> None:
        with self.verrou, self._cours(cours):
            g = self.graphe(cours)
            self._notion(g, source, cible)
            g.fusionner(source, cible)
            qs = self.questions(cours)
            for q in qs:
                if q.notion == source:
                    q.notion = cible
            self._sauver_graphe(cours, g)
            self._sauver_questions(cours, qs)
            points = self.points(cours)
            herites = points.pop(source, [])
            if herites:
                points[cible] = points.get(cible, []) + herites
                self._sauver_points(cours, points)

    def lier(self, cours: str, avant: str, apres: str, ajouter: bool) -> None:
        with self.verrou:
            g = self.graphe(cours)
            self._notion(g, avant, apres)
            if ajouter:
                g.ajouter_lien(avant, apres)
            elif avant in g.notions[apres].prerequis:
                g.notions[apres].prerequis.remove(avant)
            else:
                raise Introuvable("lien inconnu")
            self._sauver_graphe(cours, g)

    def modifier_question(self, cours: str, id_: str, etat: str | None, enonce: str | None) -> Question:
        with self.verrou:
            qs = self.questions(cours)
            q = next((q for q in qs if q.id == id_), None)
            if q is None:
                raise Introuvable("question inconnue")
            if enonce is not None:
                q.enonce, q.etat = enonce, "modifiée"
            if etat is not None and not (enonce is not None and etat == "validée"):
                q.etat = etat
            if defauts := controler(q):
                raise ValueError(" ; ".join(defauts))
            self._sauver_questions(cours, qs)
            return q

    def valider_brouillons(self, cours: str) -> int:
        with self.verrou:
            qs = self.questions(cours)
            brouillons = [q for q in qs if q.etat == "brouillon"]
            for q in brouillons:
                q.etat = "validée"
            self._sauver_questions(cours, qs)
            return len(brouillons)

    def publier(self, cours: str, publie: bool) -> None:
        with self.verrou:
            if publie and not self.questions(cours, visibles=True):
                raise Conflit("aucune question validée")
            self._marquer(cours, publie=publie)

    # ------------------------------------------------ étudiants
    def etudiant(self, cours: str, id_: str) -> Etudiant:
        verifier_id(id_)
        with self._cours(cours) as c:
            cle = (cours, id_)
            m = c.execute("SELECT notion, p FROM maitrise WHERE cours=? AND etudiant=? ORDER BY ordre", cle).fetchall()
            rs = c.execute("SELECT * FROM reponse WHERE cours=? AND etudiant=? ORDER BY ordre", cle).fetchall()
        return Etudiant(id_, {x["notion"]: x["p"] for x in m},
                        [Reponse(x["question"], x["notion"], x["choix"], bool(x["correct"]), x["erreur"], x["avant"],
                                 x["apres"], bool(x["compte"]), x["date"], x["duree"]) for x in rs])

    def sauver_etudiant(self, cours: str, e: Etudiant) -> None:
        verifier_id(e.id)
        with self._cours(cours) as c:
            for table in ("maitrise", "reponse"):
                c.execute(f"DELETE FROM {table} WHERE cours=? AND etudiant=?", (cours, e.id))
            self.base.inserer(c, "maitrise", [{"cours": cours, "etudiant": e.id, "notion": n, "p": p, "ordre": i}
                                              for i, (n, p) in enumerate(e.maitrise.items())])
            self.base.inserer(c, "reponse", [{"cours": cours, "etudiant": e.id, "ordre": i, **asdict(r)}
                                             for i, r in enumerate(e.reponses)])

    def etudiants(self, cours: str) -> list[Etudiant]:
        with self._cours(cours) as c:
            ids = [x[0] for x in c.execute("SELECT DISTINCT etudiant FROM reponse WHERE cours=? ORDER BY 1", (cours,))]
            return [self.etudiant(cours, i) for i in ids]

    # ------------------------------------------------ planning
    def plan(self, cours: str, id_: str) -> list[Session]:
        verifier_id(id_)
        with self._cours(cours) as c:
            lignes = c.execute("SELECT * FROM session_revision WHERE cours=? AND etudiant=? ORDER BY debut",
                               (cours, id_)).fetchall()
        return [Session(datetime.fromisoformat(x["debut"]), x["minutes"], x["notion"], x["type"], bool(x["epinglee"]))
                for x in lignes]

    def sauver_plan(self, cours: str, id_: str, plan: list[Session]) -> None:
        verifier_id(id_)
        with self._cours(cours) as c:
            c.execute("DELETE FROM session_revision WHERE cours=? AND etudiant=?", (cours, id_))
            self.base.inserer(c, "session_revision",
                              [{"cours": cours, "etudiant": id_, **s.to_dict()} for s in plan])

    def _document(self, table: str, cours: str, id_: str) -> dict | None:
        verifier_id(id_)
        with self._cours(cours) as c:
            x = c.execute(f"SELECT contenu FROM {table} WHERE cours=? AND etudiant=?", (cours, id_)).fetchone()
        return json.loads(x["contenu"]) if x else None

    def _sauver_document(self, table: str, cours: str, id_: str, contenu: dict) -> None:
        verifier_id(id_)
        with self._cours(cours) as c:
            c.execute(f"INSERT INTO {table} VALUES (?,?,?) ON CONFLICT(cours, etudiant) DO UPDATE SET "
                      "contenu=excluded.contenu", (cours, id_, json.dumps(contenu, ensure_ascii=False)))

    def preferences(self, cours: str, id_: str) -> dict | None:
        return self._document("preference", cours, id_)

    def sauver_preferences(self, cours: str, id_: str, contenu: dict) -> None:
        self._sauver_document("preference", cours, id_, contenu)

    # ------------------------------------------------ exercices de code
    def suivi_code(self, cours: str, id_: str) -> dict:
        return self._document("exercice_code", cours, id_) or {
            "courant": None, "brouillons": {}, "tentatives": {}, "reussis": [], "solutions_vues": []}

    def sauver_suivi_code(self, cours: str, id_: str, suivi: dict) -> None:
        self._sauver_document("exercice_code", cours, id_, suivi)

    # ------------------------------------------------ tuteur
    def session_tuteur(self, cours: str, id_: str) -> SessionTuteur:
        d = self._document("session_tuteur", cours, id_)
        if d is None:
            return SessionTuteur()
        s = SessionTuteur(**d)
        # Le professeur a pu supprimer la notion, ou réimporter le cours.
        g, passages = self.graphe(cours), {p.id for p in self.index(cours).passages}
        if s.notion and (s.notion not in g.notions or s.passage not in passages):
            s = SessionTuteur(journal=s.journal, questions=s.questions)
        if s.proposition and (s.proposition[0] not in g.notions or s.proposition[1] not in passages):
            s.proposition = None
        return s

    def sauver_tuteur(self, cours: str, id_: str, s: SessionTuteur) -> None:
        self._sauver_document("session_tuteur", cours, id_, asdict(s))

    def sessions_tuteur(self, cours: str) -> dict[str, SessionTuteur]:
        with self._cours(cours) as c:
            return {x["etudiant"]: SessionTuteur(**json.loads(x["contenu"])) for x in
                    c.execute("SELECT etudiant, contenu FROM session_tuteur WHERE cours=?", (cours,)).fetchall()}
