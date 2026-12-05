"""Donner sa position à Mumble (plugin "Link"), pour le son positionnel.

Mumble lit 50 fois par seconde une zone de mémoire partagée appelée "MumbleLink".
On y écrit la position du joueur (en mètres) ; Mumble envoie cette position avec la voix,
et chaque auditeur entend les autres plus ou moins fort selon la distance.

Format officiel : https://www.mumble.info/documentation/developer/positional-audio/link-plugin/
  - repère "main gauche" : X vers la droite, Y vers le haut, Z vers l'avant ; 1 unité = 1 mètre
  - deux joueurs ne s'entendent en positionnel que si leur "context" est identique

Fonctionne sous Windows (c'est là que tourne Mumble chez les joueurs).
"""

import ctypes
import mmap
import sys

NOM_MEMOIRE = "MumbleLink"
NOM_JEU = "Valorant proximite"

# Taille de la carte en mètres, pour convertir les positions normalisées (0 à 1).
# Les maps de Valorant font environ 100 à 150 m de large ; 120 m est une base raisonnable.
TAILLE_CARTE_M = 120.0

# Position "loin de tout" : pour un joueur qu'on ne voit pas (mort, hors détection...).
# On ne met PAS (0, 0, 0) : pour Mumble ça veut dire "pas de position", et le joueur
# serait alors entendu par tout le monde à plein volume.
POSITION_LOIN = (0.0, -10000.0, 0.0)
# Mais pas le MÊME point pour tout le monde : deux joueurs « loin » au même endroit
# s'entendraient à plein volume (morts entre eux, mode Silence). Chacun a son point,
# à plus de 50 m des autres.
ESPACEMENT_LOIN = 50.0


def position_loin(nom: str) -> tuple[float, float, float]:
    """Point « loin de tout » propre à ce joueur (toujours le même pour un nom donné)."""
    import zlib
    from proximite.reseau import nom_normalise
    k = zlib.crc32(nom_normalise(nom).encode("utf-8")) % 10000
    return (k * ESPACEMENT_LOIN, POSITION_LOIN[1], 0.0)


def est_loin(position) -> bool:
    return position is not None and position[1] <= POSITION_LOIN[1] / 2


class LinkedMem(ctypes.Structure):
    # Exactement la structure C de la documentation (wchar_t = 2 octets sous Windows)
    _fields_ = [
        ("uiVersion", ctypes.c_uint32),
        ("uiTick", ctypes.c_uint32),
        ("fAvatarPosition", ctypes.c_float * 3),
        ("fAvatarFront", ctypes.c_float * 3),
        ("fAvatarTop", ctypes.c_float * 3),
        ("name", ctypes.c_wchar * 256),
        ("fCameraPosition", ctypes.c_float * 3),
        ("fCameraFront", ctypes.c_float * 3),
        ("fCameraTop", ctypes.c_float * 3),
        ("identity", ctypes.c_wchar * 256),
        ("context_len", ctypes.c_uint32),
        ("context", ctypes.c_ubyte * 256),
        ("description", ctypes.c_wchar * 2048),
    ]


def vers_metres(nx: float, ny: float, taille: float = TAILLE_CARTE_M) -> tuple[float, float, float]:
    """Position normalisée sur la minimap -> (x, y, z) en mètres pour Mumble.

    Sur la minimap, y augmente vers le BAS ; dans Mumble, z augmente vers l'avant (le "nord"
    de la carte). Le joueur est au niveau du sol (y = 0) : la hauteur n'est pas connue.
    """
    return (nx * taille, 0.0, (1.0 - ny) * taille)


class MumbleLink:
    """Écrit la position d'un joueur dans la mémoire partagée de Mumble."""

    def __init__(self, identite: str, contexte: str, nom_memoire: str = NOM_MEMOIRE):
        if sys.platform != "win32":
            raise SystemExit("MumbleLink : prévu pour Windows (là où Mumble tourne chez les joueurs).")
        if len(identite) >= 256:
            raise ValueError("L'identité doit faire moins de 256 caractères.")
        contexte_octets = contexte.encode("utf-8")
        if len(contexte_octets) > 256:
            raise ValueError("Le contexte doit faire au plus 256 octets.")
        # Ouvre la zone créée par Mumble (ou la crée si Mumble n'est pas encore lancé :
        # Mumble l'ouvrira à son démarrage, même nom).
        self.memoire = mmap.mmap(-1, ctypes.sizeof(LinkedMem), tagname=nom_memoire)
        self.lien = LinkedMem.from_buffer(self.memoire)
        self.identite, self.contexte = identite, contexte_octets
        self._remplir_infos()

    def _remplir_infos(self):
        lien = self.lien
        lien.name = NOM_JEU
        lien.description = "Proximity chat Valorant (positions lues sur la minimap)."
        lien.identity = self.identite
        lien.context_len = len(self.contexte)
        ctypes.memmove(lien.context, self.contexte, len(self.contexte))
        lien.uiVersion = 2

    def ecrire(self, position_m: tuple[float, float, float],
               devant: tuple[float, float, float] = (0.0, 0.0, 1.0)) -> None:
        """Met à jour la position (en mètres). À appeler souvent (Mumble lit 50x/s).

        devant : direction du regard. On ne la connaît pas : par défaut, le "nord" de la
        carte. (Mumble s'en sert pour placer les voix à gauche ou à droite.)
        """
        lien = self.lien
        if lien.uiVersion != 2:  # Mumble a pu réinitialiser la zone à son lancement
            self._remplir_infos()
        haut = (0.0, 1.0, 0.0)
        for champ, valeur in (("fAvatarPosition", position_m), ("fAvatarFront", devant),
                              ("fAvatarTop", haut), ("fCameraPosition", position_m),
                              ("fCameraFront", devant), ("fCameraTop", haut)):
            tableau = getattr(lien, champ)
            tableau[0], tableau[1], tableau[2] = valeur
        lien.uiTick = (lien.uiTick + 1) & 0xFFFFFFFF

    def fermer(self) -> None:
        """Signale à Mumble qu'on ne joue plus (plus de position), puis libère la mémoire."""
        try:
            self.lien.uiVersion = 0
            self.lien.uiTick = (self.lien.uiTick + 1) & 0xFFFFFFFF
        finally:
            del self.lien
            self.memoire.close()
