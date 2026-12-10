"""Dessine l'icône du logiciel (installateur/icone.ico et icone.png) : le logo « P » ambre sur un carré sombre.

C'est le même dessin que site/public/favicon.svg (un P épais en forme de bulle de discussion, avec un point
au cœur). En petites tailles (16 à 32 px) le point est retiré : il ne serait qu'une tache.

Fichier .ico écrit à la main (images PNG dedans, format accepté par Windows Vista et plus) :
pas besoin d'outil de dessin en plus.
"""
import math
import struct
from pathlib import Path

import cv2
import numpy as np

DOSSIER = Path(__file__).parent
AMBRE = np.array([75, 184, 242], np.float32)   # #f2b84b en BGR
FOND = np.array([27, 23, 22], np.float32)      # #16171b en BGR
PRECISION = 4                                   # bits après la virgule pour cv2 (tracé plus fin)


def arc(cx, cy, r, de, a, pas=48):
    """Points d'un arc de cercle, angles en degrés (0 = droite, 90 = bas : repère de l'écran)."""
    return [(cx + r * math.cos(math.radians(de + (a - de) * i / pas)),
             cy + r * math.sin(math.radians(de + (a - de) * i / pas))) for i in range(pas + 1)]


def forme_p():
    """Contour du P et de son trou, dans le carré 64 × 64 du logo (mêmes cotes que les fichiers .svg)."""
    contour = [(13, 6), (33, 6)] + arc(33, 25, 19, -90, 90) + [(24, 44), (24, 50), (13, 58)]
    trou = [(24, 15), (33, 15)] + arc(33, 25, 10, -90, 90) + [(24, 35)]
    return contour, trou


def dessiner(taille=1024, avec_point=True):
    t = taille
    # Carré aux coins arrondis (rayon 14 sur 64), bord adouci
    yy, xx = np.mgrid[:t, :t].astype(np.float32) + 0.5
    rayon_coin = 14 / 64 * t
    dx = np.maximum(np.abs(xx - t / 2) - (t / 2 - rayon_coin), 0)
    dy = np.maximum(np.abs(yy - t / 2) - (t / 2 - rayon_coin), 0)
    carre = np.clip(rayon_coin - np.hypot(dx, dy) + 0.5, 0, 1)

    # Le P, réduit à 74 % et centré comme dans favicon.svg
    echelle = t / 64 * 0.74
    def vers_image(points):
        return np.array([[((x - 32.5) * echelle + t / 2) * (1 << PRECISION),
                          ((y - 32) * echelle + t / 2) * (1 << PRECISION)] for x, y in points], np.int32)
    contour, trou = forme_p()
    masque = np.zeros((t, t), np.uint8)
    cv2.fillPoly(masque, [vers_image(contour)], 255, cv2.LINE_AA, PRECISION)
    cv2.fillPoly(masque, [vers_image(trou)], 0, cv2.LINE_AA, PRECISION)
    if avec_point:
        centre = vers_image([(32, 25)])[0]
        cv2.circle(masque, (int(centre[0]), int(centre[1])), int(4.5 * echelle * (1 << PRECISION)), 255, -1, cv2.LINE_AA, PRECISION)
    p = (masque.astype(np.float32) / 255)[..., None]

    image = np.zeros((t, t, 4), np.float32)
    image[..., :3] = FOND * (1 - p) + AMBRE * p
    image[..., 3] = carre * 255
    return np.clip(image, 0, 255).astype(np.uint8)


def ecrire_ico(chemin, grande, petite):
    """grande : dessin avec le point (48 px et plus) ; petite : sans le point (16 à 32 px)."""
    tailles = (16, 24, 32, 48, 64, 128, 256)
    pngs = []
    for s in tailles:
        source = petite if s <= 32 else grande
        pngs.append(cv2.imencode(".png", cv2.resize(source, (s, s), interpolation=cv2.INTER_AREA))[1].tobytes())
    entete = struct.pack("<HHH", 0, 1, len(tailles))
    decalage = 6 + 16 * len(tailles)
    repertoire, donnees = b"", b""
    for s, png in zip(tailles, pngs):
        repertoire += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), decalage + len(donnees))
        donnees += png
    Path(chemin).write_bytes(entete + repertoire + donnees)


if __name__ == "__main__":
    grande, petite = dessiner(avec_point=True), dessiner(avec_point=False)
    ecrire_ico(DOSSIER / "icone.ico", grande, petite)
    cv2.imencode(".png", cv2.resize(grande, (256, 256), interpolation=cv2.INTER_AREA))[1].tofile(str(DOSSIER / "icone.png"))
    print("icône écrite :", DOSSIER / "icone.ico")
