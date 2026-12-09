# Session autonome du 4 décembre 2026 : ce qui a été fait

Tout est sur la branche git **`claude/session-autonome`**. Ton code d'origine est intact
dans le premier commit (« État initial »). Le dossier n'était pas un dépôt git : j'ai fait
`git init` pour pouvoir tout annuler facilement.

```powershell
git log --oneline                 # voir les étapes
git diff master --stat            # tout ce qui a changé
git checkout master               # revenir à ton code d'origine
```

## 1. Découverte importante : ta minimap tourne

Sur `capture3.webp`, la minimap est **tournée d'environ 9°** par rapport à `capture2`
(la HUD, elle, est droite) : le réglage « Rotation de la minimap » est activé. Le
localisateur ne cherchait qu'un décalage, d'où une ressemblance de seulement **0,52** sur
cette capture, à peine au-dessus du seuil de 0,5 (alignement faux).

**Ajouté :** la recherche de l'angle.
- `LocalisateurMinimap.chercher_rotation()` : recherche sur 360° (tous les 5°, puis on
  affine jusqu'à 0,25°). Environ 0,6 s, à faire au démarrage ou quand la carte est perdue.
- `LocalisateurMinimap.suivre_rotation()` : n'essaie que les angles proches du précédent.
  Environ 0,1 s. Relance une recherche complète si la carte est perdue.
- `decouper()` et `SourceEcran.minimap()` redressent la carte si la zone a un `"angle"`.
- `tester_capture.py --rotation`

| | Avant | Après |
|---|---|---|
| capture1 (angle -1,9°) | 0,90 | **0,97** |
| capture2 (référence) | 1,00 | 1,00 |
| capture3 (angle -9,4°) | **0,52** | **0,97** |
| Rotations simulées de -180° à 180° | n/a | erreur max **0,12°**, position exacte |
| Suivi en direct simulé (+3°/image, 10 images) | n/a | toutes correctes, positions stables à ±0,001 |

> Plus simple encore : dans Valorant, mettre la minimap en **orientation fixe** et désactiver
> **« garder le joueur au centre »**. L'option `--rotation` reste utile si l'observateur ne
> contrôle pas ce réglage.

## 2. Petit bug corrigé

`tester_capture.py --image data/screenshots` ne trouvait aucune image : tes captures sont en
`.webp` et l'extension n'était pas dans la liste. C'est ajouté.

## 3. Étape 2 : détection des joueurs (`proximite/detection.py`)

Deux indices combinés :
1. **Ce qui cache le sol.** On apprend au fil des captures quels pixels sont du sol (gris
   neutre). Un pixel de sol qui n'est plus gris = une icône posée dessus. Le décor vu à
   travers les trous de la carte n'est jamais du sol, donc il ne gêne pas.
2. **Les anneaux colorés** rouges et cyan, très saturés. Utile là où le sol n'est pas gris
   (les sites A/B).

Le modèle de sol est sauvé dans `data/maps/<map>/modele_sol.npz` et se complète d'une
partie à l'autre.

```powershell
python tester_detection.py --map ascent --image data/screenshots --rotation
python tester_detection.py --map ascent --rotation          # en direct
```

**Mesure sur tes 3 captures** (positions annotées à la main) : 7 icônes trouvées sur 9,
**0 faux positif**, erreur de position < 1 px.
Les 2 ratés : le joueur jaune collé contre un mur, posé hors du sol et sans anneau
rouge/cyan. Ajouter le jaune à l'indice 2 ne le rattrape pas et crée des faux positifs dans
le feuillage, donc je ne l'ai pas fait.

Limites connues :
- Le **spike** jaune est détecté comme une icône quand il bouge. Immobile, il n'est plus vu.
- Les icônes ne disent pas **qui** est qui. Voir la section 5.
- Je n'ai que 3 captures, prises du point de vue d'un joueur. **En mode observateur, les
  couleurs d'équipe peuvent être différentes** : il faudra ajuster `COULEURS_EQUIPES`
  dans `detection.py` avec de vraies captures observateur.

## 4. Logique de proximité (`proximite/voix.py`)

Indépendante de Discord et de la capture :
- `volume(distance)` : 100 % sous 0,05, 0 % au-delà de 0,20 (en largeurs de carte), avec
  une transition douce.
- `volumes(positions)` : le volume de chaque paire (écouteur, parleur).
- `groupes(positions)` et `GroupesStables` : joueurs proches regroupés de proche en
  proche, avec une **hystérésis** (on entre à 0,12, on ne sort qu'à 0,15) pour que deux
  joueurs à la limite ne changent pas de salon toutes les secondes.
- `Lissage` : adoucit les positions qui tremblent et oublie un joueur disparu.

## 5. Recherche : Discord ne peut pas faire du « vrai » proximity chat

Je n'ai trouvé **aucune API permettant à un bot de régler le volume d'un utilisateur pour un
autre**, seulement des demandes de fonctionnalité sur le support Discord. Il reste trois
options pour l'étape 4 :

| Option | Rendu | Effort |
|---|---|---|
| **A. Bot Discord qui déplace les joueurs entre salons** selon `GroupesStables` | Tout ou rien, pas de volume progressif | Faible (discord.py + permission « Déplacer des membres ») |
| **B. Mumble + plugin Link** : un petit programme chez chaque joueur reçoit sa position depuis le PC observateur et l'écrit dans la mémoire partagée de Mumble | Vrai son positionnel | Moyen (tout le monde installe Mumble) |
| **C. Page web (WebRTC)** servie par ton futur FastAPI (étape 6) : chaque navigateur règle le volume de chaque voix avec `volumes()` | Volume progressif, contrôle total | Le plus gros, mais cohérent avec ton plan |

Ma recommandation : commencer par **A** pour jouer vite (le code des groupes est prêt), puis
viser **C** si le rendu tout-ou-rien ne suffit pas.

Gros sujet encore ouvert : **identifier les joueurs.** La minimap montre le portrait de
l'agent. Si chaque joueur a un agent différent, une table « agent → pseudo Discord » plus une
reconnaissance du portrait (comparaison d'images) suffiraient. C'est la prochaine vraie
étape après la détection.

## 6. Tests

```powershell
python -m unittest discover tests -v
```

24 tests, environ 10 s, sur images fabriquées et sur tes vraies captures. Pour vérifier
qu'ils servent vraiment à quelque chose, j'ai saboté exprès le code de 5 façons (angle
inversé, vecteur non tourné, hystérésis retirée, etc.). Un des sabotages passait inaperçu :
j'ai ajouté un test pour le couvrir, et **ce test a révélé un vrai bug que j'avais
introduit avec la rotation**. OpenCV donnait un score parfait (1,0) sur les zones vides
créées en tournant l'image, si bien qu'un écran de chargement aurait été « reconnu » comme
la carte. C'est corrigé et testé. Le code d'origine n'avait pas ce problème.

## Prochaines étapes suggérées
1. Faire de **vraies captures en mode observateur**, puis lancer `calibrer.py` et
   `tester_detection.py` dessus.
2. Reconnaître les portraits des agents (qui est qui).
3. Option A : un bot Discord minimal qui applique `GroupesStables`.

---

# Suite : passage à Mumble (son positionnel)

Mode d'emploi complet : **[MUMBLE.md](MUMBLE.md)**.

| Fichier | Rôle |
|---|---|
| `observateur.py` | PC observateur : minimap, détection, attribution des noms au clic, suivi, diffusion réseau |
| `joueur.py` | chez chaque joueur : reçoit sa position et l'écrit pour Mumble. **Python de base seulement**, rien à installer |
| `proximite/mumble_link.py` | la mémoire partagée « MumbleLink » (struct officielle de 5460 octets, vérifiée champ par champ) |
| `proximite/reseau.py` | serveur et client TCP (lignes JSON), reconnexion automatique |
| `proximite/suivi.py` | qui est qui : clic au départ, puis icône la plus proche de même couleur |

Vérifications faites :
- **Chaîne complète testée sur ce PC**, sans Mumble ni Valorant : faux écran avec minimap qui
  tourne → détection → clic « Alice » → réseau → vrai `joueur.py` → mémoire Mumble relue.
  Position obtenue : 17,88 m / 71,48 m pour 17,9 / 71,5 attendus, et le compteur avance de
  50 par seconde comme Mumble l'attend. Une fois l'observateur coupé : dernière position
  gardée 3 s, puis « loin de tout ».
- 37 tests automatiques (13 nouveaux : joueurs qui se croisent, reconnexion réseau, Mumble
  qui réinitialise la mémoire…). 5 sabotages volontaires, tous attrapés.

**Pas encore testé : avec le vrai Mumble et de vrais joueurs.** Ce PC n'a pas Mumble, et
je n'ai pas de capture en mode observateur. C'est la prochaine étape, à faire ensemble.

---

# En attendant les captures observateur

- **`simulateur.py`** : remplace l'observateur pour tester Mumble sans Valorant. On déplace les
  joueurs à la souris, on peut les cacher, et une balade automatique est disponible. Testé de
  bout en bout : Alice glissée à 3,6 m de Bob, et la position suit dans Mumble.
- **Couleurs d'équipe réglables** : `regler_couleurs.py --image <capture>`. On clique sur une
  icône de chaque équipe et on appuie sur une lettre pour la nommer. Le réglage est écrit dans
  `config/couleurs.json` et pris en compte à chaud par `observateur.py` et `tester_detection.py`.
- **Défaut corrigé** : la couleur d'équipe était calculée sur toute l'icône, **portrait de
  l'agent compris**. Un coéquipier cyan jouant un agent au portrait rouge pouvait donc être
  classé « rouge », et le suivi se serait trompé de joueur. Désormais, seul l'anneau extérieur
  compte, dans la détection comme dans l'outil de réglage. Mon premier test ne prouvait rien
  (l'anneau dessiné était trop épais, et le sabotage passait) : je l'ai refait avec des icônes
  réalistes, et il attrape maintenant le sabotage.
- Résultats sur tes vraies captures inchangés (7/9, 0 faux positif). **46 tests** au total.

---

# Chasse aux bugs, panneau de contrôle, orientation

## Chasse aux bugs (9 problèmes réels corrigés)
Je cherchais des situations réelles qui font planter ou se tromper le programme. Pour chacune
j'ai écrit un test qui échoue sur l'ancien code (13 sur 15), puis je l'ai corrigée :
- l'observateur **plantait** si `couleurs.json` était lu pendant que `regler_couleurs.py`
  l'écrivait. Toutes les sauvegardes sont maintenant atomiques, et un fichier abîmé ne fait
  plus planter le programme (calibration : message clair) ;
- port déjà pris (observateur lancé deux fois) : message clair au lieu d'une erreur Python ;
- positions absurdes reçues (NaN, hors carte) : filtrées ;
- un joueur au réseau bloqué figeait l'observateur pour tout le monde : 0,5 s au plus ;
- « alice », « Alice » et « Alice␣» sont maintenant le même joueur ;
- deux noms sur la même icône ; lissage qui « glissait » à travers la carte après un saut.

## Panneau de contrôle (`proximite/panneau.py`, `proximite/controle.py`)
Le faire dans Mumble demanderait un plugin Mumble écrit en C et installé chez chaque joueur.
C'est donc une **page web** servie par l'observateur : http://127.0.0.1:8080.
Elle marche sur PC et sur téléphone, en thème clair ou sombre, et sans rien installer
(bibliothèque standard de Python).
- minimap annotée en direct, clic pour placer un joueur (passage automatique au suivant) ;
- modes Proximité / Tout le monde / Silence, Mort / Ranimer, ajout d'un joueur ;
- alertes : nom inconnu (faute de frappe), deux PC sous le même nom, ancien `joueur.py` ;
- sécurité : accessible seulement depuis ce PC (sauf `--panneau-public`), et une autre page
  web ouverte dans le navigateur ne peut pas envoyer de commandes ;
- marche aussi dans `simulateur.py` : on peut tout essayer avec Mumble sans Valorant.

Bug trouvé par un test : une requête avec `Content-Length: -1` bloquait une connexion du
panneau indéfiniment. C'est corrigé.

## Orientation selon la marche (essai, `joueur.py --orientation`)
Option à tester : la voix des autres arrive à gauche ou à droite selon ta direction de
marche plutôt que selon le nord de la carte. Le test du demi-tour a trouvé un bug dans ma
première version (après un demi-tour exact, la direction ne tournait jamais) : c'est corrigé,
le calcul passe maintenant par l'angle.

## Vérifications
- **78 tests** automatiques, tous verts (`python -m unittest discover tests`).
- Simulateur réel avec panneau et faux joueur : déplacement, mort, modes, ajout, tout arrive
  bien jusqu'au joueur.
- Dans le navigateur : clic sur la carte, Mort / Ranimer, changement de mode et messages de
  confirmation vérifiés à l'écran.

## Ce qui reste à faire ensemble
- tes **captures en mode observateur** : vérifier la détection et régler les couleurs ;
- un premier essai à plusieurs sur Mumble avec `simulateur.py`, puis en vraie partie.

---

# Documentation du projet + vérification de Mumble

## La documentation (`docs/`)
Même forme que la doc d'exemple : c'est le même outil (**VuePress 2** + le thème libre
**Plume**), avec la police Inter, le menu latéral à emojis, les encadrés, le fil d'Ariane,
les badges « NEW » et les liens page précédente / suivante. Ce qui est à nous : le contenu,
la couleur rouge « Valorant », le titre en police Bebas Neue, le logo, les images (tes
captures annotées, le simulateur, le panneau) et les graphiques :
- **score de reconnaissance de la minimap** sur tes 3 captures, avec et sans recherche de
  l'angle (vraies mesures : 0,52 → 0,97 sur la capture tournée) ;
- **courbe de volume selon la distance**, calculée avec la formule du code source de Mumble ;
- schémas (architecture, réseau, modes) et frise de l'historique.

Pour l'ouvrir (Node.js est déjà installé sur ton PC) :
```powershell
cd docs
npm install
npm run dev
```
puis http://localhost:8081 (pas 8080, déjà pris par le panneau). `npm run build` produit un site statique
dans `docs/.vuepress/dist`, qu'on peut héberger gratuitement (GitHub Pages, Netlify…).

## Mumble : « est-ce que Mumble est lancé ? »
`joueur.py` vérifie toutes les 5 secondes que Mumble tourne sur le PC du joueur. Sinon, il le
dit dans sa console, **et le panneau de l'observateur affiche « Mumble pas lancé »** sous son
nom. Avant, un joueur sans Mumble n'entendait rien et personne ne savait pourquoi.

Bug trouvé par les tests au passage : sur un Windows en français, la sortie de `tasklist`
contient une espace spéciale (« 86 168 Ko ») qui faisait planter la vérification dans
certains réglages de Python. Corrigé (lecture en octets) et testé dans les deux réglages.

**84 tests**, tous verts. Vérifié aussi de bout en bout : le vrai `joueur.py` lancé sans Mumble
→ « Mumble pas lancé » dans le panneau du simulateur.

## Grande carte (touche M) : `--grande-carte`
Tes 3 captures (Breeze, 1920x1200, carte M ouverte) ont servi à régler un nouveau mode :

- L'ancienne méthode (celle de la minimap) voyait **12 à 19 fausses icônes par capture** sur la
  grande carte : portes rouges, barrières turquoise, cônes de vision, trous de la carte.
- Nouvelle méthode (`proximite/grande_carte.py`) : on cherche des **cercles** de la taille d'une
  icône, au contour en couleur d'équipe vive, avec un portrait contrasté dedans.
- Résultat : **3 icônes sur 3, bonne couleur** (cyan, cyan, rouge après le changement d'équipe),
  **aucune fausse**. Marche de 0,75× à 2× la taille (ne marche plus si la carte fait moins de
  ~400 px de large). 7/7 quand on recopie l'icône à plusieurs endroits.
- De bout en bout : le vrai `observateur.py --grande-carte` sur une capture → clic dans le
  panneau → Alice reçoit sa position (écart < 0,002).

Utilisation :
```powershell
python calibrer.py --map ascent              # carte M ouverte, rectangle autour de toute la carte
python tester_detection.py --map ascent --grande-carte
python observateur.py --map ascent --joueurs Alice,Bob --grande-carte
```

⚠️ Tes captures sont en **vue joueur** (ton icône a un anneau jaune). En mode **observateur**
les icônes peuvent être un peu différentes : envoie des captures de la carte M en observateur,
avec plusieurs joueurs, pour vérifier. Les captures sont gardées dans `tests/captures/`.

**90 tests**, tous verts.
(Correction : les captures sont sur **Breeze**, pas Ascent. Pour la calibrer :
`python calibrer.py --map breeze`, puis `--map breeze` dans les autres commandes.)

## Installation joueur en deux double-clics
Sans Claude Code, installer le côté joueur était trop dur (Mumble à régler à la main, adresses à
taper dans un terminal). Maintenant, dans le dossier du projet :

- **`INSTALLER_JOUEUR.bat`** : installe Python et Mumble s'ils manquent (avec accord), règle Mumble
  tout seul (plugin Link + audio positionnel 2 m / 6 m / 0 %, en gardant ses autres réglages),
  puis retient le nom du joueur et l'adresse de l'observateur (`joueur_reglages.json`, pas commité).
- **`LANCER_JOUEUR.bat`** : ouvre Mumble déjà connecté au serveur (`mumble://Nom@adresse:64738`)
  et lance `joueur.py` avec les réglages retenus.
- **`LISEZ-MOI_JOUEUR.txt`** : le résumé en texte, pour ceux qui n'ont pas la doc.
- Doc : page **Côté joueur** réécrite pour les débutants, section « Préparer les joueurs » côté
  observateur, bouton « Je suis joueur » sur l'accueil.

Le format des réglages de Mumble 1.5 vient de son code source (un plugin y est repéré par le SHA-1
de son chemin). Vérifié pour de vrai : Mumble a gardé ces réglages, et les deux .bat lancés de
bout en bout (dans une copie du projet) ont connecté « Bob » au simulateur.

⚠️ Ton Wi-Fi est en profil **Public** : passe-le en **Privé**, sinon le portable ne pourra pas
se connecter à ton PC.

**106 tests**, tous verts.

## La doc est en ligne
**https://rooky378.github.io/proximity-chat-valorant/** : c'est ce lien qu'on envoie aux joueurs
(page joueur : `.../guide/installation/joueur/`).

- Le dépôt GitHub public `rooky378/proximity-chat-valorant` ne contient **que la doc compilée**.
  Ni ton code, ni tes captures, ni ces notes.
- Ton nom d'utilisateur Windows a été retiré des exemples (`C:\Users\TonNom\Desktop\...`).
- Pour mettre à jour la doc en ligne après une modification : `cd docs` puis `.\publier.ps1`.
- `npm run dev` marche toujours en local (le sous-dossier n'est utilisé que pour la version en ligne).

## Kit joueur
`python faire_kit_joueur.py` fabrique `kit_joueur.zip` (18 fichiers, environ 40 Ko) : juste ce qu'il
faut aux joueurs. À envoyer par Discord ou clé USB, et à refaire après chaque mise à jour.

## Grande carte : 5 captures à 2 joueurs, morts automatiques
Tes 5 nouvelles captures (luno rouge, Luxryc cyan ; un mort sur la 3e) sont dans
`tests/captures/breeze_2joueurs_*.webp` et servent de tests.

- **Joueurs collés, joueur suivi (anneau jaune), carte transparente** : tous trouvés avec la
  bonne couleur. La pointe de ton icône garde la couleur d'équipe, le jaune compte en dernier.
- **Cercles du décor** (Mid Pillar, site B) : rejetés grâce à leur anneau blanc.
- **Le jeu vu à travers la carte** (mains, arme) : rejeté s'il n'y a pas de sol gris autour.
- **Porteur du spike** : deuxième recherche autour de l'icône du spike.
- **Morts** : `detecter_morts()` trouve la croix bleue/rouge. Dans `observateur.py --grande-carte`,
  une croix près de l'endroit où un joueur vient de disparaître le met **mort** tout seul
  (message dans le panneau). Ranimé à la main, la même croix ne le retue pas.
- Bilan à taille réelle : tous les joueurs trouvés, 1 fausse icône sur les 5 captures.
  Sous 600 px de large, des icônes sont manquées : **mets la carte à au moins 600 px**.

**117 tests**, tous verts.

(Correction : toutes ces captures sont en **mode observateur**, pas en vue joueur. L'anneau
jaune est celui du joueur que l'observateur suit. La vérification en observateur est donc faite.)

## Salon vocal dans le navigateur (plus besoin de Mumble chez les joueurs)
`proximite/salon_vocal.py` : l'observateur (et le simulateur) sert une page sur le port 8090.
Le joueur ouvre le lien, choisit son nom, autorise le micro. La voix va d'un navigateur à
l'autre (WebRTC) ; chaque navigateur règle le volume (2 m -> 6 m) et la gauche/droite.

- `--internet` : ouvre la page sur Internet avec Tailscale Funnel (lien https stable).
  À activer une fois sur le compte Tailscale (lien affiché la première fois).
- Vérifié dans le navigateur avec deux onglets (son de test `#bip`) : connexion, son à 1,2 m,
  moitié à 4 m, rien à 8 m, rien quand le joueur est mort, oreille droite plus forte quand
  l'autre est à droite, départ et retour après rechargement.
- Pas encore testé : entre deux vrais PC sur Internet (Funnel pas encore activé).
- Limites : une dizaine de joueurs ; réseaux très fermés (école, entreprise) parfois bloqués.

**130 tests**, tous verts.

## Réglages du son (4 décembre 2026)

- Panneau, bloc « Son de proximité » : portée, plein volume jusqu'à, courbe (douce / lineaire /
  forte), morts_entre_eux, morts_ecoutent. Commande `{"action": "son", ...}` validée par
  `verifier_son()` (controle.py), envoyée aux navigateurs avec chaque message de positions.
- Page joueur : le micro passe par Web Audio (volume -> porte -> MediaStreamDestination), donc
  changer de micro ne renégocie rien. Modes toujours / voix (seuil en dB) / touche. Alerte si
  aucun son pendant 5 s. Volume par joueur (gain « perso »). Réglages dans localStorage.
- Le volume selon la distance est calculé en JS (le PannerNode ne sert plus qu'à la direction).
- Limite : les touches ne marchent que si l'onglet est devant (expliqué sur la page et la doc).
- Vérifié dans le navigateur (simulateur, ports 8181/8191, `#bip`). **138 tests**, tous verts.

## Qualité de la voix (4 décembre 2026)

- Retour du test réel : voix « compressée ». Corrigé : Opus à 96 kbit/s (fmtp maxaveragebitrate
  ajouté aux descriptions envoyées + maxBitrate côté envoi), FEC, panoramique equalpower au lieu
  de HRTF, autoGainControl coupé par défaut, porte avec 60 ms d'avance (DelayNode).
- Cases « Qualité du son » : anti-écho, anti-bruit, volume auto, tous décochés par défaut (test
  réel : c'étaient eux qui abîmaient la voix). Réglages enregistrés : version 2, les anciens
  réglages sont remis à décoché une fois. Débit / pertes reçus affichés.
- Vérifié entre deux onglets : 96 kbit/s reçus, 0 % de pertes.

## Direction du regard (4 décembre 2026)

- grande_carte.direction_regard() : pixels clairs de la couleur d'équipe juste autour du cercle
  (r+1,5 à 1,75 r) = la pointe de l'icône ; moyenne des directions, refus si < 4 pixels ou
  concentration < 0,7. Juste sur les 7 icônes visibles des captures (écart < 25°), None pour
  l'icône cachée.
- Suivi garde la dernière direction ; salon_vocal envoie "directions" ; la page tourne
  l'auditeur (forward = sin a, -cos a). Case « Son à gauche / à droite ». Simulateur : chacun
  regarde là où il marche. Pas fait pour Mumble.
- Panneau : bouton ✕ (action "supprimer"). **143 tests**.

## Suivi fiable (5 décembre 2026)

- Retour du test réel : directions fausses quand les joueurs sont collés, noms échangés,
  joueurs inexistants, positions illogiques. Causes : rayon de recherche qui grandissait sans
  limite (saut sur une fausse icône), joueur retiré au bout de 2 s, aucun moyen de distinguer
  deux coéquipiers qui se croisent.
- suivi.py réécrit : position prévue (vitesse), meilleure attribution d'ensemble (par groupes),
  rayon limité (25 % de carte), confirmation sur 2 captures pour un joueur perdu, « caché sous
  un autre » (suit l'icône avec son décalage), élan puis arrêt, oubli après 10 s.
- **Portrait de l'agent** (grande_carte.empreinte_portrait, histogramme HSV 12x3x3) : même
  agent 0,21-0,47, autres 0,66+ sur les captures. Refus au-delà de 0,6, retrouvé partout
  (nouvelle manche) en dessous de 0,45. C'est ce qui règle les échanges de noms.
- Direction : pixels des icônes voisines ignorés, exigence plus haute si collées, lissage et
  demi-tour confirmé sur 2 captures.
- Partie simulée (tests/test_suivi_partie.py) : 6 joueurs, bien placés 97,6 % (ancien 73,9 %).
  **149 tests**.

## Zone de la grande carte (5 décembre 2026)

- Les faux joueurs venaient du jeu vu à travers la carte transparente (fleurs roses près de l'arme...).
- grande_carte.zone_carte(modele) : ModeleSol de la grande carte (fréquence de gris >= 0,5),
  ouverture 3, fermeture ellipse 4,2 % de la largeur, contours externes remplis (> 1 %),
  dilatation 3,4 %. None avant 20 captures. detecter_cercles(..., zone=) jette les centres hors zone.
- observateur : ModeleSol séparé (data/maps/<map>/zone_grande_carte.npz), zone recalculée toutes
  les 20 captures, sauvé toutes les 30 s et à l'arrêt.
- Mesuré : 939 captures live, 60 avec fantôme -> 0, aucune vraie icône perdue (zone apprise sur 40 images).
- Son mono : panner retiré de la page. **158 tests**.

## Joueurs dans les cônes (5 décembre 2026)

- Cause : _sol_autour = 0 dans un cône (sol turquoise clair, teinte 83, sat 55-95, V 185-250 ;
  rouge : teinte 0, sat 100, V 195). Hough trouvait bien le cercle.
- masque_cone() compte comme sol (teintes 75-95 / 0-3 / 170-180, sat 30-125, V >= 170 ; mur
  orangé du jeu teinte 5 sat 147 V 155 refusé). SolGrandeCarte (ModeleSol gris | cône) pour la
  zone, sinon le spawn sortait de la carte. Fichier renommé zone_grande_carte_v2.npz.
- Essai raté : exclure le cône des pixels vifs de l'anneau -> perd les icônes cyan (leur pointe
  a la couleur du cône). Reste : 1 fausse icône (lettres dans un cône rouge) sur les captures de
  test ; 0 sur 104 images live, 208/208 vraies icônes. **159 tests**.

## 8 joueurs et sécurités (5 décembre 2026)

- Observateur : chaque capture dans try/except -> Erreurs (affiche une fois avec la trace, puis
  « répétée N fois » toutes les 100, « ça remarche »). Grande carte : plus de image_complete inutile.
  Sauvegarde du modèle : protégée, pas de nouvel essai à chaque capture si elle rate.
- Controle.JOUEURS_MAX = 24. Salon : FILE_MAX 400 (file pleine = déconnecté, la page se reconnecte),
  POSITIONS_RETARD 20, socket timeout 20 s sur le flux, ARRIVEES_PAR_MINUTE 40, « salon plein »
  vérifié avant d'ajouter au panneau. --code (compare_digest ; /noms vide sans code ; lien ?code=).
- Page : debitEnvoi() 96k (<=3 pairs) / 64k (<=6) / 48k ; DynamicsCompressor (-6 dB, ratio 20) ;
  surveillerConnexions : 8 s pas connecté -> restartIce (initiateur), après 4 -> pair refait avec
  « neuf » (l'autre refait le sien). Liste triée (entendus puis distance), pas pendant un glisser.
- Test réel : 8 onglets (#bip) répartis sur 127.0.0.1 et localhost (Chrome : 6 connexions HTTP/1.1
  par hôte, les flux SSE les prennent toutes ; pas un souci pour les vrais joueurs en https/HTTP2).
  7 pairs connectés, 0 perte, 48 kbit/s. Suivi simulé : 8 joueurs 99,8 %, 10 : 99,9 %. **174 tests**.

## Échanges après contact (5 décembre 2026)

- Cause : POIDS_PORTRAIT 0,05 (le portrait ne départage presque pas) et filtre absolu 0,6 : deux
  agents qui se ressemblent (écart 0,37-0,48) passent, la position seule décide à la séparation.
- Suivi._remettre_les_noms : paires « en contact » (< 0,07 ou caché sous l'autre) dans les 40
  dernières captures, même couleur, toutes deux vues avec une icône nette (aucune autre détection
  à < 0,035). gain = (a/a + b/b) - (a/b + b/a) sur les portraits de référence ; > 0,12 trois
  captures de suite -> _echanger (positions, vitesses, etc.). suivi.echanges -> message observateur.
- Scénario « collés puis rebond » : échanges 1/20 et 5/20 -> 0. Ressemblance 0,7 (écart 0,27 =
  même agent) : impossible par le portrait. partie() 6 joueurs 0,957 -> 0,998 ; 12 : 0,958 -> 0,997.
  **177 tests**.

## Code du salon dans le panneau (5 décembre 2026)

- Controle : code / lien_salon dans instantane() (donc dans /etat du panneau), action "code"
  (nouveau | choisir + code [A-Za-z0-9_-]{4,32} | aucun), retenu dans config/salon.json
  (FICHIER_SALON, ignoré par git). definir_code() pour --code. SalonVocal.code = propriété lue
  dans le contrôle (change à chaud). ouvrir_salon remplit controle.lien_salon.
- Exclusion : diffuser() retire (message "exclu", la page ne se reconnecte pas) les participants
  dont le nom n'est plus dans le panneau depuis GRACE_AJOUT = 5 s (le temps que l'ajout passe).
  Piège : time.monotonic() avance par ~16 ms sous Windows -> comparer avec >=.
- Code actuel transféré dans config/salon.json ; --code retiré des scripts de lancement. **190 tests**.

## Chasse aux bugs (5 décembre 2026)

- Salon : Participant.jeton (secret, renvoyé seulement à /rejoindre) ; /flux?jeton=, /signal et
  /quitter {jeton} -> id_du_jeton(). L'id reste public (arrivee/depart).
- http_outils.lire_json : corps toujours lu (sinon désynchro keep-alive), Content-Length < 0 ou
  > max -> 413 + fermeture, Transfer-Encoding -> 411, type exact application/json, RecursionError.
  hote_local : le panneau refuse un Host qui n'est ni localhost ni une IP (DNS rebinding). timeout 30.
- Page : relance micro (ctx fermé si getUserMedia refusé, 2e essai sur `micro`), vieux EventSource
  ignoré, code changé pendant la reconnexion -> arrêt, fermerPair déconnecte la source + avantStats.
- Controle.traiter ignore etat/attribuer d'un joueur supprimé. Mumble : position_loin(nom) unique
  par joueur (crc32), est_loin(y <= -5000).
- Suivi : equipe() (jaune = neutre), élagage de meilleure_attribution (7 joueurs/10 icônes : 7 ms).
  Grande carte : detecter_cercles sans les couleurs de la petite minimap. **198 tests**.

## Relais TURN et objets posés (5 décembre 2026)

- relais.py : config/turn.json (gitignoré) -> {"cloudflare": {key_id, api_token}} (POST
  rtc.live.cloudflare.com/v1/turn/keys/<id>/credentials/generate-ice-servers, ttl 24 h, cache 12 h,
  1 essai/min après échec ; anciens et nouveaux formats de réponse) ou {"urls", "username",
  "credential"} fixes. /rejoindre renvoie "ice" ; la page fait ICE.concat(iceRelais) et affiche
  « (par le relais) » via getStats (candidat relay). Pas testé avec un vrai TURN (pas d'identifiants).
- Icônes d'objets : expérience (pictogrammes dessinés sur vraie capture) : tourelle/caméra/flèche
  passent detecter_cercles, écart portrait 0,71-0,92 (> 0,6 donc rejetés par le suivi). Platitude
  k-means portrait ~20 vs pictogrammes 0,5-18,7 : marge trop faible, pas de filtre dur (KAY/O...).
- Suivi.objets : icône sans nom immobile (OBJET_PRES 0,012) 8 captures = objet ; un joueur perdu
  (absences > 1) ne la prend que si reconnu (< PORTRAIT_SUR). attribuer() efface l'objet ; 50 max,
  oubli 8 captures. Panneau : pas de « ? » sur les objets. **209 tests**.

## Rôles secrets (5 décembre 2026)

- Controle : lire_roles(texte, autres, nombre) (« X x2 » / « 2 X »), action "roles" traitée tout de
  suite dans envoyer (tirer / reveler / effacer), _roles privé, instantane()["roles"] = tirage,
  nombre, composition (TRIÉE : l'ordre du tirage trahissait le rôle du 1er joueur), joueurs,
  reveles. role_de(nom), ecouter_roles(fn) -> SalonVocal._envoyer_roles (message "roles" par joueur).
- Salon : rejoindre renvoie le rôle si tirage ; /voir {jeton, cible} : rôle « voyante »
  (nom_normalise), DELAI_VOYANTE 300 s par (tirage, voyante), compté côté serveur.
- Page : roue canvas (rôles distincts répétés >= 8 segments), s'arrête sur le rôle donné par le
  serveur ; localStorage roue-vue / visions-<tirage> ; bouton flouter. **219 tests**.

## Version publique (9 décembre 2026)

Objectif : n'importe qui télécharge le logiciel, ouvre le site, et le chat marche (plus
d'observateur, plus de commandes). Réglage minimap retenu d'après les captures de l'utilisateur :
**rotation fixe, joueur NON centré, carte entière visible** (son icône bouge, la carte non).

- `logiciel/minimap.py` : coin de l'écran (zone_coin, bandes noires 16:10 gérées), normalisé à un
  jeu de 1080 px de haut ; calage de la minimap entière sur `logiciel/cartes/<carte>/sol.png`
  (moyenne de 3-6 captures, échelles 0,20-0,95, pas de rotation) ; contrôle « minimap affichée »
  (visibilite ≥ 0,55) ; icône = anneau jaune (gabarit signé, tous rayons 6-12 puis rayon verrouillé),
  centre cherché seulement sur le sol de la carte. 19/19 captures réelles, ~13 ms.
- `logiciel/position.py` MoteurIcone : ok / douteux / fige (3 s) / loin / cherche, saut > 7 m/s
  confirmé sur 2 captures, recalage si la minimap n'est plus à sa place 6 s.
- `logiciel/liaison.py` : WebSocket vers /api/salons/CODE/app?liaison=CODE6+CLE4, 4 positions/s.
- `logiciel/app.py` : fenêtre = page locale http://127.0.0.1:47811 dans Edge --app (fermer = quitter) ;
  /lier accepté seulement depuis ORIGINES_SITE (CORS + Private-Network), /api/* seulement avec
  l'en-tête X-Proximity-Chat et Host local. Config dans %APPDATA%\ProximityChat.
- `serveur/` : Cloudflare Worker + Durable Object Salon (hibernation WebSocket). Positions gardées
  dans le salon ; chaque navigateur reçoit seulement ses volumes + les états (absent / cherche / ok /
  douteux / fige / perdu / loin). Modes « tous » / « proximite » (créateur seulement). `npm test`.
- `site/public/` : design par une IA designer (sous-agent) ; `js/salon.js` = voix WebRTC portée de
  salon_vocal.py (signaux par le WebSocket du salon), liaison auto avec le logiciel toutes les 5 s.
- `installateur/construire.ps1` : PyInstaller (onedir, sans UPX) + Inno Setup 6 (sans admin) ->
  dist\ProximityChat-Setup.exe.
- À vérifier en vrai : couleur de l'anneau des coéquipiers (≠ jaune ?), mort / spectateur, menus,
  références des autres cartes (seule Breeze), touche « parler » inutilisable quand le jeu a le focus.
- Antivirus : `installateur/antivirus.py` (lancé par construire.ps1) : SHA-256, Microsoft Defender
  (MpCmdRun -ScanType 3, code 2 = menace), VirusTotal (recherche par empreinte, sinon envoi puis
  attente ; clé = VT_API_KEY ou installateur/.virustotal.key chiffré DPAPI par cle_virustotal.ps1,
  ignoré par git) -> site/public/securite.json. Page /verifier (js/verifier.js) : résultats + empreinte
  du fichier calculée dans le navigateur (crypto.subtle). Ligne #confiance-vt sur l'accueil.
- Liaison auto : le site envoie `auto: true` ; le logiciel répond 409 s'il sert un autre joueur dont
  la page est ouverte, ou si sa liaison a moins de 10 s (DELAI_PROTECTION). Le bouton « Relier
  automatiquement » force. Même code redonné = rien (pas de reconnexion).
