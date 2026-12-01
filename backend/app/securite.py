"""Mots de passe (scrypt), jetons de session, limitation des tentatives."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

N, R, P = 2 ** 14, 8, 1


def hacher(mot_de_passe: str) -> str:
    sel = secrets.token_bytes(16)
    cle = hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=N, r=R, p=P)
    return f"scrypt${sel.hex()}${cle.hex()}"


def verifier(mot_de_passe: str, stocke: str) -> bool:
    _, sel, cle = stocke.split("$")
    calcul = hashlib.scrypt(mot_de_passe.encode(), salt=bytes.fromhex(sel), n=N, r=R, p=P)
    return hmac.compare_digest(calcul.hex(), cle)


# Vérifié quand le compte n'existe pas : même durée de réponse.
LEURRE = hacher(secrets.token_hex(16))


def nouveau_jeton() -> str:
    return secrets.token_urlsafe(32)


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


class Limiteur:
    """Bloque une clé après `maximum` échecs en `fenetre` secondes."""

    def __init__(self, maximum: int = 5, fenetre: int = 900):
        self.maximum, self.fenetre = maximum, fenetre
        self.echecs: dict[str, list[float]] = {}
        self.verrou = threading.Lock()

    def _recents(self, cle: str) -> list[float]:
        limite = time.monotonic() - self.fenetre
        recents = [t for t in self.echecs.get(cle, []) if t > limite]
        if recents:
            self.echecs[cle] = recents
        else:
            self.echecs.pop(cle, None)
        return recents

    def bloque(self, cle: str) -> bool:
        with self.verrou:
            return len(self._recents(cle)) >= self.maximum

    def echec(self, cle: str) -> None:
        with self.verrou:
            self._recents(cle)
            self.echecs.setdefault(cle, []).append(time.monotonic())

    def succes(self, cle: str) -> None:
        with self.verrou:
            self.echecs.pop(cle, None)
