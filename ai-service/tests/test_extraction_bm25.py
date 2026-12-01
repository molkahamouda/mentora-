import ast
import math

import pytest
from mentora.bm25 import IndexBM25
from mentora.extraction import Passage, extraire_pdf, joindre, reparer_texte
from mentora.mesures import COURS
from mentora.texte import tokens


def passage(i, texte, code=""):
    return Passage(str(i), "f.pdf", "c", "", 1, 1, texte, code)


def test_accents_et_ligatures():
    assert reparer_texte("syst`emes d´ej`a fran¸caise mˆeme oﬃciel") == "systèmes déjà française même officiel"


def test_cesure():
    assert joindre("la com-", "paraison") == "la comparaison"
    assert joindre("Pyscripter-", "Portable") == "Pyscripter-Portable"


def test_tokens_insensibles_aux_accents():
    assert tokens("Les opérateurs") == tokens("operateur")
    assert tokens("mutabilité") == tokens("mutable")
    assert "==" in tokens("a == b") and "for" in tokens("boucle for")


def test_score_bm25_calcule_a_la_main():
    # N=2, df=1 -> idf=ln 2 ; les deux documents ont 2 mots : norme = 1 ; tf = 1.
    index = IndexBM25([passage(1, "chat chien"), passage(2, "lion tigre")])
    r = index.chercher("chat")
    assert [x.passage.id for x in r] == ["1"]
    assert r[0].score == pytest.approx(math.log(2))
    assert r[0].couverture == pytest.approx(1)


def test_question_vide_ou_inconnue():
    index = IndexBM25([passage(1, "chat")])
    assert index.chercher("") == [] and index.chercher("zzz") == []
    assert IndexBM25([]).chercher("chat") == []


@pytest.mark.skipif(not list(COURS.glob("Chapitre 5*.pdf")), reason="PDF absents")
def test_indentation_du_code_conservee():
    ps = extraire_pdf(next(COURS.glob("Chapitre 5*.pdf")))
    code = next(p.code for p in ps if p.section.startswith("4.2"))
    # Le code extrait doit être du Python valide.
    ast.parse(code.split("]: ", 1)[1].split("\n1\n")[0])
