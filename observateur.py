"""Programme du PC observateur : lit la minimap et envoie les positions aux joueurs.

Exemple :
    python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David --rotation

Dans la fenêtre :
  - touches 1 à 9 : choisir le joueur à placer (affiché en haut)
  - clic gauche sur une icône : c'est ce joueur (on passe ensuite au suivant)
  - clic droit sur une icône : retirer le nom le plus proche
  - Q / Échap : quitter
Ensuite le programme suit chaque joueur tout seul. Si deux joueurs se croisent et que les
noms s'inversent, il suffit de recliquer.

Les joueurs lancent joueur.py avec l'adresse IP de ce PC (affichée au démarrage).
"""

import argparse
import math
import socket
import time

import cv2

from proximite.capture import SourceEcran, SourceImage, lire_image
from proximite.config import charger_couleurs, fichier_modele_sol, fichier_reference, zone_pour_map
from proximite.detection import ModeleSol, dessiner, detecter_joueurs
from proximite.localisation import ECHELLE_DIRECT, SCORE_MINIMUM, LocalisateurMinimap
from proximite.reseau import PORT_DEFAUT, ServeurPositions
from proximite.suivi import Suivi
from proximite.voix import Lissage

ZOOM = 2
FENETRE = "Observateur (Q pour quitter)"
OUBLI_DIFFUSION = 8   # captures sans voir un joueur avant de ne plus l'envoyer


class Interface:
    """La fenêtre : affiche les joueurs et gère les clics d'attribution."""

    def __init__(self, joueurs: list, suivi: Suivi):
        self.joueurs, self.suivi = joueurs, suivi
        self.choisi = 0
        self.detections = []
        cv2.namedWindow(FENETRE)
        cv2.setMouseCallback(FENETRE, self._souris)

    def _plus_proche(self, x, y, points):
        meilleur, distance_min = None, float("inf")
        for cle, (px, py) in points:
            distance = math.hypot(px - x, py - y)
            if distance < distance_min:
                meilleur, distance_min = cle, distance
        return meilleur, distance_min

    def _souris(self, evenement, x, y, flags, param):
        x, y = x / ZOOM, y / ZOOM
        if evenement == cv2.EVENT_LBUTTONDOWN and self.joueurs:
            i, distance = self._plus_proche(x, y, [(i, (d.x, d.y)) for i, d in enumerate(self.detections)])
            if i is not None and distance < 15:
                nom = self.joueurs[self.choisi]
                self.suivi.attribuer(nom, self.detections[i])
                print(f"{nom} placé.")
                self._joueur_suivant()
        elif evenement == cv2.EVENT_RBUTTONDOWN and self.detections:
            largeur = self.largeur
            points = [(p.nom, (p.nx * largeur, p.ny * largeur)) for p in self.suivi.pistes.values()]
            nom, distance = self._plus_proche(x, y, points)
            if nom is not None and distance < 15:
                self.suivi.retirer(nom)
                print(f"{nom} retiré.")

    def _joueur_suivant(self):
        places = set(self.suivi.pistes)
        for decalage in range(1, len(self.joueurs) + 1):
            candidat = (self.choisi + decalage) % len(self.joueurs)
            if self.joueurs[candidat] not in places:
                self.choisi = candidat
                return

    def touche(self, touche) -> bool:
        """Renvoie False pour quitter."""
        if touche in (ord("q"), ord("Q"), 27):
            return False
        if ord("1") <= touche <= ord("9") and touche - ord("1") < len(self.joueurs):
            self.choisi = touche - ord("1")
        return True

    def afficher(self, minimap, detections, vus, texte):
        self.detections, self.largeur = detections, minimap.shape[1]
        vue = cv2.resize(dessiner(minimap, detections), None, fx=ZOOM, fy=ZOOM,
                         interpolation=cv2.INTER_NEAREST)
        for nom, (nx, ny) in vus.items():
            px, py = round(nx * minimap.shape[1] * ZOOM), round(ny * minimap.shape[0] * ZOOM)
            cv2.putText(vue, nom, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
            cv2.putText(vue, nom, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        if self.joueurs:
            a_placer = f"Clic = {self.choisi + 1}:{self.joueurs[self.choisi]}"
            cv2.putText(vue, a_placer, (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        cv2.putText(vue, texte, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.imshow(FENETRE, vue)


def adresse_locale() -> str:
    """L'adresse IP de ce PC sur le réseau local (à donner aux joueurs)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # aucun paquet n'est envoyé
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="Proximity chat : côté observateur")
    parser.add_argument("--map", required=True, help="nom de la map calibrée")
    parser.add_argument("--joueurs", default="", help="noms séparés par des virgules (comme dans joueur.py)")
    parser.add_argument("--rotation", action="store_true", help="la minimap tourne")
    parser.add_argument("--frequence", type=float, default=4.0, help="captures par seconde")
    parser.add_argument("--port", type=int, default=PORT_DEFAUT)
    parser.add_argument("--image", help="(test) une capture fixe au lieu de l'écran")
    args = parser.parse_args()

    joueurs = [nom.strip() for nom in args.joueurs.split(",") if nom.strip()]
    if len(joueurs) > 9:
        raise SystemExit("9 joueurs au maximum (touches 1 à 9).")
    zone = zone_pour_map(args.map)
    reference = fichier_reference(args.map)
    if not reference.exists():
        raise SystemExit(f"Pas d'image de référence ({reference}). Lance d'abord calibrer.py.")
    localisateur = LocalisateurMinimap(lire_image(reference), zone)
    l_ref, h_ref = zone["largeur"], zone["hauteur"]
    chemin_modele = fichier_modele_sol(args.map)
    modele = ModeleSol.charger(chemin_modele, l_ref, h_ref)
    modele.ajouter(lire_image(reference))

    source = SourceImage(args.image) if args.image else SourceEcran(zone.get("ecran", 1))
    serveur = ServeurPositions(args.port)
    suivi = Suivi()
    lissage = Lissage(force=0.6, oubli=OUBLI_DIFFUSION)
    interface = Interface(joueurs, suivi)
    print(f"Serveur prêt. Les joueurs lancent :\n"
          f"  python joueur.py --observateur {adresse_locale()} --port {serveur.port} --nom <leur nom>")

    periode = 1.0 / args.frequence
    premiere, derniere_sauvegarde = True, time.perf_counter()
    try:
        while True:
            debut = time.perf_counter()
            image = source.image_complete()
            if args.rotation:
                zone_trouvee, score = (localisateur.chercher_rotation(image, zone) if premiere
                                       else localisateur.suivre_rotation(image, zone))
            else:
                zone_trouvee, score = localisateur.localiser(
                    image, zone, marge=0.3 if premiere else 0.15, echelles=ECHELLE_DIRECT)

            if score >= SCORE_MINIMUM:
                zone, premiere = zone_trouvee, False
                minimap = source.minimap(zone)
                if minimap.shape[:2] != (h_ref, l_ref):
                    minimap = cv2.resize(minimap, (l_ref, h_ref))
                modele.ajouter(minimap)
                detections = detecter_joueurs(minimap, modele, *charger_couleurs())
                vus = suivi.mettre_a_jour(detections)
                texte = f"{len(detections)} icone(s), {serveur.nombre_clients()} joueur(s) connecte(s)"
            else:
                # Carte introuvable (écran de chargement, menu...) : on ne bouge personne
                minimap = source.minimap(zone)
                detections, vus = [], {}
                texte = f"carte introuvable ({score:.2f})"
            serveur.diffuser(lissage.mettre_a_jour(vus))
            interface.afficher(minimap, detections, vus, texte)

            if time.perf_counter() - derniere_sauvegarde > 30 and not args.image:
                modele.sauver(chemin_modele)
                derniere_sauvegarde = time.perf_counter()
            attente = max(1, int((periode - (time.perf_counter() - debut)) * 1000))
            if not interface.touche(cv2.waitKey(attente) & 0xFF):
                break
    finally:
        if not args.image:
            modele.sauver(chemin_modele)
        serveur.fermer()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
