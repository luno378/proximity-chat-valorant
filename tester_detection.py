"""Tester la détection des joueurs sur la minimap.

Exemples :
    python tester_detection.py --map ascent --image data/screenshots      (tout un dossier)
    python tester_detection.py --map ascent                               (écran en direct, 2x/s)
    Ajoute --rotation si la minimap tourne avec le joueur.
    Ajoute --grande-carte si tu as calibré la grande carte (touche M) au lieu de la minimap.

Chaque icône trouvée est entourée (R = rouge, C = cyan, J = jaune) et ses positions
normalisées (0 à 1) s'affichent dans la console.
Le "modèle de sol" appris est sauvé dans data/maps/<map>/modele_sol.npz : la détection
s'améliore au fil des captures et d'une partie à l'autre.
Touche Q (ou Échap) pour quitter. En mode dossier : une autre touche = image suivante.
"""

import argparse
import time
from pathlib import Path

import cv2

from proximite.capture import SourceImage, decouper, lire_image, source_jeu
from proximite.config import charger_couleurs, fichier_modele_sol, fichier_reference, zone_pour_map
from proximite.detection import ModeleSol, dessiner, detecter_joueurs
from proximite.grande_carte import detecter_cercles, detecter_morts
from proximite.localisation import ECHELLE_DIRECT, ECHELLES_TEST, LocalisateurMinimap
from tester_capture import EXTENSIONS, retrouver, touche_quitter

ZOOM = 2
FENETRE = "Joueurs detectes (Q pour quitter)"


def afficher(minimap, detections, texte):
    vue = cv2.resize(dessiner(minimap, detections), None, fx=ZOOM, fy=ZOOM,
                     interpolation=cv2.INTER_NEAREST)
    cv2.putText(vue, texte, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    cv2.imshow(FENETRE, vue)


def resumer(detections):
    if not detections:
        return "  aucune icône"
    return "\n".join(f"  {d.couleur:8s} x={d.nx:.3f} y={d.ny:.3f}  ({d.indices}, {d.aire} px)"
                     for d in detections)


def minimap_alignee(source, localisateur, zone, rotation, suivi, **options):
    zone, score = retrouver(localisateur, source.image_complete(), zone,
                            rotation=rotation, suivi=suivi, **options)
    minimap = source.minimap(zone)
    # Toujours la taille de la calibration, pour que le modèle de sol reste aligné
    l, h = localisateur.zone_reference["largeur"], localisateur.zone_reference["hauteur"]
    if minimap.shape[1] != l or minimap.shape[0] != h:
        minimap = cv2.resize(minimap, (l, h))
    return minimap, zone, score


def mode_grande_carte(chemin, zone, frequence):
    """Grande carte : elle ne bouge pas, on découpe directement la zone calibrée."""
    chemin = Path(chemin) if chemin else None
    if chemin:
        fichiers = sorted(f for f in chemin.iterdir() if f.suffix.lower() in EXTENSIONS) \
            if chemin.is_dir() else [chemin]
        if not fichiers:
            raise SystemExit(f"Aucune image trouvée dans {chemin}")
        for fichier in fichiers:
            carte = decouper(lire_image(fichier), zone)
            detections = detecter_cercles(carte, charger_couleurs()[0]) + detecter_morts(carte)
            print(f"{fichier.name} : {len(detections)} icône(s)\n{resumer(detections)}")
            afficher(carte, detections, fichier.name)
            if touche_quitter(cv2.waitKey(0) & 0xFF):
                return
        return
    source = source_jeu(zone.get("ecran", 1), zone.get("resolution"))
    periode = 1.0 / frequence
    print(f"Grande carte en direct à {frequence:g} fois par seconde. Q pour quitter.")
    while True:
        debut = time.perf_counter()
        carte = source.minimap(zone)
        detections = detecter_cercles(carte, charger_couleurs()[0]) + detecter_morts(carte)
        mesure = (time.perf_counter() - debut) * 1000
        afficher(carte, detections, f"{len(detections)} icone(s) - {mesure:.0f} ms")
        attente = max(1, int((periode - (time.perf_counter() - debut)) * 1000))
        if touche_quitter(cv2.waitKey(attente) & 0xFF):
            return


def mode_images(chemin, zone, localisateur, modele, rotation):
    chemin = Path(chemin)
    fichiers = sorted(f for f in chemin.iterdir() if f.suffix.lower() in EXTENSIONS) \
        if chemin.is_dir() else [chemin]
    if not fichiers:
        raise SystemExit(f"Aucune image trouvée dans {chemin}")

    # 1er passage : apprendre le sol sur toutes les images (les icônes bougent d'une image à l'autre)
    minimaps = []
    for fichier in fichiers:
        minimap, _, score = minimap_alignee(SourceImage(fichier), localisateur, zone, rotation,
                                            False, marge=0.5, echelles=ECHELLES_TEST)
        modele.ajouter(minimap)
        minimaps.append((fichier, minimap))

    # 2e passage : détecter et montrer
    for fichier, minimap in minimaps:
        detections = detecter_joueurs(minimap, modele, *charger_couleurs())
        print(f"{fichier.name} : {len(detections)} icône(s)\n{resumer(detections)}")
        afficher(minimap, detections, fichier.name)
        touche = cv2.waitKey(0) & 0xFF
        if touche_quitter(touche):
            return


def mode_direct(zone, frequence, localisateur, modele, rotation, chemin_modele):
    source = source_jeu(zone.get("ecran", 1), zone.get("resolution"))
    periode = 1.0 / frequence
    print(f"Détection en direct à {frequence:g} fois par seconde. Q pour quitter.")
    premiere, derniere_sauvegarde = True, time.perf_counter()
    try:
        while True:
            debut = time.perf_counter()
            minimap, zone_trouvee, score = minimap_alignee(
                source, localisateur, zone, rotation, rotation and not premiere,
                marge=0.3 if premiere else 0.15, echelles=ECHELLE_DIRECT)
            zone = zone_trouvee
            premiere = premiere and score < 0.5
            modele.ajouter(minimap)
            detections = detecter_joueurs(minimap, modele, *charger_couleurs())
            mesure = (time.perf_counter() - debut) * 1000
            afficher(minimap, detections, f"{len(detections)} icone(s) - {mesure:.0f} ms")
            if time.perf_counter() - derniere_sauvegarde > 30:
                modele.sauver(chemin_modele)
                derniere_sauvegarde = time.perf_counter()
            attente = max(1, int((periode - (time.perf_counter() - debut)) * 1000))
            if touche_quitter(cv2.waitKey(attente) & 0xFF):
                return
    finally:
        modele.sauver(chemin_modele)


def main():
    parser = argparse.ArgumentParser(description="Tester la détection des joueurs")
    parser.add_argument("--map", required=True, help="nom de la map calibrée")
    parser.add_argument("--image", help="une capture d'écran, ou un dossier de captures")
    parser.add_argument("--frequence", type=float, default=2.0, help="captures par seconde (direct)")
    parser.add_argument("--rotation", action="store_true", help="la minimap tourne avec le joueur")
    parser.add_argument("--grande-carte", action="store_true",
                        help="la zone calibrée est la grande carte (touche M)")
    parser.add_argument("--oublier", action="store_true",
                        help="repartir d'un modèle de sol vide (sinon on reprend celui sauvé)")
    args = parser.parse_args()

    zone = zone_pour_map(args.map)
    if args.grande_carte:
        cv2.namedWindow(FENETRE)
        try:
            mode_grande_carte(args.image, zone, args.frequence)
        finally:
            cv2.destroyAllWindows()
        return
    reference = fichier_reference(args.map)
    if not reference.exists():
        raise SystemExit(f"Pas d'image de référence ({reference}). Refais la calibration.")
    localisateur = LocalisateurMinimap(lire_image(reference), zone)

    chemin_modele = fichier_modele_sol(args.map)
    if args.oublier:
        modele = ModeleSol(zone["largeur"], zone["hauteur"])
    else:
        modele = ModeleSol.charger(chemin_modele, zone["largeur"], zone["hauteur"])
    modele.ajouter(lire_image(reference))

    cv2.namedWindow(FENETRE)
    try:
        if args.image:
            mode_images(args.image, zone, localisateur, modele, args.rotation)
        else:
            mode_direct(zone, args.frequence, localisateur, modele, args.rotation, chemin_modele)
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
