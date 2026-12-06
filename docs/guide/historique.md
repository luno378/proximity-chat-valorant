---
title: Historique des versions
permalink: /guide/historique/
---

::: timeline card

- Plus de nom sur l'icône d'un inconnu, joueur perdu toujours entendu
  time="7 décembre 2026" type=important

  **Nom sur l'icône d'un joueur hors salon** : avec les agents choisis, Luno (Skye) pouvait se retrouver une seconde sur le Sova d'en face. Maintenant un joueur ne prend jamais une icône qui ressemble nettement plus à un autre des 30 agents. Rejoué sur une vraie partie : mauvais nom sur une icône de 20 images à **0**, bon nom 99 %. **Joueur perdu** (pas mort) : avant, au bout de 10 s sans le revoir, on ne l'entendait plus du tout ; maintenant sa voix reste à sa dernière position pendant environ 1 minute, le temps qu'il soit retrouvé. 251 tests.

- Moins de fausses morts, agents qui se ressemblent, enregistrement
  time="6 décembre 2026" type=important

  **Fausses morts** : quand un joueur hors salon mourait là où l'un des vôtres venait de clignoter, c'est le vôtre qui passait mort. Maintenant il faut qu'il ne réapparaisse pas dans la seconde. **Agents qui se ressemblent** (Jett et Clove, Sova et Chamber…) : avec les agents choisis, une icône va au joueur dont l'agent lui ressemble le plus, jamais à un autre ; et un joueur n'est placé tout seul que si l'icône ressemble plus à son agent qu'aux 29 autres (ce qui permet d'être moins strict : Jett devrait être placé tout seul). **Option `--enregistrer`** pour rejouer une partie et corriger les bugs. 248 tests.

- Porteur du spike reconnu, noms remis sur la bonne icône
  time="6 décembre 2026" type=important

  Mesuré sur 2000 images d'une vraie partie. **Le spike** est dessiné sur le portrait de celui qui le porte : son agent n'était plus reconnu ; le spike est maintenant ignoré dans le portrait. **Noms collés à la mauvaise icône** (le spike posé par terre, un coéquipier) alors que la vraie est visible : avec les agents choisis dans le panneau, le nom est remis sur la bonne icône en moins d'une seconde (« X remis sur la bonne icône »). Bon nom sur la bonne icône : de 89 % à 98 % des images. 244 tests.

- Grande carte : les joueurs ne disparaissent plus
  time="5 décembre 2026" type=important

  Trouvé en enregistrant une vraie partie : la « zone de la carte » (pour ignorer le jeu vu à travers la carte transparente) était apprise sur toutes les captures, même carte fermée. Elle avait rétréci à **14 % de la carte** : les icônes en dehors (le spawn, par exemple) étaient jetées. Elle vient maintenant de l'image de référence de la calibration et ne bouge plus. Aussi : une icône posée sur un cône de vision turquoise était parfois lue de la mauvaise couleur, et le joueur clignotait ; il faut maintenant voir l'autre couleur 3 fois de suite pour changer d'équipe. 240 tests.

- Agents : « Luno joue Skye »
  time="5 décembre 2026" type=important

  Nouveau bloc **Agents** dans le panneau : on choisit l'agent de chaque joueur, et le programme reconnaît l'icône de l'agent sur la carte (icônes officielles des 30 agents, testé sur une vraie partie : Skye et Gekko reconnus nettement parmi tous). Bien plus fiable quand les joueurs sont regroupés ; un mauvais clic ne brouille plus la référence ; les joueurs pas encore placés sont placés tout seuls. 238 tests.

- Repérage : morts, nouvelles manches, changements d'équipe
  time="5 décembre 2026" type=important

  Corrigé après une partie test à 4. **Un joueur mort** ne prend plus l'icône d'un coéquipier qui passe à côté. **Un joueur perdu** (nouvelle manche, téléporté au spawn, mi-temps et changement d'équipe) est retrouvé **n'importe où sur la carte** grâce au portrait de son agent, sans le replacer à la main. **La croix** va au joueur disparu à cet endroit depuis moins de 3 s (là où on l'a vu en dernier), et quand sa croix disparaît (nouvelle manche), il repasse **vivant** tout seul. Replacer un joueur sur une icône n'efface plus celui qui y était : il est retrouvé ailleurs. 228 tests.

- Rôles : combien de chaque
  time="5 décembre 2026"

  Dans le bloc Rôles secrets, chaque rôle a son compteur **− / +** (combien de Loups-Garous, de Villageois…), on peut ajouter ou enlever des rôles, et le panneau fait le compte avec le nombre de joueurs avant le tirage.

- Valorant lancé après le programme : plus de souci
  time="5 décembre 2026"

  Si l'observateur démarre avant le jeu, il attend la fenêtre de Valorant et la capture dès qu'elle s'ouvre. Avant, il capturait l'écran entier pour toute la partie (bureau, navigateur…) et il fallait le relancer.

- Rôles secrets avec roue, et la Voyante
  time="5 décembre 2026" type=important

  Dans le panneau, bloc **Rôles secrets** : colle la liste des rôles (Infect Père des Loups, Loup-Garou, Voyante, Assassin, les autres Villageois), appuie sur **Go**. Chaque joueur voit une roue qui s'arrête sur son rôle ; l'organisateur ne voit pas qui a quoi. La **Voyante** peut découvrir le rôle d'un joueur toutes les 5 minutes. Révéler à tous en fin de partie. 219 tests.

- Relais pour la 4G, objets posés ignorés
  time="5 décembre 2026" type=important

  **Relais (TURN)** facultatif pour les joueurs dont la connexion bloque la voix directe (partage 4G/5G, certaines box) : un fichier `config/turn.json` (Cloudflare gratuit, ou un autre service), et ces joueurs passent par le relais tout seuls. **Tourelles, caméras, pièges, drones** : leurs icônes ne prennent jamais le nom d'un joueur ; une icône sans nom immobile est retenue comme objet et n'a plus de « ? » sur le panneau. Testé sur une vraie capture avec 7 objets dessinés autour du joueur. 209 tests.

- Code retenu visible sur la page des joueurs
  time="5 décembre 2026"

  Quand le navigateur a gardé le code du salon, la page l'indique (« code retenu par ce navigateur ») avec un bouton **Oublier le code** : pratique sur un ordinateur partagé, ou pour vérifier ce que voit quelqu'un sans le code.

- Chasse aux bugs : salon, panneau, suivi
  time="5 décembre 2026"

  Chaque joueur du salon a maintenant un jeton secret : impossible de parler ou de partir à la place d'un autre. Le panneau refuse les pages web piégées (faux nom de site) et les requêtes mal formées ne bloquent plus rien. Si le micro est refusé au premier essai, le deuxième essai marche. Les joueurs « loin » ne s'entendent plus entre eux dans Mumble. Le jaune (spike) ne change plus l'équipe d'un joueur, et l'attribution avec 7 joueurs collés passe de ~0,8 s à quelques millisecondes. Curseurs de portée du panneau jusqu'à 60 m. 198 tests.

- Code du salon dans le panneau
  time="5 décembre 2026"

  Bloc **Salon vocal** : lien à copier (avec le code dedans), Nouveau code, Choisir, Enlever le code, bandeau protégé / ouvert. Le code est retenu d'une partie à l'autre. Un joueur supprimé avec ✕ est sorti du salon vocal. 190 tests.

- Plus de joueurs échangés après s'être collés
  time="5 décembre 2026" type=important

  Quand deux coéquipiers se collent puis se séparent, le programme pouvait échanger leurs noms (Clove devenait Skye). Maintenant, une fois les icônes séparées, il compare les portraits dans les deux sens et remet les bons noms. En simulation : 0 échange restant (avant : jusqu'à 5 sur 20), et parties à 6 et 12 joueurs justes à 99,7 % (avant 95,8 %). 177 tests.

- Prêt pour 8 joueurs et plus, plus de sécurités
  time="5 décembre 2026" type=important

  Testé à 8 dans le salon (chacun relié aux 7 autres, 0 perte). Le débit de chaque voix s'adapte au nombre de joueurs, un limiteur évite que le son sature quand tout le monde parle, et les connexions coupées se relancent toutes seules. Code de salon optionnel (`--code`), limites contre le remplissage du salon, et un navigateur figé ne bloque plus rien. L'observateur ne s'arrête plus sur une erreur imprévue. Panneau : liste des joueurs remontée, compteur, bouton « Nouvelle manche ». 174 tests.

- Joueurs dans un cône de vision retrouvés
  time="5 décembre 2026" type=important

  Dans un cône de vision ou sur le spawn, le sol est turquoise (ou rose) au lieu de gris : le programme croyait que le joueur était hors de la carte et le perdait. Le sol teinté compte maintenant comme du sol. Vérifié en partie : les 2 joueurs restés au spawn sont trouvés à chaque capture. 159 tests.

- Plus de faux joueurs à cause du jeu vu à travers la carte
  time="5 décembre 2026" type=important

  L'observateur apprend où est la grande carte (le sol gris) et ignore les icônes en dehors : sur 939 captures enregistrées en vraie partie, 60 avaient un faux joueur (traits de vision et décor vus à travers la carte transparente), 0 après. Son de proximité en mono (plus de gauche / droite). 158 tests.

- Suivi des joueurs bien plus fiable
  time="5 décembre 2026" type=important

  Le programme reconnaît chaque joueur au **portrait de son agent** : plus d'échange de noms quand deux joueurs se croisent ou se collent, et il retrouve un joueur après une nouvelle manche. Un joueur qu'on ne voit plus continue sur sa lancée puis reste « pas loin » (10 s) au lieu de disparaître ; caché sous un coéquipier, il le suit. Plus de saut sur une fausse icône au bout de la carte. Direction du regard plus stable. Sur une partie simulée à 6 joueurs : bien placés 98 % du temps au lieu de 74 %. 149 tests.

- Gauche / droite selon où on regarde
  time="4 décembre 2026" type=important

  La pointe de chaque icône de la grande carte donne la direction du regard : le son tourne avec le joueur (un joueur à ta droite dans le jeu s'entend à droite). Case pour couper le gauche/droite. Bouton ✕ pour supprimer un joueur dans le panneau. 143 tests.

- Meilleure qualité de voix
  time="4 décembre 2026" type=success

  Voix envoyée à 96 kbit/s au lieu d'environ 32, avec correction des paquets perdus. Gauche/droite sans filtre HRTF (qui étouffait la voix). Anti-écho, anti-bruit et volume automatique du navigateur **décochés par défaut** (ils abîmaient la voix), à cocher au besoin. Le micro « Quand je parle » s'ouvre avant le début du mot. La page affiche le débit et les pertes reçus.

- Réglages du son
  time="4 décembre 2026" type=important

  Panneau : **portée**, distance de plein volume, courbe (doucement / régulier / vite), les morts s'entendent entre eux ou écoutent les vivants. Page joueur : **choix du micro** et du casque, alerte si le micro n'envoie aucun son, volume du micro, **activation à la voix** (sensibilité) ou **talkie** (touche), touche pour couper, volume par joueur, réglages gardés. 138 tests.

- Salon vocal dans le navigateur
  time="4 décembre 2026" type=important

  Les joueurs n'installent plus rien : un lien (Tailscale Funnel), leur nom, le micro. Volume selon la distance et gauche/droite dans le navigateur, morts et modes respectés. `--internet` pour l'observateur. 130 tests.

- Jouer chacun chez soi avec Tailscale
  time="4 décembre 2026" type=success

  `INSTALLER_JOUEUR.bat` propose d'installer Tailscale pour les joueurs qui ne sont pas chez l'observateur. Guide pas à pas côté observateur. 120 tests.

- Grande carte : morts automatiques et spike
  time="4 décembre 2026" type=success

  Réglage sur 5 nouvelles captures à 2 joueurs : la croix d'un joueur mort le met **mort** tout seul, le porteur du spike est trouvé, les cercles du décor et le jeu vu à travers la carte sont ignorés. 117 tests.

- Installation joueur en deux double-clics
  time="4 décembre 2026 (nuit)" type=success

  `INSTALLER_JOUEUR.bat` installe et règle Mumble (Link, audio positionnel) et retient le nom et l'adresse ; `LANCER_JOUEUR.bat` ouvre Mumble déjà connecté et lance `joueur.py`. Page joueur réécrite. 106 tests.

- Mode grande carte
  time="4 décembre 2026 (nuit)" type=important

  `--grande-carte` : l'observateur peut lire la carte ouverte avec M (détection par cercles). 90 tests.

- Documentation et vérification de Mumble
  time="4 décembre 2026 (soir)" type=important

  Cette documentation. `joueur.py` vérifie que Mumble est lancé et le panneau l'affiche pour chaque joueur. 84 tests.

- Panneau de contrôle, modes de jeu, orientation
  time="4 décembre 2026 (après-midi)" type=success

  Page web pour piloter la partie, modes Proximité / Tout le monde / Silence, Mort / Ranimer, simulateur relié au panneau, option `--orientation`. 78 tests.

- Chasse aux bugs
  time="4 décembre 2026" type=warning

  9 problèmes réels corrigés : fichiers lus pendant leur écriture, port déjà pris, joueur bloqué qui gelait tout le monde, noms écrits différemment…

- Passage à Mumble
  time="4 décembre 2026"

  Abandon de l'idée du bot Discord (impossible de régler le volume par joueur). `joueur.py` donne la position à Mumble avec le plugin Link. Simulateur pour tester sans Valorant.

- Détection des joueurs
  time="4 décembre 2026"

  Modèle du sol, anneaux de couleur, suivi des joueurs, gestion de la minimap qui tourne.

- Calibration de la minimap
  time="Début du projet"

  Capture de l'écran et repérage de la minimap.

:::
