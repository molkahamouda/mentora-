"""Comptes de DÉMONSTRATION pour la page « Suivi des étudiants ».

    python -m app.demo creer [cours]     # 6 étudiants « Démo … » inscrits au cours (défaut : python)
    python -m app.demo supprimer         # les retire tous (et leurs connexions)

Le modèle de risque juge les 28 derniers jours : un compte de moins de 3 jours est « trop tôt »,
de moins de 14 jours « provisoire ». Le jour de la soutenance, de vrais comptes récents n'auraient
donc que des niveaux trop tôt ou provisoires. Ces comptes ont un historique de connexions INVENTÉ, différent pour chacun,
pour montrer les niveaux. Ils sont nommés « Démo … » : à présenter comme tels.
"""
from __future__ import annotations

import os
import sys
from datetime import timedelta

from sqlalchemy import delete, select

from .db import Cours, Inscription, Presence, Utilisateur, maintenant, ouvrir_base
from .main import url_base
from .securite import hacher

DOMAINE = "demo.mentora.tn"
MDP = os.environ.get("MENTORA_MDP") or "demo-mentora-2026"

# nom, ancienneté du compte (jours), jours de connexion (il y a n jours)
PROFILS = [
    ("Démo Amira (assidue)", 45, range(0, 28)),
    ("Démo Emna (régulière)", 45, range(0, 28, 2)),
    ("Démo Dali (irrégulier)", 45, [1, 9, 16, 24]),
    ("Démo Bilel (décroche)", 45, range(18, 28)),
    ("Démo Chaima (absente)", 45, []),
    ("Démo Farès (nouveau)", 2, range(0, 2)),
]


def creer(cours_id: str) -> None:
    fabrique = ouvrir_base(url_base())
    with fabrique.begin() as db:
        if db.get(Cours, cours_id) is None:
            sys.exit(f"Cours inconnu : {cours_id}")
        if db.scalar(select(Utilisateur.id).where(Utilisateur.email.like(f"%@{DOMAINE}"))):
            sys.exit("Les comptes de démo existent déjà : python -m app.demo supprimer")
        auj = maintenant()
        for i, (nom, anciennete, jours) in enumerate(PROFILS, 1):
            u = Utilisateur(email=f"demo{i}@{DOMAINE}", nom=nom, mot_de_passe=hacher(MDP), role="etudiant",
                            cree_le=auj - timedelta(days=anciennete))
            db.add(u)
            db.flush()
            db.add(Inscription(utilisateur_id=u.id, cours_id=cours_id))
            for j in jours:
                db.add(Presence(utilisateur_id=u.id, jour=(auj - timedelta(days=j)).date()))
    print(f"{len(PROFILS)} comptes de démo inscrits à « {cours_id} » (demo1@{DOMAINE} … mot de passe : {MDP})")


def supprimer() -> None:
    with ouvrir_base(url_base()).begin() as db:
        ids = list(db.scalars(select(Utilisateur.id).where(Utilisateur.email.like(f"%@{DOMAINE}"))))
        for table in (Presence, Inscription):
            db.execute(delete(table).where(table.utilisateur_id.in_(ids)))
        db.execute(delete(Utilisateur).where(Utilisateur.id.in_(ids)))
    print(f"{len(ids)} compte(s) de démo supprimé(s)")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "creer":
        creer(sys.argv[2] if len(sys.argv) > 2 else "python")
    elif len(sys.argv) == 2 and sys.argv[1] == "supprimer":
        supprimer()
    else:
        sys.exit(__doc__)
