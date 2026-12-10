"""Journal du logiciel et rapport de bug à coller sur le Discord."""

import logging
import sys
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from logiciel import journal


class TestJournal(unittest.TestCase):
    def setUp(self):
        self.dossier = TemporaryDirectory()
        self.racine = logging.getLogger()
        self.avant = (list(self.racine.handlers), self.racine.level, sys.excepthook, threading.excepthook)

    def tearDown(self):
        for h in list(self.racine.handlers):
            self.racine.removeHandler(h)
            h.close()
        handlers, niveau, sys.excepthook, threading.excepthook = self.avant
        for h in handlers:
            self.racine.addHandler(h)
        self.racine.setLevel(niveau)
        self.dossier.cleanup()

    def test_taille_limitee_et_ancien_fichier_lisible(self):
        d = Path(self.dossier.name)
        journal.TAILLE_MAX, ancienne = 2000, journal.TAILLE_MAX
        try:
            journal.installer(d)
            for i in range(200):
                logging.info("ligne %d %s", i, "x" * 40)
        finally:
            journal.TAILLE_MAX = ancienne
        self.assertTrue((d / "journal.txt").exists())
        self.assertTrue((d / "journal.1.txt").exists())          # s'ouvre d'un double-clic
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["journal.1.txt", "journal.txt"])
        self.assertLess((d / "journal.txt").stat().st_size, 2200)
        self.assertIn("ligne 199", journal.dernieres_lignes(d)[-1])

    def test_changements_sans_inonder(self):
        journal.installer(Path(self.dossier.name))
        s = journal.Suivi("minimap", delai=2)
        self.assertTrue(s.voir("cherche", 0))
        self.assertFalse(s.voir("cherche", 5))          # pas de changement : rien
        self.assertFalse(s.voir("ok", 1))                # trop rapide : compté, pas écrit
        self.assertFalse(s.voir("douteux", 1.5))
        self.assertTrue(s.voir("ok", 3))
        lignes = journal.dernieres_lignes(Path(self.dossier.name))
        self.assertEqual(len(lignes), 2)
        self.assertIn("minimap : ok (2 changements rapides avant)", lignes[-1])

    def test_erreur_repetee_ecrite_une_fois_par_minute(self):
        journal.installer(Path(self.dossier.name))
        e = journal.Erreurs()
        for t in range(0, 40):
            e.noter("capture", ValueError("image vide"), t)
        self.assertTrue(e.noter("capture", ValueError("image vide"), 61))
        texte = (Path(self.dossier.name) / "journal.txt").read_text(encoding="utf-8")
        self.assertEqual(texte.count("ERROR erreur capture"), 2)
        self.assertIn("répétée 39 fois", texte)
        self.assertIn("ValueError: image vide", texte)

    def test_plantage_note(self):
        journal.installer(Path(self.dossier.name))
        try:
            raise RuntimeError("boum")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        self.assertIn("RuntimeError: boum", "\n".join(journal.dernieres_lignes(Path(self.dossier.name))))

    def test_rapport_sans_code_de_liaison(self):
        d = Path(self.dossier.name)
        journal.installer(d)
        logging.info("démarrage version 9.9.9")
        etat = {"version": "9.9.9", "pause": False, "capture": "",
                "position": {"etat": "ok", "message": "", "icone": 0.9, "visibilite": 1.0}, "carte": "Ascent",
                "liaison": {"etat": "relie", "salon": "K7P2QX", "liaison": "K7P2QX8F3A", "joueurs": 3,
                            "navigateur": True, "mode": "proximite", "serveur": "https://proximitychat.fr"},
                "maj": {"etat": "aucune"}}
        r = journal.rapport(etat, d)
        self.assertIn("Version : 9.9.9", r)
        self.assertIn("carte Ascent", r)
        self.assertIn("3 joueur(s)", r)
        self.assertIn("démarrage version 9.9.9", r)
        self.assertNotIn("8F3A", r)


if __name__ == "__main__":
    unittest.main()
