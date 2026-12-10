// Petit message affiché à l'ouverture du site ou du logiciel (une fois par onglet / par lancement) :
// on peut continuer après 3 secondes (ou la durée donnée par data-duree sur la balise script : 5 dans le logiciel).
// Même fichier pour le site (site/public/js/message-luno.js) et le logiciel (logiciel/ui/message-luno.js) :
// un test vérifie que les deux copies restent identiques. Le style est dans les deux style.css (« .mot-luno »).
(() => {
  const CLE = "proximity-chat-message-vu", PSEUDO = "@luno_378";
  // Mes réseaux (cliquables tout de suite, même pendant le décompte)
  const RESEAUX = [
    ["TikTok", "https://www.tiktok.com/@luno_378", '<path d="M14 3v11.5a3.5 3.5 0 1 1-3.5-3.5"/><path d="M14 3c.4 2.8 2.2 4.6 5 5"/>'],
    ["Twitch", "https://www.twitch.tv/luno_378", '<path d="M5 3 3.5 6.5V19h4v2.5h2.5L12.5 19H16l4.5-4.5V3z"/><path d="M11 8v4M15.5 8v4"/>'],
    ["Instagram", "https://www.instagram.com/luno_378/", '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.2" cy="6.8" r="0.6" fill="currentColor"/>'],
  ];
  const DUREE = Math.round(Number(document.currentScript && document.currentScript.dataset.duree)) || 3;
  try { if (sessionStorage.getItem(CLE)) return; } catch (e) { /* stockage bloqué : on affiche quand même */ }

  const voile = document.createElement("div");
  voile.className = "mot-luno";
  voile.style.setProperty("--duree-message", DUREE + "s");   // durée de la barre qui se remplit
  voile.innerHTML = `
    <div class="mot-luno__boite" role="dialog" aria-modal="true" aria-labelledby="mot-luno-titre" aria-describedby="mot-luno-texte">
      <p class="mot-luno__surtitre">Petit message</p>
      <h2 class="mot-luno__titre" id="mot-luno-titre">Merci d'utiliser Proximity Chat&nbsp;!</h2>
      <p class="mot-luno__texte" id="mot-luno-texte">N'hésite pas à tag
        <button type="button" class="mot-luno__pseudo" title="Copier le pseudo">${PSEUDO}</button>
        si tu en fais du contenu&nbsp;: ça m'aiderait énormément à continuer à sortir ce genre de projet&nbsp;:)</p>
      <p class="mot-luno__suivre">Proximity Chat est gratuit&nbsp;: le meilleur moyen de me soutenir, c'est de me suivre&nbsp;!</p>
      <div class="mot-luno__reseaux">${RESEAUX.map(([nom, lien, icone]) => `
        <a href="${lien}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icone}</svg>${nom}</a>`).join("")}
      </div>
      <button type="button" class="btn btn--primaire btn--bloc mot-luno__continuer" disabled>Continuer dans ${DUREE}</button>
      <span class="mot-luno__barre" aria-hidden="true"></span>
    </div>`;
  const continuer = voile.querySelector(".mot-luno__continuer");
  const pseudo = voile.querySelector(".mot-luno__pseudo");
  const autres = [...document.body.children];
  let reste = DUREE, minuterie = null, fini = false;

  function fermer() {
    if (fini || reste > 0) return;
    fini = true;
    try { sessionStorage.setItem(CLE, "1"); } catch (e) { /* tant pis : il reviendra au prochain chargement */ }
    for (const el of autres) el.inert = false;
    document.documentElement.classList.remove("mot-luno-ouverte");
    document.removeEventListener("keydown", touche);
    voile.classList.add("mot-luno--sortie");
    const enlever = () => voile.remove();
    voile.addEventListener("animationend", enlever, {once: true});
    setTimeout(enlever, 400);   // si les animations sont coupées (mouvement réduit)
  }
  function touche(e) { if (e.key === "Escape") fermer(); }

  function decompter() {   // ne démarre que quand la page est vraiment visible (pas un onglet en arrière-plan)
    if (minuterie || document.visibilityState !== "visible") return;
    voile.classList.add("mot-luno--decompte");
    minuterie = setInterval(() => {
      reste -= 1;
      if (reste > 0) { continuer.textContent = `Continuer dans ${reste}`; return; }
      clearInterval(minuterie);
      continuer.disabled = false;
      continuer.textContent = "Continuer";
      continuer.focus();
    }, 1000);
  }

  continuer.addEventListener("click", fermer);
  pseudo.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(PSEUDO);
      pseudo.textContent = "Copié !";
      setTimeout(() => { pseudo.textContent = PSEUDO; }, 1200);
    } catch (e) { /* presse-papiers refusé : le pseudo reste lisible */ }
  });
  document.addEventListener("keydown", touche);
  document.addEventListener("visibilitychange", decompter);

  for (const el of autres) el.inert = true;   // le reste de la page attend derrière
  document.documentElement.classList.add("mot-luno-ouverte");
  document.body.append(voile);
  pseudo.focus({preventScroll: true});
  decompter();
})();
