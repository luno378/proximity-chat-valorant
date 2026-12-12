// Après un clic sur « Télécharger » : le téléchargement part, et une fenêtre explique quoi faire
// si le navigateur (Edge, Chrome) ou Windows affiche une alerte. Le logiciel n'est pas signé
// (une signature coûte cher), donc ces alertes sont normales pour un petit logiciel.
(() => {
  const ua = navigator.userAgent;
  const navigateur = /Edg\//.test(ua) ? "edge" : /OPR\/|Opera/.test(ua) ? "autre"
    : /Firefox\//.test(ua) ? "firefox" : /Chrome\//.test(ua) ? "chrome" : "autre";

  const ETAPES = {
    edge: [
      "En haut à droite, Edge dit que le fichier « n'est pas fréquemment téléchargé ». Passe la souris sur le fichier et clique sur <b>⋯</b> puis <b>Conserver</b>.",
      "Une fenêtre s'ouvre : clique sur la petite <b>flèche ⌄</b> à côté de « Supprimer », puis sur <b>Conserver quand même</b>.",
    ],
    chrome: [
      "Chrome dit que le fichier est « suspect » ou « rarement téléchargé ». Dans la liste des téléchargements, clique sur la <b>flèche ›</b> ou sur <b>⋮</b> à côté du fichier.",
      "Clique sur <b>Conserver</b> (ou <b>Télécharger le fichier suspect</b>), puis confirme.",
    ],
    firefox: [
      "Si Firefox affiche une alerte, ouvre la liste des téléchargements (flèche en haut à droite) et choisis <b>Autoriser le téléchargement</b>.",
    ],
    autre: [
      "Si ton navigateur affiche une alerte, ouvre la liste des téléchargements et choisis <b>Conserver</b> ou <b>Autoriser</b>.",
    ],
  };
  const COMMUN = "Au lancement, si Windows affiche « Windows a protégé votre ordinateur » : clique sur <b>Informations complémentaires</b> puis <b>Exécuter quand même</b>.";

  let boite;
  function fenetre() {
    if (boite) return boite;
    boite = document.createElement("dialog");
    boite.className = "aide-dl";
    boite.setAttribute("aria-labelledby", "aide-dl-titre");
    const etapes = [...ETAPES[navigateur], COMMUN].map((e) => `<li>${e}</li>`).join("");
    boite.innerHTML = `
      <button class="aide-dl__fermer" type="button" aria-label="Fermer">×</button>
      <h2 id="aide-dl-titre">Ton téléchargement a commencé</h2>
      <p class="aide-dl__chapeau">Ton navigateur va peut-être afficher une <b>alerte</b>. C'est normal&nbsp;: le logiciel est nouveau et n'a pas de signature payante, alors les navigateurs s'en méfient par défaut.</p>
      <ol class="aide-dl__etapes">${etapes}</ol>
      <p class="aide-dl__note">Analysé par Microsoft Defender et VirusTotal à chaque version&nbsp;: <a href="/verifier">voir les résultats</a>. Le code est public sur <a href="https://github.com/luno378/proximity-chat-valorant" target="_blank" rel="noopener">GitHub</a>.</p>
      <button class="btn btn--primaire aide-dl__ok" type="button">J'ai compris</button>`;
    boite.querySelector(".aide-dl__fermer").onclick = () => boite.close();
    boite.querySelector(".aide-dl__ok").onclick = () => boite.close();
    boite.addEventListener("click", (e) => { if (e.target === boite) boite.close(); });   // clic à côté
    document.body.appendChild(boite);
    return boite;
  }

  document.addEventListener("click", (e) => {
    const lien = e.target.closest && e.target.closest('a[href="/telecharger"]');
    if (!lien || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
    // on laisse le téléchargement partir normalement, puis on ouvre l'aide
    setTimeout(() => { const b = fenetre(); if (!b.open && b.showModal) b.showModal(); }, 300);
  });
})();
