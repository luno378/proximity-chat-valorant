"""Programme du PC observateur : lit la minimap et envoie les positions aux joueurs.

Exemple :
    python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David --rotation

Puis ouvrir le panneau de contrôle : http://127.0.0.1:8080
  - choisir un joueur dans la liste, puis cliquer sur son icône pour le placer ;
  - modes : Proximité / Tout le monde / Silence ; bouton Mort / Ranimer par joueur.
  --panneau-public : panneau accessible depuis un téléphone du même réseau.
  --fenetre : affiche aussi l'ancienne fenêtre (touches 1-9 + clic, Q pour quitter).
Ctrl+C dans la console pour arrêter.

Les joueurs lancent joueur.py avec l'adresse IP de ce PC (affichée au démarrage).
"""

import argparse
import collections
import math
import socket
import time
import traceback

import cv2
import numpy as np

from proximite.capture import SourceImage, lire_image, source_jeu
from proximite.config import (FICHIER_SALON, FICHIER_SON, FICHIER_TURN, charger_couleurs, fichier_modele_sol,
                              fichier_reference, zone_pour_map)
from proximite.controle import Controle
from proximite.detection import ModeleSol, dessiner, detecter_joueurs
from proximite.enregistreur import Enregistreur
from proximite.grande_carte import detecter_cercles, detecter_morts, zone_depuis_reference
from proximite.localisation import ECHELLE_DIRECT, SCORE_MINIMUM, LocalisateurMinimap
from proximite.panneau import PORT_PANNEAU, Panneau, resumer_partie
from proximite.relais import Relais
from proximite.reseau import PORT_DEFAUT, ServeurPositions
from proximite.salon_vocal import PORT_VOIX, SalonVocal, ouvrir_salon
from proximite.suivi import Suivi
from proximite.voix import Lissage

ZOOM = 2
FENETRE = "Observateur (Q pour quitter)"
OUBLI_DIFFUSION = 8   # captures sans voir un joueur avant de ne plus l'envoyer


class Interface:
    """L'ancienne fenêtre OpenCV (option --fenetre) : touches 1-9 + clic pour placer."""

    def __init__(self, controle: Controle, suivi: Suivi):
        self.controle, self.suivi = controle, suivi
        self.choisi = 0
        cv2.namedWindow(FENETRE)
        cv2.setMouseCallback(FENETRE, self._souris)

    @property
    def joueurs(self):
        return self.controle.instantane()["joueurs"]

    def _souris(self, evenement, x, y, flags, param):
        nx, ny = x / self.taille[0], y / self.taille[1]
        joueurs = self.joueurs
        if evenement == cv2.EVENT_LBUTTONDOWN and joueurs:
            self.controle.envoyer({"action": "attribuer", "nom": joueurs[self.choisi % len(joueurs)],
                                   "nx": nx, "ny": ny})
            self.choisi = (self.choisi + 1) % len(joueurs)
        elif evenement == cv2.EVENT_RBUTTONDOWN and self.suivi.pistes:
            piste = min(self.suivi.pistes.values(), key=lambda p: math.hypot(p.nx - nx, p.ny - ny))
            self.controle.envoyer({"action": "retirer", "nom": piste.nom})

    def touche(self, touche) -> bool:
        """Renvoie False pour quitter."""
        if touche in (ord("q"), ord("Q"), 27):
            return False
        if ord("1") <= touche <= ord("9") and touche - ord("1") < len(self.joueurs):
            self.choisi = touche - ord("1")
        return True

    def afficher(self, vue, texte):
        self.taille = (vue.shape[1], vue.shape[0])
        vue = vue.copy()
        joueurs = self.joueurs
        if joueurs:
            a_placer = f"Clic = {self.choisi % len(joueurs) + 1}:{joueurs[self.choisi % len(joueurs)]}"
            cv2.putText(vue, a_placer, (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        cv2.putText(vue, texte, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.imshow(FENETRE, vue)


def vue_annotee(minimap, detections, vus, etats, estimees=None, sans_nom=()):
    """Minimap agrandie, icônes entourées, noms écrits (rouge barré = mort).

    estimees : joueurs pas vus mais gardés « pas loin » (caché sous un autre, perdu) : nom en gris.
    sans_nom : icônes à qui personne n'est attribué (joueur pas encore placé, ou fausse icône) : « ? ».
               (Les objets posés, tourelle, caméra..., immobiles depuis 2 s, n'en ont pas.)
    """
    vue = cv2.resize(dessiner(minimap, detections), None, fx=ZOOM, fy=ZOOM,
                     interpolation=cv2.INTER_NEAREST)
    for d in sans_nom:
        px, py = round(d.nx * vue.shape[1]), round(d.ny * vue.shape[0])
        cv2.putText(vue, "?", (px - 5, py + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
        cv2.putText(vue, "?", (px - 5, py + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
    for nom, (nx, ny) in (estimees or {}).items():
        if nom in vus:
            continue
        px, py = round(nx * vue.shape[1]), round(ny * vue.shape[0])
        cv2.circle(vue, (px, py), 4, (160, 160, 160), 1)
        cv2.putText(vue, f"{nom} ?", (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv2.putText(vue, f"{nom} ?", (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (170, 170, 170), 1)
    for nom, (nx, ny) in vus.items():
        px, py = round(nx * vue.shape[1]), round(ny * vue.shape[0])
        mort = etats.get(nom) == "mort"
        texte = f"{nom} (mort)" if mort else nom
        cv2.putText(vue, texte, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(vue, texte, (px + 12, py + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (80, 80, 255) if mort else (255, 255, 255), 1)
    return vue


def adresse_locale() -> str:
    """L'adresse IP de ce PC sur le réseau local (à donner aux joueurs)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # aucun paquet n'est envoyé
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Erreurs:
    """Une erreur imprévue pendant une capture : on l'affiche (une fois) et on continue."""

    def __init__(self, sortie=print):
        self.vues = set()
        self.suite = 0
        self.sortie = sortie

    def signaler(self, erreur: Exception) -> None:
        self.suite += 1
        cle = (type(erreur).__name__, str(erreur)[:200])
        if cle not in self.vues:
            self.vues.add(cle)
            self.sortie("ERREUR (le programme continue) : " + "".join(
                traceback.format_exception(type(erreur), erreur, erreur.__traceback__)).rstrip())
        elif self.suite % 100 == 0:
            self.sortie(f"ERREUR répétée {self.suite} fois de suite : {cle[0]}: {cle[1]}")

    def ok(self) -> None:
        if self.suite >= 5:
            self.sortie(f"OK : ça remarche après {self.suite} capture(s) en erreur.")
        self.suite = 0


def main():
    parser = argparse.ArgumentParser(description="Proximity chat : côté observateur")
    parser.add_argument("--map", required=True, help="nom de la map calibrée")
    parser.add_argument("--joueurs", default="", help="noms séparés par des virgules (comme dans joueur.py)")
    parser.add_argument("--rotation", action="store_true", help="la minimap tourne")
    parser.add_argument("--grande-carte", action="store_true",
                        help="lire la grande carte (touche M, laissée ouverte) au lieu de la minimap")
    parser.add_argument("--frequence", type=float, default=4.0, help="captures par seconde")
    parser.add_argument("--port", type=int, default=PORT_DEFAUT, help="port pour les joueurs")
    parser.add_argument("--panneau", type=int, default=PORT_PANNEAU, help="port du panneau web")
    parser.add_argument("--panneau-public", action="store_true",
                        help="panneau accessible depuis le réseau local (téléphone)")
    parser.add_argument("--voix", type=int, default=PORT_VOIX, help="port du salon vocal (page web)")
    parser.add_argument("--internet", action="store_true",
                        help="ouvrir le salon vocal sur Internet (Tailscale Funnel) : un lien pour les joueurs")
    parser.add_argument("--fenetre", action="store_true", help="afficher aussi la fenêtre OpenCV")
    parser.add_argument("--image", help="(test) une capture fixe au lieu de l'écran")
    parser.add_argument("--code", default=None,
                        help="code secret du salon vocal (remplace celui retenu). Plus simple : le bloc "
                             "« Salon vocal » du panneau (Nouveau code, Copier le lien)")
    parser.add_argument("--ecran-entier", action="store_true",
                        help="capturer tout l'écran au lieu de la seule fenêtre Valorant")
    parser.add_argument("--enregistrer", action="store_true",
                        help="enregistrer la carte et le suivi dans data/enregistrements (pour corriger "
                             "les bugs de repérage ; les 3 dernières parties sont gardées)")
    args = parser.parse_args()

    controle = Controle((nom.strip() for nom in args.joueurs.split(",") if nom.strip()), FICHIER_SON, FICHIER_SALON)
    zone = zone_pour_map(args.map)
    reference = fichier_reference(args.map)
    if not reference.exists():
        raise SystemExit(f"Pas d'image de référence ({reference}). Lance d'abord calibrer.py.")
    localisateur = LocalisateurMinimap(lire_image(reference), zone)
    l_ref, h_ref = zone["largeur"], zone["hauteur"]
    chemin_modele = fichier_modele_sol(args.map)
    modele = ModeleSol.charger(chemin_modele, l_ref, h_ref)
    modele.ajouter(lire_image(reference))
    # Grande carte : on apprend où est la carte (le jeu se voit autour, à travers la carte
    # transparente, et y fait apparaître de faux joueurs)
    # Zone calculée une fois sur l'image de référence (carte ouverte) : ne se dégrade jamais
    zone_grande = zone_depuis_reference(lire_image(reference), l_ref, h_ref) if args.grande_carte else None

    source = SourceImage(args.image) if args.image else source_jeu(
        zone.get("ecran", 1), zone.get("resolution"), args.ecran_entier)
    serveur = ServeurPositions(args.port)
    panneau = Panneau(controle, args.panneau, args.panneau_public)
    relais = Relais(FICHIER_TURN)
    salon = SalonVocal(controle, args.voix, code=args.code, relais=relais)
    print(f"Relais (TURN) du salon vocal : {relais.description}")
    suivi = Suivi()
    lissage = Lissage(force=0.6, oubli=OUBLI_DIFFUSION)
    interface = Interface(controle, suivi) if args.fenetre else None
    adresse = adresse_locale()
    lien_panneau = f"http://{adresse if args.panneau_public else '127.0.0.1'}:{panneau.port}"
    print(f"Panneau de contrôle : {lien_panneau}\n"
          f"Avec Mumble, les joueurs lancent :\n"
          f"  python joueur.py --observateur {adresse} --port {serveur.port} --nom <leur nom>")
    ouvrir_salon(salon, args.internet)
    enregistreur = Enregistreur() if args.enregistrer and args.grande_carte and not args.image else None
    if enregistreur:
        print(f"Enregistrement de la partie : {enregistreur.dossier}")
    print("Ctrl+C pour arrêter.")

    periode = 1.0 / args.frequence
    premiere, derniere_sauvegarde = True, time.perf_counter()
    detections = []
    erreurs = Erreurs()
    vue, info = np.zeros((h_ref, l_ref, 3), np.uint8), "démarrage…"
    evenements = collections.deque(maxlen=8)   # derniers messages, affichés dans le panneau
    try:
        while True:
            debut = time.perf_counter()
            try:
                croix = []
                for message in controle.traiter(suivi, detections):
                    print(message)
                    evenements.append({"t": time.time(), "texte": message})
                # Grande carte : la zone est fixe, on ne capture que la carte (pas tout l'écran)
                image = None if args.grande_carte else source.image_complete()
                if args.grande_carte:
                    # La grande carte ne bouge pas : la zone calibrée suffit, pas de recherche
                    zone_trouvee, score = zone, 1.0
                elif args.rotation:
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
                    if args.grande_carte:
                        detections = detecter_cercles(minimap, None, zone_grande)   # couleurs propres à la grande carte
                    else:
                        modele.ajouter(minimap)
                        detections = detecter_joueurs(minimap, modele, *charger_couleurs())
                    morts = [n for n, e in controle.instantane()["etats"].items() if e == "mort"]
                    vus = suivi.mettre_a_jour(detections, morts)
                    for nom in suivi.corriges:   # son agent était vu sur une autre icône
                        message = f"{nom} remis sur la bonne icône (reconnu à son agent)"
                        print(message)
                        evenements.append({"t": time.time(), "texte": message})
                    for nom in suivi.places_seuls:   # reconnu à son agent, sans clic
                        agent = controle.instantane()["agents"].get(nom, "")
                        message = f"{nom} placé tout seul (reconnu : {agent})"
                        print(message)
                        evenements.append({"t": time.time(), "texte": message})
                    for nom1, nom2 in suivi.echanges:   # mélangés quand ils étaient collés
                        message = f"{nom1} et {nom2} : noms remis à l'endroit (reconnus à leur portrait)"
                        print(message)
                        evenements.append({"t": time.time(), "texte": message})
                    texte = f"{len(detections)} icône(s) sur la carte"
                    if args.grande_carte:
                        croix = detecter_morts(minimap)
                        for message in controle.morts_vues(croix, suivi.pistes, vus):
                            print(message)
                            evenements.append({"t": time.time(), "texte": message})
                else:
                    # Carte introuvable (écran de chargement, menu...) : on ne bouge personne
                    minimap = source.minimap(zone)
                    if minimap.shape[:2] != (h_ref, l_ref):
                        minimap = cv2.resize(minimap, (l_ref, h_ref))
                    detections, vus = [], {}
                    texte = f"carte introuvable (ressemblance {score:.2f})"

                # Vus + cachés sous un autre + perdus depuis peu (« pas loin ») : tous gardent une position
                if enregistreur and score >= SCORE_MINIMUM:
                    enregistreur.ajouter(minimap, detections, vus, suivi.positions_estimees(),
                                         controle.instantane(), evenements)
                positions, loin = controle.appliquer(lissage.mettre_a_jour(suivi.positions_voix()))   # perdus : entendus ~1 min
                serveur.diffuser(positions, loin)
                salon.diffuser(positions, loin, suivi.directions())
                etat = controle.instantane()
                vue = vue_annotee(minimap, detections + croix, vus, etat["etats"],
                                  suivi.positions_estimees(),
                                  [d for d in suivi.sans_nom if not suivi.est_objet(d)])   # objets posés : pas de « ? »
                connectes = serveur.noms_connectes() + salon.noms_connectes()
                info = (f"{texte} · {len(connectes)} joueur(s) connecté(s) · "
                        f"{(time.perf_counter() - debut) * 1000:.0f} ms/capture")
                panneau.publier(vue, resumer_partie(controle, connectes, suivi.pistes, vus, info, evenements,
                                                       {**serveur.etats_mumble(), **salon.etats()}))

                if time.perf_counter() - derniere_sauvegarde > 30 and not args.image:
                    derniere_sauvegarde = time.perf_counter()   # avant : si ça rate, on ne réessaie pas à chaque capture
                    if not args.grande_carte:
                        modele.sauver(chemin_modele)
            except Exception as erreur:   # une capture ratée ne doit jamais arrêter la partie
                erreurs.signaler(erreur)
            else:
                erreurs.ok()
            reste = max(0.001, periode - (time.perf_counter() - debut))
            if interface:
                interface.afficher(vue, info)
                if not interface.touche(cv2.waitKey(max(1, int(reste * 1000))) & 0xFF):
                    break
            else:
                time.sleep(reste)
    except KeyboardInterrupt:
        print("Arrêt.")
    finally:
        if enregistreur:
            enregistreur.fermer()
        if not args.image:
            try:
                if not args.grande_carte:
                    modele.sauver(chemin_modele)
            except OSError as erreur:   # disque plein, fichier verrouillé (OneDrive)... pas grave
                print(f"Modèle pas sauvé ({erreur}).")
        serveur.fermer()
        salon.fermer()
        panneau.fermer()
        if interface:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
