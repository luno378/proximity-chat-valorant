"""Tests automatiques. Lancer depuis le dossier du projet :

    python -m unittest discover tests -v

La plupart utilisent des images fabriquées (pas besoin de Valorant) ; les tests sur les
vraies captures de data/screenshots sont sautés si elles sont absentes.
"""

import math
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from proximite.capture import decouper, depuis_normalise, lire_image, vers_normalise, zone_englobante  # noqa: E402
from proximite.detection import ModeleSol, detecter_joueurs  # noqa: E402
from proximite.localisation import (  # noqa: E402
    LocalisateurMinimap, angles_autour, normaliser_angle)
from proximite.voix import GroupesStables, Lissage, distance, groupes, volume, volumes  # noqa: E402

GRIS = (128, 128, 128)


def fausse_minimap(taille=300):
    """Une "carte" grise en forme de L asymétrique (pour que la rotation soit identifiable)."""
    carte = np.zeros((taille, taille, 3), np.uint8)
    carte[:] = (40, 110, 60)  # fond vert (décor)
    s = taille / 300
    for (x0, y0, x1, y1) in [(40, 40, 260, 90), (40, 40, 100, 260), (150, 150, 230, 200),
                             (100, 200, 200, 230), (180, 90, 220, 150)]:
        cv2.rectangle(carte, (int(x0 * s), int(y0 * s)), (int(x1 * s), int(y1 * s)), GRIS, -1)
    return carte


def poser(fond, minimap, x, y):
    image = fond.copy()
    image[y:y + minimap.shape[0], x:x + minimap.shape[1]] = minimap
    return image


def tourner(image, centre, angle):
    rotation = cv2.getRotationMatrix2D(centre, angle, 1.0)
    return cv2.warpAffine(image, rotation, (image.shape[1], image.shape[0]))


class TestAngles(unittest.TestCase):
    def test_normaliser(self):
        self.assertEqual(normaliser_angle(0), 0)
        self.assertEqual(normaliser_angle(190), -170)
        self.assertEqual(normaliser_angle(-190), 170)
        self.assertEqual(normaliser_angle(360), 0)
        self.assertEqual(normaliser_angle(180), -180)

    def test_angles_autour(self):
        self.assertEqual(angles_autour(10, 2, 1), [8, 9, 10, 11, 12])
        self.assertEqual(angles_autour(0, 0.5, 0.25), [-0.5, -0.25, 0, 0.25, 0.5])


class TestDecoupe(unittest.TestCase):
    def test_sans_angle_identique(self):
        image = np.random.default_rng(1).integers(0, 255, (100, 120, 3), dtype=np.uint8)
        zone = {"x": 10, "y": 20, "largeur": 30, "hauteur": 40}
        np.testing.assert_array_equal(decouper(image, zone), image[20:60, 10:40])
        np.testing.assert_array_equal(decouper(image, {**zone, "angle": 0.0}), image[20:60, 10:40])

    def test_debordement_rempli_de_noir(self):
        image = np.full((50, 50, 3), 200, np.uint8)
        morceau = decouper(image, {"x": -10, "y": 40, "largeur": 20, "hauteur": 20})
        self.assertEqual(morceau.shape, (20, 20, 3))
        self.assertEqual(int(morceau[0, 0, 0]), 0)        # hors image
        self.assertEqual(int(morceau[5, 15, 0]), 200)     # dans l'image

    def test_angle_redresse(self):
        carte = fausse_minimap(200)
        fond = np.zeros((500, 500, 3), np.uint8)
        image = poser(fond, carte, 150, 150)
        zone = {"x": 150, "y": 150, "largeur": 200, "hauteur": 200}
        tournee = tourner(image, (250, 250), 30)
        redressee = decouper(tournee, {**zone, "angle": -30.0})
        # On compare le gris de la carte (les bords sont un peu flous à cause de la rotation)
        a = cv2.inRange(carte, GRIS, GRIS) > 0
        b = cv2.inRange(redressee, (118, 118, 118), (138, 138, 138)) > 0
        self.assertGreater((a & b).sum() / (a | b).sum(), 0.95)

    def test_zone_englobante(self):
        zone = {"x": 100, "y": 100, "largeur": 100, "hauteur": 100}
        self.assertEqual(zone_englobante(zone), {"x": 100, "y": 100, "largeur": 100, "hauteur": 100})
        grande = zone_englobante({**zone, "angle": 45})
        self.assertGreaterEqual(grande["largeur"], 142)
        self.assertAlmostEqual(grande["x"] + grande["largeur"] / 2, 150, delta=1)

    def test_normalise_aller_retour(self):
        zone = {"largeur": 345, "hauteur": 345}
        nx, ny = vers_normalise(100, 200, zone)
        self.assertEqual(depuis_normalise(nx, ny, zone), (100, 200))


class TestLocalisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carte = fausse_minimap(300)
        cls.fond = np.zeros((900, 900, 3), np.uint8)
        cls.fond[:] = (30, 90, 50)
        cls.zone = {"x": 300, "y": 300, "largeur": 300, "hauteur": 300}
        cls.localisateur = LocalisateurMinimap(cls.carte, cls.zone)

    def test_decalage_sans_rotation(self):
        image = poser(self.fond, self.carte, 317, 289)
        zone, score = self.localisateur.localiser(image, self.zone)
        self.assertGreater(score, 0.95)
        self.assertEqual((zone["x"], zone["y"]), (317, 289))
        self.assertEqual(zone["angle"], 0.0)

    def test_rotation_quelconque(self):
        for angle in (-150, -37, 12, 95, 180):
            with self.subTest(angle=angle):
                image = tourner(poser(self.fond, self.carte, 300, 300), (450, 450), angle)
                zone, score = self.localisateur.chercher_rotation(image, self.zone)
                self.assertGreater(score, 0.9)
                self.assertLess(abs(normaliser_angle(zone["angle"] + angle)), 0.5)
                self.assertLessEqual(abs(zone["x"] - 300), 2)
                self.assertLessEqual(abs(zone["y"] - 300), 2)

    def test_rotation_carte_decentree(self):
        """La carte n'occupe qu'un coin de la zone : la zone doit quand même tourner avec elle."""
        decentree = np.full((300, 300, 3), (30, 90, 50), np.uint8)
        decentree[:200, :200] = fausse_minimap(200)
        zone = {"x": 300, "y": 300, "largeur": 300, "hauteur": 300}
        localisateur = LocalisateurMinimap(decentree, zone)
        for angle in (90, -60, 180):
            with self.subTest(angle=angle):
                image = tourner(poser(self.fond, decentree, 300, 300), (450, 450), angle)
                trouvee, score = localisateur.chercher_rotation(image, zone)
                self.assertGreater(score, 0.9)
                self.assertLessEqual(abs(trouvee["x"] - 300), 2)
                self.assertLessEqual(abs(trouvee["y"] - 300), 2)
                # Et la minimap redressée retombe sur la référence
                redressee = decouper(image, trouvee)
                a = cv2.inRange(decentree, GRIS, GRIS) > 0
                b = cv2.inRange(redressee, (118, 118, 118), (138, 138, 138)) > 0
                self.assertGreater((a & b).sum() / (a | b).sum(), 0.9)

    def test_ecran_sans_carte(self):
        """Écran de chargement : la carte ne doit PAS être "trouvée" (bug corrigé : score de 1.0)."""
        for image in (np.zeros((900, 900, 3), np.uint8), self.fond):
            self.assertLess(self.localisateur.localiser(image, self.zone)[1], 0.5)
            self.assertLess(self.localisateur.chercher_rotation(image, self.zone)[1], 0.5)

    def test_suivi(self):
        image = tourner(poser(self.fond, self.carte, 300, 300), (450, 450), 20)
        precedente = {**self.zone, "angle": -17.0}
        zone, score = self.localisateur.suivre_rotation(image, precedente)
        self.assertGreater(score, 0.9)
        self.assertLess(abs(zone["angle"] + 20), 0.5)

    def test_suivi_perdu_relance_recherche_complete(self):
        image = tourner(poser(self.fond, self.carte, 300, 300), (450, 450), 120)
        zone, score = self.localisateur.suivre_rotation(image, {**self.zone, "angle": 0.0})
        self.assertGreater(score, 0.9)
        self.assertLess(abs(normaliser_angle(zone["angle"] + 120)), 0.5)


class TestDetection(unittest.TestCase):
    def icone(self, image, x, y, couleur_bgr):
        cv2.circle(image, (x, y), 9, couleur_bgr, 3)
        cv2.circle(image, (x, y), 6, (60, 90, 170), -1)  # "portrait" au centre

    def test_icones_sur_le_sol(self):
        carte = fausse_minimap(300)
        modele = ModeleSol(300, 300)
        modele.ajouter(carte)  # le sol vu sans personne
        avec = carte.copy()
        self.icone(avec, 70, 65, (0, 0, 230))      # rouge
        self.icone(avec, 190, 175, (230, 230, 0))  # cyan
        detections = detecter_joueurs(avec, modele)
        self.assertEqual(len(detections), 2)
        trouve = {d.couleur: (d.x, d.y) for d in detections}
        self.assertEqual(set(trouve), {"rouge", "cyan"})
        self.assertLess(math.dist(trouve["rouge"], (70, 65)), 2)
        self.assertLess(math.dist(trouve["cyan"], (190, 175)), 2)

    def test_rien_sur_carte_vide(self):
        carte = fausse_minimap(300)
        modele = ModeleSol(300, 300)
        modele.ajouter(carte)
        self.assertEqual(detecter_joueurs(carte, modele), [])

    def test_decor_ignore(self):
        """Des taches colorées loin de la carte (décor) ne sont pas des joueurs."""
        carte = fausse_minimap(300)
        modele = ModeleSol(300, 300)
        modele.ajouter(carte)
        avec = carte.copy()
        self.icone(avec, 280, 280, (0, 0, 230))  # dans le décor, loin du sol
        self.assertEqual(detecter_joueurs(avec, modele), [])

    def test_modele_sauver_charger(self):
        modele = ModeleSol(300, 300)
        modele.ajouter(fausse_minimap(300))
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "é accent" / "sol.npz"
            modele.sauver(chemin)
            relu = ModeleSol.charger(chemin, 300, 300)
            np.testing.assert_array_equal(relu.masque(), modele.masque())
            self.assertEqual(ModeleSol.charger(chemin, 200, 200).nombre, 0)


class TestVoix(unittest.TestCase):
    def test_volume(self):
        self.assertEqual(volume(0.0), 1.0)
        self.assertEqual(volume(0.05), 1.0)
        self.assertEqual(volume(0.5), 0.0)
        self.assertAlmostEqual(volume(0.125), 0.5)
        valeurs = [volume(d / 100) for d in range(0, 30)]
        self.assertTrue(all(a >= b for a, b in zip(valeurs, valeurs[1:])))  # décroissant
        with self.assertRaises(ValueError):
            volume(0.1, plein=0.2, silence=0.1)

    def test_volumes_symetriques(self):
        pos = {"a": (0.1, 0.1), "b": (0.15, 0.1), "c": (0.9, 0.9)}
        v = volumes(pos)
        self.assertEqual(len(v), 6)
        self.assertEqual(v[("a", "b")], v[("b", "a")])
        self.assertEqual(v[("a", "c")], 0.0)

    def test_groupes_de_proche_en_proche(self):
        pos = {"a": (0.0, 0.0), "b": (0.1, 0.0), "c": (0.2, 0.0), "d": (0.8, 0.8)}
        self.assertEqual(groupes(pos, seuil=0.11), [{"a", "b", "c"}, {"d"}])
        self.assertEqual(groupes({}), [])

    def test_groupes_stables_hysteresis(self):
        g = GroupesStables(seuil=0.10, marge_sortie=0.25)
        self.assertEqual(g.mettre_a_jour({"a": (0, 0), "b": (0.09, 0)}), [{"a", "b"}])
        # 0.11 : au-dessus du seuil d'entrée, mais sous le seuil de sortie (0.125) -> reste groupé
        self.assertEqual(g.mettre_a_jour({"a": (0, 0), "b": (0.11, 0)}), [{"a", "b"}])
        self.assertEqual(len(g.mettre_a_jour({"a": (0, 0), "b": (0.13, 0)})), 2)
        # Une fois séparés, 0.11 ne suffit plus pour se regrouper
        self.assertEqual(len(g.mettre_a_jour({"a": (0, 0), "b": (0.11, 0)})), 2)

    def test_lissage(self):
        lisse = Lissage(force=0.5, oubli=1, saut=0.15)
        self.assertEqual(lisse.mettre_a_jour({"a": (0.0, 0.0)}), {"a": (0.0, 0.0)})
        self.assertEqual(lisse.mettre_a_jour({"a": (0.1, 0.0)}), {"a": (0.05, 0.0)})  # lissé
        self.assertEqual(lisse.mettre_a_jour({"a": (0.9, 0.0)}), {"a": (0.9, 0.0)})   # saut direct
        self.assertIn("a", lisse.mettre_a_jour({}))      # absent 1 fois : gardé
        self.assertNotIn("a", lisse.mettre_a_jour({}))   # absent 2 fois : oublié

    def test_distance(self):
        self.assertAlmostEqual(distance((0, 0), (3, 4)), 5)


CAPTURES = RACINE / "data" / "screenshots"


@unittest.skipUnless((CAPTURES / "capture2.webp").exists(), "captures absentes")
class TestVraiesCaptures(unittest.TestCase):
    """Sur les 3 captures fournies : la minimap de capture3 est tournée d'environ 9°."""

    def test_alignement_et_detection(self):
        zone = {"x": 18, "y": 5, "largeur": 345, "hauteur": 345}
        localisateur = LocalisateurMinimap(decouper(lire_image(CAPTURES / "capture2.webp"), zone), zone)
        minimaps = []
        for i, angle_attendu in ((1, -1.9), (2, 0.0), (3, -9.4)):
            image = lire_image(CAPTURES / f"capture{i}.webp")
            trouvee, score = localisateur.chercher_rotation(image, zone, marge=0.5,
                                                            echelles=(0.98, 1.0, 1.02))
            self.assertGreater(score, 0.95, f"capture{i}")
            self.assertLess(abs(trouvee["angle"] - angle_attendu), 0.5, f"capture{i}")
            minimaps.append(cv2.resize(decouper(image, trouvee), (345, 345)))
        modele = ModeleSol(345, 345)
        for m in minimaps:
            modele.ajouter(m)
        # Les deux ennemis rouges de capture3, positions annotées à la main
        rouges = [d for d in detecter_joueurs(minimaps[2], modele) if d.couleur == "rouge"]
        self.assertEqual(len(rouges), 2)
        for attendu in ((160, 188), (180, 205)):
            self.assertLess(min(math.dist((d.x, d.y), attendu) for d in rouges), 4)


if __name__ == "__main__":
    unittest.main()
