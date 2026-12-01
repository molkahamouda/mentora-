import pytest
from mentora.extraction import Passage
from mentora.notions import Graphe, Notion, construire, nettoyer_titre, textrank


def notion(i, prerequis=()):
    return Notion(i, i, [i], "c", "f", "1 x", 1, "", prerequis=list(prerequis))


def test_textrank_etoile():
    r = textrank([["centre", "a"], ["centre", "b"], ["centre", "c"]])
    assert max(r, key=r.get) == "centre"
    assert sum(r.values()) == pytest.approx(1, abs=1e-4)
    assert r["centre"] == pytest.approx((0.0375 + 2.55 * 0.0375) / (1 - 0.85 ** 2), abs=1e-3)
    assert textrank([]) == {}


def test_titres():
    assert nettoyer_titre("1 Qu’est-ce qu’une variable ?") == "variable"
    assert nettoyer_titre("2 Mutabilité en Python") == "Mutabilité"
    assert nettoyer_titre("3.1.3 Tranches (slicing)") == "Tranches"
    assert nettoyer_titre("6.1 len()") == "len()"


def test_cycle_refuse():
    g = Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b"])])
    for avant, apres in [("c", "a"), ("a", "a")]:
        with pytest.raises(ValueError):
            g.ajouter_lien(avant, apres)


def test_reduction_et_niveaux():
    g = Graphe([notion("a"), notion("b", ["a"]), notion("c", ["b", "a"])])
    g.reduire()
    assert g.notions["c"].prerequis == ["b"]
    assert g.niveaux() == {"a": 1, "b": 2, "c": 3}
    assert g.dependants("a") == {"b", "c"}


def test_prerequis_dans_le_bon_sens():
    ps = [Passage("1", "f", "c", "1 Les listes", 1, 1, "Une liste est une suite de valeurs.", ""),
          Passage("2", "f", "c", "2 Les tuples", 2, 2, "Un tuple est une liste non modifiable.", "")]
    g = construire(ps)
    assert g.notions["tuples"].prerequis == ["listes"]
    assert g.notions["listes"].prerequis == []


def test_cours_vide():
    assert construire([]).notions == {}
