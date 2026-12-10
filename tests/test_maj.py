"""Mises à jour du logiciel : détection d'une version plus récente, vérification du fichier, lancement."""

import hashlib
import json
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from logiciel import maj
from logiciel.maj import MiseAJour, version_tuple

SITE = "https://site.test"
CONTENU = b"faux installateur " * 1000
SHA = hashlib.sha256(CONTENU).hexdigest()
LIEN = f"https://github.com/{maj.DEPOT}/releases/download/v1.2.0/ProximityChat-Setup.exe"


def publications(version_site="1.2.0", sha=SHA, fichier="ProximityChat-Setup.exe"):
    reponses = {SITE + "/securite.json": {"version": version_site, "sha256": sha, "fichier": fichier}}
    return lambda url: reponses[url]     # toute autre adresse (API GitHub…) ferait échouer le test


def faux_telechargement(contenu=CONTENU):
    def telecharger(url, destination, progression):
        Path(destination).write_bytes(contenu)
        progression(0.5)
        progression(1.0)
        return hashlib.sha256(contenu).hexdigest()
    return telecharger


def attendre(condition, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.02)
    return False


class TestVersions(unittest.TestCase):
    def test_lecture_des_numeros(self):
        self.assertEqual(version_tuple("v1.0.3"), (1, 0, 3))
        self.assertEqual(version_tuple("1.0.10"), (1, 0, 10))
        self.assertGreater(version_tuple("v1.0.10"), version_tuple("1.0.9"))   # pas un tri alphabétique
        self.assertIsNone(version_tuple("v1.0.3-test"))
        self.assertIsNone(version_tuple(""))


class TestMiseAJour(unittest.TestCase):
    def setUp(self):
        self.dossier = TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        self.lances, self.installations = [], []

    def nouvelle(self, version="1.0.3", **kwargs):
        kwargs.setdefault("lire_json", publications())
        kwargs.setdefault("telecharger", faux_telechargement())
        return MiseAJour(version, Path(self.dossier.name), SITE, quand_installation=lambda: self.installations.append(1),
                         **{"lancer": lambda chemin, journal=None: self.lances.append(chemin), **kwargs})

    def test_version_plus_recente_proposee(self):
        m = self.nouvelle()
        self.assertTrue(m.verifier())
        self.assertEqual(m.resume()["etat"], "disponible")
        self.assertEqual(m.resume()["version"], "1.2.0")

    def test_rien_si_deja_a_jour(self):
        for locale in ("1.2.0", "1.3.0"):
            m = self.nouvelle(locale)
            self.assertFalse(m.verifier())
            self.assertEqual(m.resume()["etat"], "aucune")

    def test_attend_les_analyses_antivirus(self):
        """securite.json pas encore à jour (analyses en cours) : on ne propose rien."""
        m = self.nouvelle(lire_json=publications(version_site="1.0.3"))
        self.assertFalse(m.verifier())
        self.assertEqual(m.resume()["etat"], "aucune")

    def test_seulement_le_site_et_la_page_github_du_projet(self):
        """Le logiciel ne lit que securite.json (pas l'API GitHub, limitée à 60 questions par heure),
        et télécharge toujours depuis la page des versions du projet."""
        m = self.nouvelle()
        m.verifier()
        self.assertEqual(m._url, LIEN)
        for mauvais in ({"version_site": "1.2.0/../../autre"}, {"version_site": "v1.2.0-test"},
                        {"sha": "pas-une-empreinte"}, {"fichier": "autre.exe"}):
            self.assertFalse(self.nouvelle(lire_json=publications(**mauvais)).verifier(), mauvais)

    def test_installation_apres_le_clic(self):
        m = self.nouvelle()
        self.assertFalse(m.installer())            # rien de proposé : rien à installer
        m.verifier()
        self.assertTrue(m.installer())
        self.assertTrue(attendre(lambda: m.etat == "installation"))
        self.assertEqual(len(self.lances), 1)
        self.assertEqual(Path(self.lances[0]).read_bytes(), CONTENU)
        self.assertEqual(self.installations, [1])  # le logiciel va se fermer pour laisser l'installateur travailler

    def test_fichier_different_refuse(self):
        """Fichier téléchargé différent de celui analysé : supprimé, rien n'est lancé."""
        m = self.nouvelle(telecharger=faux_telechargement(b"fichier trafique"))
        m.verifier()
        m.installer()
        self.assertTrue(attendre(lambda: m.etat == "erreur"))
        self.assertEqual(self.lances, [])
        self.assertEqual(self.installations, [])
        self.assertEqual(list((Path(self.dossier.name) / "maj").glob("*.exe")), [])
        self.assertIn("annulée", m.resume()["message"])
        self.assertTrue(m.installer())             # « Réessayer » reste possible…
        self.assertTrue(attendre(lambda: m.etat == "erreur"))   # …et refuse encore le même mauvais fichier
        self.assertEqual(self.lances, [])

    def test_pas_d_internet(self):
        def coupe(*a):
            raise OSError("réseau indisponible")
        m = self.nouvelle(telecharger=coupe)
        m.verifier()
        m.installer()
        self.assertTrue(attendre(lambda: m.etat == "erreur"))
        self.assertEqual(self.lances, [])
        with self.assertRaises(OSError):
            self.nouvelle(lire_json=coupe).verifier()   # la boucle l'attrape et réessaie plus tard

    def test_mise_a_jour_reussie_ou_ratee(self):
        """Après le clic, on note la version attendue. Au lancement suivant : si la version n'a pas
        changé, la fenêtre affiche une erreur claire et la fin du journal d'installation est gardée."""
        m = self.nouvelle()
        m.verifier()
        m.installer()
        self.assertTrue(attendre(lambda: m.etat == "installation"))
        en_cours = Path(self.dossier.name) / "maj" / "en-cours.json"
        self.assertEqual(json.loads(en_cours.read_text(encoding="utf-8"))["version"], "1.2.0")
        (Path(self.dossier.name) / "maj" / "installation.log").write_text("ligne 1\nErreur : fichier utilisé\n", encoding="utf-8")

        # Relancé toujours en 1.0.3 : raté
        rate = self.nouvelle("1.0.3")
        with self.assertLogs(level="WARNING") as traces:
            self.assertFalse(rate.bilan_precedent())
        self.assertEqual(rate.resume()["etat"], "erreur")
        self.assertIn("proximitychat.fr", rate.resume()["message"])
        self.assertIn("fichier utilisé", "\n".join(traces.output))
        self.assertFalse(en_cours.exists())
        self.assertIsNone(rate.bilan_precedent())          # une seule fois
        rate.verifier()
        self.assertEqual(rate.resume()["etat"], "erreur")   # le message reste, « Réessayer » marche
        self.assertTrue(rate.installer())

        # Relancé en 1.2.0 : réussi, rien à afficher
        en_cours.write_text(json.dumps({"version": "1.2.0"}), encoding="utf-8")
        ok = self.nouvelle("1.2.0")
        self.assertTrue(ok.bilan_precedent())
        self.assertEqual(ok.resume()["etat"], "aucune")

    def test_journal_d_installation_demande(self):
        lances = []
        m = self.nouvelle(lancer=lambda chemin, journal=None: lances.append(journal))
        m.verifier()
        m.installer()
        self.assertTrue(attendre(lambda: m.etat == "installation"))
        self.assertEqual(lances, [Path(self.dossier.name) / "maj" / "installation.log"])

    def test_options_de_l_installateur(self):
        """Sans fenêtre, ferme le logiciel, et /relancer=1 pour que l'installateur le rouvre (voir le .iss)."""
        for option in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS", "/relancer=1"):
            self.assertIn(option, maj.OPTIONS_INSTALLATEUR)
        iss = (Path(__file__).resolve().parents[1] / "installateur" / "ProximityChat.iss").read_text(encoding="utf-8")
        self.assertIn("Check: RelancerApresMaj", iss)
        self.assertIn("CloseApplications=force", iss)   # sinon l'installation silencieuse s'annule
        self.assertIn("{param:relancer|0}", iss)

    def test_bouton_de_la_fenetre(self):
        """La fenêtre montre la mise à jour (/api/etat) et le clic passe par /api/maj."""
        from logiciel import app as appli
        from logiciel.capture_coin import CaptureImages

        application = appli.Application(CaptureImages(self.dossier.name), Path(self.dossier.name), "http://127.0.0.1:8787")
        application.maj = self.nouvelle()
        serveur = ThreadingHTTPServer(("127.0.0.1", 0), appli.creer_gestionnaire(application))
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        self.addCleanup(serveur.shutdown)
        hote = f"127.0.0.1:{serveur.server_address[1]}"
        anciens = appli.HOTES_LOCAUX
        appli.HOTES_LOCAUX = {hote}
        self.addCleanup(setattr, appli, "HOTES_LOCAUX", anciens)

        def requete(chemin, donnees=None):
            r = urllib.request.Request(f"http://{hote}{chemin}", method="POST" if donnees is not None else "GET",
                                       data=None if donnees is None else json.dumps(donnees).encode(),
                                       headers={"X-Proximity-Chat": "1", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r) as rep:
                    return rep.status, json.loads(rep.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        self.assertEqual(requete("/api/etat")[1]["maj"]["etat"], "aucune")
        self.assertEqual(requete("/api/maj", {})[0], 409)          # rien à installer
        application.maj.verifier()
        self.assertEqual(requete("/api/etat")[1]["maj"], {"etat": "disponible", "version": "1.2.0", "progression": 0.0, "message": ""})
        self.assertEqual(requete("/api/maj", {})[0], 200)
        self.assertTrue(attendre(lambda: requete("/api/etat")[1]["maj"]["etat"] == "installation"))


if __name__ == "__main__":
    unittest.main()
