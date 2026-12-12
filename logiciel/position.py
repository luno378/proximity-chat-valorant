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
CONFIRMER_SAUT = 3           # captures concordantes pour accepter un saut (téléportation, manche)
FIGE = 3.0                   # s : position gardée quand la minimap est là mais pas notre icône (mort ?)
FIGE_CACHEE = 45.0           # s : position gardée quand la minimap est CACHÉE (menu d'achat ouvert pendant
                             #     la phase d'achat, carte M, alt-tab) : on n'a pas bougé pour autant
ESSAI_CALAGE = 1.5           # s entre deux essais de calage (un essai = ~2 s de calcul sur 13 cartes)
CAPTURES_CALAGE = 6          # captures moyennées pour caler la carte
RECALER_APRES = 6.0          # s de minimap « pas à sa place » avant de recaler (autre carte...)
RAYON_VERROUILLE_APRES = 4   # détections au même rayon avant de ne plus chercher que celui-là
SCORE_COEQUIPIER = 0.30      # anneau cyan d'un coéquipier (voir masque_cyan)
COLLE = 1.2                  # × rayon de l'icône : un coéquipier plus près que ça nous cache
DEBUT_COLLE = 0.6            # s : il doit nous recouvrir AU MOMENT où notre anneau disparaît
SUIVI_POTE_MAX = 15.0        # s au plus à suivre un coéquipier sans revoir notre propre anneau
SCORE_LOCAL = 0.22           # icône près de notre dernière place : exigence modérée (on sait où chercher)
COUVERTURE_LOCALE = 0.40     # part du tour de l'anneau visible (un coéquipier peut en cacher un bout)
COUVERTURE_SURE = 0.60       # icône loin de notre dernière place : anneau presque complet exigé
CONFIRMER_DEPART = 2         # images concordantes pour une première position
SCORE_NET = 0.45             # icône si nette qu'elle n'a pas besoin de confirmation (1re position)
LISSAGE = 0.6                # poids de la nouvelle mesure (lissage léger des petits tremblements)
LISSAGE_MAX = 0.6            # m : au-delà, pas de lissage (vrai déplacement : on ne veut pas de retard)
SUIVI_MAX = 2.0              # s : au-delà, « près de la dernière place » ne veut plus rien dire : recherche sûre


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
    suit_pote: bool = False              # notre anneau est caché par un coéquipier collé : on suit le sien
    t_debut_pote: float = -1e9           # depuis quand on suit l'icône d'un coéquipier
    lisse: tuple | None = None           # dernière position lissée (m)
    recentes: deque = field(default_factory=lambda: deque(maxlen=CAPTURES_CALAGE))
    pas_a_sa_place_depuis: float | None = None
    t_essai: float = -1e9                # dernier essai de calage
    _verrou: threading.Lock = field(default_factory=threading.Lock)

    def oublier_calage(self):
        self.calage = None
        self.recentes.clear()
        self.rayon = None
        self.rayons_vus.clear()
        self.ecran = None
        self.suit_pote = False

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
        if self.recentes and self.recentes[-1].shape != signee.shape:
            self.recentes.clear()                 # taille de l'image changée (résolution, fenêtre)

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
            if not minimap.calage_sur(calage):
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
                if minimap.calage_sur(nouveau) and nouveau.visibilite(signee) >= minimap.SCORE_VISIBLE:
                    self.calage, self.rayon, self.ecran = nouveau, None, None
                    self.rayons_vus.clear()
                    self.pas_a_sa_place_depuis = None
                    vis = nouveau.visibilite(signee)
            if vis < minimap.SCORE_VISIBLE:
                return self._sans_position(t, "fige", "minimap non détectée", vis)
        self.pas_a_sa_place_depuis = None

        # 3. Son icône : d'abord près de là où on était (on ne peut pas aller plus vite que la course),
        #    puis, si on ne l'y trouve pas, sur toute la carte, mais avec des exigences plus fortes.
        sol = self.calage.sol_ecran
        jaune = minimap.masque_jaune(coin)
        rayons = (self.rayon,) if self.rayon is not None else minimap.RAYONS
        candidats = minimap.candidats_icone(coin, rayons, sol, jaune)
        px_par_m = self._px_par_m()
        icone = None
        if self.ecran is not None and self.position is not None:
            ex, ey, _ = self.ecran
            portee = 1.5 * self.ecran[2] + VITESSE_MAX * min(t - self.t_ok, SUIVI_MAX) * px_par_m
            proches = [c for c in candidats if np.hypot(c[0] - ex, c[1] - ey) <= portee
                       and c[2] >= SCORE_LOCAL and c[4] >= COUVERTURE_LOCALE]
            if proches:
                icone = max(proches, key=lambda c: c[2] * (0.5 + 0.5 * c[4]))
        if icone is not None:
            self.suit_pote = False
            return self._accepter(icone, t, vis, "")

        sures = [c for c in candidats if c[2] >= minimap.SCORE_ICONE and c[4] >= COUVERTURE_SURE]
        if sures:
            c = sures[0]
            ailleurs = [d for d in candidats[1:] if np.hypot(d[0] - c[0], d[1] - c[1]) > 3 * c[3]]
            if ailleurs and ailleurs[0][2] > 0.8 * c[2]:
                # deux endroits se ressemblent autant : on ne choisit pas au hasard
                return self._sans_position(t, "douteux", "deux icônes possibles", vis, c[2])
            mx, my = self.calage.en_metres(c[0], c[1])
            if self.position is None:
                # pas de position (début de partie, après « loin ») : une icône très nette et sans
                # rivale suffit ; sinon 2 images concordantes
                besoin = 1 if c[2] >= SCORE_NET and c[4] >= 0.85 else CONFIRMER_DEPART
            else:
                besoin = CONFIRMER_SAUT
            if self.candidat and np.hypot(mx - self.candidat[0], my - self.candidat[1]) <= SAUT_TOLERE:
                n = self.candidat[2] + 1
            else:
                n = 1
            self.candidat = (mx, my, n)
            if n >= besoin:
                self.suit_pote = False
                return self._accepter(c, t, vis, "nouvelle position" if self.position is not None else "")
            r = self._sans_position(t, "douteux", "position à confirmer", vis, c[2], garder_candidat=True)
            r.icone_ecran = (c[0], c[1], c[3])
            return r

        sous = self._sous_un_coequipier(coin, t, vis)
        if sous is not None:
            return sous
        meilleur = candidats[0][2] if candidats else 0.0
        return self._sans_position(t, "douteux", "icône introuvable (mort ? caché ?)", vis, meilleur)

    def _px_par_m(self) -> float:
        return 1.0 / (self.calage.carte.metres_par_px / self.calage.echelle)

    def _accepter(self, c, t, vis, message):
        x, y, score, rayon, _ = c
        if self.rayon is None:
            self.rayons_vus.append(rayon)
            if len(self.rayons_vus) >= RAYON_VERROUILLE_APRES and len(set(self.rayons_vus[-RAYON_VERROUILLE_APRES:])) == 1:
                self.rayon = rayon
        mx, my = self.calage.en_metres(x, y)
        # Lissage léger : une petite hésitation d'un pixel ne doit pas faire varier le son
        if self.lisse is not None and self.t_ok is not None and t - self.t_ok <= 1.0 \
                and np.hypot(mx - self.lisse[0], my - self.lisse[1]) <= LISSAGE_MAX:
            mx, my = LISSAGE * mx + (1 - LISSAGE) * self.lisse[0], LISSAGE * my + (1 - LISSAGE) * self.lisse[1]
        self.lisse = (mx, my)
        self.position, self.t_ok, self.candidat, self.ecran = (mx, my), t, None, (x, y, rayon)
        return Resultat("ok", mx, my, self.calage.carte.nom, message, score, vis, (x, y, rayon))

    def _sous_un_coequipier(self, coin, t, vis):
        """Notre anneau a disparu : un coéquipier se tient-il SUR nous ? Seulement si son icône
        recouvre notre dernière place, et seulement juste après qu'on a perdu notre anneau (sinon
        un coéquipier qui passe près de notre corps nous « emporterait » : fausse proximité).
        Ensuite on suit son icône pas à pas, tant qu'elle reste collée à notre trajet."""
        if self.position is None or self.ecran is None:
            return None
        ex, ey, rayon = self.ecran
        if not self.suit_pote and t - self.t_ok > DEBUT_COLLE:
            return None
        portee = COLLE * rayon + (VITESSE_MAX * (t - self.t_ok) * self._px_par_m() if self.suit_pote else 0.0)
        h, l = coin.shape[:2]
        pres = np.zeros((h, l), np.uint8)
        cv2.circle(pres, (int(round(ex)), int(round(ey))), max(1, int(round(portee))), 1, -1)
        if self.calage.sol_ecran is not None and self.calage.sol_ecran.shape == pres.shape:
            pres &= self.calage.sol_ecran
        cyan = minimap.masque_cyan(coin)
        x, y, score, _ = minimap.trouver_icone(coin, rayon, pres, cyan)
        if score < SCORE_COEQUIPIER or minimap.couverture_anneau(cyan, x, y, rayon) < COUVERTURE_LOCALE:
            self.suit_pote = False
            return None
        # Mort pendant qu'il était sur nous, puis il part : on le suivrait à tort. On ne le suit donc
        # pas plus de SUIVI_POTE_MAX secondes sans revoir notre propre anneau.
        if not self.suit_pote:
            self.t_debut_pote = t
        elif t - self.t_debut_pote > SUIVI_POTE_MAX:
            self.suit_pote = False
            return None
        self.suit_pote = True
        mx, my = self.calage.en_metres(x, y)
        self.position, self.t_ok, self.candidat, self.ecran = (mx, my), t, None, (x, y, rayon)
        self.lisse = (mx, my)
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
