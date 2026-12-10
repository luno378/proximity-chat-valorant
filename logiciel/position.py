"""Moteur de position du logiciel joueur (minimap « carte entière fixe »).

À chaque capture du coin de l'écran (4 par seconde), il rend un état et une position en mètres.

États :
  "cherche"  pas encore de position (carte pas encore reconnue, ou après « loin »)
  "ok"       position fiable (son icône trouvée sur la minimap)
  "douteux"  minimap vue mais icône pas trouvée, ou saut à confirmer : on garde l'ancienne position

Joueurs collés : l'icône d'un coéquipier est dessinée par-dessus la nôtre et cache notre anneau
jaune. Si notre anneau disparaît là où se trouve une icône de coéquipier (cyan), on est dessous :
on suit cette icône (même endroit, à un mètre près) au lieu de se croire perdu.
  "fige"     minimap plus visible (menu, carte M, alt-tab) : ancienne position gardée FIGE secondes
  "loin"     rien de fiable depuis trop longtemps : le joueur est mis « loin de tout »
"""

import threading
from collections import deque
from dataclasses import dataclass, field

import cv2
import numpy as np

from logiciel import minimap

VITESSE_MAX = 7.0            # m/s : course (~6,75 m/s) avec un peu de marge
SAUT_TOLERE = 3.0            # m : en plus du déplacement possible
CONFIRMER_SAUT = 2           # captures concordantes pour accepter un saut (téléportation, manche)
FIGE = 3.0                   # s : position gardée quand la minimap est là mais pas notre icône (mort ?)
FIGE_CACHEE = 45.0           # s : position gardée quand la minimap est CACHÉE (menu d'achat ouvert pendant
                             #     la phase d'achat, carte M, alt-tab) : on n'a pas bougé pour autant
ESSAI_CALAGE = 1.5           # s entre deux essais de calage (un essai = ~2 s de calcul sur 13 cartes)
CAPTURES_CALAGE = 6          # captures moyennées pour caler la carte
RECALER_APRES = 6.0          # s de minimap « pas à sa place » avant de recaler (autre carte...)
RAYON_VERROUILLE_APRES = 4   # détections au même rayon avant de ne plus chercher que celui-là
SCORE_COEQUIPIER = 0.30      # anneau cyan d'un coéquipier (voir masque_cyan)
COLLE = 1.5                  # × rayon de l'icône : un coéquipier plus près que ça nous cache


@dataclass
class Resultat:
    etat: str
    x: float | None = None
    y: float | None = None
    carte: str = ""
    message: str = ""
    score_icone: float = 0.0
    visibilite: float = 0.0
    icone_ecran: tuple | None = None     # (x, y, rayon) dans l'image normalisée, pour l'aperçu


@dataclass
class MoteurIcone:
    cartes: list
    calage: minimap.Calage | None = None
    position: tuple | None = None        # dernière position fiable (m)
    t_ok: float | None = None
    candidat: tuple | None = None        # (x, y, n) saut en attente
    rayon: float | None = None
    rayons_vus: list = field(default_factory=list)
    ecran: tuple | None = None           # (x, y, rayon) de notre icône à la dernière position fiable
    recentes: deque = field(default_factory=lambda: deque(maxlen=CAPTURES_CALAGE))
    pas_a_sa_place_depuis: float | None = None
    t_essai: float = -1e9                # dernier essai de calage
    _verrou: threading.Lock = field(default_factory=threading.Lock)

    def oublier_calage(self):
        self.calage = None
        self.recentes.clear()
        self.rayon = None
        self.rayons_vus.clear()

    def traiter(self, coin_normalise: np.ndarray, t: float) -> Resultat:
        with self._verrou:
            return self._traiter(coin_normalise, t)

    def absent(self, t: float, message: str, etat: str = "fige") -> Resultat:
        """Rien à capturer (jeu fermé, réduit...) ou logiciel en pause."""
        with self._verrou:
            if etat == "loin":
                self.position = None
            return self._sans_position(t, etat, message, 0.0)

    def _traiter(self, coin, t):
        signee = minimap.signer(coin)

        # 1. Carte pas encore calée : on accumule quelques captures puis on cale
        if self.calage is None or self.calage.taille != (coin.shape[1], coin.shape[0]):
            if (signee > 0).mean() < 0.03:       # pas de sol gris du tout : menu, bureau...
                self.recentes.clear()
                return self._sans_position(t, "fige", "minimap non détectée", 0.0)
            self.recentes.append(signee)
            if len(self.recentes) < min(3, CAPTURES_CALAGE) or t - self.t_essai < ESSAI_CALAGE:
                return self._sans_position(t, "cherche", "recherche de la carte…", 0.0)
            self.t_essai = t
            calage = minimap.caler(list(self.recentes)[-3:], self.cartes)
            if calage is None or calage.score < minimap.SCORE_CALAGE:
                proche = f" (la plus proche : {calage.carte.nom}, {calage.score:.2f})" if calage else ""
                return self._sans_position(t, "cherche", "carte non reconnue" + proche, calage.score if calage else 0.0)
            self.calage = calage
            self.pas_a_sa_place_depuis = None

        # 2. La minimap est-elle affichée, à sa place ?
        vis = self.calage.visibilite(signee)
        if vis < minimap.SCORE_VISIBLE:
            if self.pas_a_sa_place_depuis is None:
                self.pas_a_sa_place_depuis = t
                self.recentes.clear()
            if (signee > 0).mean() > 0.05:
                self.recentes.append(signee)
            if (t - self.pas_a_sa_place_depuis > RECALER_APRES and len(self.recentes) >= 3
                    and t - self.t_essai >= ESSAI_CALAGE):
                # Du sol, mais pas à la bonne place depuis un moment : autre carte, ou minimap retournée
                # (changement de camp à la mi-temps). On ne remplace l'ancien calage QUE si un nouveau
                # est sûr : un menu (achat, carte M) ne doit pas faire oublier la carte.
                self.t_essai = t
                nouveau = minimap.caler(list(self.recentes)[-3:], self.cartes)
                if nouveau is not None and nouveau.score >= minimap.SCORE_CALAGE \
                        and nouveau.visibilite(signee) >= minimap.SCORE_VISIBLE:
                    self.calage, self.rayon, self.ecran = nouveau, None, None
                    self.rayons_vus.clear()
                    self.pas_a_sa_place_depuis = None
                    vis = nouveau.visibilite(signee)
            if vis < minimap.SCORE_VISIBLE:
                return self._sans_position(t, "fige", "minimap non détectée", vis)
        self.pas_a_sa_place_depuis = None

        # 3. Son icône
        sol = self.calage.sol_ecran
        if self.rayon is None:
            x, y, score, second, rayon = minimap.trouver_icone_tous_rayons(coin, sol)
        else:
            x, y, score, second = minimap.trouver_icone(coin, self.rayon, sol)
            rayon = self.rayon
        if score < minimap.SCORE_ICONE:
            sous = self._sous_un_coequipier(coin, t, vis)
            if sous is not None:
                return sous
            return self._sans_position(t, "douteux", "icône introuvable (mort ? caché ?)", vis, score)
        if self.rayon is None:
            self.rayons_vus.append(rayon)
            if len(self.rayons_vus) >= RAYON_VERROUILLE_APRES and len(set(self.rayons_vus[-RAYON_VERROUILLE_APRES:])) == 1:
                self.rayon = rayon
        mx, my = self.calage.en_metres(x, y)
        icone = (x, y, rayon)

        # 4. Saut trop grand par rapport au temps écoulé ? Il faut le confirmer
        if self.position is not None:
            d = float(np.hypot(mx - self.position[0], my - self.position[1]))
            if d > VITESSE_MAX * (t - self.t_ok) + SAUT_TOLERE:
                if self.candidat and np.hypot(mx - self.candidat[0], my - self.candidat[1]) <= SAUT_TOLERE:
                    n = self.candidat[2] + 1
                else:
                    n = 1
                self.candidat = (mx, my, n)
                if n < CONFIRMER_SAUT:
                    r = self._sans_position(t, "douteux", "saut à confirmer", vis, score, garder_candidat=True)
                    r.icone_ecran = icone
                    return r
        self.position, self.t_ok, self.candidat, self.ecran = (mx, my), t, None, icone
        return Resultat("ok", mx, my, self.calage.carte.nom, "", score, vis, icone)

    def _sous_un_coequipier(self, coin, t, vis):
        """Notre anneau a disparu : un coéquipier se tient-il sur nous ? On cherche une icône cyan
        tout près de notre dernière place à l'écran (plus loin si on a eu le temps de bouger
        ensemble), et on prend sa place comme la nôtre."""
        if self.position is None or self.ecran is None or t - self.t_ok > FIGE:
            return None
        ex, ey, rayon = self.ecran
        px_par_m = 1.0 / (self.calage.carte.metres_par_px / self.calage.echelle)
        portee = COLLE * rayon + VITESSE_MAX * (t - self.t_ok) * px_par_m
        h, l = coin.shape[:2]
        pres = np.zeros((h, l), np.uint8)
        cv2.circle(pres, (int(round(ex)), int(round(ey))), int(round(portee)), 1, -1)
        if self.calage.sol_ecran is not None and self.calage.sol_ecran.shape == pres.shape:
            pres &= self.calage.sol_ecran
        x, y, score, _ = minimap.trouver_icone(coin, rayon, pres, minimap.masque_cyan(coin))
        if score < SCORE_COEQUIPIER:
            return None
        mx, my = self.calage.en_metres(x, y)
        self.position, self.t_ok, self.candidat, self.ecran = (mx, my), t, None, (x, y, rayon)
        return Resultat("ok", mx, my, self.calage.carte.nom, "sous l'icône d'un coéquipier", score,
                        vis, (x, y, rayon))

    def _sans_position(self, t, etat, message, vis, score=0.0, garder_candidat=False):
        if not garder_candidat:
            self.candidat = None
        nom = self.calage.carte.nom if self.calage else ""
        if self.position is None:
            return Resultat(etat if etat in ("fige", "loin") else "cherche", None, None, nom, message, score, vis)
        if t - self.t_ok > (FIGE_CACHEE if etat == "fige" else FIGE):
            self.position = None
            return Resultat("loin", None, None, nom, message, score, vis)
        return Resultat(etat, self.position[0], self.position[1], nom, message, score, vis)
