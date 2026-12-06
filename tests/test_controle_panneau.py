"""Panneau de contrôle : modes, morts, attribution par clic, et serveur web.

    python -m unittest discover tests -v
"""

import http.client
import io
import json
import socket
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.controle import CONFIRMER_MORT, POINT_COMMUN, Controle  # noqa: E402
from proximite.panneau import Panneau, resumer_partie  # noqa: E402
from proximite.suivi import Suivi  # noqa: E402


@dataclass
class D:
    nx: float
    ny: float
    couleur: str = "rouge"


class TestControle(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(["Alice", "Bob"])

    def test_commandes_invalides_refusees(self):
        for commande in ({}, {"action": "voler"}, {"action": "mode", "valeur": "fete"},
                         {"action": "etat", "nom": "Zoe", "valeur": "mort"},
                         {"action": "etat", "nom": "Alice", "valeur": "zombie"},
                         {"action": "attribuer", "nom": "Alice"},
                         {"action": "attribuer", "nom": "Alice", "nx": "abc", "ny": 0.5},
                         {"action": "attribuer", "nom": "Alice", "nx": float("nan"), "ny": 0.5},
                         {"action": "attribuer", "nom": "Zoe", "nx": 0.5, "ny": 0.5},
                         {"action": "ajouter", "nom": "   "}, {"action": "ajouter", "nom": "x" * 40}):
            with self.subTest(commande=commande):
                self.assertIsNotNone(self.controle.envoyer(commande))
        self.assertTrue(self.controle.commandes.empty())

    def test_rien_ne_change_avant_traiter(self):
        self.assertIsNone(self.controle.envoyer({"action": "mode", "valeur": "silence"}))
        self.assertEqual(self.controle.instantane()["mode"], "proximite")
        self.assertEqual(self.controle.traiter(Suivi(), []), ["Mode : silence"])
        self.assertEqual(self.controle.instantane()["mode"], "silence")

    def test_modes(self):
        vus = {"Alice": (0.1, 0.1), "Bob": (0.9, 0.9)}
        self.assertEqual(self.controle.appliquer(vus), (vus, set()))
        self.controle.envoyer({"action": "mode", "valeur": "tous"})
        self.controle.traiter(Suivi(), [])
        # même Bob, pas vu en ce moment, est mis au point commun : tout le monde s'entend
        self.assertEqual(self.controle.appliquer({"Alice": (0.1, 0.1)}),
                         ({"Alice": POINT_COMMUN, "Bob": POINT_COMMUN}, set()))
        self.controle.envoyer({"action": "mode", "valeur": "silence"})
        self.controle.traiter(Suivi(), [])
        self.assertEqual(self.controle.appliquer(vus), ({}, {"Alice", "Bob"}))

    def test_mort_dans_chaque_mode(self):
        self.controle.envoyer({"action": "etat", "nom": "alice", "valeur": "mort"})  # casse différente
        self.controle.traiter(Suivi(), [])
        vus = {"Alice": (0.1, 0.1), "Bob": (0.9, 0.9)}
        self.assertEqual(self.controle.appliquer(vus), ({"Bob": (0.9, 0.9)}, {"Alice"}))
        self.controle.envoyer({"action": "mode", "valeur": "tous"})
        self.controle.traiter(Suivi(), [])
        self.assertEqual(self.controle.appliquer(vus), ({"Bob": POINT_COMMUN}, {"Alice"}))
        self.controle.envoyer({"action": "etat", "nom": "Alice", "valeur": "vivant"})
        self.controle.traiter(Suivi(), [])
        self.assertEqual(self.controle.appliquer(vus)[1], set())

    def test_attribuer_par_clic(self):
        suivi = Suivi()
        icones = [D(0.30, 0.30), D(0.70, 0.70)]
        self.controle.envoyer({"action": "attribuer", "nom": "Alice", "nx": 0.32, "ny": 0.29})
        self.controle.envoyer({"action": "attribuer", "nom": "Bob", "nx": 0.5, "ny": 0.5})  # dans le vide
        messages = self.controle.traiter(suivi, icones)
        self.assertEqual(messages, ["Alice placé"])          # Bob : on réessaie un moment
        for _ in range(10):
            messages += self.controle.traiter(suivi, icones)
        self.assertEqual(len(messages), 2)
        self.assertIn("Pas d'icône à cet endroit pour Bob", messages[1])
        self.assertEqual(list(suivi.pistes), ["Alice"])
        self.controle.envoyer({"action": "retirer", "nom": "ALICE"})
        self.controle.traiter(suivi, icones)
        self.assertEqual(list(suivi.pistes), [])

    def test_ajouter_sans_doublon(self):
        self.controle.envoyer({"action": "ajouter", "nom": "  Chloé   Martin "})
        self.controle.envoyer({"action": "ajouter", "nom": "chloé martin"})
        self.controle.envoyer({"action": "ajouter", "nom": "BOB"})
        self.controle.traiter(Suivi(), [])
        etat = self.controle.instantane()
        self.assertEqual(etat["joueurs"], ["Alice", "Bob", "Chloé Martin"])
        self.assertEqual(etat["etats"]["Chloé Martin"], "vivant")

    def test_simulateur_place_librement(self):
        places = {}
        self.controle.envoyer({"action": "attribuer", "nom": "Bob", "nx": 1.7, "ny": 0.4})
        self.controle.envoyer({"action": "ajouter", "nom": "Chloe"})
        self.controle.envoyer({"action": "retirer", "nom": "Bob"})  # sans suivi : pas de plantage
        self.controle.traiter(None, [], placer_libre=lambda n, x, y: places.__setitem__(n, (x, y)))
        self.assertEqual(places, {"Bob": (1.0, 0.4), "Chloe": (0.5, 0.5)})


class TestDirectionSuivie(unittest.TestCase):
    def test_derniere_direction_gardee(self):
        suivi = Suivi()
        icone = D(0.5, 0.5, "rouge")
        suivi.attribuer("Alice", icone)
        icone.direction = 90.0
        suivi.mettre_a_jour([icone])
        self.assertEqual(suivi.directions(), {"Alice": 90.0})
        icone.direction = None                     # pointe cachée : on garde la dernière
        suivi.mettre_a_jour([icone])
        self.assertEqual(suivi.directions(), {"Alice": 90.0})


class TestClicReessaye(unittest.TestCase):
    def test_icone_pas_vue_au_moment_du_clic(self):
        c = Controle(["Luno"])
        suivi = Suivi()
        c.envoyer({"action": "attribuer", "nom": "Luno", "nx": 0.5, "ny": 0.1})
        self.assertEqual(c.traiter(suivi, []), [])               # pas d'icône à cette capture
        self.assertEqual(c.traiter(suivi, []), [])
        self.assertEqual(c.traiter(suivi, [D(0.52, 0.11, "cyan")]), ["Luno placé"])   # elle revient
        self.assertIn("Luno", suivi.pistes)

    def test_abandon_au_bout_de_2_secondes(self):
        c = Controle(["Luno"])
        c.envoyer({"action": "attribuer", "nom": "Luno", "nx": 0.5, "ny": 0.1})
        messages = []
        for _ in range(12):
            messages += c.traiter(Suivi(), [])
        self.assertEqual(len(messages), 1)
        self.assertIn("Pas d'icône", messages[0])


class TestLimiteJoueurs(unittest.TestCase):
    def test_pas_plus_de_joueurs_max(self):
        from proximite.controle import JOUEURS_MAX
        controle = Controle([f"J{k}" for k in range(JOUEURS_MAX)])
        self.assertIn("trop de joueurs", controle.envoyer({"action": "ajouter", "nom": "Encore un"}))
        self.assertIsNone(controle.envoyer({"action": "ajouter", "nom": "J3"}))   # déjà là : pas d'erreur
        self.assertEqual(len(controle.instantane()["joueurs"]), JOUEURS_MAX)


class TestCodeRetenu(unittest.TestCase):
    def test_code_retenu_d_un_lancement_a_l_autre(self):
        import tempfile
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "salon.json"
            controle = Controle(fichier_salon=fichier)
            self.assertIsNone(controle.instantane()["code"])
            controle.envoyer({"action": "code", "valeur": "choisir", "code": "banane42"})
            controle.traiter(None, [])
            self.assertEqual(Controle(fichier_salon=fichier).instantane()["code"], "banane42")
            controle.envoyer({"action": "code", "valeur": "aucun"})
            controle.traiter(None, [])
            self.assertIsNone(Controle(fichier_salon=fichier).instantane()["code"])
            fichier.write_text("{abîmé", encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(Controle(fichier_salon=fichier).instantane()["code"])

    def test_code_au_demarrage(self):
        controle = Controle()
        controle.definir_code("abcd1234")
        self.assertEqual(controle.instantane()["code"], "abcd1234")
        with self.assertRaises(SystemExit):
            controle.definir_code("a b")


class TestErreursObservateur(unittest.TestCase):
    """Une erreur pendant une capture est affichée une fois, et la partie continue."""

    def test_affichee_une_fois_puis_ok(self):
        from observateur import Erreurs
        lignes = []
        erreurs = Erreurs(lignes.append)
        for _ in range(7):
            try:
                raise ValueError("couleurs.json abîmé")
            except ValueError as e:
                erreurs.signaler(e)
        self.assertEqual(len(lignes), 1)
        self.assertIn("ValueError: couleurs.json abîmé", lignes[0])
        erreurs.ok()
        self.assertIn("ça remarche après 7", lignes[-1])
        self.assertEqual(erreurs.suite, 0)


class TestSupprimer(unittest.TestCase):
    def test_supprimer_un_joueur(self):
        c = Controle(["Alice", "Bob"])
        c.envoyer({"action": "etat", "nom": "Bob", "valeur": "mort"})
        self.assertIsNone(c.envoyer({"action": "supprimer", "nom": "bob"}))   # écrit autrement
        enleves = []
        messages = c.traiter(None, [], supprimer_libre=enleves.append)
        self.assertEqual(c.instantane()["joueurs"], ["Alice"])
        self.assertNotIn("Bob", c.instantane()["etats"])
        self.assertEqual(enleves, ["Bob"])
        self.assertIn("Joueur supprimé : Bob", messages)
        self.assertIsNotNone(c.envoyer({"action": "supprimer", "nom": "Bob"}))   # plus là

    def test_double_clic_sans_erreur(self):
        c = Controle(["Alice"])
        c.envoyer({"action": "supprimer", "nom": "Alice"})
        c.envoyer({"action": "supprimer", "nom": "Alice"})   # validé avant la 1re suppression
        c.traiter(None, [])
        self.assertEqual(c.instantane()["joueurs"], [])


class TestReglagesSon(unittest.TestCase):
    def test_defaut_et_changement(self):
        c = Controle(["Alice"])
        self.assertEqual(c.instantane()["son"]["portee"], 6.0)
        self.assertIsNone(c.envoyer({"action": "son", "portee": 12, "plein": 4, "courbe": "forte",
                                     "morts_ecoutent": True}))
        self.assertEqual(c.instantane()["son"]["portee"], 6.0)   # pas avant traiter()
        messages = c.traiter(None, [])
        son = c.instantane()["son"]
        self.assertEqual((son["plein"], son["portee"], son["courbe"], son["morts_ecoutent"]),
                         (4.0, 12.0, "forte", True))
        self.assertIn("12 m", messages[0])

    def test_refus(self):
        c = Controle()
        for mauvais in ({"portee": "loin"}, {"portee": 500}, {"plein": -1}, {"courbe": "carree"},
                        {"morts_entre_eux": "oui"}, {"portee": float("nan")}, {"portee": 0.1}):
            self.assertIsNotNone(c.envoyer(dict(mauvais, action="son")), mauvais)

    def test_retenus_d_un_lancement_a_l_autre(self):
        import tempfile
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "son.json"
            c = Controle(fichier_son=fichier)
            c.envoyer({"action": "son", "portee": 15, "plein": 4.5, "courbe": "douce"})
            c.traiter(None, [])
            relance = Controle(fichier_son=fichier)          # l'observateur redémarre
            self.assertEqual((relance.son["portee"], relance.son["plein"], relance.son["courbe"]),
                             (15.0, 4.5, "douce"))
            fichier.write_text("{abîmé", encoding="utf-8")   # fichier abîmé : réglages de départ
            with redirect_stdout(io.StringIO()):
                self.assertEqual(Controle(fichier_son=fichier).son["portee"], 6.0)

    def test_plein_toujours_plus_petit_que_la_portee(self):
        c = Controle()
        c.regler_son({"portee": 3})                  # plein (2 m) reste dessous
        self.assertEqual((c.son["plein"], c.son["portee"]), (2.0, 3.0))
        c.regler_son({"portee": 1.5})                # plein descend
        self.assertEqual((c.son["plein"], c.son["portee"]), (1.0, 1.5))
        c.regler_son({"plein": 10})                  # portée monte
        self.assertEqual((c.son["plein"], c.son["portee"]), (10.0, 10.5))


class TestMortsAutomatiques(unittest.TestCase):
    """Grande carte : une croix là où un joueur a disparu -> il passe mort tout seul."""

    def setUp(self):
        self.controle = Controle(["Alice", "Bob"])
        self.suivi = Suivi()
        self.suivi.attribuer("Alice", D(0.30, 0.30, "cyan"))
        self.suivi.attribuer("Bob", D(0.70, 0.70, "rouge"))

    def croix(self, nx, ny, couleur):
        return D(nx, ny, couleur)

    def test_croix_au_dernier_endroit(self):
        vus = self.suivi.mettre_a_jour([D(0.70, 0.70, "rouge")])        # Alice a disparu
        messages = []
        for _ in range(CONFIRMER_MORT):   # mort confirmée si on ne la revoit pas pendant ~1 s
            self.assertEqual(self.controle.etats["Alice"], "vivant")
            messages += self.controle.morts_vues([self.croix(0.31, 0.30, "cyan")], self.suivi.pistes, vus)
        self.assertEqual(self.controle.etats, {"Alice": "mort", "Bob": "vivant"})
        self.assertEqual(len(messages), 1)
        # La croix reste à l'écran : pas de nouveau message
        self.assertEqual(self.controle.morts_vues([self.croix(0.31, 0.30, "cyan")], self.suivi.pistes, vus), [])

    def test_croix_d_un_autre_et_elle_reapparait(self):
        # Vu en vraie partie : un joueur hors salon meurt là où Alice vient de clignoter ;
        # Alice réapparaît aussitôt : elle n'est pas morte
        vus = self.suivi.mettre_a_jour([D(0.70, 0.70, "rouge")])
        self.controle.morts_vues([self.croix(0.31, 0.30, "cyan")], self.suivi.pistes, vus)
        vus = self.suivi.mettre_a_jour([D(0.30, 0.30, "cyan"), D(0.70, 0.70, "rouge")])
        for _ in range(10):
            self.controle.morts_vues([self.croix(0.31, 0.30, "cyan")], self.suivi.pistes, vus)
        self.assertEqual(self.controle.etats["Alice"], "vivant")

    def test_pas_un_joueur_encore_visible_ni_l_autre_equipe(self):
        vus = self.suivi.mettre_a_jour([D(0.30, 0.30, "cyan"), D(0.70, 0.70, "rouge")])
        self.controle.morts_vues([self.croix(0.31, 0.30, "cyan")], self.suivi.pistes, vus)   # Alice est là
        vus = self.suivi.mettre_a_jour([D(0.30, 0.30, "cyan")])
        self.controle.morts_vues([self.croix(0.71, 0.70, "cyan")], self.suivi.pistes, vus)   # mauvaise couleur
        self.controle.morts_vues([self.croix(0.50, 0.50, "rouge")], self.suivi.pistes, vus)  # trop loin
        self.assertEqual(self.controle.etats, {"Alice": "vivant", "Bob": "vivant"})

    def test_remis_vivant_la_croix_ne_le_retue_pas(self):
        vus = self.suivi.mettre_a_jour([])
        for _ in range(CONFIRMER_MORT):
            self.controle.morts_vues([self.croix(0.30, 0.30, "cyan")], self.suivi.pistes, vus)
        self.assertEqual(self.controle.etats["Alice"], "mort")
        self.controle.envoyer({"action": "etat", "nom": "Alice", "valeur": "vivant"})  # l'organisateur
        self.controle.traiter(self.suivi, [])
        self.controle.morts_vues([self.croix(0.30, 0.30, "cyan")], self.suivi.pistes, vus)
        self.assertEqual(self.controle.etats["Alice"], "vivant")

    def test_croix_oubliee_a_la_manche_suivante(self):
        vus = self.suivi.mettre_a_jour([])
        for _ in range(CONFIRMER_MORT):
            self.controle.morts_vues([self.croix(0.30, 0.30, "cyan")], self.suivi.pistes, vus)
        self.controle.etats["Alice"] = "vivant"
        for _ in range(40):                                     # plus de croix : nouvelle manche
            self.controle.morts_vues([], self.suivi.pistes, vus)
        for _ in range(CONFIRMER_MORT):
            self.controle.morts_vues([self.croix(0.30, 0.30, "cyan")], self.suivi.pistes, vus)
        self.assertEqual(self.controle.etats["Alice"], "mort")


class TestResumer(unittest.TestCase):
    def test_anomalies(self):
        controle = Controle(["Alice", "Bob", "Chloe"])
        etat = resumer_partie(controle, ["alice", "Alcie", "Bob", "bob ", None, None],
                              places={"Alice": 1, "Bob": 1}, vus={"Alice": 1}, info="ok")
        lignes = {l["nom"]: l for l in etat["liste"]}
        self.assertEqual((lignes["Alice"]["connecte"], lignes["Alice"]["place"], lignes["Alice"]["vu"]),
                         (True, True, True))
        self.assertEqual((lignes["Bob"]["place"], lignes["Bob"]["vu"]), (True, False))
        self.assertFalse(lignes["Chloe"]["connecte"])
        self.assertEqual(etat["inconnus"], ["Alcie"])          # faute de frappe repérée
        self.assertEqual(etat["doublons"], ["Bob", "bob "])     # deux PC sous le même nom
        self.assertEqual(etat["anonymes"], 2)                   # anciens joueur.py


class TestPanneauWeb(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(["Alice"])
        self.panneau = Panneau(self.controle, 0)   # port 0 : un port libre au hasard

    def tearDown(self):
        self.panneau.fermer()

    def requete(self, methode, chemin, corps=None, type_contenu="application/json"):
        connexion = http.client.HTTPConnection("127.0.0.1", self.panneau.port, timeout=5)
        entetes = {"Content-Type": type_contenu} if corps is not None else {}
        connexion.request(methode, chemin, body=corps, headers=entetes)
        reponse = connexion.getresponse()
        resultat = reponse.status, reponse.getheader("Content-Type"), reponse.read()
        connexion.close()
        return resultat

    def test_pages(self):
        code, type_contenu, contenu = self.requete("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", type_contenu)
        self.assertIn(b"/commande", contenu)
        self.assertEqual(self.requete("GET", "/minimap.jpg")[0], 404)   # pas encore d'image
        self.panneau.publier(np.zeros((40, 40, 3), np.uint8), {"info": "test"})
        code, type_contenu, contenu = self.requete("GET", "/minimap.jpg?t=123")
        self.assertEqual((code, type_contenu, contenu[:2]), (200, "image/jpeg", b"\xff\xd8"))
        etat = json.loads(self.requete("GET", "/etat")[2])
        self.assertEqual((etat["info"], etat["joueurs"], etat["mode"]), ("test", ["Alice"], "proximite"))
        self.assertEqual(self.requete("GET", "/../config/calibration.json")[0], 404)

    def test_commandes(self):
        ok = self.requete("POST", "/commande", json.dumps({"action": "mode", "valeur": "tous"}))
        self.assertEqual(ok[0], 200)
        self.assertEqual(self.controle.commandes.qsize(), 1)
        mauvaise = self.requete("POST", "/commande", json.dumps({"action": "mode", "valeur": "x"}))
        self.assertEqual(mauvaise[0], 400)
        self.assertIn("mode inconnu", json.loads(mauvaise[2])["erreur"])
        for corps in ("pas du json", "[1, 2]", "null"):
            with self.subTest(corps=corps):
                self.assertEqual(self.requete("POST", "/commande", corps)[0], 400)
        self.assertEqual(self.requete("POST", "/ailleurs", "{}")[0], 404)

    def test_autre_site_bloque(self):
        # Un formulaire d'un autre site web ne peut pas envoyer de JSON : refusé
        code = self.requete("POST", "/commande", "action=mode&valeur=silence",
                            "application/x-www-form-urlencoded")[0]
        self.assertEqual(code, 415)
        self.assertTrue(self.controle.commandes.empty())

    def test_longueur_negative_ne_bloque_pas(self):
        with socket.create_connection(("127.0.0.1", self.panneau.port), timeout=3) as s:
            s.sendall(b"POST /commande HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                      b"Content-Length: -1\r\n\r\n")   # -1 = "lire jusqu'à la fin" : bloquait
            self.assertIn(b" 413 ", s.recv(200))   # répond tout de suite au lieu d'attendre

    def test_faux_nom_de_site_refuse(self):
        # Une page web piégée qui fait pointer son nom vers 127.0.0.1 (DNS rebinding)
        for methode in ("GET", "POST"):
            connexion = http.client.HTTPConnection("127.0.0.1", self.panneau.port, timeout=5)
            connexion.putrequest(methode, "/etat", skip_host=True)
            connexion.putheader("Host", "site-piege.com:8080")
            connexion.putheader("Content-Length", "0")
            connexion.endheaders()
            self.assertEqual(connexion.getresponse().status, 403)
            connexion.close()
        self.assertEqual(self.requete("GET", "/etat")[0], 200)   # 127.0.0.1 : accepté

    def test_type_exact_et_corps_toujours_lu(self):
        # "text/plain; x=application/json" passait le contrôle ; et le corps refusé non lu
        # était pris pour une 2e requête sur la même connexion
        connexion = http.client.HTTPConnection("127.0.0.1", self.panneau.port, timeout=5)
        corps = json.dumps({"action": "mode", "mode": "tous"}).encode()
        connexion.request("POST", "/commande", corps, {"Content-Type": "text/plain; x=application/json"})
        reponse = connexion.getresponse()
        self.assertEqual(reponse.status, 415)
        reponse.read()
        connexion.request("GET", "/etat")   # même connexion : doit répondre normalement
        self.assertEqual(connexion.getresponse().status, 200)
        connexion.close()

    def test_json_piege(self):
        code, _, _ = self.requete("POST", "/commande", b"[" * 6000 + b"]" * 6000)
        self.assertEqual(code, 413)   # trop gros
        code, _, _ = self.requete("POST", "/commande", b"[" * 4000)
        self.assertEqual(code, 400)   # illisible, sans planter le serveur

    def test_accessible_seulement_depuis_ce_pc(self):
        self.assertEqual(self.panneau.serveur.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
