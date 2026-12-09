"""Dessine l'icône du logiciel (installateur/icone.ico) : un radar avec des ondes sonores.

Fichier .ico écrit à la main (images PNG dedans, format accepté par Windows Vista et plus) :
pas besoin d'outil de dessin en plus.
"""
import struct
from pathlib import Path

import cv2
import numpy as np

DOSSIER = Path(__file__).parent
VIOLET = np.array([255, 92, 124], np.float32)     # BGR
CYAN = np.array([238, 211, 34], np.float32)
FOND = np.array([38, 17, 11], np.float32)


def dessiner(taille=1024):
    t = taille
    yy, xx = np.mgrid[:t, :t].astype(np.float32)
    # Carré arrondi, fond bleu nuit avec un dégradé violet -> cyan en diagonale
    melange = ((xx + yy) / (2 * t))[..., None]
    degrade = VIOLET * (1 - melange) + CYAN * melange
    image = np.zeros((t, t, 4), np.float32)
    rayon_coin = 0.22 * t
    dx = np.maximum(np.abs(xx - t / 2) - (t / 2 - rayon_coin), 0)
    dy = np.maximum(np.abs(yy - t / 2) - (t / 2 - rayon_coin), 0)
    dedans = np.clip(rayon_coin - np.hypot(dx, dy) + 0.5, 0, 1)
    image[..., :3] = FOND * 0.55 + degrade * 0.45
    image[..., 3] = dedans * 255
    calque = np.zeros((t, t, 3), np.uint8)
    c = (int(0.36 * t), int(0.64 * t))       # le joueur, en bas à gauche
    for i, r in enumerate((0.22, 0.38, 0.54)):   # ondes sonores
        cv2.ellipse(calque, c, (int(r * t), int(r * t)), 0, -78, 8, (255, 255, 255), int(0.045 * t), cv2.LINE_AA)
    cv2.circle(calque, c, int(0.085 * t), (255, 255, 255), -1, cv2.LINE_AA)
    blanc = calque[..., 0:1].astype(np.float32) / 255
    image[..., :3] = image[..., :3] * (1 - blanc) + 255 * blanc
    return np.clip(image, 0, 255).astype(np.uint8)


def ecrire_ico(chemin, grande):
    tailles = (16, 24, 32, 48, 64, 128, 256)
    pngs = []
    for s in tailles:
        petite = cv2.resize(grande, (s, s), interpolation=cv2.INTER_AREA)
        pngs.append(cv2.imencode(".png", petite)[1].tobytes())
    entete = struct.pack("<HHH", 0, 1, len(tailles))
    decalage = 6 + 16 * len(tailles)
    repertoire, donnees = b"", b""
    for s, png in zip(tailles, pngs):
        repertoire += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), decalage + len(donnees))
        donnees += png
    Path(chemin).write_bytes(entete + repertoire + donnees)


if __name__ == "__main__":
    grande = dessiner()
    ecrire_ico(DOSSIER / "icone.ico", grande)
    cv2.imencode(".png", cv2.resize(grande, (256, 256), interpolation=cv2.INTER_AREA))[1].tofile(str(DOSSIER / "icone.png"))
    print("icône écrite :", DOSSIER / "icone.ico")
