"""Modèle « étudiant à risque » : régression logistique écrite à la main (NumPy).

Appris sur OULAD (Open University) : à partir de ce qu'un étudiant a fait pendant ses
4 premières semaines, prédire s'il va échouer ou abandonner.

    python -m mentora.risque        # entraîne, mesure, écrit data/modeles/risque.json

Deux jeux de variables :
- COMPLET : tout ce qu'OULAD mesure, dont les clics (référence) ;
- MENTORA : seulement ce que Mentora mesure de la même façon (jours actifs, semaines,
  devoirs, note). C'est ce modèle que l'application utilise.
Le genre, l'âge, la région ou le handicap ne sont jamais utilisés.
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .bkt import auc

BASE_DATASETS = Path(__file__).resolve().parents[2] / "datasets" / "mentora_datasets.db"
FICHIER_MODELE = Path(__file__).resolve().parents[1] / "data" / "modeles" / "risque.json"
JOURS = 28  # fenêtre observée : les 4 premières semaines
# Note moyenne du premier mois dans OULAD (73/100). Sans aucun devoir, on met cette valeur :
# la note devient neutre et c'est la variable « devoirs » qui porte l'absence de travail.
NOTE_NEUTRE = 73

# nom -> phrase affichée au professeur quand cette variable pousse vers le risque
MENTORA = {
    "jours_actifs": "peu de jours de connexion",
    "semaines_actives": "des semaines sans aucune activité",
    "inactif_recemment": "inactif ces derniers jours",
    "devoirs": "peu de séries de quiz terminées",
    "note": "taux de bonnes réponses faible",
}
COMPLET = {**MENTORA, "clics": "peu d'activité sur la plateforme", "clics_quiz": "peu d'entraînement",
           "clics_forum": "absent des échanges", "retard": "devoirs rendus en retard"}


# ------------------------------------------------------------------ variables
def variables(jours_actifs, semaines_actives, derniere_semaine, devoirs, note, clics=0, clics_quiz=0,
              clics_forum=0, retard=0, fenetre: int = JOURS) -> dict[str, float]:
    """Mise à l'échelle commune à OULAD et à Mentora : tout entre 0 et 1 environ.

    fenetre : jours observés (28 = 4 semaines ; l'analyse « quand alerter ? » essaie 7 à 70).
    derniere_semaine : dernière semaine active de la fenêtre (0 à n-1), -1 si aucune.
    note : moyenne sur 100, ou None si aucun devoir (on prend alors NOTE_NEUTRE).
    """
    n = fenetre // 7
    return {
        "jours_actifs": min(jours_actifs, fenetre) / fenetre,
        "semaines_actives": min(semaines_actives, n) / n,
        "inactif_recemment": (n - 1 - derniere_semaine) / n if derniere_semaine >= 0 else 1.0,
        "devoirs": min(devoirs, 2) / 2,
        "note": (NOTE_NEUTRE if note is None else note) / 100,
        "clics": math.log1p(clics) / 8,
        "clics_quiz": math.log1p(clics_quiz) / 6,
        "clics_forum": math.log1p(clics_forum) / 6,
        "retard": math.log1p(retard) / 4,
    }


@dataclass
class Exemples:
    X: dict[str, np.ndarray]          # nom de variable -> colonne
    y: np.ndarray                     # 1 = échec ou abandon
    etudiant: np.ndarray              # identifiant OULAD (pour séparer entraînement / test)
    session: np.ndarray               # « 2013J », « 2014B »…
    # Seulement pour l'audit d'équité : JAMAIS une entrée du modèle.
    profil: dict[str, np.ndarray] = field(default_factory=dict)

    def matrice(self, noms) -> np.ndarray:
        return np.column_stack([self.X[n] for n in noms])

    def sous(self, masque) -> "Exemples":
        return Exemples({n: c[masque] for n, c in self.X.items()}, self.y[masque], self.etudiant[masque],
                        self.session[masque], {n: c[masque] for n, c in self.profil.items()})


def exemples_oulad(base: Path = BASE_DATASETS, jours: int = JOURS) -> Exemples:
    """Une ligne par inscription, sauf les désinscrits avant le jour 0 (rien à observer).

    jours : fenêtre observée depuis le début du cours (multiple de 7).
    """
    semaines = jours // 7
    db = sqlite3.connect(base)
    try:
        lignes = db.execute(f"""
            WITH act AS (
              SELECT module, presentation, etudiant, SUM(jours) jours, COUNT(*) semaines, MAX(semaine) derniere,
                     SUM(clics) clics, SUM(clics_quiz) quiz, SUM(clics_forum) forum
              FROM oulad_activite WHERE semaine BETWEEN 0 AND {semaines - 1} GROUP BY 1, 2, 3),
            dev AS (
              SELECT e.module, e.presentation, r.etudiant, COUNT(*) n, AVG(r.score) note, SUM(r.retard) retard
              FROM oulad_remise r JOIN oulad_evaluation e ON e.id = r.evaluation
              WHERE e.type != 'Exam' AND r.date_remise < {jours} GROUP BY 1, 2, 3)
            SELECT s.etudiant, s.presentation, s.a_risque,
                   COALESCE(a.jours, 0), COALESCE(a.semaines, 0), COALESCE(a.derniere, -1),
                   COALESCE(d.n, 0), d.note, COALESCE(a.clics, 0), COALESCE(a.quiz, 0), COALESCE(a.forum, 0),
                   COALESCE(d.retard, 0), s.genre, s.age, s.handicap, s.imd, s.resultat, s.module
            FROM oulad_etudiant s
            LEFT JOIN act a USING (module, presentation, etudiant)
            LEFT JOIN dev d USING (module, presentation, etudiant)
            WHERE s.date_desinscription IS NULL OR s.date_desinscription > 0
            ORDER BY s.module, s.presentation, s.etudiant""").fetchall()
    finally:
        db.close()
    v = [variables(*l[3:12], fenetre=jours) for l in lignes]
    profil = {nom: np.array([l[12 + i] for l in lignes])
              for i, nom in enumerate(("genre", "age", "handicap", "imd", "resultat", "module"))}
    return Exemples({n: np.array([x[n] for x in v]) for n in COMPLET},
                    np.array([l[2] for l in lignes], dtype=float),
                    np.array([l[0] for l in lignes]), np.array([l[1] for l in lignes]), profil)


# --------------------------------------------------------------------- modèle
@dataclass
class Modele:
    noms: list[str]
    poids: np.ndarray = field(default=None)
    biais: float = 0.0
    moyenne: np.ndarray = field(default=None)
    ecart: np.ndarray = field(default=None)
    seuil: float = 0.5

    def _z(self, X):
        return (X - self.moyenne) / self.ecart

    def entrainer(self, X, y, pas=0.5, tours=3000, l2=1e-3) -> list[float]:
        """Descente de gradient sur la perte logistique (log-loss) + pénalité L2.

        Les variables sont centrées-réduites : un poids se lit alors directement
        comme « l'effet d'un écart-type de cette variable ».
        """
        self.moyenne, self.ecart = X.mean(0), X.std(0) + 1e-9
        Z, n = self._z(X), len(y)
        self.poids, self.biais = np.zeros(Z.shape[1]), 0.0
        pertes = []
        for t in range(tours):
            p = sigmoide(Z @ self.poids + self.biais)
            erreur = p - y
            self.poids -= pas * (Z.T @ erreur / n + l2 * self.poids)
            self.biais -= pas * erreur.mean()
            if t % 100 == 0:
                pertes.append(log_loss(y, p))
        return pertes

    def probabilite(self, X) -> np.ndarray:
        return sigmoide(self._z(X) @ self.poids + self.biais)

    def raisons(self, x: np.ndarray, libelles: dict[str, str], n=2) -> list[str]:
        """Les variables qui poussent le plus cet étudiant vers le risque."""
        contrib = self._z(x) * self.poids
        ordre = np.argsort(-contrib)
        return [libelles[self.noms[i]] for i in ordre[:n] if contrib[i] > 0.1]

    def vers_json(self) -> dict:
        return {"variables": self.noms, "poids": self.poids.round(5).tolist(), "biais": round(self.biais, 5),
                "moyenne": self.moyenne.round(5).tolist(), "ecart": self.ecart.round(5).tolist(),
                "seuil": round(self.seuil, 3)}

    @classmethod
    def depuis_json(cls, d: dict) -> "Modele":
        return cls(d["variables"], np.array(d["poids"]), d["biais"], np.array(d["moyenne"]),
                   np.array(d["ecart"]), d["seuil"])


def sigmoide(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def log_loss(y, p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


# ------------------------------------------------------------------- mesures
def scores(y, p, seuil=0.5) -> dict[str, float]:
    alerte = p >= seuil
    vp = float((alerte & (y == 1)).sum())
    return {"auc": auc(y, p), "exactitude": float((alerte == (y == 1)).mean()),
            "precision": vp / max(alerte.sum(), 1), "rappel": vp / max((y == 1).sum(), 1),
            "alertes": float(alerte.mean())}


def separation_par_etudiant(ex: Exemples, part_test=0.2, graine=7):
    """Un même étudiant (inscrit à 2 modules) reste entièrement d'un côté : pas de fuite."""
    ids = np.unique(ex.etudiant)
    test = set(np.random.default_rng(graine).choice(ids, int(len(ids) * part_test), replace=False))
    masque = np.array([e in test for e in ex.etudiant])
    return ex.sous(~masque), ex.sous(masque)


def seuil_pour_precision(y, p, precision_voulue=0.8) -> float:
    """Le plus petit seuil dont les alertes sont justes au moins 8 fois sur 10."""
    for s in np.arange(0.30, 0.96, 0.01):
        alerte = p >= s
        if alerte.sum() and (y[alerte] == 1).mean() >= precision_voulue:
            return float(round(s, 2))
    return 0.9


def evaluer(base: Path = BASE_DATASETS, bavard=True) -> dict:
    ex = exemples_oulad(base)
    app, test = separation_par_etudiant(ex)
    res = {"exemples": len(ex.y), "entrainement": len(app.y), "test": len(test.y),
           "part_a_risque": round(float(ex.y.mean()), 3)}

    # Règle simple de référence : « à risque si moins de 4 jours de connexion sur 28 »
    regle = (test.X["jours_actifs"] * JOURS < 4).astype(float)
    res["regle_4_jours"] = scores(test.y, regle)
    res["regle_4_jours"]["auc"] = auc(test.y, -test.X["jours_actifs"])

    modeles = {}
    for nom, libelles in (("complet", COMPLET), ("mentora", MENTORA)):
        m = Modele(list(libelles))
        m.entrainer(app.matrice(m.noms), app.y)
        p = m.probabilite(test.matrice(m.noms))
        m.seuil = seuil_pour_precision(app.y, m.probabilite(app.matrice(m.noms)))
        res[nom] = {"a_0_5": scores(test.y, p), "au_seuil": scores(test.y, p, m.seuil), "seuil": m.seuil,
                    "poids": dict(zip(m.noms, m.poids.round(3).tolist()))}
        modeles[nom] = m

    # Validation dans le temps : appris sur 2013, testé sur 2014
    avant, apres = ex.sous(np.char.startswith(ex.session.astype(str), "2013")), \
        ex.sous(np.char.startswith(ex.session.astype(str), "2014"))
    m = Modele(list(MENTORA))
    m.entrainer(avant.matrice(m.noms), avant.y)
    res["mentora_2013_vers_2014"] = scores(apres.y, m.probabilite(apres.matrice(m.noms)))

    if bavard:
        afficher(res)
    return res, modeles["mentora"]


def afficher(res: dict) -> None:
    print(f"{res['exemples']} inscriptions ({res['part_a_risque']:.0%} à risque) : "
          f"{res['entrainement']} pour apprendre, {res['test']} pour tester")
    ligne = lambda nom, s: print(f"  {nom:<34} AUC {s['auc']:.3f}  exactitude {s['exactitude']:.1%}  "
                                 f"précision {s['precision']:.1%}  rappel {s['rappel']:.1%}  "
                                 f"alertes {s['alertes']:.0%}")
    ligne("règle « moins de 4 jours »", res["regle_4_jours"])
    for nom in ("complet", "mentora"):
        ligne(f"modèle {nom} (seuil 0,5)", res[nom]["a_0_5"])
        ligne(f"modèle {nom} (seuil {res[nom]['seuil']})", res[nom]["au_seuil"])
    ligne("modèle mentora 2013 -> 2014", res["mentora_2013_vers_2014"])


# ------------------------------------------------- étudiants de Mentora
TAILLE_SERIE = 5      # une série de quiz = 5 réponses (comme TAILLE_QUIZ du front)
RECUL_MIN = 3         # moins de 3 jours d'historique : trop tôt pour juger
RECUL_FIABLE = 14     # moins de 14 jours : niveau calculé mais « provisoire » (peu de recul)
SURVEILLER = 0.5      # seuil « à surveiller » ; « à risque » = modele.seuil


def variables_mentora(connexions: set[date], reponses: list, aujourdhui: date, depuis: date) -> dict | None:
    """Les 5 variables sur les 28 derniers jours, comme pour OULAD.

    connexions : jours où le compte a utilisé la plateforme (backend) ;
    reponses : réponses aux quiz de ce cours (service IA), avec leur date ISO ;
    depuis : date de création du compte. Renvoie None si l'historique est trop court.
    """
    debut = max(aujourdhui - timedelta(days=JOURS - 1), depuis)
    recul = (aujourdhui - debut).days + 1
    if recul < RECUL_MIN:
        return None
    dans = [r for r in reponses if r.date and debut <= date.fromisoformat(r.date[:10]) <= aujourdhui]
    actifs = {d for d in connexions if debut <= d <= aujourdhui} | {date.fromisoformat(r.date[:10]) for r in dans}
    # semaine 3 = les 7 derniers jours, 0 = il y a 3 à 4 semaines
    semaines = {3 - (aujourdhui - d).days // 7 for d in actifs}
    observees = math.ceil(recul / 7)
    return variables(
        jours_actifs=len(actifs) * JOURS / recul,
        semaines_actives=len(semaines) * 4 / observees,
        derniere_semaine=max(semaines, default=-1),
        devoirs=len(dans) // TAILLE_SERIE,
        note=100 * sum(r.correct for r in dans) / len(dans) if dans else None,
    ) | {"_jours": len(actifs), "_reponses": len(dans), "_derniere": max(actifs).isoformat() if actifs else None,
         "_recul": recul}


def evaluer_etudiant(modele: Modele, v: dict | None) -> dict:
    if v is None:
        return {"niveau": "trop_tot", "probabilite": None, "raisons": []}
    x = np.array([v[n] for n in modele.noms])
    p = float(modele.probabilite(x[None, :])[0])
    niveau = "a_risque" if p >= modele.seuil else "a_surveiller" if p >= SURVEILLER else "ok"
    libelles = {**MENTORA, "inactif_recemment": "aucune activité ces derniers jours"}
    return {"niveau": niveau, "probabilite": round(p, 2),
            "raisons": modele.raisons(x, libelles) if niveau != "ok" else [],
            "jours_actifs": v["_jours"], "reponses": v["_reponses"], "derniere_activite": v["_derniere"],
            "provisoire": v["_recul"] < RECUL_FIABLE, "jours_observes": v["_recul"]}


def charger(fichier: Path = FICHIER_MODELE) -> Modele | None:
    try:
        return Modele.depuis_json(json.loads(fichier.read_text(encoding="utf-8"))["modele"])
    except FileNotFoundError:
        return None


if __name__ == "__main__":
    resultats, modele = evaluer()
    FICHIER_MODELE.parent.mkdir(parents=True, exist_ok=True)
    from .import_datasets import journal
    FICHIER_MODELE.write_text(json.dumps({
        "source": "OULAD (Open University Learning Analytics Dataset), licence CC BY 4.0, 4 premières semaines",
        "modele": modele.vers_json(), "mesures": resultats, "nettoyage": journal("OULAD", BASE_DATASETS)},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Modèle écrit : {FICHIER_MODELE}")
    sys.exit(0)
