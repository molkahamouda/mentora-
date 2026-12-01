import numpy as np

from mentora.risque import MENTORA, Modele, seuil_pour_precision, scores, variables


def test_variables_mises_a_l_echelle():
    v = variables(jours_actifs=14, semaines_actives=4, derniere_semaine=3, devoirs=5, note=80)
    assert v["jours_actifs"] == 0.5 and v["semaines_actives"] == 1 and v["inactif_recemment"] == 0
    assert v["devoirs"] == 1 and v["note"] == 0.8
    rien = variables(0, 0, -1, 0, None)
    assert rien["inactif_recemment"] == 1 and rien["note"] == 0.73  # aucune note : la moyenne, donc neutre


def donnees(n=4000, graine=1):
    """Faux étudiants : moins on se connecte, plus on est à risque."""
    r = np.random.default_rng(graine)
    jours = r.integers(0, 29, n)
    y = (r.random(n) < 1 / (1 + np.exp((jours - 10) / 3))).astype(float)
    X = np.column_stack([jours / 28, r.random(n)])  # 2e colonne : du bruit
    return X, y


def test_entrainement_apprend_le_bon_sens():
    X, y = donnees()
    m = Modele(["jours_actifs", "bruit"])
    pertes = m.entrainer(X, y)
    assert pertes[-1] < pertes[0]                     # la perte diminue
    assert m.poids[0] < -1 and abs(m.poids[1]) < 0.2  # plus de jours = moins de risque ; bruit ignoré
    assert scores(y, m.probabilite(X))["auc"] > 0.85


def test_raisons_et_sauvegarde():
    X, y = donnees()
    m = Modele(["jours_actifs", "note"])
    m.entrainer(X, y)
    assert m.raisons(np.array([0.0, 0.5]), {**MENTORA, "note": "note"})[0] == "peu de jours de connexion"
    assert m.raisons(np.array([1.0, 0.5]), MENTORA) == []  # très actif : aucune raison d'alerter
    copie = Modele.depuis_json(m.vers_json())
    assert np.allclose(copie.probabilite(X), m.probabilite(X), atol=1e-4)


def test_seuil_respecte_la_precision():
    X, y = donnees()
    m = Modele(["a", "b"])
    m.entrainer(X, y)
    p = m.probabilite(X)
    s = seuil_pour_precision(y, p, 0.8)
    assert scores(y, p, s)["precision"] >= 0.8


# ------------------------------------------------- étudiants de Mentora
from datetime import date, timedelta  # noqa: E402

from mentora.etudiant import Reponse  # noqa: E402
from mentora.risque import charger, evaluer_etudiant, variables_mentora  # noqa: E402

AUJ = date(2026, 11, 28)


def rep(jours_avant, correct=True):
    return Reponse("q", "n", 0, correct, "", 0.3, 0.5, True, (AUJ - timedelta(days=jours_avant)).isoformat() + "T10:00:00")


def test_variables_mentora_fenetre_de_28_jours():
    connexions = {AUJ - timedelta(days=d) for d in (0, 1, 8, 40)}        # 40 : hors fenêtre
    reponses = [rep(1)] * 6 + [rep(15, False)] * 4 + [rep(60)]           # 60 : hors fenêtre
    v = variables_mentora(connexions, reponses, AUJ, depuis=AUJ - timedelta(days=100))
    assert v["_jours"] == 4                       # 0, 1, 8 + jour 15 (réponses)
    assert v["jours_actifs"] == 4 / 28
    assert v["semaines_actives"] == 3 / 4         # semaines 3, 2, 1
    assert v["inactif_recemment"] == 0            # actif cette semaine
    assert v["devoirs"] == 1                      # 10 réponses = 2 séries -> plafonné à 2/2
    assert v["note"] == 0.6                       # 6 justes sur 10


def test_trop_tot_et_compte_recent():
    assert variables_mentora(set(), [], AUJ, depuis=AUJ - timedelta(days=1)) is None      # 2 jours : trop tôt
    assert variables_mentora(set(), [], AUJ, depuis=AUJ - timedelta(days=4)) is not None  # 5 jours : provisoire
    # compte de 14 jours, connecté 7 jours : ramené à 28 jours = 14 jours actifs
    v = variables_mentora({AUJ - timedelta(days=d) for d in range(7)}, [], AUJ, depuis=AUJ - timedelta(days=13))
    assert v["jours_actifs"] == 0.5 and v["semaines_actives"] == 0.5


def test_modele_enregistre_classe_inactif_et_assidu():
    m = charger()
    assert m is not None, "lancer python -m mentora.risque"
    depuis = AUJ - timedelta(days=90)
    absent = evaluer_etudiant(m, variables_mentora(set(), [], AUJ, depuis))
    assidu = evaluer_etudiant(m, variables_mentora({AUJ - timedelta(days=d) for d in range(0, 28, 2)},
                                                   [rep(d) for d in range(0, 28, 2) for _ in range(5)], AUJ, depuis))
    assert absent["niveau"] == "a_risque" and "aucune activité ces derniers jours" in absent["raisons"]
    assert assidu["niveau"] == "ok" and assidu["raisons"] == []
    assert evaluer_etudiant(m, None)["niveau"] == "trop_tot"
    assert absent["provisoire"] is False
    nouveau = evaluer_etudiant(m, variables_mentora({AUJ}, [], AUJ, AUJ - timedelta(days=5)))
    assert nouveau["provisoire"] is True and nouveau["jours_observes"] == 6
