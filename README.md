# Mentora

**Plateforme e-learning qui comprend pourquoi l'étudiant se trompe, pas seulement qu'il se trompe.**

Le professeur dépose les PDF de son cours. Mentora en extrait les notions et leurs prérequis, génère des questions dont chaque mauvaise réponse correspond à une erreur de raisonnement précise, suit la maîtrise de chaque étudiant, planifie ses révisions et prévient le professeur quand un étudiant décroche.

L'intelligence artificielle est **codée dans le projet**, sans aucune API d'IA externe : BM25, TextRank, Bayesian Knowledge Tracing, SM-2, Naive Bayes, LSA, régression logistique, bac à sable d'exécution.

## Fonctionnalités

| Rôle | Fonctionnalités |
|---|---|
| Professeur | import des PDF, validation des notions et des questions, publication, tableau de classe anonyme, **suivi des étudiants à risque**, cours en direct, signalements |
| Étudiant | quiz avec diagnostic de l'erreur, carte des notions, **exercices de code Python corrigés automatiquement**, tuteur socratique, mode Feynman, planning de révision, cours en direct |
| Administrateur | comptes et rôles, cours, usage des moteurs d'IA, **datasets**, modération |

## Datasets publics

| Dataset | Licence | Usage |
|---|---|---|
| [OULAD](https://analyse.kmi.open.ac.uk/open_dataset) (Open University, 32 593 inscriptions) | CC BY 4.0 | modèle « étudiant à risque » (régression logistique, AUC 0,73) |
| [MBPP](https://github.com/google-research/google-research/tree/master/mbpp) (Google Research, 974 exercices) | CC BY 4.0 | 521 exercices de code rattachés aux notions du cours |

Les fichiers bruts ne sont pas dans le dépôt : voir [datasets/LISEZMOI.md](datasets/LISEZMOI.md). Les résultats appris (`ai-service/data/modeles/risque.json`, `ai-service/data/exercices/mbpp.json`) y sont, l'application fonctionne donc sans eux. Démarche complète dans [datasets/notebooks](datasets/notebooks).

## Architecture

```
Navigateur (frontend/)  --fetch-->  Backend FastAPI :8000 (backend/)  --HTTP + clé-->  Service IA FastAPI :8001 (ai-service/)
                                    comptes, rôles, SQLite                             algorithmes d'IA, SQLite
```

Le service d'IA ne reçoit jamais de nom ni d'e-mail, seulement des pseudonymes.

## Installation (Windows, Python 3.12)

```powershell
cd ai-service
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
cd ..\backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
cd ..
```

Créer un compte administrateur et un professeur :

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli creer-compte admin admin@exemple.tn "Administrateur"
.\.venv\Scripts\python.exe -m app.cli creer-compte professeur prof@exemple.tn "Professeur"
cd ..
```

## Lancement

```powershell
.\lancer.ps1            # http://127.0.0.1:8000
.\lancer.ps1 -Docs      # + documentation FastAPI : /api/docs et :8001/docs
.\lancer.ps1 -Reseau    # accessible depuis les autres PC du réseau local
```

Données de démonstration (comptes « Démo » avec un historique inventé, calculs réels) : `.\preparer_demo.ps1`, et `.\preparer_demo.ps1 -Supprimer` pour les retirer.

## Tests

```powershell
cd ai-service; .\.venv\Scripts\python.exe -m pytest -q
cd ..\backend; .\.venv\Scripts\python.exe -m pytest -q
```

Une partie des tests du service d'IA utilise les PDF du cours (`ai-service/data/cours/`), non publiés : ces tests sont ignorés en leur absence.

## Documentation

- [EXPLICATION_CODE.md](EXPLICATION_CODE.md) : fonctionnement de chaque module, résultats, limites
- [SCENARIO_TEST.md](SCENARIO_TEST.md) : scénario de test manuel complet
