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


def conseil(texte: str, qui: str = "") -> str:
    t = texte.lower()
    if "application control" in t or "contrôle d'application" in t or "controle d'application" in t:
        return ("Windows bloque un fichier du logiciel (« Contrôle intelligent des applications »).\n"
                "Le logiciel n'a pas de signature payante, alors ce réglage de Windows 11 le refuse.\n\n"
                "Pour le débloquer : Sécurité Windows > Contrôle des applications et du navigateur >\n"
                "Paramètres du Contrôle intelligent des applications > Désactivé.")
    if fichier_occupe(t) and qui:
        return (f"Le programme « {qui} » garde un fichier de Proximity Chat ouvert, et l'empêche de\n"
                "démarrer (souvent un antivirus qui l'analyse).\n\n"
                f"Ajoute le dossier de Proximity Chat aux exceptions (exclusions) de « {qui} »,\n"
                f"ou ferme « {qui} » un instant, puis relance Proximity Chat :\n{Path(sys.executable).parent}")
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


ESSAIS = 10         # le fichier est souvent libéré en quelques secondes
ATTENTE = 2.0       # s entre deux essais
bloqueurs = []      # [(pid, nom)] des programmes qui tenaient nos fichiers (pour le message)


def fichiers_du_logiciel() -> list:
    """Les DLL qui posent problème au démarrage (numpy, OpenCV), dans le dossier installé."""
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent / "_internal"))
    liste = []
    for dossier in ("numpy", "numpy.libs", "cv2"):
        d = base / dossier
        if d.is_dir():
            liste += [f for f in d.rglob("*") if f.suffix.lower() in (".pyd", ".dll")]
    return liste


def qui_bloque(fichiers) -> list:
    """Demande à Windows (Gestionnaire de redémarrage, celui qu'utilisent les installateurs)
    quels programmes ont ces fichiers ouverts. Renvoie [(pid, nom)] ; [] si on ne sait pas."""
    import ctypes
    from ctypes import wintypes
    fichiers = [str(f) for f in fichiers]
    if not fichiers or os.name != "nt":
        return []

    class UNIQUE(ctypes.Structure):
        _fields_ = [("pid", wintypes.DWORD), ("debut", wintypes.FILETIME)]

    class INFO(ctypes.Structure):
        _fields_ = [("processus", UNIQUE), ("nom", wintypes.WCHAR * 256), ("service", wintypes.WCHAR * 64),
                    ("type", ctypes.c_int), ("etat", wintypes.ULONG), ("session", wintypes.DWORD),
                    ("redemarrable", wintypes.BOOL)]
    try:
        rm = ctypes.WinDLL("rstrtmgr")
    except OSError:
        return []
    session = wintypes.DWORD()
    cle = ctypes.create_unicode_buffer(64)
    if rm.RmStartSession(ctypes.byref(session), 0, cle) != 0:
        return []
    try:
        tableau = (wintypes.LPCWSTR * len(fichiers))(*fichiers)
        if rm.RmRegisterResources(session, len(fichiers), tableau, 0, None, 0, None) != 0:
            return []
        besoin, n, raison = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD()
        infos = (INFO * 32)()
        n.value = 32
        if rm.RmGetList(session, ctypes.byref(besoin), ctypes.byref(n), infos, ctypes.byref(raison)) != 0:
            return []
        return [(infos[i].processus.pid, infos[i].nom) for i in range(n.value)]
    except Exception:
        return []
    finally:
        rm.RmEndSession(session)


def chemin_du_processus(pid: int) -> str:
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        tampon = ctypes.create_unicode_buffer(1024)
        taille = wintypes.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, tampon, ctypes.byref(taille)):
            return tampon.value
        return ""
    finally:
        k32.CloseHandle(h)


def debloquer() -> bool:
    """Un fichier est occupé : qui le tient ? Si c'est un ancien Proximity Chat resté coincé en
    arrière-plan (mise à jour interrompue...), on le ferme. Renvoie True si on a fermé quelque chose."""
    global bloqueurs
    bloqueurs = [(pid, nom) for pid, nom in qui_bloque(fichiers_du_logiciel()) if pid != os.getpid()]
    ferme = False
    moi = os.path.normcase(os.path.abspath(sys.executable))
    for pid, nom in bloqueurs:
        if pid == os.getppid():
            continue
        if os.path.normcase(chemin_du_processus(pid)) == moi:
            try:
                import ctypes
                h = ctypes.windll.kernel32.OpenProcess(0x0001, False, pid)     # PROCESS_TERMINATE
                if h:
                    ferme = bool(ctypes.windll.kernel32.TerminateProcess(h, 1)) or ferme
                    ctypes.windll.kernel32.CloseHandle(h)
            except Exception:
                pass
    return ferme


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
            if essai in (0, ESSAIS // 2):
                debloquer()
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
        fichier.write_text(f"Python {sys.version}\nWindows {sys.getwindowsversion()}\n"
                           f"Programmes qui tenaient nos fichiers : {bloqueurs or 'aucun trouvé'}\n\n{complet}", encoding="utf-8")
    except OSError:
        pass
    qui = ", ".join(sorted({nom for _, nom in bloqueurs if nom}))
    if qui:
        cause = f"fichier ouvert par : {qui} — " + cause
    message = (f"Proximity Chat n'a pas pu démarrer.\n\n{conseil(complet, qui)}\n\n"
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
