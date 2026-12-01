"""Modèle de données du backend (base SQL, SQLite par défaut)."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint, create_engine, event, false, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

ROLES = ("etudiant", "professeur", "admin")


def maintenant() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)  # UTC sans fuseau


class Base(DeclarativeBase):
    pass


class Utilisateur(Base):
    __tablename__ = "utilisateur"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nom: Mapped[str] = mapped_column(String(120))
    mot_de_passe: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    actif: Mapped[bool] = mapped_column(default=True)
    # Seul identifiant transmis au service IA : ni nom, ni e-mail.
    pseudonyme: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: uuid.uuid4().hex)
    cree_le: Mapped[datetime] = mapped_column(default=maintenant)


class SessionWeb(Base):
    __tablename__ = "session_web"
    empreinte: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 du jeton
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"), index=True)
    expire_le: Mapped[datetime]


class Cours(Base):
    __tablename__ = "cours"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nom: Mapped[str] = mapped_column(String(120))
    professeur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateur.id"))
    inscription_ouverte: Mapped[bool] = mapped_column(default=True)
    etablissement: Mapped[str] = mapped_column(String(120), default="", server_default="")
    examen: Mapped[datetime | None]
    archive: Mapped[bool] = mapped_column(default=False, server_default=false())
    # « python » : exercices de code (dataset MBPP) proposés ; « autre » : tout le reste seulement.
    langage: Mapped[str] = mapped_column(String(20), default="python", server_default="python")


class Inscription(Base):
    __tablename__ = "inscription"
    __table_args__ = (UniqueConstraint("utilisateur_id", "cours_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"))
    cours_id: Mapped[str] = mapped_column(ForeignKey("cours.id"))


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(default=maintenant)
    acteur_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(200))


class Signalement(Base):
    __tablename__ = "signalement"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(default=maintenant)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"))
    cours_id: Mapped[str] = mapped_column(ForeignKey("cours.id"))
    question: Mapped[str] = mapped_column(String(120))
    enonce: Mapped[str] = mapped_column(String(1500))
    motif: Mapped[str] = mapped_column(String(500))
    etat: Mapped[str] = mapped_column(String(20), default="ouvert")


class Live(Base):
    __tablename__ = "live"
    id: Mapped[int] = mapped_column(primary_key=True)
    cours_id: Mapped[str] = mapped_column(ForeignKey("cours.id"), index=True)
    titre: Mapped[str] = mapped_column(String(120))
    debut: Mapped[datetime] = mapped_column(default=maintenant)
    fin: Mapped[datetime | None]
    points: Mapped[list] = mapped_column(JSON, default=list)
    minis: Mapped[list] = mapped_column(JSON, default=list)
    resume: Mapped[list] = mapped_column(JSON, default=list)
    participants: Mapped[int] = mapped_column(default=0)


class Notification(Base):
    __tablename__ = "notification"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(default=maintenant)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"), index=True)
    texte: Mapped[str] = mapped_column(String(300))
    lien: Mapped[str] = mapped_column(String(80))
    lue: Mapped[bool] = mapped_column(default=False)


class Presence(Base):
    """Un compte a utilisé la plateforme ce jour-là."""
    __tablename__ = "presence"
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"), primary_key=True)
    jour: Mapped[date] = mapped_column(primary_key=True)


class Appel(Base):
    """Appel au service IA : moteur et durée, sans utilisateur."""
    __tablename__ = "appel"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(default=maintenant, index=True)
    cours_id: Mapped[str] = mapped_column(String(64))
    moteur: Mapped[str] = mapped_column(String(30))
    duree_ms: Mapped[int]
    statut: Mapped[int]


def completer(moteur) -> None:
    """Ajoute à une base plus ancienne les colonnes manquantes (jamais de suppression)."""
    for table in Base.metadata.sorted_tables:
        presentes = {c["name"] for c in inspect(moteur).get_columns(table.name)}
        for col in table.columns:
            if col.name not in presentes:
                type_ = col.type.compile(moteur.dialect)
                defaut = ""
                if col.server_default is not None:
                    valeur = col.server_default.arg
                    defaut = " DEFAULT " + (f"'{valeur}'" if isinstance(valeur, str) else
                                            str(valeur.compile(dialect=moteur.dialect)))
                with moteur.begin() as c:
                    c.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {type_}{defaut}"))


def ouvrir_base(url: str) -> sessionmaker:
    options: dict = {}
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            options["poolclass"] = StaticPool
    moteur = create_engine(url, pool_pre_ping=True, **options)
    if url.startswith("sqlite"):
        @event.listens_for(moteur, "connect")
        def cles_etrangeres(connexion, _):
            connexion.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(moteur)
    completer(moteur)
    fabrique = sessionmaker(moteur, expire_on_commit=False)
    with fabrique.begin() as db:
        if db.get(Cours, "python") is None:
            db.add(Cours(id="python", nom="Programmation Python"))
    return fabrique
