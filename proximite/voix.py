"""De la position des joueurs au son : qui entend qui, et à quel volume.

Rien ici ne dépend de Discord ni de la capture : on reçoit des positions normalisées
(0 à 1 sur la minimap) et on calcule
  - un volume par paire (écouteur, parleur), pour une solution qui sait régler le volume
    de chacun (application web, Mumble...) ;
  - des groupes de joueurs proches, pour une solution qui ne sait que déplacer les gens
    entre salons vocaux (bot Discord : il ne peut pas régler le volume d'un utilisateur).

Les distances sont en "unités de minimap" : 1.0 = toute la largeur de la carte.
"""

import math
from dataclasses import dataclass, field

# Réglages par défaut (à ajuster en jeu)
DISTANCE_PLEIN_VOLUME = 0.05   # plus près que ça : on s'entend parfaitement
DISTANCE_SILENCE = 0.20        # plus loin que ça : on ne s'entend plus
SEUIL_GROUPE = 0.12            # deux joueurs plus proches que ça sont dans le même groupe
MARGE_SORTIE = 0.25            # pour quitter un groupe, il faut s'éloigner de 25 % de plus


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def volume(d: float, plein: float = DISTANCE_PLEIN_VOLUME, silence: float = DISTANCE_SILENCE) -> float:
    """Volume de 0 à 1 selon la distance, avec une transition douce (pas de saut brutal)."""
    if silence <= plein:
        raise ValueError("La distance de silence doit être plus grande que celle de plein volume.")
    if d <= plein:
        return 1.0
    if d >= silence:
        return 0.0
    t = (d - plein) / (silence - plein)       # 0 -> 1
    return 0.5 * (1.0 + math.cos(math.pi * t))  # 1 -> 0, en douceur


def volumes(positions: dict, plein: float = DISTANCE_PLEIN_VOLUME,
            silence: float = DISTANCE_SILENCE) -> dict:
    """{(ecouteur, parleur): volume} pour toutes les paires de joueurs différents."""
    return {
        (ecouteur, parleur): volume(distance(positions[ecouteur], positions[parleur]), plein, silence)
        for ecouteur in positions for parleur in positions if ecouteur != parleur
    }


def groupes(positions: dict, seuil: float = SEUIL_GROUPE, liens_existants=frozenset(),
            seuil_sortie: float | None = None) -> list[set]:
    """Regroupe les joueurs proches (de proche en proche : si A~B et B~C, alors A, B, C ensemble).

    liens_existants / seuil_sortie : un lien déjà formé ne casse qu'au-delà de seuil_sortie
    (évite que deux joueurs à la limite changent de salon toutes les secondes).
    Renvoie une liste de groupes (ensembles de noms), du plus grand au plus petit.
    """
    seuil_sortie = seuil if seuil_sortie is None else seuil_sortie
    noms = sorted(positions)
    parent = {nom: nom for nom in noms}

    def racine(nom):
        while parent[nom] != nom:
            parent[nom] = parent[parent[nom]]
            nom = parent[nom]
        return nom

    for i, a in enumerate(noms):
        for b in noms[i + 1:]:
            limite = seuil_sortie if frozenset((a, b)) in liens_existants else seuil
            if distance(positions[a], positions[b]) < limite:
                parent[racine(a)] = racine(b)

    par_racine: dict = {}
    for nom in noms:
        par_racine.setdefault(racine(nom), set()).add(nom)
    return sorted(par_racine.values(), key=lambda g: (-len(g), sorted(g)))


@dataclass
class GroupesStables:
    """Groupes qui ne "clignotent" pas : on garde la mémoire des liens d'une mise à jour à l'autre."""

    seuil: float = SEUIL_GROUPE
    marge_sortie: float = MARGE_SORTIE
    liens: set = field(default_factory=set)

    def mettre_a_jour(self, positions: dict) -> list[set]:
        seuil_sortie = self.seuil * (1.0 + self.marge_sortie)
        resultat = groupes(positions, self.seuil, frozenset(self.liens), seuil_sortie)
        # On retient les paires effectivement proches (pas les liens "de proche en proche")
        noms = sorted(positions)
        self.liens = {
            frozenset((a, b)) for i, a in enumerate(noms) for b in noms[i + 1:]
            if distance(positions[a], positions[b]) < (
                seuil_sortie if frozenset((a, b)) in self.liens else self.seuil)
        }
        return resultat


class Lissage:
    """Adoucit les positions détectées (une détection peut trembler d'un pixel ou deux).

    Moyenne exponentielle : force = 1 -> pas de lissage, plus petit -> plus lisse.
    Un joueur non vu depuis `oubli` mises à jour est retiré.
    Au-delà de `saut` (téléportation, nom réattribué ailleurs), on saute directement.
    """

    def __init__(self, force: float = 0.5, oubli: int = 4, saut: float = 0.15):
        if not 0 < force <= 1:
            raise ValueError("force doit être entre 0 (exclu) et 1.")
        self.force, self.oubli, self.saut = force, oubli, saut
        self.positions: dict = {}
        self.absences: dict = {}

    def mettre_a_jour(self, vus: dict) -> dict:
        for nom, (x, y) in vus.items():
            if nom in self.positions and distance(self.positions[nom], (x, y)) < self.saut:
                ax, ay = self.positions[nom]
                self.positions[nom] = (ax + self.force * (x - ax), ay + self.force * (y - ay))
            else:
                self.positions[nom] = (x, y)
            self.absences[nom] = 0
        for nom in list(self.positions):
            if nom not in vus:
                self.absences[nom] += 1
                if self.absences[nom] > self.oubli:
                    del self.positions[nom], self.absences[nom]
        return dict(self.positions)
