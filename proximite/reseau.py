"""Envoyer les positions du PC observateur aux joueurs, par le réseau.

Très simple : l'observateur ouvre un serveur TCP ; chaque joueur s'y connecte et reçoit,
plusieurs fois par seconde, une ligne JSON :
    {"t": 1733312345.2, "positions": {"Alice": [0.41, 0.63], "Bob": [0.2, 0.5]}}
(positions normalisées sur la minimap ; un joueur absent de la liste n'est pas visible).

Uniquement la bibliothèque standard : rien à installer.
"""

import json
import socket
import threading
import time

PORT_DEFAUT = 47800


class ServeurPositions:
    """Côté observateur : accepte les joueurs et leur diffuse les positions."""

    def __init__(self, port: int = PORT_DEFAUT, hote: str = "0.0.0.0"):
        self.socket = socket.create_server((hote, port), reuse_port=False)
        self.port = self.socket.getsockname()[1]
        self.clients: list[socket.socket] = []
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
            client.settimeout(2.0)  # un joueur bloqué ne doit pas bloquer les autres
            with self.verrou:
                self.clients.append(client)
            print(f"Joueur connecté : {adresse[0]} ({len(self.clients)} connecté(s))")

    def nombre_clients(self) -> int:
        with self.verrou:
            return len(self.clients)

    def diffuser(self, positions: dict) -> None:
        message = json.dumps({
            "t": time.time(),
            "positions": {nom: [round(x, 4), round(y, 4)] for nom, (x, y) in positions.items()},
        }).encode("utf-8") + b"\n"
        with self.verrou:
            for client in list(self.clients):
                try:
                    client.sendall(message)
                except OSError:
                    self.clients.remove(client)
                    client.close()
                    print(f"Joueur déconnecté ({len(self.clients)} connecté(s))")

    def fermer(self) -> None:
        self.actif = False
        self.socket.close()
        with self.verrou:
            for client in self.clients:
                client.close()
            self.clients.clear()


class ClientPositions:
    """Côté joueur : se connecte à l'observateur (et se reconnecte tout seul si besoin)."""

    def __init__(self, hote: str, port: int = PORT_DEFAUT, attente_reconnexion: float = 2.0):
        self.adresse = (hote, port)
        self.attente = attente_reconnexion
        self.positions: dict = {}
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

    def _lire(self, ligne: bytes):
        try:
            message = json.loads(ligne)
            positions = {str(nom): (float(p[0]), float(p[1]))
                         for nom, p in message["positions"].items()}
        except (ValueError, KeyError, TypeError, IndexError):
            return  # message abîmé : on l'ignore
        with self.verrou:
            self.positions = positions
            self.recu_a = time.monotonic()

    def dernieres_positions(self) -> tuple[dict, float]:
        """(positions, âge en secondes du dernier message)."""
        with self.verrou:
            age = time.monotonic() - self.recu_a if self.recu_a else float("inf")
            return dict(self.positions), age

    def fermer(self):
        self.actif = False
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
