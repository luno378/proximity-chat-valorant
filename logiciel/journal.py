"""Journal du logiciel (journal.txt) et « rapport de bug » à copier pour le Discord.

Le journal reste sur le PC du joueur : rien n'est envoyé tout seul. Quand quelqu'un a un bug,
il clique sur « Copier un rapport de bug » et colle le texte sur le Discord.

- taille limitée : journal.txt + journal.1.txt, 512 Ko chacun au plus ;
- on note les CHANGEMENTS (minimap trouvée, carte reconnue, liaison coupée…), pas chaque image ;
- une même erreur qui se répète n'est écrite en entier qu'une fois par minute.
"""

import logging
import logging.handlers
import platform
import sys
import threading
import time
from pathlib import Path

TAILLE_MAX = 512 * 1024
LIGNES_RAPPORT = 150
FORMAT = "%(asctime)s %(levelname)s %(message)s"


class _Rotation(logging.handlers.RotatingFileHandler):
    """Comme RotatingFileHandler, mais l'ancien fichier s'appelle journal.1.txt (s'ouvre d'un double-clic)."""

    def rotation_filename(self, nom):
        p = Path(nom)                           # …/journal.txt.1 -> …/journal.1.txt
        base, _, numero = p.name.rpartition(".")
        return str(p.with_name(Path(base).stem + "." + numero + Path(base).suffix))


def installer(dossier: Path) -> Path:
    fichier = dossier / "journal.txt"
    racine = logging.getLogger()
    for h in list(racine.handlers):
        racine.removeHandler(h)
    gestion = _Rotation(fichier, maxBytes=TAILLE_MAX, backupCount=1, encoding="utf-8", delay=True)
    gestion.setFormatter(logging.Formatter(FORMAT))
    racine.addHandler(gestion)
    racine.setLevel(logging.INFO)
    logging.getLogger("websockets").setLevel(logging.WARNING)

    # Plantages imprévus : on les écrit aussi dans le journal
    def crochet(type_, valeur, trace):
        logging.critical("plantage", exc_info=(type_, valeur, trace))
    sys.excepthook = crochet
    threading.excepthook = lambda a: logging.critical("plantage dans le fil %s", a.thread.name if a.thread else "?",
                                                      exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    return fichier


class Suivi:
    """Écrit une ligne quand une valeur change (ex. l'état de la minimap), sans inonder le journal :
    au plus une ligne toutes les `delai` secondes ; les changements trop rapides sont comptés."""

    def __init__(self, nom: str, delai: float = 2.0):
        self.nom, self.delai = nom, delai
        self.ecrit, self.t, self.sautes = None, -1e9, 0

    def voir(self, valeur, maintenant: float | None = None):
        maintenant = time.monotonic() if maintenant is None else maintenant
        if valeur == self.ecrit:
            return False
        if maintenant - self.t < self.delai:
            self.sautes += 1
            return False
        extra = f" ({self.sautes} changements rapides avant)" if self.sautes else ""
        logging.info("%s : %s%s", self.nom, valeur, extra)
        self.ecrit, self.t, self.sautes = valeur, maintenant, 0
        return True


class Erreurs:
    """Une erreur qui se répète (4 fois par seconde…) : écrite en entier une fois par minute, puis comptée."""

    def __init__(self, delai: float = 60.0):
        self.delai = delai
        self.vues: dict[str, list] = {}

    def noter(self, ou: str, e: BaseException, maintenant: float | None = None):
        maintenant = time.monotonic() if maintenant is None else maintenant
        cle = f"{ou}:{type(e).__name__}:{e}"
        vu = self.vues.get(cle)
        if vu and maintenant - vu[0] < self.delai:
            vu[1] += 1
            return False
        repetitions = f" (répétée {vu[1]} fois depuis)" if vu and vu[1] else ""
        logging.error("erreur %s%s", ou, repetitions, exc_info=e)
        self.vues[cle] = [maintenant, 0]
        return True


def dernieres_lignes(dossier: Path, n: int = LIGNES_RAPPORT) -> list[str]:
    lignes: list[str] = []
    for nom in ("journal.1.txt", "journal.txt"):
        try:
            lignes += (dossier / nom).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            pass
    return lignes[-n:]


def systeme() -> str:
    try:
        texte = f"{platform.system()} {platform.release()} (build {platform.version()})"
    except Exception:
        texte = "inconnu"
    try:
        import ctypes
        u = ctypes.windll.user32
        texte += f", écran {u.GetSystemMetrics(0)}x{u.GetSystemMetrics(1)}"
    except Exception:
        pass
    return texte


def rapport(etat: dict, dossier: Path) -> str:
    """Texte à coller sur le Discord. Pas de code de liaison complet ni d'adresse : le minimum utile."""
    p = etat.get("position", {})
    l = etat.get("liaison", {})
    entete = [
        "=== Rapport de bug Proximity Chat (logiciel) ===",
        f"Version : {etat.get('version')}",
        f"Système : {systeme()}",
        f"Heure : {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"En pause : {'oui' if etat.get('pause') else 'non'}",
        f"Minimap : {p.get('etat')} · {p.get('message') or '-'} · carte {etat.get('carte') or '-'}"
        f" · icône {p.get('icone')} · visibilité {p.get('visibilite')}",
        f"Capture : {etat.get('capture') or '-'}",
        f"Salon : {l.get('etat')} · {l.get('message') or '-'} · salon {l.get('salon') or '-'}"
        f" · {l.get('joueurs', 0)} joueur(s) · site ouvert {'oui' if l.get('navigateur') else 'non'}"
        f" · mode {l.get('mode') or '-'}",
        f"Site : {l.get('serveur') or '-'}",
        f"Mise à jour : {(etat.get('maj') or {}).get('etat')}",
        *([f"Image de la minimap non reconnue : {dossier / 'minimap-non-reconnue.png'} (à joindre au rapport)"]
          if (dossier / "minimap-non-reconnue.png").exists() else []),
        "",
        f"--- {LIGNES_RAPPORT} dernières lignes du journal ---",
    ]
    return "\n".join(entete + dernieres_lignes(dossier)) + "\n"
