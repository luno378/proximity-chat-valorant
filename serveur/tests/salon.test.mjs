// Tests du serveur. Les calculs purs tournent toujours ; les tests « salon » ont besoin du
// serveur local :  npx wrangler dev --port 8787   puis   npm test
import {test} from "node:test";
import assert from "node:assert/strict";
import {calculerVolumes, etatCarte, reglagesValides, volumeDistance} from "../volumes.js";

const BASE = process.env.SERVEUR || "http://127.0.0.1:8787";

test("volume selon la distance", () => {
  assert.equal(volumeDistance(3, 6, 24), 1);
  assert.equal(volumeDistance(30, 6, 24), 0);
  assert.ok(Math.abs(volumeDistance(15, 6, 24) - 0.5) < 1e-9);
});

test("volumes : mode proximité, carte différente, position périmée", () => {
  const t = 10_000;
  const pos = new Map([
    ["a", {x: 0, y: 0, etat: "ok", map: "breeze", t}],
    ["b", {x: 15, y: 0, etat: "ok", map: "breeze", t}],
    ["c", {x: 1, y: 0, etat: "ok", map: "ascent", t}],
    ["d", {x: 1, y: 0, etat: "ok", map: "breeze", t: t - 10_000}],
    ["e", {x: 1, y: 0, etat: "loin", map: "breeze", t}],
  ]);
  const v = calculerVolumes(["a", "b", "c", "d", "e", "f"], pos, {mode: "proximite", pleine: 6, silence: 24}, t);
  assert.equal(v.get("a").b, 0.5);
  assert.equal(v.get("a").c, 0);   // autre carte
  assert.equal(v.get("a").d, 0);   // position trop vieille
  assert.equal(v.get("a").e, 0);   // mis « loin de tout »
  assert.equal(v.get("a").f, 0);   // pas de logiciel
  assert.equal(v.get("f").a, 0);
  const tous = calculerVolumes(["a", "f"], pos, {mode: "tous", pleine: 6, silence: 24}, t);
  assert.equal(tous.get("f").a, 1);
});

test("courbes : douce, régulière, rapide", () => {
  assert.equal(volumeDistance(15, 6, 24, "reguliere"), 0.5);
  assert.equal(volumeDistance(15, 6, 24, "rapide"), 0.125);
  assert.ok(Math.abs(volumeDistance(15, 6, 24, "douce") - 0.5) < 1e-9);
  assert.ok(volumeDistance(9, 6, 24, "rapide") < volumeDistance(9, 6, 24, "douce"));
});

test("options de l'hôte : volume minimum, voix de l'hôte partout, éliminés", () => {
  const t = 10_000;
  const pos = new Map([
    ["h", {x: 0, y: 0, etat: "ok", map: "breeze", t}],
    ["a", {x: 100, y: 0, etat: "ok", map: "breeze", t}],
    ["b", {x: 102, y: 0, etat: "ok", map: "breeze", t}],
    ["m", {x: 101, y: 0, etat: "ok", map: "breeze", t}],
  ]);
  const ids = ["h", "a", "b", "m"];
  const base = {mode: "proximite", pleine: 6, silence: 24};
  // Volume minimum : même très loin (ou sans logiciel), on entend un peu
  let v = calculerVolumes(ids, pos, {...base, minimum: 0.2}, t);
  assert.equal(v.get("a").h, 0.2);
  assert.equal(v.get("a").b, 1);
  // Voix de l'hôte partout : seul l'hôte porte, pas les autres
  v = calculerVolumes(ids, pos, {...base, voixHote: true}, t, {hote: "h"});
  assert.equal(v.get("a").h, 1);
  assert.equal(v.get("h").a, 0);
  // Éliminé : les vivants ne l'entendent plus, même tout près ; lui entend tout le monde
  v = calculerVolumes(ids, pos, {...base, mode: "tous"}, t, {elimines: new Set(["m"])});
  assert.equal(v.get("a").m, 0);
  assert.equal(v.get("m").h, 1);
  assert.equal(v.get("a").h, 1);
  v = calculerVolumes(ids, pos, {...base, mortsEntendent: false}, t, {elimines: new Set(["m", "h"])});
  assert.equal(v.get("m").h, 1);   // entre éliminés, on s'entend toujours
  assert.equal(v.get("m").a, 1);   // m est tout près de a : proximité normale
  assert.equal(v.get("m").b, 1);
  v = calculerVolumes(ids, new Map([...pos, ["m", {x: 500, y: 0, etat: "ok", map: "breeze", t}]]),
                      {...base, mortsEntendent: false}, t, {elimines: new Set(["m"])});
  assert.equal(v.get("m").a, 0);   // loin, et les éliminés n'entendent pas tout : rien
  // Éliminé + voix de l'hôte : un hôte éliminé n'est plus entendu des vivants
  v = calculerVolumes(ids, pos, {...base, voixHote: true}, t, {hote: "h", elimines: new Set(["h"])});
  assert.equal(v.get("a").h, 0);
});

test("réglages venant d'un navigateur : bornés", () => {
  const r = reglagesValides({mode: "proximite", pleine: 500, silence: -3, autre: 1});
  assert.equal(r.mode, "proximite");
  assert.equal(r.pleine, 40);
  assert.ok(r.silence >= r.pleine + 2);
  assert.equal(r.autre, undefined);
  assert.equal(reglagesValides({mode: "n'importe quoi"}).mode, "tous");
  const o = reglagesValides({courbe: "rapide", minimum: 3, voixHote: true, mortsEntendent: "oui"});
  assert.equal(o.courbe, "rapide");
  assert.equal(o.minimum, 0.5);
  assert.equal(o.voixHote, true);
  assert.equal(o.mortsEntendent, true);   // valeur pas booléenne : on garde l'ancienne
  assert.equal(reglagesValides({courbe: "bizarre"}).courbe, "douce");
});

test("état de carte montré aux autres", () => {
  assert.equal(etatCarte(null, false, 0), "absent");
  assert.equal(etatCarte(null, true, 0), "cherche");
  assert.equal(etatCarte({etat: "ok", t: 0}, true, 10_000), "perdu");
  assert.equal(etatCarte({etat: "ok", t: 0}, true, 100), "ok");
});

// --- salon réel (serveur local) --------------------------------------------------------------
async function serveurPresent() {
  try { await fetch(BASE + "/api/salons/AAAAAA"); return true; } catch (e) { return false; }
}

function client(chemin) {
  const ws = new WebSocket(BASE.replace(/^http/, "ws") + chemin);
  const recus = [], attentes = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    recus.push(m);
    for (const a of [...attentes]) if (a.test(m)) { attentes.splice(attentes.indexOf(a), 1); a.ok(m); }
  };
  const attendre = (test, ms = 4000) => new Promise((ok, ko) => {
    const deja = recus.find(test);
    if (deja) { recus.splice(recus.indexOf(deja), 1); return ok(deja); }
    const a = {test, ok: (m) => { clearTimeout(a.minuteur); recus.splice(recus.indexOf(m), 1); ok(m); }};
    a.minuteur = setTimeout(() => { attentes.splice(attentes.indexOf(a), 1); ko(new Error("pas reçu à temps")); }, ms);
    attentes.push(a);
  });
  const ouvert = new Promise((ok) => { ws.onopen = ok; });
  return {ws, recus, attendre, envoyer: async (m) => { await ouvert; ws.send(JSON.stringify(m)); }};
}

test("salon : arrivée, signaux, logiciel relié, volumes sans positions", {skip: !(await serveurPresent()) && "serveur local absent"}, async () => {
  const cree = await (await fetch(BASE + "/api/salons", {method: "POST"})).json();
  assert.match(cree.code, /^[A-Z0-9]{6}$/);
  assert.deepEqual(await (await fetch(`${BASE}/api/salons/${cree.code}`)).json(), {existe: true, joueurs: 0, plein: false});

  const a = client(`/api/salons/${cree.code}/ws?pseudo=Alice&createur=${cree.jetonCreateur}`);
  const bienvenueA = await a.attendre((m) => m.type === "bienvenue");
  assert.equal(bienvenueA.createur, true);
  assert.equal(bienvenueA.liaison.length, 10);
  const b = client(`/api/salons/${cree.code.toLowerCase()}/ws?pseudo=alice`);   // même pseudo : renommé
  const bienvenueB = await b.attendre((m) => m.type === "bienvenue");
  assert.equal(bienvenueB.pseudo, "alice 2");
  assert.equal(bienvenueB.createur, false);
  assert.deepEqual(bienvenueB.joueurs.map((j) => j.id), [bienvenueA.id]);
  const arrivee = await a.attendre((m) => m.type === "arrivee");
  assert.equal(arrivee.id, bienvenueB.id);

  // Signal WebRTC : relayé tel quel vers le bon joueur
  await b.envoyer({type: "signal", a: bienvenueA.id, donnees: {description: {type: "offer", sdp: "x"}}});
  const signal = await a.attendre((m) => m.type === "signal");
  assert.equal(signal.de, bienvenueB.id);
  assert.equal(signal.donnees.description.sdp, "x");

  // Seul le créateur règle le salon
  await b.envoyer({type: "reglages", reglages: {mode: "proximite"}});
  await a.envoyer({type: "reglages", reglages: {mode: "proximite", pleine: 6, silence: 24}});
  const reglages = await b.attendre((m) => m.type === "reglages");
  assert.equal(reglages.reglages.mode, "proximite");

  // Les deux logiciels se relient et envoient leur position (15 m d'écart)
  const appA = client(`/api/salons/${cree.code}/app?liaison=${bienvenueA.liaison}`);
  const appB = client(`/api/salons/${cree.code}/app?liaison=${bienvenueB.liaison.slice(0, 6)}-${bienvenueB.liaison.slice(6)}`);
  assert.equal((await appA.attendre((m) => m.type === "lie")).pseudo, "Alice");
  assert.equal((await appB.attendre((m) => m.type === "lie")).pseudo, "alice 2");
  await appA.envoyer({type: "position", x: 40, y: 50, etat: "ok", map: "breeze"});
  await appB.envoyer({type: "position", x: 55, y: 50, etat: "ok", map: "breeze"});
  const volumes = await a.attendre((m) => m.type === "volumes" && m.volumes[bienvenueB.id] > 0 && m.etats[bienvenueB.id]?.carte === "ok");
  assert.equal(volumes.volumes[bienvenueB.id], 0.5);
  assert.equal(volumes.etats[bienvenueA.id].logiciel, true);
  const texte = JSON.stringify(volumes);
  assert.ok(!/"x"|"y"|55|"breeze"/.test(texte), "aucune position ne doit être envoyée aux navigateurs : " + texte);

  // Le logiciel de B perd la minimap : B n'est plus entendu
  await appB.envoyer({type: "position", x: null, y: null, etat: "loin", map: "breeze"});
  const apres = await a.attendre((m) => m.type === "volumes" && m.etats[bienvenueB.id]?.carte === "loin");
  assert.equal(apres.volumes[bienvenueB.id], 0);

  // Départ de B
  b.ws.close();
  assert.equal((await a.attendre((m) => m.type === "depart")).id, bienvenueB.id);
  for (const c of [a, appA, appB]) c.ws.close();
});

test("salon : l'hôte élimine et ramène un joueur, les autres non", {skip: !(await serveurPresent()) && "serveur local absent"}, async () => {
  const cree = await (await fetch(BASE + "/api/salons", {method: "POST"})).json();
  const h = client(`/api/salons/${cree.code}/ws?pseudo=Hote&createur=${cree.jetonCreateur}`);
  const bh = await h.attendre((m) => m.type === "bienvenue");
  assert.equal(bh.reglages.courbe, "douce");          // réglages complétés pour les anciens salons
  assert.deepEqual(bh.elimines, []);
  const b = client(`/api/salons/${cree.code}/ws?pseudo=Bob`);
  const bb = await b.attendre((m) => m.type === "bienvenue");
  await b.envoyer({type: "eliminer", id: bh.id, elimine: true});   // Bob n'est pas l'hôte : ignoré
  await h.envoyer({type: "eliminer", id: bb.id, elimine: true});
  const r1 = await b.attendre((m) => m.type === "reglages");
  assert.deepEqual(r1.elimines, [bb.id]);
  const v = await h.attendre((m) => m.type === "volumes" && m.elimines?.includes(bb.id));
  assert.equal(v.hote, bh.id);
  assert.equal(v.volumes[bb.id], 0);                 // l'hôte (vivant) n'entend plus Bob
  await h.envoyer({type: "reglages", reglages: {voixHote: true, minimum: 0.2, courbe: "rapide"}});
  const r2 = await b.attendre((m) => m.type === "reglages" && m.reglages.voixHote);
  assert.equal(r2.reglages.minimum, 0.2);
  assert.equal(r2.reglages.courbe, "rapide");
  await h.envoyer({type: "eliminer", ramenerTous: true});
  assert.deepEqual((await b.attendre((m) => m.type === "reglages" && m.elimines.length === 0)).elimines, []);
  for (const c of [h, b]) c.ws.close();
});

test("salon inconnu, liaison fausse : refus expliqué", {skip: !(await serveurPresent()) && "serveur local absent"}, async () => {
  const x = client("/api/salons/ZZZZZ9/ws?pseudo=Bob");
  assert.match((await x.attendre((m) => m.type === "erreur")).message, /n'existe pas/);
  const cree = await (await fetch(BASE + "/api/salons", {method: "POST"})).json();
  const app = client(`/api/salons/${cree.code}/app?liaison=${cree.code}XXXX`);
  assert.match((await app.attendre((m) => m.type === "erreur")).message, /liaison/);
  const sans = client(`/api/salons/${cree.code}/ws?pseudo=%20%3C%3E`);
  assert.match((await sans.attendre((m) => m.type === "erreur")).message, /pseudo/);
});

// Un clic dans un navigateur envoie « Sec-Fetch-Mode: navigate » : la page 404 des fichiers du site
// ne doit pas passer avant le serveur (le bouton Télécharger renvoyait une erreur 404).
// Attention : `wrangler dev` ne reproduit pas ce comportement de Cloudflare ; pour vérifier le vrai site :
//   $env:SERVEUR = "https://proximity-chat-valorant.luno378.workers.dev"
//   node --test --test-name-pattern="Télécharger" "serveur/tests/*.test.mjs"
test("lien Télécharger cliqué dans un navigateur", {skip: !(await serveurPresent()) && "serveur local absent"}, async () => {
  const navigateur = {"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document", Accept: "text/html"};
  for (const chemin of ["/telecharger", "/telecharger/"]) {
    const r = await fetch(BASE + chemin, {headers: navigateur, redirect: "manual"});
    assert.equal(r.status, 302, chemin);
    assert.match(r.headers.get("location"), /releases\/latest\/download\/ProximityChat-Setup\.exe$/);
  }
  const api = await fetch(BASE + "/api/salons/AAAAAA", {headers: navigateur});
  assert.equal(api.status, 200);
  assert.equal((await api.json()).existe, false);
  const page = await fetch(BASE + "/page-qui-n-existe-pas", {headers: navigateur});
  assert.equal(page.status, 404);
});
