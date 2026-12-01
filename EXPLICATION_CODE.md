# Mentora : comprendre le code pour la soutenance

Ordre conseillé : lire 1 et 2, puis un module de la partie 3 à la fois, fichier ouvert à côté. Finir par les questions du jury (partie 7).

## 1. Le projet en 30 secondes

> Mentora lit les PDF d'un cours, en extrait les notions et leurs prérequis, et fabrique des questions. Quand un étudiant se trompe, il dit **quelle erreur** il a faite et **quel prérequis** est fragile, puis il planifie ses révisions. Aucune API d'IA n'est appelée : les algorithmes sont codés dans le projet.

**Dire exactement ce qui est fait maison.** Codés dans le projet : BM25, PageRank/TextRank, graphe de prérequis, BKT, SM-2, Naive Bayes, automate du tuteur, TF-IDF, régression logistique (modèle de risque), bac à sable d'exécution. Bibliothèques : PyMuPDF (lire les caractères du PDF), NLTK (raciniseur français), NumPy (calcul matriciel, dont la SVD de la LSA), FastAPI et SQLAlchemy (web et base). Dans les notebooks seulement : pandas et matplotlib (tableaux, graphiques), scikit-learn (pour **vérifier** nos calculs, jamais dans l'application).

**Deux datasets publics sont exploités** (partie 3 bis) : OULAD (32 593 inscriptions d'étudiants) pour prédire qui risque de décrocher, et MBPP (974 exercices Python) pour des exercices de code corrigés automatiquement.

## 2. Architecture

```
Navigateur  --fetch / WebSocket-->  Backend FastAPI (8000)  --HTTP + clé-->  Service IA FastAPI (8001)
frontend/js                         backend/app                             ai-service/mentora
                                    mentora.db                              mentora_ia.db
                                                                            data/modeles/risque.json   (appris sur OULAD)
                                                                            data/exercices/mbpp.json   (tiré de MBPP)

datasets/brut (CSV, 421 Mo)  --import_datasets-->  datasets/mentora_datasets.db  --> notebooks 1, 2, 3
```

- **FastAPI des deux côtés.** Le front appelle le backend avec `fetch` (fonction `api` dans `donnees.js`). Avec `.\lancer.ps1 -Docs`, FastAPI génère la documentation : http://127.0.0.1:8000/api/docs (backend) et http://127.0.0.1:8001/docs (service IA). Désactivée par défaut.

- Le navigateur **ne parle jamais** au service IA. Le backend vérifie le compte, le rôle et le cours, puis transmet.
- Le service IA ne reçoit ni nom ni e-mail : `moi` est remplacé par un **pseudonyme** (`backend/app/main.py`, fonction `passerelle`).
- Deux bases SQLite : 10 tables côté backend (comptes, inscriptions, live, notifications...), 12 côté IA (passages, notions, prérequis, questions, réponses...).

**Trajet d'une réponse au quiz**, à savoir raconter :
1. Le navigateur envoie `POST /api/courses/python/etudiants/moi/reponses`.
2. Le backend contrôle la session, cherche la route dans la liste fermée `ROUTES_IA`, vérifie l'inscription.
3. `api.py` (fonction `repondre`) charge la question et l'étudiant.
4. `Etudiant.repondre` corrige et met à jour la maîtrise avec `bkt.mise_a_jour`.
5. `diagnostic` cherche les erreurs dominantes et les prérequis fragiles.
6. Tout est enregistré en SQL et le résultat revient à l'écran.

## 3. Les modules d'IA (`ai-service/mentora/`)

### M1 : lire le PDF (`extraction.py`)
- **But :** PDF → sections → passages d'environ 150 mots, avec leur page.
- **Comment :** la taille de police la plus fréquente est le texte courant ; une ligne en gras et plus grande est un titre ; une police à chasse fixe est du code.
- **Difficulté :** accents décomposés, ligatures, indentation du code perdue, code et sortie à séparer.
- **Limite :** pas d'OCR, un PDF scanné ne donne rien.

### Normaliser les mots (`texte.py`)
Minuscules, sans accents, sans mots vides, puis racine : « opérateurs » et « opérateur » deviennent le même mot. `or`, `if`, `for`, `in` sont gardés, car ils ont un sens en Python.

### M2 : recherche BM25 (`bm25.py`)

    score = somme des  idf × tf(k1+1) / (tf + k1(1 − b + b × longueur/moyenne))      k1 = 1,5   b = 0,75

- **idf** : un mot rare compte plus. **k1** : répéter un mot rapporte de moins en moins. **b** : un long passage n'est pas avantagé.
- L'index inversé (`postings`) donne directement les passages contenant un mot.
- **Choix :** un mot du titre compte double ; un mot du code compte une seule fois.

### M3 : notions et prérequis (`notions.py`, `pagerank.py`)
- **Candidats :** titres de section et termes définis (« Un X est... »).
- **Importance, TextRank :** les mots proches (moins de 4 mots d'écart) sont reliés, puis PageRank (amortissement 0,85) : un mot est important si des mots importants l'entourent.
- **Prérequis A → B :** A vient avant B, et soit A est la section parente, soit les phrases de B parlent nettement plus de A que l'inverse (écart d'au moins 0,1). 4 au maximum par notion.
- `ajouter_lien` refuse les **cycles** ; `reduire` retire A → C si A → B → C existe.

### M4 : questions (`questions.py`, `gabarits.py`)
| Type | Nombre | Origine |
|---|---|---|
| sortie | 76 | 38 gabarits de code avec valeurs tirées au hasard |
| erreur | 14 | cellules du cours qui plantent |
| définition | 16 | phrase du cours avec un terme masqué |
| description | 4 (Python), 26 (Réseaux) | **tout cours**, même un diaporama « Titre : description » : de quelle notion parle cette phrase ? |

- **Pourquoi le 4e type ?** Un cours de Réseaux en diapositives donnait **0 question** : pas de Python (donc ni gabarits ni erreurs), et pas de phrase « X est … » à trouer. Le type « description » montre le texte sous un titre et demande la notion ; les distracteurs sont les notions voisines. Filtres : titres de plan (« Plan », « Références »…) et titres abîmés écartés, description qui ne contient pas la réponse, deux notions de même description écartées. La qualité dépend des titres du PDF : la validation du professeur reste indispensable.

- **L'idée clé :** chaque mauvaise réponse est le résultat d'une **erreur de raisonnement précise**. Choisir l'option donne donc la cause, sans apprentissage.
- **Exemple :** `a="3"; b="4"; print(a+b)`. Répondre 7 signifie « Type ignoré (chaîne prise pour un nombre) ».
- **Sécurité :** seul le code de **nos** gabarits est exécuté (`exec`), jamais celui d'un PDF.
- `controler` impose 4 options différentes, une seule bonne, et un type d'erreur pour chaque distracteur. Le professeur valide ensuite.

### M5 : maîtrise BKT (`bkt.py`, `etudiant.py`)
P = probabilité que l'étudiant maîtrise la notion. Départ 0,30 ; T (apprendre) 0,10 ; G (deviner) 0,25 car 4 options ; S (étourderie) 0,10.

    juste : P' = P(1−S) / [P(1−S) + (1−P)G]
    faux  : P' = P·S    / [P·S    + (1−P)(1−G)]
    puis    P  = P' + (1−P')T

**Calcul à savoir refaire au tableau, depuis P = 0,30 :**
- Réponse juste : 0,27 / (0,27 + 0,175) = 0,607, puis 0,607 + 0,393 × 0,10 = **0,65**.
- Réponse fausse : 0,03 / (0,03 + 0,525) = 0,054, puis 0,054 + 0,946 × 0,10 = **0,15**.

Niveaux : fragile sous 0,40, à consolider sous 0,75, maîtrisée ensuite. Une question déjà vue ne compte plus.

**Priorité** = (1 − P) × (1 + importance) × (1 + log2(1 + notions débloquées)) : on revoit d'abord ce qui est fragile, important et bloquant.
**Difficulté visée** = 1 + 2P.

### M6 : planning SM-2 (`planning.py`)
- Intervalles 1 jour, 6 jours, puis précédent × EF (EF = 2,5 au départ, 1,3 au minimum). Une erreur ramène à 1 jour.
- Toujours réussi : 1, 6, 15, 38 jours.
- `planifier` place des blocs de 12 minutes : prérequis avant, rien de nouveau la veille de l'examen. Une session déplacée à la main est conservée au recalcul.

### M7 : tuteur socratique (`tuteur.py`, `bayes.py`)
1. **BM25** trouve les 3 meilleurs passages.
2. `decider` répond **oui / doute / non** selon la part de la question retrouvée dans le cours. « Doute » demande confirmation, « non » refuse.
3. **Naive Bayes** donne le type : définition, calcul, cause, confusion ou procédure. Il calcule P(type) × produit des P(mot | type), en logarithmes, avec lissage 0,5.
4. **Automate :** question guidée → 3 indices → extrait du cours. Le code n'affiche la solution qu'après l'indice 3.

Il n'invente rien : phrases préparées et extraits cités avec la page.

### M8 : Feynman (`feynman.py`)
- L'étudiant explique, on compare à des **points clés validés par le professeur**.
- Ressemblance = 0,25 × cosinus LSA + 0,75 × mots clés retrouvés ; couvert à partir de 0,36.
- LSA : matrice TF-IDF des phrases réduite par SVD à 60 dimensions au plus.
- Une négation d'un seul côté donne « contradiction » ; 9 mots consécutifs identiques au cours donnent « recopie ».
- **Pourquoi si peu de LSA ?** Seule, elle fait moins bien que les mots clés : un seul cours est un trop petit corpus.

### M9 : classe et résumé (`classe.py`, `resume.py`)
- Rien n'est affiché sous **5 étudiants**, pourcentages arrondis à 5 %, aucun nom.
- Résumé du live : TextRank entre phrases (mots communs / (ln|a| + ln|b|)), sans doublon.

### Autres fichiers
`base.py` (schéma SQL et transactions), `depot.py` (lire et écrire les objets), `api.py` (routes), `simulation.py` (étudiants simulés, **pour évaluer le BKT seulement**), `mesures.py` (tous les chiffres). Pour les datasets : `import_datasets.py`, `risque.py`, `exercices.py`, `bac_a_sable.py` (partie 3 bis).

## 3 bis. Datasets publics (`datasets/`, `ai-service/mentora/`)

Le cheminement complet est dans **trois notebooks** (`datasets/notebooks/`), à ouvrir dans VS Code avec le Python d'Anaconda. Ils appellent exactement le code de l'application.

### Import et nettoyage (`import_datasets.py`)
- Lit les CSV d'OULAD et le fichier MBPP, nettoie, écrit `datasets/mentora_datasets.db` (SQLite, 6 tables). Bibliothèque standard seulement ; environ 2 minutes.
- Les **10,7 millions de clics** sont chargés dans une table temporaire puis **regroupés en SQL** par étudiant et par semaine (627 031 lignes). La semaine est `(date + 700) / 7 − 100` : arrondi vers le bas même pour les jours avant le début du cours.
- Chaque étape écrit une ligne dans `journal_nettoyage` : lignes avant, après, raison. Exemples : 173 devoirs sans note retirés ; 1 111 indices sociaux vides remplacés par « inconnu » ; 11 examens sans date mis à la fin du module ; 3 097 désinscrits avant le début signalés (écartés du modèle).
- **À dire :** le dataset publié était déjà propre (aucun doublon, aucun clic négatif). Le nettoyage a surtout complété, harmonisé et signalé.

### M10 : étudiant à risque (`risque.py`), appris sur OULAD
- **Question :** à la fin du premier mois, peut-on prévoir qu'un étudiant échouera ou abandonnera ? (52,8 % des inscriptions OULAD finissent ainsi.)
- **5 variables**, toutes mesurables aussi dans Mentora, sur 28 jours : jours de connexion, semaines actives, inactivité récente, séries de quiz terminées, taux de bonnes réponses. **Jamais** le genre, l'âge, la région ou le handicap : le modèle juge ce que l'étudiant **fait**, pas ce qu'il **est**.
- **Régression logistique écrite avec NumPy** : z = b + Σ wᵢxᵢ, p = 1 / (1 + e⁻ᶻ). Variables centrées-réduites, descente de gradient sur la perte logistique (3 000 pas, pas 0,5, pénalité L2 0,001). La perte passe de 0,693 à 0,608.
- **Séparation par étudiant** (80 % / 20 %) : un étudiant inscrit à deux modules reste d'un seul côté, sinon fuite de données.
- **Deux seuils :** « à surveiller » dès 0,5 ; « à risque » au seuil choisi pour que 8 alertes sur 10 soient justes (0,76).
- **Raisons affichées :** les variables dont poids × valeur centrée pousse le plus vers le risque.
- **Dans l'application :** le backend envoie les **pseudonymes** et les jours de connexion (table `Presence`) ; le service IA ajoute les réponses aux quiz, calcule, renvoie niveau et raisons ; le backend remet les noms pour le professeur (page « Suivi des étudiants »). L'étudiant voit seulement un message d'encouragement, sans pourcentage. **Recalculé chaque jour** : moins de 3 jours d'historique, « trop tôt » ; de 3 à 13 jours, niveau « provisoire » (la période observée est ramenée à l'échelle de 28 jours, donc peu fiable) ; à partir de 14 jours, niveau normal.

### M11 : exercices de code (`exercices.py`, `bac_a_sable.py`), tirés de MBPP
- **Tri : 974 → 521.** Gardé si : une seule fonction, pas d'import, de classe, de lambda, de générateur, de try, de récursion, de `map`/`filter`, au plus 12 lignes, énoncé sans technique hors cours (« using lambda », « regex »…) **et** solution officielle qui passe ses tests dans notre bac à sable.
- **Lien avec les notions sans comparer les textes** (anglais contre français) : on lit le **code** de la solution avec `ast`. Chaque construction donne des racines du cours (`while` → boucl, whil ; `.items()` → parcour, dictionnair ; `s[1:3]` → tranch). Une notion est exercée si **tous** ses termes sont couverts ; la principale est celle dont les termes sont les plus **rares** (IDF, comme BM25).
- **Bac à sable**, 3 protections : contrôle de l'arbre avant exécution (pas d'import, d'`open`, d'`eval`, d'attribut `__x__`) ; autre processus Python isolé (`-I -S`), dossier vide, liste fermée de fonctions, `print` neutralisé ; arrêt après 4 secondes.
- **Maîtrise :** la **première** réussite d'un exercice est une réponse juste pour le BKT ; voir la solution avant de réussir est une réponse fausse. Comme au quiz, refaire ne compte plus.
- **Python seulement** : un cours « autre langage » n'a pas l'onglet. Pour Java : dataset MultiPL-E (MBPP traduit) et un exécuteur Java.

## 4. Backend (`backend/app/`)

| Fichier | Rôle |
|---|---|
| `main.py` | connexion, comptes, passerelle vers l'IA |
| `securite.py` | mots de passe, jetons, limite des tentatives |
| `gestion.py` | cours (et leur langage), inscriptions, signalements, notifications, statistiques, **suivi des étudiants à risque**, écran Datasets |
| `live.py` | cours en direct |
| `db.py` | tables SQLAlchemy |
| `cli.py` | créer un compte en ligne de commande |
| `demo.py` | comptes « Démo … » avec un historique de connexions inventé, pour la soutenance |

**Sécurité à citer :**
- mots de passe hachés par **scrypt** avec sel ; comparaison à temps constant ;
- si le compte n'existe pas, on vérifie un leurre pour garder la même durée ;
- la base garde l'empreinte SHA-256 du jeton, pas le jeton ; session de 12 h ;
- 5 échecs par compte et 30 par adresse IP bloquent, sur 15 minutes ;
- CSRF : cookie `SameSite=Strict` et contrôle de l'origine ; XSS : tout texte passe par `esc()` ;
- liste fermée de routes : ce qui n'est pas listé est refusé.

**Live :** la vidéo va **directement** du professeur à chaque étudiant (WebRTC). Le serveur transmet seulement la mise en relation par WebSocket. Pas de serveur STUN, donc même réseau local.

## 5. Frontend (`frontend/js/`)

JavaScript sans framework, chargé dans cet ordre :

| Fichier | Rôle |
|---|---|
| `icones.js` | icônes SVG |
| `socle.js` | composants, menu, navigation par `#/role/ecran` |
| `donnees.js` | appels API et cache |
| `notions.js` | dessin de la carte |
| `compte.js`, `cours.js` | connexion, profil, cours |
| `professeur.js`, `etudiant.js`, `admin.js` | écrans de chaque rôle (dont Suivi des étudiants, Datasets) |
| `code.js` | exercices de code (cours de Python) |
| `live.js` | direct |
| `demarrage.js` | premier affichage |

Principe : `ecran(chemin, titres, données nécessaires, dessiner, brancher)`. L'application charge les données, affiche un squelette, puis le contenu.

## 6. Résultats à présenter, avec leurs limites

| Moteur | Résultat | À préciser |
|---|---|---|
| BM25 | bon passage dans les 3 premiers : 96,7 % ; en premier : 80 % ; MRR 0,88 | 30 questions |
| Notions | précision 68 %, rappel 85 % | trop de notions, d'où la validation |
| Prérequis | précision 92 %, rappel 64 % | 37 liens jugés |
| Questions | 106, pour 40 notions sur 59 | acceptation pas encore mesurée |
| BKT | AUC 0,745 contre 0,734 pour la moyenne | étudiants **simulés**, gain faible |
| Naive Bayes | F1 0,878 (validation croisée), 0,823 (test) | 40 phrases de test |
| Tuteur | test 1 : 2 refus et 2 acceptations à tort ; test 2 : aucun | 60 puis 40 questions |
| Feynman | verdict exact 90 % (30 cas) | mots clés seuls : 90 % aussi |
| Risque (OULAD) | AUC 0,730 ; règle « moins de 4 jours » : 0,692 ; appris 2013 testé 2014 : 0,732 | 5 896 étudiants de test, pas les nôtres |
| Risque, seuil 0,5 | précision 68 %, rappel 59 % | 1 alerte sur 3 fausse |
| Vérification | même AUC que scikit-learn (0,7297 / 0,7298) ; gradient boosting : 0,749 | proche du maximum avec 1 mois |
| Exercices (MBPP) | 521 gardés, 45 notions sur 59 couvertes | rattachement par règle, ~10 sur 12 justes à l'œil |

**Limites à dire soi-même, avant le jury :**
- presque toutes les réponses de référence ont été écrites avec l'aide d'un assistant IA, pas par des enseignants ;
- pas de mesure sur de vrais étudiants tant que les essais ne sont pas faits ;
- Feynman compare des mots, pas le sens. En test, « se déclare avec des **crochets** » a été accepté pour « se déclare avec des **parenthèses** » ;
- un seul cours testé ; les gabarits de code ne valent que pour Python ;
- live limité à environ 10 étudiants ; pas de HTTPS ni d'e-mail ;
- le modèle de risque a appris sur des étudiants britanniques de 2013-2014, pas sur les nôtres ; un « jour actif » OULAD (un clic) n'est pas exactement un jour actif Mentora (une connexion) ;
- les exercices MBPP sont en anglais, et les fonctions ne sont pas au programme du cours (la ligne `def` est donnée) ;
- le bac à sable n'a pas de limite de mémoire sous Windows : suffisant pour un cours, pas pour du code hostile ;
- les comptes « Démo » de la soutenance ont un historique de connexions **inventé** : le dire.

## 7. Questions probables du jury

**Pourquoi ne pas utiliser un grand modèle de langage ?** La consigne était de développer l'IA. Ici chaque décision s'explique, fonctionne hors ligne et n'invente pas de réponse.

**Où est l'apprentissage automatique ?** Naive Bayes apprend sur un corpus étiqueté. La LSA apprend ses axes sur le cours. Le BKT met à jour une probabilité à chaque réponse, et ses paramètres peuvent être ajustés par maximum de vraisemblance. BM25, TextRank et SM-2 ne sont pas supervisés.

**Pourquoi BKT et pas une simple moyenne ?** Il tient compte du hasard, de l'étourderie et de l'apprentissage, et s'interprète. Le gain mesuré reste faible (0,745 contre 0,734), sur données simulées.

**Les paramètres du BKT sont-ils appris ?** Dans l'application, ce sont les valeurs par défaut. Ajustés sur la simulation, ils ne font pas mieux (0,745 contre 0,746).

**Pourquoi « Bayes naïf » ?** Il suppose les mots indépendants sachant la classe. C'est faux en général, mais suffisant avec peu de données.

**Pourquoi le lissage ?** Sans lui, un mot jamais vu dans une classe donnerait une probabilité nulle.

**Que garantit l'absence de cycle ?** Un ordre d'étude existe toujours : on ne peut pas avoir A avant B et B avant A.

**Comment empêcher la triche avec le tuteur ?** La solution n'est atteignable que par `avancer`, après 3 indices. L'étudiant peut toutefois les demander d'affilée.

**Pourquoi SQLite ?** Aucun serveur à installer, transactions et clés étrangères disponibles, suffisant pour une classe. Pour plus d'utilisateurs : PostgreSQL.

**Pourquoi deux services ?** Séparer les données personnelles de l'IA, et pouvoir tester ou remplacer chacun.

**Comment testez-vous ?** 199 tests automatiques (148 IA, 51 backend), et des parcours rejoués dans un vrai navigateur.

**Pourquoi ces deux datasets ?** OULAD est le dataset public de référence en *learning analytics* (activité réelle et résultat final de 32 593 inscriptions) : il permet d'**apprendre** à repérer le décrochage. MBPP fournit des exercices Python **avec leurs tests**, donc corrigeables automatiquement.

**Comment avez-vous nettoyé les données ?** Retrait des lignes inutilisables (notes vides), valeurs vides remplacées ou signalées, dates manquantes complétées, cas particuliers écartés du modèle (désinscrits avant le début). Chaque étape est tracée avec le nombre de lignes avant et après (table `journal_nettoyage`, écran Datasets).

**Pourquoi une régression logistique et pas un modèle plus fort ?** Le gradient boosting ne gagne que 0,02 d'AUC, et la régression est **explicable** : on peut dire au professeur *pourquoi* un étudiant est signalé. On a vérifié notre code contre scikit-learn : même AUC.

**Comment évitez-vous la fuite de données ?** Les variables ne regardent que les 28 premiers jours ; la séparation se fait par étudiant ; le seuil est choisi sur l'apprentissage puis vérifié sur le test ; une validation 2013 → 2014 confirme.

**Le modèle est-il juste envers les étudiants ?** Il n'utilise aucune donnée personnelle (genre, âge, handicap, région), alors qu'elles sont liées à la réussite dans OULAD (57 % de risque avec handicap contre 47 %). Une alerte sert à prendre des nouvelles, jamais à noter.

**Pourquoi le service IA ne voit-il pas les noms ?** Le backend envoie des pseudonymes et remet les noms ensuite. Un test vérifie qu'aucun nom ni e-mail ne part vers le service IA.

**Exécuter le code d'un étudiant, n'est-ce pas dangereux ?** Trois barrières : analyse de l'arbre avant exécution, processus séparé et isolé avec une liste fermée de fonctions, arrêt après 4 secondes. Limite assumée : pas de quota mémoire sous Windows.

**Comment un exercice anglais est-il relié à une notion française ?** Par son **code**, pas son texte : les constructions de la solution (boucle, méthode de liste…) donnent les termes du cours, pondérés par leur rareté (IDF).

**Les comptes de la démo sont-ils réels ?** Non : ce sont des comptes « Démo » créés par `.\preparer_demo.ps1` : 4 semaines de connexions, de réponses aux quiz et d'exercices de code inventées (chaque profil a son rythme et son taux de réussite), parce qu'un vrai compte récent n'a qu'un niveau « provisoire » (ou « trop tôt » avant 3 jours). Le calcul, lui, est réel.

**Un bug intéressant ?** Un test du live bloquait de temps en temps : si la connexion du professeur était annulée, la salle n'était pas toujours prévenue. Le départ est maintenant traité dans une tâche séparée (`partir` dans `live.py`) ; 30 exécutions de suite sans blocage.

**Que feriez-vous ensuite ?** Essais avec de vrais étudiants, deuxième cours, ajustement du BKT sur données réelles, ré-apprendre le modèle de risque sur les données de Mentora, exercices dans d'autres langages (MultiPL-E), STUN/TURN et HTTPS pour le live.

## 8. Commandes utiles

Depuis le dossier du projet :

    .\lancer.ps1                          lancer (http://127.0.0.1:8000)
    .\lancer.ps1 -Reseau                  accessible aux autres PC du réseau
    .\lancer.ps1 -Docs                    + documentation FastAPI (/api/docs et :8001/docs)

    cd ai-service
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe -m mentora.mesures bkt      (recherche, graphe, questions, tuteur, feynman, reelles)

    .\.venv\Scripts\python.exe -m mentora.import_datasets   CSV -> datasets/mentora_datasets.db (2 min)
    .\.venv\Scripts\python.exe -m mentora.risque            apprendre et mesurer le modèle de risque
    .\.venv\Scripts\python.exe -m mentora.exercices         trier MBPP -> data/exercices/mbpp.json

    cd ..\backend
    .\.venv\Scripts\python.exe -m pytest -q

Depuis la racine du projet :

    .\preparer_demo.ps1                   6 comptes « Démo » avec 4 semaines d'activité (Suivi, classe, vue d'ensemble, exercices remplis)
    .\preparer_demo.ps1 -Supprimer        tout retirer après la soutenance

Notebooks : `datasets\notebooks\`, noyau Python d'Anaconda, puis « Run All ».

## 9. Démonstration (10 minutes)

1. Professeur : carte des notions, une question et ses distracteurs typés, publication (2 min).
2. Étudiant : se tromper au quiz, lire la cause, voir la maîtrise baisser et les prérequis (2 min).
3. Tuteur : question du cours, demander la réponse (refus), un indice, puis une question hors cours (1 min 30).
4. Planning : calculer, déplacer une session (1 min).
5. Live : point clé, mini-question, résumé (1 min).
6. Tableau de classe anonyme (30 s). Il faut au moins 5 étudiants ayant répondu.
7. Exercices de code : code faux (tests en rouge), puis juste (maîtrise qui monte) (1 min).
8. Suivi des étudiants : les comptes « Démo », leurs niveaux et leurs raisons ; le dire : historique inventé, calcul réel (30 s).
9. Admin → Datasets : nettoyage, AUC 0,730 contre 0,692, 521 exercices ; ouvrir un notebook si on le demande (30 s).

Prévoir un cours déjà publié, les données de démo (`.\preparer_demo.ps1`, puis montrer le professeur **avant** de se connecter avec un compte Démo : une connexion compte comme une activité), le serveur lancé avec `-Docs`, et des captures de secours.
