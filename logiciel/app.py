"""Proximity Chat — le logiciel du joueur.

Il lit SA minimap à l'écran (4 fois par seconde), en déduit SA position et l'envoie à son salon.
Sa fenêtre est une petite page web servie sur ce PC seulement (http://127.0.0.1:47811), ouverte
dans une fenêtre Edge sans barre d'adresse. Fermer la fenêtre arrête le logiciel.

    python -m logiciel.app                      utilisation normale
    python -m logiciel.app --images DOSSIER     test : rejoue des captures d'écran au lieu de l'écran
    python -m logiciel.app --sans-fenetre       ne pas ouvrir de fenêtre (tests)
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np

from logiciel import minimap
from logiciel.liaison import VERSION, Liaison, nettoyer_code
from logiciel.maj import MiseAJour
from logiciel.position import MoteurIcone, Resultat

PORT = 47811
SERVEUR_DEFAUT = "https://proximitychat.fr"
ANCIENNE_ADRESSE = "https://proximity-chat-valorant.luno378.workers.dev"   # toujours active (liens déjà partagés)
# Sites autorisés à relier ce logiciel à un salon (bouton « relier » / liaison automatique)
ORIGINES_SITE = {SERVEUR_DEFAUT, "https://www.proximitychat.fr", ANCIENNE_ADRESSE,
                 "http://127.0.0.1:8787", "http://localhost:8787"}
HOTES_LOCAUX = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
CADENCE = 0.25   # s entre deux captures


def ressource(*chemin) -> Path:
    """Fichier livré avec le logiciel (marche aussi une fois emballé par PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath("logiciel", *chemin)


def dossier_utilisateur() -> Path:
    d = os.environ.get("PROXIMITY_CHAT_DOSSIER") or Path(os.environ.get("APPDATA", Path.home())) / "ProximityChat"
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    return d


class Application:
    def __init__(self, capture, dossier: Path, serveur: str | None = None, maj: MiseAJour | None = None):
        self.dossier = dossier
        self.fichier_config = dossier / "config.json"
        self.config = {"serveur": SERVEUR_DEFAUT, "liaison": "", "assistant_fini": False}
        try:
            self.config.update(json.loads(self.fichier_config.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        if serveur:
            self.config["serveur"] = serveur
        # Un code tapé dans la fenêtre va toujours au site officiel (ou à celui donné par --serveur),
        # pas au dernier site qui a relié le logiciel
        self.serveur_base = serveur or SERVEUR_DEFAUT
        self.capture = capture
        self.moteur = MoteurIcone(minimap.charger_cartes(ressource("cartes")))
        self.liaison = Liaison(self.config["serveur"], self.config["liaison"])
        self.pause = False
        self.dernier = Resultat("cherche", message="démarrage…")
        self.dernier_coin = None
        self.message_capture = ""
        self.arret = threading.Event()
        self.derniere_demande_ui = time.monotonic()
        self.maj = maj                # None : pas de mise à jour (logiciel lancé depuis le code, tests)

    def garder(self):
        tmp = self.fichier_config.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.fichier_config)

    # --- capture et position (fil séparé) ---------------------------------------------------
    def boucle_capture(self):
        while not self.arret.is_set():
            debut = time.monotonic()
            try:
                if self.pause:
                    r = self.moteur.absent(debut, "en pause", etat="loin")
                else:
                    coin, message = self.capture.coin()
                    self.message_capture = message
                    if coin is None:
                        r = self.moteur.absent(debut, message)
                    else:
                        self.dernier_coin = coin
                        r = self.moteur.traiter(coin, debut)
                self.dernier = r
                self.liaison.position(r)
            except Exception:   # une capture ratée ne doit pas arrêter le logiciel
                logging.exception("capture")
            self.arret.wait(max(0.0, CADENCE - (time.monotonic() - debut)))

    # --- ce que la fenêtre affiche ------------------------------------------------------------
    def etat(self) -> dict:
        r = self.dernier
        calage = self.moteur.calage
        return {
            "version": VERSION, "pause": self.pause, "assistant_fini": self.config.get("assistant_fini", False),
            "capture": self.message_capture,
            "position": {"etat": r.etat, "message": r.message, "carte": r.carte,
                         "x": None if r.x is None else round(r.x, 1), "y": None if r.y is None else round(r.y, 1),
                         "icone": round(r.score_icone, 2), "visibilite": round(r.visibilite, 2)},
            "carte": calage.carte.nom if calage else "",
            "cartes_connues": [c.nom for c in self.moteur.cartes],
            "liaison": self.liaison.resume(),
            "maj": self.maj.resume() if self.maj else {"etat": "aucune"},
        }

    def apercu_png(self) -> bytes | None:
        coin = self.dernier_coin
        if coin is None:
            return None
        image = coin.copy()
        calage = self.moteur.calage
        if calage is not None:
            contour = cv2.Canny((calage.reference_ecran > 0).astype(np.uint8) * 255, 50, 150)
            image[contour > 0] = (255, 120, 220)
        r = self.dernier
        if r.icone_ecran:
            x, y, rayon = r.icone_ecran
            cv2.circle(image, (int(round(x)), int(round(y))), int(rayon) + 5, (80, 255, 120), 2, cv2.LINE_AA)
        h, l = image.shape[:2]
        f = 320 / max(h, l)
        image = cv2.resize(image, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".png", image)
        return png.tobytes() if ok else None

    def lier(self, liaison: str, serveur: str | None = None):
        if self.liaison.deja(serveur or self.config["serveur"], liaison):
            return                          # même salon, même joueur : surtout ne pas se reconnecter
        if serveur:
            self.config["serveur"] = serveur
        self.config["liaison"] = nettoyer_code(liaison)
        self.garder()
        self.liaison.changer(self.config["serveur"], self.config["liaison"])


def creer_gestionnaire(app: Application):
    dossier_ui = ressource("ui").resolve()
    types = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2"}

    class Gestionnaire(BaseHTTPRequestHandler):
        server_version = "ProximityChat"

        def log_message(self, *args):
            pass

        # --- réponses --------------------------------------------------------------------
        def repondre(self, statut, corps=b"", type_="application/json; charset=utf-8", entetes=None):
            self.send_response(statut)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (entetes or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(corps)

        def json(self, donnees, statut=200, entetes=None):
            self.repondre(statut, json.dumps(donnees, ensure_ascii=False).encode("utf-8"), entetes=entetes)

        def lire_json(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 4096:
                return None
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return None

        # --- sécurité : seulement ce PC, et seulement notre fenêtre ou notre site ----------------
        def hote_ok(self):
            return self.headers.get("Host", "") in HOTES_LOCAUX

        def depuis_la_fenetre(self):
            origine = self.headers.get("Origin")
            return self.headers.get("X-Proximity-Chat") == "1" and (
                origine is None or urlparse(origine).netloc in HOTES_LOCAUX)

        def entetes_site(self):
            origine = self.headers.get("Origin", "")
            if origine not in ORIGINES_SITE:
                return None
            return {"Access-Control-Allow-Origin": origine, "Vary": "Origin",
                    "Access-Control-Allow-Methods": "POST", "Access-Control-Allow-Headers": "Content-Type",
                    "Access-Control-Allow-Private-Network": "true", "Access-Control-Max-Age": "600"}

        def do_OPTIONS(self):
            entetes = self.entetes_site() if self.path == "/lier" and self.hote_ok() else None
            if entetes is None:
                return self.repondre(403)
            self.repondre(204, entetes=entetes)

        def do_GET(self):
            if not self.hote_ok():
                return self.repondre(403)
            chemin = urlparse(self.path).path
            if chemin == "/api/etat":
                if not self.depuis_la_fenetre():
                    return self.repondre(403)
                app.derniere_demande_ui = time.monotonic()
                return self.json(app.etat())
            if chemin == "/api/apercu.png":
                png = app.apercu_png()
                return self.repondre(200, png, "image/png") if png else self.repondre(204)
            fichier = (dossier_ui / (chemin.lstrip("/") or "index.html")).resolve()
            if dossier_ui not in fichier.parents or not fichier.is_file():   # rien en dehors de ui/
                return self.repondre(404, b"introuvable", "text/plain; charset=utf-8")
            self.repondre(200, fichier.read_bytes(), types.get(fichier.suffix, "application/octet-stream"),
                          {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"})

        def do_POST(self):
            if not self.hote_ok():
                return self.repondre(403)
            chemin = urlparse(self.path).path
            donnees = self.lire_json()
            if donnees is None:
                return self.json({"erreur": "requête illisible"}, 400)
            if chemin == "/lier":            # le site relie ce logiciel au salon qu'on vient d'ouvrir
                entetes = self.entetes_site()
                if entetes is None:
                    return self.json({"erreur": "site non autorisé"}, 403)
                liaison = nettoyer_code(donnees.get("liaison", ""))
                if len(liaison) != 10:
                    return self.json({"erreur": "code de liaison invalide"}, 400, entetes)
                if donnees.get("auto") and app.liaison.occupe_ailleurs(liaison):
                    return self.json({"erreur": "déjà relié à un autre salon ouvert", "occupe": True}, 409, entetes)
                logging.info("liaison demandée par le site (%s) : salon %s", "auto" if donnees.get("auto") else "bouton", liaison[:6])
                app.lier(liaison, self.headers.get("Origin"))
                return self.json({"ok": True, "version": VERSION}, 200, entetes)
            if not self.depuis_la_fenetre():
                return self.repondre(403)
            if chemin == "/api/lier":
                liaison = nettoyer_code(donnees.get("code", ""))
                if len(liaison) != 10:
                    return self.json({"erreur": "Le code de liaison fait 10 caractères (exemple : K7P2QX-8F3A)."}, 400)
                app.lier(liaison, app.serveur_base)
            elif chemin == "/api/delier":
                app.config["liaison"] = ""
                app.garder()
                app.liaison.delier()
            elif chemin == "/api/pause":
                app.pause = bool(donnees.get("pause"))
            elif chemin == "/api/assistant":
                app.config["assistant_fini"] = bool(donnees.get("fini", True))
                app.garder()
            elif chemin == "/api/recaler":
                app.moteur.oublier_calage()
            elif chemin == "/api/maj":    # clic sur « Mettre à jour »
                if not app.maj or not app.maj.installer():
                    return self.json({"erreur": "Aucune mise à jour à installer."}, 409)
            elif chemin == "/api/quitter":
                app.arret.set()
            else:
                return self.json({"erreur": "inconnu"}, 404)
            self.json({"ok": True})

    return Gestionnaire


def trouver_edge() -> str | None:
    candidats = [shutil.which("msedge")]
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            candidats.append(str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"))
    return next((c for c in candidats if c and Path(c).exists()), None)


def ouvrir_fenetre(app: Application):
    """Ouvre la fenêtre (Edge sans barre d'adresse) et attend qu'on la ferme."""
    adresse = f"http://127.0.0.1:{PORT}/"
    edge = trouver_edge()
    if edge:
        debut = time.monotonic()
        processus = subprocess.Popen([
            edge, f"--app={adresse}", "--window-size=980,740", f"--user-data-dir={app.dossier / 'fenetre'}",
            "--no-first-run", "--no-default-browser-check", "--disable-features=Translate,msEdgeSidebarV2"])
        while processus.poll() is None and not app.arret.is_set():
            time.sleep(0.3)
        if app.arret.is_set() or time.monotonic() - debut > 5:
            return
    else:
        webbrowser.open(adresse)
    # Fenêtre confiée à un navigateur déjà ouvert : on s'arrête quand elle ne se manifeste plus
    while not app.arret.is_set() and time.monotonic() - app.derniere_demande_ui < 120:
        time.sleep(1)


def deja_lance() -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Proximity Chat : lit ta minimap et envoie ta position à ton salon.")
    p.add_argument("--images", help="dossier de captures d'écran à rejouer (test)")
    p.add_argument("--serveur", help="adresse du site (test)")
    p.add_argument("--sans-fenetre", action="store_true")
    args = p.parse_args(argv)

    dossier = dossier_utilisateur()
    logging.basicConfig(filename=dossier / "journal.txt", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    if deja_lance():   # déjà ouvert : on remontre sa fenêtre plutôt que d'en lancer un 2e
        if not args.sans_fenetre:
            edge = trouver_edge()
            if edge:
                subprocess.Popen([edge, f"--app=http://127.0.0.1:{PORT}/", f"--user-data-dir={dossier / 'fenetre'}"])
        return 0

    if args.images:
        from logiciel.capture_coin import CaptureImages
        capture = CaptureImages(args.images)
    else:
        from logiciel.capture_coin import CaptureCoin
        capture = CaptureCoin()
    app = Application(capture, dossier, args.serveur)
    # Mises à jour : seulement pour le logiciel installé (pas en test ni lancé depuis le code)
    if getattr(sys, "frozen", False) and not args.images and not args.serveur:
        app.maj = MiseAJour(VERSION, dossier, app.serveur_base,
                            quand_installation=lambda: threading.Timer(2.5, app.arret.set).start())
    serveur = ThreadingHTTPServer(("127.0.0.1", PORT), creer_gestionnaire(app))
    serveur.daemon_threads = True
    threading.Thread(target=serveur.serve_forever, daemon=True, name="fenetre").start()
    threading.Thread(target=app.boucle_capture, daemon=True, name="capture").start()
    if app.maj:
        threading.Thread(target=app.maj.boucle, args=(app.arret,), daemon=True, name="verif-maj").start()
    logging.info("démarrage version %s", VERSION)
    try:
        if args.sans_fenetre:
            while not app.arret.wait(1):
                pass
        else:
            ouvrir_fenetre(app)
    except KeyboardInterrupt:
        pass
    app.arret.set()
    app.liaison.arreter()
    serveur.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
