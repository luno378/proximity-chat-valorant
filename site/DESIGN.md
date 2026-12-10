# Design · Proximity Chat

Notes courtes pour brancher le JS sur le design. Aucune ressource externe : polices système, SVG en ligne, pas de CDN.

## Fichiers

| Fichier | Rôle |
| --- | --- |
| `public/css/style.css` | Feuille unique du site : variables, base, composants, pages |
| `public/index.html` | Accueil (héros radar, 3 étapes, atouts, sécurité, FAQ) |
| `public/salon.html` | Application web (charge `/js/salon.js`) |
| `public/demo-salon.html` | Copie figée du salon, sans script, pour relire le design |
| `public/transparence.html`, `public/verifier.html`, `public/404.html` | Pages de contenu (`verifier.html` charge `/js/verifier.js`, `index.html` aussi) |
| `public/img/logo.svg`, `public/favicon.svg` | Logo : un P ambre en forme de bulle de discussion (copie de favicon.svg dans logiciel/ui, dessin repris par installateur/icone.py) |
| `../logiciel/ui/index.html` + `style.css` | Fenêtre du logiciel (charge `app.js`) |

`logiciel/ui/style.css` reprend les sections 1 à 4, les animations et le petit message de `style.css` (avec `li.actif` / `li.fait` et `.badge-grand`), puis ajoute la mise en page de la fenêtre. Si tu changes une couleur ou un composant, change-le dans les deux. Le petit message dure 3 s sur le site et 5 s dans le logiciel (`data-duree="5"` sur sa balise script).

## Palette

| Variable | Valeur | Usage |
| --- | --- | --- |
| `--fond-0` / `--fond-2` | `#05060c` / `#0f1326` | Fond de page / surfaces |
| `--texte` / `--texte-doux` / `--texte-pale` | `#f3f4fb` / `#bcc2de` / `#8f97ba` | Titres / texte courant / texte secondaire (contraste ≥ 4.5:1) |
| `--violet` → `--bleu` → `--cyan` | `#8b63ff` → `#5a7cff` → `#2fd8f0` | Dégradé de marque (`--degrade-marque`, `--degrade-texte`) |
| `--degrade-bouton` | `#7b4dff` → `#3a6df0` | Boutons principaux (texte blanc lisible) |
| `--ambre` / `--corail` | `#ffb84d` / `#ff8f5e` | Accent chaud : « toi », hôte, prix |
| `--parole` | `#3ae8c4` | Anneau « en train de parler » |
| `--ok` / `--attention` / `--erreur` / `--neutre` | `#3ee0a1` / `#ffc24a` / `#ff6f86` / `#9aa3c0` | États |

Typographie : `ui-sans-serif, "Segoe UI Variable", "Segoe UI", Inter, system-ui…`, titres en 800 avec un interlettrage serré. Code : `ui-monospace, "Cascadia Code", Consolas…`.

## Composants

- `.btn` + `--primaire` / `--secondaire` / `--danger` / `--fantome`, tailles `--grand` / `--petit`, `--icone`, `--bloc`.
- `.carte` (verre + bordure lumineuse), `--brillante`, `--interactive`.
- `.champ` (label + input/select), `.champ--code` (6 caractères, mono, centré), `.champ__aide`.
- `input[type=range]` stylé partout ; `output` en pastille.
- `.badge` + `--ok` / `--attention` (le point clignote) / `--erreur` / `--neutre`, `--grand`, `--multiligne`, `--pulse`.
- `.jauge` (+ `--voix`, `--fine`, `--epaisse`, `--segments`).
- `.toast` (+ `--ok` / `--attention` / `--erreur`) dans `.notifications`.
- `.etapes` (indicateur d'étapes), `.code-geant` (+ `--moyen`), `.alerte` (+ `--erreur` / `--attention` / `--ok`), `.segmente`, `.etiquette`, `.avatar`, `.egaliseur`.
- `.cache` = `display: none !important` (l'attribut `hidden` marche aussi).

## Classes et états à piloter depuis le JS

### Général
- Montrer ou cacher : ajoute ou enlève `.cache`.
- Badge : garde `.badge` et change seulement la variante (`badge--ok`, `badge--attention`, `badge--erreur`, `badge--neutre`).
- Jauge : `el.style.setProperty('--niveau', x)` avec `x` entre 0 et 1, directement sur l'élément `.jauge` (`#niveau-micro`, `.volume-entendu`). Sur `#niveau-micro`, mettre à jour `aria-valuenow` est un plus.
- Curseur (facultatif, Chrome/Edge) : `el.style.setProperty('--remplissage', (value - min) / (max - min))` colore la partie remplie. Firefox le fait seul.
- Toast : ajoute `<div class="toast toast--ok">Texte</div>` dans `#notifications`. Pour le retirer, ajoute `.toast--sortie` puis supprime-le à `animationend` (260 ms).
- Boutons bascule (`#btn-muet`, `#btn-pause`) : change seulement `aria-pressed="true|false"` (ou la classe `.actif`). Les libellés `.si-inactif` / `.si-actif` à l'intérieur s'échangent tout seuls, et l'état « actif » passe en ambre.
- Pas de `<form>` dans les pages : la touche Entrée est à gérer en JS si tu la veux.

### Salon (`salon.html`)
- `#erreur-accueil` : mets le texte et enlève `.cache` (le rôle `alert` le fait lire).
- `#code-rejoindre` : la mise en majuscules CSS est seulement visuelle, convertis la valeur en JS.
- `#mode-micro` : valeurs `voix` / `touche`. `.ligne-ptt` contient `#touche-ptt` ; ajoute `.en-attente` sur `#touche-ptt` pendant qu'on attend la touche. `#aide-ptt` : bascule `.cache`.
- `#mode-salon` : mets `.actif` et `aria-pressed="true"` sur le bouton choisi (`data-mode="tous"` ou `"proximite"`), et `false` sur l'autre.
- `#mode-actuel`, `#code-salon`, `#code-liaison`, `#val-distance-*` : remplace seulement le texte.
- `#liste-joueurs:empty` affiche « En attente des autres joueurs… ». Il doit être vraiment vide, sans espace ni retour à la ligne.

### Carte joueur (`<template id="modele-joueur">`, racine `.joueur`)
- `.parle` : anneau lumineux animé, halo autour de l'avatar et égaliseur à côté du nom.
- `.inaudible` : carte estompée (redevient nette au survol ou au focus).
- `.moi-carte` : liseré chaud. Sur cette carte, l'étiquette `.moi` apparaît, `.joueur__volumes` est masqué et une phrase « C'est toi… » s'affiche. Sur les autres cartes, `.moi` est masqué automatiquement.
- `--teinte` (0 à 360) sur `.joueur` ou `.avatar` : couleur de l'avatar, par exemple un nombre dérivé du pseudo.
- `.etat-voix[data-etat="ok|attention|erreur"]` (facultatif) colore la ligne d'état.
- Mets un `aria-label` sur `.curseur-volume`, par exemple « Volume de Kaï pour moi ».

### Vérifier (`verifier.html`, `index.html`)
- `#vt-resultat`, `#defender-resultat` : badges qui partent en `badge--neutre`. Mets la bonne variante une fois les données chargées.
- `#zone-fichier.survol` pendant qu'un fichier est glissé au-dessus.
- `#resultat-fichier` : enlève `.cache` et ajoute `badge--ok` ou `badge--erreur`.
- `#version`, `#taille` : affichent « — » s'ils sont vides. `#confiance-vt` (accueil) : remplace seulement le texte.

### Logiciel (`logiciel/ui/index.html`)
- Étapes : `section.etape[data-etape="1…4"]`, une seule sans `.cache`. Chaque étape a `.btn-precedent` et `.btn-suivant`. À l'étape 1, `.btn-precedent` a l'attribut `hidden` ; à l'étape 4, `.btn-suivant` affiche « Terminer ».
- `#indicateur-etapes > li` : `.actif` (avec `aria-current="step"`) sur l'étape en cours, `.fait` sur les étapes passées (une coche remplace le numéro).
- `#etat-minimap`, `#statut-principal` : badges, change la variante. La couleur du radar de l'écran principal suit le badge de `#statut-principal` toute seule (`:has()`).
- `#controle-jeu`, `#controle-minimap`, `#controle-salon` : `data-etat="ok|attente|erreur|neutre"` + texte dans `#…-texte`. `#btn-ouvrir-site` : visible tant qu'aucun salon n'est relié.
- `#btn-pause[aria-pressed="true"]` met aussi en pause le balayage du radar.
- `#apercu-minimap` : reste invisible tant qu'il n'a pas de `src` (le fond de remplacement s'affiche).
- `#assistant` / `#ecran-principal` : bascule `.cache`. Les champs `dd` vides de l'écran principal affichent « — ».

## Mouvement et accessibilité
- Toutes les animations sont coupées avec `prefers-reduced-motion: reduce`. Les états restent visibles sans animation (anneau de parole fixe, égaliseur figé).
- Les apparitions au défilement utilisent `animation-timeline: view()` quand le navigateur la gère ; sinon tout est visible tout de suite.
- Le focus est visible partout (anneau cyan). Les sections ont des `aria-labelledby`, `lang="fr"` est sur chaque page et les champs ont des `<label>`.
