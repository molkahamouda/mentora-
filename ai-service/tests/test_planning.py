import random
from datetime import date, datetime, timedelta

import pytest
from mentora.etudiant import Etudiant, Reponse
from mentora.notions import Graphe, Notion
from mentora.planning import BLOC, Carte, Creneau, Session, cartes, courbe, deplacer, manquees, planifier, qualite, reviser

LUNDI = datetime(2026, 11, 30, 8, 0)
SOIR = {j: [Creneau("18:00", 45)] for j in range(7)}


def notion(i, prerequis=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(prerequis))


def reponse(n, quand, correct=True, duree=None, compte=True):
    return Reponse("q", n, 0, correct, "", 0.3, 0.5, compte, quand.isoformat(), duree)


@pytest.fixture
def graphe():
    return Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b"])])


def test_sm2_suite_de_reference():
    # q = 4 laisse EF à 2,5 : intervalles 1, 6, 15, 38 (37,5 arrondi au pair).
    c, j, vus = None, date(2026, 1, 1), []
    for _ in range(4):
        c = reviser(c, 4, j)
        vus.append(c.intervalle)
    assert vus == [1, 6, 15, 38] and c.ef == pytest.approx(2.5)


def test_sm2_echec_et_plancher():
    c = reviser(Carte(date(2026, 1, 1), 3, 15, 2.5), 2, date(2026, 1, 16))
    assert (c.n, c.intervalle, c.ef) == (0, 1, 2.5)
    for _ in range(30):
        c = reviser(c, 3, date(2026, 1, 16))
    assert c.ef == 1.3
    with pytest.raises(ValueError):
        reviser(c, 6, date(2026, 1, 1))


def test_qualite():
    assert [qualite(True, d) for d in (None, 20, 60, 61)] == [4, 5, 4, 3]
    assert qualite(False, 5) == 1


def test_une_seule_revision_par_jour():
    e = Etudiant("x", reponses=[reponse("a", LUNDI) for _ in range(5)]
                 + [reponse("b", LUNDI, compte=False)])
    assert set(cartes(e)) == {"a"}
    assert cartes(e)["a"].n == 1 and cartes(e)["a"].intervalle == 1


def test_prerequis_avant(graphe):
    plan = planifier(Etudiant("x"), graphe, {"a", "b", "c"}, LUNDI + timedelta(days=14), SOIR, LUNDI)
    decouvertes = [s.notion for s in plan["sessions"] if s.type == "decouverte"]
    assert decouvertes == ["a", "b", "c"] and plan["non_couvertes"] == []


def test_maitrisee_sans_decouverte(graphe):
    e = Etudiant("x", maitrise={"a": 0.95})
    plan = planifier(e, graphe, {"a", "b", "c"}, LUNDI + timedelta(days=14), SOIR, LUNDI)
    assert "a" not in {s.notion for s in plan["sessions"]}
    assert "c" in {s.notion for s in plan["sessions"]}


def test_manque_de_temps_signale():
    g = Graphe([notion(f"n{i}") for i in range(40)])
    plan = planifier(Etudiant("x"), g, set(g.notions), LUNDI + timedelta(days=4), SOIR, LUNDI)
    assert plan["non_couvertes"]


def test_revision_due_non_placee_signalee():
    # Découvertes lundi, dues mardi (veille) : un seul bloc mardi pour trois notions.
    g = Graphe([notion(i) for i in "abc"])
    dispo = {0: [Creneau("18:00", 36)], 1: [Creneau("18:00", 12)]}
    plan = planifier(Etudiant("x"), g, set("abc"), datetime(2026, 12, 2, 9), dispo, LUNDI)
    assert len(plan["sessions"]) == 4 and plan["revisions_non_placees"] == ["b", "c"]


def test_erreurs_de_saisie(graphe):
    with pytest.raises(ValueError):
        planifier(Etudiant("x"), graphe, {"a"}, LUNDI, SOIR, LUNDI)
    for h, m in (("25:00", 45), ("18:00", 5)):
        with pytest.raises(ValueError):
            Creneau(h, m)
    vide = planifier(Etudiant("x"), graphe, {"a"}, LUNDI + timedelta(days=5), {}, LUNDI)
    assert vide["sessions"] == [] and vide["non_couvertes"] == ["a"]


def test_session_manquee_replanifiee_sans_penalite(graphe):
    examen = LUNDI + timedelta(days=14)
    e = Etudiant("x")
    plan = planifier(e, graphe, {"a", "b", "c"}, examen, SOIR, LUNDI)["sessions"]
    mardi = LUNDI + timedelta(days=1)
    rate = manquees(plan, e, mardi)
    assert [s.notion for s in rate] == ["a", "b", "c"] and e.maitrise == {}
    nouveau = planifier(e, graphe, {"a", "b", "c"}, examen, SOIR, mardi)["sessions"]
    assert nouveau[0].notion == "a" and nouveau[0].debut.date() == mardi.date()
    # Même charge quotidienne : on ne double pas pour « rattraper ».
    assert sum(s.debut.date() == mardi.date() for s in nouveau) <= 45 // BLOC
    e.reponses.append(reponse("a", plan[0].debut))
    assert [s.notion for s in manquees(plan, e, mardi)] == ["b", "c"]


def test_proprietes_sur_100_cas_aleatoires():
    for graine in range(100):
        r = random.Random(graine)
        ids = [f"n{i}" for i in range(r.randint(1, 25))]
        g = Graphe([notion(i, r.sample(ids[:k], min(k, r.randint(0, 2)))) for k, i in enumerate(ids)])
        dispo = {j: [Creneau("18:00", r.choice([12, 45, 90]))] for j in range(7) if r.random() < 0.7}
        examen = LUNDI + timedelta(days=r.randint(1, 30), hours=r.randint(0, 12))
        e = Etudiant("x", reponses=[reponse(i, LUNDI - timedelta(days=r.randint(0, 9)), r.random() < .6)
                                    for i in ids if r.random() < .4])
        plan = planifier(e, g, set(ids), examen, dispo, LUNDI)
        s = plan["sessions"]
        debuts = [x.debut for x in s]
        assert debuts == sorted(set(debuts))  # pas de chevauchement
        assert all(x.debut >= LUNDI and x.debut + timedelta(minutes=BLOC) <= examen for x in s)
        assert all(x.debut.weekday() in dispo for x in s)
        assert len({(x.debut.date(), x.notion) for x in s}) == len(s)  # 1 fois par jour
        dec = {x.notion: x.debut for x in s if x.type == "decouverte"}
        for n, d in dec.items():
            assert all(a not in dec or dec[a] < d for a in g.ancetres(n))
            assert d.date() < examen.date() - timedelta(days=1)
        assert not set(plan["non_couvertes"]) & set(dec)


def test_deplacer_puis_recalculer(graphe):
    examen = LUNDI + timedelta(days=14)
    ids = {"a", "b", "c"}
    plan = planifier(Etudiant("x"), graphe, ids, examen, SOIR, LUNDI)["sessions"]
    s, libre = plan[0], LUNDI + timedelta(hours=4)
    neuf = deplacer(plan, s.notion, s.debut, libre, LUNDI, examen)
    assert neuf[0].debut == libre and neuf[0].epinglee and len(neuf) == len(plan)
    for faux in (plan[1].debut, LUNDI - timedelta(hours=1), examen):
        with pytest.raises(ValueError):
            deplacer(plan, s.notion, s.debut, faux, LUNDI, examen)
    with pytest.raises(ValueError):
        deplacer(plan, "zzz", s.debut, libre, LUNDI, examen)
    encore = planifier(Etudiant("x"), graphe, ids, examen, SOIR, LUNDI, [x for x in neuf if x.epinglee])["sessions"]
    assert encore[0] == neuf[0] and len({(x.debut.date(), x.notion) for x in encore}) == len(encore)
    # Une session épinglée sur le créneau habituel n'est pas recouverte.
    fixe = Session(LUNDI + timedelta(hours=10, minutes=5), 12, "a", "revision", True)
    r = planifier(Etudiant("x"), graphe, ids, examen, SOIR, LUNDI, [fixe])["sessions"]
    assert all(a.debut + timedelta(minutes=12) <= b.debut for a, b in zip(r, r[1:]))


def test_courbe():
    e = Etudiant("x", reponses=[reponse("a", LUNDI), reponse("b", LUNDI + timedelta(days=1))])
    c = courbe(e, 3, LUNDI.date() + timedelta(days=1))
    assert [(x["evaluees"], x["reponses"]) for x in c] == [(0, 0), (1, 1), (2, 1)]
