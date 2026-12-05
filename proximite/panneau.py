"""Panneau de contrôle dans le navigateur (aussi depuis un téléphone).

Montre la minimap en direct, les joueurs (connecté ? vu ? vivant ?), et permet de :
  - placer un joueur : le choisir dans la liste, puis cliquer sur son icône ;
  - changer de mode (proximité / tout le monde / silence) ;
  - déclarer un joueur mort ou vivant, ajouter ou supprimer un joueur ;
  - régler le son de proximité du salon vocal (portée, comment le son baisse, les morts).

Bibliothèque standard uniquement. Par défaut, accessible seulement depuis ce PC
(http://127.0.0.1:8080) ; avec public=True, depuis tout le réseau local (téléphone...).
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

from .agents import fichier_icone, liste_agents
from .http_outils import hote_local, lire_json

PORT_PANNEAU = 8080


class Panneau:
    def __init__(self, controle, port: int = PORT_PANNEAU, public: bool = False):
        self.controle = controle
        self.verrou = threading.Lock()
        self.image_jpeg = b""
        self.etat: dict = {"info": "démarrage..."}
        panneau = self

        class Requetes(BaseHTTPRequestHandler):
            timeout = 30   # connexion muette 30 s : fermée

            def log_message(self, *args):  # pas de ligne dans la console à chaque requête
                pass

            def _adresse_ok(self) -> bool:
                """Refuse les pages web piégées qui visent le panneau via un faux nom de site."""
                if hote_local(self.headers.get("Host")):
                    return True
                self.close_connection = True
                self._repondre(403, b"adresse refusee : ouvre le panneau avec son adresse IP ou localhost",
                               "text/plain; charset=utf-8")
                return False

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
                if not self._adresse_ok():
                    return
                chemin = self.path.split("?")[0]
                if chemin == "/":
                    self._repondre(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif chemin == "/etat":
                    with panneau.verrou:
                        etat = dict(panneau.etat)
                    etat.update(panneau.controle.instantane())
                    self._json(200, etat)
                elif chemin == "/agents.json":   # la liste des agents (pour le menu)
                    self._json(200, liste_agents())
                elif chemin.startswith("/agents/") and chemin.endswith(".png"):
                    fichier = fichier_icone(chemin[len("/agents/"):-len(".png")])   # seulement un agent connu
                    if fichier is None:
                        return self._repondre(404, b"introuvable", "text/plain; charset=utf-8")
                    self._repondre(200, fichier.read_bytes(), "image/png")
                elif chemin == "/minimap.jpg":
                    with panneau.verrou:
                        image = panneau.image_jpeg
                    if image:
                        self._repondre(200, image, "image/jpeg")
                    else:
                        self._repondre(404, b"pas encore d'image", "text/plain; charset=utf-8")
                else:
                    self._repondre(404, b"introuvable", "text/plain; charset=utf-8")

            def do_POST(self):
                # Corps lu en entier avant tout refus (sinon deux requêtes se mélangent)
                code, commande = lire_json(self, 10000)
                if not self._adresse_ok():
                    return
                if self.path != "/commande":
                    return self._repondre(404, b"introuvable", "text/plain; charset=utf-8")
                if commande is None:   # pas du JSON (formulaire d'un autre site...), trop gros...
                    return self._json(code, {"erreur": "commande illisible"})
                erreur = panneau.controle.envoyer(commande)
                self._json(400 if erreur else 200, {"erreur": erreur} if erreur else {"ok": True})

        hote = "0.0.0.0" if public else "127.0.0.1"
        try:
            self.serveur = ThreadingHTTPServer((hote, port), Requetes)
        except OSError as erreur:
            raise SystemExit(f"Impossible d'ouvrir le panneau sur le port {port} "
                             f"({erreur.strerror or erreur}). Choisis-en un autre avec --panneau.") from erreur
        self.serveur.daemon_threads = True
        self.port = self.serveur.server_address[1]
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def publier(self, image_bgr, etat: dict) -> None:
        """Appelé par la boucle principale à chaque capture."""
        ok, jpeg = cv2.imencode(".jpg", image_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        with self.verrou:
            if ok:
                self.image_jpeg = jpeg.tobytes()
            self.etat = etat

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


def resumer_partie(controle, noms_connectes, places, vus, info: str, evenements=(), mumble=None) -> dict:
    """État à afficher : pour chaque joueur, connecté ? placé ? vu ? + les anomalies."""
    from collections import Counter

    from proximite.reseau import nom_normalise
    connus = {nom_normalise(n) for n in controle.instantane()["joueurs"]}
    annonces = [n for n in noms_connectes if n]
    compte = Counter(nom_normalise(n) for n in annonces)
    places_norm = {nom_normalise(n) for n in places}
    vus_norm = {nom_normalise(n) for n in vus}
    mumble_norm = {nom_normalise(n): etat for n, etat in (mumble or {}).items()}
    return {
        "info": info,
        "liste": [{"nom": nom, "connecte": compte[nom_normalise(nom)] > 0,
                   "place": nom_normalise(nom) in places_norm, "vu": nom_normalise(nom) in vus_norm,
                   "mumble": mumble_norm.get(nom_normalise(nom))}
                  for nom in controle.instantane()["joueurs"]],
        "inconnus": sorted({n for n in annonces if nom_normalise(n) not in connus}),
        "doublons": sorted({n for n in annonces if compte[nom_normalise(n)] > 1}),
        "anonymes": sum(1 for n in noms_connectes if not n),
        "evenements": list(evenements),
    }


PAGE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Proximity chat</title>
<style>
  :root {
    --fond: #f4f5f7; --carte: #ffffff; --texte: #1d2129; --doux: #646b78; --bord: #dfe2e7;
    --accent: #3b6fe0; --accent-texte: #ffffff; --ok: #1f9d55; --alerte: #c9821a; --mort: #b8323b;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fond: #14161a; --carte: #1d2026; --texte: #e8eaee; --doux: #9aa1ad; --bord: #2d313a;
      --accent: #5b8cff; --accent-texte: #0b0d10; --ok: #3ccf7f; --alerte: #f0ad4e; --mort: #ff6b73;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif;
         background: var(--fond); color: var(--texte); }
  header { padding: 14px 16px 6px; display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
  h1 { font-size: 18px; margin: 0; }
  #info { color: var(--doux); font-size: 13px; }
  main { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 16px; padding: 10px 16px 24px; }
  @media (max-width: 860px) { main { grid-template-columns: 1fr; } }
  .bloc { background: var(--carte); border: 1px solid var(--bord); border-radius: 10px; padding: 14px; }
  .bloc h2 { font-size: 13px; text-transform: uppercase; letter-spacing: .04em; color: var(--doux); margin: 0 0 10px; }
  #carte { position: relative; }
  #minimap { width: 100%; max-width: 720px; aspect-ratio: 1; display: block; margin: 0 auto;
             border-radius: 8px; background: #000; cursor: crosshair; object-fit: contain; }
  #aide { color: var(--doux); font-size: 13px; margin-top: 8px; text-align: center; }
  .modes { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .modes.deux { grid-template-columns: 1fr 1fr; margin-top: 8px; }
  .salon-etat { padding: 8px 10px; border-radius: 8px; font-size: 14px; margin-bottom: 8px; }
  .salon-etat.protege { background: color-mix(in srgb, var(--ok) 15%, transparent); }
  .salon-etat.ouvert { background: color-mix(in srgb, var(--alerte) 20%, transparent); }
  .lien-ligne { display: flex; gap: 6px; }
  .lien-ligne input { flex: 1; min-width: 0; font-size: 13px; }
  .lien-ligne button { margin-top: 0; }
  .lien-bouton { background: none; border: 0; color: var(--doux); text-decoration: underline; padding: 6px 0; }
  button { font: inherit; border: 1px solid var(--bord); background: var(--carte); color: var(--texte);
           border-radius: 8px; padding: 9px 8px; cursor: pointer; }
  button:hover { border-color: var(--accent); }
  button.actif { background: var(--accent); color: var(--accent-texte); border-color: var(--accent); }
  .joueur { display: grid; grid-template-columns: 1fr auto auto auto; align-items: center; gap: 6px;
            padding: 8px; border-radius: 8px; border: 1px solid transparent; cursor: pointer; }
  .joueur + .joueur { margin-top: 4px; }
  .joueur.choisi { border-color: var(--accent); }
  .nom { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .details { font-size: 12px; color: var(--doux); }
  .pastille { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px;
              background: var(--doux); vertical-align: middle; }
  .pastille.ok { background: var(--ok); } .pastille.alerte { background: var(--alerte); }
  .joueur.mort .nom { color: var(--mort); text-decoration: line-through; }
  .petit { padding: 5px 8px; font-size: 13px; }
  .supprimer:hover { border-color: var(--mort); color: var(--mort); }
  form { display: flex; gap: 6px; margin-top: 10px; }
  input { flex: 1; min-width: 0; font: inherit; padding: 8px; border-radius: 8px;
          border: 1px solid var(--bord); background: var(--fond); color: var(--texte); }
  #alertes { margin-top: 10px; font-size: 13px; color: var(--alerte); }
  #message { min-height: 1.4em; font-size: 13px; color: var(--doux); margin-top: 8px; }
  .role-ligne { display: flex; gap: 6px; align-items: center; margin-top: 6px; }
  .role-ligne input.role-nom { flex: 1; }
  .role-ligne .compteur { display: flex; align-items: center; gap: 4px; }
  .role-ligne .compteur button { width: 30px; height: 30px; padding: 0; font-size: 16px; font-weight: 700; }
  .role-ligne .compteur b { width: 22px; text-align: center; font-size: 15px; }
  .role-ligne .retirer-role { background: none; border: 0; color: var(--doux); padding: 4px 6px; }
  #roles-total { margin-top: 8px; font-size: 13px; }
  #roles-total.trop { color: var(--alerte); }
  .roles-ligne { display: flex; gap: 6px; align-items: center; margin-top: 8px; font-size: 13px; }
  #roles-go { width: 100%; margin-top: 10px; padding: 10px; font-weight: 700; }
  #roles-etat { margin-top: 8px; font-size: 13px; }
  #roles-erreur { color: var(--alerte); font-size: 13px; min-height: 1em; margin-top: 6px; }
  .colonne { display: flex; flex-direction: column; gap: 16px; }
  .mumble-absent { color: var(--alerte); font-weight: 600; }
  .reglage { margin-top: 10px; }
  .reglage label { display: flex; justify-content: space-between; font-size: 13px; color: var(--doux); }
  .reglage label b { color: var(--texte); }
  input[type=range] { width: 100%; padding: 0; accent-color: var(--accent); }
  .case { display: flex; gap: 8px; align-items: center; font-size: 14px; margin-top: 8px; cursor: pointer; }
  .case input { flex: none; width: 16px; height: 16px; accent-color: var(--accent); }
  #courbe-dessin { width: 100%; height: 80px; display: block; margin-top: 6px; }
  .agent-ligne { display: flex; align-items: center; gap: 8px; margin-top: 6px; }
  .agent-ligne .nom { flex: 1; }
  .agent-ligne select { font: inherit; padding: 5px; border-radius: 8px; border: 1px solid var(--bord);
                        background: var(--fond); color: var(--texte); max-width: 150px; }
  .icone-agent { width: 32px; height: 32px; border-radius: 50%; background: var(--fond); border: 1px solid var(--bord);
                 object-fit: cover; flex: none; }
  .icone-agent.vide { visibility: hidden; }
  .mini-agent { width: 20px; height: 20px; border-radius: 50%; vertical-align: -5px; margin-right: 5px; }
</style>
</head>
<body>
<header><h1>Proximity chat</h1><span id="info">connexion…</span></header>
<main>
  <section class="bloc" id="carte">
    <img id="minimap" alt="Minimap en direct">
    <div id="aide">Choisis un joueur à droite, puis clique sur son icône.</div>
  </section>
  <div class="colonne">
    <section class="bloc">
      <h2>Mode</h2>
      <div class="modes">
        <button data-mode="proximite">Proximité</button>
        <button data-mode="tous">Tout le monde</button>
        <button data-mode="silence">Silence</button>
      </div>
    </section>
    <section class="bloc" id="bloc-salon">
      <h2>Salon vocal</h2>
      <div id="salon-etat" class="salon-etat"></div>
      <div class="lien-ligne">
        <input id="salon-lien" readonly aria-label="Lien du salon pour les joueurs">
        <button id="copier" class="petit">Copier le lien</button>
      </div>
      <div class="details" id="salon-aide"></div>
      <div class="modes deux">
        <button id="code-nouveau" title="Tire un code au hasard. Les joueurs devront utiliser le nouveau lien.">Nouveau code</button>
        <button id="code-choisir" title="Choisir toi-même le code">Choisir…</button>
      </div>
      <button id="code-retirer" class="petit lien-bouton">Enlever le code (salon ouvert à tous)</button>
    </section>
    <section class="bloc" id="bloc-roles">
      <h2>🎭 Rôles secrets</h2>
      <div class="details">Combien de chaque rôle. Tirés au hasard entre les joueurs de la liste : chacun voit le
        sien sur sa page (une roue qui tourne), <b>toi tu ne vois rien</b>.</div>
      <div id="roles-lignes"></div>
      <button id="roles-ajouter" class="petit">+ Ajouter un rôle</button>
      <div class="roles-ligne"><span>S'il reste des joueurs, ils sont :</span><input id="roles-autres" maxlength="40"></div>
      <div id="roles-total" class="details"></div>
      <button id="roles-defaut" class="petit lien-bouton">Remettre les rôles du loup-garou</button>
      <button id="roles-go">🎲 Go : tirer les rôles</button>
      <div id="roles-erreur"></div>
      <div id="roles-etat" class="details"></div>
      <div class="modes deux" id="roles-boutons" hidden>
        <button id="roles-reveler" title="Montre le rôle de chacun sur toutes les pages (fin de partie)">Révéler à tous</button>
        <button id="roles-effacer">Effacer</button>
      </div>
    </section>
    <section class="bloc">
      <h2>Joueurs <span id="compte" class="details"></span></h2>
      <div id="joueurs"></div>
      <button id="tous-vivants" class="petit" hidden>Nouvelle manche : tout le monde vivant</button>
      <form id="ajout"><input id="nouveau" placeholder="Ajouter un joueur" maxlength="32"><button>Ajouter</button></form>
      <div id="alertes"></div>
      <div id="message"></div>
    </section>
    <section class="bloc" id="bloc-agents">
      <h2>🧑‍🚀 Agents</h2>
      <div class="details">Quel agent joue chaque personne. Le programme reconnaît alors l'icône de l'agent sur la
        carte : bien plus fiable quand les joueurs sont collés, après une mort ou une nouvelle manche, et un joueur
        pas encore placé est placé tout seul dès que son agent est bien reconnu.</div>
      <div id="agents-lignes"></div>
    </section>
    <section class="bloc">
      <h2>Son de proximité</h2>
      <div class="reglage">
        <label for="portee">Portée (plus rien au-delà) <b id="v-portee"></b></label>
        <input id="portee" type="range" min="1" max="60" step="0.5">
      </div>
      <div class="reglage">
        <label for="plein">Plein volume jusqu'à <b id="v-plein"></b></label>
        <input id="plein" type="range" min="0" max="59.5" step="0.5">
      </div>
      <div class="reglage">
        <label>Comment le son baisse</label>
        <div class="modes">
          <button data-courbe="douce" title="Reste fort longtemps, puis chute près de la limite">Doucement</button>
          <button data-courbe="lineaire" title="Baisse régulière">Régulier</button>
          <button data-courbe="forte" title="Baisse vite dès qu'on s'éloigne">Vite</button>
        </div>
        <canvas id="courbe-dessin" width="300" height="80"></canvas>
      </div>
      <label class="case"><input type="checkbox" id="morts_entre_eux">Les morts s'entendent entre eux</label>
      <label class="case"><input type="checkbox" id="morts_ecoutent">Les morts entendent les vivants (sans être entendus)</label>
      <div class="details" style="margin-top:8px">Pour le salon vocal (lien). La carte fait environ 120 m de large.</div>
    </section>
  </div>
</main>
<script>
let placeSuivant = null, choisi = null, dernier = null, dernierEvenement = Date.now() / 1000, effacement = null;
const $ = (id) => document.getElementById(id);

async function commande(donnees) {
  try {
    const r = await fetch("/commande", { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify(donnees) });
    const j = await r.json();
    $("message").textContent = j.erreur ? "Erreur : " + j.erreur : "";
    if (!j.erreur && donnees.action === "attribuer") placeSuivant = donnees.nom;
  } catch (e) { $("message").textContent = "Observateur injoignable."; }
  rafraichir();
}

function ligneJoueur(j, etat) {
  const div = document.createElement("div");
  const mort = etat.etats[j.nom] === "mort";
  div.className = "joueur" + (j.nom === choisi ? " choisi" : "") + (mort ? " mort" : "");
  const connecte = j.connecte ? '<span class="pastille ok"></span>connecté'
                              : '<span class="pastille alerte"></span>pas connecté';
  const vu = j.place ? (j.vu ? "vu sur la carte" : "placé, pas vu") : "à placer";
  const mumble = !j.connecte || j.mumble == null ? ""
    : j.mumble ? " · Mumble ✓" : ' · <span class="mumble-absent">Mumble pas lancé</span>';
  div.innerHTML = `<div><div class="nom"></div><div class="details">${connecte} · ${vu}${mumble}</div></div>`;
  div.querySelector(".nom").textContent = j.nom;
  const agent = (etat.agents || {})[j.nom];
  if (agent && agentsDispo[agent]) {
    const img = document.createElement("img"); img.className = "mini-agent"; img.src = `/agents/${agent}.png`;
    img.alt = agentsDispo[agent]; img.title = agentsDispo[agent]; div.querySelector(".nom").prepend(img);
  }
  const bascule = document.createElement("button");
  bascule.className = "petit"; bascule.textContent = mort ? "Ranimer" : "Mort";
  bascule.onclick = (e) => { e.stopPropagation(); commande({ action: "etat", nom: j.nom, valeur: mort ? "vivant" : "mort" }); };
  const retirer = document.createElement("button");
  retirer.className = "petit"; retirer.textContent = "Replacer"; retirer.title = "Oublier sa position pour le replacer";
  retirer.onclick = (e) => { e.stopPropagation(); commande({ action: "retirer", nom: j.nom }); };
  const supprimer = document.createElement("button");
  supprimer.className = "petit supprimer"; supprimer.textContent = "✕"; supprimer.title = "Supprimer ce joueur de la liste";
  supprimer.onclick = (e) => {
    e.stopPropagation();
    if (!confirm(`Supprimer ${j.nom} de la liste ?`)) return;
    if (choisi === j.nom) choisi = null;
    commande({ action: "supprimer", nom: j.nom });
  };
  div.append(bascule, retirer, supprimer);
  div.onclick = () => { choisi = j.nom; afficher(dernier); };
  return div;
}

// --- agents : « Luno joue Skye » (gardé dans ce navigateur, renvoyé si l'observateur redémarre) ---
let agentsDispo = {}, agentsSignature = "";
fetch("/agents.json").then((r) => r.json()).then((a) => { agentsDispo = a; agentsSignature = ""; if (dernier) afficherAgents(dernier); })
  .catch(() => {});
function agentsGardes() { try { return JSON.parse(localStorage.getItem("agents") || "{}"); } catch (e) { return {}; } }
function choisirAgent(nom, agent) {
  const gardes = agentsGardes();
  if (agent) gardes[nom] = agent; else delete gardes[nom];
  localStorage.setItem("agents", JSON.stringify(gardes));
  commande({ action: "agent", nom, agent: agent || null });
}
function afficherAgents(etat) {
  const zone = $("agents-lignes"), choix = etat.agents || {};
  $("bloc-agents").hidden = !Object.keys(agentsDispo).length;
  // Observateur redémarré : il a oublié les agents, on les lui redonne
  for (const [nom, agent] of Object.entries(agentsGardes())) {
    const renvoyes = (afficherAgents.renvoyes ||= {});   // au plus toutes les 5 s par joueur
    if (etat.joueurs.includes(nom) && !choix[nom] && agentsDispo[agent] && !(Date.now() - (renvoyes[nom] || 0) < 5000)) {
      renvoyes[nom] = Date.now();
      commande({ action: "agent", nom, agent });
    }
  }
  const signature = JSON.stringify([etat.joueurs, Object.keys(agentsDispo).length]);
  if (signature !== agentsSignature && !zone.contains(document.activeElement)) {   // pas pendant un choix
    agentsSignature = signature; zone.replaceChildren();
    for (const nom of etat.joueurs) {
      const ligne = document.createElement("div"); ligne.className = "agent-ligne"; ligne.dataset.nom = nom;
      const img = document.createElement("img"); img.className = "icone-agent vide"; img.alt = "";
      const n = document.createElement("span"); n.className = "nom"; n.textContent = nom;
      const liste = document.createElement("select"); liste.setAttribute("aria-label", `Agent de ${nom}`);
      liste.add(new Option("— agent ? —", ""));
      for (const [id, affiche] of Object.entries(agentsDispo)) liste.add(new Option(affiche, id));
      liste.onchange = () => choisirAgent(nom, liste.value);
      ligne.append(img, n, liste); zone.append(ligne);
    }
  }
  for (const ligne of zone.children) {
    const agent = choix[ligne.dataset.nom] || "", liste = ligne.querySelector("select"), img = ligne.querySelector("img");
    if (document.activeElement !== liste) liste.value = agent;
    img.classList.toggle("vide", !agent);
    if (agent && !img.src.endsWith(`/agents/${agent}.png`)) img.src = `/agents/${agent}.png`;
    // Le même agent deux fois : possible seulement dans deux équipes différentes
    const doublon = agent && Object.entries(choix).filter(([, a]) => a === agent).length > 2;
    liste.title = doublon ? "Plus de deux joueurs avec cet agent : impossible (un par équipe)" : "";
  }
}

$("tous-vivants").onclick = async () => {   // nouvelle manche : un clic au lieu d'un par joueur
  for (const [nom, e] of Object.entries((dernier || {}).etats || {})) {
    if (e === "mort") await commande({ action: "etat", nom, valeur: "vivant" });
  }
};

// --- Salon vocal : lien à copier et code ---
function lienJoueurs(etat) {
  if (!etat.lien_salon) return "";
  return etat.lien_salon + (etat.code ? "?code=" + encodeURIComponent(etat.code) : "");
}
function afficherSalon(etat) {
  const lien = lienJoueurs(etat);
  $("bloc-salon").hidden = !etat.lien_salon;
  if (document.activeElement !== $("salon-lien")) $("salon-lien").value = lien;
  $("salon-etat").className = "salon-etat " + (etat.code ? "protege" : "ouvert");
  $("salon-etat").textContent = etat.code
    ? `🔒 Protégé par un code (${etat.code}) : seuls ceux qui ont ce lien peuvent entrer.`
    : "⚠️ Ouvert à tous : n'importe qui avec le lien peut entrer et vous écouter.";
  $("salon-aide").textContent = etat.code
    ? "Envoie ce lien aux joueurs : le code est dedans, ils n'ont rien à taper."
    : "Conseillé : clique sur « Nouveau code », puis envoie le nouveau lien.";
  $("code-nouveau").textContent = etat.code ? "Nouveau code" : "Mettre un code";
  $("code-retirer").hidden = !etat.code;
}
$("copier").onclick = async () => {
  const lien = $("salon-lien").value;
  try { await navigator.clipboard.writeText(lien); }
  catch (e) { $("salon-lien").select(); document.execCommand("copy"); }
  $("copier").textContent = "Copié ✓";
  setTimeout(() => { $("copier").textContent = "Copier le lien"; }, 1500);
};
$("salon-lien").onfocus = () => $("salon-lien").select();
// --- rôles secrets : le panneau ne reçoit jamais qui a quoi (sauf après « Révéler ») ---
// Chaque rôle avec son nombre ; « s'il reste des joueurs » complète (0 villageois = tous ceux qui restent)
const ROLES_DEFAUT = [["Loup-Garou", 2], ["Infect Père des Loups", 1], ["Voyante", 1], ["Assassin", 1], ["Villageois", 0]];
let rolesChoisis;
try { rolesChoisis = JSON.parse(localStorage.getItem("roles-compteurs")) || ROLES_DEFAUT; } catch (e) { rolesChoisis = ROLES_DEFAUT; }
rolesChoisis = rolesChoisis.map(([n, k]) => [String(n), Math.max(0, Math.min(24, k | 0))]);
$("roles-autres").value = localStorage.getItem("roles-autres") ?? "Villageois";
$("roles-autres").oninput = () => { localStorage.setItem("roles-autres", $("roles-autres").value); totalRoles(); };
const garderRoles = () => { localStorage.setItem("roles-compteurs", JSON.stringify(rolesChoisis)); totalRoles(); };
function lignesRoles() {
  const zone = $("roles-lignes"); zone.replaceChildren();
  rolesChoisis.forEach((ligne, i) => {
    const div = document.createElement("div"); div.className = "role-ligne";
    const nom = document.createElement("input"); nom.className = "role-nom"; nom.maxLength = 40; nom.value = ligne[0];
    nom.placeholder = "Nom du rôle"; nom.oninput = () => { ligne[0] = nom.value; garderRoles(); };
    const compteur = document.createElement("div"); compteur.className = "compteur";
    const moins = document.createElement("button"), plus = document.createElement("button"), n = document.createElement("b");
    moins.textContent = "−"; plus.textContent = "+"; n.textContent = ligne[1];
    moins.title = "Un de moins"; plus.title = "Un de plus";
    moins.onclick = () => { ligne[1] = Math.max(0, ligne[1] - 1); n.textContent = ligne[1]; garderRoles(); };
    plus.onclick = () => { ligne[1] = Math.min(24, ligne[1] + 1); n.textContent = ligne[1]; garderRoles(); };
    compteur.append(moins, n, plus);
    const retirer = document.createElement("button"); retirer.className = "retirer-role"; retirer.textContent = "✕";
    retirer.title = "Enlever ce rôle"; retirer.onclick = () => { rolesChoisis.splice(i, 1); garderRoles(); lignesRoles(); };
    div.append(nom, compteur, retirer); zone.append(div);
  });
  totalRoles();
}
const nombreJoueurs = () => (dernier && (dernier.joueurs || dernier.liste) || []).length;   // liste du panneau
function listeRoles() {   // texte envoyé à l'observateur : « Loup-Garou x2 », une ligne par rôle
  return rolesChoisis.filter(([n, k]) => n.trim() && k > 0).map(([n, k]) => `${n.trim()} x${k}`).join("\n");
}
function totalRoles() {
  const total = rolesChoisis.reduce((s, [n, k]) => s + (n.trim() ? k : 0), 0);
  const joueurs = nombreJoueurs(), autres = $("roles-autres").value.trim();
  let texte = `${total} rôle(s) choisi(s) pour ${joueurs} joueur(s)`, trop = false;
  if (total > joueurs) { texte += ` : ${total - joueurs} de trop`; trop = true; }
  else if (total < joueurs) {
    texte += autres ? ` : les ${joueurs - total} autres seront ${autres}` : ` : il en manque ${joueurs - total}`;
    trop = !autres;
  } else texte += " ✓";
  $("roles-total").textContent = texte; $("roles-total").classList.toggle("trop", trop);
}
$("roles-ajouter").onclick = () => { rolesChoisis.push(["", 1]); garderRoles(); lignesRoles();
  $("roles-lignes").lastChild.querySelector("input").focus(); };
$("roles-defaut").onclick = () => { rolesChoisis = ROLES_DEFAUT.map((l) => [...l]); $("roles-autres").value = "Villageois";
  localStorage.setItem("roles-autres", "Villageois"); garderRoles(); lignesRoles(); };
lignesRoles();
async function commandeRoles(donnees) {
  try {
    const r = await fetch("/commande", { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify(Object.assign({ action: "roles" }, donnees)) });
    const j = await r.json();
    $("roles-erreur").textContent = j.erreur ? "Erreur : " + j.erreur : "";
  } catch (e) { $("roles-erreur").textContent = "Observateur injoignable."; }
  rafraichir();
}
function afficherRoles(r) {
  if (!r) return;
  totalRoles();
  $("roles-boutons").hidden = !r.tirage;
  $("roles-go").textContent = r.tirage ? "🎲 Nouveau tirage" : "🎲 Go : tirer les rôles";
  const compo = Object.entries(r.composition || {}).map(([role, n]) => `${n} ${role}`).join(", ");
  if (!r.tirage) { $("roles-etat").textContent = "Pas de rôles en cours."; return; }
  if (r.reveles) {
    $("roles-etat").innerHTML = "<b>Rôles révélés :</b><br>";
    for (const [nom, role] of Object.entries(r.reveles)) {
      const ligne = document.createElement("div"); ligne.textContent = `${nom} : ${role}`; $("roles-etat").append(ligne);
    }
  } else {
    $("roles-etat").textContent = `✅ Tirés pour ${r.nombre} joueur(s) : ${compo}. Chacun a reçu le sien ; tu ne sais pas qui a quoi.`;
  }
}
$("roles-go").onclick = () => {
  const n = nombreJoueurs();
  if (dernier && dernier.roles && dernier.roles.tirage && !confirm("Refaire un tirage ? Chacun recevra un nouveau rôle.")) return;
  if (n && !confirm(`Tirer les rôles entre les ${n} joueurs de la liste ?`)) return;
  commandeRoles({ valeur: "tirer", liste: listeRoles(), autres: $("roles-autres").value });
};
$("roles-reveler").onclick = () => {
  if (confirm("Révéler le rôle de chacun à tout le monde (fin de partie) ?")) commandeRoles({ valeur: "reveler" });
};
$("roles-effacer").onclick = () => {
  if (confirm("Effacer les rôles ?")) commandeRoles({ valeur: "effacer" });
};

$("code-nouveau").onclick = () => {
  if (dernier && dernier.code && !confirm("Nouveau code : l'ancien lien ne marchera plus pour ceux qui reviennent. "
                                          + "Tu devras envoyer le nouveau lien. Continuer ?")) return;
  commande({ action: "code", valeur: "nouveau" });
};
$("code-choisir").onclick = () => {
  const code = prompt("Code du salon (4 à 32 lettres ou chiffres, sans espace ni accent) :", (dernier && dernier.code) || "");
  if (code !== null && code.trim()) commande({ action: "code", valeur: "choisir", code: code.trim() });
};
$("code-retirer").onclick = () => {
  if (confirm("Enlever le code ? N'importe qui avec le lien pourra entrer dans le salon.")) commande({ action: "code", valeur: "aucun" });
};

function afficher(etat) {
  if (!etat) return;
  afficherSalon(etat);
  afficherRoles(etat.roles);
  afficherAgents(etat);
  $("info").textContent = etat.info || "";
  document.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("actif", b.dataset.mode === etat.mode));
  const liste = $("joueurs"); liste.replaceChildren();
  (etat.liste || []).forEach((j) => liste.append(ligneJoueur(j, etat)));
  const tous = etat.liste || [], morts = tous.filter((j) => etat.etats[j.nom] === "mort");
  $("compte").textContent = tous.length ? `(${tous.length} · ${tous.filter((j) => j.connecte).length} connectés · `
    + `${tous.filter((j) => j.vu).length} vus${morts.length ? ` · ${morts.length} morts` : ""})` : "";
  $("tous-vivants").hidden = !morts.length;
  // Après un placement réussi : on passe au prochain joueur pas encore placé
  if (placeSuivant && etat.liste) {
    const place = etat.liste.find((j) => j.nom === placeSuivant);
    if (place && place.place) {
      const suivant = etat.liste.find((j) => !j.place);
      if (suivant) choisi = suivant.nom;
      placeSuivant = null;
    }
  }
  // Messages de l'observateur (placement raté, mode changé...)
  (etat.evenements || []).forEach((ev) => {
    if (ev.t > dernierEvenement) {
      dernierEvenement = ev.t; $("message").textContent = ev.texte;
      clearTimeout(effacement); effacement = setTimeout(() => $("message").textContent = "", 6000);
    }
  });
  if (choisi !== null && !(etat.liste || []).some((j) => j.nom === choisi)) choisi = null;   // supprimé
  if (choisi === null && etat.liste && etat.liste.length) {
    const aPlacer = etat.liste.find((j) => !j.place); choisi = (aPlacer || etat.liste[0]).nom;
  }
  $("aide").textContent = choisi ? `Clique sur l'icône de ${choisi} pour le placer.` : "Ajoute des joueurs à droite.";
  const alertes = [];
  (etat.inconnus || []).forEach((n) => alertes.push(`« ${n} » est connecté mais n'est pas dans la liste (faute de frappe ?).`));
  (etat.doublons || []).forEach((n) => alertes.push(`Deux joueurs connectés avec le nom « ${n} ».`));
  if (etat.anonymes) alertes.push(`${etat.anonymes} joueur(s) connecté(s) sans nom (ancienne version de joueur.py).`);
  $("alertes").textContent = alertes.join(" ");
  if (etat.son) afficherSon(etat.son);
}

// --- son de proximité ---
let son = null;
function afficherSon(s) {
  son = s;
  for (const cle of ["portee", "plein"]) {
    if (document.activeElement !== $(cle)) $(cle).value = s[cle];   // pas pendant qu'on le bouge
    $("v-" + cle).textContent = s[cle] + " m";
  }
  for (const cle of ["morts_entre_eux", "morts_ecoutent"]) $(cle).checked = s[cle];
  document.querySelectorAll("[data-courbe]").forEach((b) => b.classList.toggle("actif", b.dataset.courbe === s.courbe));
  dessinerCourbe(s);
}
function volume(d, s) {     // même calcul que la page des joueurs
  if (d <= s.plein) return 1;
  if (d >= s.portee) return 0;
  const t = (d - s.plein) / (s.portee - s.plein);
  return s.courbe === "douce" ? 1 - t * t : s.courbe === "forte" ? (1 - t) * (1 - t) : 1 - t;
}
function dessinerCourbe(s) {
  const c = $("courbe-dessin"), g = c.getContext("2d"), w = c.width, h = c.height, fin = s.portee * 1.15;
  const style = getComputedStyle(document.body);
  g.clearRect(0, 0, w, h);
  g.strokeStyle = style.getPropertyValue("--accent"); g.lineWidth = 2; g.beginPath();
  for (let x = 0; x <= w; x++) {
    const y = h - 16 - volume(x / w * fin, s) * (h - 22);
    x ? g.lineTo(x, y) : g.moveTo(x, y);
  }
  g.stroke();
  g.fillStyle = style.getPropertyValue("--doux"); g.font = "11px system-ui";
  g.fillText("fort", 2, 11); g.fillText(`${s.portee} m`, Math.min(w - 34, s.portee / fin * w - 12), h - 6);
}
function apercu() {          // pendant qu'on bouge un curseur : chiffres et courbe tout de suite
  if (!son) return;
  const s = {...son, portee: +$("portee").value, plein: +$("plein").value};
  $("v-portee").textContent = s.portee + " m"; $("v-plein").textContent = s.plein + " m";
  dessinerCourbe(s);
}
for (const cle of ["portee", "plein"]) {
  $(cle).oninput = apercu;
  $(cle).onchange = () => { commande({ action: "son", [cle]: +$(cle).value }); $(cle).blur(); };
}
for (const cle of ["morts_entre_eux", "morts_ecoutent"]) $(cle).onchange = () => commande({ action: "son", [cle]: $(cle).checked });
document.querySelectorAll("[data-courbe]").forEach((b) => b.onclick = () => commande({ action: "son", courbe: b.dataset.courbe }));

async function rafraichir() {
  try {
    dernier = await (await fetch("/etat")).json();
    afficher(dernier);
  } catch (e) { $("info").textContent = "Observateur injoignable."; }
}

// Image : on ne remplace qu'une fois la nouvelle chargée (pas de clignotement)
function image() {
  const img = new Image();
  img.onload = () => { $("minimap").src = img.src; setTimeout(image, 250); };
  img.onerror = () => setTimeout(image, 1000);
  img.src = "/minimap.jpg?" + Date.now();
}

$("minimap").addEventListener("click", (e) => {
  if (!choisi) return;
  // L'image est affichée "contain" : on retire les éventuelles bandes autour
  const img = e.target, r = img.getBoundingClientRect();
  const iw = img.naturalWidth || 1, ih = img.naturalHeight || 1;
  const s = Math.min(r.width / iw, r.height / ih), w = iw * s, h = ih * s;
  const nx = (e.clientX - r.left - (r.width - w) / 2) / w, ny = (e.clientY - r.top - (r.height - h) / 2) / h;
  if (nx < 0 || nx > 1 || ny < 0 || ny > 1) return;
  commande({ action: "attribuer", nom: choisi, nx, ny });
});
document.querySelectorAll("[data-mode]").forEach((b) => b.onclick = () => commande({ action: "mode", valeur: b.dataset.mode }));
$("ajout").onsubmit = (e) => { e.preventDefault(); const n = $("nouveau").value.trim();
  if (n) { commande({ action: "ajouter", nom: n }); choisi = n; $("nouveau").value = ""; } };

rafraichir(); setInterval(rafraichir, 500); image();
</script>
</body>
</html>
"""
