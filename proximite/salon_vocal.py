"""Salon vocal dans le navigateur : le chat de proximité sans rien installer chez les joueurs.

Le joueur ouvre un lien (https), choisit son nom et autorise le micro. C'est tout.

Comment ça marche :
  - la voix va directement d'un navigateur à l'autre (WebRTC), elle ne passe pas par ce PC ;
  - ce PC sert la page, présente les joueurs les uns aux autres (« signalisation ») et envoie
    les positions plusieurs fois par seconde ;
  - chaque navigateur règle le volume de chaque voix selon la distance (son mono)
    (Web Audio). La portée et la façon dont le son baisse se règlent dans le panneau de
    l'observateur ; chaque joueur règle son micro, ses touches et le volume de chacun.

Le micro n'est autorisé par les navigateurs que sur une page https (ou sur ce PC lui-même) :
pour les joueurs, on passe par Tailscale Funnel (voir lien_funnel()).

Messages envoyés au navigateur (flux « server-sent events », une ligne JSON par message) :
  {"type": "arrivee", "id": ..., "nom": ...}      un joueur arrive
  {"type": "depart", "id": ...}                    un joueur part
  {"type": "signal", "de": id, "donnees": {...}}   message WebRTC d'un autre joueur
  {"type": "positions", "positions": {...}, "directions": {nom: degrés}, "loin": [...],
   "morts": [...], "reglages": {...}}
     directions : où regarde chaque joueur (0 = haut de la carte, sens horaire), si on le sait
     reglages : plein, portee, courbe, morts_entre_eux, morts_ecoutent, taille, mode
  {"type": "remplace"}                             même nom connecté ailleurs : celui-ci s'arrête
  {"type": "exclu"}                                supprimé du panneau par l'organisateur : il s'arrête

Bibliothèque standard uniquement.
"""

import json
import queue
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .http_outils import lire_json
from pathlib import Path

from proximite.mumble_link import TAILLE_CARTE_M
from proximite.reseau import nom_normalise

PORT_VOIX = 8090
JOUEURS_MAX = 16
ATTENTE_FLUX = 30.0      # secondes pour ouvrir le flux après avoir rejoint, sinon on oublie
PING = 15.0              # un commentaire toutes les 15 s garde le flux ouvert (proxys)
# Sécurités : le lien est public (Internet), et un navigateur peut se figer (veille, onglet gelé)
FILE_MAX = 400           # messages en attente pour un joueur ; au-delà il est déconnecté (il se reconnecte seul)
POSITIONS_RETARD = 20    # s'il a déjà 20 messages en retard, on saute les positions (les suivantes les remplacent)
CORPS_MAX = 65536        # taille max d'un message (octets)
VOYANTE = "voyante"      # rôle qui peut voir le rôle d'un autre joueur (nom sans majuscule ni accent)
DELAI_VOYANTE = 300.0    # ... une fois toutes les 5 minutes
ENVOI_MAX = 20.0         # secondes pour envoyer un message à un navigateur, sinon on coupe
GRACE_AJOUT = 5.0        # secondes laissées au panneau pour ajouter un nouveau venu avant de vérifier
ARRIVEES_PAR_MINUTE = 40 # au-delà, « réessaie dans un moment » (quelqu'un qui recharge en boucle)
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")


@dataclass
class Participant:
    id: str
    nom: str
    file: queue.Queue = field(default_factory=lambda: queue.Queue(FILE_MAX))
    depuis: float = field(default_factory=time.monotonic)
    flux_ouvert: bool = False
    # Secret connu seulement de ce navigateur : sans lui, impossible de parler ou de partir
    # à sa place (l'id, lui, est montré aux autres joueurs)
    jeton: str = field(default_factory=lambda: secrets.token_urlsafe(18))


class SalonVocal:
    def __init__(self, controle, port: int = PORT_VOIX, hote: str = "127.0.0.1",
                 taille_carte: float = TAILLE_CARTE_M, distance_min: float = 2.0,
                 distance_max: float = 6.0, code: str | None = None, relais=None):
        """code : si donné, remplace le code du salon (sinon celui retenu, géré dans le panneau).
        Avec un code, il faut le connaître pour entrer (le lien des joueurs le contient)."""
        self.controle = controle
        self.relais = relais   # serveur relais (TURN) facultatif, voir relais.py
        controle.ecouter_roles(self._envoyer_roles)
        self._visions: dict = {}   # {(tirage, nom de la voyante): heure de sa dernière vision}
        if code:
            controle.definir_code(code)
        self.taille_carte = taille_carte
        if (distance_min, distance_max) != (2.0, 6.0):   # --min / --max du simulateur
            erreur = controle.regler_son({"plein": distance_min, "portee": distance_max})
            if erreur:
                print(f"Réglage du son refusé : {erreur}")
        self.participants: dict[str, Participant] = {}
        self.verrou = threading.Lock()
        self.dernier: dict = {"type": "positions", "positions": {}, "loin": []}
        self.arrivees: list[float] = []   # heures des dernières arrivées (limite par minute)
        salon = self

        class Requetes(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 30   # connexion muette 30 s : fermée (le flux règle son propre délai)

            def log_message(self, *args):
                pass

            def _repondre(self, code, contenu: bytes, type_contenu: str):
                self.send_response(code)
                self.send_header("Content-Type", type_contenu)
                self.send_header("Content-Length", str(len(contenu)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(contenu)

            def _json(self, code, donnees):
                self._repondre(code, json.dumps(donnees, ensure_ascii=False).encode("utf-8"),
                               "application/json; charset=utf-8")

            def do_GET(self):
                chemin, _, requete = self.path.partition("?")
                if chemin == "/":
                    self._repondre(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif chemin == "/noms":
                    parametres = dict(p.partition("=")[::2] for p in requete.split("&") if p)
                    if not salon.code_bon(urllib.parse.unquote_plus(parametres.get("code", ""))):
                        return self._json(200, {"noms": [], "code": True})   # code demandé : on ne montre rien
                    self._json(200, {"noms": salon.controle.instantane()["joueurs"],
                                     "protege": salon.code is not None})
                elif chemin == "/flux":
                    parametres = dict(p.partition("=")[::2] for p in requete.split("&") if p)
                    salon._flux(self, salon.id_du_jeton(urllib.parse.unquote_plus(parametres.get("jeton", ""))))
                else:
                    self._repondre(404, b"introuvable", "text/plain; charset=utf-8")

            def do_POST(self):
                code, message = lire_json(self, CORPS_MAX)
                if message is None:
                    return self._json(code, {"erreur": "message illisible ou trop gros"})
                if self.path == "/rejoindre":
                    if salon.code_bon(message.get("code")):
                        code, reponse = salon.rejoindre(message.get("nom"))
                    else:
                        code, reponse = 403, {"erreur": "code du salon faux ou manquant (demande le lien à l'organisateur)",
                                              "code": True}
                elif self.path == "/signal":
                    code, reponse = salon.relayer(salon.id_du_jeton(message.get("jeton")),
                                                  message.get("a"), message.get("donnees"))
                elif self.path == "/voir":
                    code, reponse = salon.voir(message.get("jeton"), message.get("cible"))
                elif self.path == "/quitter":
                    id_ = salon.id_du_jeton(message.get("jeton"))
                    if id_:
                        salon.retirer(id_)
                    code, reponse = 200, {"ok": True}
                else:
                    code, reponse = 404, {"erreur": "introuvable"}
                self._json(code, reponse)

        try:
            self.serveur = ThreadingHTTPServer((hote, port), Requetes)
        except OSError as erreur:
            raise SystemExit(f"Impossible d'ouvrir le salon vocal sur le port {port} "
                             f"({erreur.strerror or erreur}). Choisis-en un autre avec --voix.") from erreur
        self.serveur.daemon_threads = True
        self.port = self.serveur.server_address[1]
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    # --- joueurs ----------------------------------------------------------------------------

    @property
    def code(self) -> str | None:
        """Code du salon actuel (il peut changer pendant la partie, depuis le panneau)."""
        return self.controle.instantane()["code"]

    def code_bon(self, code) -> bool:
        attendu = self.code
        if attendu is None:
            return True
        return isinstance(code, str) and secrets.compare_digest(code.strip().encode(), attendu.encode())

    def rejoindre(self, nom) -> tuple[int, dict]:
        nom = " ".join(str(nom or "").split())
        if not nom or len(nom) > 32:
            return 400, {"erreur": "nom vide ou trop long (32 caractères max)"}
        maintenant = time.monotonic()
        with self.verrou:
            self.arrivees = [t for t in self.arrivees if maintenant - t < 60]
            if len(self.arrivees) >= ARRIVEES_PAR_MINUTE:
                return 429, {"erreur": "trop de connexions d'un coup : réessaie dans une minute"}
            self.arrivees.append(maintenant)
        with self.verrou:
            deja_la = any(nom_normalise(p.nom) == nom_normalise(nom) for p in self.participants.values())
            if len(self.participants) >= JOUEURS_MAX and not deja_la:   # avant d'ajouter au panneau
                return 503, {"erreur": f"salon plein ({JOUEURS_MAX} joueurs)"}
        connu = next((j for j in self.controle.instantane()["joueurs"]
                      if nom_normalise(j) == nom_normalise(nom)), None)
        if connu:
            nom = connu   # même écriture que dans le panneau
        else:
            erreur = self.controle.envoyer({"action": "ajouter", "nom": nom})   # apparaît dans le panneau
            if erreur:
                return 503, {"erreur": erreur}
        with self.verrou:
            for ancien in [p for p in self.participants.values() if nom_normalise(p.nom) == nom_normalise(nom)]:
                self._mettre(ancien, {"type": "remplace"})
                self._retirer_sans_verrou(ancien.id)
            if len(self.participants) >= JOUEURS_MAX:
                return 503, {"erreur": f"salon plein ({JOUEURS_MAX} joueurs)"}
            nouveau = Participant(secrets.token_urlsafe(12), nom)
            autres = [{"id": p.id, "nom": p.nom} for p in self.participants.values()]
            for p in list(self.participants.values()):
                self._mettre(p, {"type": "arrivee", "id": nouveau.id, "nom": nom})
            self.participants[nouveau.id] = nouveau
            self._mettre(nouveau, self.dernier)
            if self.controle.roles_public()["tirage"]:   # rôles déjà tirés : il reçoit le sien
                self._mettre(nouveau, self._message_roles(nom))
        print(f"Salon vocal : {nom} arrive ({len(autres) + 1} dans le salon)")
        ice = self.relais.serveurs() if self.relais else []   # hors verrou : peut demander à Cloudflare
        return 200, {"id": nouveau.id, "jeton": nouveau.jeton, "nom": nom, "pairs": autres,
                     "reglages": self.reglages(), "ice": ice}

    def _message_roles(self, nom: str) -> dict:
        """Message pour UN joueur : son rôle à lui, et ce que tout le monde sait."""
        public = self.controle.roles_public()
        role = self.controle.role_de(nom)
        message = {"type": "roles", "tirage": public["tirage"], "role": role,
                   "composition": public["composition"], "reveles": public["reveles"],
                   "joueurs": public["joueurs"]}
        if role and nom_normalise(role) == VOYANTE:
            message["pouvoir"] = {"delai": DELAI_VOYANTE, "pret_dans": self._attente_voyante(public["tirage"], nom)}
        return message

    def _attente_voyante(self, tirage, nom) -> float:
        derniere = self._visions.get((tirage, nom_normalise(nom)))
        return 0.0 if derniere is None else max(0.0, DELAI_VOYANTE - (time.monotonic() - derniere))

    def voir(self, jeton, cible) -> tuple[int, dict]:
        """La voyante clique sur un joueur : elle seule reçoit son rôle (une fois toutes les 5 min)."""
        id_ = self.id_du_jeton(jeton)
        with self.verrou:
            moi = self.participants.get(id_) if id_ else None
        if moi is None:
            return 404, {"erreur": "inconnu (reconnecte-toi)"}
        role = self.controle.role_de(moi.nom)
        if not role or nom_normalise(role) != VOYANTE:
            return 403, {"erreur": "seule la voyante a ce pouvoir"}
        public = self.controle.roles_public()
        if not isinstance(cible, str) or nom_normalise(cible) == nom_normalise(moi.nom):
            return 400, {"erreur": "choisis un autre joueur"}
        vrai = next((n for n in public["joueurs"] if nom_normalise(n) == nom_normalise(cible)), None)
        role_cible = self.controle.role_de(vrai) if vrai else None
        if role_cible is None:
            return 400, {"erreur": "ce joueur n'a pas de rôle"}
        with self.verrou:
            attente = self._attente_voyante(public["tirage"], moi.nom)
            if attente > 0:
                return 429, {"erreur": f"pouvoir pas encore rechargé (encore {attente / 60:.0f} min)",
                             "pret_dans": attente}
            self._visions[(public["tirage"], nom_normalise(moi.nom))] = time.monotonic()
        return 200, {"nom": vrai, "role": role_cible, "pret_dans": DELAI_VOYANTE}

    def _envoyer_roles(self) -> None:
        """Après un tirage (bouton Go du panneau) : chacun reçoit son rôle, et seulement le sien."""
        with self.verrou:
            participants = list(self.participants.values())
        messages = [(p, self._message_roles(p.nom)) for p in participants]
        with self.verrou:
            for p, message in messages:
                if self.participants.get(p.id) is p:
                    self._mettre(p, message)
        public = self.controle.roles_public()
        if public["tirage"] and public["reveles"] is None:
            print(f"Rôles tirés en secret pour {public['nombre']} joueur(s) "
                  f"({', '.join(f'{n} {r}' for r, n in public['composition'].items())})")
        elif public["reveles"]:
            print("Rôles révélés à tous")
        else:
            print("Rôles effacés")

    def id_du_jeton(self, jeton) -> str | None:
        """Id du joueur qui possède ce jeton secret (None si personne)."""
        if not isinstance(jeton, str) or not jeton:
            return None
        with self.verrou:
            for p in self.participants.values():
                if secrets.compare_digest(p.jeton.encode(), jeton.encode()):
                    return p.id
        return None

    def relayer(self, de, a, donnees) -> tuple[int, dict]:
        if not isinstance(donnees, dict):
            return 400, {"erreur": "données manquantes"}
        with self.verrou:
            if de not in self.participants:
                return 404, {"erreur": "inconnu (reconnecte-toi)"}
            cible = self.participants.get(a)
            if cible is None:
                return 404, {"erreur": "destinataire parti"}
            self._mettre(cible, {"type": "signal", "de": de, "donnees": donnees})
        return 200, {"ok": True}

    def retirer(self, id_: str) -> None:
        with self.verrou:
            parti = self._retirer_sans_verrou(id_)
        if parti:
            print(f"Salon vocal : {parti.nom} part")

    def _retirer_sans_verrou(self, id_: str):
        parti = self.participants.pop(id_, None)
        if parti:
            self._fermer_file(parti)
            for p in list(self.participants.values()):
                self._mettre(p, {"type": "depart", "id": id_})
        return parti

    def _mettre(self, p: Participant, message) -> bool:
        """Met un message dans la file d'un joueur (verrou pris). File pleine = navigateur figé :
        on le déconnecte (sa page se reconnecte toute seule quand elle se réveille)."""
        try:
            p.file.put_nowait(message)
            return True
        except queue.Full:
            if self.participants.get(p.id) is p:
                print(f"Salon vocal : {p.nom} ne répond plus, déconnecté (il se reconnectera)")
                self._retirer_sans_verrou(p.id)
            return False

    @staticmethod
    def _fermer_file(p: Participant) -> None:
        """Ferme le flux d'un joueur, même si sa file est pleine."""
        while True:
            try:
                p.file.put_nowait(None)
                return
            except queue.Full:
                try:
                    p.file.get_nowait()
                except queue.Empty:
                    pass

    def _flux(self, requete: BaseHTTPRequestHandler, id_: str | None) -> None:
        with self.verrou:
            participant = self.participants.get(id_) if id_ else None
            if participant:
                participant.flux_ouvert = True
        if participant is None:
            return requete._repondre(404, b"inconnu", "text/plain; charset=utf-8")
        requete.send_response(200)
        requete.send_header("Content-Type", "text/event-stream; charset=utf-8")
        requete.send_header("Cache-Control", "no-store")
        requete.send_header("X-Accel-Buffering", "no")
        requete.send_header("Connection", "close")
        requete.end_headers()
        requete.close_connection = True
        try:
            requete.connection.settimeout(ENVOI_MAX)   # navigateur qui ne lit plus : on n'attend pas sans fin
        except OSError:
            pass
        try:
            while True:
                try:
                    message = participant.file.get(timeout=PING)
                except queue.Empty:
                    requete.wfile.write(b": ping\n\n")
                    requete.wfile.flush()
                    continue
                if message is None:
                    return
                donnees = json.dumps(message, ensure_ascii=False).encode("utf-8")
                requete.wfile.write(b"data: " + donnees + b"\n\n")
                requete.wfile.flush()
        except OSError:
            pass   # navigateur fermé
        finally:
            with self.verrou:
                encore_la = self.participants.get(id_) is participant
            if encore_la:
                self.retirer(id_)

    # --- appelé par la boucle principale -----------------------------------------------------

    def reglages(self) -> dict:
        """Ce que chaque navigateur doit savoir pour régler le son (vient du panneau)."""
        etat = self.controle.instantane()
        return dict(etat["son"], taille=self.taille_carte, mode=etat["mode"])

    def diffuser(self, positions: dict, loin=(), directions=None) -> None:
        etat = self.controle.instantane()
        message = {"type": "positions",
                   "positions": {nom: [round(x, 4), round(y, 4)] for nom, (x, y) in positions.items()},
                   "directions": {nom: round(a) for nom, a in (directions or {}).items()},
                   "loin": sorted(loin),
                   "morts": sorted(n for n, e in etat["etats"].items() if e == "mort"),
                   "reglages": dict(etat["son"], taille=self.taille_carte, mode=etat["mode"])}
        maintenant = time.monotonic()
        dans_le_panneau = {nom_normalise(n) for n in etat["joueurs"]}
        with self.verrou:
            self.dernier = message
            for p in list(self.participants.values()):
                if nom_normalise(p.nom) not in dans_le_panneau and maintenant - p.depuis >= GRACE_AJOUT:
                    # Supprimé du panneau (✕) : il sort du salon, et sa page ne se reconnecte pas
                    self._mettre(p, {"type": "exclu"})
                    self._retirer_sans_verrou(p.id)
                    print(f"Salon vocal : {p.nom} retiré (supprimé du panneau)")
                elif not p.flux_ouvert and maintenant - p.depuis > ATTENTE_FLUX:
                    self._retirer_sans_verrou(p.id)   # a rejoint mais n'a jamais ouvert le flux
                elif p.file.qsize() < POSITIONS_RETARD:   # en retard : les positions suivantes remplaceront
                    self._mettre(p, message)

    def noms_connectes(self) -> list:
        with self.verrou:
            return [p.nom for p in self.participants.values()]

    def etats(self) -> dict:
        """{nom: True} : dans le salon vocal = la voix marche (colonne « Mumble » du panneau)."""
        return {nom: True for nom in self.noms_connectes()}

    def fermer(self):
        with self.verrou:
            for p in self.participants.values():
                self._fermer_file(p)
            self.participants.clear()
        self.serveur.shutdown()
        self.serveur.server_close()


def ouvrir_salon(salon: "SalonVocal", internet: bool) -> str:
    """Affiche comment les joueurs rejoignent le salon vocal. Renvoie le lien à leur donner."""
    local = f"http://127.0.0.1:{salon.port}/"
    lien = lien_funnel(salon.port) if internet else None
    salon.controle.lien_salon = lien or local   # pour le bloc « Salon vocal » du panneau
    if salon.code:   # le code est dans le lien : les joueurs n'ont rien à taper
        suite = "?code=" + urllib.parse.quote(salon.code)
        local += suite
        lien = lien + suite if lien else None
    if lien:
        print(f"Salon vocal sur Internet : {lien}")
        print("  -> envoie ce lien aux joueurs : ils l'ouvrent, choisissent leur nom, autorisent le micro.")
    else:
        print(f"Salon vocal (sur ce PC seulement) : {local}")
        print("  -> pour les joueurs, relance avec --internet (Tailscale Funnel).")
    return lien or local


def lien_funnel(port: int, tailscale: Path = TAILSCALE, executer=subprocess.run) -> str | None:
    """Ouvre le salon sur Internet avec Tailscale Funnel. Renvoie le lien https, ou None.

    Funnel doit être autorisé une fois sur le compte Tailscale : si ce n'est pas le cas,
    tailscale affiche un lien pour l'activer (on le montre tel quel).
    """
    chemin = str(tailscale) if tailscale.exists() else shutil.which("tailscale")
    if not chemin:
        print("Tailscale n'est pas installé : le salon vocal n'est ouvert que sur ce PC.")
        return None
    try:
        etat = json.loads(executer([chemin, "status", "--json"], capture_output=True, text=True,
                                   timeout=10).stdout or "{}")
        nom_dns = (etat.get("Self") or {}).get("DNSName", "").rstrip(".")
        if not nom_dns:
            print("Tailscale n'est pas connecté (icône près de l'horloge > Log in).")
            return None
        resultat = executer([chemin, "funnel", "--bg", str(port)], capture_output=True, text=True,
                            timeout=15)
    except subprocess.TimeoutExpired as attente:
        # Funnel pas encore autorisé : tailscale affiche un lien et attend qu'on l'ouvre
        texte = "".join(t.decode() if isinstance(t, bytes) else (t or "")
                        for t in (attente.stdout, attente.stderr)).strip()
        print("Tailscale Funnel attend ton accord (une seule fois) :\n" + texte +
              "\nOuvre ce lien, active Funnel, puis relance avec --internet.")
        return None
    except (OSError, ValueError) as erreur:
        print(f"Tailscale Funnel n'a pas marché ({erreur}).")
        return None
    if resultat.returncode != 0:
        print("Tailscale Funnel n'a pas pu s'ouvrir :\n" + (resultat.stderr or resultat.stdout).strip())
        return None
    return f"https://{nom_dns}/"


PAGE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chat de proximité</title>
<style>
  :root { color-scheme: dark; --fond:#0f1923; --carte:#1b2733; --texte:#ece8e1; --gris:#8b97a3;
          --rouge:#ff4655; --vert:#3ddc97; --jaune:#f5c542; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, "Segoe UI", sans-serif; background:var(--fond); color:var(--texte);
         display:flex; justify-content:center; padding:24px 12px; }
  main { width:100%; max-width:460px; }
  h1 { font-size:22px; margin:0 0 4px; } h1 span { color:var(--rouge); }
  .sous { color:var(--gris); margin:0 0 20px; font-size:14px; }
  .bloc { background:var(--carte); border-radius:10px; padding:16px; margin-bottom:14px; }
  label { display:block; font-size:13px; color:var(--gris); margin-bottom:6px; }
  select, input[type=text] { width:100%; padding:10px; border-radius:6px; border:1px solid #2c3a47;
         background:#0f1923; color:var(--texte); font-size:16px; }
  button { width:100%; padding:12px; border:0; border-radius:6px; background:var(--rouge); color:white;
           font-size:16px; font-weight:600; cursor:pointer; margin-top:12px; }
  button.gris { background:#2c3a47; } button:disabled { opacity:.5; cursor:default; }
  .astuce { font-size:13px; color:var(--gris); margin-top:10px; }
  button.lien { background:none; border:none; color:#7fc8ff; text-decoration:underline; padding:0;
                width:auto; margin:0; font-size:inherit; cursor:pointer; }
  .cadenas { background:#2c3a47; border-radius:10px; padding:10px 12px; font-size:14px; margin:12px 0 4px; }
  .erreur { color:var(--rouge); font-size:14px; margin-top:10px; min-height:1em; }
  .etat { display:flex; align-items:center; gap:8px; font-size:15px; }
  .pastille { width:10px; height:10px; border-radius:50%; background:var(--gris); flex:none; }
  .ok { background:var(--vert); } .attente { background:var(--jaune); } .ko { background:var(--rouge); }
  h2 { font-size:13px; text-transform:uppercase; letter-spacing:.05em; color:var(--gris); margin:0 0 12px; }
  .joueur { padding:5px 0; border-top:1px solid #2c3a47; } .joueur:first-child { border-top:0; }
  .joueur.silencieux .nom { color:var(--gris); }
  .ligne { display:flex; align-items:center; gap:10px; }
  .ligne-volume { display:flex; align-items:center; gap:8px; margin-top:3px; }
  .ligne-volume button.petit { padding:3px 8px; }
  .ligne-volume input { flex:1; } .pourcent { width:42px; text-align:right; }
  button.petit { width:auto; padding:6px 10px; font-size:13px; font-weight:500; margin-top:8px; }
  .ligne-volume button.petit { margin-top:0; }
  .titre-curseur { display:flex; justify-content:space-between; margin-top:14px; }
  .titre-curseur b { color:var(--texte); font-weight:600; }
  .choix3 { display:grid; grid-template-columns:repeat(3,1fr); gap:6px; }
  .choix3 button { margin-top:0; background:#2c3a47; font-size:14px; padding:10px 4px; }
  .choix3 button.actif { background:var(--rouge); }
  .niveau-ligne { display:flex; align-items:center; gap:10px; margin-top:12px; }
  .niveau-ligne .barre { flex:1; position:relative; overflow:visible; height:10px; }
  #niveau i { background:var(--gris); border-radius:3px; transition:none; }
  #niveau.actif i { background:var(--vert); }
  #marque-seuil { position:absolute; top:-3px; bottom:-3px; width:2px; background:var(--jaune); }
  #parle { width:120px; }
  .alerte { color:var(--jaune); font-size:13px; margin:8px 0 0; }
  .case { display:flex; gap:8px; align-items:center; color:var(--texte); font-size:14px; margin-top:12px; cursor:pointer; }
  .case input { width:16px; height:16px; flex:none; }
  .avance { margin-top:12px; font-size:14px; } .avance summary { cursor:pointer; color:var(--gris); }
  .nom { flex:1; } .detail { color:var(--gris); font-size:12px; }
  .barre { width:90px; height:6px; background:#0f1923; border-radius:3px; overflow:hidden; }
  .barre i { display:block; height:100%; width:0; background:var(--vert); transition:width .2s; }
  .rangee { display:flex; gap:10px; } .rangee button { margin-top:0; }
  input[type=range] { width:100%; }
  canvas { width:100%; max-width:240px; aspect-ratio:1; background:#0f1923; border-radius:6px; display:block; margin:0 auto; }
  [hidden] { display:none !important; }
  #roue { max-width:260px; background:none; margin-top:4px; }
  .role-texte { text-align:center; font-size:22px; font-weight:700; margin-top:10px; min-height:1.3em; }
  .role-texte small { display:block; font-size:12px; font-weight:400; color:var(--gris); }
  .flou { filter:blur(14px); }
  .choix-joueurs { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }
  .choix-joueurs button { width:auto; margin:0; padding:8px 12px; font-size:14px; background:#2c3a47; }
  .choix-joueurs button:not(:disabled):hover { background:#6a4fb3; }
  .vision { font-size:14px; margin-top:6px; } .vision b { color:var(--jaune); }
  .pouvoir { border-top:1px solid #2c3a47; margin-top:14px; padding-top:12px; }
</style>
</head>
<body>
<main>
  <h1>Chat de <span>proximité</span></h1>
  <p class="sous">Tu entends les autres selon leur distance sur la carte.</p>

  <section id="accueil" class="bloc">
    <label for="choix">Ton nom de joueur</label>
    <select id="choix"></select>
    <input id="autre" type="text" maxlength="32" placeholder="Ton nom" hidden>
    <div id="bloc-code" hidden>
      <p class="cadenas">🔒 <b>Salon protégé</b> : ouvre le lien complet envoyé par l'organisateur
         (il contient le code), ou tape le code ici.</p>
      <label for="code">Code du salon</label>
      <input id="code" type="text" maxlength="64" placeholder="Demande-le à l'organisateur" autocomplete="off">
    </div>
    <p class="cadenas" id="code-retenu" hidden>🔒 Salon protégé · <b>code retenu par ce navigateur</b>
       (pas besoin de le retaper). <button type="button" id="oublier" class="lien">Oublier le code</button></p>
    <button id="entrer">Rejoindre</button>
    <p class="astuce">🎧 <b>Mets un casque</b> : sans casque, les autres s'entendent en écho.<br>
       Le navigateur va demander le micro : clique <b>Autoriser</b>.</p>
    <p class="erreur" id="erreur"></p>
  </section>

  <section id="salon" hidden>
    <div class="bloc">
      <div class="etat"><span class="pastille" id="p-etat"></span><span id="t-etat">Connexion…</span></div>
      <p class="detail" id="t-carte" style="margin:8px 0 0"></p>
    </div>

    <div class="bloc" id="bloc-role" hidden>
      <h2>🎭 Ton rôle</h2>
      <canvas id="roue" width="520" height="520"></canvas>
      <div id="role-texte" class="role-texte"></div>
      <button class="gris petit" id="role-cacher">🙈 Cacher mon rôle</button>
      <div id="pouvoir" class="pouvoir" hidden>
        <h2>🔮 Pouvoir de la voyante</h2>
        <p class="detail" id="pouvoir-etat"></p>
        <div id="pouvoir-joueurs" class="choix-joueurs"></div>
        <div id="visions"></div>
      </div>
      <div id="role-reveles" class="pouvoir" hidden></div>
    </div>

    <div class="bloc">
      <h2>Mon micro</h2>
      <div id="bloc-choix-micro">
        <label for="choix-micro">Micro utilisé</label>
        <select id="choix-micro"></select>
      </div>
      <div class="niveau-ligne">
        <div class="barre" id="niveau"><i></i><b id="marque-seuil" hidden></b></div>
        <span id="parle" class="detail">—</span>
      </div>
      <p class="alerte" id="alerte-micro" hidden></p>

      <label for="gain-micro" class="titre-curseur">Volume de mon micro <b id="v-gain-micro"></b></label>
      <input id="gain-micro" type="range" min="0" max="300" step="5">

      <label class="titre-curseur">Quand mon micro est actif</label>
      <div class="choix3">
        <button data-parole="toujours">Toujours</button>
        <button data-parole="voix">Quand je parle</button>
        <button data-parole="touche">Touche (talkie)</button>
      </div>
      <div id="bloc-seuil" hidden>
        <label for="seuil" class="titre-curseur">Sensibilité (la barre doit dépasser le trait) <b id="v-seuil"></b></label>
        <input id="seuil" type="range" min="0" max="90" step="1">
      </div>
      <div id="bloc-touche" hidden>
        <button class="gris petit" id="touche-ptt"></button>
      </div>

      <div class="rangee" style="margin-top:12px">
        <button id="micro" class="gris">🎤 Couper mon micro</button>
      </div>
      <button class="gris petit" id="touche-muet"></button>
      <label class="case"><input type="checkbox" id="ecoute">M'entendre (pour tester le micro, avec un casque)</label>
      <details class="avance">
        <summary>Qualité du son</summary>
        <label class="case"><input type="checkbox" id="antiEcho">Anti-écho (seulement si tu n'as pas de casque : abîme la voix)</label>
        <label class="case"><input type="checkbox" id="antiBruit">Anti-bruit (si les autres entendent ton clavier ou ton ventilateur)</label>
        <label class="case"><input type="checkbox" id="volumeAuto">Volume automatique (peut donner un son « compressé »)</label>
        <p class="detail" id="qualite"></p>
      </details>
      <p class="astuce">Les touches ne marchent que si <b>cet onglet est devant</b> : pendant que tu joues,
        le navigateur ne voit pas ton clavier. En jeu, choisis <b>« Quand je parle »</b> : ton micro
        s'allume tout seul dès que tu parles.</p>
    </div>

    <div class="bloc">
      <h2>Ce que j'entends</h2>
      <div id="bloc-sortie" hidden>
        <label for="choix-sortie">Casque / haut-parleurs</label>
        <select id="choix-sortie"></select>
      </div>
      <label for="volume" class="titre-curseur">Volume général <b id="v-volume"></b></label>
      <input id="volume" type="range" min="0" max="200" step="5">
    </div>

    <div class="bloc">
      <h2>Joueurs</h2>
      <p class="detail" id="personne">Personne d'autre pour l'instant.</p>
      <div id="liste"></div>
    </div>

    <div class="bloc">
      <h2>Carte</h2>
      <p class="detail" style="margin:0 0 8px">Toi en blanc, les autres en vert si tu les entends. Cercle plein = plein volume, cercle pointillé = portée.</p>
      <canvas id="carte" width="300" height="300"></canvas>
    </div>
    <p class="astuce">Laisse cet onglet ouvert pendant la partie (tu peux aller sur Valorant).</p>
  </section>
</main>
<script>
"use strict";
const ICE = [{urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]},
             {urls: "stun:stun.cloudflare.com:3478"}];
const SANS_NOUVELLES = 3000;     // ms sans positions : l'observateur ne répond plus
const MAINTIEN_VOIX = 600;       // ms : le micro reste ouvert un peu après la fin d'un mot
const $ = (id) => document.getElementById(id);
const norm = (n) => String(n).trim().replace(/\s+/g, " ").toLowerCase();

// Réglages du joueur, gardés dans ce navigateur
const DEFAUT = {micro: "", sortie: "", gain: 100, parole: "voix", seuil: 20, volume: 100, volumes: {},
                antiEcho: false, antiBruit: false, volumeAuto: false, version: 2,
                ptt: {code: "KeyV", nom: "V"}, muet: {code: "KeyM", nom: "M"}};
let cfg = {...DEFAUT};
try {
  const garde = JSON.parse(localStorage.getItem("reglages-joueur") || "{}");
  if ((garde.version || 1) < 2) {   // avant : anti-écho et anti-bruit cochés, ce qui abîmait la voix
    delete garde.antiEcho; delete garde.antiBruit; delete garde.volumeAuto;
  }
  cfg = {...DEFAUT, ...garde, version: 2};
} catch (e) {}
const garder = () => localStorage.setItem("reglages-joueur", JSON.stringify(cfg));

let moi = null, reglages = null, ctx = null, flux = null;
let micro = null, sourceMicro = null, gainMicro = null, porte = null, envoi = null, ecoute = null, analyse = null;
let sortie = null, muet = false, toucheEnfoncee = false, attenteTouche = null, derniereVoix = 0, silenceDepuis = 0;
let directions = {};
let pairs = new Map(), positions = {}, loin = new Set(), morts = new Set(), recuA = 0, envois = Promise.resolve();


async function poster(chemin, donnees) {
  const r = await fetch(chemin, {method: "POST", headers: {"Content-Type": "application/json"},
                                 body: JSON.stringify(donnees)});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erreur || ("erreur " + r.status));
  return j;
}
function signaler(a, donnees) {   // dans l'ordre : l'offre arrive avant les candidats
  envois = envois.then(() => poster("signal", {jeton: moi.jeton, a, donnees}).catch(() => {}));
}

// --- accueil ---------------------------------------------------------------------------------
// Code du salon : pris dans le lien (?code=...) et gardé pour la prochaine fois
const codeLien = new URLSearchParams(location.search).get("code");
if (codeLien) localStorage.setItem("code-salon", codeLien);
function codeSalon() { return ($("code").value || localStorage.getItem("code-salon") || "").trim(); }

async function chargerNoms() {
  const choix = $("choix");
  const garde = localStorage.getItem("nom") || "";
  let noms = [];
  try {
    const r = await (await fetch("noms?code=" + encodeURIComponent(codeSalon()))).json();
    noms = r.noms; $("bloc-code").hidden = !r.code;
    $("code-retenu").hidden = !(r.protege && localStorage.getItem("code-salon"));
  } catch (e) {}
  choix.innerHTML = "";
  for (const n of noms) choix.add(new Option(n, n));
  choix.add(new Option("Autre nom…", ""));
  const trouve = noms.find((n) => norm(n) === norm(garde));
  if (trouve) choix.value = trouve;
  else if (garde || !noms.length) { choix.value = ""; $("autre").value = garde; }
  $("autre").hidden = choix.value !== "";
}
$("oublier").onclick = () => {   // ce navigateur ne gardera plus le code (ordinateur partagé...)
  localStorage.removeItem("code-salon"); $("code").value = "";
  if (codeLien) history.replaceState(null, "", location.pathname + location.hash);   // l'enlève du lien
  chargerNoms();
};
$("choix").onchange = () => { $("autre").hidden = $("choix").value !== ""; if (!$("autre").hidden) $("autre").focus(); };

function contraintes(id) {
  const c = {echoCancellation: cfg.antiEcho, noiseSuppression: cfg.antiBruit, autoGainControl: cfg.volumeAuto,
             channelCount: 1, sampleRate: 48000};
  if (id) c.deviceId = {ideal: id};
  return {audio: c};
}

// Opus (le codec de la voix) : on demande un meilleur débit que celui par défaut (~32 kbit/s)
// et la correction des paquets perdus. C'est ce que chaque navigateur veut RECEVOIR : l'autre
// règle son envoi d'après ça.
const DEBIT_VOIX = 96000;      // le maximum qu'on accepte de recevoir
// Ce qu'on ENVOIE : une copie de sa voix part vers chaque joueur. À 8 ou plus, on baisse un peu
// le débit de chaque copie pour ne pas saturer la connexion (48 kbit/s reste très clair en Opus).
function debitEnvoi() { const n = pairs.size; return n <= 3 ? 96000 : n <= 6 ? 64000 : 48000; }
function ameliorerSdp(description) {
  const sdp = description.sdp, opus = /a=rtpmap:(\d+) opus\/48000/i.exec(sdp);
  if (!opus) return description;
  const ligne = new RegExp("a=fmtp:" + opus[1] + " ([^\r\n]*)");
  const params = {maxaveragebitrate: DEBIT_VOIX, useinbandfec: 1, usedtx: 0, maxplaybackrate: 48000};
  const nouveau = ligne.test(sdp)
    ? sdp.replace(ligne, (tout, liste) => {
        const garde = liste.split(";").filter((x) => !(x.split("=")[0].trim() in params));
        return "a=fmtp:" + opus[1] + " " + garde.concat(Object.entries(params).map(([k, v]) => k + "=" + v)).join(";");
      })
    : sdp.replace(opus[0], opus[0] + "\r\na=fmtp:" + opus[1] + " " +
                  Object.entries(params).map(([k, v]) => k + "=" + v).join(";"));
  return {type: description.type, sdp: nouveau};
}
async function reglerDebit(pc) {   // côté envoi : débit selon le nombre de joueurs, priorité haute
  for (const envoyeur of pc.getSenders()) {
    if (!envoyeur.track) continue;
    const p = envoyeur.getParameters();
    if (!p.encodings || !p.encodings.length) p.encodings = [{}];
    p.encodings[0].maxBitrate = debitEnvoi(); p.encodings[0].priority = "high"; p.encodings[0].networkPriority = "high";
    await envoyeur.setParameters(p).catch(() => {});
  }
}
let debitActuel = 0;
function reglerTousDebits() {      // quelqu'un arrive ou part : on recalcule pour tout le monde
  if (debitEnvoi() === debitActuel) return;
  debitActuel = debitEnvoi();
  for (const p of pairs.values()) if (p.pc.connectionState === "connected") reglerDebit(p.pc);
}

$("entrer").onclick = async () => {
  const nom = ($("choix").value || $("autre").value).trim();
  if (!nom) { $("erreur").textContent = "Écris ton nom."; return; }
  try {   // code du salon vérifié AVANT de demander le micro
    const v = await (await fetch("noms?code=" + encodeURIComponent(codeSalon()))).json();
    if (v.code) {
      $("bloc-code").hidden = false;
      $("erreur").textContent = codeSalon() ? "Code du salon faux." : "Écris le code du salon (demande-le à l'organisateur).";
      return;
    }
  } catch (e) {}
  $("entrer").disabled = true; $("erreur").textContent = "";
  if (micro) {   // 2e essai (salon plein, erreur réseau...) : le micro est déjà prêt
    try { await entrer(nom); } catch (e) { $("erreur").textContent = e.message; $("entrer").disabled = false; return; }
    $("accueil").hidden = true; $("salon").hidden = false; listerAppareils(); return;
  }
  try {
    ctx = new AudioContext();
    if (location.hash === "#bip") {           // test sans micro : un petit son continu
      const o = ctx.createOscillator(), d = ctx.createMediaStreamDestination(), g = ctx.createGain();
      o.frequency.value = 440 + Math.random() * 300; g.gain.value = 0.2;
      o.connect(g).connect(d); o.start(); micro = d.stream;
    } else {
      micro = await navigator.mediaDevices.getUserMedia(contraintes(cfg.micro));
    }
  } catch (e) {
    if (ctx) { ctx.close().catch(() => {}); ctx = null; }   // on repartira de zéro au prochain essai
    micro = null;
    $("erreur").textContent = "Micro refusé ou introuvable. Autorise le micro (icône à gauche de l'adresse), puis réessaie.";
    $("entrer").disabled = false; return;
  }
  preparerAudio();
  setInterval(veiller, 1000);
  requestAnimationFrame(dessiner);
  localStorage.setItem("nom", nom);
  try { await entrer(nom); }
  catch (e) { $("erreur").textContent = e.message; $("entrer").disabled = false; return; }
  $("accueil").hidden = true; $("salon").hidden = false;
  listerAppareils();
};

// Le micro passe par : volume -> porte (coupé / voix / touche) -> ce qu'on envoie aux autres.
// Changer de micro ne change que le début de la chaîne : pas besoin de reconnecter les joueurs.
function preparerAudio() {
  gainMicro = ctx.createGain(); gainMicro.gain.value = cfg.gain / 100;
  porte = ctx.createGain(); porte.gain.value = 0;
  envoi = ctx.createMediaStreamDestination();
  ecoute = ctx.createGain(); ecoute.gain.value = 0;
  analyse = ctx.createAnalyser(); analyse.fftSize = 1024;
  const avance = ctx.createDelay(0.2); avance.delayTime.value = 0.06;
  gainMicro.connect(avance).connect(porte).connect(envoi);
  gainMicro.connect(analyse);
  gainMicro.connect(ecoute).connect(ctx.destination);
  brancherMicro(micro);
  // Limiteur : à 8 qui crient en même temps, le son ne sature pas (il ne touche pas aux voix normales)
  const limiteur = new DynamicsCompressorNode(ctx, {threshold: -6, knee: 6, ratio: 20, attack: 0.003, release: 0.25});
  limiteur.connect(ctx.destination);
  sortie = ctx.createGain(); sortie.gain.value = cfg.volume / 100; sortie.connect(limiteur);
  if (cfg.sortie && ctx.setSinkId) ctx.setSinkId(cfg.sortie).catch(() => {});
  surveillerMicro();
  afficherReglages();
}

function brancherMicro(flot) {
  if (sourceMicro) sourceMicro.disconnect();
  sourceMicro = ctx.createMediaStreamSource(flot);
  sourceMicro.connect(gainMicro);
  silenceDepuis = Date.now();
  for (const piste of flot.getAudioTracks()) {
    piste.onended = () => alerteMicro("Ton micro s'est arrêté (débranché ?). Choisis-en un autre dans la liste.");
  }
}

async function changerMicro(id) {
  try {
    const nouveau = await navigator.mediaDevices.getUserMedia(
      {audio: {...contraintes().audio, deviceId: id ? {exact: id} : undefined}});
    const ancien = micro; micro = nouveau; brancherMicro(micro);
    if (ancien) ancien.getTracks().forEach((t) => t.stop());
    cfg.micro = id; garder(); alerteMicro("");
  } catch (e) { alerteMicro("Impossible d'ouvrir ce micro (utilisé par une autre appli ?)."); }
  listerAppareils();
}

async function listerAppareils() {
  if (location.hash === "#bip" || !navigator.mediaDevices.enumerateDevices) { $("bloc-choix-micro").hidden = true; return; }
  const appareils = await navigator.mediaDevices.enumerateDevices();
  const actuel = micro && micro.getAudioTracks()[0] ? micro.getAudioTracks()[0].getSettings().deviceId : "";
  const choix = $("choix-micro"); choix.innerHTML = "";
  for (const a of appareils.filter((a) => a.kind === "audioinput")) {
    if (a.deviceId === "communications") continue;   // doublon Windows
    choix.add(new Option(a.deviceId === "default" ? "Par défaut de Windows (" + a.label.replace(/^Default - |^Par défaut - /, "") + ")"
                                                   : (a.label || "Micro"), a.deviceId));
  }
  choix.value = [...choix.options].some((o) => o.value === actuel) ? actuel : (choix.options[0] ? choix.options[0].value : "");
  if (ctx && ctx.setSinkId) {
    const sorties = appareils.filter((a) => a.kind === "audiooutput" && a.deviceId !== "communications");
    const s = $("choix-sortie"); s.innerHTML = "";
    for (const a of sorties) s.add(new Option(a.deviceId === "default" ? "Par défaut de Windows" : (a.label || "Sortie"),
                                              a.deviceId === "default" ? "" : a.deviceId));
    s.value = [...s.options].some((o) => o.value === cfg.sortie) ? cfg.sortie : "";
    $("bloc-sortie").hidden = sorties.length < 2;
  }
}
$("choix-micro").onchange = () => changerMicro($("choix-micro").value);
$("choix-sortie").onchange = () => {
  cfg.sortie = $("choix-sortie").value; garder();
  ctx.setSinkId(cfg.sortie).catch(() => {});
};
if (navigator.mediaDevices) navigator.mediaDevices.ondevicechange = () => { if (ctx) listerAppareils(); };

// Niveau du micro, porte (voix / touche / coupé) et alerte « aucun son »
function niveauMicro() {     // 0 à 100 (échelle en décibels : -60 dB = 0, 0 dB = 100)
  const d = new Float32Array(analyse.fftSize);
  analyse.getFloatTimeDomainData(d);
  let somme = 0; for (const v of d) somme += v * v;
  const db = 20 * Math.log10(Math.sqrt(somme / d.length) + 1e-9);
  return Math.max(0, Math.min(100, (db + 60) / 60 * 100));
}

function surveillerMicro() {
  setInterval(() => {
    const n = niveauMicro(), maintenant = Date.now();
    if (n >= cfg.seuil) derniereVoix = maintenant;
    const ouvert = !muet && (cfg.parole === "toujours"
      || (cfg.parole === "voix" && maintenant - derniereVoix < MAINTIEN_VOIX)
      || (cfg.parole === "touche" && toucheEnfoncee));
    porte.gain.setTargetAtTime(ouvert ? 1 : 0, ctx.currentTime, ouvert ? 0.005 : 0.05);
    $("niveau").firstElementChild.style.width = n + "%";
    $("niveau").classList.toggle("actif", ouvert);
    $("parle").textContent = muet ? "🔇 coupé" : ouvert ? "🟢 on t'entend" : cfg.parole === "touche" ? "⚪ appuie sur " + cfg.ptt.nom : "⚪ silence";
    // Aucun son du tout pendant 5 s : le micro choisi n'est sûrement pas le bon
    if (n > 8) { silenceDepuis = maintenant; if ($("alerte-micro").dataset.silence) alerteMicro(""); }
    else if (maintenant - silenceDepuis > 5000 && !$("alerte-micro").textContent) {
      alerteMicro("Aucun son ne vient de ce micro. Parle un peu : si la barre ne bouge pas, choisis un autre micro dans la liste au-dessus, ou vérifie qu'il n'est pas coupé (bouton sur le casque, paramètres son de Windows).", true);
    }
  }, 30);
}
function alerteMicro(texte, silence) {
  $("alerte-micro").textContent = texte; $("alerte-micro").hidden = !texte;
  if (silence) $("alerte-micro").dataset.silence = "1"; else delete $("alerte-micro").dataset.silence;
}

// --- réglages du joueur (boutons, curseurs, touches) -------------------------------------------
function afficherReglages() {
  $("gain-micro").value = cfg.gain; $("v-gain-micro").textContent = cfg.gain + " %";
  $("seuil").value = cfg.seuil; $("v-seuil").textContent = cfg.seuil;
  $("marque-seuil").style.left = cfg.seuil + "%";
  $("marque-seuil").hidden = cfg.parole !== "voix";
  $("volume").value = cfg.volume; $("v-volume").textContent = cfg.volume + " %";
  document.querySelectorAll("[data-parole]").forEach((b) => b.classList.toggle("actif", b.dataset.parole === cfg.parole));
  $("bloc-seuil").hidden = cfg.parole !== "voix";
  $("bloc-touche").hidden = cfg.parole !== "touche";
  $("touche-ptt").textContent = attenteTouche === "ptt" ? "Appuie sur une touche…" : `Touche pour parler : ${cfg.ptt.nom} (cliquer pour changer)`;
  $("touche-muet").textContent = attenteTouche === "muet" ? "Appuie sur une touche…" : `Raccourci couper / rétablir : ${cfg.muet.nom} (cliquer pour changer)`;
  for (const cle of ["antiEcho", "antiBruit", "volumeAuto"]) $(cle).checked = cfg[cle];
  $("micro").textContent = muet ? "🔇 Micro coupé : clique pour parler" : "🎤 Couper mon micro";
  $("micro").className = muet ? "" : "gris";
}
$("gain-micro").oninput = () => { cfg.gain = +$("gain-micro").value; gainMicro.gain.value = cfg.gain / 100; garder(); afficherReglages(); };
$("seuil").oninput = () => { cfg.seuil = +$("seuil").value; garder(); afficherReglages(); };
$("volume").oninput = () => { cfg.volume = +$("volume").value; sortie.gain.value = cfg.volume / 100; garder(); afficherReglages(); };
document.querySelectorAll("[data-parole]").forEach((b) => b.onclick = () => { cfg.parole = b.dataset.parole; garder(); afficherReglages(); });
$("micro").onclick = () => { muet = !muet; afficherReglages(); };
$("ecoute").onchange = () => { ecoute.gain.value = $("ecoute").checked ? 1 : 0; };
for (const cle of ["antiEcho", "antiBruit", "volumeAuto"]) {
  $(cle).onchange = () => { cfg[cle] = $(cle).checked; garder(); if (location.hash !== "#bip") changerMicro(cfg.micro); };
}
$("touche-ptt").onclick = () => { attenteTouche = "ptt"; afficherReglages(); };
$("touche-muet").onclick = () => { attenteTouche = "muet"; afficherReglages(); };

function nomTouche(e) {
  if (e.key === " ") return "Espace";
  return e.key.length === 1 ? e.key.toUpperCase() : e.key;
}
addEventListener("keydown", (e) => {
  if (!ctx || $("salon").hidden) return;
  if (attenteTouche) {
    e.preventDefault();
    if (e.code !== "Escape") cfg[attenteTouche] = {code: e.code, nom: nomTouche(e)};
    attenteTouche = null; garder(); afficherReglages(); return;
  }
  if (e.repeat) return;
  if (e.code === cfg.muet.code) { e.preventDefault(); muet = !muet; afficherReglages(); }
  else if (e.code === cfg.ptt.code && cfg.parole === "touche") { e.preventDefault(); toucheEnfoncee = true; }
});
addEventListener("keyup", (e) => { if (e.code === cfg.ptt.code) toucheEnfoncee = false; });
addEventListener("blur", () => { toucheEnfoncee = false; });

// --- connexion au salon ----------------------------------------------------------------------
async function entrer(nom) {
  let r;
  try { r = await poster("rejoindre", {nom, code: codeSalon()}); }
  catch (e) {
    if (/code du salon/.test(e.message)) { $("bloc-code").hidden = false; $("salon").hidden = true; $("accueil").hidden = false; }
    throw e;
  }
  if ($("code").value) localStorage.setItem("code-salon", $("code").value.trim());
  moi = {id: r.id, nom: r.nom, jeton: r.jeton}; reglages = r.reglages;
  iceRelais = Array.isArray(r.ice) ? r.ice : [];   // relais (TURN) si l'organisateur en a un
  const f = flux = new EventSource("flux?jeton=" + encodeURIComponent(r.jeton));
  f.onmessage = (e) => { if (f === flux) recevoir(JSON.parse(e.data)); };   // ignore un ancien flux
  f.onerror = () => { if (f === flux) reconnecter(); };
  etat("attente", "Connecté au salon en tant que " + r.nom);
  for (const p of r.pairs) creerPair(p.id, p.nom, true);
}

let reconnexion = null;
function reconnecter() {   // coupure (Wi-Fi, veille...) : on repart de zéro, même nom
  if (reconnexion || !moi) return;
  if (flux) flux.close();
  for (const id of [...pairs.keys()]) fermerPair(id);
  etat("ko", "Connexion perdue, nouvelle tentative…");
  reconnexion = setTimeout(async () => {
    reconnexion = null;
    try { await entrer(moi.nom); }
    catch (e) {
      if (/code du salon/.test(e.message)) {   // code changé par l'organisateur : inutile d'insister
        moi = null; etat("ko", "Le code du salon a changé : écris le nouveau code puis clique sur Rejoindre.");
        $("entrer").disabled = false;
      } else reconnecter();
    }
  }, 2000);
}

// --- messages du serveur ---------------------------------------------------------------------
function recevoir(m) {
  if (m.type === "positions") {
    positions = m.positions; loin = new Set(m.loin.map(norm)); morts = new Set((m.morts || []).map(norm));
    directions = {}; for (const [n, a] of Object.entries(m.directions || {})) directions[norm(n)] = a;
    if (m.reglages) reglages = m.reglages;
    recuA = Date.now(); appliquer();
  }
  else if (m.type === "arrivee") creerPair(m.id, m.nom, false);
  else if (m.type === "depart") fermerPair(m.id);
  else if (m.type === "signal") surSignal(m.de, m.donnees);
  else if (m.type === "roles") surRoles(m);
  else if (m.type === "exclu") {
    moi = null; flux.close(); for (const id of [...pairs.keys()]) fermerPair(id);
    etat("ko", "Tu n'es plus dans la liste des joueurs (retiré par l'organisateur, ou liste pleine). Recharge la page pour revenir.");
  }
  else if (m.type === "remplace") {
    moi = null; flux.close(); for (const id of [...pairs.keys()]) fermerPair(id);
    etat("ko", "Ce nom s'est connecté ailleurs (autre onglet ?). Recharge la page pour revenir.");
  }
}

// --- rôles secrets : une roue qui tourne et s'arrête sur MON rôle (choisi par le serveur) ---
const COULEURS_ROUE = ["#ff4655", "#3d8bfd", "#3ddc97", "#f5c542", "#a46bff", "#ff8a3d", "#2ec4c4", "#e05fa8"];
let tirageRoles = null, monRole = null, segmentsRoue = [], angleRoue = 0, roueFinie = false;
let pouvoirPret = 0, joueursRoles = [], roleCache = false;

function dessinerRoue() {
  const c = $("roue"), g = c.getContext("2d"), w = c.width, r = w / 2 - 12;
  g.clearRect(0, 0, w, w);
  const n = segmentsRoue.length, pas = 2 * Math.PI / n;
  for (let i = 0; i < n; i++) {
    const a0 = angleRoue + i * pas - Math.PI / 2;
    g.beginPath(); g.moveTo(w / 2, w / 2); g.arc(w / 2, w / 2, r, a0, a0 + pas); g.closePath();
    g.fillStyle = COULEURS_ROUE[segmentsRoue[i].couleur % COULEURS_ROUE.length]; g.fill();
    g.strokeStyle = "#0f1923"; g.lineWidth = 3; g.stroke();
    g.save(); g.translate(w / 2, w / 2); g.rotate(a0 + pas / 2);
    g.fillStyle = "#fff"; g.font = "bold 22px system-ui, sans-serif"; g.textAlign = "right"; g.textBaseline = "middle";
    const texte = segmentsRoue[i].role.length > 18 ? segmentsRoue[i].role.slice(0, 17) + "…" : segmentsRoue[i].role;
    g.fillText(texte, r - 16, 0); g.restore();
  }
  g.beginPath(); g.arc(w / 2, w / 2, 26, 0, 2 * Math.PI); g.fillStyle = "#0f1923"; g.fill();
  g.beginPath(); g.moveTo(w / 2 - 18, 2); g.lineTo(w / 2 + 18, 2); g.lineTo(w / 2, 40); g.closePath();   // flèche
  g.fillStyle = "#ece8e1"; g.fill();
}

function afficherMonRole() {
  $("role-texte").innerHTML = "";
  if (!roueFinie) { $("role-texte").textContent = "…"; return; }
  if (monRole) {
    $("role-texte").textContent = monRole;
    const s = document.createElement("small"); s.textContent = "ne le dis à personne 🤫"; $("role-texte").append(s);
  } else $("role-texte").textContent = "Pas de rôle pour toi cette fois";
}
const estVoyante = () => !!monRole && norm(monRole) === "voyante";

function tournerRoue() {
  const n = segmentsRoue.length, pas = 2 * Math.PI / n;
  const cibles = segmentsRoue.map((s, i) => s.role === monRole ? i : -1).filter((i) => i >= 0);
  const k = cibles.length ? cibles[Math.floor(Math.random() * cibles.length)] : 0;
  const fin = -(k + 0.5) * pas - 2 * Math.PI * 6 + (Math.random() - 0.5) * pas * 0.6, debut = angleRoue % (2 * Math.PI);
  const t0 = performance.now(), duree = 5000;
  roueFinie = false; afficherMonRole();
  const etape = (t) => {
    const x = Math.min(1, (t - t0) / duree), e = 1 - Math.pow(1 - x, 4);   // ralentit à la fin
    angleRoue = debut + (fin - debut) * e; dessinerRoue();
    if (x < 1) requestAnimationFrame(etape);
    else { roueFinie = true; localStorage.setItem("roue-vue", tirageRoles); afficherMonRole(); afficherPouvoir(); }
  };
  requestAnimationFrame(etape);
}

function surRoles(m) {
  if (!m.tirage) { $("bloc-role").hidden = true; tirageRoles = null; return; }
  $("bloc-role").hidden = false;
  joueursRoles = (m.joueurs || []).filter((n) => !moi || norm(n) !== norm(moi.nom));
  pouvoirPret = m.pouvoir ? Date.now() + m.pouvoir.pret_dans * 1000 : 0;
  if (m.tirage !== tirageRoles) {   // nouveau tirage : la roue tourne (une seule fois)
    tirageRoles = m.tirage; monRole = m.role;
    const roles = Object.keys(m.composition || {}).sort();
    segmentsRoue = [];
    while (segmentsRoue.length < 8 && roles.length) roles.forEach((role, i) => segmentsRoue.push({role, couleur: i}));
    if (localStorage.getItem("roue-vue") === m.tirage) {   // déjà vue (page rechargée) : directement
      const k = Math.max(0, segmentsRoue.findIndex((s) => s.role === monRole));
      angleRoue = -(k + 0.5) * 2 * Math.PI / segmentsRoue.length; roueFinie = true; dessinerRoue(); afficherMonRole();
    } else tournerRoue();
  }
  afficherPouvoir();
  const rev = $("role-reveles"); rev.hidden = !m.reveles; rev.innerHTML = "";
  if (m.reveles) {
    const h = document.createElement("h2"); h.textContent = "Rôles de tout le monde"; rev.append(h);
    for (const [nom, role] of Object.entries(m.reveles)) {
      const d = document.createElement("div"); d.className = "vision"; d.textContent = `${nom} : ${role}`; rev.append(d);
    }
  }
}

function visionsGardees() {
  try { return JSON.parse(localStorage.getItem("visions-" + tirageRoles) || "[]"); } catch (e) { return []; }
}
function afficherPouvoir() {
  $("pouvoir").hidden = !(roueFinie && estVoyante());
  if ($("pouvoir").hidden) return;
  const attente = Math.max(0, pouvoirPret - Date.now());
  $("pouvoir-etat").textContent = attente > 0
    ? `Rechargement : encore ${Math.floor(attente / 60000)}:${String(Math.floor(attente / 1000) % 60).padStart(2, "0")}`
    : "Prêt ! Clique sur un joueur pour découvrir son rôle (une fois toutes les 5 minutes).";
  const zone = $("pouvoir-joueurs");
  if (zone.childElementCount !== joueursRoles.length || zone.dataset.tirage !== tirageRoles) {
    zone.replaceChildren(); zone.dataset.tirage = tirageRoles;
    for (const nom of joueursRoles) {
      const b = document.createElement("button"); b.textContent = nom; b.onclick = () => utiliserPouvoir(nom); zone.append(b);
    }
  }
  for (const b of zone.children) b.disabled = attente > 0;
  const v = $("visions"); v.replaceChildren();
  for (const vu of visionsGardees()) {
    const d = document.createElement("div"); d.className = "vision";
    d.append("🔮 " + vu.nom + " est ");
    const b = document.createElement("b"); b.textContent = vu.role; d.append(b); v.append(d);
  }
}
async function utiliserPouvoir(nom) {
  if (!confirm(`Utiliser ton pouvoir sur ${nom} ? (prochain dans 5 minutes)`)) return;
  try {
    const r = await poster("voir", {jeton: moi.jeton, cible: nom});
    const liste = visionsGardees(); liste.unshift({nom: r.nom, role: r.role});
    localStorage.setItem("visions-" + tirageRoles, JSON.stringify(liste));
    pouvoirPret = Date.now() + r.pret_dans * 1000;
  } catch (e) { $("pouvoir-etat").textContent = e.message; return; }
  afficherPouvoir();
}
setInterval(() => { if (tirageRoles) afficherPouvoir(); }, 1000);
$("role-cacher").onclick = () => {
  roleCache = !roleCache;
  for (const id of ["roue", "role-texte", "pouvoir"]) $(id).classList.toggle("flou", roleCache);
  $("role-cacher").textContent = roleCache ? "👁 Voir mon rôle" : "🙈 Cacher mon rôle";
};

// --- connexions avec les autres joueurs ------------------------------------------------------
// Chaque voix (mono) : volume choisi pour ce joueur -> (proximité : volume selon la distance)
//                                            -> (direct : morts entre eux, plein volume)
function creerPair(id, nom, initiateur, neuf = false) {
  if (pairs.has(id)) return pairs.get(id);
  const pc = new RTCPeerConnection({iceServers: ICE.concat(iceRelais)});
  const perso = ctx.createGain(); perso.gain.value = volumePerso(nom) / 100;
  const proxi = ctx.createGain(); proxi.gain.value = 0;
  const direct = ctx.createGain(); direct.gain.value = 0;
  perso.connect(proxi).connect(sortie);
  perso.connect(direct).connect(sortie);
  const p = {id, nom, pc, perso, proxi, direct, audio: null, attente: [], chaine: Promise.resolve(),
             distance: null, volume: 0, place: false, ligne: null, initiateur, ennui: 0, relances: 0, neuf};
  pairs.set(id, p);
  for (const piste of envoi.stream.getTracks()) pc.addTrack(piste, envoi.stream);
  pc.ontrack = (e) => {
    const flot = e.streams[0] || new MediaStream([e.track]);
    if (p.audio) return;
    p.audio = new Audio(); p.audio.muted = true; p.audio.srcObject = flot;   // sinon Chrome reste muet
    p.audio.play().catch(() => {});
    p.source = ctx.createMediaStreamSource(flot); p.source.connect(perso);
  };
  pc.onicecandidate = (e) => { if (e.candidate) signaler(id, {candidat: e.candidate}); };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === "connected") { reglerDebit(pc); p.ennui = 0; p.relances = 0; }
    if (pc.connectionState === "failed" && initiateur) pc.restartIce();
    afficherListe();
  };
  if (initiateur) {
    pc.onnegotiationneeded = async () => {
      await pc.setLocalDescription();
      signaler(id, {description: ameliorerSdp(pc.localDescription), neuf: p.neuf});
      p.neuf = false;   // « neuf » : l'autre doit refaire sa connexion de zéro lui aussi
    };
  }
  creerLigne(p); afficherListe(); appliquer(); reglerTousDebits();
  return p;
}

function surSignal(de, d) {
  let p = pairs.get(de);
  if (!p) return;
  if (d.neuf && d.description && d.description.type === "offer") {   // l'autre repart de zéro
    const nom = p.nom; fermerPair(de); p = creerPair(de, nom, false);
  }
  p.chaine = p.chaine.then(async () => {
    try {
      if (d.description) {
        await p.pc.setRemoteDescription(d.description);
        for (const c of p.attente.splice(0)) await p.pc.addIceCandidate(c).catch(() => {});
        if (d.description.type === "offer") {
          await p.pc.setLocalDescription();
          signaler(de, {description: ameliorerSdp(p.pc.localDescription)});
        }
      } else if (d.candidat) {
        if (p.pc.remoteDescription) await p.pc.addIceCandidate(d.candidat).catch(() => {});
        else p.attente.push(d.candidat);
      }
    } catch (e) { console.warn("signal", e); }
  });
}

function fermerPair(id) {
  const p = pairs.get(id);
  if (!p) return;
  p.pc.close(); p.perso.disconnect(); p.proxi.disconnect(); p.direct.disconnect();
  if (p.source) p.source.disconnect();
  if (p.audio) { p.audio.pause(); p.audio.srcObject = null; }
  avantStats.delete(id);
  if (p.ligne) p.ligne.remove();
  pairs.delete(id); afficherListe(); reglerTousDebits();
}

// Toutes les secondes : une connexion coupée ou bloquée depuis 8 s est relancée (par celui
// qui l'a ouverte). Après 4 relances ratées, on la refait de zéro.
function surveillerConnexions() {
  for (const p of [...pairs.values()]) {
    const st = p.pc.connectionState;
    p.ennui = (st === "connected" || st === "closed") ? 0 : p.ennui + 1;
    if (!p.initiateur || p.ennui < 8) continue;
    p.ennui = 0; p.relances += 1;
    if (p.relances <= 4) { try { p.pc.restartIce(); } catch (e) {} }
    else { const {id, nom} = p; fermerPair(id); creerPair(id, nom, true, true); }
  }
}

// --- le son selon la distance ----------------------------------------------------------------
function enMetres(pos) { return [pos[0] * reglages.taille, pos[1] * reglages.taille]; }

function volumeDistance(d, s) {   // même calcul que le dessin du panneau de l'observateur
  if (d <= s.plein) return 1;
  if (d >= s.portee) return 0;
  const t = (d - s.plein) / (s.portee - s.plein);
  return s.courbe === "douce" ? 1 - t * t : s.courbe === "forte" ? (1 - t) * (1 - t) : 1 - t;
}

function appliquer() {
  if (!moi || !ctx || !reglages) return;
  const s = reglages, t = ctx.currentTime;
  const pos = {}; for (const [n, p] of Object.entries(positions)) pos[norm(n)] = p;
  const frais = Date.now() - recuA < SANS_NOUVELLES;
  const ici = frais ? pos[norm(moi.nom)] : null;
  const jeSuisMort = morts.has(norm(moi.nom));
  const ecarte = !ici || loin.has(norm(moi.nom));
  for (const p of pairs.values()) {
    const sa = frais ? pos[norm(p.nom)] : null, ilEstMort = morts.has(norm(p.nom));
    p.place = !!sa;
    let proche = 0, direct = 0;
    if (sa) {
      p.distance = ici ? Math.hypot(enMetres(sa)[0] - enMetres(ici)[0], enMetres(sa)[1] - enMetres(ici)[1]) : null;
    } else p.distance = null;
    if (frais && s.mode !== "silence") {
      if (jeSuisMort) {
        if (ilEstMort && s.morts_entre_eux) direct = 1;
        else if (!ilEstMort && s.morts_ecoutent && !loin.has(norm(p.nom))) direct = 1;
      } else if (!ecarte && sa && !loin.has(norm(p.nom)) && p.distance !== null) {
        proche = volumeDistance(p.distance, s);
      }
    }
    p.volume = Math.max(proche, direct);
    p.proxi.gain.setTargetAtTime(proche, t, 0.05);
    p.direct.gain.setTargetAtTime(direct, t, 0.05);
  }
  afficherEtatCarte(ici, ecarte, frais, jeSuisMort);
  afficherListe();
}

function veiller() {
  if (Date.now() - recuA >= SANS_NOUVELLES) appliquer();
  surveillerConnexions(); mesurerQualite();
}

let iceRelais = [];
const avantStats = new Map();
async function mesurerQualite() {
  const lignes = [];
  for (const p of pairs.values()) {
    if (p.pc.connectionState !== "connected") continue;
    const stats = await p.pc.getStats().catch(() => null);
    if (!stats) continue;
    // Passe-t-on par le relais ? (connexion directe impossible pour ce joueur)
    let paire = null;
    stats.forEach((r) => { if (r.type === "transport" && r.selectedCandidatePairId) paire = stats.get(r.selectedCandidatePairId); });
    const local = paire && stats.get(paire.localCandidateId), distant = paire && stats.get(paire.remoteCandidateId);
    const viaRelais = [local, distant].some((c) => c && c.candidateType === "relay");
    stats.forEach((r) => {
      if (r.type !== "inbound-rtp" || r.kind !== "audio") return;
      const avant = avantStats.get(p.id), t = r.timestamp;
      if (avant) {
        const kbits = (r.bytesReceived - avant.octets) * 8 / (t - avant.t);
        const recus = r.packetsReceived - avant.recus, perdus = r.packetsLost - avant.perdus;
        const pertes = recus + perdus > 0 ? Math.max(0, perdus) / (recus + perdus) * 100 : 0;
        lignes.push(`${p.nom}${viaRelais ? " (par le relais)" : ""} : ${kbits.toFixed(0)} kbit/s, ${pertes.toFixed(0)} % perdus` +
                    (r.jitter ? `, gigue ${(r.jitter * 1000).toFixed(0)} ms` : ""));
      }
      avantStats.set(p.id, {octets: r.bytesReceived, recus: r.packetsReceived, perdus: r.packetsLost, t});
    });
  }
  $("qualite").textContent = lignes.length ? "Ce que tu reçois — " + lignes.join(" · ") +
    " (bon : plus de 40 kbit/s et moins de 3 % perdus)" : "";
}

// --- affichage -------------------------------------------------------------------------------
function etat(classe, texte) { $("p-etat").className = "pastille " + classe; $("t-etat").textContent = texte; }

function afficherEtatCarte(ici, ecarte, frais, jeSuisMort) {
  const s = reglages;
  let texte;
  if (!frais) texte = "L'observateur ne répond pas : personne ne s'entend pour l'instant.";
  else if (s.mode === "silence") texte = "Mode silence : personne ne s'entend.";
  else if (jeSuisMort) texte = "Tu es mort : " + (s.morts_entre_eux && s.morts_ecoutent ? "tu entends les autres morts et les vivants (eux ne t'entendent pas)."
    : s.morts_entre_eux ? "tu entends seulement les autres morts." : s.morts_ecoutent ? "tu entends les vivants, mais eux ne t'entendent pas." : "tu n'entends personne.");
  else if (loin.has(norm(moi.nom))) texte = "Tu es mis à l'écart : tu n'entends personne.";
  else if (!ici) texte = "Pas encore vu sur la carte : l'observateur doit te placer.";
  else texte = s.mode === "tous" ? "Mode « tout le monde » : tu entends tout le monde ✔"
    : `Vu sur la carte ✔ · plein volume jusqu'à ${s.plein} m, plus rien après ${s.portee} m`;
  $("t-carte").textContent = texte;
  const connectes = [...pairs.values()].filter((p) => p.pc.connectionState === "connected").length;
  if (moi) etat(ici && !ecarte ? "ok" : "attente", `${moi.nom} · ${connectes} joueur(s) relié(s)`);
}

function volumePerso(nom) { const v = cfg.volumes[norm(nom)]; return v === undefined ? 100 : v; }

function creerLigne(p) {     // créée une fois : le curseur reste utilisable pendant les mises à jour
  const ligne = document.createElement("div");
  ligne.className = "joueur";
  ligne.innerHTML = `<div class="ligne"><span class="pastille"></span><span class="nom"></span>
      <span class="detail"></span><span class="barre"><i></i></span></div>
    <div class="ligne-volume"><button class="gris petit coupe" title="Couper / rétablir ce joueur">🔊</button>
      <input type="range" min="0" max="200" step="5"><span class="detail pourcent"></span></div>`;
  ligne.querySelector(".nom").textContent = p.nom;
  const curseur = ligne.querySelector("input"), bouton = ligne.querySelector(".coupe");
  const regler = (v) => {
    cfg.volumes[norm(p.nom)] = v; garder();
    p.perso.gain.setTargetAtTime(v / 100, ctx.currentTime, 0.02);
    curseur.value = v; ligne.querySelector(".pourcent").textContent = v + " %";
    bouton.textContent = v === 0 ? "🔇" : "🔊";
  };
  curseur.oninput = () => regler(+curseur.value);
  bouton.onclick = () => {
    const v = volumePerso(p.nom);
    if (v > 0) { cfg.avantCoupure = {...(cfg.avantCoupure || {}), [norm(p.nom)]: v}; regler(0); }
    else regler((cfg.avantCoupure || {})[norm(p.nom)] || 100);
  };
  curseur.value = volumePerso(p.nom);
  ligne.querySelector(".pourcent").textContent = curseur.value + " %";
  bouton.textContent = +curseur.value === 0 ? "🔇" : "🔊";
  p.ligne = ligne;
  const liste = $("liste");
  const apres = [...pairs.values()].filter((q) => q.ligne && q !== p && q.nom.localeCompare(p.nom) > 0)
    .sort((a, b) => a.nom.localeCompare(b.nom))[0];
  liste.insertBefore(ligne, apres ? apres.ligne : null);
}

function afficherListe() {
  $("personne").hidden = pairs.size > 0;
  for (const p of pairs.values()) {
    if (!p.ligne) continue;
    const s = p.pc.connectionState;
    const classe = s === "connected" ? "ok" : (s === "failed" || s === "closed") ? "ko" : "attente";
    const detail = s === "failed" ? "connexion impossible (réseau trop fermé)"
      : s !== "connected" ? "connexion…"
      : morts.has(norm(p.nom)) ? "mort" + (p.volume > 0 ? " · tu l'entends" : "")
      : !p.place ? "pas sur la carte" : loin.has(norm(p.nom)) ? "à l'écart"
      : p.distance === null ? (p.volume > 0 ? "tu l'entends" : "") : `${p.distance.toFixed(1)} m`;
    p.ligne.querySelector(".pastille").className = "pastille " + classe;
    p.ligne.querySelector(".detail").textContent = detail;
    p.ligne.querySelector(".barre i").style.width = Math.round(p.volume * 100) + "%";
    p.ligne.classList.toggle("silencieux", p.volume === 0);
  }
  trierListe();
}

// À 8 ou plus, la liste est longue : ceux que tu entends en haut, puis du plus proche au plus
// loin. Pas plus d'une fois toutes les 2 s, et jamais pendant que tu bouges un curseur.
let triA = 0, glisse = false;
$("liste").addEventListener("pointerdown", () => { glisse = true; });
addEventListener("pointerup", () => { glisse = false; });
function trierListe() {
  if (glisse || Date.now() - triA < 2000) return;
  triA = Date.now();
  const rang = (p) => [p.volume > 0 ? 0 : 1, p.distance === null ? 1e9 : p.distance, p.nom];
  const ordre = [...pairs.values()].filter((p) => p.ligne).sort((a, b) => {
    const ra = rang(a), rb = rang(b);
    return ra[0] - rb[0] || ra[1] - rb[1] || ra[2].localeCompare(rb[2]);
  });
  const liste = $("liste"), actuel = [...liste.children];
  if (ordre.every((p, i) => actuel[i] === p.ligne)) return;   // déjà dans l'ordre
  for (const p of ordre) liste.appendChild(p.ligne);
}

function dessiner() {
  const c = $("carte"), g = c.getContext("2d"), w = c.width;
  g.clearRect(0, 0, w, w);
  const pos = {}; for (const [n, p] of Object.entries(positions)) pos[norm(n)] = p;
  const ici = moi && pos[norm(moi.nom)];
  if (ici && reglages && reglages.mode === "proximite") {
    g.strokeStyle = "#3ddc97aa"; g.setLineDash([]);
    g.beginPath(); g.arc(ici[0] * w, ici[1] * w, reglages.plein / reglages.taille * w, 0, 7); g.stroke();
    g.strokeStyle = "#3ddc9766"; g.setLineDash([4, 4]);
    g.beginPath(); g.arc(ici[0] * w, ici[1] * w, reglages.portee / reglages.taille * w, 0, 7); g.stroke();
    g.setLineDash([]);
  }
  for (const p of pairs.values()) {
    const sa = pos[norm(p.nom)]; if (!sa) continue;
    g.fillStyle = p.volume > 0 ? "#3ddc97" : "#ff4655";
    g.beginPath(); g.arc(sa[0] * w, sa[1] * w, 4, 0, 7); g.fill();
  }
  if (ici) {
    g.fillStyle = "#fff"; g.beginPath(); g.arc(ici[0] * w, ici[1] * w, 5, 0, 7); g.fill();
  }
  requestAnimationFrame(dessiner);
}

addEventListener("pagehide", () => { if (moi) navigator.sendBeacon("quitter", new Blob([JSON.stringify({jeton: moi.jeton})], {type: "application/json"})); });

chargerNoms();
</script>
</body>
</html>
"""
