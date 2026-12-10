// Page « salon » : créer / rejoindre un salon, voix entre navigateurs (WebRTC), volumes reçus
// du serveur (calculés d'après les positions que les logiciels envoient), lien avec le logiciel.
"use strict";

const $ = (id) => document.getElementById(id);
const PORT_LOGICIEL = 47811;                 // le logiciel écoute ici, sur ce PC seulement
const MAINTIEN_VOIX = 600;                   // ms : le micro reste ouvert un peu après un mot
const SEUIL_VOIX = 20;                       // 0-100 : niveau à partir duquel on parle
const SEUIL_PAROLE_AUTRES = 18;              // idem pour l'indicateur « parle » des autres
const DEBIT_VOIX = 96000;

// --- réglages gardés dans ce navigateur -------------------------------------------------------
const DEFAUT = {micro: "", parole: "voix", volume: 100, volumes: {}, ptt: {code: "KeyV", nom: "V"}, muet: {code: "KeyM", nom: "M"}};
let cfg = {...DEFAUT};
try { cfg = {...DEFAUT, ...JSON.parse(localStorage.getItem("pc-reglages") || "{}")}; } catch (e) { /* réglages abîmés */ }
const garder = () => localStorage.setItem("pc-reglages", JSON.stringify(cfg));
const cleVolume = (pseudo) => String(pseudo).trim().toLowerCase();

// --- état ---------------------------------------------------------------------------------------
let moi = null;                  // {id, pseudo, jeton, code, createur, liaison}
let ws = null, fermetureVoulue = false, reconnexion = null, ice = [];
let ctx = null, micro = null, sourceMicro = null, gainMicro = null, porte = null, envoi = null, analyse = null, sortie = null;
let muet = false, toucheEnfoncee = false, attenteTouche = false, derniereVoix = 0, ouvert = false;
let reglages = {mode: "tous", pleine: 6, silence: 24};
let etats = {}, volumes = {};
const pairs = new Map();         // id -> pair
let carteMoi = null;

// --- petites aides d'affichage ---------------------------------------------------------------------
function toast(texte, type = "info") {
  const zone = $("notifications");
  if (!zone) return;
  const t = document.createElement("div");
  t.className = "toast toast--" + type;
  t.setAttribute("role", "status");
  t.textContent = texte;
  zone.append(t);
  setTimeout(() => t.classList.add("toast--sortie"), 3800);
  setTimeout(() => t.remove(), 4300);
}
function erreurAccueil(texte) {
  const el = $("erreur-accueil");
  el.textContent = texte;
  el.classList.toggle("cache", !texte);
  // le message est sous les deux cartes : sur un écran pas très haut, on l'amène sous les yeux
  // (saut direct : le défilement doux de la page ne se lançait pas toujours)
  if (texte) el.scrollIntoView({block: "center", behavior: "instant"});
}
function montrer(ecran) {
  $("ecran-accueil").classList.toggle("cache", ecran !== "accueil");
  $("ecran-salon").classList.toggle("cache", ecran !== "salon");
}
function badge(el, classe, texte) {
  if (!el) return;
  // garde les autres classes (etat-carte, badge--grand…), ne change que la couleur
  for (const c of [...el.classList]) if (/^badge--(ok|attention|erreur|neutre)$/.test(c)) el.classList.remove(c);
  el.classList.add("badge", "badge--" + classe);
  el.textContent = texte;
}
const ETATS_CARTE = {
  absent: ["neutre", "Logiciel non lancé"],
  cherche: ["attention", "Minimap cherchée…"],
  ok: ["ok", "Position OK"],
  douteux: ["attention", "Position incertaine"],
  fige: ["attention", "Minimap perdue"],
  perdu: ["erreur", "Logiciel muet"],
  loin: ["neutre", "Hors de la partie"],
};

// --- accueil ----------------------------------------------------------------------------------------
const parametres = new URLSearchParams(location.search);
const codeLien = (parametres.get("code") || location.hash.replace(/^#/, "")).toUpperCase().replace(/[^A-Z0-9]/g, "");
if (codeLien.length === 6) {   // arrivé par un lien d'invitation : la carte « Rejoindre » passe devant
  $("code-rejoindre").value = codeLien;
  const carte = $("code-rejoindre").closest(".carte");
  carte.classList.add("carte--brillante", "carte--invitation");
  $("btn-creer").closest(".carte").classList.remove("carte--brillante");
  $("btn-rejoindre").classList.replace("btn--secondaire", "btn--primaire");
  $("btn-creer").classList.replace("btn--primaire", "btn--secondaire");
  carte.querySelector("p").textContent = "Un ami t'a invité : le code est déjà rempli, choisis ton pseudo et rejoins-le.";
  requestAnimationFrame(() => carte.scrollIntoView({block: "center", behavior: "instant"}));
}
for (const id of ["pseudo-creer", "pseudo-rejoindre"]) $(id).value = localStorage.getItem("pc-pseudo") || "";
$("code-rejoindre").addEventListener("input", (e) => {
  e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 6);
});

$("btn-creer").onclick = async () => {
  const pseudo = $("pseudo-creer").value.trim();
  if (!pseudo) { erreurAccueil("Choisis un pseudo."); $("pseudo-creer").focus(); return; }
  occupe(true);
  try {
    const r = await fetch("/api/salons", {method: "POST"});
    const j = await r.json();
    if (!r.ok) throw new Error(j.erreur || "Création impossible.");
    await rejoindre(j.code, pseudo, j.jetonCreateur);
  } catch (e) { erreurAccueil(e.message); occupe(false); }
};
$("btn-rejoindre").onclick = async () => {
  const code = $("code-rejoindre").value.trim(), pseudo = $("pseudo-rejoindre").value.trim();
  if (code.length !== 6) { erreurAccueil("Le code du salon fait 6 caractères."); $("code-rejoindre").focus(); return; }
  if (!pseudo) { erreurAccueil("Choisis un pseudo."); $("pseudo-rejoindre").focus(); return; }
  occupe(true);
  try {
    const r = await (await fetch("/api/salons/" + code)).json();
    if (!r.existe) throw new Error("Aucun salon avec ce code. Vérifie-le auprès de celui qui l'a créé.");
    const memo = memoSalon(code);   // page rechargée : on revient comme le même joueur (et hôte s'il l'était)
    if (r.plein && !memo.jeton) throw new Error("Ce salon est plein.");
    await rejoindre(code, pseudo, memo.createur || null, memo.jeton || null);
  } catch (e) { erreurAccueil(e.message); occupe(false); }
};
for (const id of ["pseudo-creer"]) $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") $("btn-creer").click(); });
for (const id of ["code-rejoindre", "pseudo-rejoindre"]) $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") $("btn-rejoindre").click(); });
function occupe(oui) { $("btn-creer").disabled = oui; $("btn-rejoindre").disabled = oui; if (oui) erreurAccueil(""); }

async function rejoindre(code, pseudo, jetonCreateur, jeton = null) {
  localStorage.setItem("pc-pseudo", pseudo);
  await preparerMicro();          // le micro d'abord : sans lui, inutile d'entrer
  connecter({code, pseudo, jetonCreateur, jeton});
}

// Mémoire de cet onglet (effacée à sa fermeture) : après un rechargement (F5), on revient comme le
// même joueur : l'hôte garde ses réglages, et le logiciel reste relié (même code de liaison).
function memoSalon(code) {
  try { return JSON.parse(sessionStorage.getItem("pc-salon-" + code)) || {}; } catch (e) { return {}; }
}
function retenirSalon(code, infos) {
  try { sessionStorage.setItem("pc-salon-" + code, JSON.stringify(infos)); } catch (e) { /* stockage bloqué */ }
}

// --- micro et sons ----------------------------------------------------------------------------
function contraintes(id) {
  const c = {echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1, sampleRate: 48000};
  if (id) c.deviceId = {ideal: id};
  return {audio: c};
}

async function preparerMicro() {
  if (micro) return;
  ctx = new AudioContext();
  try {
    if (location.hash === "#bip") {          // test sans micro : un petit son continu
      const o = ctx.createOscillator(), d = ctx.createMediaStreamDestination(), g = ctx.createGain();
      o.frequency.value = 440 + Math.random() * 300; g.gain.value = 0.2;
      o.connect(g).connect(d); o.start(); micro = d.stream;
    } else {
      micro = await navigator.mediaDevices.getUserMedia(contraintes(cfg.micro));
    }
  } catch (e) {
    ctx.close().catch(() => {}); ctx = null; micro = null;
    throw new Error("Micro refusé ou introuvable. Autorise le micro (icône à gauche de l'adresse), puis réessaie.");
  }
  // micro -> volume -> porte (coupé / voix / touche) -> envoyé aux autres
  gainMicro = ctx.createGain();
  porte = ctx.createGain(); porte.gain.value = 0;
  envoi = ctx.createMediaStreamDestination();
  analyse = ctx.createAnalyser(); analyse.fftSize = 1024;
  const avance = ctx.createDelay(0.2); avance.delayTime.value = 0.06;   // ne coupe pas le début des mots
  gainMicro.connect(avance).connect(porte).connect(envoi);
  gainMicro.connect(analyse);
  const limiteur = new DynamicsCompressorNode(ctx, {threshold: -6, knee: 6, ratio: 20, attack: 0.003, release: 0.25});
  limiteur.connect(ctx.destination);
  sortie = ctx.createGain(); sortie.gain.value = cfg.volume / 100; sortie.connect(limiteur);
  brancherMicro(micro);
  setInterval(surveillerMicro, 30);
  setInterval(surveillerParole, 120);
  setInterval(surveillerConnexions, 1000);
  listerMicros();
  afficherReglagesMicro();
}

function brancherMicro(flot) {
  if (sourceMicro) sourceMicro.disconnect();
  sourceMicro = ctx.createMediaStreamSource(flot);
  sourceMicro.connect(gainMicro);
  for (const piste of flot.getAudioTracks()) piste.onended = () => toast("Ton micro s'est arrêté (débranché ?). Choisis-en un autre.", "erreur");
}

async function changerMicro(id) {
  try {
    const nouveau = await navigator.mediaDevices.getUserMedia({audio: {...contraintes().audio, deviceId: id ? {exact: id} : undefined}});
    const ancien = micro; micro = nouveau; brancherMicro(micro);
    if (ancien) ancien.getTracks().forEach((t) => t.stop());
    cfg.micro = id; garder();
  } catch (e) { toast("Impossible d'ouvrir ce micro (utilisé par une autre appli ?).", "erreur"); }
  listerMicros();
}

async function listerMicros() {
  const choix = $("choix-micro");
  if (location.hash === "#bip" || !navigator.mediaDevices?.enumerateDevices) { choix.innerHTML = "<option>Son de test</option>"; return; }
  const appareils = (await navigator.mediaDevices.enumerateDevices()).filter((a) => a.kind === "audioinput" && a.deviceId !== "communications");
  const actuel = micro?.getAudioTracks()[0]?.getSettings().deviceId || "";
  choix.innerHTML = "";
  for (const a of appareils) {
    choix.add(new Option(a.deviceId === "default" ? "Micro par défaut de Windows" : (a.label || "Micro"), a.deviceId));
  }
  if ([...choix.options].some((o) => o.value === actuel)) choix.value = actuel;
}
$("choix-micro").onchange = () => changerMicro($("choix-micro").value);
if (navigator.mediaDevices) navigator.mediaDevices.ondevicechange = () => { if (ctx) listerMicros(); };

function niveau(analyseur) {     // 0 à 100 (-60 dB = 0, 0 dB = 100)
  const d = new Float32Array(analyseur.fftSize);
  analyseur.getFloatTimeDomainData(d);
  let somme = 0; for (const v of d) somme += v * v;
  const db = 20 * Math.log10(Math.sqrt(somme / d.length) + 1e-9);
  return Math.max(0, Math.min(100, (db + 60) / 60 * 100));
}

function surveillerMicro() {
  const n = niveau(analyse), maintenant = Date.now();
  if (n >= SEUIL_VOIX) derniereVoix = maintenant;
  ouvert = !muet && ((cfg.parole === "voix" && maintenant - derniereVoix < MAINTIEN_VOIX)
                    || (cfg.parole === "touche" && toucheEnfoncee));
  porte.gain.setTargetAtTime(ouvert ? 1 : 0, ctx.currentTime, ouvert ? 0.005 : 0.05);
  $("niveau-micro").style.setProperty("--niveau", (n / 100).toFixed(3));
  $("niveau-micro").classList.toggle("actif", ouvert);
  if (carteMoi) carteMoi.classList.toggle("parle", ouvert);
}

function surveillerParole() {   // indicateur « parle » des autres (seulement si on les entend)
  for (const p of pairs.values()) {
    if (!p.analyse || !p.carte) continue;
    const parle = niveau(p.analyse) >= SEUIL_PAROLE_AUTRES && (volumes[p.id] || 0) > 0.05;
    p.carte.classList.toggle("parle", parle);
  }
}

function afficherReglagesMicro() {
  $("mode-micro").value = cfg.parole;
  $("touche-ptt").textContent = attenteTouche ? "Appuie sur une touche…" : `Touche : ${cfg.ptt.nom}`;
  $("touche-ptt").classList.toggle("cache", cfg.parole !== "touche");
  $("aide-ptt")?.classList.toggle("cache", cfg.parole !== "touche");
  $("btn-muet").textContent = muet ? "Micro coupé — réactiver" : "Couper mon micro";
  $("btn-muet").setAttribute("aria-pressed", String(muet));
  $("btn-muet").classList.toggle("btn--danger", muet);
  $("volume-general").value = cfg.volume;
}
$("mode-micro").onchange = () => { cfg.parole = $("mode-micro").value === "touche" ? "touche" : "voix"; garder(); afficherReglagesMicro(); };
$("btn-muet").onclick = () => { muet = !muet; afficherReglagesMicro(); };
$("touche-ptt").onclick = () => { attenteTouche = true; afficherReglagesMicro(); };
$("volume-general").oninput = () => { cfg.volume = +$("volume-general").value; if (sortie) sortie.gain.value = cfg.volume / 100; garder(); };
addEventListener("keydown", (e) => {
  if (!moi || e.target.matches("input, select, textarea")) return;
  if (attenteTouche) {
    e.preventDefault();
    if (e.code !== "Escape") cfg.ptt = {code: e.code, nom: e.key === " " ? "Espace" : e.key.length === 1 ? e.key.toUpperCase() : e.key};
    attenteTouche = false; garder(); afficherReglagesMicro(); return;
  }
  if (e.repeat) return;
  if (e.code === cfg.muet.code) { muet = !muet; afficherReglagesMicro(); }
  else if (e.code === cfg.ptt.code && cfg.parole === "touche") { e.preventDefault(); toucheEnfoncee = true; }
});
addEventListener("keyup", (e) => { if (e.code === cfg.ptt.code) toucheEnfoncee = false; });
addEventListener("blur", () => { toucheEnfoncee = false; });

// --- connexion au salon -----------------------------------------------------------------------
function connecter({code, pseudo, jetonCreateur, jeton}) {
  const p = new URLSearchParams({pseudo});
  if (jetonCreateur) p.set("createur", jetonCreateur);
  if (jeton) p.set("jeton", jeton);
  const adresse = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/salons/${code}/ws?${p}`;
  const s = ws = new WebSocket(adresse);
  fermetureVoulue = false;
  s.onmessage = (e) => { if (s === ws && e.data !== "pong") recevoir(JSON.parse(e.data), {code, pseudo, jetonCreateur}); };
  s.onclose = () => {
    if (s !== ws || fermetureVoulue) return;
    for (const id of [...pairs.keys()]) fermerPair(id);
    if (!moi) { occupe(false); return; }
    toast("Connexion au salon perdue, nouvelle tentative…", "attention");
    clearTimeout(reconnexion);
    reconnexion = setTimeout(() => connecter({code: moi.code, pseudo: moi.pseudo, jetonCreateur, jeton: moi.jeton}), 2000);
  };
}
setInterval(() => { if (ws && ws.readyState === 1) ws.send("ping"); }, 25000);
const envoyer = (m) => { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); };

function recevoir(m, infos) {
  switch (m.type) {
    case "erreur":
      fermetureVoulue = true; ws.close();
      if (moi) { toast(m.message, "erreur"); quitter(); }
      erreurAccueil(m.message); occupe(false);
      break;
    case "bienvenue": {
      const reconnecte = !!moi;
      moi = {id: m.id, pseudo: m.pseudo, jeton: m.jeton, code: m.code, createur: m.createur, liaison: m.liaison};
      retenirSalon(m.code, {jeton: m.jeton, createur: m.createur ? infos.jetonCreateur : null});
      ice = Array.isArray(m.ice) ? m.ice : [];
      reglages = m.reglages;
      history.replaceState(null, "", "/salon?code=" + m.code);
      entrerDansLeSalon();
      for (const j of m.joueurs) creerPair(j.id, j.pseudo, true);
      if (reconnecte) toast("Reconnecté au salon.", "ok");
      else if (m.pseudo !== infos.pseudo) toast(`Pseudo déjà pris : tu es « ${m.pseudo} ».`, "attention");
      lierLogiciel(false);
      break;
    }
    case "arrivee": creerPair(m.id, m.pseudo, false); toast(`${m.pseudo} a rejoint le salon.`); break;
    case "depart": {
      const p = pairs.get(m.id);
      if (p) toast(`${p.pseudo} est parti.`);
      fermerPair(m.id);
      break;
    }
    case "signal": surSignal(m.de, m.donnees); break;
    case "volumes": volumes = m.volumes || {}; etats = m.etats || {}; reglages.mode = m.mode || reglages.mode; appliquerVolumes(); break;
    case "reglages": reglages = m.reglages; afficherReglagesSalon(); appliquerVolumes(); break;
    case "remplace":
      fermetureVoulue = true;
      toast("Tu as ouvert le salon dans un autre onglet : celui-ci s'arrête.", "attention");
      quitter();
      break;
  }
}

function entrerDansLeSalon() {
  $("code-salon").textContent = moi.code;
  $("code-liaison").textContent = moi.liaison.slice(0, 6) + "-" + moi.liaison.slice(6);
  $("reglages-createur").classList.toggle("cache", !moi.createur);
  if (!carteMoi) {
    carteMoi = creerCarte({id: moi.id, pseudo: moi.pseudo}, true);
    $("liste-joueurs").prepend(carteMoi);
  }
  carteMoi.querySelector(".nom").textContent = moi.pseudo;
  afficherReglagesSalon();
  appliquerVolumes();
  montrer("salon");
  occupe(false);
}

$("btn-quitter").onclick = () => { fermetureVoulue = true; ws?.close(); quitter(); };
function quitter() {
  for (const id of [...pairs.keys()]) fermerPair(id);
  moi = null; etats = {}; volumes = {};
  if (carteMoi) { carteMoi.remove(); carteMoi = null; }
  history.replaceState(null, "", "/salon");
  montrer("accueil");
}
$("btn-copier-lien").onclick = async () => {
  const lien = `${location.origin}/salon?code=${moi.code}`;
  try { await navigator.clipboard.writeText(lien); toast("Lien copié : envoie-le à tes amis.", "ok"); }
  catch (e) { prompt("Copie ce lien :", lien); }
};

// --- le logiciel du joueur ----------------------------------------------------------------------
// Le site prévient le logiciel lancé sur CE PC (adresse 127.0.0.1) : il se relie tout seul.
// Le navigateur peut demander l'autorisation d'accéder aux appareils du réseau local : accepter.
let liaisonEnCours = false, derniereTentative = 0, logicielAilleurs = false;
async function lierLogiciel(manuel) {
  if (!moi || liaisonEnCours) return;
  liaisonEnCours = true; derniereTentative = Date.now();
  try {
    const r = await fetch(`http://127.0.0.1:${PORT_LOGICIEL}/lier`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      // auto : le logiciel refuse s'il sert déjà un autre salon ouvert (autre onglet) ; le bouton, lui, force
      body: JSON.stringify({serveur: location.origin, liaison: moi.liaison, pseudo: moi.pseudo, auto: !manuel}),
      signal: AbortSignal.timeout(3000),
      targetAddressSpace: "loopback",   // Chrome/Edge : demande « accès au réseau local » (le logiciel sur ce PC)
    });
    logicielAilleurs = r.status === 409;
    if (logicielAilleurs) { appliquerVolumes(); return; }
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || "refus");
    if (manuel) toast("Logiciel relié !", "ok");
  } catch (e) {
    if (manuel) toast("Logiciel introuvable sur ce PC. Lance-le (et autorise l'accès au réseau local si ton navigateur le demande), ou tape le code de liaison dedans.", "attention");
  } finally { liaisonEnCours = false; }
}
$("btn-lier-auto").onclick = () => lierLogiciel(true);
setInterval(() => {   // logiciel lancé après coup : on réessaie toutes les 5 s tant qu'il n'est pas relié
  if (moi && !(etats[moi.id] && etats[moi.id].logiciel) && Date.now() - derniereTentative > 5000) lierLogiciel(false);
}, 1000);

// --- réglages du salon (créateur) -----------------------------------------------------------
let envoiReglages = null;
function afficherReglagesSalon() {
  const texte = reglages.mode === "tous" ? "Tout le monde s'entend"
    : `Proximité : plein volume jusqu'à ${reglages.pleine} m, plus rien après ${reglages.silence} m`;
  if ($("mode-actuel")) $("mode-actuel").textContent = texte;
  document.querySelectorAll("#mode-salon [data-mode]").forEach((b) => {
    const actif = b.dataset.mode === reglages.mode;
    b.classList.toggle("actif", actif); b.setAttribute("aria-pressed", String(actif));
  });
  $("distance-pleine").value = reglages.pleine; $("val-distance-pleine").textContent = reglages.pleine + " m";
  $("distance-silence").value = reglages.silence; $("val-distance-silence").textContent = reglages.silence + " m";
}
function changerReglages(modif) {
  reglages = {...reglages, ...modif};
  afficherReglagesSalon();
  clearTimeout(envoiReglages);
  envoiReglages = setTimeout(() => envoyer({type: "reglages", reglages}), 150);
}
document.querySelectorAll("#mode-salon [data-mode]").forEach((b) => { b.onclick = () => changerReglages({mode: b.dataset.mode}); });
$("distance-pleine").oninput = () => changerReglages({pleine: +$("distance-pleine").value});
$("distance-silence").oninput = () => changerReglages({silence: +$("distance-silence").value});

// --- connexions avec les autres joueurs (WebRTC, d'égal à égal) ---------------------------------
function debitEnvoi() { const n = pairs.size; return n <= 3 ? 96000 : n <= 6 ? 64000 : 48000; }
function ameliorerSdp(description) {   // Opus : meilleur débit, correction des paquets perdus
  const sdp = description.sdp, opus = /a=rtpmap:(\d+) opus\/48000/i.exec(sdp);
  if (!opus) return description;
  const ligne = new RegExp("a=fmtp:" + opus[1] + " ([^\r\n]*)");
  const params = {maxaveragebitrate: DEBIT_VOIX, useinbandfec: 1, usedtx: 0, maxplaybackrate: 48000};
  const nouveau = ligne.test(sdp)
    ? sdp.replace(ligne, (tout, liste) => {
        const reste = liste.split(";").filter((x) => !(x.split("=")[0].trim() in params));
        return "a=fmtp:" + opus[1] + " " + reste.concat(Object.entries(params).map(([k, v]) => k + "=" + v)).join(";");
      })
    : sdp.replace(opus[0], opus[0] + "\r\na=fmtp:" + opus[1] + " " + Object.entries(params).map(([k, v]) => k + "=" + v).join(";"));
  return {type: description.type, sdp: nouveau};
}
async function reglerDebit(pc) {
  for (const envoyeur of pc.getSenders()) {
    if (!envoyeur.track) continue;
    const p = envoyeur.getParameters();
    if (!p.encodings || !p.encodings.length) p.encodings = [{}];
    p.encodings[0].maxBitrate = debitEnvoi(); p.encodings[0].priority = "high"; p.encodings[0].networkPriority = "high";
    await envoyeur.setParameters(p).catch(() => {});
  }
}
let debitActuel = 0;
function reglerTousDebits() {
  if (debitEnvoi() === debitActuel) return;
  debitActuel = debitEnvoi();
  for (const p of pairs.values()) if (p.pc.connectionState === "connected") reglerDebit(p.pc);
}

let fileSignaux = Promise.resolve();
const signaler = (a, donnees) => { fileSignaux = fileSignaux.then(() => envoyer({type: "signal", a, donnees})); };

function creerPair(id, pseudo, initiateur, neuf = false) {
  if (pairs.has(id)) return pairs.get(id);
  const pc = new RTCPeerConnection({iceServers: ice});
  const perso = ctx.createGain(); perso.gain.value = volumePerso(pseudo) / 100;
  const proxi = ctx.createGain(); proxi.gain.value = 0;
  perso.connect(proxi).connect(sortie);
  const p = {id, pseudo, pc, perso, proxi, audio: null, source: null, analyse: null, attente: [], chaine: Promise.resolve(),
             initiateur, ennui: 0, relances: 0, neuf, carte: null};
  pairs.set(id, p);
  for (const piste of envoi.stream.getTracks()) pc.addTrack(piste, envoi.stream);
  pc.ontrack = (e) => {
    if (p.audio) return;
    const flot = e.streams[0] || new MediaStream([e.track]);
    p.audio = new Audio(); p.audio.muted = true; p.audio.srcObject = flot;   // sinon Chrome reste muet
    p.audio.play().catch(() => {});
    p.source = ctx.createMediaStreamSource(flot); p.source.connect(perso);
    p.analyse = ctx.createAnalyser(); p.analyse.fftSize = 512; p.source.connect(p.analyse);
  };
  pc.onicecandidate = (e) => { if (e.candidate) signaler(id, {candidat: e.candidate}); };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === "connected") { reglerDebit(pc); p.ennui = 0; p.relances = 0; }
    if (pc.connectionState === "failed" && initiateur) pc.restartIce();
    afficherCarte(p);
  };
  if (initiateur) {
    pc.onnegotiationneeded = async () => {
      await pc.setLocalDescription();
      signaler(id, {description: ameliorerSdp(pc.localDescription), neuf: p.neuf});
      p.neuf = false;
    };
  }
  p.carte = creerCarte(p, false);
  $("liste-joueurs").append(p.carte);
  afficherCarte(p); appliquerVolumes(); reglerTousDebits();
  return p;
}

function surSignal(de, d) {
  let p = pairs.get(de);
  if (!p || !d) return;
  if (d.neuf && d.description && d.description.type === "offer") {   // l'autre repart de zéro
    const pseudo = p.pseudo; fermerPair(de); p = creerPair(de, pseudo, false);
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
  p.pc.close(); p.perso.disconnect(); p.proxi.disconnect();
  if (p.source) p.source.disconnect();
  if (p.audio) { p.audio.pause(); p.audio.srcObject = null; }
  if (p.carte) p.carte.remove();
  pairs.delete(id); reglerTousDebits();
}

// Une connexion bloquée depuis 8 s est relancée (par celui qui l'a ouverte) ; après 4 échecs, refaite.
function surveillerConnexions() {
  for (const p of [...pairs.values()]) {
    const st = p.pc.connectionState;
    p.ennui = (st === "connected" || st === "closed") ? 0 : p.ennui + 1;
    if (!p.initiateur || p.ennui < 8) continue;
    p.ennui = 0; p.relances += 1;
    if (p.relances <= 4) { try { p.pc.restartIce(); } catch (e) { /* déjà fermée */ } }
    else { const {id, pseudo} = p; fermerPair(id); creerPair(id, pseudo, true, true); }
  }
}

// --- volumes reçus du serveur ----------------------------------------------------------------------
function volumePerso(pseudo) { const v = cfg.volumes[cleVolume(pseudo)]; return v === undefined ? 100 : v; }

function appliquerVolumes() {
  if (!ctx) return;
  for (const p of pairs.values()) {
    const v = volumes[p.id] || 0;
    p.proxi.gain.setTargetAtTime(v, ctx.currentTime, 0.08);
    afficherCarte(p);
  }
  const mien = moi && etats[moi.id];
  const etat = mien ? mien.carte : "absent";
  const [classe, texte] = ETATS_CARTE[etat] || ETATS_CARTE.absent;
  if (mien && mien.logiciel) badge($("etat-logiciel"), classe, "Relié · " + texte);
  else if (logicielAilleurs) badge($("etat-logiciel"), "attention", "Relié à un autre onglet du salon");
  else badge($("etat-logiciel"), "neutre", "Pas encore relié");
  if (carteMoi) {
    badge(carteMoi.querySelector(".etat-carte"), classe, texte);
    carteMoi.querySelector(".etat-voix").textContent = reglages.mode === "proximite" && etat !== "ok" && etat !== "douteux" && etat !== "fige"
      ? "Personne ne t'entend : lance le logiciel" : "Toi";
  }
}

function creerCarte(p, estMoi) {
  const carte = $("modele-joueur").content.firstElementChild.cloneNode(true);
  carte.querySelector(".avatar").textContent = (p.pseudo || "?").trim().charAt(0).toUpperCase();
  carte.querySelector(".nom").textContent = p.pseudo;
  carte.querySelector(".moi")?.classList.toggle("cache", !estMoi);
  carte.classList.toggle("moi-carte", estMoi);
  const curseur = carte.querySelector(".curseur-volume");
  if (estMoi) {
    curseur?.closest("label, .champ")?.classList.add("cache");
    curseur?.classList.add("cache");
    carte.querySelector(".volume-entendu")?.classList.add("cache");
  } else if (curseur) {
    curseur.value = volumePerso(p.pseudo);
    curseur.setAttribute("aria-label", "Volume de " + p.pseudo);
    curseur.oninput = () => {
      const v = +curseur.value;
      cfg.volumes[cleVolume(p.pseudo)] = v; garder();
      const pair = pairs.get(p.id);
      if (pair) pair.perso.gain.setTargetAtTime(v / 100, ctx.currentTime, 0.02);
    };
  }
  return carte;
}

function afficherCarte(p) {
  if (!p.carte) return;
  const st = p.pc.connectionState;
  p.carte.querySelector(".etat-voix").textContent = st === "connected" ? "Voix connectée"
    : st === "failed" ? "Connexion impossible (réseau trop fermé)" : "Connexion…";
  const e = etats[p.id];
  const [classe, texte] = ETATS_CARTE[e ? e.carte : "absent"] || ETATS_CARTE.absent;
  badge(p.carte.querySelector(".etat-carte"), classe, texte);
  const v = volumes[p.id] || 0;
  p.carte.querySelector(".volume-entendu")?.style.setProperty("--niveau", v.toFixed(2));
  p.carte.classList.toggle("inaudible", v === 0);
}

addEventListener("pagehide", () => { fermetureVoulue = true; ws?.close(); });
