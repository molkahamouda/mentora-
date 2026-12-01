# Mentora : scénario de test complet

**L'histoire :** un professeur crée et publie un cours, un étudiant apprend, se trompe, s'explique, programme et planifie ; ils se retrouvent en direct ; le professeur suit les étudiants qui décrochent ; l'administrateur supervise et consulte les datasets.

Durée : environ 2 h 30, plus la relecture des questions. Suivre l'ordre : chaque étape prépare la suivante.

Date : ____________  Testeur : ____________  Navigateur : ____________

## 0. Préparation

1. Dans PowerShell : `cd C:\Users\User\Desktop\Projet-integration`, puis `.\lancer.ps1 -Docs`.
2. Ouvrir http://127.0.0.1:8000/ dans trois fenêtres et faire `Ctrl + F5` :
   - **P** (professeur) : Chrome normal ;
   - **E** (étudiant) : Chrome en navigation privée ;
   - **A** (administrateur) : Edge.
3. Ouvrir la console (`F12` > Console) : y noter toute erreur rouge inattendue.

Colonne OK : écrire `oui` ou `non`. Colonne IA : `-` signifie du code classique.

## 1. Comptes et accès

| N° | Fenêtre | Faire | Attendu | IA | OK |
|---|---|---|---|---|---|
| 1.1 | E | « Créer un compte étudiant », mot de passe de 5 caractères | Refus, 10 caractères minimum | - | |
| 1.2 | E | Recommencer : nom `<b>Test</b>`, e-mail `test1@exemple.com`, bon mot de passe | Compte créé ; le nom s'affiche tel quel, sans gras | - | |
| 1.3 | E | Ajouter `#/admin/dashboard` à l'adresse | Pas d'accès à l'administration | - | |
| 1.4 | E | Profil > « Se déconnecter », puis un mauvais mot de passe une seule fois | Message d'erreur (5 échecs bloquent 15 min) | - | |
| 1.5 | E, P, A | Se connecter avec chaque compte | Portail du rôle | - | |
| 1.6 | E | Profil > changer le mot de passe, se reconnecter avec le nouveau | Connexion réussie | - | |

## 2. Professeur : un cours jetable

| N° | Faire (fenêtre P) | Attendu | IA | OK |
|---|---|---|---|---|
| 2.1 | Mes cours > « Créer un cours » : `Cours test`, « Enregistrer » | Écran d'import | - | |
| 2.2 | Importer un fichier qui n'est pas un PDF | Refus ou fichier ignoré | - | |
| 2.3 | Importer le chapitre 4 (`ai-service\data\cours`) | Passages, notions et questions comptés | Extraction, TextRank, graphe, générateur | |
| 2.4 | Validation des notions > changer un nom > « Renommer » | Nouveau nom sur la carte | - | |
| 2.5 | Notion B > « Prérequis » > ajouter A ; puis notion A > ajouter B | Le second est refusé (cycle) | Parcours de graphe | |
| 2.6 | « Fusionner » deux notions | Une seule reste | - | |
| 2.7 | « Supprimer » une notion | Elle disparaît | - | |
| 2.8 | Réimporter le même PDF, puis **annuler** | Confirmation demandée, rien ne change | - | |
| 2.9 | Importer avec un deuxième PDF, **accepter** le remplacement | Notions et questions recalculées | Comme 2.3 | |

## 3. Professeur : le vrai cours

Mes cours > `Programmation Python` > « Ouvrir ». **Ne rien importer dans ce cours.**

| N° | Faire (fenêtre P) | Attendu | IA | OK |
|---|---|---|---|---|
| 3.1 | Mes cours > « Modifier » > date d'examen dans 3 semaines | Date affichée | - | |
| 3.2 | Validation des notions > chapitre 3 > « Parenthèses » > « Supprimer » | 58 notions (59 avant) | - | |
| 3.3 | Chapitre 4 > « Tuples » > « Points clés Feynman » | Phrases proposées | LSA | |
| 3.4 | Tout remplacer par `Un tuple est une séquence non mutable.` > « Valider » | « Points clés validés » | - | |
| 3.5 | Validation des questions : « Accepter », « Modifier », « Rejeter » | Compteurs à jour | - | |
| 3.6 | Relire toutes les questions **une par une** | Aucune à valider | - | |
| 3.7 | « Publier aux étudiants » | Bouton « Dépublier » | - | |

Bilan de la relecture : acceptées ____  modifiées ____  rejetées ____  (utile au rapport)

Ne pas cliquer sur « Accepter les ... restantes » : ce serait compté comme accepté sans relecture.

## 4. Étudiant : apprendre

| N° | Faire (fenêtre E) | Attendu | IA | OK |
|---|---|---|---|---|
| 4.1 | Mes cours > « S'inscrire » à Programmation Python (si pas déjà inscrit) | Cours actif | - | |
| 4.2 | Vue d'ensemble | « Premier jour », 0 notion évaluée | Priorités | |
| 4.3 | Quiz : répondre **faux** à une notion jamais évaluée | Cause affichée, 30 % → 15 % | Distracteurs typés, BKT, diagnostic | |
| 4.4 | Répondre **juste** à une autre notion jamais évaluée | 30 % → 65 % | BKT | |
| 4.5 | Finir la série de 5 > « Voir le bilan » | Note et causes | Diagnostic | |
| 4.6 | « Nouvelle série », encore 5 questions | Aucune question déjà vue | Priorités | |
| 4.7 | « Signaler cette question », motif `Énoncé peu clair` | « Signalement envoyé » | - | |
| 4.8 | Vue d'ensemble > « Pourquoi ? » | Maîtrise et erreurs expliquées | BKT, priorités | |
| 4.9 | « Par où commencer » > « Quiz » | Quiz ciblé sur cette notion | BKT (difficulté) | |
| 4.10 | Carte des notions : chercher `liste`, choisir une notion, survoler | Prérequis surlignés, couleurs | BKT, graphe | |
| 4.11 | Planning > date d'examen > « Calculer mon planning » | Sessions de 12 min, aucune découverte la veille | SM-2, priorités, graphe | |
| 4.12 | Cliquer une session à venir > « Déplacer » à une heure libre > « Recalculer » | Session épinglée conservée | - (puis SM-2) | |
| 4.13 | La déplacer après l'examen | Refus | - | |

## 5. Étudiant : tuteur socratique

| N° | Écrire ou cliquer (fenêtre E) | Attendu | IA | OK |
|---|---|---|---|---|
| 5.1 | `C'est quoi une boucle while ?` | Question guidée, page, type « définition » | BM25, Naive Bayes | |
| 5.2 | `Donne la réponse` | Refus | Règles | |
| 5.3 | « Indice suivant », 3 fois | 1/3, 2/3, 3/3 | Automate, graphe, idf | |
| 5.4 | « Voir l'extrait du cours » | Extrait et page | Automate | |
| 5.5 | Recharger la page, revenir au tuteur | Conversation conservée | - | |
| 5.6 | `Comment faire un couscous ?` | Refus ou demande de précision | BM25, seuils | |
| 5.7 | `Quelle différence entre un tuple et une liste ?` | Sujet du cours ; noter le type affiché : ________ | BM25, Naive Bayes | |

## 6. Étudiant : mode Feynman, notion « Tuples »

| N° | Écrire (fenêtre E), puis « Envoyer mon explication » | Attendu | IA | OK |
|---|---|---|---|---|
| 6.1 | `Un tuple c'est bien` | Refus, 8 mots minimum | - | |
| 6.2 | `Un tuple est une séquence en Python que je peux décrire comme non mutable.` | Expliqué | LSA, mots clés | |
| 6.3 | `Un tuple est une séquence qui est mutable et modifiable en Python.` | Contradiction | LSA, mots clés, négation | |
| 6.4 | `J'aime programmer le soir avec mes amis à la maison` | Manquant, avec une question | LSA, mots clés | |

## 7. Cours en direct

| N° | Fenêtre | Faire | Attendu | IA | OK |
|---|---|---|---|---|---|
| 7.1 | P | Live > titre `Les listes` > « Lancer » | EN DIRECT | - | |
| 7.2 | E | Cloche, puis Cours en direct | Notification, accès au live | - | |
| 7.3 | P | « Caméra et micro », accepter | E voit l'image | - | |
| 7.4 | E | « Activer le son » (avec un casque) | Son reçu : oui / non | - | |
| 7.5 | P | « Partager l'écran », puis « Arrêter le partage » | E voit l'écran, puis la caméra | - | |
| 7.6 | E | Poser une question | P la reçoit sans nom | - | |
| 7.7 | P | Mini-questions > « Nouvelle » : `Une liste est...`, `mutable`, `figée`, bonne réponse `mutable` | E peut répondre une fois | - | |
| 7.8 | P | « Fermer et montrer la réponse » | Résultats chez E | - | |
| 7.9 | P | « Ajouter » 4 points, voir ci-dessous | Visibles chez E | - | |
| 7.10 | E | Activer le mode focus, changer d'onglet, ajouter un point côté P, revenir | Noter ce qui s'affiche | - | |
| 7.11 | P | Recharger la page | Live et points retrouvés | - | |
| 7.12 | P | « Terminer » et confirmer | Fin chez E | TextRank, BM25 | |
| 7.13 | E | Lives passés > ouvrir | Résumé sans « Pensez au devoir » | TextRank, BM25 | |

Points, un par un : `Une liste est une séquence mutable` · `Un tuple est une séquence non mutable` · `Pensez au devoir` · `Une liste est déclarée avec des crochets`. Le point ajouté en 7.10 peut changer le résumé.

## 8. Classe, modération, administration

| N° | Fenêtre | Faire | Attendu | IA | OK |
|---|---|---|---|---|---|
| 8.1 | P | Tableau de classe (moins de 5 étudiants ayant répondu) | Résultats masqués | - | |
| 8.2 | P | Signalements > « Rejeter la question » | Signalement traité, question retirée | - | |
| 8.3 | A | Tableau de bord, Usage | Comptes, questions, appels par moteur | - | |
| 8.4 | A | Utilisateurs & rôles > « Créer un compte » professeur | Mot de passe provisoire affiché une fois | - | |
| 8.5 | A | Changer le rôle de ce compte, « Désactiver » | Sa connexion est refusée | - | |
| 8.6 | A | « Réactiver », « Nouveau mot de passe » | Connexion avec le nouveau | - | |
| 8.7 | A | Cours & établissements > « Archiver » puis « Restaurer » `Cours test` | Archivé, puis revenu | - | |
| 8.8 | P | Après 5 camarades : Tableau de classe | Pourcentages multiples de 5, sans nom | BKT, graphe, Naive Bayes | |
| 8.9 | P | Cliquer une notion | Détail : erreurs les plus fréquentes | BKT, distracteurs typés | |

## 8 bis. Datasets : exercices de code, suivi des étudiants, écran Datasets

Exercices de code : cours **Programmation Python** publié, fenêtre E.

| N° | Fenêtre | Faire | Attendu | IA | OK |
|---|---|---|---|---|---|
| D.1 | E | Menu > « Exercices de code » | Énoncé (anglais), tests, ligne `def` à compléter | MBPP, choix par priorité | |
| D.2 | E | « Vérifier » sans rien écrire | « 0 test(s) sur 3 », chaque test en échec avec la raison | Bac à sable | |
| D.3 | E | Écrire `import os` dans la fonction > « Vérifier » | « Code refusé avant exécution » | Bac à sable (analyse de l'arbre) | |
| D.4 | E | Corps : `while True:` puis `    pass` > « Vérifier » | « Arrêté après 4 secondes » | Bac à sable (délai) | |
| D.5 | E | Écrire une solution juste > « Vérifier » | « Tous les tests passent », maîtrise de la notion 30 % → 65 % | Bac à sable, BKT | |
| D.6 | E | « Exercice suivant » > « Voir la solution » > confirmer | Solution affichée ; Vue d'ensemble : une notion de plus évaluée, fragile | BKT | |
| D.7 | E | Liste des notions > « Boucles while » | Exercice où « Boucles while » apparaît | Lien code → notions (IDF) | |
| D.8 | P puis E | P : Mes cours > « Modifier » > Langage « Autre langage » ; E : recharger | L'onglet disparaît ; **remettre Python** ensuite | - | |

Suivi des étudiants : dans un **second** PowerShell, à la racine du projet, `.\preparer_demo.ps1` (6 comptes « Démo » avec 4 semaines de connexions, de réponses et d'exercices inventées).

| N° | Fenêtre | Faire | Attendu | IA | OK |
|---|---|---|---|---|---|
| D.9 | P | Menu > « Suivi des étudiants » | Démo Chaima « À risque », Démo Bilel « À surveiller », Démo Amira « Régulier », Démo Farès « Trop tôt » ; un vrai compte de 3 à 13 jours porte la mention « provisoire » | Régression logistique (OULAD) | |
| D.10 | E | Se déconnecter, se connecter `demo5@demo.mentora.tn` / `demo-mentora-2026` > Vue d'ensemble | Carte « Content de te revoir… », sans pourcentage | Régression logistique | |
| D.11 | A | Usage | Moteurs « Risque » et « Exercices » comptés | - | |
| D.12 | A | Menu > « Datasets » | 29 496 inscriptions, AUC 0,730 (règle 0,692), 521 / 974 exercices, journaux de nettoyage | - | |
| D.13 | navigateur | http://127.0.0.1:8000/api/docs puis http://127.0.0.1:8001/docs | Deux pages de documentation FastAPI | - | |
| D.14 | VS Code | Ouvrir les 3 notebooks de `datasets\notebooks`, noyau Anaconda, « Run All » | Aucune erreur, graphiques affichés | - | |
| D.15 | navigateur | Après 9.3 (relancé **sans** `-Docs`) : http://127.0.0.1:8000/api/docs | Page introuvable (404) | - | |
| D.16 | PowerShell | Après les tests : `.\preparer_demo.ps1 -Supprimer` | Activité retirée et « 6 compte(s) de démo supprimé(s) » ; plus de « Démo » dans le suivi ni dans la classe | - | |

## 9. Robustesse

| N° | Faire | Attendu | OK |
|---|---|---|---|
| 9.1 | `F12`, `Ctrl + Maj + M`, taille téléphone, visiter chaque écran | Aucun débordement de la page | |
| 9.2 | P : « Dépublier » | E n'accède plus au contenu ; republier aussitôt | |
| 9.3 | `Ctrl + C`, relancer `lancer.ps1` (sans `-Docs`) | Comptes, réponses, planning, brouillons de code conservés | |
| 9.4 | Fermer seulement le service IA : `Get-NetTCPConnection -State Listen -LocalPort 8001 \| % { taskkill /PID $_.OwningProcess /T /F }`, puis ouvrir le quiz | Message « le service IA ne répond pas », sans plantage ; relancer ensuite | |
| 9.5 | Relire la console des trois fenêtres | 401 avant connexion et 404 d'un cours sans PDF sont normaux ; noter le reste | |

## 10. Essais avec de vrais camarades (5 au minimum)

Chacun crée **son** compte, s'inscrit au cours, répond à 20 questions, pose 5 questions au tuteur, fait un Feynman, réussit 2 exercices de code, puis note de 1 à 5 :

| Camarade | Facile à utiliser | Causes d'erreur utiles | Tuteur utile | Exercices de code utiles | Planning utile | Remarque |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |

Depuis d'autres PC du même réseau : `.\lancer.ps1 -Reseau`, puis `http://ADRESSE-IP-DU-PC:8000`. Ne pas y répondre soi-même avec de faux comptes : les mesures seraient fausses.

Les réponses du compte de test comptent aussi dans les mesures. Le dire, ou faire les parties 4 à 6 avec un cours de test publié.

Ensuite, depuis `ai-service` : `.\.venv\Scripts\python.exe -m mentora.mesures reelles`

## 11. Problèmes trouvés

| N° du test | Ce que j'ai vu | Capture | Grave / gênant / mineur |
|---|---|---|---|
| | | | |
| | | | |

Tests réussis : ____ sur 89
