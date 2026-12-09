"""Capture du coin de l'écran où se trouve la minimap (lecture d'écran uniquement).

On cherche la fenêtre de Valorant pour connaître sa place et sa taille, puis on capture
SEULEMENT le coin haut-gauche de cette zone de l'écran (mss). Rien d'autre : ni la mémoire du
jeu, ni son réseau, ni ses fichiers. Si Valorant n'est pas au premier plan (alt-tab), on voit
autre chose à cet endroit : le moteur comprend que la minimap n'est plus là.
"""

import ctypes
import glob
import re
import sys
from pathlib import Path

import cv2
import mss
import numpy as np

from logiciel import minimap


class _Fenetres:
    """Trouve la fenêtre de Valorant et la place de son contenu à l'écran (Windows)."""

    def __init__(self):
        from ctypes import wintypes as wt
        self.wt = wt
        self.user32 = ctypes.windll.user32
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)   # vraies tailles en pixels
        except (AttributeError, OSError):
            try:
                self.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass
        self.user32.GetClientRect.argtypes = [wt.HWND, ctypes.c_void_p]
        self.user32.ClientToScreen.argtypes = [wt.HWND, ctypes.c_void_p]
        self.user32.IsIconic.argtypes = self.user32.IsWindow.argtypes = [wt.HWND]
        self.fenetre = None

    def chercher(self):
        wt, trouvees = self.wt, []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def enumerer(hwnd, _):
            classe = ctypes.create_unicode_buffer(256)
            self.user32.GetClassNameW(hwnd, classe, 256)
            n = self.user32.GetWindowTextLengthW(hwnd)
            texte = ctypes.create_unicode_buffer(n + 1)
            self.user32.GetWindowTextW(hwnd, texte, n + 1)
            if "valorant" in texte.value.lower() and "UnrealWindow" in classe.value:
                trouvees.append(hwnd)
            return True

        self.user32.EnumWindows(enumerer, 0)
        return trouvees[0] if trouvees else None

    def rectangle(self):
        """(gauche, haut, largeur, hauteur) du contenu de la fenêtre Valorant, ou None."""
        if self.fenetre is None or not self.user32.IsWindow(self.fenetre):
            self.fenetre = self.chercher()
        if self.fenetre is None or self.user32.IsIconic(self.fenetre):
            return None
        rect, point = self.wt.RECT(), self.wt.POINT(0, 0)
        self.user32.GetClientRect(self.fenetre, ctypes.byref(rect))
        self.user32.ClientToScreen(self.fenetre, ctypes.byref(point))
        l, h = rect.right - rect.left, rect.bottom - rect.top
        return (point.x, point.y, l, h) if l > 0 and h > 0 else None


class CaptureCoin:
    """coin() -> (image normalisée du coin de la minimap, message) ; image None si rien à capturer."""

    def __init__(self):
        self.sct = None
        self.fenetres = _Fenetres() if sys.platform == "win32" else None

    def coin(self):
        if self.sct is None:
            self.sct = mss.mss()     # créé dans le fil de capture (mss n'aime pas changer de fil)
        rect = self.fenetres.rectangle() if self.fenetres else None
        if rect is None:
            return None, "Valorant n'est pas lancé (ou est réduit)."
        gauche, haut, largeur, hauteur = rect
        x, y, l, h = minimap.zone_coin(largeur, hauteur)
        brut = np.array(self.sct.grab({"left": gauche + x, "top": haut + y, "width": l, "height": h}))
        image = cv2.cvtColor(brut, cv2.COLOR_BGRA2BGR)
        return minimap.normaliser(image, min(hauteur, round(largeur * 9 / 16))), ""


class CaptureImages:
    """Pour les tests : rejoue des captures d'écran enregistrées (une par appel, en boucle)."""

    def __init__(self, dossier):
        def numero(f):
            m = re.search(r"\((\d+)\)", Path(f).name)
            return int(m.group(1)) if m else 0
        self.fichiers = sorted(glob.glob(str(Path(dossier) / "*.png")) + glob.glob(str(Path(dossier) / "*.jpg")), key=numero)
        self.i = 0

    def coin(self):
        if not self.fichiers:
            return None, "Aucune image de test."
        f = self.fichiers[self.i % len(self.fichiers)]
        self.i += 1
        im = cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR)
        x, y, l, h = minimap.zone_coin(im.shape[1], im.shape[0])
        return minimap.normaliser(im[y:y + h, x:x + l], min(im.shape[0], round(im.shape[1] * 9 / 16))), ""
