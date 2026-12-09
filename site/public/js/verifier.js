// Page « Vérifier le logiciel » (et la ligne de confiance de l'accueil) :
// affiche les résultats publiés dans /securite.json (installateur/antivirus.py) et calcule,
// dans le navigateur, l'empreinte du fichier que le joueur a téléchargé (rien n'est envoyé).

const $ = (id) => document.getElementById(id);

function texte(id, valeur) {
  const el = $(id);
  if (el) el.textContent = valeur;
  return el;
}

function badge(el, sorte) {
  if (!el) return;
  el.classList.remove("badge--ok", "badge--attention", "badge--erreur", "badge--neutre", "cache");
  el.classList.add("badge", `badge--${sorte}`);
}

function date(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
}

function taille(octets) {
  return (octets / 1e6).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " Mo";
}

let attendu = null;

function afficher(s) {
  attendu = (s.sha256 || "").toLowerCase();
  texte("version", s.version || "—");
  texte("taille", s.taille_octets ? taille(s.taille_octets) : "—");
  texte("sha256", attendu || "pas encore publiée");

  const vt = s.virustotal;
  const resultat = $("vt-resultat");
  if (vt && vt.total) {
    const alertes = (vt.malveillant || 0) + (vt.suspect || 0);
    const phrase = `${alertes} / ${vt.total} antivirus ont détecté un problème`;
    texte("vt-resultat", phrase);
    badge(resultat, alertes === 0 ? "ok" : alertes <= 3 ? "attention" : "erreur");
    texte("vt-date", date(vt.date) + (vt.moteurs_alerte?.length ? ` · signalé par : ${vt.moteurs_alerte.join(", ")}` : ""));
    const lien = $("vt-lien");
    if (lien) {
      lien.href = vt.lien;
      lien.classList.remove("cache");
      lien.removeAttribute("aria-disabled");
    }
    const confiance = $("confiance-vt");
    if (confiance) confiance.textContent = `VirusTotal : ${alertes} / ${vt.total} détection${alertes > 1 ? "s" : ""}`;
  } else {
    texte("vt-resultat", "Analyse VirusTotal pas encore publiée");
    badge(resultat, "neutre");
    texte("vt-date", "—");
    $("vt-lien")?.classList.add("cache");
  }

  const def = s.defender;
  const resultatDef = $("defender-resultat");
  if (def && def.menace !== null && def.menace !== undefined) {
    texte("defender-resultat", def.menace ? "Menace signalée" : "Aucune menace détectée");
    badge(resultatDef, def.menace ? "erreur" : "ok");
    texte("defender-date", date(def.date) || "—");
    const confiance = $("confiance-vt");
    if (confiance && !(vt && vt.total)) confiance.textContent = def.menace ? "Analyse antivirus" : "Analysé par Microsoft Defender";
  } else {
    texte("defender-resultat", "Analyse pas encore publiée");
    badge(resultatDef, "neutre");
  }
}

async function charger() {
  try {
    const r = await fetch("/securite.json", { cache: "no-store" });
    if (!r.ok) throw new Error(r.status);
    afficher(await r.json());
  } catch {
    afficher({});
  }
}

// --- Vérifier son propre fichier -----------------------------------------------------------

async function empreinte(fichier) {
  const donnees = await fichier.arrayBuffer();
  const hache = await crypto.subtle.digest("SHA-256", donnees);
  return [...new Uint8Array(hache)].map((o) => o.toString(16).padStart(2, "0")).join("");
}

async function verifierFichier(fichier) {
  const sortie = $("resultat-fichier");
  if (!sortie || !fichier) return;
  if (!globalThis.crypto?.subtle) {
    sortie.textContent = "Ton navigateur ne sait pas calculer l'empreinte ici : utilise la méthode PowerShell plus bas.";
    badge(sortie, "attention");
    return;
  }
  sortie.textContent = `Calcul de l'empreinte de « ${fichier.name} »…`;
  badge(sortie, "neutre");
  try {
    const h = await empreinte(fichier);
    if (!attendu) {
      sortie.textContent = `Empreinte de « ${fichier.name} » : ${h}. Aucune empreinte officielle n'est encore publiée pour comparer.`;
      badge(sortie, "attention");
    } else if (h === attendu) {
      sortie.textContent = `Fichier authentique : l'empreinte de « ${fichier.name} » est identique à celle publiée ici.`;
      badge(sortie, "ok");
    } else {
      sortie.textContent = `Empreinte différente : « ${fichier.name} » n'est pas l'installateur officiel de cette version (ou il est abîmé). Ne l'ouvre pas et retélécharge-le depuis ce site.`;
      badge(sortie, "erreur");
    }
  } catch {
    sortie.textContent = "Impossible de lire ce fichier.";
    badge(sortie, "erreur");
  }
}

function brancher() {
  $("btn-copier-sha")?.addEventListener("click", async (e) => {
    if (!attendu) return;
    const bouton = e.currentTarget;
    try {
      await navigator.clipboard.writeText(attendu);
      const avant = bouton.textContent;
      bouton.textContent = "Copié !";
      setTimeout(() => (bouton.textContent = avant), 1500);
    } catch {
      getSelection()?.selectAllChildren($("sha256"));
    }
  });

  $("choix-fichier")?.addEventListener("change", (e) => verifierFichier(e.target.files?.[0]));

  const zone = $("zone-fichier");
  if (!zone) return;
  let profondeur = 0;
  zone.addEventListener("dragenter", (e) => {
    e.preventDefault();
    profondeur++;
    zone.classList.add("survol");
  });
  zone.addEventListener("dragover", (e) => e.preventDefault());
  zone.addEventListener("dragleave", () => {
    if (--profondeur <= 0) {
      profondeur = 0;
      zone.classList.remove("survol");
    }
  });
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    profondeur = 0;
    zone.classList.remove("survol");
    verifierFichier(e.dataTransfer?.files?.[0]);
  });
}

brancher();
charger();
