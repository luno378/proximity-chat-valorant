"""Savoir QUI est chaque icône, d'une capture à l'autre.

Les icônes détectées n'ont pas de nom. Au début, l'observateur clique sur chaque icône pour
lui attribuer un joueur ; ensuite, à chaque capture, chaque joueur nommé est relié à
l'icône la plus proche de sa dernière position (et de la même couleur d'équipe).

Les joueurs se déplacent peu entre deux captures (quelques % de la carte à 2-5 captures/s),
donc "la plus proche" suffit tant que deux joueurs ne se croisent pas exactement.
"""

import math
from dataclasses import dataclass

DEPLACEMENT_MAX = 0.08   # au-delà (fraction de carte entre 2 captures), ce n'est pas le même joueur
MEME_ICONE = 0.01       # deux positions plus proches que ça = la même icône
OUBLI = 15               # captures sans le voir avant de considérer sa position comme inconnue


@dataclass
class Piste:
    nom: str
    nx: float
    ny: float
    couleur: str
    absences: int = 0
    direction: float | None = None   # où il regarde (degrés), la dernière fois qu'on l'a vu


class Suivi:
    def __init__(self, deplacement_max: float = DEPLACEMENT_MAX, oubli: int = OUBLI):
        self.deplacement_max, self.oubli = deplacement_max, oubli
        self.pistes: dict[str, Piste] = {}
        self.sans_nom: list = []   # détections de la dernière capture non attribuées

    def attribuer(self, nom: str, detection) -> None:
        """L'observateur dit : "cette icône, c'est `nom`". Remplace une attribution précédente.

        Si un autre joueur était déjà sur cette icône, il perd son nom (une icône = un joueur).
        """
        for autre in [p for p in self.pistes.values() if p.nom != nom
                      and math.hypot(p.nx - detection.nx, p.ny - detection.ny) < MEME_ICONE]:
            del self.pistes[autre.nom]
        self.pistes[nom] = Piste(nom, detection.nx, detection.ny, detection.couleur)

    def retirer(self, nom: str) -> None:
        self.pistes.pop(nom, None)

    def mettre_a_jour(self, detections: list) -> dict:
        """Relie les détections aux joueurs. Renvoie {nom: (nx, ny)} des joueurs vus maintenant."""
        # Toutes les paires (joueur, détection) possibles, de la plus proche à la plus lointaine
        paires = []
        for piste in self.pistes.values():
            for i, d in enumerate(detections):
                if piste.couleur not in ("inconnue", d.couleur) and d.couleur != "inconnue":
                    continue  # un rouge ne devient pas cyan
                distance = math.hypot(d.nx - piste.nx, d.ny - piste.ny)
                # Un joueur pas vu depuis longtemps a pu aller plus loin
                limite = self.deplacement_max * (1 + piste.absences)
                if distance <= limite:
                    paires.append((distance, piste.nom, i))
        paires.sort()

        vus, prises = {}, set()
        for _, nom, i in paires:   # attribution gloutonne : les plus proches d'abord
            if nom in vus or i in prises:
                continue
            d = detections[i]
            piste = self.pistes[nom]
            piste.nx, piste.ny, piste.absences = d.nx, d.ny, 0
            if d.couleur != "inconnue":
                piste.couleur = d.couleur
            if getattr(d, "direction", None) is not None:
                piste.direction = d.direction
            vus[nom] = (d.nx, d.ny)
            prises.add(i)

        for nom, piste in self.pistes.items():
            if nom not in vus:
                piste.absences += 1
        self.sans_nom = [d for i, d in enumerate(detections) if i not in prises]
        return vus

    def directions(self) -> dict:
        """{nom: degrés} : où regarde chaque joueur vu récemment (si on le sait)."""
        return {p.nom: p.direction for p in self.pistes.values()
                if p.direction is not None and p.absences <= self.oubli}

    def positions_connues(self) -> dict:
        """Joueurs vus récemment (on garde leur dernière position quelques captures)."""
        return {p.nom: (p.nx, p.ny) for p in self.pistes.values() if p.absences <= self.oubli}
