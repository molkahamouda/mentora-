"""M1 - PDF -> sections -> passages paginés.

PyMuPDF ne sert qu'à lire les caractères et leur position ; toute la
structuration (titres, paragraphes, code, passages) est faite ici.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

MAX_MOTS = 150   # taille visée d'un passage
MIN_MOTS = 40    # en dessous, on fusionne avec le passage précédent

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
# Certains PDF LaTeX écrivent l'accent AVANT la lettre : « syst`emes ».
ACCENTS = {"`": "̀", "´": "́", "ˆ": "̂", "¨": "̈", "¸": "̧"}
RE_ACCENT = re.compile(r"([`´ˆ¨¸])([A-Za-zı])")
RE_NUMERO = re.compile(r"^(\d+(?:\.\d+)*)\s+(\S.*)$")
RE_PUCE = re.compile(r"^(•|—|–|-\.)\s*")
RE_INVITE = re.compile(r"^\[\d+\]:")
RE_MONO = re.compile(r"mono|courier|consol|cmtt", re.I)
RE_GRAS = re.compile(r"bold|cmbx", re.I)


@dataclass
class Ligne:
    texte: str
    page: int
    x0: float
    x1: float
    y: float
    taille: float
    gras: bool
    mono: bool


@dataclass
class Bloc:
    genre: str  # "texte" ou "code"
    texte: str
    page: int
    page_fin: int
    base_x: float = 0.0  # code : abscisse de l'indentation nulle
    coupe: int = -1      # code : position où commence la sortie, -1 si aucune
    sur: bool = True     # faux si un saut de page rend la séparation ambiguë


@dataclass
class Section:
    numero: str
    titre: str
    page: int
    blocs: list[Bloc] = field(default_factory=list)


@dataclass
class Passage:
    id: str
    fichier: str
    chapitre: str
    section: str
    page: int
    page_fin: int
    texte: str
    code: str
    cellules: list[dict] = field(default_factory=list)  # {code, sortie, page}

    def to_dict(self) -> dict:
        return asdict(self)


def reparer_texte(texte: str) -> str:
    """Ligatures et accents décomposés (texte courant uniquement)."""
    for lig, remplacement in LIGATURES.items():
        texte = texte.replace(lig, remplacement)

    def recoller(m: re.Match) -> str:
        lettre = "i" if m.group(2) == "ı" else m.group(2)
        compose = unicodedata.normalize("NFC", lettre + ACCENTS[m.group(1)])
        return compose if len(compose) == 1 else m.group(0)

    return unicodedata.normalize("NFC", RE_ACCENT.sub(recoller, texte))


def lire_lignes(doc) -> list[Ligne]:
    lignes: list[Ligne] = []
    for page in doc:
        for bloc in page.get_text("dict")["blocks"]:
            for brut in bloc.get("lines", []):
                spans = [s for s in brut["spans"] if s["text"]]
                texte = "".join(s["text"] for s in spans)
                if not texte.strip():
                    continue
                x0, y0, x1, _ = brut["bbox"]
                # Pied de page : un nombre seul en bas de page.
                if texte.strip().isdigit() and y0 > 0.87 * page.rect.height:
                    continue
                nb = len(texte)
                mono = sum(len(s["text"]) for s in spans if RE_MONO.search(s["font"])) > nb / 2
                gras = bool(RE_GRAS.search(spans[0]["font"]))
                ligne = Ligne(texte, page.number + 1, x0, x1, y0,
                              round(spans[0]["size"], 1), gras, mono)
                prec = lignes[-1] if lignes else None
                # Deux segments côte à côte = une seule ligne visuelle.
                if (prec and prec.page == ligne.page and abs(prec.y - y0) < 2.5
                        and x0 >= prec.x1 - 2):
                    ecart = max(1, round((x0 - prec.x1) / (0.525 * prec.taille))) if prec.mono else 1
                    prec.texte += " " * ecart + texte
                    prec.x1 = x1
                else:
                    lignes.append(ligne)
    return lignes


def est_titre(ligne: Ligne, corps: float) -> bool:
    if ligne.mono or not ligne.gras:
        return False
    if ligne.taille >= corps + 0.8:
        return True
    return bool(re.match(r"^\d+\.\d+(\.\d+)*\s+\S", ligne.texte))


def joindre(avant: str, apres: str) -> str:
    if re.search(r"[^\W\d_]-$", avant) and apres[:1].isalpha():
        return (avant[:-1] if apres[0].islower() else avant) + apres
    return avant + " " + apres


def structurer(lignes: list[Ligne]) -> tuple[str, list[Section]]:
    """Renvoie (titre du chapitre, sections)."""
    tailles: Counter = Counter()
    for l in lignes:
        if not l.mono:
            tailles[l.taille] += len(l.texte)
    corps = tailles.most_common(1)[0][0]

    taille_max = max(l.taille for l in lignes if l.page == 1)
    chapitre = reparer_texte(" ".join(
        l.texte.strip() for l in lignes if l.page == 1 and l.taille == taille_max))

    sections = [Section("", chapitre, 1)]
    prec: Ligne | None = None
    for l in lignes:
        if l.page == 1 and l.taille == taille_max:
            continue
        if est_titre(l, corps):
            texte = re.sub(r"\s+", " ", reparer_texte(l.texte)).strip()
            m = RE_NUMERO.match(texte)
            sections.append(Section(m.group(1) if m else "", m.group(2) if m else texte, l.page))
            prec = None
            continue

        blocs = sections[-1].blocs
        dernier = blocs[-1] if blocs else None
        suite_code = l.texte.strip().startswith(",→")
        if l.mono or suite_code:
            brut = l.texte.rstrip()
            if suite_code and dernier and dernier.genre == "code":
                # « ␣ » + « ,→ » : retour à la ligne ajouté par nbconvert.
                dernier.texte = dernier.texte.rstrip("␣") + brut.strip()[2:]
                dernier.page_fin = l.page
            else:
                largeur = 0.525 * l.taille  # chasse d'un caractère
                invite = RE_INVITE.match(brut)
                if dernier and dernier.genre == "code" and not invite:
                    indent = max(0, round((l.x0 - dernier.base_x) / largeur))
                    if dernier.coupe < 0 and prec is not None:
                        # Ligne vide : 2,49 x la taille ; sortie : au moins 2,60.
                        if prec.page != l.page:
                            dernier.sur = False
                        elif l.y - prec.y > 2.55 * l.taille:
                            dernier.coupe = len(dernier.texte)
                    dernier.texte += "\n" + " " * indent + brut
                    dernier.page_fin = l.page
                else:
                    # Après « [n]: » (+ une espace) commence la colonne de code.
                    base = l.x0 + (invite.end() + 1) * largeur if invite else l.x0
                    blocs.append(Bloc("code", brut, l.page, l.page, base))
            prec = l
            continue

        texte = re.sub(r"\s+", " ", reparer_texte(l.texte)).strip()
        puce = RE_PUCE.match(texte) is not None
        nouveau = dernier is None or dernier.genre == "code" or puce or l.gras
        if not nouveau and prec is not None:
            if prec.page == l.page:
                nouveau = l.y - prec.y > 1.5 * l.taille
            else:
                nouveau = dernier.texte[-1:] in ".!?:"
        if nouveau:
            blocs.append(Bloc("texte", texte, l.page, l.page))
        else:
            dernier.texte = joindre(dernier.texte, texte)
            dernier.page_fin = l.page
        prec = l
    return chapitre, [s for s in sections if s.blocs]


def cellules(blocs: list[Bloc]) -> list[dict]:
    """Cellules [n] du notebook, code et sortie séparés ; les douteuses sont omises."""
    resultat: list[dict] = []
    dernier_n = None
    for b in blocs:
        m = RE_INVITE.match(b.texte)
        if b.genre != "code" or not m:
            continue
        if m.group(0) == dernier_n:  # « [n]: » répété = sortie de la cellule n
            if resultat and resultat[-1]["n"] == dernier_n and not resultat[-1]["sortie"]:
                resultat[-1]["sortie"] = b.texte[m.end():].strip()
            continue
        dernier_n = m.group(0)
        if b.sur:
            fin = b.coupe if b.coupe >= 0 else len(b.texte)
            resultat.append({"n": dernier_n, "code": b.texte[m.end():fin].strip(),
                             "sortie": b.texte[fin:].strip("\n"), "page": b.page})
    return resultat


def decouper(fichier: str, chapitre: str, sections: list[Section]) -> list[Passage]:
    """Regroupe les paragraphes d'une section en passages d'environ 150 mots.

    Le code reste attaché à l'explication qui le précède.
    """
    passages: list[Passage] = []
    for s in sections:
        groupes: list[list[Bloc]] = []
        mots = 0
        for b in s.blocs:
            n = len(b.texte.split()) if b.genre == "texte" else 0
            # On ne coupe qu'avant un texte, une fois la taille minimale atteinte.
            if groupes and b.genre == "texte" and mots >= MIN_MOTS and mots + n > MAX_MOTS:
                groupes.append([])
                mots = 0
            if not groupes:
                groupes.append([])
            groupes[-1].append(b)
            mots += n
        if len(groupes) > 1 and mots < MIN_MOTS:
            groupes[-2].extend(groupes.pop())
        nom = f"{s.numero} {s.titre}".strip()
        for g in groupes:
            passages.append(Passage(
                id=f"{Path(fichier).stem}#{len(passages) + 1}",
                fichier=fichier, chapitre=chapitre, section=nom,
                page=g[0].page, page_fin=max(b.page_fin for b in g),
                texte="\n".join(b.texte for b in g if b.genre == "texte"),
                code="\n\n".join(b.texte for b in g if b.genre == "code"),
                cellules=cellules(g),
            ))
    return passages


def extraire_pdf(chemin: str | Path, contenu: bytes | None = None) -> list[Passage]:
    """Avec contenu, le PDF est lu en mémoire et chemin ne sert que de nom."""
    chemin = Path(chemin)
    # Toujours en mémoire : Windows verrouille un PDF corrompu ouvert par son chemin.
    contenu = chemin.read_bytes() if contenu is None else contenu
    with pymupdf.open(stream=contenu, filetype="pdf") as doc:
        lignes = lire_lignes(doc)
    if not lignes:
        raise ValueError(f"{chemin.name} : aucun texte (PDF scanné ?)")
    chapitre, sections = structurer(lignes)
    return decouper(chemin.name, chapitre, sections)
