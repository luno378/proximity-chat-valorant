"""Détection sur la grande carte (touche M), à partir de 3 vraies captures (Breeze, 1920x1200).

    python -m unittest discover tests -v
"""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.capture import decouper, lire_image  # noqa: E402
from proximite.detection import ModeleSol, detecter_joueurs  # noqa: E402
from proximite.grande_carte import couleur_equipe, detecter_cercles, detecter_morts, zone_carte, SolGrandeCarte  # noqa: E402

CAPTURES = Path(__file__).resolve().parent / "captures"
ZONE = {"x": 620, "y": 275, "largeur": 665, "hauteur": 640}
# (fichier, position de l'icône dans la carte découpée, couleur d'équipe)
VERITE = [("breeze_grande_carte_1.webp", (402, 34), "cyan"),
          ("breeze_grande_carte_2.webp", (112, 226), "cyan"),
          ("breeze_grande_carte_3.webp", (310, 344), "rouge")]   # après « changer d'équipe »


@unittest.skipUnless((CAPTURES / "breeze_grande_carte_1.webp").exists(), "captures absentes")
class TestVraiesCaptures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cartes = [decouper(lire_image(CAPTURES / f), ZONE) for f, _, _ in VERITE]

    def verifier(self, carte, attendu, couleur, echelle=1.0):
        detections = detecter_cercles(carte)
        self.assertEqual(len(detections), 1, [(d.x / echelle, d.y / echelle) for d in detections])
        d = detections[0]
        self.assertLess(np.hypot(d.x / echelle - attendu[0], d.y / echelle - attendu[1]), 4)
        self.assertEqual(d.couleur, couleur)

    def test_une_icone_par_capture(self):
        """Les cercles du décor (pose du spike, pilier) et les portes colorées sont ignorés."""
        for carte, (fichier, attendu, couleur) in zip(self.cartes, VERITE):
            with self.subTest(fichier=fichier):
                self.verifier(carte, attendu, couleur)

    def test_autres_resolutions(self):
        """Écran plus petit ou plus grand : les tailles sont relatives à la carte."""
        for echelle in (0.75, 1.33, 2.0):
            for carte, (fichier, attendu, couleur) in zip(self.cartes, VERITE):
                with self.subTest(echelle=echelle, fichier=fichier):
                    agrandie = cv2.resize(carte, None, fx=echelle, fy=echelle,
                                          interpolation=cv2.INTER_AREA if echelle < 1 else cv2.INTER_CUBIC)
                    self.verifier(agrandie, attendu, couleur, echelle)

    def test_plusieurs_joueurs(self):
        """L'icône rouge recopiée à 6 autres endroits, dont deux presque collées."""
        source = self.cartes[2]
        carte = source.copy()
        icone = source[331:358, 297:324]
        fond = source[331:358, 337:364]          # le même sol, à côté, sans icône
        masque = np.abs(icone.astype(int) - fond.astype(int)).sum(axis=2) > 40
        cibles = [(150, 230), (500, 560), (470, 560), (250, 150), (600, 260), (60, 300)]
        for x, y in cibles:
            morceau = carte[y - 13:y + 14, x - 13:x + 14]
            morceau[masque] = icone[masque]
        detections = detecter_cercles(carte)
        attendues = cibles + [(310, 344)]
        self.assertEqual(len(detections), len(attendues))
        for x, y in attendues:
            self.assertTrue(any(np.hypot(d.x - x, d.y - y) < 5 for d in detections), (x, y))

    def test_icones_d_objets_ne_volent_pas_le_nom(self):
        """Tourelles, caméras, drones (pictogramme blanc dans un rond de la couleur d'équipe) :
        la détection peut les voir, mais le suivi ne leur donne jamais le nom du joueur, même
        quand l'icône du joueur disparaît (cachée, ratée), et le retrouve quand elle revient."""
        from proximite.suivi import Suivi
        source = self.cartes[2]
        fond = source[331:358, 337:364]
        cache = source.copy()
        cache[331:358, 297:324] = fond          # l'icône du joueur effacée
        blanc, equipes = (245, 245, 245), {"rouge": (80, 80, 235), "cyan": (190, 210, 90)}

        def objets(carte):
            for k, (x, y) in enumerate([(120, 300), (200, 180), (460, 240), (560, 300),
                                        (330, 470), (420, 520), (270, 330)]):
                couleur = equipes["rouge" if k % 2 else "cyan"]
                if k % 3 == 0:     # tourelle : rond plein + pictogramme
                    cv2.circle(carte, (x, y), 11, couleur, -1, cv2.LINE_AA)
                    cv2.rectangle(carte, (x - 4, y - 1), (x + 4, y + 4), blanc, -1)
                else:              # caméra / drone : rond sombre, anneau d'équipe, pictogramme
                    cv2.circle(carte, (x, y), 11, (50, 40, 30), -1, cv2.LINE_AA)
                    cv2.circle(carte, (x, y), 11, couleur, 2, cv2.LINE_AA)
                    cv2.ellipse(carte, (x, y), (6, 3), 0, 0, 360, blanc, 2, cv2.LINE_AA)
            return carte

        avec_joueur, sans_joueur = objets(source.copy()), objets(cache)
        h, w = source.shape[:2]
        suivi = Suivi()
        depart = [d for d in detecter_cercles(avec_joueur) if np.hypot(d.x - 310, d.y - 344) < 5]
        self.assertEqual(len(depart), 1)
        suivi.attribuer("Skye", depart[0])
        for image, attendu in [(avec_joueur, True)] * 10 + [(sans_joueur, False)] * 12 + [(avec_joueur, True)] * 2:
            vus = suivi.mettre_a_jour(detecter_cercles(image))
            if attendu:
                self.assertIn("Skye", vus)
                self.assertLess(np.hypot(vus["Skye"][0] * w - 310, vus["Skye"][1] * h - 344), 5)
            else:
                self.assertNotIn("Skye", vus)   # pas sur un objet

    def test_pourquoi_pas_l_ancienne_methode(self):
        """La méthode de la minimap voit des dizaines de fausses icônes sur la grande carte."""
        modele = ModeleSol(*self.cartes[0].shape[1::-1])
        for carte in self.cartes:
            modele.ajouter(carte)
        fausses = sum(len(detecter_joueurs(carte, modele)) - 1 for carte in self.cartes)
        self.assertGreater(fausses, 10)


# Deux joueurs (luno rouge, Luxryc cyan), vus depuis l'un puis l'autre. (x, y, couleur)
DEUX_JOUEURS = {
    "breeze_2joueurs_1.webp": [(368, 258, "cyan"), (363, 290, "rouge")],   # presque collés
    "breeze_2joueurs_2.webp": [(324, 78, "cyan"), (238, 430, "rouge")],    # rouge porte le spike
    "breeze_2joueurs_3.webp": [(270, 200, "rouge")],                       # cyan est mort (croix)
    "breeze_2joueurs_4.webp": [(244, 216, "cyan"), (203, 261, "rouge")],   # carte transparente
    "breeze_2joueurs_5.webp": [(373, 265, "cyan")],                        # rouge caché dessous
}


# Où regarde chaque joueur (degrés, 0 = haut, sens horaire), mesuré à l'œil sur les captures
REGARDS = {
    "breeze_2joueurs_1.webp": [(368, 258, 205), (363, 290, 315)],
    "breeze_2joueurs_2.webp": [(324, 78, 135), (238, 430, 330)],
    "breeze_2joueurs_3.webp": [(270, 200, 40)],
    "breeze_2joueurs_4.webp": [(244, 216, 115), (203, 261, 340)],
}


def ecart_angle(a, b):
    return abs((a - b + 180) % 360 - 180)


def proche(detections, x, y, couleur=None, distance=9):
    return any(np.hypot(d.x - x, d.y - y) < distance and couleur in (None, d.couleur) for d in detections)


@unittest.skipUnless((CAPTURES / "breeze_2joueurs_1.webp").exists(), "captures absentes")
class TestDeuxJoueurs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cartes = {f: decouper(lire_image(CAPTURES / f), ZONE) for f in DEUX_JOUEURS}

    def test_tous_trouves_bonne_couleur(self):
        """Joueurs collés, porteur du spike, joueur suivi (anneau jaune) : tous trouvés."""
        en_trop = 0
        for fichier, attendus in DEUX_JOUEURS.items():
            detections = detecter_cercles(self.cartes[fichier])
            for x, y, couleur in attendus:
                with self.subTest(fichier=fichier, joueur=(x, y)):
                    self.assertTrue(proche(detections, x, y, couleur),
                                    [(round(d.x), round(d.y), d.couleur) for d in detections])
            en_trop += sum(not any(np.hypot(d.x - x, d.y - y) < 9 for x, y, _ in attendus) for d in detections)
        # Au plus 2 fausses icônes sur les 5 captures : quelque chose de rouge vu à travers la carte,
        # et des lettres (« Mid Cannon ») dans un cône rouge, gardées depuis que le sol des cônes
        # compte comme du sol (sinon un joueur dans un cône était perdu). Le suivi les ignore :
        # leur « portrait » ne ressemble à aucun joueur.
        self.assertLessEqual(en_trop, 2)

    def test_direction_du_regard(self):
        """La pointe de chaque icône donne la direction du regard (pour le gauche/droite)."""
        for fichier, attendus in REGARDS.items():
            detections = detecter_cercles(self.cartes[fichier])
            for x, y, angle in attendus:
                with self.subTest(fichier=fichier, joueur=(x, y)):
                    d = min(detections, key=lambda d: np.hypot(d.x - x, d.y - y))
                    self.assertIsNotNone(d.direction)
                    self.assertLess(ecart_angle(d.direction, angle), 25, d.direction)

    def test_pointe_cachee_pas_de_direction(self):
        """Rouge caché sous cyan : on ne devine pas une direction au hasard."""
        detections = detecter_cercles(self.cartes["breeze_2joueurs_5.webp"])
        self.assertTrue(all(d.direction is None for d in detections))

    def test_cercles_du_decor_ignores(self):
        """Mid Pillar et le cercle du site B ont un anneau blanc, même quand on voit à travers."""
        for fichier, carte in self.cartes.items():
            detections = detecter_cercles(carte)
            with self.subTest(fichier=fichier):
                self.assertFalse(proche(detections, 325, 328), "Mid Pillar pris pour un joueur")
                self.assertFalse(proche(detections, 98, 187), "cercle du site B pris pour un joueur")

    def test_porteur_du_spike_carte_agrandie(self):
        """L'icône du spike cache une partie de son cercle : deuxième passage autour du spike."""
        for fichier, (x, y, _) in (("breeze_2joueurs_2.webp", DEUX_JOUEURS["breeze_2joueurs_2.webp"][1]),
                                   ("breeze_2joueurs_3.webp", DEUX_JOUEURS["breeze_2joueurs_3.webp"][0])):
            carte = cv2.resize(self.cartes[fichier], None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            with self.subTest(fichier=fichier):
                self.assertTrue(proche(detecter_cercles(carte), 2 * x, 2 * y, "rouge", 18))

    def test_mort(self):
        """La croix bleue du joueur cyan mort est trouvée, et aucune croix ailleurs."""
        for fichier, carte in self.cartes.items():
            morts = detecter_morts(carte)
            with self.subTest(fichier=fichier):
                if fichier == "breeze_2joueurs_3.webp":
                    self.assertEqual(len(morts), 1)
                    self.assertTrue(proche(morts, 373, 34, "cyan", 4))
                    self.assertEqual(morts[0].indices, "mort")
                else:
                    self.assertEqual(morts, [])

    def test_mort_autres_tailles(self):
        carte = self.cartes["breeze_2joueurs_3.webp"]
        for echelle in (1.33, 2.0):   # en dessous de 600 px de large, la croix devient trop petite
            agrandie = cv2.resize(carte, None, fx=echelle, fy=echelle,
                                  interpolation=cv2.INTER_AREA if echelle < 1 else cv2.INTER_CUBIC)
            with self.subTest(echelle=echelle):
                morts = detecter_morts(agrandie)
                self.assertEqual(len(morts), 1)
                self.assertTrue(proche(morts, 373 * echelle, 34 * echelle, "cyan", 5 * echelle))


class TestCouleurEquipe(unittest.TestCase):
    def test_le_jaune_passe_apres(self):
        """Le joueur suivi a un anneau jaune : la couleur d'équipe (sa pointe) l'emporte."""
        teintes = np.array([20] * 60 + [90] * 12, np.uint8)
        self.assertEqual(couleur_equipe(teintes), "cyan")
        self.assertEqual(couleur_equipe(np.array([20] * 60, np.uint8)), "jaune")
        self.assertEqual(couleur_equipe(np.array([2] * 30 + [175] * 10 + [90] * 5, np.uint8)), "rouge")
        self.assertEqual(couleur_equipe(np.array([50, 140], np.uint8)), "inconnue")


class TestSynthetique(unittest.TestCase):
    """Sur une carte dessinée : seuls les cercles « icône » sont gardés."""

    def setUp(self):
        self.carte = np.full((600, 600, 3), 125, np.uint8)             # sol gris, comme le jeu
        rng = np.random.default_rng(1)
        # un « visage » : de grandes taches claires et sombres (pas du bruit fin)
        taches = rng.choice(np.array([25, 225], np.uint8), (4, 4, 3))
        self.portrait = cv2.resize(taches, (21, 21), interpolation=cv2.INTER_NEAREST)

    def icone(self, x, y, couleur_bgr):
        yy, xx = np.ogrid[-10:11, -10:11]
        dedans = np.hypot(xx, yy) <= 8
        morceau = self.carte[y - 10:y + 11, x - 10:x + 11]
        morceau[dedans] = self.portrait[dedans]
        cv2.circle(self.carte, (x, y), 11, (35, 35, 35), 1, cv2.LINE_AA)   # liseré sombre, comme dans le jeu
        cv2.circle(self.carte, (x, y), 9, couleur_bgr, 2, cv2.LINE_AA)

    def test_icones_et_decor(self):
        self.icone(100, 100, (60, 60, 230))                               # rouge
        self.icone(300, 300, (200, 190, 40))                              # turquoise
        cv2.circle(self.carte, (450, 150), 10, (230, 230, 230), 2)        # cercle du décor (blanc)
        cv2.circle(self.carte, (450, 150), 7, (30, 30, 30), -1)
        cv2.circle(self.carte, (150, 450), 10, (60, 60, 230), -1)         # aplat rouge, sans portrait
        detections = sorted(detecter_cercles(self.carte), key=lambda d: d.x)
        self.assertEqual([(round(d.x), round(d.y), d.couleur) for d in detections],
                         [(100, 100, "rouge"), (300, 300, "cyan")])

    def test_carte_vide(self):
        self.assertEqual(detecter_cercles(self.carte), [])
        self.assertEqual(detecter_morts(self.carte), [])

    def test_croix_et_pas_les_autres_formes(self):
        """Une croix bleue = mort. Un carré, un trait ou un triangle de la même couleur : non."""
        bleu = (230, 120, 30)
        cv2.line(self.carte, (100, 100), (114, 114), bleu, 3)
        cv2.line(self.carte, (114, 100), (100, 114), bleu, 3)
        cv2.rectangle(self.carte, (200, 100), (214, 114), bleu, -1)
        cv2.line(self.carte, (300, 100), (340, 102), bleu, 3)
        cv2.fillPoly(self.carte, [np.array([(400, 114), (414, 114), (407, 100)])], bleu)
        morts = detecter_morts(self.carte)
        self.assertEqual(len(morts), 1)
        self.assertTrue(proche(morts, 107, 107, "cyan", 3))



class TestZoneCarte(TestSynthetique):
    """Le jeu vu à travers la carte transparente ne donne plus de faux joueurs."""

    def setUp(self):
        super().setUp()
        rng = np.random.default_rng(2)
        self.fond = rng.integers(0, 255, (600, 600, 3), dtype=np.uint8)   # le jeu : coloré, pas gris
        self.fond[:, :, 1] = 200                                          # bien saturé
        self.carte = self.fond.copy()
        self.carte[100:500, 100:500] = 125                                # la carte : sol gris

    def modele(self, captures):
        m = ModeleSol(600, 600)
        for _ in range(captures):
            m.ajouter(self.carte)
        return m

    def test_faux_joueur_hors_carte_ignore(self):
        zone = zone_carte(self.modele(25))
        self.assertTrue(zone[300, 300] and zone[100, 100] and not zone[30, 570])
        self.carte[10:60, 540:590] = 125      # un bout de décor gris du jeu, hors de la carte...
        self.icone(300, 300, (200, 190, 40))
        self.icone(565, 35, (60, 60, 230))    # ... avec un « cercle » rouge dessus (fleur, arme)
        self.assertEqual(len(detecter_cercles(self.carte)), 2)
        detections = detecter_cercles(self.carte, zone=zone)
        self.assertEqual([(round(d.x), round(d.y)) for d in detections], [(300, 300)])

    def test_joueur_au_bord_garde(self):
        self.icone(104, 300, (200, 190, 40))  # moitié dehors : la marge le garde
        self.assertEqual(len(detecter_cercles(self.carte, zone=zone_carte(self.modele(25)))), 1)

    def test_joueur_dans_un_cone_de_vision(self):
        """Sur le spawn / dans un cône, le sol est turquoise clair (pas gris) : on garde le joueur."""
        self.carte[100:300, 100:500] = (190, 225, 150)   # BGR : teinte ~83, saturation ~85, lumineux
        m = SolGrandeCarte(600, 600)
        for _ in range(25):
            m.ajouter(self.carte)
        zone = zone_carte(m)
        self.assertTrue(zone[200, 300])                  # le spawn turquoise fait partie de la carte
        self.icone(300, 200, (200, 190, 40))
        self.assertEqual(len(detecter_cercles(self.carte, zone=zone)), 1)

    def test_pas_assez_de_captures(self):
        self.assertIsNone(zone_carte(self.modele(5)))
        self.assertIsNone(zone_carte(None))


if __name__ == "__main__":
    unittest.main()
