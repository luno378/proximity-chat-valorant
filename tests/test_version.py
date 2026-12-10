"""La version du logiciel est écrite à plusieurs endroits : ils doivent tous dire la même chose."""

import re
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "installateur"))

import antivirus  # noqa: E402
from logiciel.liaison import VERSION  # noqa: E402


class TestVersion(unittest.TestCase):
    def test_meme_version_partout(self):
        iss = (RACINE / "installateur/ProximityChat.iss").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'#define Version "([^"]+)"', iss).group(1), VERSION, "ProximityChat.iss")
        infos = (RACINE / "installateur/version.txt").read_text(encoding="utf-8")
        chiffres = ", ".join(VERSION.split(".") + ["0"])          # 1.0.1 -> (1, 0, 1, 0)
        self.assertIn(f"filevers=({chiffres}), prodvers=({chiffres})", infos)
        for champ in ("FileVersion", "ProductVersion"):
            self.assertIn(f"StringStruct('{champ}', '{VERSION}')", infos, champ)
        self.assertEqual(antivirus.version_du_logiciel(), VERSION, "antivirus.py")


if __name__ == "__main__":
    unittest.main()
