"""M6 - Répétition espacée (SM-2) et planning jusqu'à l'examen, codés à la main.

SM-2 (Wozniak) : qualité q de 0 à 5.
  q < 3 : on recommence (n = 0, intervalle 1 jour, EF inchangé)
  q >= 3 : intervalle 1, puis 6, puis intervalle x EF
           EF = max(1,3 ; EF + 0,1 - (5-q)(0,08 + (5-q)0,02))
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta

from .bkt import niveau
from .etudiant import Etudiant, priorites
from .notions import Graphe

BLOC = 12          # minutes par notion
FENETRE_FINALE = 3  # derniers jours : révision générale


@dataclass(frozen=True)
class Carte:
    jour: date           # dernière révision
    n: int = 0           # réussites consécutives
    intervalle: int = 0  # jours
    ef: float = 2.5

    @property
    def echeance(self) -> date:
        return self.jour + timedelta(days=self.intervalle)


@dataclass(frozen=True)
class Creneau:
    heure: str    # « 18:00 »
    minutes: int

    def __post_init__(self):
        time.fromisoformat(self.heure)
        if self.minutes < BLOC:
            raise ValueError(f"un créneau dure au moins {BLOC} minutes")


@dataclass(frozen=True)
class Session:
    debut: datetime
    minutes: int
    notion: str
    type: str  # « decouverte » ou « revision »
    epinglee: bool = False  # déplacée à la main : gardée au recalcul

    def to_dict(self) -> dict:
        return {**asdict(self), "debut": self.debut.isoformat(timespec="minutes")}


def qualite(correct: bool, duree: float | None = None) -> int:
    """Convertit une réponse en qualité SM-2 (durée en secondes)."""
    if not correct:
        return 1
    if duree is None:
        return 4
    return 5 if duree <= 20 else 4 if duree <= 60 else 3


def reviser(carte: Carte | None, q: int, jour: date) -> Carte:
    if not 0 <= q <= 5:
        raise ValueError("qualité hors de 0..5")
    c = carte or Carte(jour)
    if q < 3:
        return replace(c, jour=jour, n=0, intervalle=1)
    intervalle = 1 if c.n == 0 else 6 if c.n == 1 else round(c.intervalle * c.ef)
    ef = max(1.3, c.ef + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    return Carte(jour, c.n + 1, intervalle, ef)


def cartes(e: Etudiant) -> dict[str, Carte]:
    """Rejoue l'historique : une révision par notion et par jour (qualité moyenne)."""
    groupes: dict[tuple[date, str], list[int]] = defaultdict(list)
    for r in e.reponses:
        if r.date and r.compte:
            jour = datetime.fromisoformat(r.date).date()
            groupes[(jour, r.notion)].append(qualite(r.correct, r.duree))
    resultat: dict[str, Carte] = {}
    for (jour, notion), qs in sorted(groupes.items()):
        resultat[notion] = reviser(resultat.get(notion), int(sum(qs) / len(qs) + 0.5), jour)
    return resultat


def planifier(e: Etudiant, graphe: Graphe, evaluables: set[str], examen: datetime,
              disponibilites: dict[int, list[Creneau]], maintenant: datetime,
              epinglees: list[Session] | None = None) -> dict:
    """disponibilites : 0 = lundi ... 6 = dimanche.

    Chaque session prévue est supposée réussie (q = 4) pour placer la suivante ;
    le planning est recalculé avec les vraies réponses.
    """
    if examen <= maintenant:
        raise ValueError("la date d'examen est passée")
    veille = examen.date() - timedelta(days=1)
    finale = examen.date() - timedelta(days=FENETRE_FINALE)
    score = dict(priorites(e, graphe, evaluables))
    etat = {n: c for n, c in cartes(e).items() if n in graphe.notions}
    rang = list(score)  # déjà trié par priorité
    # À découvrir : jamais révisées, et dont les prérequis évaluables passent avant.
    nouvelles = [n for n in rang if n not in etat]

    def prete(n: str) -> bool:
        return all(a in etat or niveau(e.p(a)) == "maitrisee"
                   for a in graphe.ancetres(n) if a in evaluables)

    def urgence(n: str) -> tuple:
        return (min(etat[n].echeance, veille), -score.get(n, 0), n)

    fixes = [s for s in epinglees or [] if s.notion in graphe.notions and maintenant <= s.debut
             and s.debut + timedelta(minutes=s.minutes) <= examen]
    sessions: list[Session] = []
    jour = maintenant.date()
    while jour <= examen.date():
        faites: set[str] = {n for n, c in etat.items() if c.jour == jour}
        du_jour = [s for s in fixes if s.debut.date() == jour]
        for s in du_jour:
            sessions.append(s)
            faites.add(s.notion)
            etat[s.notion] = reviser(etat.get(s.notion), 4, jour)
            if s.notion in nouvelles:
                nouvelles.remove(s.notion)
        for cr in sorted(disponibilites.get(jour.weekday(), []), key=lambda c: c.heure):
            debut = datetime.combine(jour, time.fromisoformat(cr.heure))
            nb, decouverte_faite = cr.minutes // BLOC, False
            for i in range(nb):
                h = debut + timedelta(minutes=i * BLOC)
                if h < maintenant or h + timedelta(minutes=BLOC) > examen:
                    continue
                if any(h < s.debut + timedelta(minutes=s.minutes) and s.debut < h + timedelta(minutes=BLOC)
                       for s in du_jour):
                    continue
                # Rien de nouveau la veille ni le jour de l'examen.
                neuve = next((n for n in nouvelles if prete(n)), None) if jour < veille else None
                dues = sorted((n for n, c in etat.items() if n not in faites
                               and min(c.echeance, veille) <= jour), key=urgence)
                if not dues and not neuve and jour >= finale:
                    dues = sorted((n for n, c in etat.items() if n not in faites and c.jour < finale),
                                  key=urgence)
                # Le dernier bloc est réservé à une découverte s'il n'y en a pas eu.
                reserve = neuve and not decouverte_faite and i == nb - 1
                if dues and not reserve:
                    n, type_ = dues[0], "revision"
                elif neuve:
                    n, type_ = neuve, "decouverte"
                    nouvelles.remove(n)
                    decouverte_faite = True
                else:
                    continue
                sessions.append(Session(h, BLOC, n, type_))
                etat[n] = reviser(etat.get(n), 4, jour)
                faites.add(n)
        jour += timedelta(days=1)

    return {
        "sessions": sorted(sessions, key=lambda s: s.debut),
        "non_couvertes": nouvelles,
        # Encore dues la veille après toutes les sessions possibles.
        "revisions_non_placees": sorted(n for n, c in etat.items() if c.echeance <= veille),
        "minutes": sum(s.minutes for s in sessions),
    }


def deplacer(sessions: list[Session], notion: str, debut: datetime, nouveau: datetime,
             maintenant: datetime, examen: datetime | None) -> list[Session]:
    """Déplace une session à venir ; refuse chevauchement et doublon du jour."""
    s = next((x for x in sessions if x.notion == notion and x.debut == debut), None)
    if s is None:
        raise ValueError("session introuvable")
    if debut < maintenant or nouveau < maintenant:
        raise ValueError("on ne déplace que des sessions à venir, vers le futur")
    fin = nouveau + timedelta(minutes=s.minutes)
    if examen and fin > examen:
        raise ValueError("cette date est après l'examen")
    autres = [x for x in sessions if x is not s]
    if any(x.debut < fin and nouveau < x.debut + timedelta(minutes=x.minutes) for x in autres):
        raise ValueError("une autre session occupe déjà ce créneau")
    if any(x.notion == notion and x.debut.date() == nouveau.date() for x in autres):
        raise ValueError("cette notion est déjà prévue ce jour-là")
    return sorted(autres + [replace(s, debut=nouveau, epinglee=True)], key=lambda x: x.debut)


def courbe(e: Etudiant, jours: int = 30, aujourd_hui: date | None = None) -> list[dict]:
    """Évolution observée, jour par jour : notions évaluées, maîtrisées, réponses."""
    fin = aujourd_hui or date.today()
    datees = sorted((r for r in e.reponses if r.date), key=lambda r: r.date)
    etat, resultat, i = {}, [], 0
    for k in range(jours - 1, -1, -1):
        j, nb = fin - timedelta(days=k), 0
        while i < len(datees) and datetime.fromisoformat(datees[i].date).date() <= j:
            r = datees[i]
            if r.compte:
                etat[r.notion] = r.apres
            nb += datetime.fromisoformat(r.date).date() == j
            i += 1
        resultat.append({"jour": j.isoformat(), "evaluees": len(etat), "reponses": nb,
                         "maitrisees": sum(niveau(p) == "maitrisee" for p in etat.values())})
    return resultat


def manquees(sessions: list[Session], e: Etudiant, maintenant: datetime) -> list[Session]:
    """Sessions passées sans aucune réponse sur la notion ce jour-là."""
    faites = {(datetime.fromisoformat(r.date).date(), r.notion) for r in e.reponses if r.date}
    return [s for s in sessions if s.debut + timedelta(minutes=s.minutes) < maintenant
            and (s.debut.date(), s.notion) not in faites]
