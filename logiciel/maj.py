"""Mises à jour du logiciel, en un clic.

Au lancement (puis toutes les 6 heures), le logiciel regarde la dernière version publiée sur GitHub.
Si elle est plus récente, la fenêtre propose « Mettre à jour ». Rien ne se fait sans ce clic.

Au clic :
  1. l'installateur est téléchargé depuis la page des versions GitHub du projet ;
  2. son empreinte SHA-256 est comparée à celle publiée sur le site (securite.json, le fichier des
     analyses antivirus) : si elles diffèrent, le fichier est supprimé et rien n'est installé ;
  3. l'installateur est lancé sans fenêtre, le logiciel se ferme, et l'installateur le relance une fois
     la nouvelle version en place (réglages et salon gardés : ils sont dans %APPDATA%).
"""
import hashlib
import json
import logging
import re
import subprocess
import threading
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

DEPOT = "rooky378/proximity-chat-valorant"
API_DERNIERE = f"https://api.github.com/repos/{DEPOT}/releases/latest"
NOM_INSTALLATEUR = "ProximityChat-Setup.exe"
INTERVALLE = 6 * 3600          # s entre deux vérifications
PREMIERE_VERIFICATION = 5      # s après le lancement
TAILLE_MAX = 300 * 1024 * 1024
OPTIONS_INSTALLATEUR = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/relancer=1"]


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


def lancer_installateur(chemin):
    """Lance l'installateur à part : il continue après la fermeture du logiciel."""
    drapeaux = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(chemin), *OPTIONS_INSTALLATEUR], creationflags=drapeaux, close_fds=True)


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

    def resume(self) -> dict:
        return {"etat": self.etat, "version": self.version_dispo,
                "progression": round(self.progression, 3), "message": self.message}

    def nettoyer(self):
        """Supprime les installateurs téléchargés lors d'une mise à jour précédente."""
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
        publiee = self.lire_json(API_DERNIERE)
        dispo = version_tuple(publiee.get("tag_name", ""))
        if not dispo or not version or dispo <= version:
            return False
        lien = next((a.get("browser_download_url", "") for a in publiee.get("assets", [])
                     if a.get("name") == NOM_INSTALLATEUR), "")
        u = urlparse(lien)
        if u.scheme != "https" or u.netloc != "github.com" or not u.path.startswith(f"/{DEPOT}/releases/download/"):
            logging.warning("mise à jour : lien de téléchargement inattendu (%s)", lien)
            return False
        securite = self.lire_json(self.site + "/securite.json")
        if version_tuple(securite.get("version", "")) != dispo:
            return False             # analyses antivirus pas encore publiées sur le site : on attendra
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
            self.lancer(destination)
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
