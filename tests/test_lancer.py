"""Démarrage : si une pièce du logiciel (numpy...) ne se charge pas, message clair en français."""

import importlib.util
import os
import sys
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

        occupe = "DLL load failed while importing _multiarray_umath: Le processus ne peut pas accéder au fichier car ce fichier est utilisé par un autre processus."
        self.assertIn("Redémarre le PC", lancer.conseil(occupe))


class TestReessai(unittest.TestCase):
    OCCUPE = "Original error was: DLL load failed: Le processus ne peut pas accéder au fichier car ce fichier est utilisé par un autre processus."

    def importeur(self, echecs, message):
        vrai = __import__
        compteur = {"n": 0}

        def faux(nom, *a, **k):
            if nom == "logiciel.app":
                compteur["n"] += 1
                if compteur["n"] <= echecs:
                    raise ImportError(message)
                return mock.Mock(main="MAIN")
            return vrai(nom, *a, **k)
        return faux, compteur

    def test_fichier_occupe_un_moment_puis_libere(self):
        faux, compteur = self.importeur(3, self.OCCUPE)
        attentes = []
        with mock.patch.dict(sys.modules), mock.patch("builtins.__import__", faux):
            self.assertEqual(lancer.importer_main(attentes.append), "MAIN")
        self.assertEqual(compteur["n"], 4)
        self.assertEqual(len(attentes), 3)

    def test_fichier_toujours_occupe_abandonne(self):
        faux, compteur = self.importeur(99, self.OCCUPE)
        with mock.patch.dict(sys.modules), mock.patch("builtins.__import__", faux), self.assertRaises(ImportError):
            lancer.importer_main(lambda s: None)
        self.assertEqual(compteur["n"], lancer.ESSAIS)

    def test_autre_erreur_pas_de_reessai(self):
        faux, compteur = self.importeur(99, "DLL load failed: The specified module could not be found.")
        with mock.patch.dict(sys.modules), mock.patch("builtins.__import__", faux), self.assertRaises(ImportError):
            lancer.importer_main(lambda s: None)
        self.assertEqual(compteur["n"], 1)


if __name__ == "__main__":
    unittest.main()
