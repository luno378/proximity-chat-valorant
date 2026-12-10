// Serveur du Proximity Chat (Cloudflare Workers + Durable Objects).
//
// - Le site (fichiers de site/public) est servi directement par Cloudflare.
// - POST /api/salons                 crée un salon, rend {code, jetonCreateur}
// - GET  /api/salons/CODE            {existe, joueurs}
// - GET  /api/salons/CODE/ws         WebSocket d'un NAVIGATEUR (voix : mise en relation, volumes)
// - GET  /api/salons/CODE/app        WebSocket du LOGICIEL d'un joueur (envoie sa position)
// - GET  /telecharger                renvoie vers l'installateur de la dernière version
//
// Un salon = un Durable Object (une petite mémoire à part, nommée par le code du salon).
// Les positions restent dans le salon : chaque navigateur reçoit seulement les volumes.

import {DurableObject} from "cloudflare:workers";
import {calculerVolumes, etatCarte, REGLAGES_DEFAUT, reglagesValides} from "./volumes.js";

const ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";   // sans 0/O, 1/I/L : faciles à recopier
const JOUEURS_MAX = 16;
const EXPIRATION_MS = 6 * 3600 * 1000;               // salon vide depuis 6 h : effacé
const DIFFUSION_MS = 250;                            // volumes envoyés au plus 4 fois par seconde
const MESSAGE_MAX = 64 * 1024;
const LIEN_INSTALLATEUR =
  "https://github.com/rooky378/proximity-chat-valorant/releases/latest/download/ProximityChat-Setup.exe";
const STUN = [{urls: ["stun:stun.cloudflare.com:3478", "stun:stun.l.google.com:19302"]}];

export function aleatoire(n) {
  const octets = crypto.getRandomValues(new Uint8Array(n));
  return [...octets].map((b) => ALPHABET[b % ALPHABET.length]).join("");
}

const json = (donnees, statut = 200) => new Response(JSON.stringify(donnees), {
  status: statut, headers: {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
});

export function nettoyerPseudo(brut) {
  return String(brut || "").replace(/[\u0000-\u001f\u007f<>]/g, "").replace(/\s+/g, " ").trim().slice(0, 20);
}

let cacheIce = {jusqua: 0, serveurs: STUN};
async function serveursIce(env) {
  // Relais TURN de Cloudflare si la clé est configurée (secrets TURN_KEY_ID et TURN_KEY_API_TOKEN),
  // pour les joueurs dont le réseau bloque les connexions directes. Sinon : STUN seulement.
  if (!env.TURN_KEY_ID || !env.TURN_KEY_API_TOKEN) return STUN;
  if (Date.now() < cacheIce.jusqua) return cacheIce.serveurs;
  try {
    const r = await fetch(`https://rtc.live.cloudflare.com/v1/turn/keys/${env.TURN_KEY_ID}/credentials/generate-ice-servers`, {
      method: "POST",
      headers: {Authorization: `Bearer ${env.TURN_KEY_API_TOKEN}`, "Content-Type": "application/json"},
      body: JSON.stringify({ttl: 86400}),
    });
    if (!r.ok) return STUN;
    const {iceServers} = await r.json();
    cacheIce = {jusqua: Date.now() + 3600 * 1000, serveurs: STUN.concat(iceServers || [])};
    return cacheIce.serveurs;
  } catch (e) {
    return STUN;
  }
}

export default {
  async fetch(requete, env) {
    const url = new URL(requete.url);
    if (url.pathname === "/telecharger" || url.pathname === "/telecharger/") return Response.redirect(LIEN_INSTALLATEUR, 302);

    if (url.pathname === "/api/salons" && requete.method === "POST") {
      for (let essai = 0; essai < 5; essai++) {
        const code = aleatoire(6);
        const salon = env.SALONS.get(env.SALONS.idFromName(code));
        const cree = await salon.creer(code);
        if (cree) return json({code, jetonCreateur: cree.jetonCreateur});
      }
      return json({erreur: "Impossible de créer un salon, réessaie."}, 503);
    }

    const m = url.pathname.match(/^\/api\/salons\/([A-Za-z0-9]{6})(?:\/(ws|app))?\/?$/);
    if (m) {
      const code = m[1].toUpperCase();
      const salon = env.SALONS.get(env.SALONS.idFromName(code));
      if (!m[2]) return json(await salon.infos());
      if (requete.headers.get("Upgrade") !== "websocket") return json({erreur: "WebSocket attendu"}, 426);
      return salon.fetch(requete);
    }
    if (url.pathname.startsWith("/api/")) return json({erreur: "Adresse inconnue"}, 404);
    return env.ASSETS.fetch(requete);
  },
};

export class Salon extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.positions = new Map();   // id -> {x, y, map, etat, t} (en mémoire seulement)
    this.minuterie = null;
    this.diffuseA = 0;
    this.memoire = undefined;
    // Les « ping » des clients reçoivent « pong » sans réveiller le salon
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  // --- état gardé (survit à la mise en veille du salon) ------------------------------------
  async etat() {
    if (this.memoire === undefined) this.memoire = (await this.ctx.storage.get("etat")) || null;
    return this.memoire;
  }
  async garder() { await this.ctx.storage.put("etat", this.memoire); }

  async creer(code) {
    if (await this.etat()) return null;   // code déjà pris
    this.memoire = {code, cree: Date.now(), jetonCreateur: aleatoire(20), reglages: {...REGLAGES_DEFAUT}, joueurs: {}};
    await this.garder();
    await this.ctx.storage.setAlarm(Date.now() + EXPIRATION_MS);
    return {jetonCreateur: this.memoire.jetonCreateur};
  }

  async infos() {
    const e = await this.etat();
    return e ? {existe: true, joueurs: this.connectes().length, plein: this.connectes().length >= JOUEURS_MAX}
             : {existe: false};
  }

  async alarm() {
    if (this.ctx.getWebSockets().length) await this.ctx.storage.setAlarm(Date.now() + EXPIRATION_MS);
    else { await this.ctx.storage.deleteAll(); this.memoire = null; }
  }

  // --- sockets ----------------------------------------------------------------------------
  socketsDe(role) {
    return this.ctx.getWebSockets(role).filter((ws) => ws.readyState === 1 || ws.readyState === 0);
  }
  connectes() {   // ids des joueurs dont le navigateur est connecté
    return [...new Set(this.socketsDe("nav").map((ws) => ws.deserializeAttachment().id))];
  }
  socketNav(id) { return this.socketsDe("j:" + id)[0]; }
  appRelie(id) { return this.socketsDe("a:" + id).length > 0; }
  envoyer(ws, message) { try { ws.send(JSON.stringify(message)); } catch (e) { /* socket fermé */ } }
  aTous(message, sauf = null) {
    for (const ws of this.socketsDe("nav")) if (ws.deserializeAttachment().id !== sauf) this.envoyer(ws, message);
  }

  async fetch(requete) {
    const url = new URL(requete.url);
    const [client, serveur] = Object.values(new WebSocketPair());
    const e = await this.etat();
    const refuser = (message) => {
      serveur.accept();
      serveur.send(JSON.stringify({type: "erreur", message}));
      serveur.close(4000, "refuse");
      return new Response(null, {status: 101, webSocket: client});
    };
    if (!e) return refuser("Ce salon n'existe pas (ou plus). Vérifie le code.");
    return url.pathname.endsWith("/app") ? this.accueillirLogiciel(url, client, serveur, refuser)
                                         : this.accueillirNavigateur(url, client, serveur, refuser);
  }

  async accueillirNavigateur(url, client, serveur, refuser) {
    const e = this.memoire;
    const jeton = url.searchParams.get("jeton") || "";
    let joueur = jeton ? Object.values(e.joueurs).find((j) => j.jeton === jeton) : null;
    if (joueur) {
      const ancien = this.socketNav(joueur.id);   // même joueur rouvert ailleurs : l'ancien onglet s'arrête
      if (ancien) { this.envoyer(ancien, {type: "remplace"}); ancien.close(4001, "remplace"); }
    } else {
      if (this.connectes().length >= JOUEURS_MAX) return refuser(`Salon plein (${JOUEURS_MAX} joueurs au maximum).`);
      let pseudo = nettoyerPseudo(url.searchParams.get("pseudo"));
      if (!pseudo) return refuser("Choisis un pseudo.");
      const pris = new Set(this.connectes().map((id) => this.joueurParId(id)?.pseudo.toLowerCase()));
      for (let n = 2; pris.has(pseudo.toLowerCase()); n++) pseudo = `${nettoyerPseudo(url.searchParams.get("pseudo")).slice(0, 17)} ${n}`;
      let cle;
      do { cle = aleatoire(4); } while (e.joueurs[cle]);
      joueur = {id: aleatoire(8), cle, pseudo, jeton: aleatoire(20), createur: false};
      e.joueurs[cle] = joueur;
    }
    if (url.searchParams.get("createur") && url.searchParams.get("createur") === e.jetonCreateur) joueur.createur = true;
    this.oublierAnciens();
    await this.garder();
    await this.ctx.storage.setAlarm(Date.now() + EXPIRATION_MS);

    this.ctx.acceptWebSocket(serveur, ["nav", "j:" + joueur.id]);
    serveur.serializeAttachment({role: "nav", id: joueur.id});
    const autres = this.connectes().filter((id) => id !== joueur.id).map((id) => this.public(this.joueurParId(id)));
    this.envoyer(serveur, {
      type: "bienvenue", id: joueur.id, jeton: joueur.jeton, pseudo: joueur.pseudo, code: e.code,
      createur: joueur.createur, reglages: {...REGLAGES_DEFAUT, ...e.reglages}, joueurs: autres, elimines: e.elimines || [],
      liaison: e.code + joueur.cle, ice: await serveursIce(this.env),
    });
    this.aTous({type: "arrivee", ...this.public(joueur)}, joueur.id);
    this.planifier(true);
    return new Response(null, {status: 101, webSocket: client});
  }

  async accueillirLogiciel(url, client, serveur, refuser) {
    const e = this.memoire;
    const liaison = (url.searchParams.get("liaison") || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
    const joueur = e.joueurs[liaison.slice(6)];
    if (liaison.slice(0, 6) !== e.code || !joueur) return refuser("Code de liaison inconnu : recopie celui affiché sur le site.");
    for (const ancien of this.socketsDe("a:" + joueur.id)) { this.envoyer(ancien, {type: "remplace"}); ancien.close(4001, "remplace"); }
    this.ctx.acceptWebSocket(serveur, ["app", "a:" + joueur.id]);
    serveur.serializeAttachment({role: "app", id: joueur.id});
    this.envoyer(serveur, {type: "lie", pseudo: joueur.pseudo, code: e.code});
    this.planifier(true);
    return new Response(null, {status: 101, webSocket: client});
  }

  joueurParId(id) { return Object.values(this.memoire.joueurs).find((j) => j.id === id); }
  public(j) { return {id: j.id, pseudo: j.pseudo, createur: j.createur}; }
  oublierAnciens() {   // garde la mémoire petite : on oublie les joueurs partis (au-delà de 40)
    const e = this.memoire, cles = Object.keys(e.joueurs);
    if (cles.length <= 40) return;
    const presents = new Set(this.connectes());
    for (const cle of cles) if (!presents.has(e.joueurs[cle].id)) delete e.joueurs[cle];
  }

  async webSocketMessage(ws, brut) {
    if (typeof brut !== "string" || brut.length > MESSAGE_MAX) return;
    let m;
    try { m = JSON.parse(brut); } catch (e) { return; }
    const {role, id} = ws.deserializeAttachment();
    await this.etat();
    if (!this.memoire) return;
    if (role === "app") {
      if (m.type === "position") {
        const nombre = (v) => (typeof v === "number" && Number.isFinite(v) ? v : NaN);
        this.positions.set(id, {
          x: nombre(m.x), y: nombre(m.y), etat: String(m.etat || "cherche").slice(0, 12),
          map: String(m.map || "").slice(0, 24), t: Date.now(),
        });
        this.planifier();
      }
      return;
    }
    if (m.type === "signal") {
      const cible = this.socketNav(String(m.a));
      if (cible) this.envoyer(cible, {type: "signal", de: id, donnees: m.donnees});
    } else if (m.type === "reglages") {
      if (!this.joueurParId(id)?.createur) return;
      this.memoire.reglages = reglagesValides(m.reglages, {...REGLAGES_DEFAUT, ...this.memoire.reglages});
      await this.garder();
      this.aTous({type: "reglages", reglages: this.memoire.reglages, elimines: this.memoire.elimines || []});
      this.planifier(true);
    } else if (m.type === "eliminer") {
      // L'hôte élimine un joueur (Loup-Garou…) : les vivants ne l'entendent plus, ou le ramène
      if (!this.joueurParId(id)?.createur) return;
      const elimines = new Set(this.memoire.elimines || []);
      if (m.ramenerTous === true) elimines.clear();   // « Ramener tout le monde »
      else {
        const cible = String(m.id || "");
        if (!this.joueurParId(cible)) return;
        if (m.elimine === true) elimines.add(cible); else elimines.delete(cible);
      }
      this.memoire.elimines = [...elimines];
      await this.garder();
      this.aTous({type: "reglages", reglages: this.memoire.reglages, elimines: this.memoire.elimines});
      this.planifier(true);
    }
  }

  async webSocketClose(ws) { await this.depart(ws); }
  async webSocketError(ws) { await this.depart(ws); }
  async depart(ws) {
    const {role, id} = ws.deserializeAttachment() || {};
    await this.etat();
    if (!this.memoire) return;
    if (role === "app") {
      if (!this.appRelie(id)) this.positions.delete(id);
    } else if (role === "nav" && !this.socketNav(id)) {
      this.aTous({type: "depart", id});
    }
    this.planifier(true);
  }

  // --- volumes : calculés ici, envoyés à chacun -------------------------------------------
  planifier(tout_de_suite = false) {
    if (this.minuterie && !this.lente) return;          // une diffusion rapide est déjà prévue
    if (this.minuterie) clearTimeout(this.minuterie);   // remplace la mise à jour lente (2 s)
    this.lente = false;
    const attente = tout_de_suite ? 0 : Math.max(0, DIFFUSION_MS - (Date.now() - this.diffuseA));
    this.minuterie = setTimeout(() => { this.minuterie = null; this.diffuser(); }, attente);
  }

  diffuser() {
    if (!this.memoire) return;
    this.diffuseA = Date.now();
    const ids = this.connectes(), maintenant = Date.now();
    const hote = ids.find((i) => this.joueurParId(i)?.createur) || null;
    const volumes = calculerVolumes(ids, this.positions, this.memoire.reglages, maintenant,
                                    {hote, elimines: new Set(this.memoire.elimines || [])});
    const etats = {};
    for (const id of ids) etats[id] = {logiciel: this.appRelie(id), carte: etatCarte(this.positions.get(id), this.appRelie(id), maintenant)};
    for (const ws of this.socketsDe("nav")) {
      const {id} = ws.deserializeAttachment();
      this.envoyer(ws, {type: "volumes", volumes: volumes.get(id) || {}, etats, mode: this.memoire.reglages.mode,
                        hote, elimines: this.memoire.elimines || []});
    }
    for (const ws of this.socketsDe("app")) {
      const {id} = ws.deserializeAttachment();
      this.envoyer(ws, {type: "etat", joueurs: ids.length, navigateur: ids.includes(id), mode: this.memoire.reglages.mode});
    }
    // Tant que des positions arrivent, on continue ; sinon une mise à jour toutes les 2 s suffit
    if (this.socketsDe("app").length) {
      this.lente = true;
      this.minuterie = setTimeout(() => { this.minuterie = null; this.diffuser(); }, 2000);
    }
  }
}
