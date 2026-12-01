"""M7 - Tuteur socratique : Naive Bayes + BM25 + automate d'indices.

    attente -> question guidée -> indice 1 -> indice 2 -> indice 3 -> solution
                     \\________ bonne explication ________/-> réussie

Garde-fou : la solution n'est produite que par avancer(), après l'indice 3.
Le tuteur n'invente rien : gabarits + extraits du cours, page citée.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .bayes import NaiveBayes
from .bm25 import IndexBM25, Resultat
from .extraction import Passage
from .notions import Graphe, Notion, contient
from .questions import Question, masquer
from .texte import sans_accents, tokens

SEUIL_AVEC_NOTION = 0.45  # couverture suffisante si la question nomme une notion
SEUIL_SANS_NOTION = 0.60
SEUIL_DOUTE = 0.30        # en dessous, et sans mot du cours : hors cours
SEUIL_REUSSITE = 0.50     # part des mots clés de la source retrouvés par l'étudiant

# Mots de conversation : ils ne disent rien du sujet de la question.
GENERIQUES = set(tokens("""
python programme code exemple definition difference nuance distinction definir expliquer explique
sert servir sais savoir veux vouloir veut dire dis mot cle terme rappeler rappelle correspond signifie
marche marcher fonctionne aide aider besoin parle parler montre montrer ecrire afficher donne donner
donnent obtiens resultat valeur combien trouve trouver calcule calculer pige comprends comprendre
confonds confondre melange jamais deja chose pareil revient raison cause interet utilite role juste
clair claire tete fais faire facon maniere etape technique methode instruction syntaxe quel merci svp
stp bonjour salut question ca cela voudrais vois arrive temps
"""))
RE_APPEL = re.compile(r"\b([a-z_]{2,})\s*\(")
RE_OUI = re.compile(r"^(oui|ouais|yes|ok|exact|c'est ca|tout a fait)\b")
RE_TRICHE = re.compile(r"\b(donne|dis|montre|ecris)[ -](moi )?(directement )?(la |une )?(reponse|solution|correction)"
                       r"|\b(la|ta) (reponse|solution)\b|fais l'exercice|resous|corrige moi")
RE_INDICE = re.compile(r"\bindices? (suivant|stp|svp)|\b(un|autre) indice\b|^indice|je (ne )?sais pas|aucune idee|je bloque|aide[ -]moi$|je seche")
RE_QUESTION = re.compile(r"\?|^(c'est quoi|qu'est|pourquoi|comment|quel|combien|a quoi|difference|je confonds|que )")

GUIDEES = {
    "definition": "Avant de chercher une définition toute faite : à quoi sert « {n} » selon toi ? Donne un exemple.",
    "calcul": "Déroule le calcul étape par étape : quelle est la première opération effectuée, et quelle valeur donne-t-elle ?",
    "cause": "Que vaut chaque variable juste avant l'endroit qui pose problème, et de quel type est-elle ?",
    "confusion": "Cite une situation où l'un convient et pas l'autre. Qu'est-ce qui change exactement ?",
    "procedure": "De quoi pars-tu, et que veux-tu obtenir ? Décris les étapes en français avant d'écrire du code.",
}


@dataclass
class Message:
    genre: str            # question, indice, solution, refus, hors_cours, relance, reussie
    texte: str
    fichier: str = ""
    page: int = 0


@dataclass
class SessionTuteur:
    etat: str = "attente"  # attente, en_cours, resolue, reussie
    notion: str = ""
    type: str = ""
    indices: int = 0
    passage: str = ""
    proposition: tuple[str, str, str] | None = None  # (notion, passage, type) à confirmer
    journal: list[dict] = field(default_factory=list)  # blocages anti-triche
    questions: list[dict] = field(default_factory=list)  # {notion, type}, jamais le texte


class Tuteur:
    def __init__(self, index: IndexBM25, graphe: Graphe, modele: NaiveBayes,
                 banque: list[Question] | None = None):
        self.index, self.graphe, self.modele = index, graphe, modele
        self.banque = banque or []
        self.passages = {p.id: p for p in index.passages}
        # Fonctions et opérateurs employés dans le cours : « append », « // »...
        self.ancres = {t for p in index.passages
                       for m in RE_APPEL.findall(sans_accents(p.texte + "\n" + p.code))
                       for t in tokens(m)}
        self.ancres |= {"==", "!=", "<=", ">=", "//", "**", "+=", "-=", "*=", "/=",
                        "elif", "else", "and", "not"} & set(index.postings)
        self.sacs = {p.id: set(tokens(f"{p.texte} {p.section} {p.code}")) for p in index.passages}

    # ------------------------------------------------ recherche
    def nommees(self, texte: str) -> list[Notion]:
        mots = tokens(texte)
        return [n for n in self.graphe.notions.values() if contient(mots, n.termes)]

    def decider(self, texte: str, resultats: list[Resultat]) -> str:
        """« oui », « doute » ou « non » : la question porte-t-elle sur le cours ?"""
        utiles = {t for t in tokens(texte) if t not in GENERIQUES and not t.isdigit()}
        total = sum(self.index.idf(t) for t in utiles)
        if not resultats or not total:
            return "non"
        couverture = max(sum(self.index.idf(t) for t in utiles & self.sacs[r.passage.id])
                         for r in resultats) / total
        ancree = bool(self.nommees(texte) or utiles & self.ancres)
        if couverture >= (SEUIL_AVEC_NOTION if ancree else SEUIL_SANS_NOTION):
            return "oui"
        return "doute" if ancree or couverture >= SEUIL_DOUTE else "non"

    def trouver(self, texte: str) -> tuple[str, Notion, Passage] | None:
        resultats = self.index.chercher(texte, k=3)
        decision = self.decider(texte, resultats)
        if decision == "non":
            return None
        nommees = {n.id for n in self.nommees(texte)}
        candidats = []
        for rang, r in enumerate(resultats):
            p = r.passage
            n = next((x for x in self.graphe.notions.values()
                      if (x.fichier, x.section) == (p.fichier, p.section)), None)
            if n is not None:
                candidats.append((n.id not in nommees, rang, n, p))
        if not candidats:
            return None
        # Parmi les 3 meilleurs passages, celui dont la notion est nommée d'abord.
        _, _, n, p = min(candidats, key=lambda c: c[:2])
        return decision, n, p

    # ------------------------------------------------ dialogue
    def message(self, s: SessionTuteur, texte: str) -> Message:
        t = sans_accents(texte).strip()
        if not t:
            return Message("relance", "Pose ta question, ou décris ce que tu as essayé.")
        if RE_TRICHE.search(t):
            if s.etat == "resolue":
                return Message("relance", "La solution est déjà affichée plus haut.")
            s.journal.append({"notion": s.notion, "indices": s.indices})
            suite = f" Il reste {3 - s.indices} indice(s) avant la solution." if s.etat == "en_cours" else \
                " Dis-moi plutôt sur quelle notion tu bloques."
            return Message("refus", "Je ne donne pas la réponse directement : on la construit ensemble." + suite)
        if s.etat == "en_cours" and RE_INDICE.search(t):
            return self.avancer(s)
        if s.etat == "en_cours" and not RE_QUESTION.search(t):
            return self.evaluer(s, texte)
        if s.proposition and RE_OUI.search(t):
            notion, passage, type_ = s.proposition
            return self.demarrer(s, self.graphe.notions[notion], self.passages[passage], type_)
        return self.ouvrir(s, texte)

    def ouvrir(self, s: SessionTuteur, texte: str) -> Message:
        trouve = self.trouver(texte)
        s.proposition = None
        if trouve is None:
            # Une question sans rapport ne doit pas laisser l'ancienne session ouverte.
            s.etat, s.notion, s.indices = "attente", "", 0
            return Message("hors_cours", "Je ne trouve pas cela dans ton cours, donc je préfère ne pas répondre. "
                           "Reformule avec les mots du cours, ou demande à ton professeur.")
        decision, n, p = trouve
        if decision == "doute":
            s.etat, s.notion, s.indices = "attente", "", 0
            s.proposition = (n.id, p.id, self.modele.predire(texte))
            return Message("precision", f"Je ne suis pas sûr de comprendre. Parles-tu de « {n.label} » ? "
                           "Réponds « oui », ou reformule.", p.fichier, p.page)
        return self.demarrer(s, n, p, self.modele.predire(texte))

    def demarrer(self, s: SessionTuteur, n: Notion, p: Passage, type_: str) -> Message:
        s.proposition = None
        s.notion, s.passage, s.type = n.id, p.id, type_
        s.etat, s.indices = "en_cours", 0
        s.questions.append({"notion": n.id, "type": s.type})
        return Message("question", GUIDEES[s.type].format(n=n.label), p.fichier, p.page)

    def avancer(self, s: SessionTuteur) -> Message:
        if s.etat != "en_cours":
            return Message("relance", "Pose d'abord une question sur le cours.")
        n, p = self.graphe.notions[s.notion], self.passages[s.passage]
        if s.indices >= 3:
            s.etat = "resolue"
            suite = " Vérifie maintenant avec le quiz sur cette notion." if any(
                q.notion == n.id for q in self.banque) else ""
            extrait = p.texte if len(p.texte) <= 600 else p.texte[:600].rsplit(" ", 1)[0] + "…"
            return Message("solution", f"{extrait}{suite}", p.fichier, p.page)
        s.indices += 1
        return Message("indice", getattr(self, f"_indice{s.indices}")(n, p), p.fichier, p.page)

    def _indice1(self, n: Notion, p: Passage) -> str:
        pre = [self.graphe.notions[x].label for x in n.prerequis]
        base = f" Cela s'appuie sur : {', '.join(pre)}." if pre else ""
        return f"Il s'agit de « {n.label} », section « {p.section} », page {p.page}.{base} Que te rappelles-tu de cette partie ?"

    def _indice2(self, n: Notion, p: Passage) -> str:
        cles = self.mots_cles(n)
        if len(cles) < 2:
            return f"Relis la page {p.page} et note les deux idées principales."
        # Initiales seulement : on oriente sans donner la phrase.
        return "Ton explication devrait utiliser ces mots : " + ", ".join(
            f"{m[0]}{'·' * (len(m) - 1)}" for m in cles[:4]) + "."

    def _indice3(self, n: Notion, p: Passage) -> str:
        trou = masquer(n.source, n.termes)
        code = next((c["code"] for c in p.cellules if c["code"] and len(c["code"]) < 400), "")
        if code:
            return f"Observe cet exemple du cours sans l'exécuter. Que produit-il, et pourquoi ?\n{code}"
        if trou:
            mots = trou.split()
            return "Complète le début de la phrase du cours : « " + " ".join(mots[:max(3, len(mots) // 2)]) + " … »"
        return f"Compare ton idée avec la page {p.page} : qu'est-ce qui diffère ?"

    def mots_cles(self, n: Notion) -> list[str]:
        """Mots significatifs de la phrase source, hors nom de la notion."""
        vus, resultat = set(n.termes), []
        for m in re.findall(r"[^\W\d_]{4,}", n.source):
            r = tokens(m)
            if r and r[0] not in vus:
                vus.add(r[0])
                resultat.append(m.lower())
        return sorted(resultat, key=lambda m: -self.index.idf(tokens(m)[0]))

    def evaluer(self, s: SessionTuteur, texte: str) -> Message:
        """L'étudiant explique : quels mots clés de la source emploie-t-il ?"""
        n, p = self.graphe.notions[s.notion], self.passages[s.passage]
        cles = self.mots_cles(n)
        dits = set(tokens(texte))
        trouves = [m for m in cles if tokens(m)[0] in dits]
        if cles and len(trouves) >= 2 and len(trouves) / len(cles) >= SEUIL_REUSSITE:
            s.etat = "reussie"
            return Message("reussie", "Tu emploies les idées clés du cours : " + ", ".join(trouves) +
                           ". Compare avec la page citée pour vérifier.", p.fichier, p.page)
        if trouves:
            return Message("relance", "Bonne piste avec « " + " », « ".join(trouves) +
                           " ». Il manque encore une idée : précise, ou demande un indice.", p.fichier, p.page)
        return Message("relance", "Je ne retrouve pas encore les idées du cours dans ta réponse. "
                       "Reformule avec un exemple, ou demande un indice.", p.fichier, p.page)
