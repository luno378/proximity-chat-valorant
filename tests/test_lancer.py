"""Démarrage : si une pièce du logiciel (numpy...) ne se charge pas, message clair en français."""

import importlib.util
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

CHEMIN = Path(__file__).resolve().parents[1] / "installateur" / "lancer.py"
spec = importlib.util.spec_from_file_location("lancer", CHEMIN)
lancer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lancer)


class TestErreurAuDemarrage(unittest.TestCase):
    def erreur(self, cause):
        try:
            try:
                raise ImportError(cause)
            except ImportError as e:
                raise ImportError("IMPORTANT: PLEASE READ THIS...\nImporting the numpy C-extensions failed.\n"
                                  f"Original error was: {cause}") from e
        except ImportError as e:
            return e

    def test_message_et_fichier(self):
        with TemporaryDirectory() as d, mock.patch.dict(os.environ, {"APPDATA": d}), \
                mock.patch("ctypes.windll.user32.MessageBoxW") as boite:
            message, fichier = lancer.erreur_au_demarrage(
                self.erreur("DLL load failed while importing _multiarray_umath: An Application Control policy has blocked this file."))
            self.assertTrue(boite.called)
            self.assertIn("Contrôle intelligent des applications", message)
            self.assertIn("Détail technique : Original error was: DLL load failed", message)
            self.assertIn("Application Control policy", fichier.read_text(encoding="utf-8"))

    def test_conseils(self):
        self.assertIn("antivirus", lancer.conseil("DLL load failed: Access is denied."))
        self.assertIn("proximitychat.fr/telecharger", lancer.conseil("DLL load failed: The specified module could not be found."))


if __name__ == "__main__":
    unittest.main()
