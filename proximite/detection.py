"""Repérer les icônes des joueurs sur la minimap (déjà découpée et redressée).

Deux indices, combinés :
  1. "Ce qui cache le sol" : on apprend au fil des captures quels pixels sont du sol
     (gris neutre). Si un pixel de sol n'est plus gris, quelque chose est posé dessus :
     une icône. Le décor vu à travers les trous de la carte n'est jamais du sol,
     donc il ne gêne pas.
  2. "Les anneaux colorés" : les icônes ont un contour très saturé (rouge, cyan...).
     Utile là où le sol n'est pas gris (les sites A/B par exemple).

Les petits morceaux trouvés côte à côte sont regroupés en une seule icône.
Toutes les tailles sont relatives à la taille de la minimap : ça marche à toute résolution.

Limites connues (voir NOTES_SESSION.md) : une icône posée surtout hors du sol et sans
anneau rouge/cyan (le joueur jaune collé à un mur) peut être ratée ; le spike jaune
est détecté comme une icône "jaune".
"""

import math
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

# --- Couleurs (OpenCV : teinte de 0 à 180) ----------------------------------------
GRIS_SATURATION_MAX = 15
GRIS_LUMINOSITE = (100, 185)
# Plages de teinte des contours d'icônes. Le rouge "fait le tour" (0 et 180).
COULEURS_EQUIPES = {
    "rouge": ((0, 10), (170, 180)),
    "cyan": ((80, 110),),
    "jaune": ((20, 35),),
}
COULEURS_DETECTEES = ("rouge", "cyan")  # le jaune ressemble trop au feuillage pour l'indice 2
SATURATION_ANNEAU = 110

# --- Tailles, en fraction de la largeur de la minimap -------------------------------
AIRE_MIN = 0.0003      # aire minimale d'une icône (fraction de largeur²) ~ 36 px à 345 px
REGROUPEMENT = 0.012   # morceaux plus proches que ça = même icône (~4 px à 345 px)
ENVELOPPE = 0.035      # on cherche les anneaux jusqu'à cette distance du sol (~12 px)
PART_CONTOUR = 0.75    # l'anneau = les pixels à plus de 75 % du rayon de l'icône
PART_SOL_MIN = 0.1     # un pixel est du sol s'il a été gris dans au moins 10 % des captures


@dataclass
class Detection:
    x: float            # centre, en pixels dans la minimap
    y: float
    nx: float           # centre normalisé (0 à 1), comme vers_normalise()
    ny: float
    aire: int           # en pixels
    couleur: str        # "rouge", "cyan", "jaune" ou "inconnue"
    indices: str        # "sol", "couleur" ou "sol+couleur"
    direction: float | None = None   # où regarde le joueur, en degrés : 0 = haut de la carte,
                                     # 90 = droite (sens des aiguilles d'une montre). None = inconnu
    portrait: object = None          # « empreinte » du portrait de l'agent (pour reconnaître qui c'est)


def masque_gris(hsv: np.ndarray) -> np.ndarray:
    saturation, luminosite = hsv[:, :, 1], hsv[:, :, 2]
    return ((saturation <= GRIS_SATURATION_MAX)
            & (luminosite >= GRIS_LUMINOSITE[0]) & (luminosite <= GRIS_LUMINOSITE[1]))


def masque_teinte(teinte: np.ndarray, plages) -> np.ndarray:
    resultat = np.zeros(teinte.shape, dtype=bool)
    for bas, haut in plages:
        resultat |= (teinte >= bas) & (teinte <= haut)
    return resultat


def _impair(valeur: float) -> int:
    return max(1, int(round(valeur)) | 1)


class ModeleSol:
    """Apprend, capture après capture, quels pixels de la minimap sont du sol."""

    def __init__(self, largeur: int, hauteur: int):
        self.taille = (largeur, hauteur)
        self.compte = np.zeros((hauteur, largeur), dtype=np.float32)
        self.nombre = 0

    def _au_format(self, minimap: np.ndarray) -> np.ndarray:
        if (minimap.shape[1], minimap.shape[0]) != self.taille:
            minimap = cv2.resize(minimap, self.taille)
        return minimap

    def ajouter(self, minimap: np.ndarray) -> None:
        hsv = cv2.cvtColor(self._au_format(minimap), cv2.COLOR_BGR2HSV)
        self.compte += masque_gris(hsv)
        self.nombre += 1

    def sauver(self, chemin) -> None:
        """Garde le modèle sur le disque : il se complète d'une partie à l'autre."""
        chemin = Path(chemin)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        provisoire = chemin.with_name(chemin.name + ".tmp")
        with open(provisoire, "wb") as fichier:  # open() : gère les accents du chemin sous Windows
            np.savez_compressed(fichier, compte=self.compte, nombre=self.nombre)
        os.replace(provisoire, chemin)  # d'un coup : jamais de fichier à moitié écrit

    @classmethod
    def charger(cls, chemin, largeur: int, hauteur: int) -> "ModeleSol":
        """Recharge un modèle sauvé ; en crée un vide s'il n'existe pas ou n'a pas la bonne taille."""
        modele = cls(largeur, hauteur)
        chemin = Path(chemin)
        if chemin.exists():
            try:
                with open(chemin, "rb") as fichier:
                    donnees = np.load(fichier)
                    compte, nombre = donnees["compte"], int(donnees["nombre"])
            except Exception as erreur:  # fichier abîmé : on repart de zéro plutôt que de planter
                print(f"Modèle de sol illisible ({chemin.name} : {type(erreur).__name__}), on repart de zéro.")
                return modele
            if compte.shape == modele.compte.shape:
                modele.compte, modele.nombre = compte.astype(np.float32), nombre
            else:
                print(f"Modèle de sol ignoré ({chemin.name}) : taille différente, on repart de zéro.")
        return modele

    def masque(self) -> np.ndarray:
        """Le sol connu (booléen), légèrement rétréci pour ignorer les bords des murs."""
        if self.nombre == 0:
            return np.zeros(self.compte.shape, dtype=bool)
        sol = (self.compte >= max(1.0, PART_SOL_MIN * self.nombre)).astype(np.uint8)
        return cv2.erode(sol, np.ones((3, 3), np.uint8)) > 0


def detecter_joueurs(minimap: np.ndarray, modele: ModeleSol, couleurs: dict | None = None,
                     detectees=None) -> list[Detection]:
    """Renvoie les icônes trouvées sur une minimap (découpée et redressée).

    couleurs : {nom: [(teinte_min, teinte_max), ...]} (défaut : COULEURS_EQUIPES)
    detectees : les couleurs utilisées pour l'indice 2 (défaut : COULEURS_DETECTEES)
    Voir regler_couleurs.py pour les régler à partir d'une capture.
    """
    couleurs = COULEURS_EQUIPES if couleurs is None else couleurs
    detectees = COULEURS_DETECTEES if detectees is None else detectees
    minimap = modele._au_format(minimap)
    hauteur, largeur = minimap.shape[:2]
    hsv = cv2.cvtColor(minimap, cv2.COLOR_BGR2HSV)
    teinte, saturation, luminosite = cv2.split(hsv)
    sol = modele.masque()

    # Indice 1 : du sol qui n'est plus gris (en ignorant le cône de vision, gris très clair)
    cone = (saturation < 40) & (luminosite > GRIS_LUMINOSITE[1])
    cache_sol = (sol & ~masque_gris(hsv) & ~cone).astype(np.uint8)
    cache_sol = cv2.morphologyEx(cache_sol, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))

    # Indice 2 : anneaux très saturés, près du sol seulement (pas dans le décor lointain)
    rayon = _impair(ENVELOPPE * largeur)
    pres_du_sol = cv2.dilate(sol.astype(np.uint8),
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (rayon, rayon))) > 0
    plages = [p for nom in detectees for p in couleurs.get(nom, ())]
    anneaux = (pres_du_sol & (saturation >= SATURATION_ANNEAU) & (luminosite >= 90)
               & masque_teinte(teinte, plages)).astype(np.uint8)

    # Regrouper les morceaux voisins (des deux indices) en icônes
    tous = cache_sol | anneaux
    pont = _impair(REGROUPEMENT * largeur)
    groupes = cv2.dilate(tous, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pont, pont)))
    nombre, etiquettes = cv2.connectedComponents(groupes)

    aire_min = AIRE_MIN * largeur * largeur
    colores = (saturation >= 100) & (luminosite >= 90)
    resultats = []
    for k in range(1, nombre):
        dans_groupe = (etiquettes == k) & (tous > 0)
        aire = int(dans_groupe.sum())
        if aire < aire_min:
            continue
        ys, xs = np.nonzero(dans_groupe)
        cx, cy = float(xs.mean()), float(ys.mean())
        par_sol = bool((cache_sol[dans_groupe] > 0).any())
        par_anneau = bool((anneaux[dans_groupe] > 0).any())
        resultats.append(Detection(
            x=cx, y=cy, nx=cx / largeur, ny=cy / hauteur, aire=aire,
            couleur=_couleur_dominante(_teintes_contour(teinte, (etiquettes == k) & colores, cx, cy),
                                       couleurs),
            indices="+".join(n for n, ok in (("sol", par_sol), ("couleur", par_anneau)) if ok),
        ))
    return resultats


def _teintes_contour(teinte: np.ndarray, masque: np.ndarray, cx: float, cy: float) -> np.ndarray:
    """Teintes de l'anneau extérieur de l'icône (la couleur d'équipe), sans le portrait du centre.

    Le portrait de l'agent peut être de n'importe quelle couleur (rouge, bleu...) : s'en servir
    ferait classer un cyan au portrait rouge comme "rouge".
    """
    ys, xs = np.nonzero(masque)
    if xs.size == 0:
        return teinte[masque]
    distances = np.hypot(xs - cx, ys - cy)
    exterieur = distances >= PART_CONTOUR * np.percentile(distances, 95)
    if exterieur.sum() < 5:
        return teinte[ys, xs]
    return teinte[ys[exterieur], xs[exterieur]]


def _couleur_dominante(teintes: np.ndarray, couleurs: dict) -> str:
    """La couleur d'équipe la plus présente parmi les pixels colorés d'une icône."""
    if teintes.size == 0 or not couleurs:
        return "inconnue"
    comptes = {nom: int(masque_teinte(teintes, plages).sum())
               for nom, plages in couleurs.items()}
    nom, compte = max(comptes.items(), key=lambda paire: paire[1])
    return nom if compte >= 0.25 * teintes.size else "inconnue"


def dessiner(minimap: np.ndarray, detections: list[Detection]) -> np.ndarray:
    """Copie de la minimap avec un cercle et la couleur de chaque icône (pour vérifier)."""
    vue = minimap.copy()
    traits = {"rouge": (0, 0, 255), "cyan": (255, 255, 0), "jaune": (0, 255, 255)}
    rayon = max(6, round(0.03 * minimap.shape[1]))
    for d in detections:
        couleur = traits.get(d.couleur, (255, 0, 255))
        if d.indices == "mort":   # croix de joueur mort (grande carte) : un carré + "MORT"
            cv2.rectangle(vue, (round(d.x) - rayon, round(d.y) - rayon),
                          (round(d.x) + rayon, round(d.y) + rayon), couleur, 1)
            cv2.putText(vue, "MORT", (round(d.x) + rayon, round(d.y) - rayon),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.35, couleur, 1)
            continue
        cv2.circle(vue, (round(d.x), round(d.y)), rayon, couleur, 1)
        cv2.putText(vue, d.couleur[0].upper(), (round(d.x) + rayon, round(d.y) - rayon),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, couleur, 1)
        if d.direction is not None:   # trait = là où il regarde
            a = math.radians(d.direction)
            fin = (round(d.x + 2 * rayon * math.sin(a)), round(d.y - 2 * rayon * math.cos(a)))
            cv2.line(vue, (round(d.x), round(d.y)), fin, couleur, 1)
    return vue
