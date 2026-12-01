"""Base SQL du service IA (SQLite, bibliothèque standard, sans serveur)."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

# Les liens vers une notion sont vérifiés en fin de transaction (DEFERRED) : le
# graphe et les questions sont réécrits ensemble.
SCHEMA = """
CREATE TABLE IF NOT EXISTS cours (
  id TEXT PRIMARY KEY, publie INTEGER NOT NULL DEFAULT 0, modifie INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS passage (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, id TEXT NOT NULL, ordre INTEGER NOT NULL,
  fichier TEXT NOT NULL, chapitre TEXT NOT NULL, section TEXT NOT NULL, page INTEGER NOT NULL,
  page_fin INTEGER NOT NULL, texte TEXT NOT NULL, code TEXT NOT NULL, cellules TEXT NOT NULL,
  PRIMARY KEY (cours, id));
CREATE TABLE IF NOT EXISTS notion (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, id TEXT NOT NULL, ordre INTEGER NOT NULL,
  label TEXT NOT NULL, termes TEXT NOT NULL, chapitre TEXT NOT NULL, fichier TEXT NOT NULL,
  section TEXT NOT NULL, page INTEGER NOT NULL, source TEXT NOT NULL, importance REAL NOT NULL,
  PRIMARY KEY (cours, id));
CREATE TABLE IF NOT EXISTS prerequis (
  cours TEXT NOT NULL, avant TEXT NOT NULL, apres TEXT NOT NULL, ordre INTEGER NOT NULL,
  PRIMARY KEY (cours, avant, apres), CHECK (avant <> apres),
  FOREIGN KEY (cours, avant) REFERENCES notion(cours, id) DEFERRABLE INITIALLY DEFERRED,
  FOREIGN KEY (cours, apres) REFERENCES notion(cours, id) DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE IF NOT EXISTS question (
  cours TEXT NOT NULL, id TEXT NOT NULL, ordre INTEGER NOT NULL, type TEXT NOT NULL, notion TEXT NOT NULL,
  difficulte INTEGER NOT NULL, enonce TEXT NOT NULL, code TEXT NOT NULL, fichier TEXT NOT NULL,
  page INTEGER NOT NULL, etat TEXT NOT NULL CHECK (etat IN ('brouillon','validée','modifiée','rejetée')),
  PRIMARY KEY (cours, id),
  FOREIGN KEY (cours, notion) REFERENCES notion(cours, id) DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE IF NOT EXISTS choix_question (
  cours TEXT NOT NULL, question TEXT NOT NULL, ordre INTEGER NOT NULL, texte TEXT NOT NULL,
  correct INTEGER NOT NULL, erreur TEXT NOT NULL, explication TEXT NOT NULL,
  PRIMARY KEY (cours, question, ordre),
  FOREIGN KEY (cours, question) REFERENCES question(cours, id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS point_cle (
  cours TEXT NOT NULL, notion TEXT NOT NULL, ordre INTEGER NOT NULL, texte TEXT NOT NULL, page INTEGER NOT NULL,
  PRIMARY KEY (cours, notion, ordre),
  FOREIGN KEY (cours, notion) REFERENCES notion(cours, id) DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE IF NOT EXISTS maitrise (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, notion TEXT NOT NULL,
  p REAL NOT NULL CHECK (p BETWEEN 0 AND 1), ordre INTEGER NOT NULL, PRIMARY KEY (cours, etudiant, notion));
CREATE TABLE IF NOT EXISTS reponse (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, ordre INTEGER NOT NULL,
  question TEXT NOT NULL, notion TEXT NOT NULL, choix INTEGER NOT NULL, correct INTEGER NOT NULL,
  erreur TEXT NOT NULL, avant REAL NOT NULL, apres REAL NOT NULL, compte INTEGER NOT NULL,
  date TEXT NOT NULL, duree REAL, PRIMARY KEY (cours, etudiant, ordre));
CREATE TABLE IF NOT EXISTS session_revision (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, debut TEXT NOT NULL,
  minutes INTEGER NOT NULL, notion TEXT NOT NULL, type TEXT NOT NULL, epinglee INTEGER NOT NULL,
  PRIMARY KEY (cours, etudiant, debut));
CREATE TABLE IF NOT EXISTS preference (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, contenu TEXT NOT NULL,
  PRIMARY KEY (cours, etudiant));
CREATE TABLE IF NOT EXISTS exercice_code (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, contenu TEXT NOT NULL,
  PRIMARY KEY (cours, etudiant));
CREATE TABLE IF NOT EXISTS session_tuteur (
  cours TEXT NOT NULL REFERENCES cours(id) ON DELETE CASCADE, etudiant TEXT NOT NULL, contenu TEXT NOT NULL,
  PRIMARY KEY (cours, etudiant));
"""


class Base:
    def __init__(self, fichier: Path):
        self.fichier = Path(fichier)
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        self.local = threading.local()
        c = sqlite3.connect(self.fichier)
        try:
            c.executescript(SCHEMA)
        finally:
            c.close()

    @contextmanager
    def transaction(self):
        """Tout ou rien. Les appels imbriqués rejoignent la transaction en cours."""
        ouverte = getattr(self.local, "connexion", None)
        if ouverte is not None:
            yield ouverte
            return
        c = sqlite3.connect(self.fichier, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        self.local.connexion = c
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            self.local.connexion = None
            c.close()

    @staticmethod
    def inserer(c: sqlite3.Connection, table: str, lignes: list[dict]) -> None:
        """Noms de table et de colonnes : uniquement des constantes du code."""
        if lignes:
            cols = list(lignes[0])
            c.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                          [tuple(x[k] for k in cols) for x in lignes])
