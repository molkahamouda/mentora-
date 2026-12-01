"""python -m app.cli creer-compte <admin|professeur|etudiant> <email> <nom>

Le mot de passe est demandé au clavier (ou lu dans MENTORA_MDP).
Le premier professeur créé devient responsable du cours « python ».
"""
from __future__ import annotations

import getpass
import os
import sys

from pydantic import ValidationError
from sqlalchemy import select

from .db import ROLES, Cours, Inscription, Utilisateur, ouvrir_base
from .main import NouveauCompte, url_base
from .securite import hacher


def main() -> None:
    if len(sys.argv) < 5 or sys.argv[1] != "creer-compte" or sys.argv[2] not in ROLES:
        sys.exit(__doc__)
    role, email, nom = sys.argv[2], sys.argv[3], " ".join(sys.argv[4:])
    mdp = os.environ.get("MENTORA_MDP") or getpass.getpass("Mot de passe (10 caractères minimum) : ")
    try:
        c = NouveauCompte(email=email, nom=nom, mot_de_passe=mdp)
    except ValidationError as e:
        sys.exit("Invalide : " + ", ".join(str(x["loc"][0]) for x in e.errors()))
    with ouvrir_base(url_base()).begin() as db:
        if db.scalar(select(Utilisateur).where(Utilisateur.email == c.email)):
            sys.exit("Un compte existe déjà avec cet e-mail.")
        u = Utilisateur(email=c.email, nom=c.nom, mot_de_passe=hacher(c.mot_de_passe), role=role)
        db.add(u)
        db.flush()
        cours = db.get(Cours, "python")
        if role == "professeur" and cours.professeur_id is None:
            cours.professeur_id = u.id
        if role == "etudiant":
            db.add(Inscription(utilisateur_id=u.id, cours_id="python"))
    print(f"Compte {role} créé : {c.email}")


if __name__ == "__main__":
    main()
