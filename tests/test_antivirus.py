"""Analyse antivirus : lecture des réponses VirusTotal et fichier publié sur le site (sans réseau)."""

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from installateur import antivirus

EMPREINTE = "ab" * 32


def reponse_fichier(resultats):
    stats = {"malicious": 0, "suspicious": 0, "undetected": 0, "harmless": 0}
    for r in resultats.values():
        stats[r["category"]] = stats.get(r["category"], 0) + 1
    return {"data": {"attributes": {"last_analysis_results": resultats, "last_analysis_stats": stats,
                                    "last_analysis_date": 1796860000}}}


class TestVirusTotal(unittest.TestCase):
    def test_fichier_deja_connu(self):
        resultats = {f"Moteur{i}": {"category": "undetected"} for i in range(70)}
        resultats["Bizarre"] = {"category": "malicious"}
        resultats["Prudent"] = {"category": "suspicious"}
        resultats["Lent"] = {"category": "timeout"}          # pas compté dans le total
        with mock.patch.object(antivirus, "requete", return_value=reponse_fichier(resultats)) as req, \
             mock.patch.object(antivirus, "envoyer_fichier") as envoi:
            vt = antivirus.virustotal("cle", Path("x.exe"), EMPREINTE)
        envoi.assert_not_called()
        req.assert_called_once()
        self.assertEqual((vt["malveillant"], vt["suspect"], vt["total"]), (1, 1, 72))
        self.assertEqual(vt["moteurs_alerte"], ["Bizarre", "Prudent"])
        self.assertEqual(vt["lien"], f"https://www.virustotal.com/gui/file/{EMPREINTE}")

    def test_fichier_inconnu_envoye_puis_attendu(self):
        propre = reponse_fichier({f"M{i}": {"category": "undetected"} for i in range(65)})
        reponses = iter([None,                                                    # inconnu
                         {"data": {"attributes": {"status": "queued"}}},
                         {"data": {"attributes": {"status": "completed"}}},
                         propre])
        with mock.patch.object(antivirus, "requete", side_effect=lambda *a, **k: next(reponses)), \
             mock.patch.object(antivirus, "envoyer_fichier", return_value="analyse-1") as envoi, \
             mock.patch.object(antivirus.time, "sleep"):
            vt = antivirus.virustotal("cle", Path("x.exe"), EMPREINTE)
        envoi.assert_called_once()
        self.assertEqual((vt["malveillant"] + vt["suspect"], vt["total"]), (0, 65))


class TestRapport(unittest.TestCase):
    def test_rapport_publie(self):
        with TemporaryDirectory() as d:
            setup = Path(d) / "ProximityChat-Setup.exe"
            setup.write_bytes(b"installateur factice")
            sortie = Path(d) / "securite.json"
            ancien_vt = {"lien": "https://www.virustotal.com/gui/file/x", "malveillant": 0, "suspect": 0, "total": 70}
            sortie.write_text(json.dumps({"sha256": hashlib.sha256(b"installateur factice").hexdigest(),
                                          "virustotal": ancien_vt}), encoding="utf-8")
            defender = {"resultat": "Aucune menace détectée", "menace": False, "date": "2026-12-09T00:00:00+00:00"}
            arguments = ["antivirus.py", "--fichier", str(setup), "--logiciel", str(Path(d) / "absent"),
                         "--sortie", str(sortie), "--sans-virustotal", "--version", "1.2.3"]
            with mock.patch("sys.argv", arguments), mock.patch.object(antivirus, "defender", return_value=defender) as av:
                antivirus.main()
            av.assert_called_once_with([setup])
            rapport = json.loads(sortie.read_text(encoding="utf-8"))
        self.assertEqual(rapport["sha256"], hashlib.sha256(b"installateur factice").hexdigest())
        self.assertEqual(rapport["taille_octets"], len(b"installateur factice"))
        self.assertEqual(rapport["version"], "1.2.3")
        self.assertEqual(rapport["virustotal"], ancien_vt)       # même fichier : ancien résultat gardé
        self.assertFalse(rapport["defender"]["menace"])


if __name__ == "__main__":
    unittest.main()
