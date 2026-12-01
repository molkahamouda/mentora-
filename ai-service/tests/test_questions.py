import random

import pytest
from mentora.extraction import Bloc, cellules, extraire_pdf
from mentora.gabarits import GABARITS, executer
from mentora.mesures import COURS
from mentora.notions import construire
from mentora.questions import Option, Question, autonome, controler, generer, masquer, meme_mot
from mentora.texte import tokens


@pytest.mark.parametrize("g", GABARITS, ids=lambda g: g.nom)
def test_gabarit_tirages_valides(g):
    # De rares collisions de valeurs sont permises : creer() les rejette.
    valides = 0
    for graine in range(200):
        code, distracteurs = g.produire(random.Random(graine))
        compile(code, "<gabarit>", "exec")
        options = [executer(code).strip()] + [d[0] for d in distracteurs]
        valides += len({" ".join(o.split()) for o in options}) == 4
        assert all(d[1] and d[2] for d in distracteurs)
    assert valides >= 100


def test_meme_mot():
    assert meme_mot("l’indentation", "Indentation")
    assert meme_mot("liste", "Listes") and not meme_mot("opérations", "Opérateurs")


def test_reponse_connue():
    assert executer("print(7 // 2, 7 % 2)") == "3 1"
    assert executer("t = (1,)\nt[0] = 2") == "Une erreur TypeError"


def question(**kw):
    base = dict(id="q", type="sortie", notion="n", difficulte=1, enonce="?", code="",
                options=[Option("a", True)] + [Option(x, False, "E") for x in "bcd"], fichier="f", page=1)
    return Question(**{**base, **kw})


def test_controle_qualite():
    assert controler(question()) == []
    assert controler(question(options=[Option("a", True), Option("a", False, "E")]))
    assert controler(question(options=[Option(x, False, "E") for x in "abcd"]))
    assert controler(question(options=[Option("a", True)] + [Option(x, False) for x in "bcd"]))


def test_corriger():
    q = question()
    assert q.corriger(0)["correct"]
    assert q.corriger(1)["erreur"] == "E"
    with pytest.raises(ValueError):
        q.corriger(9)
    with pytest.raises(ValueError):
        q.corriger(-1)


def test_masquer():
    assert masquer("Un tuple est une liste.", tokens("tuple")) == "Un ____ est une liste."
    assert masquer("L’indentation est utile.", tokens("indentation")) == "L’____ est utile."
    assert masquer("Rien ici.", tokens("tuple")) is None


def test_autonome():
    assert autonome("a = 1\nprint(a)") and not autonome("print(a)")


def test_cellules_code_et_sortie():
    blocs = [Bloc("code", "[1]: x=3\nprint(x)\n3", 1, 1, coupe=len("[1]: x=3\nprint(x)")),
             Bloc("code", "[2]: x", 1, 1), Bloc("code", "[2]: 3", 1, 1),
             Bloc("code", "[3]: y", 1, 2, sur=False)]
    c = cellules(blocs)
    assert [(x["code"], x["sortie"]) for x in c] == [("x=3\nprint(x)", "3"), ("x", "3")]


@pytest.mark.skipif(not list(COURS.glob("*.pdf")), reason="PDF absents")
def test_generation_complete():
    passages = [p for f in sorted(COURS.glob("*.pdf")) for p in extraire_pdf(f)]
    qs = generer(construire(passages), passages)
    assert len(qs) >= 30 and len({q.id for q in qs}) == len(qs)
    assert all(controler(q) == [] for q in qs)
    assert {q.type for q in qs} == {"sortie", "erreur", "definition", "description"}
    assert qs == generer(construire(passages), passages)  # reproductible


def test_description_pour_un_diaporama():
    """Cours sans phrase « X est … » (diaporama Réseaux) : on demande la notion décrite."""
    import random
    from mentora.notions import Graphe, Notion
    from mentora.questions import questions_description

    def n(i, label, source, termes):
        return Notion(i, label, termes, "c", "r.pdf", "1 x", 3, source, 0.5, [])
    g = Graphe([n("etoile", "En étoile", "Tous les ordinateurs sont reliés à un concentrateur central", ["etoil"]),
                n("bus", "En bus", "Tous les ordinateurs sont reliés à une même ligne de transmission", ["bus"]),
                n("anneau", "En anneau", "Les ordinateurs sont situés sur une boucle fermée du réseau", ["anneau"]),
                n("maille", "Maillé", "Chaque machine est reliée à toutes les autres par un câble", ["maill"]),
                n("plan", "Plan", "Modèles en couches puis adressage et routage des paquets", ["plan"]),
                n("bus2", "Bus partagé", "Tous les ordinateurs sont reliés à une même ligne de transmission", ["bus", "partag"])])
    qs = {q.notion: q for q in questions_description(g, random.Random(1), set())}
    assert set(qs) == {"etoile", "anneau", "maille"}        # « Plan » : titre de plan ; bus : même description que bus2
    q = qs["etoile"]
    assert q.type == "description" and "concentrateur" in q.enonce
    assert [o.texte for o in q.options if o.correct] == ["En étoile"]
    assert all(o.erreur.startswith("Confusion avec") for o in q.options if not o.correct)
    assert "Plan" not in [o.texte for o in q.options]
    assert questions_description(g, random.Random(1), {"etoile"}) and "etoile" not in {
        q.notion for q in questions_description(g, random.Random(1), {"etoile"})}
