"""Tester la capture de la minimap.

Exemples :
    python tester_capture.py --map ascent --image data/screenshots/ascent.png   (une capture)
    python tester_capture.py --map ascent --image data/screenshots              (tout un dossier)
    python tester_capture.py --map ascent                                        (écran en direct, 2x/s)
    Ajoute --auto pour retrouver la carte à chaque capture (si elle se décale).

Passe la souris sur la minimap : sa position normalisée (0 à 1) s'affiche.
Touche Q (ou Échap) pour quitter. En mode dossier : une autre touche = image suivante.
"""

import argparse
import time
from pathlib import Path

import cv2

from proximite.capture import (
    SourceEcran,
    SourceImage,
    ecrire_image,
    lire_image,
    verifier_resolution,
    vers_normalise,
)
from proximite.config import DOSSIER_DATA, fichier_reference, zone_pour_map
from proximite.localisation import ECHELLE_DIRECT, SCORE_MINIMUM, LocalisateurMinimap

EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp"}
ZOOM = 2  # la minimap est petite : on l'agrandit pour mieux voir
FENETRE = "Minimap (Q pour quitter)"

souris = {"x": -1, "y": -1}


def suivre_souris(evenement, x, y, flags, param):
    souris["x"], souris["y"] = x // ZOOM, y // ZOOM


def afficher(minimap, zone, texte_haut):
    vue = cv2.resize(minimap, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_NEAREST)
    cv2.putText(vue, texte_haut, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    if 0 <= souris["x"] < zone["largeur"] and 0 <= souris["y"] < zone["hauteur"]:
        nx, ny = vers_normalise(souris["x"], souris["y"], zone)
        cv2.putText(vue, f"x={nx:.3f}  y={ny:.3f}", (8, vue.shape[0] - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    cv2.imshow(FENETRE, vue)


def touche_quitter(touche):
    return touche in (ord("q"), ord("Q"), 27)


def retrouver(localisateur, image, zone_approx, **options):
    """Retrouve la carte avec le localisateur ; garde l'ancienne zone si elle n'est pas trouvée."""
    zone, score = localisateur.localiser(image, zone_approx, **options)
    if score < SCORE_MINIMUM:
        print(f"  Carte non retrouvée (ressemblance {score:.2f}) : la minimap tourne-t-elle ?"
              " Mets l'orientation fixe dans les réglages de minimap.")
        return zone_approx, score
    return zone, score


def mode_images(chemin, zone, localisateur):
    chemin = Path(chemin)
    fichiers = sorted(f for f in chemin.iterdir() if f.suffix.lower() in EXTENSIONS) \
        if chemin.is_dir() else [chemin]
    if not fichiers:
        raise SystemExit(f"Aucune image trouvée dans {chemin}")

    zone_calibree = zone
    for fichier in fichiers:
        source = SourceImage(fichier)
        if localisateur:
            # Chaque capture de test peut être recadrée différemment : grande marge de recherche
            zone, score = retrouver(localisateur, source.image_complete(), zone_calibree, marge=0.5)
            print(f"{fichier.name} : carte en x={zone['x']} y={zone['y']} (ressemblance {score:.2f})")
        else:
            verifier_resolution(source, zone)
        minimap = source.minimap(zone)
        sortie = DOSSIER_DATA / "captures" / "decoupes" / f"{fichier.stem}_minimap.png"
        ecrire_image(sortie, minimap)
        print(f"{fichier.name} -> {sortie}")
        # On redessine en boucle pour que la position de la souris se mette à jour
        while True:
            afficher(minimap, zone, fichier.name)
            touche = cv2.waitKey(30) & 0xFF
            if touche_quitter(touche):
                return
            if touche != 255:  # n'importe quelle autre touche : image suivante
                break


def mode_direct(zone, frequence, localisateur):
    source = SourceEcran(zone.get("ecran", 1))
    verifier_resolution(source, zone)
    periode = 1.0 / frequence
    print(f"Capture en direct à {frequence} fois par seconde. Q pour quitter.")
    minimap, prochaine, mesure = None, 0.0, 0.0
    while True:
        maintenant = time.perf_counter()
        if maintenant >= prochaine:
            debut = time.perf_counter()
            if localisateur:
                # On capture autour de la minimap, on y retrouve la carte, puis on découpe.
                # Petite marge et taille fixe : c'est rapide (quelques millisecondes).
                zone, _ = retrouver(localisateur, source.image_complete(), zone,
                                    marge=0.15, echelles=ECHELLE_DIRECT)
            minimap = source.minimap(zone)
            mesure = (time.perf_counter() - debut) * 1000
            prochaine = maintenant + periode
        # L'affichage tourne plus vite que la capture, pour une souris fluide
        afficher(minimap, zone, f"{frequence:g} captures/s - capture en {mesure:.1f} ms")
        if touche_quitter(cv2.waitKey(30) & 0xFF):
            return


def main():
    parser = argparse.ArgumentParser(description="Tester la capture de la minimap")
    parser.add_argument("--map", required=True, help="nom de la map calibrée")
    parser.add_argument("--image", help="une capture d'écran, ou un dossier de captures")
    parser.add_argument("--frequence", type=float, default=2.0, help="captures par seconde (direct)")
    parser.add_argument("--auto", action="store_true",
                        help="retrouver la carte à chaque capture (si elle se décale)")
    args = parser.parse_args()

    zone = zone_pour_map(args.map)
    localisateur = None
    if args.auto:
        reference = fichier_reference(args.map)
        if not reference.exists():
            raise SystemExit(f"Pas d'image de référence ({reference}). Refais la calibration.")
        localisateur = LocalisateurMinimap(lire_image(reference), zone)

    cv2.namedWindow(FENETRE)
    cv2.setMouseCallback(FENETRE, suivre_souris)
    try:
        if args.image:
            mode_images(args.image, zone, localisateur)
        else:
            mode_direct(zone, args.frequence, localisateur)
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
