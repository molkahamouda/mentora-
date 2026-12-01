# Datasets

Mentora utilise deux jeux de données publics. Les fichiers bruts (421 Mo) ne sont pas
rendus avec le projet : il faut les télécharger.

| Dataset | Source | Licence | Usage dans Mentora |
|---|---|---|---|
| OULAD (Open University Learning Analytics Dataset) | Open University, Royaume-Uni. Copie Kaggle : « OULAD-Dataset » (fichier `archive.zip`) | CC BY 4.0 | Modèle « étudiant à risque » |
| MBPP (Mostly Basic Python Problems) | Google Research : `https://raw.githubusercontent.com/google-research/google-research/master/mbpp/mbpp.jsonl` | CC BY 4.0 | Exercices de code Python |

## Où mettre les fichiers

```
datasets/brut/mbpp.jsonl
datasets/brut/oulad/assessments.csv
datasets/brut/oulad/courses.csv
datasets/brut/oulad/studentAssessment.csv
datasets/brut/oulad/studentInfo.csv
datasets/brut/oulad/studentRegistration.csv
datasets/brut/oulad/studentVle_0.csv … studentVle_7.csv   (ou un seul studentVle.csv)
datasets/brut/oulad/vle.csv
```

## Import

```powershell
cd ai-service
.venv\Scripts\python.exe -m mentora.import_datasets
```

Environ 2 minutes. Crée `datasets/mentora_datasets.db` (SQLite, 45 Mo). La table
`journal_nettoyage` garde chaque étape : lignes avant, lignes après, raison.

| Table | Lignes | Contenu |
|---|---|---|
| `oulad_cours` | 22 | module, session, durée en jours |
| `oulad_etudiant` | 32 593 | profil, résultat final, `a_risque` (échec ou abandon) |
| `oulad_evaluation` | 206 | devoirs et examens, date limite, poids |
| `oulad_remise` | 173 739 | note et retard de chaque devoir rendu |
| `oulad_activite` | 627 031 | clics par étudiant et par semaine (10,6 millions de clics regroupés) |
| `mbpp_exercice` | 974 | énoncé, solution, tests, modules importés |
