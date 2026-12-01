from mentora.bac_a_sable import controler, executer
from mentora.exercices import constructions, notions_exercees, raison_exclusion, squelette
from mentora.notions import Graphe, Notion


def notion(i, termes):
    return Notion(i, i, termes, "c", "f.pdf", "1 x", 1, "src", 0.5, [])


def test_bac_a_sable():
    assert executer("def f(x):\n    return x * 2", ["assert f(2) == 4"]).reussi
    faux = executer("def f(x):\n    return x + 3", ["assert f(2) == 4", "assert f(1) == 4"])
    assert [t["ok"] for t in faux.tests] == [False, True] and not faux.reussi
    assert "NameError" in executer("def f(x):\n    return y", ["assert f(1)"]).tests[0]["erreur"]
    assert executer("def f():\n    while True:\n        print(1)", ["assert f()"], delai=2).delai_depasse
    for code in ("import os", "def f(): return open('x')", "def f(): return ().__class__", "def f(): eval('1')"):
        assert controler(code)
    assert executer("def f(:", ["assert f()"]).refuse.startswith("erreur de syntaxe")


def test_constructions_et_exclusions():
    k = constructions("def f(d):\n    s = 0\n    for c, v in d.items():\n        if v > 2:\n            s += v\n    return s")
    assert {"boucl", "for", "parcour", "dictionnair", "if", "raccourc", "numer"} <= k
    assert "whil" in constructions("def f(n):\n    while n:\n        n -= 1\n    return n")
    assert raison_exclusion("def f(n):\n    return f(n - 1)", ["assert f(1)"], "") == "récursion"
    assert raison_exclusion("import re\ndef f(): pass", ["assert f()"], "") == "import ou fonction interdite"
    assert raison_exclusion("def f(l):\n    return sorted(l)", ["assert f([2, 1]) == [1, 2]"], "") is None
    assert raison_exclusion("def f(l):\n    return list(map(abs, l))", ["assert f([-1]) == [1]"], "") == \
        "map ou filter (hors cours)"
    assert raison_exclusion("def f(l):\n    return l", ["assert f(1)"], "", "Write a function using lambda.") == \
        "énoncé qui impose une technique hors cours"
    assert squelette("def somme(a, b=2):\n    return a + b") == "def somme(a, b=2):\n    # ton code ici\n    pass\n"


def test_notion_la_plus_specifique_d_abord():
    g = Graphe([notion("op", ["oper", "bas"]), notion("for", ["boucl", "for"]), notion("dict", ["dictionnair"]),
                notion("while", ["boucl", "whil"])])
    idf = {"oper": 0.1, "bas": 0.1, "boucl": 1.0, "for": 1.0, "dictionnair": 2.5, "whil": 3.0}
    assert notions_exercees({"oper", "bas", "boucl", "for"}, g, idf) == ["for", "op"]
    assert notions_exercees({"variabl"}, g, idf) == []


def test_chaine_renvoyee_ne_compte_pas():
    oui_non = constructions("def f(x):\n    if x > 0:\n        return 'Yes'\n    return 'No'")
    assert "chain" not in oui_non and "declar" not in oui_non
    assert {"chain", "declar"} <= constructions("def f():\n    s = 'abc'\n    return s")
    assert {"non", "chain"} <= constructions("def f(c):\n    return c == 'a'")
