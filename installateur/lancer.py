"""Point d'entrée de ProximityChat.exe (emballé par PyInstaller).

Si une pièce du logiciel ne se charge pas au démarrage (numpy, OpenCV...), on n'affiche pas
l'erreur brute en anglais : une fenêtre explique quoi faire, et le texte complet est gardé
dans %APPDATA%\\ProximityChat\\erreur-demarrage.txt (à envoyer pour un rapport de bug).
"""
import os
import sys
import time
import traceback
from pathlib import Path


def conseil(texte: str) -> str:
    t = texte.lower()
    if "application control" in t or "contrôle d'application" in t or "controle d'application" in t:
        return ("Windows bloque un fichier du logiciel (« Contrôle intelligent des applications »).\n"
                "Le logiciel n'a pas de signature payante, alors ce réglage de Windows 11 le refuse.\n\n"
                "Pour le débloquer : Sécurité Windows > Contrôle des applications et du navigateur >\n"
                "Paramètres du Contrôle intelligent des applications > Désactivé.")
    if fichier_occupe(t):
        return ("Un autre programme garde un fichier du logiciel ouvert (presque toujours : l'antivirus\n"
                "qui l'analyse au même moment).\n\n"
                "Redémarre le PC, puis relance Proximity Chat. Si ça recommence, ajoute le dossier du\n"
                "logiciel aux exceptions (exclusions) de ton antivirus.")
    if "access is denied" in t or "accès refusé" in t or "acces refuse" in t or "permission" in t:
        return ("Un antivirus empêche le logiciel d'ouvrir un de ses fichiers.\n"
                "Ajoute le dossier du logiciel aux exceptions de ton antivirus, puis réinstalle-le.")
    return ("Un fichier du logiciel manque ou ne se charge pas (souvent : mis en quarantaine par un\n"
            "antivirus, ou installation incomplète).\n\n"
            "Réinstalle le logiciel depuis https://proximitychat.fr/telecharger. Si ton antivirus\n"
            "signale quelque chose pendant l'installation, autorise Proximity Chat.")


def fichier_occupe(texte: str) -> bool:
    """Erreur Windows 32 : fichier ouvert par un autre programme (antivirus qui l'analyse...)."""
    t = texte.lower()
    return ("utilisé par un autre processus" in t or "utilise par un autre processus" in t
            or "used by another process" in t or "winerror 32" in t)


ESSAIS = 8          # le fichier est souvent libéré en quelques secondes
ATTENTE = 1.5       # s entre deux essais


def importer_main(attendre=time.sleep):
    """Importe le logiciel. Si un fichier est momentanément occupé (antivirus qui analyse les DLL
    juste après l'installation ou au démarrage du PC), on attend et on réessaie au lieu d'abandonner."""
    for essai in range(ESSAIS):
        try:
            from logiciel.app import main
            return main
        except Exception as e:
            texte = "".join(traceback.format_exception(e))
            if essai == ESSAIS - 1 or not fichier_occupe(texte):
                raise
            # un import raté laisse des modules à moitié chargés : on les oublie avant de réessayer
            for nom in list(sys.modules):
                if nom.split(".")[0] in ("numpy", "cv2", "logiciel", "proximite", "PIL", "mss"):
                    del sys.modules[nom]
            attendre(ATTENTE)


def erreur_au_demarrage(exc: BaseException):
    complet = "".join(traceback.format_exception(exc))
    # numpy met la vraie cause à la fin (« Original error was: DLL load failed... »)
    cause = next((l.strip() for l in reversed(complet.splitlines()) if "original error" in l.lower()), "")
    cause = cause or f"{type(exc).__name__}: {exc}".splitlines()[0]
    fichier = Path(os.environ.get("APPDATA", Path.home())) / "ProximityChat" / "erreur-demarrage.txt"
    try:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(f"Python {sys.version}\nWindows {sys.getwindowsversion()}\n\n{complet}", encoding="utf-8")
    except OSError:
        pass
    message = (f"Proximity Chat n'a pas pu démarrer.\n\n{conseil(complet)}\n\n"
               f"Détail technique : {cause[:300]}\n\n"
               f"Le rapport complet est dans :\n{fichier}\n"
               "Envoie-le sur le Discord si le problème continue.")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Proximity Chat", 0x10)
    except Exception:
        print(message, file=sys.stderr)
    return message, fichier


def demarrer():
    try:
        main = importer_main()
    except Exception as e:      # numpy, OpenCV... : une pièce du logiciel ne se charge pas
        erreur_au_demarrage(e)
        return 1
    return main()


if __name__ == "__main__":
    sys.exit(demarrer())
