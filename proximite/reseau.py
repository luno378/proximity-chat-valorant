"""Envoyer les positions du PC observateur aux joueurs, par le réseau.

Très simple : l'observateur ouvre un serveur TCP ; chaque joueur s'y connecte, annonce son
nom ({"nom": "Alice"}), puis reçoit plusieurs fois par seconde une ligne JSON :
    {"t": 1733312345.2, "positions": {"Alice": [0.41, 0.63], "Bob": [0.2, 0.5]}, "loin": ["Chloe"]}
  - positions : normalisées sur la minimap (un joueur absent de la liste n'est pas visible)
  - loin : joueurs à mettre tout de suite "loin de tout" (mort, mode silence...)

Uniquement la bibliothèque standard : rien à installer.
"""

import json
import math
import socket
import threading
import time
from dataclasses import dataclass, field

PORT_DEFAUT = 47800


def nom_normalise(nom: str) -> str:
    """ "  Alice " et "alice" désignent le même joueur."""
    return " ".join(str(nom).split()).casefold()


@dataclass
class Connexion:
    socket: socket.socket
    adresse: str
    nom: str | None = None            # annoncé par le joueur (None = ancien joueur.py / pas encore)
    mumble: bool | None = None        # Mumble lancé chez ce joueur ? (None = on ne sait pas)
    depuis: float = field(default_factory=time.monotonic)


class ServeurPositions:
    """Côté observateur : accepte les joueurs et leur diffuse les positions."""

    def __init__(self, port: int = PORT_DEFAUT, hote: str = "0.0.0.0"):
        try:
            self.socket = socket.create_server((hote, port), reuse_port=False)
        except OSError as erreur:
            raise SystemExit(f"Impossible d'ouvrir le port {port} ({erreur.strerror or erreur}). "
                             "L'observateur (ou le simulateur) tourne-t-il déjà ? "
                             "Sinon, choisis un autre port avec --port.") from erreur
        self.port = self.socket.getsockname()[1]
        self.connexions: list[Connexion] = []
        self.verrou = threading.Lock()
        self.actif = True
        threading.Thread(target=self._accepter, daemon=True).start()

    def _accepter(self):
        while self.actif:
            try:
                client, adresse = self.socket.accept()
            except OSError:
                return  # serveur fermé
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            client.settimeout(0.5)  # un joueur bloqué ne doit pas bloquer les autres longtemps
            connexion = Connexion(client, adresse[0])
            with self.verrou:
                self.connexions.append(connexion)
            print(f"Joueur connecté : {adresse[0]} ({len(self.connexions)} connecté(s))")
            threading.Thread(target=self._ecouter, args=(connexion,), daemon=True).start()

    def _ecouter(self, connexion: Connexion):
        """Lit ce que le joueur envoie (son nom). Une fin de connexion le retire."""
        tampon = b""
        while self.actif:
            try:
                morceau = connexion.socket.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not morceau:
                break
            tampon += morceau
            if len(tampon) > 65536:
                break  # on n'attend que de petits messages : client bizarre, on coupe
            while b"\n" in tampon:
                ligne, tampon = tampon.split(b"\n", 1)
                try:
                    message = json.loads(ligne)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                nom = str(message.get("nom") or "").strip()[:64]
                if nom and nom != connexion.nom:
                    connexion.nom = nom
                    print(f"  {connexion.adresse} s'annonce : {nom}")
                if isinstance(message.get("mumble"), bool):
                    connexion.mumble = message["mumble"]
        self._retirer(connexion)

    def _retirer(self, connexion: Connexion):
        with self.verrou:
            if connexion not in self.connexions:
                return
            self.connexions.remove(connexion)
            restants = len(self.connexions)
        try:
            connexion.socket.close()
        except OSError:
            pass
        print(f"Joueur déconnecté : {connexion.nom or connexion.adresse} ({restants} connecté(s))")

    def nombre_clients(self) -> int:
        with self.verrou:
            return len(self.connexions)

    def noms_connectes(self) -> list:
        """Noms annoncés par les joueurs connectés (None pour ceux qui n'ont rien annoncé)."""
        with self.verrou:
            return [c.nom for c in self.connexions]

    def etats_mumble(self) -> dict:
        """{nom annoncé: Mumble lancé ? (True / False / None si inconnu)}."""
        with self.verrou:
            return {c.nom: c.mumble for c in self.connexions if c.nom}

    def diffuser(self, positions: dict, loin=()) -> None:
        message = json.dumps({
            "t": time.time(),
            "positions": {nom: [round(x, 4), round(y, 4)] for nom, (x, y) in positions.items()},
            "loin": sorted(loin),
        }).encode("utf-8") + b"\n"
        with self.verrou:
            connexions = list(self.connexions)
        for connexion in connexions:
            try:
                connexion.socket.sendall(message)
            except OSError:
                self._retirer(connexion)

    def fermer(self) -> None:
        self.actif = False
        self.socket.close()
        with self.verrou:
            connexions, self.connexions = list(self.connexions), []
        for connexion in connexions:
            try:
                connexion.socket.close()
            except OSError:
                pass


class ClientPositions:
    """Côté joueur : se connecte à l'observateur (et se reconnecte tout seul si besoin)."""

    def __init__(self, hote: str, port: int = PORT_DEFAUT, attente_reconnexion: float = 2.0,
                 nom: str | None = None):
        self.adresse = (hote, port)
        self.attente = attente_reconnexion
        self.nom = nom
        self.mumble: bool | None = None     # dernier état de Mumble annoncé à l'observateur
        self.positions: dict = {}
        self.loin: set = set()
        self.recu_a = 0.0          # heure (time.monotonic) du dernier message
        self.connecte = False
        self.actif = True
        self.verrou = threading.Lock()
        self._socket = None
        threading.Thread(target=self._boucle, daemon=True).start()

    def _boucle(self):
        while self.actif:
            try:
                with socket.create_connection(self.adresse, timeout=5) as connexion:
                    self._socket = connexion
                    connexion.settimeout(5)
                    if self.nom:
                        connexion.sendall(self._presentation())
                    self.connecte = True
                    tampon = b""
                    while self.actif:
                        morceau = connexion.recv(65536)
                        if not morceau:
                            break  # l'observateur a fermé
                        tampon += morceau
                        while b"\n" in tampon:
                            ligne, tampon = tampon.split(b"\n", 1)
                            self._lire(ligne)
            except (OSError, ValueError):
                pass
            self.connecte = False
            if self.actif:
                time.sleep(self.attente)

    def _presentation(self) -> bytes:
        message = {"nom": self.nom}
        if self.mumble is not None:
            message["mumble"] = self.mumble
        return json.dumps(message).encode("utf-8") + b"\n"

    def signaler_mumble(self, lance: bool | None) -> None:
        """Dit à l'observateur si Mumble tourne chez ce joueur (affiché dans le panneau)."""
        if lance == self.mumble:
            return
        self.mumble = lance
        connexion = self._socket
        if self.connecte and self.nom and connexion is not None:
            try:
                connexion.sendall(self._presentation())
            except OSError:
                pass  # la boucle de réception verra la coupure et se reconnectera

    def _lire(self, ligne: bytes):
        try:
            message = json.loads(ligne)
            positions = {}
            for nom, p in message["positions"].items():
                x, y = float(p[0]), float(p[1])
                if math.isfinite(x) and math.isfinite(y):  # NaN / infini : ignoré
                    positions[str(nom)] = (min(1.0, max(0.0, x)), min(1.0, max(0.0, y)))
            loin = {str(nom) for nom in message.get("loin", [])}
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            return  # message abîmé : on l'ignore
        with self.verrou:
            self.positions, self.loin = positions, loin
            self.recu_a = time.monotonic()

    def dernieres_positions(self) -> tuple[dict, float]:
        """(positions, âge en secondes du dernier message)."""
        with self.verrou:
            age = time.monotonic() - self.recu_a if self.recu_a else float("inf")
            return dict(self.positions), age

    def dernier_message(self) -> tuple[dict, set, float]:
        """(positions, joueurs "loin", âge en secondes du dernier message)."""
        with self.verrou:
            age = time.monotonic() - self.recu_a if self.recu_a else float("inf")
            return dict(self.positions), set(self.loin), age

    def fermer(self):
        self.actif = False
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
