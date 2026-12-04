"""Fabrique kit_joueur.zip : juste ce qu'il faut aux joueurs (pas le .venv, pas les captures).

    python faire_kit_joueur.py

Envoie ensuite kit_joueur.zip à tes amis (Discord, clé USB...). À refaire après chaque mise à jour.
"""

import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent
DOSSIER = "chat-proximite-valorant"   # sans accent : certains outils les abîment en décompressant
FICHIERS = ["joueur.py", "installer_joueur.py", "INSTALLER_JOUEUR.bat", "LANCER_JOUEUR.bat",
            "LISEZ-MOI_JOUEUR.txt"]


def fabriquer(sortie: Path = RACINE / "kit_joueur.zip") -> list[str]:
    noms = FICHIERS + sorted(p.relative_to(RACINE).as_posix() for p in (RACINE / "proximite").glob("*.py"))
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom in noms:
            z.write(RACINE / nom, f"{DOSSIER}/{nom}")
    return noms


if __name__ == "__main__":
    noms = fabriquer()
    print(f"kit_joueur.zip prêt ({len(noms)} fichiers). Envoie-le aux joueurs.")
