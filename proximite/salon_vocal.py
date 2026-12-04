"""Salon vocal dans le navigateur : le chat de proximité sans rien installer chez les joueurs.

Le joueur ouvre un lien (https), choisit son nom et autorise le micro. C'est tout.

Comment ça marche :
  - la voix va directement d'un navigateur à l'autre (WebRTC), elle ne passe pas par ce PC ;
  - ce PC sert la page, présente les joueurs les uns aux autres (« signalisation ») et envoie
    les positions plusieurs fois par seconde ;
  - chaque navigateur règle le volume et la gauche/droite de chaque voix selon la distance
    (Web Audio), comme le faisait Mumble : plein volume jusqu'à 2 m, plus rien après 6 m.

Le micro n'est autorisé par les navigateurs que sur une page https (ou sur ce PC lui-même) :
pour les joueurs, on passe par Tailscale Funnel (voir lien_funnel()).

Messages envoyés au navigateur (flux « server-sent events », une ligne JSON par message) :
  {"type": "arrivee", "id": ..., "nom": ...}      un joueur arrive
  {"type": "depart", "id": ...}                    un joueur part
  {"type": "signal", "de": id, "donnees": {...}}   message WebRTC d'un autre joueur
  {"type": "positions", "positions": {...}, "loin": [...]}
  {"type": "remplace"}                             même nom connecté ailleurs : celui-ci s'arrête

Bibliothèque standard uniquement.
"""

import json
import queue
import secrets
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from proximite.mumble_link import TAILLE_CARTE_M
from proximite.reseau import nom_normalise

PORT_VOIX = 8090
JOUEURS_MAX = 16
ATTENTE_FLUX = 30.0      # secondes pour ouvrir le flux après avoir rejoint, sinon on oublie
PING = 15.0              # un commentaire toutes les 15 s garde le flux ouvert (proxys)
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")


@dataclass
class Participant:
    id: str
    nom: str
    file: queue.Queue = field(default_factory=queue.Queue)
    depuis: float = field(default_factory=time.monotonic)
    flux_ouvert: bool = False


class SalonVocal:
    def __init__(self, controle, port: int = PORT_VOIX, hote: str = "127.0.0.1",
                 taille_carte: float = TAILLE_CARTE_M, distance_min: float = 2.0,
                 distance_max: float = 6.0):
        self.controle = controle
        self.reglages = {"taille": taille_carte, "min": distance_min, "max": distance_max}
        self.participants: dict[str, Participant] = {}
        self.verrou = threading.Lock()
        self.dernier: dict = {"type": "positions", "positions": {}, "loin": []}
        salon = self

        class Requetes(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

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
                    self._json(200, {"noms": salon.controle.instantane()["joueurs"]})
                elif chemin == "/flux":
                    parametres = dict(p.partition("=")[::2] for p in requete.split("&") if p)
                    salon._flux(self, parametres.get("id", ""))
                else:
                    self._repondre(404, b"introuvable", "text/plain; charset=utf-8")

            def do_POST(self):
                if "application/json" not in self.headers.get("Content-Type", ""):
                    return self._json(415, {"erreur": "JSON attendu"})
                try:
                    longueur = max(0, min(int(self.headers.get("Content-Length", 0)), 65536))
                    message = json.loads(self.rfile.read(longueur))
                    if not isinstance(message, dict):
                        raise ValueError
                except (ValueError, TypeError):
                    return self._json(400, {"erreur": "message illisible"})
                if self.path == "/rejoindre":
                    code, reponse = salon.rejoindre(message.get("nom"))
                elif self.path == "/signal":
                    code, reponse = salon.relayer(message.get("de"), message.get("a"),
                                                  message.get("donnees"))
                elif self.path == "/quitter":
                    salon.retirer(str(message.get("id", "")))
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

    def rejoindre(self, nom) -> tuple[int, dict]:
        nom = " ".join(str(nom or "").split())
        if not nom or len(nom) > 32:
            return 400, {"erreur": "nom vide ou trop long (32 caractères max)"}
        connu = next((j for j in self.controle.instantane()["joueurs"]
                      if nom_normalise(j) == nom_normalise(nom)), None)
        if connu:
            nom = connu   # même écriture que dans le panneau
        else:
            self.controle.envoyer({"action": "ajouter", "nom": nom})   # apparaît dans le panneau
        with self.verrou:
            for ancien in [p for p in self.participants.values() if nom_normalise(p.nom) == nom_normalise(nom)]:
                ancien.file.put({"type": "remplace"})
                self._retirer_sans_verrou(ancien.id)
            if len(self.participants) >= JOUEURS_MAX:
                return 503, {"erreur": f"salon plein ({JOUEURS_MAX} joueurs)"}
            nouveau = Participant(secrets.token_urlsafe(12), nom)
            autres = [{"id": p.id, "nom": p.nom} for p in self.participants.values()]
            for p in self.participants.values():
                p.file.put({"type": "arrivee", "id": nouveau.id, "nom": nom})
            self.participants[nouveau.id] = nouveau
            nouveau.file.put(self.dernier)
        print(f"Salon vocal : {nom} arrive ({len(autres) + 1} dans le salon)")
        return 200, {"id": nouveau.id, "nom": nom, "pairs": autres, "reglages": self.reglages}

    def relayer(self, de, a, donnees) -> tuple[int, dict]:
        if not isinstance(donnees, dict):
            return 400, {"erreur": "données manquantes"}
        with self.verrou:
            if de not in self.participants:
                return 404, {"erreur": "inconnu (reconnecte-toi)"}
            cible = self.participants.get(a)
            if cible is None:
                return 404, {"erreur": "destinataire parti"}
            cible.file.put({"type": "signal", "de": de, "donnees": donnees})
        return 200, {"ok": True}

    def retirer(self, id_: str) -> None:
        with self.verrou:
            parti = self._retirer_sans_verrou(id_)
        if parti:
            print(f"Salon vocal : {parti.nom} part")

    def _retirer_sans_verrou(self, id_: str):
        parti = self.participants.pop(id_, None)
        if parti:
            parti.file.put(None)   # ferme son flux
            for p in self.participants.values():
                p.file.put({"type": "depart", "id": id_})
        return parti

    def _flux(self, requete: BaseHTTPRequestHandler, id_: str) -> None:
        with self.verrou:
            participant = self.participants.get(id_)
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

    def diffuser(self, positions: dict, loin=()) -> None:
        message = {"type": "positions",
                   "positions": {nom: [round(x, 4), round(y, 4)] for nom, (x, y) in positions.items()},
                   "loin": sorted(loin)}
        maintenant = time.monotonic()
        with self.verrou:
            self.dernier = message
            for p in list(self.participants.values()):
                if not p.flux_ouvert and maintenant - p.depuis > ATTENTE_FLUX:
                    self._retirer_sans_verrou(p.id)   # a rejoint mais n'a jamais ouvert le flux
                else:
                    p.file.put(message)

    def noms_connectes(self) -> list:
        with self.verrou:
            return [p.nom for p in self.participants.values()]

    def etats(self) -> dict:
        """{nom: True} : dans le salon vocal = la voix marche (colonne « Mumble » du panneau)."""
        return {nom: True for nom in self.noms_connectes()}

    def fermer(self):
        with self.verrou:
            for p in self.participants.values():
                p.file.put(None)
            self.participants.clear()
        self.serveur.shutdown()
        self.serveur.server_close()


def ouvrir_salon(salon: "SalonVocal", internet: bool) -> str:
    """Affiche comment les joueurs rejoignent le salon vocal. Renvoie le lien à leur donner."""
    local = f"http://127.0.0.1:{salon.port}/"
    lien = lien_funnel(salon.port) if internet else None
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
  .erreur { color:var(--rouge); font-size:14px; margin-top:10px; min-height:1em; }
  .etat { display:flex; align-items:center; gap:8px; font-size:15px; }
  .pastille { width:10px; height:10px; border-radius:50%; background:var(--gris); flex:none; }
  .ok { background:var(--vert); } .attente { background:var(--jaune); } .ko { background:var(--rouge); }
  .ligne { display:flex; align-items:center; gap:10px; padding:8px 0; border-top:1px solid #2c3a47; }
  .ligne:first-child { border-top:0; }
  .nom { flex:1; } .detail { color:var(--gris); font-size:12px; }
  .barre { width:90px; height:6px; background:#0f1923; border-radius:3px; overflow:hidden; }
  .barre i { display:block; height:100%; width:0; background:var(--vert); transition:width .2s; }
  .rangee { display:flex; gap:10px; } .rangee button { margin-top:0; }
  input[type=range] { width:100%; }
  canvas { width:100%; max-width:240px; aspect-ratio:1; background:#0f1923; border-radius:6px; display:block; margin:0 auto; }
  #niveau { height:6px; } #niveau i { background:var(--jaune); }
  [hidden] { display:none !important; }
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
    <button id="entrer">Rejoindre</button>
    <p class="astuce">🎧 Mets un casque : sans casque, les autres s'entendent en écho.<br>
       Le navigateur va demander le micro : clique <b>Autoriser</b>.</p>
    <p class="erreur" id="erreur"></p>
  </section>

  <section id="salon" hidden>
    <div class="bloc">
      <div class="etat"><span class="pastille" id="p-etat"></span><span id="t-etat">Connexion…</span></div>
      <p class="detail" id="t-carte" style="margin:8px 0 0"></p>
    </div>
    <div class="bloc">
      <label>Ton micro</label>
      <div class="barre" id="niveau" style="width:100%"><i></i></div>
      <div class="rangee" style="margin-top:12px">
        <button id="micro" class="gris">🎤 Couper mon micro</button>
      </div>
      <label for="volume" style="margin-top:14px">Volume des autres</label>
      <input id="volume" type="range" min="0" max="200" value="100">
    </div>
    <div class="bloc">
      <label>Joueurs</label>
      <div id="liste"><p class="detail">Personne d'autre pour l'instant.</p></div>
    </div>
    <div class="bloc">
      <label>Carte (toi en blanc, les autres en couleur, cercle = portée)</label>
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
const $ = (id) => document.getElementById(id);
const norm = (n) => String(n).trim().replace(/\s+/g, " ").toLowerCase();

let moi = null, reglages = null, ctx = null, micro = null, sortie = null, flux = null;
let pairs = new Map(), positions = {}, loin = new Set(), recuA = 0, envois = Promise.resolve();
let premierePosition = true;

async function poster(chemin, donnees) {
  const r = await fetch(chemin, {method: "POST", headers: {"Content-Type": "application/json"},
                                 body: JSON.stringify(donnees)});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erreur || ("erreur " + r.status));
  return j;
}
function signaler(a, donnees) {   // dans l'ordre : l'offre arrive avant les candidats
  envois = envois.then(() => poster("signal", {de: moi.id, a, donnees}).catch(() => {}));
}

// --- accueil ---------------------------------------------------------------------------------
async function chargerNoms() {
  const choix = $("choix");
  const garde = localStorage.getItem("nom") || "";
  let noms = [];
  try { noms = (await (await fetch("noms")).json()).noms; } catch (e) {}
  choix.innerHTML = "";
  for (const n of noms) choix.add(new Option(n, n));
  choix.add(new Option("Autre nom…", ""));
  const trouve = noms.find((n) => norm(n) === norm(garde));
  if (trouve) choix.value = trouve;
  else if (garde || !noms.length) { choix.value = ""; $("autre").value = garde; }
  $("autre").hidden = choix.value !== "";
}
$("choix").onchange = () => { $("autre").hidden = $("choix").value !== ""; if (!$("autre").hidden) $("autre").focus(); };

$("entrer").onclick = async () => {
  const nom = ($("choix").value || $("autre").value).trim();
  if (!nom) { $("erreur").textContent = "Écris ton nom."; return; }
  $("entrer").disabled = true; $("erreur").textContent = "";
  try {
    ctx = new AudioContext();
    if (location.hash === "#bip") {           // test sans micro : un petit son continu
      const o = ctx.createOscillator(), d = ctx.createMediaStreamDestination(), g = ctx.createGain();
      o.frequency.value = 440 + Math.random() * 300; g.gain.value = 0.2;
      o.connect(g).connect(d); o.start(); micro = d.stream;
    } else {
      micro = await navigator.mediaDevices.getUserMedia(
        {audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    }
  } catch (e) {
    $("erreur").textContent = "Micro refusé ou introuvable. Autorise le micro (icône à gauche de l'adresse), puis réessaie.";
    $("entrer").disabled = false; return;
  }
  sortie = ctx.createGain(); sortie.connect(ctx.destination);
  mesurerMicro();
  localStorage.setItem("nom", nom);
  try { await entrer(nom); }
  catch (e) { $("erreur").textContent = e.message; $("entrer").disabled = false; return; }
  $("accueil").hidden = true; $("salon").hidden = false;
  setInterval(veiller, 1000);
  requestAnimationFrame(dessiner);
};

async function entrer(nom) {
  const r = await poster("rejoindre", {nom});
  moi = {id: r.id, nom: r.nom}; reglages = r.reglages;
  flux = new EventSource("flux?id=" + encodeURIComponent(r.id));
  flux.onmessage = (e) => recevoir(JSON.parse(e.data));
  flux.onerror = () => reconnecter();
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
    try { await entrer(moi.nom); } catch (e) { reconnecter(); }
  }, 2000);
}

// --- messages du serveur ---------------------------------------------------------------------
function recevoir(m) {
  if (m.type === "positions") { positions = m.positions; loin = new Set(m.loin.map(norm)); recuA = Date.now(); appliquer(); }
  else if (m.type === "arrivee") creerPair(m.id, m.nom, false);
  else if (m.type === "depart") fermerPair(m.id);
  else if (m.type === "signal") surSignal(m.de, m.donnees);
  else if (m.type === "remplace") {
    moi = null; flux.close(); for (const id of [...pairs.keys()]) fermerPair(id);
    etat("ko", "Ce nom s'est connecté ailleurs (autre onglet ?). Recharge la page pour revenir.");
  }
}

// --- connexions avec les autres joueurs ------------------------------------------------------
function creerPair(id, nom, initiateur) {
  if (pairs.has(id)) return pairs.get(id);
  const pc = new RTCPeerConnection({iceServers: ICE});
  const gain = ctx.createGain(); gain.gain.value = 0;
  const panner = new PannerNode(ctx, {panningModel: "HRTF", distanceModel: "linear",
    refDistance: reglages.min, maxDistance: reglages.max, rolloffFactor: 1});
  gain.connect(panner).connect(sortie);
  const p = {id, nom, pc, gain, panner, audio: null, attente: [], chaine: Promise.resolve(),
             distance: null, audible: false, place: false};
  pairs.set(id, p);
  for (const piste of micro.getTracks()) pc.addTrack(piste, micro);
  pc.ontrack = (e) => {
    const flot = e.streams[0] || new MediaStream([e.track]);
    if (p.audio) return;
    p.audio = new Audio(); p.audio.muted = true; p.audio.srcObject = flot;   // sinon Chrome reste muet
    p.audio.play().catch(() => {});
    ctx.createMediaStreamSource(flot).connect(gain);
  };
  pc.onicecandidate = (e) => { if (e.candidate) signaler(id, {candidat: e.candidate}); };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === "failed" && initiateur) pc.restartIce();
    afficherListe();
  };
  if (initiateur) {
    pc.onnegotiationneeded = async () => {
      await pc.setLocalDescription();
      signaler(id, {description: pc.localDescription});
    };
  }
  afficherListe(); appliquer();
  return p;
}

function surSignal(de, d) {
  const p = pairs.get(de);
  if (!p) return;
  p.chaine = p.chaine.then(async () => {
    try {
      if (d.description) {
        await p.pc.setRemoteDescription(d.description);
        for (const c of p.attente.splice(0)) await p.pc.addIceCandidate(c).catch(() => {});
        if (d.description.type === "offer") {
          await p.pc.setLocalDescription();
          signaler(de, {description: p.pc.localDescription});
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
  p.pc.close(); p.gain.disconnect(); p.panner.disconnect();
  if (p.audio) p.audio.srcObject = null;
  pairs.delete(id); afficherListe();
}

// --- le son selon la distance ----------------------------------------------------------------
function enMetres(pos) { return [pos[0] * reglages.taille, pos[1] * reglages.taille]; }

function appliquer() {
  if (!moi || !ctx) return;
  const t = ctx.currentTime, lissage = premierePosition ? 0.001 : 0.12;
  const pos = {}; for (const [n, p] of Object.entries(positions)) pos[norm(n)] = p;
  const frais = Date.now() - recuA < SANS_NOUVELLES;
  const ici = frais ? pos[norm(moi.nom)] : null;
  const ecarte = !ici || loin.has(norm(moi.nom));
  const L = ctx.listener;
  if (ici) {
    const [x, z] = enMetres(ici);
    if (L.positionX) { L.positionX.setTargetAtTime(x, t, lissage); L.positionZ.setTargetAtTime(z, t, lissage); }
    else L.setPosition(x, 0, z);
    premierePosition = false;
  }
  for (const p of pairs.values()) {
    const sa = frais ? pos[norm(p.nom)] : null;
    p.place = !!sa;
    p.audible = !ecarte && !!sa && !loin.has(norm(p.nom));
    if (sa) {
      const [x, z] = enMetres(sa);
      p.panner.positionX.setTargetAtTime(x, t, lissage);
      p.panner.positionZ.setTargetAtTime(z, t, lissage);
      p.distance = ici ? Math.hypot(x - enMetres(ici)[0], z - enMetres(ici)[1]) : null;
    } else p.distance = null;
    p.gain.gain.setTargetAtTime(p.audible ? 1 : 0, t, 0.05);
  }
  afficherEtatCarte(ici, ecarte, frais);
  afficherListe();
}

function volumeEntendu(p) {   // même calcul que le PannerNode « linear »
  if (!p.audible || p.distance === null) return 0;
  const {min, max} = reglages;
  return Math.max(0, Math.min(1, 1 - (Math.max(p.distance, min) - min) / (max - min)));
}

function veiller() { if (Date.now() - recuA >= SANS_NOUVELLES) appliquer(); }

// --- affichage -------------------------------------------------------------------------------
function etat(classe, texte) { $("p-etat").className = "pastille " + classe; $("t-etat").textContent = texte; }

function afficherEtatCarte(ici, ecarte, frais) {
  if (!frais) $("t-carte").textContent = "L'observateur ne répond pas : personne ne s'entend pour l'instant.";
  else if (loin.has(norm(moi.nom))) $("t-carte").textContent = "Tu es mis à l'écart (mort ou mode silence) : tu n'entends personne.";
  else if (!ici) $("t-carte").textContent = "Pas encore vu sur la carte : l'observateur doit te placer.";
  else $("t-carte").textContent = "Vu sur la carte ✔";
  const connectes = [...pairs.values()].filter((p) => p.pc.connectionState === "connected").length;
  if (moi) etat(ici && !ecarte ? "ok" : "attente",
                `${moi.nom} · ${connectes} joueur(s) relié(s)`);
}

function afficherListe() {
  const liste = $("liste");
  if (!pairs.size) { liste.innerHTML = '<p class="detail">Personne d\'autre pour l\'instant.</p>'; return; }
  liste.innerHTML = "";
  for (const p of [...pairs.values()].sort((a, b) => a.nom.localeCompare(b.nom))) {
    const s = p.pc.connectionState;
    const classe = s === "connected" ? "ok" : (s === "failed" || s === "closed") ? "ko" : "attente";
    const detail = s === "failed" ? "connexion impossible (réseau trop fermé)"
      : s !== "connected" ? "connexion…"
      : !p.place ? "pas sur la carte" : loin.has(norm(p.nom)) ? "à l'écart"
      : p.distance === null ? "" : `${p.distance.toFixed(1)} m`;
    const ligne = document.createElement("div");
    ligne.className = "ligne";
    ligne.innerHTML = `<span class="pastille ${classe}"></span><span class="nom"></span>
      <span class="detail"></span><span class="barre"><i style="width:${Math.round(volumeEntendu(p) * 100)}%"></i></span>`;
    ligne.querySelector(".nom").textContent = p.nom;
    ligne.querySelector(".detail").textContent = detail;
    liste.appendChild(ligne);
  }
}

function dessiner() {
  const c = $("carte"), g = c.getContext("2d"), w = c.width;
  g.clearRect(0, 0, w, w);
  const pos = {}; for (const [n, p] of Object.entries(positions)) pos[norm(n)] = p;
  const ici = moi && pos[norm(moi.nom)];
  if (ici && reglages) {
    g.strokeStyle = "#3ddc9755"; g.beginPath();
    g.arc(ici[0] * w, ici[1] * w, reglages.max / reglages.taille * w, 0, 7); g.stroke();
  }
  for (const p of pairs.values()) {
    const sa = pos[norm(p.nom)]; if (!sa) continue;
    g.fillStyle = volumeEntendu(p) > 0 ? "#3ddc97" : "#ff4655";
    g.beginPath(); g.arc(sa[0] * w, sa[1] * w, 4, 0, 7); g.fill();
  }
  if (ici) { g.fillStyle = "#fff"; g.beginPath(); g.arc(ici[0] * w, ici[1] * w, 5, 0, 7); g.fill(); }
  requestAnimationFrame(dessiner);
}

function mesurerMicro() {
  const a = ctx.createAnalyser(); a.fftSize = 512;
  ctx.createMediaStreamSource(micro).connect(a);
  const d = new Uint8Array(a.fftSize);
  setInterval(() => {
    a.getByteTimeDomainData(d);
    let m = 0; for (const v of d) m = Math.max(m, Math.abs(v - 128));
    $("niveau").firstElementChild.style.width = Math.min(100, m / 64 * 100) + "%";
  }, 100);
}

$("micro").onclick = () => {
  const piste = micro.getAudioTracks()[0];
  piste.enabled = !piste.enabled;
  $("micro").textContent = piste.enabled ? "🎤 Couper mon micro" : "🔇 Micro coupé : clique pour parler";
  $("micro").className = piste.enabled ? "gris" : "";
};
$("volume").oninput = () => { if (sortie) sortie.gain.value = $("volume").value / 100; };
addEventListener("pagehide", () => { if (moi) navigator.sendBeacon("quitter", new Blob([JSON.stringify({id: moi.id})], {type: "application/json"})); });

chargerNoms();
</script>
</body>
</html>
"""
