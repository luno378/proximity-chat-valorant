"""Logiciel joueur : calage de la minimap, icône, moteur de position, fenêtre locale (sécurité)."""

import json
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from logiciel import app as appli
from logiciel import minimap
from logiciel.position import CONFIRMER_SAUT, FIGE, FIGE_CACHEE, RECALER_APRES, MoteurIcone

GRIS = (128, 128, 128)
JAUNE = tuple(int(c) for c in cv2.cvtColor(np.uint8([[[30, 91, 225]]]), cv2.COLOR_HSV2BGR)[0, 0])
CYAN = tuple(int(c) for c in cv2.cvtColor(np.uint8([[[83, 155, 222]]]), cv2.COLOR_HSV2BGR)[0, 0])   # coéquipier, mesuré


def fausse_reference(graine=4, taille=(300, 280)):
    """Sol (1) en couloirs et salles sur fond vide (0), sans symétrie."""
    rng = np.random.default_rng(graine)
    h, l = taille[1], taille[0]
    freq = np.zeros((h, l), np.float32)
    for _ in range(18):
        x, y = rng.integers(10, l - 70), rng.integers(10, h - 70)
        freq[y:y + rng.integers(15, 60), x:x + rng.integers(15, 60)] = 1.0
    return minimap.Carte("test", freq, 120.0)


def fausse_minimap(carte, echelle=0.8, decalage=(40, 30), icone_ref=None, taille=(420, 380), rayon=8, graine=1):
    """Image normalisée : décor sombre et bruité, carte posée à (décalage, échelle), icône jaune."""
    rng = np.random.default_rng(graine)
    image = rng.integers(10, 60, (taille[1], taille[0], 3)).astype(np.uint8)
    sol = cv2.resize(carte.frequence, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_NEAREST) > 0.5
    x0, y0 = decalage
    zone = image[y0:y0 + sol.shape[0], x0:x0 + sol.shape[1]]
    zone[sol] = GRIS
    if icone_ref is not None:
        cx, cy = int(round(x0 + icone_ref[0] * echelle)), int(round(y0 + icone_ref[1] * echelle))
        cv2.circle(image, (cx, cy), rayon, JAUNE, 2)
        cv2.circle(image, (cx, cy), rayon - 2, (40, 60, 150), -1)
    return image


def point_de_sol(carte, n=0):
    ys, xs = np.nonzero(cv2.erode((carte.frequence > 0.5).astype(np.uint8), np.ones((9, 9), np.uint8)))
    i = (n * 7919) % len(xs)
    return float(xs[i]), float(ys[i])


class TestMinimap(unittest.TestCase):
    def test_coin_de_l_ecran(self):
        self.assertEqual(minimap.zone_coin(1920, 1200), (0, 60, 653, 605))   # bandes noires 16:10
        self.assertEqual(minimap.zone_coin(1920, 1080), (0, 0, 653, 605))
        self.assertEqual(minimap.zone_coin(2560, 1440)[2:], (870, 806))

    def test_calage_retrouve_echelle_et_decalage(self):
        carte = fausse_reference()
        image = fausse_minimap(carte)
        calage = minimap.caler([minimap.signer(image)], [carte])
        self.assertGreater(calage.score, minimap.SCORE_CALAGE)
        self.assertAlmostEqual(calage.echelle, 0.8, delta=0.01)
        mx, my = calage.en_metres(40 + 100 * 0.8, 30 + 50 * 0.8)
        self.assertAlmostEqual(mx, 100 * carte.metres_par_px, delta=0.8)
        self.assertAlmostEqual(my, 50 * carte.metres_par_px, delta=0.8)
        self.assertGreater(calage.visibilite(minimap.signer(image)), minimap.SCORE_VISIBLE)
        self.assertLess(calage.visibilite(minimap.signer(np.zeros_like(image))), minimap.SCORE_VISIBLE)

    def test_minimap_retournee_meme_position(self):
        """Côté défense, Valorant peut retourner la minimap (demi-tour) : la position rendue
        doit être la même que pour un joueur qui la voit à l'endroit."""
        carte = fausse_reference()
        variantes = [carte.tournee(q) for q in minimap.QUARTS]
        px, py = point_de_sol(carte, 3)
        image = fausse_minimap(carte, icone_ref=(px, py))
        calage = minimap.caler([minimap.signer(image)], variantes)
        self.assertEqual(calage.carte.quarts, 0)
        endroit = calage.en_metres(40 + px * 0.8, 30 + py * 0.8)
        retournee = np.ascontiguousarray(image[::-1, ::-1])
        h, l = image.shape[:2]
        calage = minimap.caler([minimap.signer(retournee)], variantes)
        self.assertEqual(calage.carte.quarts, 2)
        envers = calage.en_metres(l - 1 - (40 + px * 0.8), h - 1 - (30 + py * 0.8))
        self.assertLess(np.hypot(endroit[0] - envers[0], endroit[1] - envers[1]), 1.0)

    def test_quart_de_tour_meme_position(self):
        """Minimap affichée tournée d'un quart de tour (dans un sens ou l'autre) : même position."""
        carte = fausse_reference(taille=(300, 280))
        variantes = [carte.tournee(q) for q in minimap.QUARTS]
        px, py = point_de_sol(carte, 5)
        image = fausse_minimap(carte, icone_ref=(px, py))
        h, l = image.shape[:2]
        ix, iy = 40 + px * 0.8, 30 + py * 0.8
        attendu = minimap.caler([minimap.signer(image)], variantes).en_metres(ix, iy)
        for k, (jx, jy) in ((1, (iy, l - 1 - ix)), (3, (h - 1 - iy, ix))):
            tournee = np.ascontiguousarray(np.rot90(image, k))
            calage = minimap.caler([minimap.signer(tournee)], variantes)
            self.assertEqual(calage.carte.quarts, k)
            mx, my = calage.en_metres(jx, jy)
            self.assertLess(np.hypot(mx - attendu[0], my - attendu[1]), 1.0, k)

    def test_calage_sur_avec_avance(self):
        """Décor chargé derrière la minimap : ressemblance moyenne, mais carte loin devant les autres."""
        c = minimap.caler([minimap.signer(fausse_minimap(fausse_reference()))], [fausse_reference()])
        c.score, c.marge = 0.64, 0.11
        self.assertTrue(minimap.calage_sur(c))
        c.marge = 0.03
        self.assertFalse(minimap.calage_sur(c))
        c.score = 0.75
        self.assertTrue(minimap.calage_sur(c))

    def test_bonne_carte_parmi_plusieurs(self):
        cartes = [c.tournee(q) for g in range(1, 6) for c in [minimap.Carte(f"c{g}", fausse_reference(g).frequence, 120.0)]
                  for q in minimap.QUARTS]
        image = fausse_minimap(minimap.Carte("c3", fausse_reference(3).frequence, 120.0))
        calage = minimap.caler([minimap.signer(image)], cartes)
        self.assertEqual(calage.carte.nom, "c3")
        self.assertGreater(calage.score, minimap.SCORE_CALAGE)

    def test_cartes_livrees(self):
        """Toutes les cartes compétitives sont livrées, chacune dans les deux sens."""
        cartes = minimap.charger_cartes(Path(minimap.__file__).parent / "cartes")
        noms = {c.nom for c in cartes}
        for nom in ("ascent", "bind", "breeze", "haven", "icebox", "lotus", "split", "sunset"):
            self.assertIn(nom, noms)
        self.assertEqual(len(cartes), 4 * len(noms))
        for c in cartes:
            self.assertGreater(c.largeur_m, 80)
            self.assertLess(c.largeur_m, 200)

    def test_icone_toutes_tailles(self):
        image = np.full((120, 120, 3), GRIS, np.uint8)
        cv2.circle(image, (60, 50), 10, JAUNE, 2)
        cv2.circle(image, (60, 50), 8, (40, 60, 150), -1)
        x, y, score, second, rayon = minimap.trouver_icone_tous_rayons(image)
        self.assertLess(np.hypot(x - 60, y - 50), 1.0)
        self.assertIn(rayon, (9, 10, 11))
        self.assertGreater(score, minimap.SCORE_ICONE)


class TestMoteurIcone(unittest.TestCase):
    def setUp(self):
        self.carte = fausse_reference()
        self.moteur = MoteurIcone([self.carte])

    def image(self, n, **k):
        return fausse_minimap(self.carte, icone_ref=point_de_sol(self.carte, n), graine=n, **k)

    def caler(self, t=0.0):
        for i in range(3):
            r = self.moteur.traiter(self.image(0), t + 0.25 * i)
        return r

    def test_position_en_metres(self):
        r = self.caler()
        self.assertEqual(r.etat, "ok", r)
        px, py = point_de_sol(self.carte, 0)
        self.assertLess(np.hypot(r.x - px * self.carte.metres_par_px, r.y - py * self.carte.metres_par_px), 1.0)

    def test_minimap_perdue_puis_loin(self):
        self.caler()
        r = self.moteur.traiter(np.zeros((380, 420, 3), np.uint8), 1.0)
        self.assertEqual(r.etat, "fige")
        self.assertIsNotNone(r.x)
        r = self.moteur.traiter(np.zeros((380, 420, 3), np.uint8), 1.0 + FIGE + 0.5)
        self.assertEqual(r.etat, "fige")              # minimap cachée : on n'a pas bougé pour autant
        r = self.moteur.traiter(np.zeros((380, 420, 3), np.uint8), 1.0 + FIGE_CACHEE + 0.5)
        self.assertEqual(r.etat, "loin")
        self.assertIsNone(r.x)

    def test_menu_d_achat_garde_position_et_carte(self):
        """Phase d'achat : le menu cache la minimap pendant 30 s. On garde la position (on s'entend
        toujours) et on n'oublie pas la carte, même si le menu contient du gris."""
        r0 = self.caler()
        calage = self.moteur.calage
        rng = np.random.default_rng(7)
        for k in range(120):                                  # 30 s de menu, 4 images par seconde
            menu = rng.integers(60, 200, (380, 420, 3)).astype(np.uint8)
            menu[::7] = GRIS                                  # des bandes grises (fond du menu)
            r = self.moteur.traiter(menu, 1.0 + 0.25 * k)
            self.assertEqual(r.etat, "fige", k)
            self.assertAlmostEqual(r.x, r0.x)
        self.assertIs(self.moteur.calage, calage)
        r = self.moteur.traiter(self.image(0), 1.0 + 0.25 * 120)
        self.assertEqual(r.etat, "ok")

    def test_minimap_retournee_a_la_mi_temps(self):
        """Changement de camp : la minimap se retourne. Après quelques secondes, nouveau calage."""
        self.moteur = MoteurIcone([self.carte.tournee(q) for q in minimap.QUARTS])
        self.caler()
        px, py = point_de_sol(self.carte, 0)
        attendu = (px * self.carte.metres_par_px, py * self.carte.metres_par_px)
        retournee = np.ascontiguousarray(self.image(0)[::-1, ::-1])
        t, r = 1.0, None
        while t < 1.0 + RECALER_APRES + 6:
            r = self.moteur.traiter(retournee, t)
            if r.etat == "ok":
                break
            t += 0.25
        self.assertEqual(r.etat, "ok")
        self.assertEqual(self.moteur.calage.carte.quarts, 2)
        self.assertLess(np.hypot(r.x - attendu[0], r.y - attendu[1]), 1.0)

    def test_saut_a_confirmer(self):
        self.caler()
        loin_n = next(n for n in range(1, 50) if np.hypot(*np.subtract(point_de_sol(self.carte, n), point_de_sol(self.carte, 0))) * self.carte.metres_par_px > 20)
        etats = [self.moteur.traiter(self.image(loin_n), 1.0 + 0.25 * k).etat for k in range(CONFIRMER_SAUT)]
        self.assertEqual(etats[0], "douteux")
        self.assertEqual(etats[-1], "ok")

    def coequipier_sur_moi(self, decalage_ref=(0.0, 0.0), n=0, graine=0):
        """Notre icône à point_de_sol(n) + décalage, et un coéquipier (icône cyan) dessiné
        PAR-DESSUS, exactement au même endroit : notre anneau jaune est entièrement caché."""
        px, py = point_de_sol(self.carte, n)
        px, py = px + decalage_ref[0], py + decalage_ref[1]
        image = fausse_minimap(self.carte, icone_ref=(px, py), graine=graine)
        cx, cy = int(round(40 + px * 0.8)), int(round(30 + py * 0.8))
        cv2.circle(image, (cx, cy), 8, CYAN, 2)
        cv2.circle(image, (cx, cy), 6, (60, 90, 140), -1)
        return image, (px * self.carte.metres_par_px, py * self.carte.metres_par_px)

    def test_coequipier_colle_ne_nous_perd_pas(self):
        """Deux joueurs collés : l'icône du coéquipier cache la nôtre. On ne doit pas passer
        « loin de tout » (on n'entendrait plus personne) : on suit l'icône qui nous recouvre."""
        self.caler()
        for k in range(1, 30):                      # 7 s collés, en marchant ensemble
            t = 0.5 + 0.25 * k
            image, (vx, vy) = self.coequipier_sur_moi((min(k, 12) * 1.0, 0.0), graine=k)
            r = self.moteur.traiter(image, t)
            self.assertEqual(r.etat, "ok", (k, r))
            self.assertLess(np.hypot(r.x - vx, r.y - vy), 1.0, k)
        self.assertIn("coéquipier", r.message)
        # Il s'éloigne : notre anneau réapparaît là où on est, on le reprend
        px, py = point_de_sol(self.carte, 0)
        r = self.moteur.traiter(fausse_minimap(self.carte, icone_ref=(px + 12, py), graine=40), t + 0.25)
        self.assertEqual(r.etat, "ok")
        self.assertEqual(r.message, "")

    def test_coequipier_loin_ne_compte_pas(self):
        """Notre icône a disparu (mort...) et un coéquipier est ailleurs : on ne le prend pas pour nous."""
        self.caler()
        loin_n = next(n for n in range(1, 50) if np.hypot(*np.subtract(point_de_sol(self.carte, n), point_de_sol(self.carte, 0))) * self.carte.metres_par_px > 20)
        px, py = point_de_sol(self.carte, loin_n)
        image = fausse_minimap(self.carte, graine=3)
        cv2.circle(image, (int(round(40 + px * 0.8)), int(round(30 + py * 0.8))), 8, CYAN, 2)
        r = self.moteur.traiter(image, 1.0)
        self.assertEqual(r.etat, "douteux")
        r = self.moteur.traiter(image, 1.0 + FIGE + 0.5)
        self.assertEqual(r.etat, "loin")

    def test_icone_qui_deborde_sur_un_mur(self):
        """Joueur qui longe un mur : le centre de son icône déborde du sol (jusqu'à 8 px mesurés
        sur de vraies captures). L'icône doit quand même être acceptée."""
        self.caler()
        sol = (self.carte.frequence > 0.5).astype(np.uint8)
        bord = np.argwhere((sol == 0) & (cv2.dilate(sol, np.ones((15, 15), np.uint8)) > 0))
        y, x = bord[len(bord) // 2]                      # ~7 px de référence hors du sol
        px, py = point_de_sol(self.carte, 0)
        moteur = MoteurIcone([self.carte])
        for i in range(3):
            moteur.traiter(self.image(0), 0.25 * i)
        image = fausse_minimap(self.carte, icone_ref=(float(x), float(y)), graine=5)
        etats = [moteur.traiter(image, 5.0 + 0.25 * k).etat for k in range(4)]
        self.assertEqual(etats[-1], "ok", etats)

    def test_coequipier_qui_arrive_apres_coup_ne_nous_emporte_pas(self):
        """Notre icône a disparu (mort) ; 2 s plus tard un coéquipier passe sur notre corps :
        on ne doit pas se mettre à le suivre (sinon on l'entendrait à fond où qu'il aille)."""
        self.caler()
        px, py = point_de_sol(self.carte, 0)
        vide = fausse_minimap(self.carte, graine=8)
        self.moteur.traiter(vide, 1.0)
        image = fausse_minimap(self.carte, graine=9)
        cx, cy = int(round(40 + px * 0.8)), int(round(30 + py * 0.8))
        cv2.circle(image, (cx, cy), 8, CYAN, 2)
        cv2.circle(image, (cx, cy), 6, (60, 90, 140), -1)
        r = self.moteur.traiter(image, 2.5)
        self.assertNotIn("coéquipier", r.message)
        self.assertNotEqual(r.etat, "ok")

    def test_changement_de_taille_d_image(self):
        """La fenêtre du jeu change de taille (résolution) : pas de plantage, on recale."""
        self.caler()
        petite = cv2.resize(self.image(0), None, fx=0.9, fy=0.9)
        for k in range(12):
            self.moteur.traiter(petite, 1.0 + 0.25 * k)      # ne doit pas lever d'erreur

    def test_pause(self):
        self.caler()
        r = self.moteur.absent(1.0, "en pause", etat="loin")
        self.assertEqual(r.etat, "loin")


class TestLiaisonTientBon(unittest.TestCase):
    def test_erreur_inattendue_ne_coupe_pas_la_liaison(self):
        """Une erreur imprévue pendant la connexion au salon ne doit pas arrêter le fil pour de bon
        (sinon le site affiche « Logiciel non lancé » alors que le logiciel tourne)."""
        from logiciel import liaison as module
        appels = []

        def session(self, serveur, liaison, generation):
            appels.append(1)
            raise ValueError("message bizarre du serveur")

        with mock.patch.object(module.Liaison, "_session", session):
            l = module.Liaison("https://exemple.invalid", "ABCDEF-1234")
            try:
                fin = time.monotonic() + 8
                while len(appels) < 2 and time.monotonic() < fin:
                    time.sleep(0.1)
                self.assertGreaterEqual(len(appels), 2)
                self.assertEqual(l.etat, "coupe")
            finally:
                l.arreter()


class CaptureFixe:
    def coin(self):
        return None, "Valorant n'est pas lancé (ou est réduit)."


class TestFenetreLocale(unittest.TestCase):
    """La petite page du logiciel n'écoute que ce PC, et seuls notre fenêtre et notre site
    peuvent la commander (un autre site ouvert dans le navigateur ne doit rien pouvoir faire)."""

    def setUp(self):
        self.dossier = TemporaryDirectory()
        self.app = appli.Application(CaptureFixe(), Path(self.dossier.name), "http://127.0.0.1:8787")
        self.app.liaison.arreter()     # pas de vraie connexion au serveur : les états sont posés par les tests
        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), appli.creer_gestionnaire(self.app))
        self.port = self.serveur.server_address[1]
        self.anciens_hotes = appli.HOTES_LOCAUX
        appli.HOTES_LOCAUX = {f"127.0.0.1:{self.port}"}
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def tearDown(self):
        self.serveur.shutdown()
        self.serveur.server_close()
        self.app.liaison.arreter()
        appli.HOTES_LOCAUX = self.anciens_hotes
        self.dossier.cleanup()

    def requete(self, chemin, donnees=None, entetes=None, methode=None):
        corps = None if donnees is None else json.dumps(donnees).encode()
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{chemin}", corps, entetes or {}, method=methode)
        if corps is not None:
            r.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(r, timeout=5) as rep:
                return rep.status, dict(rep.headers), rep.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_minimap_non_reconnue_gardee(self):
        """Carte pas reconnue : l'image du coin de l'écran est gardée (une fois par minute) et le
        rapport de bug le signale, pour savoir ce que le logiciel a vu."""
        from logiciel.position import Resultat
        self.app.dernier_coin = np.full((50, 60, 3), 90, np.uint8)
        fichier = Path(self.dossier.name) / "minimap-non-reconnue.png"
        self.app.garder_minimap_inconnue(Resultat("ok", message=""), 0.0)
        self.assertFalse(fichier.exists())
        with self.assertLogs(level="INFO") as traces:
            self.app.garder_minimap_inconnue(Resultat("cherche", message="carte non reconnue (la plus proche : ascent, 0.61)"), 10.0)
        self.assertTrue(fichier.exists())
        self.assertIn("ascent", "\n".join(traces.output))
        self.assertIn("minimap-non-reconnue.png", self.app.rapport())

    def test_etat_seulement_pour_la_fenetre(self):
        self.assertEqual(self.requete("/api/etat")[0], 403)
        statut, _, corps = self.requete("/api/etat", entetes={"X-Proximity-Chat": "1"})
        self.assertEqual(statut, 200)
        self.assertIn("position", json.loads(corps))
        autre = {"X-Proximity-Chat": "1", "Origin": "https://mechant.example"}
        self.assertEqual(self.requete("/api/pause", {"pause": True}, autre)[0], 403)
        self.assertFalse(self.app.pause)

    def test_rapport_de_bug_seulement_pour_la_fenetre(self):
        self.assertEqual(self.requete("/api/rapport")[0], 403)
        autre = {"X-Proximity-Chat": "1", "Origin": "https://mechant.example"}
        self.assertEqual(self.requete("/api/rapport", entetes=autre)[0], 403)
        statut, _, corps = self.requete("/api/rapport", entetes={"X-Proximity-Chat": "1"})
        self.assertEqual(statut, 200)
        texte = json.loads(corps)["texte"]
        self.assertIn("Rapport de bug Proximity Chat", texte)
        self.assertIn("Version : ", texte)
        self.assertEqual(self.requete("/api/ouvrir-journal", {}, autre)[0], 403)
        html = (Path(appli.__file__).parent / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="btn-rapport"', html)

    def test_liaison_par_notre_site_seulement(self):
        statut, _, _ = self.requete("/lier", {"liaison": "ABCDEF1234"}, {"Origin": "https://mechant.example"})
        self.assertEqual(statut, 403)
        self.assertEqual(self.app.config["liaison"], "")
        statut, entetes, _ = self.requete("/lier", {"liaison": "abcdef-1234"}, {"Origin": "http://127.0.0.1:8787"})
        self.assertEqual(statut, 200)
        self.assertEqual(entetes.get("Access-Control-Allow-Origin"), "http://127.0.0.1:8787")
        self.assertEqual(self.app.config["liaison"], "ABCDEF1234")
        self.assertEqual(json.loads((Path(self.dossier.name) / "config.json").read_text(encoding="utf-8"))["liaison"], "ABCDEF1234")
        statut, entetes, _ = self.requete("/lier", entetes={"Origin": "http://127.0.0.1:8787",
                                                            "Access-Control-Request-Private-Network": "true"}, methode="OPTIONS")
        self.assertEqual(statut, 204)
        self.assertEqual(entetes.get("Access-Control-Allow-Private-Network"), "true")

    def test_nouvelle_et_ancienne_adresse_du_site(self):
        self.assertEqual(appli.SERVEUR_DEFAUT, "https://proximitychat.fr")
        for origine, code in (("https://proximitychat.fr", "AAAAAA1111"), ("https://www.proximitychat.fr", "BBBBBB2222"),
                              ("https://proximity-chat-valorant.luno378.workers.dev", "CCCCCC3333")):
            self.app.liaison.change_a -= 60
            statut, entetes, _ = self.requete("/lier", {"liaison": code}, {"Origin": origine})
            self.assertEqual(statut, 200, origine)
            self.assertEqual(entetes.get("Access-Control-Allow-Origin"), origine)
            self.assertEqual(self.app.config["serveur"], origine)
        self.assertEqual(self.requete("/lier", {"liaison": "DDDDDD4444"}, {"Origin": "https://proximitychat.fr.mechant.example"})[0], 403)

    def test_autre_onglet_ne_vole_pas_le_logiciel(self):
        site = {"Origin": "http://127.0.0.1:8787"}
        li = self.app.liaison
        self.assertEqual(self.requete("/lier", {"liaison": "AAAAAA1111", "auto": True}, site)[0], 200)
        generation = li._generation
        # Juste après une liaison : protégée, le temps de savoir si la page du salon est ouverte
        self.assertEqual(self.requete("/lier", {"liaison": "BBBBBB2222", "auto": True}, site)[0], 409)
        li.change_a -= 60
        li.etat, li.navigateur = "relie", True              # salon ouvert dans un onglet
        statut, _, corps = self.requete("/lier", {"liaison": "BBBBBB2222", "auto": True}, site)
        self.assertEqual(statut, 409)
        self.assertTrue(json.loads(corps)["occupe"])
        self.assertEqual(self.app.config["liaison"], "AAAAAA1111")
        # Le même code redonné : accepté, et surtout pas de reconnexion
        self.assertEqual(self.requete("/lier", {"liaison": "AAAAAA1111", "auto": True}, site)[0], 200)
        self.assertEqual(li._generation, generation)
        # Clic sur « Relier automatiquement » (pas auto) : toujours accepté
        self.assertEqual(self.requete("/lier", {"liaison": "BBBBBB2222"}, site)[0], 200)
        self.assertEqual(self.app.config["liaison"], "BBBBBB2222")
        li.change_a -= 60
        li.etat, li.navigateur = "relie", False             # onglet fermé : on peut changer
        self.assertEqual(self.requete("/lier", {"liaison": "CCCCCC3333", "auto": True}, site)[0], 200)
        self.assertEqual(self.app.config["liaison"], "CCCCCC3333")

    def test_se_delier_empeche_la_liaison_automatique(self):
        site = {"Origin": "http://127.0.0.1:8787"}
        self.assertEqual(self.requete("/lier", {"liaison": "AAAAAA1111", "auto": True}, site)[0], 200)
        self.assertEqual(self.requete("/api/delier", {}, {"X-Proximity-Chat": "1"})[0], 200)
        statut, _, corps = self.requete("/lier", {"liaison": "AAAAAA1111", "auto": True}, site)
        self.assertEqual(statut, 409)                     # la page encore ouverte ne le reprend pas toute seule
        self.assertTrue(json.loads(corps)["delie"])
        self.assertEqual(self.app.config["liaison"], "")
        self.assertEqual(self.requete("/lier", {"liaison": "AAAAAA1111"}, site)[0], 200)   # bouton « Relier » : oui
        self.assertEqual(self.app.config["liaison"], "AAAAAA1111")
        # Un autre salon ouvert ensuite se relie normalement
        self.requete("/api/delier", {}, {"X-Proximity-Chat": "1"})
        self.assertEqual(self.requete("/lier", {"liaison": "BBBBBB2222", "auto": True}, site)[0], 200)

    def test_redemarrage_sans_vieux_salon(self):
        self.requete("/lier", {"liaison": "AAAAAA1111"}, {"Origin": "http://127.0.0.1:8787"})
        self.app.liaison.arreter()
        relance = appli.Application(CaptureFixe(), Path(self.dossier.name), "http://127.0.0.1:8787")
        relance.liaison.arreter()
        self.assertEqual(relance.liaison.liaison, "")
        self.assertEqual(relance.config["liaison"], "")

    def test_logiciel_installe_refuse_le_site_d_essai(self):
        import subprocess, sys
        code = ("import sys; sys.frozen = True\n"
                "from logiciel import app\n"
                "print('http://127.0.0.1:8787' in app.ORIGINES_SITE, 'https://proximitychat.fr' in app.ORIGINES_SITE)")
        sortie = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                cwd=Path(appli.__file__).parent.parent).stdout.split()
        self.assertEqual(sortie, ["False", "True"])

    def test_code_tape_va_au_site_officiel(self):
        self.requete("/lier", {"liaison": "AAAAAA1111"}, {"Origin": "http://localhost:8787"})   # site de test
        self.assertEqual(self.app.config["serveur"], "http://localhost:8787")
        statut, _, _ = self.requete("/api/lier", {"code": "BBBBBB-2222"}, {"X-Proximity-Chat": "1"})
        self.assertEqual(statut, 200)
        self.assertEqual(self.app.config["serveur"], "http://127.0.0.1:8787")     # celui de --serveur
        self.assertEqual(self.app.liaison.serveur, "http://127.0.0.1:8787")

    def test_pas_de_fichier_hors_de_l_interface(self):
        self.assertEqual(self.requete("/../app.py")[0], 404)
        self.assertEqual(self.requete("/%2e%2e/liaison.py")[0], 404)

    def test_fenetre_du_logiciel(self):
        """Page de la fenêtre : icône, code de liaison complet, classes que app.js change vraiment."""
        import re
        racine = Path(__file__).resolve().parents[1]
        page = self.requete("/")[2].decode("utf-8")
        css = (racine / "logiciel/ui/style.css").read_text(encoding="utf-8")
        # Même icône que le site, servie à la fenêtre (onglet et barre des tâches)
        self.assertIn('href="favicon.svg"', page)
        statut, entetes, corps = self.requete("/favicon.svg")
        self.assertEqual(statut, 200)
        self.assertIn("svg", entetes["Content-Type"])
        self.assertEqual(corps, (racine / "site/public/favicon.svg").read_bytes())
        # Le code de liaison fait 10 caractères + un tiret (K7P2QX-8F3A) : la case doit tout accepter
        case = re.search(r'<input id="champ-code-liaison"[^>]*>', page).group(0)
        self.assertGreaterEqual(int(re.search(r'maxlength="(\d+)"', case).group(1)), 11)
        # app.js met li.actif / li.fait sur l'indicateur d'étapes : le style doit utiliser ces noms-là
        self.assertIn('<li class="actif"', page)
        self.assertIn(".etapes > li.actif", css)
        self.assertIn(".etapes > li.fait", css)
        # app.js enlève toutes les classes « badge--… » à chaque mise à jour : la grande taille n'en est pas une
        self.assertNotIn("badge--grand", page)
        self.assertIn(".badge-grand", css)

    def test_lien_discord_pour_l_aide(self):
        """Le Discord (aide et bugs) est proposé dans le logiciel et sur toutes les pages du site."""
        racine = Path(__file__).resolve().parents[1]
        discord = "https://discord.gg/DetUHZGnwx"
        self.assertIn(discord, self.requete("/")[2].decode("utf-8"))
        for page in ("index", "salon", "verifier", "transparence", "demo-salon", "404"):
            self.assertIn(discord, (racine / f"site/public/{page}.html").read_text(encoding="utf-8"), page)

    def test_petit_message_a_l_ouverture(self):
        """Le message « tag @luno_378 » s'affiche dans le logiciel et sur le site : même script aux deux endroits."""
        racine = Path(__file__).resolve().parents[1]
        site, logiciel = racine / "site/public/js/message-luno.js", racine / "logiciel/ui/message-luno.js"
        self.assertEqual(site.read_bytes(), logiciel.read_bytes(), "les deux copies de message-luno.js ont divergé")
        self.assertIn("@luno_378", site.read_text(encoding="utf-8"))
        statut, entetes, corps = self.requete("/message-luno.js")
        self.assertEqual(statut, 200)
        self.assertIn("javascript", entetes["Content-Type"])
        self.assertEqual(corps, logiciel.read_bytes())
        self.assertIn('src="message-luno.js"', self.requete("/")[2].decode("utf-8"))
        for page in ("index", "salon", "verifier", "transparence"):
            html = (racine / f"site/public/{page}.html").read_text(encoding="utf-8")
            self.assertIn('src="/js/message-luno.js"', html, page)
        for css in (racine / "site/public/css/style.css", racine / "logiciel/ui/style.css"):
            self.assertIn(".mot-luno__boite", css.read_text(encoding="utf-8"), css)
            self.assertIn("var(--duree-message, 3s)", css.read_text(encoding="utf-8"), css)
        # 5 secondes dans le logiciel, 3 (par défaut) sur le site
        self.assertIn('src="message-luno.js" data-duree="5"', self.requete("/")[2].decode("utf-8"))
        self.assertIn("|| 3;", site.read_text(encoding="utf-8"))
        for page in ("index", "salon", "verifier", "transparence"):
            self.assertNotIn("data-duree", (racine / f"site/public/{page}.html").read_text(encoding="utf-8"), page)


if __name__ == "__main__":
    unittest.main()
