"""Mises à jour du logiciel, en un clic.

Au lancement (puis toutes les 6 heures), le logiciel lit securite.json sur le site (la dernière version
publiée et l'empreinte de son installateur, écrites après les analyses antivirus). Si elle est plus
récente, la fenêtre propose « Mettre à jour ». Rien ne se fait sans ce clic.
(Pas l'API de GitHub : elle limite à 60 questions par heure et par connexion, ce qui bloquait la vérification.)

Au clic :
  1. l'installateur est téléchargé depuis la page des versions GitHub du projet ;
  2. son empreinte SHA-256 est comparée à celle publiée sur le site (securite.json, le fichier des
     analyses antivirus) : si elles diffèrent, le fichier est supprimé et rien n'est installé ;
  3. l'installateur est lancé sans fenêtre, le logiciel se ferme, et l'installateur le relance une fois
     la nouvelle version en place (réglages et salon gardés : ils sont dans %APPDATA%).

Suivi : l'installateur écrit son journal (maj/installation.log) et on note la version attendue
(maj/en-cours.json). Au lancement suivant, si la version n'a pas changé, la mise à jour a échoué :
la fenêtre le dit clairement, et la fin du journal d'installation est recopiée dans journal.txt
(donc dans le « Rapport de bug »).
"""
import hashlib
import json
import logging
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

DEPOT = "rooky378/proximity-chat-valorant"
NOM_INSTALLATEUR = "ProximityChat-Setup.exe"
INTERVALLE = 3600              # s entre deux vérifications (le site n'a pas de limite, contrairement à GitHub)
PREMIERE_VERIFICATION = 5      # s après le lancement
TAILLE_MAX = 300 * 1024 * 1024
# /FORCECLOSEAPPLICATIONS : sinon l'installateur, qui ne sait pas fermer le logiciel (pas de fenêtre à lui),
# s'annule en silence (vu le 10/12/2026 : « n'a pas pu arrêter toutes les applications »)
OPTIONS_INSTALLATEUR = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS",
                        "/relancer=1"]


def version_tuple(texte):
    """« v1.0.10 » -> (1, 0, 10) ; None si ce n'est pas un numéro de version."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", str(texte).strip())
    return tuple(int(n) for n in m.group(1).split(".")) if m else None


def lire_json_web(url, delai=15):
    requete = urllib.request.Request(url, headers={"User-Agent": "ProximityChat", "Accept": "application/json"})
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return json.loads(reponse.read(1024 * 1024))


def telecharger_web(url, destination, progression, delai=60):
    """Télécharge url dans destination ; renvoie l'empreinte SHA-256 (hexadécimal)."""
    empreinte, recu = hashlib.sha256(), 0
    requete = urllib.request.Request(url, headers={"User-Agent": "ProximityChat"})
    with urllib.request.urlopen(requete, timeout=delai) as reponse, open(destination, "wb") as f:
        total = int(reponse.headers.get("Content-Length") or 0)
        while bloc := reponse.read(256 * 1024):
            recu += len(bloc)
            if recu > TAILLE_MAX:
                raise ValueError("fichier trop gros")
            empreinte.update(bloc)
            f.write(bloc)
            if total:
                progression(min(recu / total, 1.0))
    return empreinte.hexdigest()


def lancer_installateur(chemin, journal_installation=None):
    """Lance l'installateur à part : il continue après la fermeture du logiciel."""
    drapeaux = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    options = list(OPTIONS_INSTALLATEUR)
    if journal_installation:
        options.append(f"/LOG={journal_installation}")
    subprocess.Popen([str(chemin), *options], creationflags=drapeaux, close_fds=True)


class MiseAJour:
    def __init__(self, version, dossier: Path, site, quand_installation=None,
                 lire_json=lire_json_web, telecharger=telecharger_web, lancer=lancer_installateur):
        self.version = version
        self.dossier = Path(dossier) / "maj"
        self.site = site.rstrip("/")
        self.quand_installation = quand_installation or (lambda: None)
        self.lire_json, self.telecharger, self.lancer = lire_json, telecharger, lancer
        self.verrou = threading.Lock()
        self.etat = "aucune"       # aucune | disponible | telechargement | installation | erreur
        self.version_dispo = ""
        self.progression = 0.0
        self.message = ""
        self._url = self._sha = None
        self.fichier_en_cours = self.dossier / "en-cours.json"
        self.journal_installation = self.dossier / "installation.log"

    # --- 0. la mise à jour précédente a-t-elle marché ? -----------------------------------------
    def bilan_precedent(self):
        """À appeler au lancement. Si une installation était en cours et que la version n'a pas
        changé, elle a échoué : on le dit dans la fenêtre et on garde la trace dans le journal."""
        try:
            attendu = json.loads(self.fichier_en_cours.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        self.fichier_en_cours.unlink(missing_ok=True)
        cible = str(attendu.get("version", ""))
        if version_tuple(self.version) and version_tuple(cible) and version_tuple(self.version) >= version_tuple(cible):
            logging.info("mise à jour vers %s réussie", cible)
            return True
        logging.warning("mise à jour vers %s ratée : le logiciel est toujours en %s", cible, self.version)
        try:
            fin = self.journal_installation.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
            logging.warning("fin du journal d'installation :\n%s", "\n".join(fin))
        except OSError:
            logging.warning("pas de journal d'installation (l'installateur n'a sans doute pas démarré)")
        with self.verrou:
            self.etat = "erreur"
            self.message = (f"La mise à jour vers la version {cible} n'a pas pu s'installer. "
                            "Clique sur « Réessayer », ou télécharge-la sur proximitychat.fr.")
        return False

    def resume(self) -> dict:
        return {"etat": self.etat, "version": self.version_dispo,
                "progression": round(self.progression, 3), "message": self.message}

    def nettoyer(self):
        """Supprime les installateurs téléchargés lors d'une mise à jour précédente (le journal reste)."""
        for vieux in self.dossier.glob("*.exe"):
            try:
                vieux.unlink()
            except OSError:
                pass

    # --- 1. y a-t-il plus récent ? -------------------------------------------------------------
    def verifier(self) -> bool:
        if self.etat in ("telechargement", "installation"):
            return False
        version = version_tuple(self.version)
        securite = self.lire_json(self.site + "/securite.json")
        dispo = version_tuple(securite.get("version", ""))
        if not dispo or not version or dispo <= version:
            with self.verrou:
                if self.etat == "erreur" and not self._url:   # échec ancien, plus rien à installer
                    self.etat, self.message = "aucune", ""
            return False
        if securite.get("fichier", NOM_INSTALLATEUR) != NOM_INSTALLATEUR:
            return False
        # Toujours la page des versions GitHub du projet, construite ici (jamais une adresse lue ailleurs)
        lien = f"https://github.com/{DEPOT}/releases/download/v{'.'.join(map(str, dispo))}/{NOM_INSTALLATEUR}"
        sha = str(securite.get("sha256", "")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            return False
        with self.verrou:
            self._url, self._sha = lien, sha
            self.version_dispo = ".".join(map(str, dispo))
            if self.etat != "erreur":
                self.etat, self.message = "disponible", ""
        logging.info("mise à jour disponible : %s", self.version_dispo)
        return True

    def boucle(self, arret: threading.Event):
        if arret.wait(PREMIERE_VERIFICATION):
            return
        self.bilan_precedent()
        self.nettoyer()
        while True:
            try:
                self.verifier()
            except Exception as e:    # pas d'Internet, GitHub indisponible… : on réessaiera plus tard
                logging.info("mise à jour : vérification impossible (%s)", e)
            if arret.wait(INTERVALLE):
                return

    # --- 2. télécharger, vérifier, installer (après le clic) --------------------------------------
    def installer(self) -> bool:
        with self.verrou:
            if self.etat not in ("disponible", "erreur") or not self._url:
                return False
            self.etat, self.progression, self.message = "telechargement", 0.0, ""
        threading.Thread(target=self._telecharger_et_lancer, daemon=True, name="maj").start()
        return True

    def _telecharger_et_lancer(self):
        destination = self.dossier / f"ProximityChat-Setup-{self.version_dispo}.exe"
        try:
            self.dossier.mkdir(parents=True, exist_ok=True)
            obtenue = self.telecharger(self._url, destination, self._avancer)
            if obtenue.lower() != self._sha:
                destination.unlink(missing_ok=True)
                logging.warning("mise à jour annulée : empreinte %s au lieu de %s", obtenue, self._sha)
                return self._erreur("Le fichier téléchargé n'est pas celui qui a été vérifié : mise à jour annulée.")
            self.progression = 1.0
            self.fichier_en_cours.write_text(json.dumps({"version": self.version_dispo, "depuis": self.version,
                                                         "date": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
            self.journal_installation.unlink(missing_ok=True)
            self.lancer(destination, self.journal_installation)
        except Exception as e:
            destination.unlink(missing_ok=True)
            logging.warning("mise à jour impossible : %s", e)
            return self._erreur("Téléchargement impossible. Vérifie ta connexion à Internet, puis réessaie.")
        logging.info("installation de la version %s lancée", self.version_dispo)
        self.etat = "installation"
        self.quand_installation()

    def _avancer(self, part):
        self.progression = part

    def _erreur(self, message):
        self.etat, self.message, self.progression = "erreur", message, 0.0
