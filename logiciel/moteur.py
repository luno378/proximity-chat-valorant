"""Moteur de position du logiciel joueur.

À chaque capture (environ 4 par seconde), on lui donne le disque de minimap passé par
`sol_signe` (voir recalage.py). Il répond par un état et une position en mètres.

États :
  "cherche"  pas encore de position (démarrage, ou après « loin »)
  "ok"       position fiable
  "douteux"  la carte est vue mais l'endroit est incertain : on garde l'ancienne position
  "fige"     la carte n'est plus vue (menu, alt-tab...) : ancienne position gardée FIGE secondes
  "loin"     carte perdue depuis trop longtemps : le joueur est mis « loin de tout »

Règles :
  - Suivi : on cherche d'abord près de la dernière position (un joueur court à ~6,75 m/s),
    c'est rapide et ça évite de confondre deux endroits qui se ressemblent.
  - Sinon, recherche sur toute la carte, acceptée seulement si elle est sûre (grande marge).
  - Un saut (nouvelle manche, téléportation) doit être confirmé sur CONFIRMER_SAUT
    captures au même endroit avant d'être accepté : une erreur isolée ne fait pas sauter.
"""

import time
from dataclasses import dataclass

from logiciel.recalage import Recaleur, angles_complets

VITESSE_MAX = 7.0         # m/s : course (~6,75 m/s) avec un peu de marge
RAYON_SUIVI_MIN = 4.0     # m : rayon de recherche minimal autour de la dernière position
RAYON_SUIVI_MAX = 10.0    # m : au-delà, ce n'est plus du suivi (la recherche complète prend le relais)
SCORE_SUIVI = 0.60        # en dessous, le suivi a échoué (carte cachée, ou on a bougé trop vite)
SCORE_GLOBAL = 0.55       # recherche sur toute la carte : ressemblance minimale...
MARGE_SURE = 0.10         # ... et marge minimale (sinon deux endroits se ressemblent)
ECART_SAUT = 0.05         # un endroit lointain doit battre le suivi d'au moins ça pour proposer un saut
PART_SOL_MIN = 0.08       # part minimale de sol dans le disque (sinon : pas la minimap)
CONFIRMER_SAUT = 2        # captures concordantes pour accepter un saut
SAUT_MEME_ENDROIT = 3.0   # m : deux résultats à moins de 3 m = « le même endroit »
FIGE = 3.0                # s : position gardée après la perte de la carte
GLOBAL_ROTATION = 2.0     # s : minimap qui tourne : recherche complète (lente) au plus toutes les 2 s
ETENDUE_ANGLE = 6.0       # degrés : rotation possible entre deux captures (minimap qui tourne)


@dataclass
class Resultat:
    etat: str
    x: float | None = None        # mètres depuis le bord gauche de la carte
    y: float | None = None        # mètres depuis le bord haut
    angle: float = 0.0
    score: float = 0.0
    marge: float = 0.0
    message: str = ""


class MoteurPosition:
    def __init__(self, recaleur: Recaleur, metres_par_px: float, rotation: bool = False,
                 horloge=time.monotonic):
        """metres_par_px : taille d'un pixel de la référence, en mètres.
        rotation : la minimap tourne avec la caméra (angle inconnu)."""
        self.rec = recaleur
        self.mpp = metres_par_px
        self.rotation = rotation
        self.horloge = horloge
        self.position = None      # dernière position fiable (pixels de référence)
        self.angle = 0.0
        self.t_ok = None          # heure de la dernière position fiable
        self.candidat = None      # (x, y, nombre de confirmations) : saut en attente
        self.t_global = -1e9      # heure de la dernière recherche complète

    # --- recherches ---------------------------------------------------------------

    def _angles_suivi(self):
        if not self.rotation:
            return (0.0,)
        return tuple(self.angle + d for d in range(-int(ETENDUE_ANGLE), int(ETENDUE_ANGLE) + 1))

    def _suivre(self, disque, t):
        rayon_m = min(RAYON_SUIVI_MAX, max(RAYON_SUIVI_MIN, VITESSE_MAX * (t - self.t_ok) + 1.0))
        return self.rec.recaler(disque, self._angles_suivi(), autour=self.position,
                                rayon=rayon_m / self.mpp)

    def _chercher_partout(self, disque):
        if not self.rotation:
            return self.rec.recaler(disque, (0.0,))
        r = self.rec.recaler(disque, angles_complets(5.0))
        fin = self.rec.recaler(disque, tuple(r["angle"] + d for d in range(-4, 5)))
        return fin if fin["score"] >= r["score"] else r

    # --- une capture --------------------------------------------------------------

    def part_de_sol(self, disque) -> float:
        """Part du disque (hors centre) qui montre du sol de carte."""
        utile = self.rec.poids > 0
        return float((disque[utile] > 0).mean())

    def traiter(self, disque, t: float | None = None) -> Resultat:
        t = self.horloge() if t is None else t

        # 0. Pas (assez) de sol : ce n'est pas la minimap (menu, chargement, alt-tab).
        #    Sans ce contrôle, un écran vide « ressemblerait » au vide autour de la carte.
        if self.part_de_sol(disque) < PART_SOL_MIN:
            return self._sans_position(t, "fige", None, "minimap non détectée")

        # 1. Suivi près de la dernière position
        suivi = self._suivre(disque, t) if self.position is not None else None
        bon_suivi = suivi is not None and suivi["score"] >= SCORE_SUIVI

        # 2. Recherche sur toute la carte : à chaque capture en orientation fixe (quelques ms),
        #    toutes les GLOBAL_ROTATION secondes si la minimap tourne (plus lent), ou si le suivi échoue
        partout = None
        if not self.rotation or not bon_suivi or t - self.t_global >= GLOBAL_ROTATION:
            self.t_global = t
            partout = self._chercher_partout(disque)
        sur = (partout is not None and partout["score"] >= SCORE_GLOBAL
               and partout["marge"] >= MARGE_SURE)

        if bon_suivi:
            # Le suivi peut s'accrocher à un endroit voisin qui ressemble (après une
            # réapparition) : s'il est nettement battu par un endroit sûr ailleurs, c'est un saut
            if sur and self._distance(partout, suivi) > SAUT_MEME_ENDROIT \
                    and partout["score"] > suivi["score"] + ECART_SAUT:
                return self._saut(partout, t)
            return self._accepter(suivi, t, "ok")
        if sur:
            if self.position is None:
                return self._accepter(partout, t, "ok", "position trouvée")
            if self._distance(partout, {"x": self.position[0], "y": self.position[1]}) <= SAUT_MEME_ENDROIT:
                return self._accepter(partout, t, "ok")
            return self._saut(partout, t)
        if partout is not None and partout["score"] >= SCORE_GLOBAL:
            return self._sans_position(t, "douteux", partout, "plusieurs endroits se ressemblent")
        return self._sans_position(t, "douteux", partout or suivi, "position incertaine")

    def _distance(self, a, b) -> float:
        return ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5 * self.mpp

    def _accepter(self, r, t, etat, message=""):
        self.position = (r["x"], r["y"])
        self.angle = r["angle"]
        self.t_ok = t
        self.candidat = None
        return Resultat(etat, r["x"] * self.mpp, r["y"] * self.mpp, r["angle"], r["score"],
                        r["marge"], message)

    def _saut(self, r, t):
        """Résultat sûr mais loin de l'ancienne position : on attend une confirmation."""
        if self.candidat is not None:
            cx, cy, n = self.candidat
            if ((r["x"] - cx) ** 2 + (r["y"] - cy) ** 2) ** 0.5 * self.mpp <= SAUT_MEME_ENDROIT:
                if n + 1 >= CONFIRMER_SAUT:
                    return self._accepter(r, t, "ok", "nouvelle position (saut confirmé)")
                self.candidat = (r["x"], r["y"], n + 1)
                return self._sans_position(t, "douteux", r, "saut à confirmer", garder_candidat=True)
        self.candidat = (r["x"], r["y"], 1)
        if CONFIRMER_SAUT <= 1:
            return self._accepter(r, t, "ok", "nouvelle position (saut)")
        return self._sans_position(t, "douteux", r, "saut à confirmer", garder_candidat=True)

    def _sans_position(self, t, etat, r, message, garder_candidat=False):
        if not garder_candidat:
            self.candidat = None
        score = r["score"] if r else 0.0
        marge = r["marge"] if r else 0.0
        if self.position is None:
            return Resultat("cherche", score=score, marge=marge, message=message)
        if t - self.t_ok > FIGE:
            # Trop longtemps sans carte fiable : loin de tout, et la prochaine position
            # trouvée sera acceptée sans confirmation de saut
            self.position = None
            return Resultat("loin", score=score, marge=marge, message=message)
        x, y = self.position
        return Resultat(etat, x * self.mpp, y * self.mpp, self.angle, score, marge, message)
