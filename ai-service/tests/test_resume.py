import pytest
from mentora.bm25 import IndexBM25
from mentora.extraction import Passage
from mentora.resume import classer, resumer

POINTS = ["Une liste contient plusieurs valeurs ordonnées", "Pensez à rendre le devoir lundi",
          "On modifie une liste car elle est mutable", "Une valeur de la liste se lit par son indice"]


def test_phrase_isolee_derniere():
    s = classer(POINTS)
    assert min(range(4), key=lambda i: s[i]) == 1
    assert classer([]) == [] and len(classer(["seule"])) == 1


def test_deux_phrases_identiques_en_mots_ont_le_meme_score():
    s = classer(["chat noir", "noir chat"])
    assert s[0] == pytest.approx(s[1]) == pytest.approx(0.5)


def test_ordre_et_doublons():
    r = [x["texte"] for x in resumer(POINTS + [POINTS[0], "  "], 3)]
    assert r == [POINTS[0], POINTS[2], POINTS[3]]
    assert resumer([], 3) == [] and len(resumer(["a b"], 3)) == 1


def test_source_seulement_si_sure():
    index = IndexBM25([Passage("1", "f.pdf", "c", "1 Listes", 7, 7, "Une liste contient plusieurs valeurs ordonnées.", "")])
    r = resumer([POINTS[0], POINTS[1]], 2, index)
    assert r[0]["source"] == {"fichier": "f.pdf", "page": 7} and r[1]["source"] is None
