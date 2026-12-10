// Fenêtre du logiciel : assistant de premier lancement, puis écran d'état.
"use strict";
const $ = (id) => document.getElementById(id);
const ENTETES = {"Content-Type": "application/json", "X-Proximity-Chat": "1"};

async function api(chemin, donnees) {
  const r = await fetch(chemin, donnees === undefined ? {headers: ENTETES} : {method: "POST", headers: ENTETES, body: JSON.stringify(donnees)});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erreur || "Erreur " + r.status);
  return j;
}

function badge(el, classe, texte) {
  if (!el) return;
  [...el.classList].filter((c) => c.startsWith("badge--")).forEach((c) => el.classList.remove(c));
  el.classList.add("badge", "badge--" + classe);
  el.textContent = texte;
}
const texte = (id, t) => { if ($(id)) $(id).textContent = t; };
function controle(id, etatControle, t) {
  if (!$(id)) return;
  $(id).dataset.etat = etatControle;
  texte(id + "-texte", t);
}

// --- assistant -------------------------------------------------------------------------------
let etape = 1, etat = null, finEnCours = false;
const etapes = () => [...document.querySelectorAll("#assistant .etape")];

function montrerEtape(n) {
  const ancienne = etape;
  etape = Math.max(1, Math.min(etapes().length, n));
  if (etape !== ancienne) scrollTo({top: 0, behavior: "instant"});   // nouvelle étape : on la montre depuis son titre
  for (const s of etapes()) s.classList.toggle("cache", +s.dataset.etape !== etape);
  const indicateurs = $("indicateur-etapes") ? [...$("indicateur-etapes").children] : [];
  indicateurs.forEach((el, i) => {
    el.classList.toggle("actif", i === etape - 1);
    el.classList.toggle("fait", i < etape - 1);
    if (i === etape - 1) el.setAttribute("aria-current", "step"); else el.removeAttribute("aria-current");
  });
  rafraichirApercu();
}

function montrerEcran(principal) {
  if ($("assistant").classList.contains("cache") !== principal) scrollTo({top: 0, behavior: "instant"});
  $("assistant").classList.toggle("cache", principal);
  $("ecran-principal").classList.toggle("cache", !principal);
  if (!principal) { finEnCours = false; montrerEtape(etape); }
}

document.addEventListener("click", async (e) => {
  const suivant = e.target.closest(".btn-suivant"), precedent = e.target.closest(".btn-precedent");
  if (precedent) montrerEtape(etape - 1);
  if (suivant) {
    if (etape < etapes().length) montrerEtape(etape + 1);
    else await terminerAssistant();
  }
});

async function terminerAssistant() {
  await api("/api/assistant", {fini: true}).catch(() => {});
  montrerEcran(true);
}

$("btn-verifier")?.addEventListener("click", async () => {
  await api("/api/recaler", {}).catch(() => {});
  texte("message-minimap", "Nouvelle recherche de la carte… Garde Valorant affiché quelques secondes.");
});

$("btn-lier")?.addEventListener("click", async () => {
  const code = $("champ-code-liaison").value;
  try {
    await api("/api/lier", {code});
    texte("message-liaison", "Connexion au salon…");
  } catch (err) { texte("message-liaison", err.message); }
});
$("champ-code-liaison")?.addEventListener("input", (e) => {
  e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9-]/g, "").slice(0, 11);
});
$("champ-code-liaison")?.addEventListener("keydown", (e) => { if (e.key === "Enter") $("btn-lier").click(); });

// --- mise à jour -------------------------------------------------------------------------------
let majEnCours = false, fermetureDemandee = false;
$("btn-maj")?.addEventListener("click", async () => {
  $("btn-maj").disabled = true;
  try { await api("/api/maj", {}); }
  catch (err) { texte("texte-maj", err.message); $("btn-maj").disabled = false; }
});

function afficherMaj(m) {
  const bandeau = $("bandeau-maj");
  if (!bandeau || !m) return;
  bandeau.classList.toggle("cache", m.etat === "aucune");
  for (const e of ["disponible", "telechargement", "installation", "erreur"]) bandeau.classList.toggle("bandeau-maj--" + e, m.etat === e);
  $("btn-maj").classList.toggle("cache", m.etat !== "disponible" && m.etat !== "erreur");
  $("btn-maj").disabled = false;
  $("btn-maj").textContent = m.etat === "erreur" ? "Réessayer" : "Mettre à jour";
  $("lien-maj-site")?.classList.toggle("cache", m.etat !== "erreur");
  $("jauge-maj").style.width = Math.round((m.progression || 0) * 100) + "%";
  majEnCours = m.etat === "telechargement" || m.etat === "installation";
  if (m.etat === "disponible") texte("texte-maj", `Nouvelle version ${m.version} disponible.`);
  else if (m.etat === "telechargement") texte("texte-maj", `Téléchargement de la version ${m.version}… ${Math.round((m.progression || 0) * 100)} %`);
  else if (m.etat === "installation") {
    texte("texte-maj", `Installation de la version ${m.version}… Proximity Chat va se rouvrir tout seul.`);
    if (!fermetureDemandee) { fermetureDemandee = true; setTimeout(() => window.close(), 2000); }
  }
  else if (m.etat === "erreur") texte("texte-maj", m.message || "La mise à jour n'a pas pu se faire.");
}

// --- écran principal -----------------------------------------------------------------------------
$("btn-pause")?.addEventListener("click", async () => { await api("/api/pause", {pause: !(etat && etat.pause)}).catch(() => {}); });
$("btn-assistant")?.addEventListener("click", () => { montrerEtape(1); montrerEcran(false); });
$("btn-delier")?.addEventListener("click", async () => { await api("/api/delier", {}).catch(() => {}); });

// --- rapport de bug : copie un texte (version, état, dernières lignes du journal) à coller sur le Discord ---
async function copier(texteACopier) {
  try { await navigator.clipboard.writeText(texteACopier); return true; } catch (e) { /* ancienne méthode ci-dessous */ }
  const zone = document.createElement("textarea");
  zone.value = texteACopier; zone.style.position = "fixed"; zone.style.opacity = "0";
  document.body.append(zone); zone.select();
  const ok = document.execCommand("copy"); zone.remove(); return ok;
}
$("btn-rapport")?.addEventListener("click", async () => {
  const bouton = $("btn-rapport");
  try {
    const {texte: rapport} = await api("/api/rapport");
    const ok = await copier(rapport);
    texte("btn-rapport-texte", ok ? "Copié ! Colle-le sur le Discord" : "Copie impossible");
    bouton.classList.toggle("copie", ok);
  } catch (e) { texte("btn-rapport-texte", "Erreur, réessaie"); }
  clearTimeout(bouton._minuteur);
  bouton._minuteur = setTimeout(() => { texte("btn-rapport-texte", "Rapport de bug"); bouton.classList.remove("copie"); }, 4000);
});
$("btn-ouvrir-journal")?.addEventListener("click", () => { api("/api/ouvrir-journal", {}).catch(() => {}); });

const POSITION = {
  ok: ["ok", "Position OK", "Ta position est envoyée à ton salon. Garde ce logiciel ouvert pendant la partie."],
  douteux: ["attention", "Position incertaine", "Ton icône n'est pas visible sur la minimap pour l'instant."],
  fige: ["attention", "Minimap non visible", "Reviens en jeu : menu, carte M ou autre fenêtre devant la minimap."],
  loin: ["neutre", "Hors de la partie", "Les autres ne t'entendent plus en mode proximité. Reviens en jeu."],
  cherche: ["attention", "Recherche de la minimap…", "Lance une partie : la carte est reconnue en quelques secondes."],
};

function afficher(e) {
  etat = e;
  const pos = e.position, li = e.liaison;
  let [classe, titre, explication] = POSITION[pos.etat] || POSITION.cherche;
  if (e.pause) [classe, titre, explication] = ["neutre", "En pause", "Ta position n'est plus envoyée. Clique sur « Reprendre » pour revenir."];
  else if (e.capture) [classe, titre, explication] = ["neutre", "En attente de Valorant", e.capture];
  else if ((pos.message || "").startsWith("carte non reconnue"))
    explication = `Carte pas encore reconnue. Cartes disponibles : ${e.cartes_connues.join(", ")}. Vérifie les réglages de la minimap.`;

  // Écran principal
  badge($("statut-principal"), classe, titre);
  texte("statut-texte", explication);
  const salon = li.etat === "relie" ? `${li.salon} · ${li.joueurs} joueur${li.joueurs > 1 ? "s" : ""}${li.navigateur ? "" : " · ouvre aussi le site !"}`
    : li.etat === "connexion" ? "Connexion…" : li.etat === "coupe" ? li.message
    : li.etat === "refuse" ? li.message : "Aucun";
  texte("salon-actuel", salon);
  texte("pseudo-actuel", li.pseudo || "—");
  texte("map-actuelle", e.carte ? e.carte.charAt(0).toUpperCase() + e.carte.slice(1) : "Pas encore reconnue");
  texte("etat-position", pos.x === null ? titre : `${titre} · x ${pos.x} m, y ${pos.y} m`);
  if ($("btn-pause")) {
    $("btn-pause").textContent = e.pause ? "Reprendre" : "Mettre en pause";
    $("btn-pause").setAttribute("aria-pressed", String(e.pause));
  }
  $("btn-delier")?.classList.toggle("cache", !li.liaison);

  // Les 3 conditions pour être entendu, et le bouton vers le site tant qu'on n'a pas de salon
  const relieSalon = li.etat === "relie";
  controle("controle-jeu", e.capture ? "erreur" : "ok", e.capture ? "Pas détecté : lance le jeu" : "Détecté");
  controle("controle-minimap", e.capture ? "neutre" : pos.etat === "ok" ? "ok" : "attente",
           e.capture ? "En attente du jeu" : pos.etat === "ok" ? "Position lue" : titre);
  controle("controle-salon", relieSalon ? "ok" : li.etat === "connexion" ? "attente" : li.etat === "refuse" || li.etat === "coupe" ? "erreur" : "neutre",
           relieSalon ? `${li.salon} · ${li.joueurs} joueur${li.joueurs > 1 ? "s" : ""}` : li.etat === "connexion" ? "Connexion…" : "Pas encore relié");
  $("btn-ouvrir-site")?.classList.toggle("cache", relieSalon || li.etat === "connexion");
  texte("version", e.version);
  afficherMaj(e.maj);

  // Assistant, étape 3 : vérification de la minimap
  const minimapOk = pos.etat === "ok";
  badge($("etat-minimap"), minimapOk ? "ok" : e.capture ? "neutre" : "attention",
        minimapOk ? "Minimap détectée · position OK" : e.capture ? "Valorant non détecté" : titre);
  texte("message-minimap", minimapOk ? "Parfait ! Ton icône est entourée en vert sur l'aperçu." : explication);
  texte("map-detectee", e.carte ? e.carte.charAt(0).toUpperCase() + e.carte.slice(1) : "pas encore reconnue");

  // Assistant, étape 4 : liaison
  if (li.etat === "relie") texte("message-liaison", `Relié au salon ${li.salon} en tant que ${li.pseudo} ✔`);
  else if (li.etat === "refuse" || li.etat === "coupe") texte("message-liaison", li.message);
  const relie = li.etat === "relie";
  const attente = document.querySelector(".attente");
  if (attente) {
    attente.lastChild.textContent = relie ? `Relié au salon ${li.salon} : c'est prêt !` : "Le logiciel attend ton salon…";
    attente.classList.toggle("attente--ok", relie);
  }
  // Relié pendant la dernière étape (ou en y arrivant) : l'assistant se termine tout seul
  if (relie && !finEnCours && !$("assistant").classList.contains("cache") && etape === etapes().length) {
    finEnCours = true;
    setTimeout(terminerAssistant, 1500);
  }
}

function rafraichirApercu() {
  const img = $("apercu-minimap");
  if (!img || $("assistant").classList.contains("cache") || etape !== 3) return;
  const nouvelle = new Image();
  nouvelle.onload = () => { img.src = nouvelle.src; img.classList.add("charge"); };
  nouvelle.src = "/api/apercu.png?t=" + Date.now();
}

let premier = true;
async function boucle() {
  try {
    const e = await api("/api/etat");
    if (premier) { premier = false; montrerEcran(e.assistant_fini); }
    afficher(e);
  } catch (err) {
    if (majEnCours) return;   // le logiciel s'est fermé pour s'installer : il va se rouvrir
    badge($("statut-principal"), "erreur", "Logiciel arrêté");
    texte("statut-texte", "Le logiciel ne répond plus. Relance-le depuis le menu Démarrer.");
  }
}
setInterval(boucle, 500);
setInterval(rafraichirApercu, 1000);
boucle();
