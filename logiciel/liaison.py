"""Lien entre le logiciel et le salon : envoie la position du joueur au serveur (WebSocket).

Le logiciel n'envoie que : x, y (mètres sur la carte), un état (ok / douteux / fige / loin /
cherche) et le nom de la carte. Le serveur s'en sert pour calculer les volumes.
"""

import json
import logging
import threading
import time
from urllib.parse import quote, urlparse

from websockets.exceptions import ConnectionClosed, InvalidStatus, InvalidURI
from websockets.sync.client import connect

VERSION = "1.0.17"
ENVOIS_PAR_SECONDE = 4
DELAI_PROTECTION = 10.0      # s pendant lesquelles une nouvelle liaison ne peut pas être volée
journal = logging.getLogger("liaison")


def nettoyer_code(code: str) -> str:
    return "".join(c for c in str(code).upper() if c.isalnum())


def adresse_websocket(serveur: str, liaison: str) -> str:
    u = urlparse(serveur)
    schema = "wss" if u.scheme == "https" else "ws"
    return f"{schema}://{u.netloc}/api/salons/{liaison[:6]}/app?liaison={quote(liaison)}&version={VERSION}"


class Liaison:
    def __init__(self, serveur: str = "", liaison: str = ""):
        self._verrou = threading.Lock()
        self.serveur, self.liaison = serveur, nettoyer_code(liaison)
        self.etat = "aucun"          # aucun / connexion / relie / refuse / coupe
        self.message = ""
        self.pseudo, self.salon, self.joueurs, self.navigateur, self.mode = "", "", 0, False, ""
        self._position = None
        self._generation = 0
        self.change_a = float("-inf")
        self._arret = threading.Event()
        self._fil = threading.Thread(target=self._boucle, daemon=True, name="liaison")
        self._fil.start()

    # --- appelé par le reste du logiciel ------------------------------------------------------
    def changer(self, serveur: str, liaison: str):
        with self._verrou:
            self.serveur, self.liaison = serveur, nettoyer_code(liaison)
            self._generation += 1
            self.etat, self.message = ("connexion", "Connexion au salon…") if self.liaison else ("aucun", "")
            self.pseudo = self.salon = ""
            self.joueurs, self.navigateur, self.mode = 0, False, ""
            self.change_a = time.monotonic()

    def occupe_ailleurs(self, liaison: str) -> bool:
        """Une liaison automatique (venue d'un autre onglet du site) ne doit pas voler le logiciel
        au joueur dont la page du salon est ouverte, ni à une liaison qui vient d'être faite
        (le temps de se connecter et de savoir si sa page est ouverte)."""
        if not self.liaison or nettoyer_code(liaison) == self.liaison:
            return False
        if time.monotonic() - self.change_a < DELAI_PROTECTION:
            return True
        return self.etat in ("relie", "connexion") and self.navigateur

    def deja(self, serveur: str, liaison: str) -> bool:
        """Déjà relié (ou en train de se relier) avec ce code : rien à refaire."""
        return (nettoyer_code(liaison) == self.liaison and serveur == self.serveur
                and self.etat in ("relie", "connexion"))

    def delier(self):
        self.changer("", "")

    def position(self, resultat):
        self._position = {"type": "position", "x": resultat.x, "y": resultat.y,
                          "etat": resultat.etat, "map": resultat.carte}

    def arreter(self):
        self._arret.set()

    def resume(self) -> dict:
        return {"etat": self.etat, "message": self.message, "pseudo": self.pseudo, "salon": self.salon,
                "joueurs": self.joueurs, "navigateur": self.navigateur, "mode": self.mode,
                "serveur": self.serveur, "liaison": self.liaison}

    # --- le fil qui parle au serveur ------------------------------------------------------------
    def _boucle(self):
        attente = 1.0
        while not self._arret.is_set():
            with self._verrou:
                serveur, liaison, generation = self.serveur, self.liaison, self._generation
            if not liaison or len(liaison) != 10 or not serveur:
                if liaison and len(liaison) != 10:
                    self.etat, self.message = "refuse", "Le code de liaison fait 10 caractères (exemple : K7P2QX-8F3A)."
                self._arret.wait(0.5)
                continue
            try:
                self._session(serveur, liaison, generation)
                attente = 1.0
            except Exception as e:   # toute erreur : on se reconnecte, le fil ne doit jamais s'arrêter
                if isinstance(e, (OSError, InvalidStatus, InvalidURI, ConnectionClosed, TimeoutError)):
                    journal.info("liaison %s… coupée : %s", liaison[:6], e)
                else:
                    journal.warning("liaison %s… erreur inattendue : %r", liaison[:6], e)
                if generation == self._generation and self.etat != "refuse":
                    self.etat, self.message = "coupe", "Serveur injoignable, nouvelle tentative… (Internet ?)"
            if self.etat == "refuse":
                # Code refusé : on attend qu'on nous en donne un autre
                while generation == self._generation and not self._arret.is_set():
                    self._arret.wait(0.5)
                continue
            self._arret.wait(attente)
            attente = min(10.0, attente * 2)

    def _session(self, serveur, liaison, generation):
        self.etat, self.message = "connexion", "Connexion au salon…"
        with connect(adresse_websocket(serveur, liaison), open_timeout=8, close_timeout=2,
                     max_size=2 ** 16, user_agent_header=f"ProximityChat/{VERSION}") as ws:
            dernier_envoi = 0.0
            while not self._arret.is_set() and generation == self._generation:
                try:
                    brut = ws.recv(timeout=0.05)
                    self._recevoir(json.loads(brut) if brut and brut != "pong" else {})
                except TimeoutError:
                    pass
                if self.etat == "refuse":
                    return
                maintenant = time.monotonic()
                if self._position is not None and maintenant - dernier_envoi >= 1 / ENVOIS_PAR_SECONDE:
                    ws.send(json.dumps(self._position))
                    dernier_envoi = maintenant
            ws.close()

    def _recevoir(self, m):
        t = m.get("type")
        if t == "lie":
            self.etat, self.message = "relie", ""
            self.pseudo, self.salon = m.get("pseudo", ""), m.get("code", "")
            journal.info("relié au salon %s (joueur %s)", self.salon, self.pseudo)
        elif t == "etat":
            self.joueurs, self.navigateur, self.mode = m.get("joueurs", 0), m.get("navigateur", False), m.get("mode", "")
        elif t == "erreur":
            self.etat, self.message = "refuse", m.get("message", "Refusé par le serveur.")
            journal.info("refusé par le serveur : %s", self.message)
        elif t == "remplace":
            self.etat, self.message = "refuse", "Ce code est utilisé par un autre logiciel (autre PC ?)."
            journal.info("remplacé par un autre logiciel")
