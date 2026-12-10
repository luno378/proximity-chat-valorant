// Qui entend qui, et à quel volume. Calculé sur le serveur : chaque navigateur ne reçoit que
// les volumes qui le concernent, jamais la position des autres joueurs (HUD caché en Loup-Garou).

export const REGLAGES_DEFAUT = Object.freeze({
  mode: "tous",      // "tous" : tout le monde s'entend (avant la partie) ; "proximite" : selon la distance
  pleine: 6,         // m : plus près que ça, volume plein
  silence: 24,       // m : plus loin que ça, plus rien
  courbe: "douce",   // façon dont le son baisse entre les deux : "douce", "reguliere" ou "rapide"
  minimum: 0,        // 0 à 0.5 : en proximité, on entend toujours tout le monde au moins à ce volume
  voixHote: false,   // la voix de l'hôte porte partout (narrateur, maître du jeu)
  mortsEntendent: true,   // les joueurs éliminés entendent tout le monde
});
export const COURBES = ["douce", "reguliere", "rapide"];

export const FRAICHEUR_MS = 3000;   // une position plus vieille que ça ne compte plus
// États envoyés par le logiciel : la position est utilisable pour ceux-ci
const ETATS_UTILES = new Set(["ok", "douteux", "fige"]);

export function volumeDistance(d, pleine, silence, courbe = "douce") {
  if (d <= pleine) return 1;
  if (d >= silence) return 0;
  const t = (d - pleine) / (silence - pleine);
  if (courbe === "reguliere") return 1 - t;            // baisse toujours au même rythme
  if (courbe === "rapide") return (1 - t) ** 3;       // baisse vite dès qu'on s'éloigne
  return 0.5 * (1 + Math.cos(Math.PI * t));            // 1 -> 0 en douceur
}

/** Vérifie et complète des réglages venant d'un navigateur. */
export function reglagesValides(r, actuels = REGLAGES_DEFAUT) {
  const sortie = {...actuels};
  if (r && (r.mode === "tous" || r.mode === "proximite")) sortie.mode = r.mode;
  const nombre = (v, min, max) => (typeof v === "number" && Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : null);
  const pleine = nombre(r && r.pleine, 1, 40), silence = nombre(r && r.silence, 5, 100);
  if (pleine !== null) sortie.pleine = Math.round(pleine * 2) / 2;
  if (silence !== null) sortie.silence = Math.round(silence * 2) / 2;
  if (sortie.silence < sortie.pleine + 2) sortie.silence = sortie.pleine + 2;
  if (r && COURBES.includes(r.courbe)) sortie.courbe = r.courbe;
  const minimum = nombre(r && r.minimum, 0, 0.5);
  if (minimum !== null) sortie.minimum = Math.round(minimum * 100) / 100;
  for (const cle of ["voixHote", "mortsEntendent"]) if (r && typeof r[cle] === "boolean") sortie[cle] = r[cle];
  return sortie;
}

/** Position utilisable (logiciel relié, minimap vue, récente) ? */
export function positionUtile(p, maintenant) {
  return !!p && ETATS_UTILES.has(p.etat) && maintenant - p.t <= FRAICHEUR_MS
    && Number.isFinite(p.x) && Number.isFinite(p.y);
}

/**
 * ids : liste des joueurs ; positions : Map id -> {x, y, map, etat, t}.
 * roles : {hote: id de l'hôte ou null, elimines: Set des ids éliminés par l'hôte}.
 * Rend Map écouteur -> {parleur: volume 0..1}.
 *
 * Ordre des règles : un éliminé n'est plus entendu des vivants ; un éliminé entend tout le monde
 * (si l'hôte le permet) ; la voix de l'hôte peut porter partout ; puis le mode du salon.
 */
export function calculerVolumes(ids, positions, reglages, maintenant = Date.now(), roles = {}) {
  const r = {...REGLAGES_DEFAUT, ...reglages};
  const elimines = roles.elimines || new Set(), hote = roles.hote || null;
  const resultat = new Map();
  for (const ecouteur of ids) {
    const gains = {};
    const ici = positions.get(ecouteur);
    const iciUtile = positionUtile(ici, maintenant);
    const ecouteurMort = elimines.has(ecouteur);
    for (const parleur of ids) {
      if (parleur === ecouteur) continue;
      const parleurMort = elimines.has(parleur);
      if (parleurMort && !ecouteurMort) { gains[parleur] = 0; continue; }
      if (ecouteurMort && (parleurMort || r.mortsEntendent)) { gains[parleur] = 1; continue; }
      if (r.voixHote && parleur === hote) { gains[parleur] = 1; continue; }
      if (r.mode === "tous") { gains[parleur] = 1; continue; }
      const la = positions.get(parleur);
      let v = 0;
      if (iciUtile && positionUtile(la, maintenant) && !(ici.map && la.map && ici.map !== la.map)) {
        v = volumeDistance(Math.hypot(ici.x - la.x, ici.y - la.y), r.pleine, r.silence, r.courbe);
      }
      gains[parleur] = Math.round(Math.max(v, r.minimum) * 100) / 100;
    }
    resultat.set(ecouteur, gains);
  }
  return resultat;
}

/** Ce qu'on montre aux autres de l'état d'un joueur (jamais sa position). */
export function etatCarte(p, logicielRelie, maintenant = Date.now()) {
  if (!logicielRelie) return "absent";               // logiciel pas lancé ou pas relié
  if (!p) return "cherche";
  if (maintenant - p.t > FRAICHEUR_MS) return "perdu";
  return ["ok", "douteux", "fige", "loin", "cherche"].includes(p.etat) ? p.etat : "cherche";
}
