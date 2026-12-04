"""Ce que l'organisateur contrôle pendant la partie : modes de jeu et état des joueurs.

Modes (pour toute la partie) :
  - "proximite" : chacun entend selon la distance (le mode normal)
  - "tous"      : tout le monde s'entend à plein volume (discussion de village, vote...)
  - "silence"   : personne ne s'entend en proximité (nuit, pause...)
État de chaque joueur :
  - "vivant" : suit le mode
  - "mort"   : mis à l'écart, n'entend personne et personne ne l'entend en proximité

Les commandes arrivent du panneau web (autre fil d'exécution) : elles sont mises en file et
appliquées par la boucle principale, entre deux captures. Rien n'est modifié en même temps
par deux fils.
"""

import math
import queue
import threading

from proximite.reseau import nom_normalise

MODES = ("proximite", "tous", "silence")
ETATS = ("vivant", "mort")
POINT_COMMUN = (0.5, 0.5)    # mode "tous" : tout le monde au même endroit = plein volume
RAYON_CLIC = 0.05            # un clic attribue l'icône la plus proche, à moins de 5 % de carte


class Controle:
    def __init__(self, joueurs=()):
        self.verrou = threading.Lock()
        self.joueurs: list[str] = []
        self.mode = "proximite"
        self.etats: dict[str, str] = {}
        self.commandes: queue.Queue = queue.Queue()
        for nom in joueurs:
            self._ajouter(nom)

    # --- appelé depuis n'importe quel fil (panneau web) ---------------------------------

    def envoyer(self, commande: dict) -> str | None:
        """Vérifie une commande et la met en file. Renvoie un message d'erreur, ou None."""
        action = commande.get("action")
        if action == "mode":
            if commande.get("valeur") not in MODES:
                return f"mode inconnu (possibles : {', '.join(MODES)})"
        elif action == "etat":
            if commande.get("valeur") not in ETATS or not self._connu(commande.get("nom")):
                return "joueur ou état inconnu"
        elif action == "attribuer":
            try:
                nx, ny = float(commande["nx"]), float(commande["ny"])
            except (KeyError, TypeError, ValueError):
                return "position manquante"
            if not (math.isfinite(nx) and math.isfinite(ny)) or not self._connu(commande.get("nom")):
                return "joueur ou position invalide"
        elif action == "retirer":
            if not self._connu(commande.get("nom")):
                return "joueur inconnu"
        elif action == "ajouter":
            nom = " ".join(str(commande.get("nom", "")).split())
            if not nom or len(nom) > 32:
                return "nom vide ou trop long (32 caractères max)"
        else:
            return "action inconnue"
        self.commandes.put(dict(commande))
        return None

    def instantane(self) -> dict:
        with self.verrou:
            return {"mode": self.mode, "joueurs": list(self.joueurs), "etats": dict(self.etats)}

    # --- appelé par la boucle principale ------------------------------------------------

    def traiter(self, suivi, detections, placer_libre=None) -> list[str]:
        """Applique les commandes en attente. Renvoie des messages pour la console.

        placer_libre(nom, nx, ny) : si fourni (simulateur), "attribuer" place le joueur à
        l'endroit cliqué au lieu de chercher une icône ; "ajouter" l'ajoute aussi au simulateur.
        """
        messages = []
        while True:
            try:
                commande = self.commandes.get_nowait()
            except queue.Empty:
                return messages
            action = commande["action"]
            with self.verrou:
                if action == "mode":
                    self.mode = commande["valeur"]
                    messages.append(f"Mode : {self.mode}")
                elif action == "etat":
                    nom = self._vrai_nom(commande["nom"])
                    self.etats[nom] = commande["valeur"]
                    messages.append(f"{nom} : {commande['valeur']}")
                elif action == "ajouter":
                    nom = self._ajouter(commande["nom"])
                    if placer_libre:
                        placer_libre(nom, 0.5, 0.5)
                    messages.append(f"Joueur ajouté : {nom}")
                elif action == "retirer":
                    nom = self._vrai_nom(commande["nom"])
                    if suivi is not None:
                        suivi.retirer(nom)
                    messages.append(f"{nom} n'est plus placé")
                elif action == "attribuer" and placer_libre:
                    nom = self._vrai_nom(commande["nom"])
                    placer_libre(nom, min(1.0, max(0.0, float(commande["nx"]))),
                                 min(1.0, max(0.0, float(commande["ny"]))))
                    messages.append(f"{nom} déplacé")
                elif action == "attribuer":
                    nom = self._vrai_nom(commande["nom"])
                    cible = _plus_proche(detections, float(commande["nx"]), float(commande["ny"]))
                    if cible is None:
                        messages.append(f"Pas d'icône à cet endroit pour {nom}")
                    else:
                        suivi.attribuer(nom, cible)
                        messages.append(f"{nom} placé")

    def appliquer(self, positions: dict) -> tuple[dict, set]:
        """Positions vues -> (positions à envoyer, joueurs à mettre "loin")."""
        with self.verrou:
            morts = {nom for nom, etat in self.etats.items() if etat == "mort"}
            mode, joueurs = self.mode, list(self.joueurs)
        morts_norm = {nom_normalise(n) for n in morts}
        vivants = {nom: p for nom, p in positions.items() if nom_normalise(nom) not in morts_norm}
        tout_le_monde = set(joueurs) | set(positions)
        if mode == "silence":
            return {}, tout_le_monde
        if mode == "tous":
            vivants_tous = {nom for nom in tout_le_monde if nom_normalise(nom) not in morts_norm}
            return {nom: POINT_COMMUN for nom in vivants_tous}, morts
        return vivants, morts

    # --- interne -------------------------------------------------------------------------

    def _connu(self, nom) -> bool:
        with self.verrou:
            return self._vrai_nom(nom) is not None

    def _vrai_nom(self, nom):
        cle = nom_normalise(nom or "")
        return next((j for j in self.joueurs if nom_normalise(j) == cle), None)

    def _ajouter(self, nom: str) -> str:
        nom = " ".join(str(nom).split())
        existant = self._vrai_nom(nom)
        if existant:
            return existant
        self.joueurs.append(nom)
        self.etats.setdefault(nom, "vivant")
        return nom


def _plus_proche(detections, nx, ny):
    meilleure, distance_min = None, RAYON_CLIC
    for d in detections:
        distance = math.hypot(d.nx - nx, d.ny - ny)
        if distance <= distance_min:
            meilleure, distance_min = d, distance
    return meilleure
