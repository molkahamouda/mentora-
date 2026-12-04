from mentora.etudiant import Etudiant
from mentora.heatmap import carte
from mentora.notions import Graphe, Notion
from mentora.questions import Option, Question


def notion(i, pre=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(pre))


def question(i, n):
    return Question(i, "sortie", n, 1, "?", "", [Option("v", True)] + [Option(x, False, f"Indice {x}") for x in "xyz"], "f", 1)


def test_carte_cases_classe_et_cascade():
    g = Graphe([notion("a"), notion("b", ["a"])])
    fort, faible, nouveau = Etudiant("p1"), Etudiant("p2"), Etudiant("p3")
    for i in range(3):
        fort.repondre(question(f"qa{i}", "a"), 0)
        faible.repondre(question(f"qa{i}", "a"), 1)
    faible.repondre(question("qb", "b"), 1)
    c = carte([fort, faible, nouveau], g)

    assert [n["id"] for n in c["notions"]] == ["a", "b"]
    assert c["etudiants"]["p1"]["a"]["niveau"] == "maitrisee"
    assert c["etudiants"]["p2"]["a"]["niveau"] == "fragile"
    assert c["etudiants"]["p2"]["a"]["erreurs"] == ["Indice x"]
    assert c["etudiants"]["p2"]["a"]["reponses"] == 3
    assert c["etudiants"]["p2"]["b"]["prerequis_fragiles"] == ["a"]
    # sans réponse : case blanche, pas comptée dans la moyenne
    assert c["etudiants"]["p3"]["a"] == {"p": None, "niveau": "non_evaluee", "reponses": 0,
                                         "erreurs": [], "prerequis_fragiles": []}
    assert c["classe"]["a"]["evalues"] == 2 and c["classe"]["a"]["fragiles"] == 1
    assert c["classe"]["b"]["evalues"] == 1 and c["classe"]["b"]["niveau"] == "fragile"
    assert c["classe"]["b"]["prerequis_faibles"] == []          # « a » est moyen pour la classe


def test_cascade_quand_le_prerequis_est_fragile_pour_tous():
    g = Graphe([notion("a"), notion("b", ["a"])])
    es = [Etudiant(f"p{i}") for i in range(3)]
    for e in es:
        e.repondre(question("qa", "a"), 1)
        e.repondre(question("qb", "b"), 1)
    c = carte(es, g)
    assert c["classe"]["a"]["niveau"] == "fragile"
    assert c["classe"]["b"]["prerequis_faibles"] == ["a"]


def test_carte_vide():
    c = carte([], Graphe([notion("a")]))
    assert c["etudiants"] == {} and c["classe"]["a"]["p"] is None
