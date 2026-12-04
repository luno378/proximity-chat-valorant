"""Capture de la minimap.

Deux "sources" d'images qui s'utilisent de la même façon :
  - SourceEcran : capture l'écran en direct (le vrai fonctionnement, sur le PC observateur)
  - SourceImage : lit une capture d'écran enregistrée (pour tester sans lancer Valorant)

Une "zone" est un dictionnaire : {"x", "y", "largeur", "hauteur", ...} en pixels,
mesurée depuis le coin haut-gauche de l'écran (ou de l'image).
"""

from pathlib import Path

import cv2
import mss
import numpy as np


# --- Lecture / écriture d'images -------------------------------------------------
# cv2.imread / cv2.imwrite plantent sous Windows si le chemin contient des accents
# (c'est le cas ici : "chat proximité valorant"). On passe donc par numpy.

def lire_image(chemin) -> np.ndarray:
    donnees = np.fromfile(str(chemin), dtype=np.uint8)
    image = cv2.imdecode(donnees, cv2.IMREAD_COLOR)
    if image is None:
        raise SystemExit(f"Impossible de lire l'image : {chemin}")
    return image


def ecrire_image(chemin, image: np.ndarray) -> None:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ok, donnees = cv2.imencode(chemin.suffix or ".png", image)
    if not ok:
        raise RuntimeError(f"Impossible d'encoder l'image : {chemin}")
    donnees.tofile(str(chemin))


# --- Outils sur les zones --------------------------------------------------------

def decouper(image: np.ndarray, zone: dict) -> np.ndarray:
    """Découpe la zone de la minimap dans une image complète.

    Si la zone dépasse du bord de l'image, la partie qui dépasse est remplie de noir.
    Si la zone a un "angle" (minimap qui tourne), la carte est remise droite.
    """
    angle = float(zone.get("angle", 0.0))
    if abs(angle) > 1e-3:
        return _decouper_tourne(image, zone, angle)
    x, y, l, h = zone["x"], zone["y"], zone["largeur"], zone["hauteur"]
    h_img, l_img = image.shape[:2]
    resultat = np.zeros((h, l, 3), dtype=image.dtype)
    gx0, gy0 = max(0, x), max(0, y)
    gx1, gy1 = min(l_img, x + l), min(h_img, y + h)
    if gx1 > gx0 and gy1 > gy0:
        resultat[gy0 - y : gy1 - y, gx0 - x : gx1 - x] = image[gy0:gy1, gx0:gx1]
    return resultat


def zone_englobante(zone: dict) -> dict:
    """Rectangle droit qui contient la zone même une fois tournée (sans angle si pas tournée)."""
    if abs(float(zone.get("angle", 0.0))) <= 1e-3:
        return {"x": zone["x"], "y": zone["y"], "largeur": zone["largeur"], "hauteur": zone["hauteur"]}
    cote = int(np.ceil(np.hypot(zone["largeur"], zone["hauteur"]))) + 2
    cx = zone["x"] + zone["largeur"] / 2
    cy = zone["y"] + zone["hauteur"] / 2
    return {"x": int(np.floor(cx - cote / 2)), "y": int(np.floor(cy - cote / 2)),
            "largeur": cote, "hauteur": cote}


def _decouper_tourne(image: np.ndarray, zone: dict, angle: float) -> np.ndarray:
    # 1) On prend un carré assez grand autour de la zone (pour ne rien perdre en tournant)
    autour = zone_englobante(zone)
    morceau = decouper(image, autour)
    # 2) On le tourne autour du centre de la zone, pour remettre la carte droite
    cx = zone["x"] + zone["largeur"] / 2 - autour["x"]
    cy = zone["y"] + zone["hauteur"] / 2 - autour["y"]
    rotation = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    droit = cv2.warpAffine(morceau, rotation, (morceau.shape[1], morceau.shape[0]),
                           flags=cv2.INTER_LINEAR)
    # 3) On garde la zone, maintenant droite
    return decouper(droit, {"x": round(cx - zone["largeur"] / 2), "y": round(cy - zone["hauteur"] / 2),
                            "largeur": zone["largeur"], "hauteur": zone["hauteur"]})


def vers_normalise(px: float, py: float, zone: dict) -> tuple[float, float]:
    """Pixel dans la minimap -> position normalisée (0,0 = haut-gauche, 1,1 = bas-droite).

    Grâce à ça, les positions ne dépendent pas de la résolution de l'écran.
    """
    return px / zone["largeur"], py / zone["hauteur"]


def depuis_normalise(nx: float, ny: float, zone: dict) -> tuple[int, int]:
    """Position normalisée -> pixel dans la minimap (l'inverse de vers_normalise)."""
    return round(nx * zone["largeur"]), round(ny * zone["hauteur"])


# --- Sources d'images ------------------------------------------------------------

class SourceEcran:
    """Capture en direct d'un écran (1 = écran principal)."""

    def __init__(self, ecran: int = 1):
        self.sct = mss.mss()
        if ecran >= len(self.sct.monitors):
            raise SystemExit(
                f"L'écran {ecran} n'existe pas (écrans disponibles : 1 à {len(self.sct.monitors) - 1})."
            )
        self.moniteur = self.sct.monitors[ecran]

    def resolution(self) -> tuple[int, int]:
        return self.moniteur["width"], self.moniteur["height"]

    def image_complete(self) -> np.ndarray:
        brut = np.array(self.sct.grab(self.moniteur))  # format BGRA
        return cv2.cvtColor(brut, cv2.COLOR_BGRA2BGR)

    def minimap(self, zone: dict) -> np.ndarray:
        # On ne capture QUE la zone utile : beaucoup plus rapide que tout l'écran.
        # (On la limite aux bords de l'écran, au cas où elle dépasserait.)
        # Si la minimap tourne, on capture un carré un peu plus grand pour pouvoir la redresser.
        l_ecran, h_ecran = self.resolution()
        utile = zone_englobante(zone)
        x0, y0 = max(0, utile["x"]), max(0, utile["y"])
        x1 = min(l_ecran, utile["x"] + utile["largeur"])
        y1 = min(h_ecran, utile["y"] + utile["hauteur"])
        if x1 <= x0 or y1 <= y0:
            return np.zeros((zone["hauteur"], zone["largeur"], 3), dtype=np.uint8)
        region = {
            "left": self.moniteur["left"] + x0,
            "top": self.moniteur["top"] + y0,
            "width": x1 - x0,
            "height": y1 - y0,
        }
        morceau = cv2.cvtColor(np.array(self.sct.grab(region)), cv2.COLOR_BGRA2BGR)
        # Replace le morceau capturé dans une image de la taille exacte de la zone
        return decouper(morceau, {**zone, "x": zone["x"] - x0, "y": zone["y"] - y0})


class SourceImage:
    """Capture d'écran enregistrée dans un fichier (mode test)."""

    def __init__(self, chemin):
        self.chemin = Path(chemin)
        self.image = lire_image(self.chemin)

    def resolution(self) -> tuple[int, int]:
        hauteur, largeur = self.image.shape[:2]
        return largeur, hauteur

    def image_complete(self) -> np.ndarray:
        return self.image.copy()

    def minimap(self, zone: dict) -> np.ndarray:
        return decouper(self.image, zone)


def verifier_resolution(source, zone: dict) -> None:
    """Prévient si l'image n'a pas la même résolution que lors de la calibration."""
    attendue = tuple(zone.get("resolution", ()))
    actuelle = source.resolution()
    if attendue and attendue != actuelle:
        print(
            f"ATTENTION : calibration faite en {attendue[0]}x{attendue[1]}, "
            f"mais l'image fait {actuelle[0]}x{actuelle[1]}. Refais la calibration."
        )
