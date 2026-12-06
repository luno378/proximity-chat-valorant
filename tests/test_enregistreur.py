"""Enregistrement d'une partie (option --enregistrer) : images + journal, dans un dossier temporaire."""

import json
import sys
import tempfile
import time
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.enregistreur import Enregistreur  # noqa: E402


@dataclass
class D:
    nx: float
    ny: float
    couleur: str


class TestEnregistreur(unittest.TestCase):
    def test_images_et_journal(self):
        with tempfile.TemporaryDirectory() as dossier:
            e = Enregistreur(Path(dossier), max_images=2)
            carte = np.zeros((50, 60, 3), np.uint8)
            etat = {"etats": {"Luno": "vivant"}, "agents": {"Luno": "skye"}}
            e.ajouter(carte, [], {}, {}, etat)                                  # carte fermée : rien
            e.ajouter(carte, [D(0.5, 0.5, "cyan")], {"Luno": (0.5, 0.5)}, {"Luno": (0.5, 0.5)}, etat,
                      [{"t": time.time(), "texte": "Luno placé"}])
            e.ajouter(carte, [D(0.6, 0.5, "cyan")], {}, {"Luno": (0.5, 0.5)}, etat)
            e.ajouter(carte, [D(0.7, 0.5, "cyan")], {}, {}, etat)              # plein : ignorée
            e.fermer()
            lignes = [json.loads(l) for l in (e.dossier / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lignes), 2)
            self.assertEqual(lignes[0]["messages"], ["Luno placé"])
            self.assertEqual(lignes[1]["messages"], [])                         # pas répété
            self.assertEqual(lignes[0]["agents"], {"Luno": "skye"})
            self.assertTrue((e.dossier / "f000001.jpg").exists())

    def test_garde_les_dernieres_parties(self):
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier)
            for nom in ("20261201-100000", "20261202-100000", "20261203-100000", "a_moi"):
                (racine / nom).mkdir()
            e = Enregistreur(racine, garder=3)
            e.fermer()
            restants = sorted(d.name for d in racine.iterdir())
            self.assertEqual(len(restants), 4)                  # 2 anciennes + la nouvelle + « a_moi »
            self.assertIn("a_moi", restants)                    # pas un dossier d'enregistrement : gardé
            self.assertNotIn("20261201-100000", restants)


if __name__ == "__main__":
    unittest.main()
