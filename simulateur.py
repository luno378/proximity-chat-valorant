"""Tester Mumble SANS Valorant : des joueurs qu'on déplace à la souris.

Remplace observateur.py le temps d'un essai : les joueurs lancent joueur.py comme d'habitude,
et on vérifie que les voix montent et baissent quand on rapproche ou éloigne leurs points.

Exemple :
    python simulateur.py --joueurs Alice,Bob,Chloe
    python simulateur.py --joueurs Alice,Bob --map ascent      (fond : la minimap calibrée)
    python simulateur.py --joueurs Alice,Bob --balade          (les joueurs bougent tout seuls)

Dans la fenêtre :
  - clic gauche + glisser un point : déplacer ce joueur
  - clic droit sur un point : le cacher / le remontrer (= joueur "non détecté")
  - B : balade automatique on/off       Q / Échap : quitter
Les cercles autour du joueur sélectionné montrent la portée (plein volume / silence)
pour la taille de carte choisie.

Panneau de contrôle (modes, mort/vivant, ajouter un joueur) : http://127.0.0.1:8080
Un clic sur la carte du panneau y déplace le joueur choisi.
"""

import argparse
import collections
import math
import random
import time

import cv2
import numpy as np

from observateur import adresse_locale
from proximite.controle import Controle
from proximite.mumble_link import TAILLE_CARTE_M
from proximite.panneau import PORT_PANNEAU, Panneau, resumer_partie
from proximite.reseau import PORT_DEFAUT, ServeurPositions
from proximite.salon_vocal import PORT_VOIX, SalonVocal, ouvrir_salon

TAILLE = 600
FENETRE = "Simulateur (Q pour quitter)"
COULEURS = [(80, 80, 255), (255, 220, 60), (80, 220, 80), (255, 120, 220), (60, 200, 255),
            (200, 160, 255), (255, 255, 255), (150, 255, 200), (120, 160, 255)]


class Simulateur:
    def __init__(self, joueurs, fond, distances_m, taille_carte, balade=False):
        self.joueurs = joueurs
        self.fond = fond
        self.distances_m, self.taille_carte = distances_m, taille_carte
        rng = random.Random(1)
        # Placés en cercle au départ
        self.positions = {
            nom: (0.5 + 0.25 * math.cos(2 * math.pi * i / len(joueurs)),
                  0.5 + 0.25 * math.sin(2 * math.pi * i / len(joueurs)))
            for i, nom in enumerate(joueurs)
        }
        self.caches: set = set()
        self.directions = {nom: rng.uniform(0, 2 * math.pi) for nom in joueurs}
        self.balade = balade
        self.tire, self.selection = None, joueurs[0] if joueurs else None

    def _sous_souris(self, x, y):
        nx, ny = x / TAILLE, y / TAILLE
        proches = [(math.hypot(px - nx, py - ny), nom) for nom, (px, py) in self.positions.items()]
        if not proches:
            return None
        distance, nom = min(proches)
        return nom if distance < 0.04 else None

    def souris(self, evenement, x, y, flags, param):
        if evenement == cv2.EVENT_LBUTTONDOWN:
            self.tire = self._sous_souris(x, y)
            if self.tire:
                self.selection = self.tire
        elif evenement == cv2.EVENT_MOUSEMOVE and self.tire:
            self.positions[self.tire] = (min(1.0, max(0.0, x / TAILLE)), min(1.0, max(0.0, y / TAILLE)))
        elif evenement == cv2.EVENT_LBUTTONUP:
            self.tire = None
        elif evenement == cv2.EVENT_RBUTTONDOWN:
            nom = self._sous_souris(x, y)
            if nom:
                self.caches ^= {nom}

    def avancer(self, dt):
        """Balade : chaque joueur marche (~5 m/s) et tourne un peu au hasard, en restant sur la carte."""
        if not self.balade:
            return
        vitesse = 5.0 / self.taille_carte
        for nom, (x, y) in self.positions.items():
            if nom == self.tire:
                continue
            angle = self.directions[nom] + random.uniform(-1.5, 1.5) * dt
            nx, ny = x + math.cos(angle) * vitesse * dt, y + math.sin(angle) * vitesse * dt
            if not (0.05 < nx < 0.95 and 0.05 < ny < 0.95):
                angle += math.pi  # demi-tour au bord
                nx, ny = x, y
            self.directions[nom], self.positions[nom] = angle, (nx, ny)

    def placer(self, nom, nx, ny):
        """Depuis le panneau : place (ou ajoute) un joueur à cet endroit."""
        if nom not in self.positions:
            self.directions[nom] = random.uniform(0, 2 * math.pi)
        self.positions[nom] = (nx, ny)
        self.caches.discard(nom)
        self.selection = nom

    def supprimer(self, nom):
        """Depuis le panneau : enlève un joueur."""
        self.positions.pop(nom, None)
        self.directions.pop(nom, None)
        self.caches.discard(nom)
        if self.selection == nom:
            self.selection = next(iter(self.positions), None)
        if self.tire == nom:
            self.tire = None

    def regards(self):
        """{nom: degrés} : chacun regarde là où il marche (0 = haut de la carte, sens horaire)."""
        return {nom: math.degrees(math.atan2(math.cos(a), -math.sin(a))) % 360
                for nom, a in self.directions.items() if nom in self.positions}

    def visibles(self):
        return {nom: p for nom, p in self.positions.items() if nom not in self.caches}

    def dessiner(self, connectes, morts=(), mode="proximite"):
        vue = self.fond.copy()
        if self.selection and self.selection not in self.caches:
            sx, sy = self.positions[self.selection]
            centre = (round(sx * TAILLE), round(sy * TAILLE))
            for metres, couleur in zip(self.distances_m, ((0, 200, 0), (0, 0, 200))):
                rayon = round(metres / self.taille_carte * TAILLE)
                cv2.circle(vue, centre, rayon, couleur, 1, cv2.LINE_AA)
        for i, (nom, (x, y)) in enumerate(self.positions.items()):
            px, py = round(x * TAILLE), round(y * TAILLE)
            couleur = COULEURS[i % len(COULEURS)]
            if nom in self.caches:
                cv2.circle(vue, (px, py), 9, (120, 120, 120), 1, cv2.LINE_AA)
                texte = f"{nom} (cache)"
            elif nom in morts:
                cv2.circle(vue, (px, py), 9, (40, 40, 160), -1, cv2.LINE_AA)
                cv2.line(vue, (px - 6, py - 6), (px + 6, py + 6), (255, 255, 255), 2, cv2.LINE_AA)
                cv2.line(vue, (px - 6, py + 6), (px + 6, py - 6), (255, 255, 255), 2, cv2.LINE_AA)
                texte = f"{nom} (mort)"
            else:
                cv2.circle(vue, (px, py), 9, couleur, -1, cv2.LINE_AA)
                cv2.circle(vue, (px, py), 9, (0, 0, 0), 1, cv2.LINE_AA)
                texte = nom
            cv2.putText(vue, texte, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
            cv2.putText(vue, texte, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        etat = f"{connectes} joueur(s) connecte(s) - balade {'ON' if self.balade else 'off'} (B)"
        if mode != "proximite":
            etat += f" - MODE {mode.upper()}"
        cv2.putText(vue, etat, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3)
        cv2.putText(vue, etat, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)
        return vue


def fabriquer_fond(nom_map):
    """La minimap calibrée si on en a une, sinon un quadrillage (1 case = 10 m environ)."""
    if nom_map:
        from proximite.capture import lire_image
        from proximite.config import fichier_reference
        reference = fichier_reference(nom_map)
        if reference.exists():
            return cv2.resize(lire_image(reference), (TAILLE, TAILLE))
        print(f"Pas de minimap enregistrée pour '{nom_map}' : quadrillage à la place.")
    fond = np.full((TAILLE, TAILLE, 3), 45, np.uint8)
    for k in range(0, TAILLE, TAILLE // 12):
        cv2.line(fond, (k, 0), (k, TAILLE), (70, 70, 70), 1)
        cv2.line(fond, (0, k), (TAILLE, k), (70, 70, 70), 1)
    return fond


def main():
    parser = argparse.ArgumentParser(description="Simulateur de positions pour tester Mumble")
    parser.add_argument("--joueurs", required=True, help="noms séparés par des virgules")
    parser.add_argument("--map", help="nom d'une map calibrée, pour l'afficher en fond")
    parser.add_argument("--balade", action="store_true", help="les joueurs bougent tout seuls")
    parser.add_argument("--port", type=int, default=PORT_DEFAUT)
    parser.add_argument("--taille-carte", type=float, default=TAILLE_CARTE_M)
    parser.add_argument("--min", type=float, default=2.0, help="distance minimale réglée dans Mumble (m)")
    parser.add_argument("--max", type=float, default=6.0, help="distance maximale réglée dans Mumble (m)")
    parser.add_argument("--panneau", type=int, default=PORT_PANNEAU, help="port du panneau web")
    parser.add_argument("--panneau-public", action="store_true",
                        help="panneau accessible depuis les autres PC du réseau")
    parser.add_argument("--voix", type=int, default=PORT_VOIX, help="port du salon vocal (page web)")
    parser.add_argument("--internet", action="store_true",
                        help="ouvrir le salon vocal sur Internet (Tailscale Funnel)")
    args = parser.parse_args()

    joueurs = [nom.strip() for nom in args.joueurs.split(",") if nom.strip()]
    if not joueurs:
        raise SystemExit("Donne au moins un joueur : --joueurs Alice,Bob")
    simulateur = Simulateur(joueurs, fabriquer_fond(args.map), (args.min, args.max),
                            args.taille_carte, args.balade)
    serveur = ServeurPositions(args.port)
    controle = Controle(joueurs)
    panneau = Panneau(controle, args.panneau, args.panneau_public)
    salon = SalonVocal(controle, args.voix, taille_carte=args.taille_carte,
                       distance_min=args.min, distance_max=args.max)
    evenements = collections.deque(maxlen=8)
    adresse = adresse_locale()
    print(f"Simulateur prêt. Panneau : http://{adresse if args.panneau_public else '127.0.0.1'}:{panneau.port}\n"
          f"Les joueurs lancent :\n"
          f"  python joueur.py --observateur {adresse} --port {serveur.port} --nom <leur nom>")
    ouvrir_salon(salon, args.internet)
    cv2.namedWindow(FENETRE)
    cv2.setMouseCallback(FENETRE, simulateur.souris)
    precedent = time.perf_counter()
    try:
        while True:
            maintenant = time.perf_counter()
            simulateur.avancer(maintenant - precedent)
            precedent = maintenant
            for message in controle.traiter(None, [], placer_libre=simulateur.placer,
                                           supprimer_libre=simulateur.supprimer):
                print(message)
                evenements.append({"t": time.time(), "texte": message})
            positions, loin = controle.appliquer(simulateur.visibles())
            serveur.diffuser(positions, loin)
            salon.diffuser(positions, loin, simulateur.regards())
            instantane = controle.instantane()
            morts = {nom for nom, etat in instantane["etats"].items() if etat == "mort"}
            nombre = serveur.nombre_clients() + len(salon.noms_connectes())
            vue = simulateur.dessiner(nombre, morts, instantane["mode"])
            cv2.imshow(FENETRE, vue)
            info = f"Simulateur - {nombre} joueur(s) connecté(s)"
            panneau.publier(vue, resumer_partie(controle, serveur.noms_connectes() + salon.noms_connectes(),
                                                simulateur.positions, simulateur.visibles(), info, evenements,
                                                {**serveur.etats_mumble(), **salon.etats()}))
            touche = cv2.waitKey(100) & 0xFF   # 10 mises à jour par seconde
            if touche in (ord("q"), ord("Q"), 27):
                break
            if touche in (ord("b"), ord("B")):
                simulateur.balade = not simulateur.balade
    finally:
        serveur.fermer()
        salon.fermer()
        panneau.fermer()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
