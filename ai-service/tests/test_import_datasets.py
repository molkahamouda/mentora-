import json
import sqlite3

from mentora.import_datasets import importer, tabs


def ecrire(chemin, entete, lignes):
    chemin.write_text("\n".join([entete] + lignes) + "\n", encoding="utf-8")


def faux_datasets(tmp_path):
    o = tmp_path / "brut" / "oulad"
    o.mkdir(parents=True)
    ecrire(o / "courses.csv", "code_module,code_presentation,module_presentation_length", ["AAA,2013J,200"])
    ecrire(o / "studentRegistration.csv", "code_module,code_presentation,id_student,date_registration,date_unregistration",
           ["AAA,2013J,1,-10,", "AAA,2013J,2,-5,-1", "AAA,2013J,3,,"])
    ecrire(o / "studentInfo.csv", "code_module,code_presentation,id_student,gender,region,highest_education,imd_band,"
           "age_band,num_of_prev_attempts,studied_credits,disability,final_result",
           ["AAA,2013J,1,F,R,HE,10-20,0-35,0,60,N,Pass",
            "AAA,2013J,1,F,R,HE,10-20,0-35,0,60,N,Pass",          # doublon
            "AAA,2013J,2,M,R,HE,,0-35,1,60,Y,Withdrawn",           # imd vide
            "AAA,2013J,3,M,R,HE,0-10%,35-55,0,30,N,Fail",
            "AAA,2013J,4,M,R,HE,0-10%,35-55,0,30,N,Inconnu"])     # résultat inconnu
    ecrire(o / "assessments.csv", "code_module,code_presentation,id_assessment,assessment_type,date,weight",
           ["AAA,2013J,10,TMA,20,50", "AAA,2013J,11,Exam,,100"])
    ecrire(o / "studentAssessment.csv", "id_assessment,id_student,date_submitted,is_banked,score",
           ["10,1,25,0,80", "10,3,18,0,", "11,3,200,0,40", "10,99,20,0,50"])  # score vide, étudiant inconnu
    ecrire(o / "vle.csv", "id_site,code_module,code_presentation,activity_type,week_from,week_to",
           ["5,AAA,2013J,quiz,,", "6,AAA,2013J,forumng,,", "7,AAA,2013J,resource,,"])
    ecrire(o / "studentVle_0.csv", ",code_module,code_presentation,id_student,id_site,date,sum_click",
           ["0,AAA,2013J,1,5,-3,2", "1,AAA,2013J,1,6,-1,3", "2,AAA,2013J,1,7,0,4", "3,AAA,2013J,1,7,0,1"])
    ecrire(o / "studentVle_1.csv", ",code_module,code_presentation,id_student,id_site,date,sum_click",
           ["4,AAA,2013J,3,7,8,0", "5,AAA,2013J,99,7,8,5"])  # clic nul, étudiant inconnu
    m = [{"task_id": 1, "text": "Write  a\nfunction.", "code": "def f(x):\r\n\treturn x\t# t", "test_list": ["assert f(1) == 1"],
          "test_setup_code": ""},
         {"task_id": 1, "text": "doublon", "code": "x", "test_list": ["assert 1"]},
         {"task_id": 2, "text": "sans test", "code": "x = 1", "test_list": []},
         {"task_id": 3, "text": "cassé", "code": "def (:", "test_list": ["assert 1"]},
         {"task_id": 4, "text": "regex", "code": "import re\nclass A: pass\ndef g(): return re.findall('\\d', '1')",
          "test_list": ["assert g() == ['1']"]}]
    (tmp_path / "brut" / "mbpp.jsonl").write_text("\n".join(json.dumps(x) for x in m) + "\n", encoding="utf-8")
    return tmp_path / "brut"


def test_import_nettoie_et_journalise(tmp_path):
    base = importer(faux_datasets(tmp_path), tmp_path / "d.db")
    db = sqlite3.connect(base)
    q = lambda s: db.execute(s).fetchall()

    assert q("SELECT etudiant, imd, resultat, a_risque FROM oulad_etudiant ORDER BY etudiant") == [
        (1, "10-20%", "reussi", 0), (2, "inconnu", "abandon", 1), (3, "0-10%", "echec", 1)]
    assert q("SELECT date_limite FROM oulad_evaluation WHERE id = 11") == [(200,)]  # examen sans date -> fin
    assert q("SELECT evaluation, etudiant, retard, score FROM oulad_remise ORDER BY 1, 2") == [
        (10, 1, 5, 80.0), (11, 3, 0, 40.0)]
    # jour -3 et -1 -> semaine -1 ; jour 0 (deux lignes) -> semaine 0
    assert q("SELECT semaine, jours, clics, clics_quiz, clics_forum, clics_contenu FROM oulad_activite ORDER BY 1") == [
        (-1, 2, 5, 2, 3, 0), (0, 1, 5, 0, 0, 5)]

    ex = q("SELECT id, enonce, solution, imports, utilise_classe FROM mbpp_exercice ORDER BY id")
    assert [e[0] for e in ex] == [1, 4]
    assert ex[0][1] == "Write a function." and ex[0][2] == "def f(x):\n    return x\t# t"
    assert ex[1][3] == '["re"]' and ex[1][4] == 1

    journal = {(t, e): (a, b) for t, e, a, b in q("SELECT table_cible, etape, avant, apres FROM journal_nettoyage")}
    assert journal["oulad_etudiant", "retirer doublons"] == (4, 3)
    assert journal["oulad_remise", "retirer score vide"] == (4, 3)
    assert journal["oulad_activite", "retirer clics <= 0"] == (6, 5)
    assert journal["oulad_activite", "retirer étudiant inconnu"] == (5, 4)
    assert journal["mbpp_exercice", "retirer solution illisible"] == (3, 2)


def test_tabs_ne_touche_que_l_indentation():
    assert tabs("\t\tx = '\t'") == "        x = '\t'"
