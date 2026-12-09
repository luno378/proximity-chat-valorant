// Qui entend qui, et à quel volume. Calculé sur le serveur : chaque navigateur ne reçoit que
// les volumes qui le concernent, jamais la position des autres joueurs (HUD caché en Loup-Garou).

export const REGLAGES_DEFAUT = Object.freeze({
  mode: "tous",      // "tous" : tout le monde s'entend (avant la partie) ; "proximite" : selon la distance
  pleine: 6,         // m : plus près que ça, volume plein
  silence: 24,       // m : plus loin que ça, plus rien
});

export const FRAICHEUR_MS = 3000;   // une position plus vieille que ça ne compte plus
// États envoyés par le logiciel : la position est utilisable pour ceux-ci
const ETATS_UTILES = new Set(["ok", "douteux", "fige"]);

export function volumeDistance(d, pleine, silence) {
  if (d <= pleine) return 1;
  if (d >= silence) return 0;
  const t = (d - pleine) / (silence - pleine);
  return 0.5 * (1 + Math.cos(Math.PI * t));   // 1 -> 0 en douceur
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
  return sortie;
}

/** Position utilisable (logiciel relié, minimap vue, récente) ? */
export function positionUtile(p, maintenant) {
  return !!p && ETATS_UTILES.has(p.etat) && maintenant - p.t <= FRAICHEUR_MS
    && Number.isFinite(p.x) && Number.isFinite(p.y);
}

/**
 * ids : liste des joueurs ; positions : Map id -> {x, y, map, etat, t}.
 * Rend Map écouteur -> {parleur: volume 0..1}.
 */
export function calculerVolumes(ids, positions, reglages, maintenant = Date.now()) {
  const resultat = new Map();
  for (const ecouteur of ids) {
    const gains = {};
    const ici = positions.get(ecouteur);
    const iciUtile = positionUtile(ici, maintenant);
    for (const parleur of ids) {
      if (parleur === ecouteur) continue;
      if (reglages.mode === "tous") { gains[parleur] = 1; continue; }
      const la = positions.get(parleur);
      if (!iciUtile || !positionUtile(la, maintenant) || (ici.map && la.map && ici.map !== la.map)) {
        gains[parleur] = 0;
        continue;
      }
      const d = Math.hypot(ici.x - la.x, ici.y - la.y);
      gains[parleur] = Math.round(volumeDistance(d, reglages.pleine, reglages.silence) * 100) / 100;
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
