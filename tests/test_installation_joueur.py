"""Installation côté joueur : réglages Mumble, réglages retenus, ouverture de Mumble, fichiers .bat.

    python -m unittest discover tests -v
"""

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import installer_joueur  # noqa: E402
import joueur  # noqa: E402
from proximite import reglages_mumble as rm  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent


class TestReglagesMumble(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp())
        self.fichier = self.dossier / "Mumble" / "Mumble" / "mumble_settings.json"
        plugins = self.dossier / "Program Files" / "Mumble" / "client" / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "link.dll").write_bytes(b"")
        self.mumble = plugins.parent / "mumble.exe"
        self.mumble.write_bytes(b"")

    def lire(self):
        return json.loads(self.fichier.read_text(encoding="utf-8"))

    def test_nouveau_fichier(self):
        fait = rm.configurer_mumble(self.fichier, self.mumble)
        r = self.lire()
        self.assertEqual(r["settings_version"], 1)
        p = r["positional_audio"]
        self.assertTrue(p["enable_positional_audio"] and p["transmit_position"])
        self.assertEqual((p["minimum_distance"], p["maximum_distance"], p["minimum_volume"]), (2.0, 6.0, 0.0))
        # Mumble repère le plugin par le SHA-1 de son chemin écrit avec des « / »
        chemin = (self.mumble.parent / "plugins" / "link.dll").as_posix()
        cle = hashlib.sha1(chemin.encode("utf-8")).hexdigest()
        self.assertEqual(r["plugins"][cle], {"path": chemin, "enabled": True, "positional_data_enabled": True,
                                             "keyboard_monitoring_allowed": False})
        self.assertIn("plugin Link activé", fait)

    def test_garde_les_autres_reglages(self):
        """Le micro, le certificat, les autres plugins... ne sont pas touchés."""
        self.fichier.parent.mkdir(parents=True)
        self.fichier.write_text(json.dumps({
            "settings_version": 1, "certificate": "ABC", "audio": {"input_device": "Micro USB"},
            "positional_audio": {"bloom": 0.7, "maximum_distance": 15.0},
            "plugins": {"autre": {"path": "x.dll", "enabled": False, "positional_data_enabled": False,
                                  "keyboard_monitoring_allowed": False}}}), encoding="utf-8")
        rm.configurer_mumble(self.fichier, self.mumble)
        r = self.lire()
        self.assertEqual(r["certificate"], "ABC")
        self.assertEqual(r["audio"], {"input_device": "Micro USB"})
        self.assertEqual(r["positional_audio"]["bloom"], 0.7)
        self.assertEqual(r["positional_audio"]["maximum_distance"], 6.0)
        self.assertIn("autre", r["plugins"])
        self.assertEqual(len(r["plugins"]), 2)

    def test_deux_fois_pareil(self):
        rm.configurer_mumble(self.fichier, self.mumble)
        premier = self.lire()
        rm.configurer_mumble(self.fichier, self.mumble)
        self.assertEqual(self.lire(), premier)

    def test_fichier_abime(self):
        self.fichier.parent.mkdir(parents=True)
        self.fichier.write_text("{pas du json", encoding="utf-8")
        fait = rm.configurer_mumble(self.fichier, self.mumble)
        self.assertTrue(self.fichier.with_name("mumble_settings.json.abime").exists())
        self.assertTrue(self.lire()["positional_audio"]["enable_positional_audio"])
        self.assertTrue(any("illisible" in ligne for ligne in fait))

    def test_sans_mumble(self):
        with mock.patch.object(rm, "trouver_mumble", return_value=None):
            fait = rm.configurer_mumble(self.fichier)
        self.assertNotIn("plugins", self.lire())
        self.assertTrue(any("à la main" in ligne for ligne in fait))

    def test_link_absent_signale(self):
        (self.mumble.parent / "plugins" / "link.dll").unlink()
        fait = rm.configurer_mumble(self.fichier, self.mumble)
        self.assertTrue(any("introuvable" in ligne for ligne in fait))


class TestReglagesJoueur(unittest.TestCase):
    def test_aller_retour(self):
        fichier = Path(tempfile.mkdtemp()) / "joueur_reglages.json"
        self.assertEqual(rm.charger_joueur(fichier), {})
        rm.sauver_joueur({"nom": "Chloé", "observateur": "192.168.1.20"}, fichier)
        self.assertEqual(rm.charger_joueur(fichier), {"nom": "Chloé", "observateur": "192.168.1.20"})

    def test_fichier_abime(self):
        fichier = Path(tempfile.mkdtemp()) / "joueur_reglages.json"
        for contenu in ("{pas du json", "[1, 2]", ""):
            fichier.write_text(contenu, encoding="utf-8")
            self.assertEqual(rm.charger_joueur(fichier), {})

    def test_adresse_mumble(self):
        self.assertEqual(rm.adresse_mumble("Alice", "192.168.1.20"), "mumble://Alice@192.168.1.20:64738/")
        self.assertEqual(rm.adresse_mumble(" Jean Michel ", "mon-pc:1234"), "mumble://Jean%20Michel@mon-pc:1234/")
        self.assertEqual(rm.adresse_mumble("Chloé", "10.0.0.2"), "mumble://Chlo%C3%A9@10.0.0.2:64738/")


class TestInstallateur(unittest.TestCase):
    def test_adresses(self):
        for bonne in ("192.168.1.20", "192.168.1.20:47800", "mon-pc", "mon-pc.local", "100.64.0.3"):
            self.assertTrue(installer_joueur.adresse_valide(bonne), bonne)
        for mauvaise in ("", "192.168.1.20:abc", "192.168.1.20:99999", "mon pc", "http://x", ":47800"):
            self.assertFalse(installer_joueur.adresse_valide(mauvaise), mauvaise)

    def test_questions(self):
        """Entrée vide = la réponse proposée ; une adresse fausse est redemandée."""
        retenu = {}
        reponses = iter(["Bob", "pas une adresse", "192.168.1.76", "", ""])
        with mock.patch("builtins.input", lambda *_: next(reponses)), \
                mock.patch.object(installer_joueur, "charger_joueur", return_value={}), \
                mock.patch.object(installer_joueur, "sauver_joueur", retenu.update), \
                redirect_stdout(io.StringIO()):
            installer_joueur.retenir_joueur()
        self.assertEqual(retenu, {"nom": "Bob", "observateur": "192.168.1.76",
                                  "serveur_mumble": "192.168.1.76", "partie": "valorant-proximite"})

    def test_relancer_garde_les_reponses(self):
        retenu = {}
        ancien = {"nom": "Bob", "observateur": "192.168.1.76", "serveur_mumble": "10.0.0.5", "partie": "soiree"}
        with mock.patch("builtins.input", lambda *_: ""), \
                mock.patch.object(installer_joueur, "charger_joueur", return_value=ancien), \
                mock.patch.object(installer_joueur, "sauver_joueur", retenu.update), \
                redirect_stdout(io.StringIO()):
            installer_joueur.retenir_joueur()
        self.assertEqual(retenu, ancien)

    def test_attend_que_mumble_soit_ferme(self):
        """Mumble réécrit ses réglages en quittant : il faut le fermer avant."""
        etats = iter([True, True, False])
        entrees = []
        with mock.patch.object(installer_joueur, "mumble_lance", lambda: next(etats)), \
                mock.patch("builtins.input", lambda *_: entrees.append(1) or ""), \
                mock.patch.object(installer_joueur, "configurer_mumble", return_value=["ok"]) as configurer, \
                redirect_stdout(io.StringIO()):
            installer_joueur.regler_mumble(Path("mumble.exe"))
        self.assertEqual(len(entrees), 2)
        configurer.assert_called_once()


class TestTailscale(unittest.TestCase):
    def test_deja_installe(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
            chemin = Path(d) / "tailscale.exe"
            chemin.write_text("")
            with mock.patch("builtins.input", side_effect=AssertionError("pas de question")):
                self.assertTrue(installer_joueur.installer_tailscale(chemin))

    def test_meme_reseau_rien_a_installer(self):
        with redirect_stdout(io.StringIO()), mock.patch("builtins.input", return_value="n"),                 mock.patch("subprocess.call") as appel:
            self.assertFalse(installer_joueur.installer_tailscale(Path("Z:/absent/tailscale.exe")))
        appel.assert_not_called()

    def test_installe_si_ailleurs(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
            chemin = Path(d) / "tailscale.exe"
            with mock.patch("builtins.input", side_effect=["o", ""]),                     mock.patch("shutil.which", return_value="winget"),                     mock.patch("subprocess.call", side_effect=lambda *a, **k: chemin.write_text("")) as appel:
                self.assertTrue(installer_joueur.installer_tailscale(chemin))
            self.assertIn("Tailscale.Tailscale", appel.call_args[0][0])


class TestOuvrirMumble(unittest.TestCase):
    def test_lance_mumble_connecte(self):
        lances = []
        with mock.patch.object(joueur, "mumble_lance", return_value=False), \
                mock.patch.object(joueur, "trouver_mumble", return_value=Path("C:/M/mumble.exe")), \
                redirect_stdout(io.StringIO()):
            self.assertTrue(joueur.ouvrir_mumble("Bob", "192.168.1.76", lancer=lances.append))
        self.assertEqual(lances, [[str(Path("C:/M/mumble.exe")), "mumble://Bob@192.168.1.76:64738/"]])

    def test_deja_ouvert_ou_absent(self):
        lances = []
        with mock.patch.object(joueur, "mumble_lance", return_value=True), redirect_stdout(io.StringIO()):
            self.assertFalse(joueur.ouvrir_mumble("Bob", "x", lancer=lances.append))
        with mock.patch.object(joueur, "mumble_lance", return_value=False), \
                mock.patch.object(joueur, "trouver_mumble", return_value=None), redirect_stdout(io.StringIO()):
            self.assertFalse(joueur.ouvrir_mumble("Bob", "x", lancer=lances.append))
        self.assertEqual(lances, [])


class TestFichiersBat(unittest.TestCase):
    def test_lisibles_par_windows(self):
        """Fins de ligne Windows et aucun accent (cmd les afficherait mal)."""
        for nom in ("INSTALLER_JOUEUR.bat", "LANCER_JOUEUR.bat"):
            with self.subTest(nom=nom):
                octets = (RACINE / nom).read_bytes()
                octets.decode("ascii")
                self.assertEqual(octets.count(b"\n"), octets.count(b"\r\n"))
                self.assertIn(b'cd /d "%~dp0"', octets)


if __name__ == "__main__":
    unittest.main()
