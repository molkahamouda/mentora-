"""Gabarits de questions « Qu'affiche ce programme ? » (cours Python).

Chaque gabarit tire des valeurs au hasard et renvoie (code, distracteurs).
Un distracteur = (affichage, type d'erreur, explication) : c'est ce qu'on
obtient en raisonnant avec CETTE erreur. La bonne réponse n'est pas écrite à la
main : elle vient de l'exécution du code du gabarit.
"""
from __future__ import annotations

import contextlib
import io
import random
from collections.abc import Callable
from dataclasses import dataclass

Distracteur = tuple[str, str, str]


@dataclass
class Gabarit:
    notion: str      # libellé, rapproché des notions du graphe par ses racines
    nom: str
    difficulte: int  # 1 à 3
    produire: Callable[[random.Random], tuple[str, list[Distracteur]]]


GABARITS: list[Gabarit] = []


def gabarit(notion: str, difficulte: int = 1):
    def enregistrer(f):
        GABARITS.append(Gabarit(notion, f.__name__, difficulte, f))
        return f
    return enregistrer


def executer(code: str) -> str:
    """Sortie d'un gabarit. Ne JAMAIS appeler sur du code venant d'un PDF."""
    tampon = io.StringIO()
    try:
        with contextlib.redirect_stdout(tampon):
            exec(code, {"__name__": "gabarit"})
    except Exception as e:
        return f"Une erreur {type(e).__name__}"
    return tampon.getvalue().rstrip("\n")


def nombres(r: random.Random, k: int, a: int = 2, b: int = 30) -> list[int]:
    return r.sample(range(a, b), k)


# ------------------------------------------------ variables
@gabarit("affectation")
def copie_de_valeur(r):
    x, n = nombres(r, 2)
    return (f"a = {x}\nb = a\na = a + {n}\nprint(a, b)", [
        (f"{x + n} {x + n}", "Affectation vue comme un lien permanent", "b a reçu la valeur de a à cet instant ; modifier a ensuite ne change pas b."),
        (f"{x} {x}", "Réaffectation ignorée", "a = a + ... remplace l'ancienne valeur de a."),
        (f"{x} {x + n}", "Variables inversées", "C'est a qui est modifiée, pas b.")])


@gabarit("conversions de type", 2)
def concatenation(r):
    x, y = nombres(r, 2)
    return (f'a = "{x}"\nb = "{y}"\nprint(a + b)', [
        (f"{x + y}", "Type ignoré (chaîne prise pour un nombre)", "Entre guillemets, ce sont des chaînes : + les colle."),
        (f"{x} {y}", "Concaténation confondue avec un affichage séparé", "+ colle les chaînes sans ajouter d'espace."),
        ("Une erreur TypeError", "Erreur imaginée", "+ est valide entre deux chaînes.")])


@gabarit("conversions de type", 2)
def conversion_int(r):
    x, y = nombres(r, 2)
    return (f'a = "{x}"\nprint(int(a) + {y})', [
        (f"{x}{y}", "Conversion ignorée", "int(a) donne un nombre : + additionne."),
        ("Une erreur TypeError", "Conversion ignorée", "L'erreur n'apparaîtrait que sans int()."),
        ("Une erreur ValueError", "Erreur imaginée", "La chaîne ne contient que des chiffres : int() réussit.")])


@gabarit("types élémentaires")
def type_division(r):
    b = r.randint(2, 6)
    a = b * r.randint(2, 6)
    return (f"x = {a} / {b}\nprint(type(x))", [
        ("<class 'int'>", "Confusion / et //", "/ donne toujours un float, même si le résultat est rond."),
        ("<class 'str'>", "Type mal identifié", "Aucune chaîne n'intervient dans ce calcul."),
        ("<class 'bool'>", "Type mal identifié", "Une division ne produit pas un booléen.")])


# ------------------------------------------------ opérateurs
@gabarit("comparaison des valeurs numériques")
def comparer_nombres(r):
    a, b = sorted(nombres(r, 2))
    return (f"a = {a}\nb = {b}\nprint(a == b, a <= b)", [
        ("True True", "Confusion = et ==", "== teste l'égalité, il n'affecte rien."),
        ("False False", "Sens de la comparaison inversé", f"{a} est bien inférieur à {b}."),
        ("True False", "Résultats inversés", "Le premier test est l'égalité, le second « inférieur ou égal ».")])


@gabarit("comparaison des valeurs non numériques", 2)
def comparer_chaines(r):
    maj, mini = r.choice([("Zoo", "abricot"), ("Tunis", "eau"), ("Python", "cours")])
    return (f'print("{maj}" < "{mini}", "{mini}" == "{mini.capitalize()}")', [
        ("False False", "Ordre alphabétique sans tenir compte de la casse", "Les majuscules sont classées avant les minuscules."),
        ("True True", "Casse ignorée", "Majuscule et minuscule sont des caractères différents."),
        ("Une erreur TypeError", "Erreur imaginée", "Deux chaînes sont comparables avec < et ==.")])


@gabarit("opérateurs appartenance identité")
def appartenance(r):
    mot = r.choice(["bonjour", "python", "variable"])
    sous, absent = mot[1:4], mot[0] + mot[2]
    return (f'print("{sous}" in "{mot}", "{absent}" in "{mot}")', [
        ("False False", "in limité à un seul caractère", "in accepte une sous-chaîne entière."),
        ("True True", "Lettres non consécutives acceptées", "Les caractères doivent se suivre."),
        ("Une erreur TypeError", "Erreur imaginée", "in est valide entre deux chaînes.")])


@gabarit("and")
def et_ou(r):
    p, q = r.choice([("True", "False"), ("False", "True")])
    return (f"p = {p}\nq = {q}\nprint(p and q, p or q)", [
        ("True False", "Confusion and / or", "and exige les deux, or une seule."),
        ("True True", "and traité comme or", "and n'est vrai que si les deux sont vrais."),
        ("False False", "or traité comme and", "or est vrai dès que l'un est vrai.")])


@gabarit("or")
def ou_seul(r):
    a, b = nombres(r, 2)
    return (f"a = {a}\nprint(a > {a + b} or a == {a}, a > {a + b} or a < {a})", [
        ("False False", "or traité comme and", "or est vrai dès que l'un est vrai."),
        ("True True", "Opérande faux ignoré", "Les deux tests du second or sont faux."),
        ("False True", "Résultats inversés", "Évalue chaque test de gauche à droite.")])


@gabarit("not")
def negation(r):
    a = r.randint(5, 20)
    return (f"a = {a}\nprint(not a > {a - 3}, not a == {a + 1})", [
        ("True False", "Négation oubliée", "not inverse le résultat du test."),
        ("True True", "Négation oubliée", "Le premier test est vrai, donc not le rend faux."),
        ("False False", "Négation appliquée deux fois", "Le second test est faux, donc not le rend vrai.")])


@gabarit("expression logique", 3)
def priorite_logique(r):
    a = r.randint(5, 20)
    return (f"a = {a}\np = a > 0\nq = a == {a + 1}\nprint(p or q and q, not q or p)", [
        ("False True", "Priorité des opérateurs (or avant and)", "and est évalué avant or."),
        ("True False", "Priorité des opérateurs (not appliqué à tout)", "not ne porte que sur l'opérande qui le suit."),
        ("False False", "Priorité des opérateurs", "Ordre : not, puis and, puis or.")])


@gabarit("opérateurs mathématiques")
def division_entiere(r):
    b = r.randint(3, 7)
    q, reste = r.randint(2, 6), r.randint(1, b - 1)
    a = b * q + reste
    return (f"print({a} // {b}, {a} % {b})", [
        (f"{reste} {q}", "Confusion // et %", "// donne le quotient, % le reste."),
        (f"{a / b:.2f} {reste}", "Confusion / et //", "// garde seulement la partie entière."),
        (f"{q + 1} {reste}", "Arrondi au lieu de partie entière", "// n'arrondit pas au supérieur.")])


@gabarit("opérateurs mathématiques", 2)
def priorite_calcul(r):
    a, b, c = nombres(r, 3, 2, 9)
    return (f"print({a} + {b} * {c} ** 2)", [
        (f"{(a + b) * c ** 2}", "Priorité des opérateurs", "* et ** passent avant +."),
        (f"{a + (b * c) ** 2}", "Priorité des opérateurs (** après *)", "** est prioritaire sur *."),
        (f"{a + b * c * 2}", "Confusion ** et *", "** est la puissance.")])


@gabarit("raccourcis auto-affectation")
def auto_affectation(r):
    x, n, m = nombres(r, 3, 2, 9)
    return (f"x = {x}\nx += {n}\nx *= {m}\nprint(x)", [
        (f"{x + n * m}", "Priorité appliquée entre deux instructions", "Chaque ligne est terminée avant la suivante."),
        (f"{n * m}", "Confusion += et =", "+= part de l'ancienne valeur de x."),
        (f"{x}", "Réaffectation ignorée", "+= et *= modifient x.")])


# ------------------------------------------------ conteneurs
FRUITS = ["pomme", "kiwi", "figue", "datte", "poire", "orange"]


@gabarit("indice")
def indice_liste(r):
    l = r.sample(FRUITS, 4)
    i = r.randint(1, 2)
    return (f"l = {l}\nprint(l[{i}])", [
        (l[i - 1], "Indice décalé de 1 (compter à partir de 1)", "Le premier élément a l'indice 0."),
        (l[i + 1], "Indice décalé de 1", "L'indice i désigne le (i+1)-ième élément."),
        ("Une erreur IndexError", "Erreur imaginée", "L'indice est compris entre 0 et n-1.")])


@gabarit("indice", 2)
def indice_negatif(r):
    l = r.sample(FRUITS, 6)
    return (f"l = {l}\nprint(l[-2])", [
        (l[2], "Signe de l'indice ignoré", "Un indice négatif compte depuis la fin."),
        (l[-3], "Indice négatif décalé de 1", "-1 est le dernier élément, -2 l'avant-dernier."),
        ("Une erreur IndexError", "Indices négatifs inconnus", "Python accepte les indices négatifs.")])


@gabarit("indice")
def indice_hors_limites(r):
    l = r.sample(FRUITS, 3)
    return (f"l = {l}\nprint(l[3])", [
        (l[2], "Indice décalé de 1 (compter à partir de 1)", "Le dernier indice est n-1, ici 2."),
        (l[0], "Liste vue comme circulaire", "Python ne revient pas au début."),
        ("None", "Absence d'erreur supposée", "Un indice trop grand provoque une erreur.")])


@gabarit("tranches", 2)
def tranche(r):
    l = nombres(r, 6, 1, 30)
    m, n = r.choice([(1, 4), (2, 5), (1, 3)])
    return (f"l = {l}\nprint(l[{m}:{n}])", [
        (f"{l[m:n + 1]}", "Borne de fin incluse", "La borne de fin est exclue."),
        (f"{l[m - 1:n]}", "Indice décalé de 1 (compter à partir de 1)", "Le premier élément a l'indice 0."),
        (f"{l[m - 1:n - 1]}", "Indice décalé de 1 sur les deux bornes", "Les indices commencent à 0.")])


@gabarit("listes", 2)
def alias_liste(r):
    l = nombres(r, 3)
    n = r.randint(31, 40)
    return (f"a = {l}\nb = a\nb.append({n})\nprint(a)", [
        (f"{l}", "Alias pris pour une copie", "b = a ne copie pas : les deux noms désignent la même liste."),
        (f"{l + [[n]]}", "Confusion append / liste imbriquée", "append ajoute l'élément lui-même."),
        ("Une erreur TypeError", "Mutabilité oubliée", "Une liste est modifiable.")])


@gabarit("méthodes associées aux listes", 3)
def tri_renvoie_none(r):
    l = nombres(r, 4)
    return (f"l = {l}\nprint(l.sort())", [
        (f"{sorted(l)}", "Méthode supposée renvoyer la liste", "sort() modifie la liste et renvoie None."),
        (f"{l}", "Effet de la méthode ignoré", "On affiche la valeur renvoyée par sort(), pas l."),
        (f"{sorted(l, reverse=True)}", "Ordre de tri inversé", "sort() trie dans l'ordre croissant.")])


@gabarit("méthodes associées aux listes", 2)
def remove_ou_del(r):
    l = r.sample([1, 3, 5, 6, 8], 4)
    l.insert(r.choice([0, 1, 3]), 2)  # 2 n'est jamais à l'indice 2
    reste = [x for x in l if x != 2]
    par_indice = l[:2] + l[3:]
    return (f"l = {l}\nl.remove(2)\nprint(l)", [
        (f"{par_indice}", "Confusion valeur / indice", "remove() prend une valeur, del un indice."),
        (f"{l}", "Effet de la méthode ignoré", "remove() modifie la liste."),
        (f"{reste[:-1]}", "Confusion remove / pop", "remove() ne retire que la valeur donnée.")])


@gabarit("liste compréhension", 2)
def comprehension(r):
    l = nombres(r, 5, 1, 9)
    k = sorted(l)[2]
    return (f"l = {l}\nprint([x * 2 for x in l if x > {k}])", [
        (f"{[x * 2 for x in l]}", "Condition ignorée", "Seuls les éléments vérifiant le if sont gardés."),
        (f"{[x for x in l if x > k]}", "Transformation ignorée", "x * 2 est appliqué à chaque élément gardé."),
        (f"{[x * 2 for x in l if x >= k]}", "Confusion > et >=", "L'inégalité est stricte.")])


@gabarit("tuples")
def tuple_non_modifiable(r):
    t = tuple(nombres(r, 3))
    n = r.randint(31, 40)
    return (f"t = {t}\nt[0] = {n}\nprint(t)", [
        (f"{(n,) + t[1:]}", "Mutabilité oubliée (tuple pris pour une liste)", "Un tuple n'est pas modifiable."),
        (f"{t}", "Absence d'erreur supposée", "La modification est refusée par une erreur, pas ignorée."),
        ("Une erreur IndexError", "Type d'erreur confondu", "L'indice existe ; c'est la modification qui est interdite.")])


@gabarit("chaines de caractères", 2)
def chaine_non_modifiee(r):
    s = r.choice(["bonjour", "python", "salut"])
    return (f's = "{s}"\ns.upper()\nprint(s)', [
        (s.upper(), "Mutabilité oubliée (chaîne supposée modifiée)", "upper() renvoie une nouvelle chaîne, s ne change pas."),
        (s.capitalize(), "Confusion upper / capitalize", "Et le résultat de upper() n'est pas conservé ici."),
        ("None", "Méthode supposée vider la variable", "s garde sa valeur.")])


@gabarit("méthodes associées aux chaînes de caractères", 2)
def decoupage(r):
    mots = r.sample(FRUITS, 3)
    s = ",".join(mots)
    return (f's = "{s}"\nprint(s.split(",", 1))', [
        (f"{mots}", "Paramètre maxsplit ignoré", "1 limite à une seule coupure."),
        (f"{[','.join(mots[:2]), mots[2]]}", "Découpage depuis la fin", "split coupe à partir de la gauche."),
        (f"{mots[:1]}", "Reste de la chaîne perdu", "Le reste est gardé dans le dernier élément.")])


@gabarit("dictionnaires", 2)
def cle_existante(r):
    x, y, z = nombres(r, 3)
    return (f"d = {{'a': {x}, 'b': {y}}}\nd['a'] = {z}\nprint(d)", [
        (f"{{'a': {x}, 'b': {y}, 'a': {z}}}", "Clé supposée dupliquée", "Une clé est unique : sa valeur est remplacée."),
        (f"{{'a': {x}, 'b': {y}}}", "Mutabilité oubliée", "Un dictionnaire est modifiable."),
        ("Une erreur KeyError", "Erreur imaginée", "Affecter une clé ne provoque pas de KeyError.")])


@gabarit("parcourir dictionnaire", 2)
def parcours_dictionnaire(r):
    x, y = nombres(r, 2)
    return (f"d = {{'a': {x}, 'b': {y}}}\nfor e in d:\n    print(e, end=' ')", [
        (f"{x} {y}", "Confusion clé / valeur", "Le parcours direct donne les clés."),
        (f"('a', {x}) ('b', {y})", "Confusion avec items()", "Il faudrait d.items() pour les couples."),
        ("0 1", "Dictionnaire vu comme une liste indexée", "Un dictionnaire n'a pas d'indices.")])


@gabarit("ensembles")
def doublons(r):
    a, b, c = nombres(r, 3)
    return (f"e = set([{a}, {b}, {a}, {c}, {a}])\nprint(len(e))", [
        ("5", "Doublons conservés", "Un ensemble ne garde qu'un exemplaire de chaque valeur."),
        ("2", "Valeurs répétées supprimées entièrement", "La valeur répétée est gardée une fois."),
        ("4", "Un seul doublon retiré", "Tous les doublons sont retirés.")])


@gabarit("len")
def longueur(r):
    mot = r.choice(["python", "cours", "variable"])
    return (f'print(len("{mot} 1"))', [
        (f"{len(mot) + 1}", "Espace non compté", "L'espace est un caractère."),
        (f"{len(mot) + 3}", "Guillemets comptés ou décalage de 1", "On compte exactement les caractères."),
        ("2", "Confusion caractères / mots", "len() compte les caractères d'une chaîne.")])


@gabarit("max min sum", 2)
def max_dictionnaire(r):
    k1, k2 = sorted(nombres(r, 2, 1, 9))
    return (f"d = {{{k1}: 50, {k2}: 20}}\nprint(max(d), sum(d))", [
        ("50 70", "Confusion clé / valeur", "Par défaut, max et sum travaillent sur les clés."),
        (f"{k1} {k1 + k2}", "Clé de la plus grande valeur", "max compare les clés elles-mêmes."),
        (f"{k2} 70", "Confusion clé / valeur", "sum additionne aussi les clés.")])


@gabarit("range", 2)
def bornes_range(r):
    a, p = r.randint(1, 4), r.randint(2, 3)
    b = a + 3 * p
    return (f"print(list(range({a}, {b}, {p})))", [
        (f"{list(range(a, b + 1, p))}", "Borne de fin incluse", "La valeur d'arrêt est exclue."),
        (f"{list(range(a, b))}", "Pas ignoré", "Le troisième paramètre est le pas."),
        (f"{list(range(0, b, p))}", "Valeur de début ignorée", "Le premier paramètre est la valeur de début.")])


# ------------------------------------------------ structures de contrôle
@gabarit("indentation", 2)
def hors_de_la_boucle(r):
    n = r.randint(3, 4)
    return (f'for i in range({n}):\n    x = i\nprint("fin", x)', [
        (" ".join(f"fin {i}" for i in range(n)), "Indentation ignorée (ligne vue dans la boucle)", "print n'est pas indenté : il s'exécute une fois, après la boucle."),
        (f"fin {n}", "Borne de fin incluse", f"range({n}) s'arrête à {n - 1}."),
        ("fin 0", "Boucle arrêtée au premier tour", "x garde la valeur du dernier tour.")])


@gabarit("if", 2)
def deux_if(r):
    a = r.randint(11, 20)
    return (f'a = {a}\nif a > 5:\n    print("A", end=" ")\nif a > 10:\n    print("B", end=" ")\nprint("C")', [
        ("A C", "if successifs confondus avec elif", "Ce sont deux if indépendants : les deux sont testés."),
        ("A B", "Indentation ignorée", "La dernière ligne n'est pas dans le if : elle s'exécute toujours."),
        ("B C", "Seule la condition la plus forte retenue", "La première condition est vraie aussi.")])


@gabarit("if-else")
def si_sinon(r):
    a = r.randint(5, 20)
    return (f'a = {a}\nif a > {a}:\n    print("X", end=" ")\nelse:\n    print("Y", end=" ")\nprint("Z")', [
        ("X Z", "Confusion > et >=", "a n'est pas strictement supérieur à lui-même."),
        ("X Y Z", "Les deux branches exécutées", "Une seule des deux branches s'exécute."),
        ("Y", "Suite du programme oubliée", "La dernière ligne est hors du else.")])


@gabarit("if-elif", 2)
def si_sinon_si(r):
    a = r.randint(11, 20)
    return (f'a = {a}\nif a > 5:\n    print("A", end=" ")\nelif a > 10:\n    print("B", end=" ")\nprint("C")', [
        ("A B C", "elif confondu avec if", "Dès qu'une branche est prise, les elif sont ignorés."),
        ("B C", "Seule la condition la plus forte retenue", "La première condition vraie l'emporte."),
        ("A", "Suite du programme oubliée", "La dernière ligne est hors du bloc.")])


@gabarit("boucles for")
def somme_boucle(r):
    n = r.randint(4, 6)
    s = sum(range(n))
    return (f"s = 0\nfor i in range({n}):\n    s = s + i\nprint(s)", [
        (f"{s + n}", "Borne de fin incluse", f"range({n}) s'arrête à {n - 1}."),
        (f"{n - 1}", "Accumulation oubliée", "s garde la somme des tours précédents."),
        (f"{n}", "Confusion somme / nombre de tours", "On ajoute i, pas 1.")])


@gabarit("itération indices", 2)
def iteration_indices(r):
    l = r.sample(FRUITS, 3)
    return (f"l = {l}\nfor i in range(len(l)):\n    print(i, end=' ')", [
        (" ".join(l), "Confusion indice / élément", "i est l'indice ; l'élément serait l[i]."),
        ("1 2 3", "Indice décalé de 1 (compter à partir de 1)", "range commence à 0."),
        ("0 1 2 3", "Borne de fin incluse", "Le dernier indice est len(l) - 1.")])


@gabarit("boucles while", 2)
def apres_while(r):
    n = r.randint(3, 7)
    return (f"i = 1\nwhile i <= {n}:\n    i = i + 1\nprint(i)", [
        (f"{n}", "Dernier tour oublié", f"Avec i = {n} la condition est encore vraie : un tour de plus."),
        (f"{n + 2}", "Un tour de trop", f"À i = {n + 1} la condition est fausse."),
        ("1", "Mise à jour ignorée", "i augmente à chaque tour.")])
