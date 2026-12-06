---
title: Côté observateur
permalink: /guide/installation/observateur/
---

Une seule personne fait l'observateur (l'organisateur) : elle rejoint la partie personnalisée **en mode observateur** et lance `observateur.py`.

::: tip En bref
Première installation ? Suis **[Installer (organisateur)](./organisateur/)**, pas à pas. Pour lancer une partie : [Démarrage rapide](../demarrage-rapide/). Cette page-ci donne tous les détails.
:::

## Installation

::: steps

1. **Ouvrir un terminal dans le dossier du projet**

   ```powershell
   cd "C:\Users\TonNom\Desktop\chat proximité valorant"
   ```

   Toutes les commandes ci-dessous se lancent **depuis ce dossier**. Depuis un autre (par exemple `docs`), Python répond `can't open file 'calibrer.py'`.

2. **Installer les paquets**

   L'observateur a besoin de `mss` (capture d'écran), `opencv-python` et `numpy` (lecture de l'image). Deux façons, au choix :

   ::: tabs
   @tab Dans Python directement (le plus simple)
   ```powershell
   python -m pip install -r requirements.txt
   ```
   Ensuite, les commandes s'écrivent `python calibrer.py …`.

   @tab Dans un .venv (projet isolé)
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
   Ensuite, remplace **`python`** par **`.\.venv\Scripts\python.exe`** dans toutes les commandes :
   ```powershell
   .\.venv\Scripts\python.exe calibrer.py --map breeze
   ```
   :::

   ::: warning « No module named 'cv2' »
   Les paquets ne sont pas installés dans le Python que tu lances. Si tu as un `.venv`, c'est que tu as tapé `python` au lieu de `.\.venv\Scripts\python.exe`.
   :::

3. **Calibrer la minimap, une fois par map**

   Lance la calibration avec Valorant ouvert sur la map (la capture est prise après 5 secondes) :

   ```powershell
   python calibrer.py --map ascent
   ```

   Ou sur une capture d'écran :

   ```powershell
   python calibrer.py --map ascent --image data/screenshots/ascent.png
   ```

   Dans la fenêtre : **trace un rectangle** autour de la minimap, puis **Entrée**.

4. **Vérifier**

   ```powershell
   python tester_capture.py --map ascent
   ```

   La minimap doit être retrouvée avec un **score proche de 1**.

:::

## Pendant la partie

```powershell
python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David
```

Puis ouvre le **[panneau de contrôle](../utilisation/panneau/)** : **http://127.0.0.1:8080**.

::: warning Pare-feu Windows
Au premier lancement, Windows demande d'autoriser Python sur le réseau : accepte pour les **réseaux privés**. Sinon, les joueurs ne pourront pas se connecter.
:::

## Le lien pour les joueurs (salon vocal) <Badge type="tip" text="nouveau" />

Les joueurs n'ont **rien à installer** : ils ouvrent un lien, choisissent leur nom et autorisent le micro. La voix va directement d'un navigateur à l'autre ; ton PC sert la page et envoie les positions. Il faut **Tailscale** sur ton PC (gratuit), pour donner à la page une adresse https sur Internet (sans https, les navigateurs refusent le micro).

::: steps

1. **Installe et connecte Tailscale (une fois)**

   ```powershell
   winget install --id Tailscale.Tailscale -e
   ```

   Puis icône Tailscale près de l'horloge → **Log in**.

2. **Lance l'observateur avec `--internet`**

   ```powershell
   python observateur.py --map breeze --joueurs Alice,Bob,Chloe --grande-carte --internet
   ```

   La première fois, Tailscale affiche un lien **« Funnel is not enabled »** : ouvre-le, active **Funnel**, puis relance la commande.

3. **Envoie le lien aux joueurs**

   La console affiche `Salon vocal sur Internet : https://ton-pc.xxxx.ts.net/`. C'est ce lien que tu leur envoies (Discord…). Il reste le même d'une partie à l'autre.

:::

::: tip Conseillé : un code pour le salon
Le lien est public : quelqu'un qui le trouve pourrait entrer et vous écouter. Dans le panneau, bloc **Salon vocal** :

- **Mettre un code** (ou **Nouveau code**) tire un code au hasard ; **Choisir…** pour le tien ;
- **Copier le lien** : le lien copié **contient le code** (`https://…ts.net/?code=…`). Envoie-le, les joueurs n'ont rien à taper (leur page retient le code) ;
- le bandeau dit si le salon est **🔒 protégé** ou **⚠️ ouvert à tous**.

Le code est retenu pour les parties suivantes. Sans le code, la page n'affiche même pas la liste des noms. Quelqu'un entré sans y être invité : **✕** à côté de son nom (il est sorti du salon) puis **Nouveau code**, et envoie le nouveau lien à tes joueurs.

(Avec `--code mot` au lancement, ce code remplace celui retenu.)
:::

::: info À savoir
- Le **panneau de contrôle** reste privé : seul le salon vocal est sur Internet.
- Un joueur qui rejoint avec un nom inconnu est **ajouté** au panneau : place-le d'un clic.
- Mort, modes *Tout le monde* et *Silence* : comme avec Mumble.
- Avec `--grande-carte`, le programme **apprend où est la carte** pendant la première minute (20 captures) : la grande carte est transparente, et le jeu vu à travers (fleurs, arme, décor) faisait parfois apparaître de faux joueurs. Ensuite, tout ce qui est hors de la carte est ignoré. Les joueurs dans un cône de vision ou sur le spawn (sol turquoise ou rose au lieu de gris) sont bien trouvés. Ce qui est appris est gardé pour les parties suivantes (`data/maps/<map>/zone_grande_carte_v2.npz`) ; supprime ce fichier si tu changes de résolution ou de calibration.
- Avec `--grande-carte`, le programme reconnaît chaque joueur au **portrait de son agent** : place chaque joueur **une fois** en début de partie, il le retrouve ensuite tout seul, même après une nouvelle manche. Sur la carte du panneau, un nom suivi de **?** (en gris) = joueur pas vu en ce moment, gardé à sa position estimée ; un **?** seul = icône à qui personne n'est attribué (joueur pas encore placé, ou fausse icône).
- Deux coéquipiers **collés** puis séparés peuvent être échangés un instant (Clove devient Skye) : dès que leurs icônes sont de nouveau nettes, le programme compare les portraits et **remet les noms à l'endroit** en moins d'une seconde. La console et le panneau l'affichent : `Clove et Skye : noms remis à l'endroit`.
- La **portée**, la façon dont le son baisse et ce qu'entendent les morts se règlent dans le panneau, bloc **[Son de proximité](../utilisation/panneau/#son-de-proximite)**. Chaque joueur règle lui-même son micro, ses touches et le volume de chacun.
- Prévu pour **8 joueurs et plus** (testé à 8 : chacun relié aux 7 autres, 0 perte). Chaque PC envoie une copie de sa voix à chaque joueur : à partir de 7 joueurs, chaque copie passe à 48 kbit/s (toujours très clair) pour ne pas saturer la connexion. Il faut environ 0,5 Mbit/s d'envoi par joueur à 8, 0,8 Mbit/s à 16.
- Limites de sécurité : **16** joueurs dans le salon, **24** dans la liste du panneau, 40 connexions par minute au plus.
- Si l'observateur rencontre une erreur imprévue pendant une capture, il l'affiche **une fois** (`ERREUR (le programme continue)`) et continue : la partie ne s'arrête pas. Envoie-moi ce message s'il apparaît.
- Pour essayer seul : `python simulateur.py --joueurs Alice,Bob`, puis ouvre `http://127.0.0.1:8090/#bip` dans deux onglets (`#bip` remplace le micro par un son).
- **Objets posés** (tourelle, caméra, piège, drone…) : leur icône ressemble parfois à celle d'un joueur. Le programme ne leur donne jamais le nom d'un joueur (le portrait ne correspond pas), et une icône **sans nom qui ne bouge pas** depuis 2 secondes est retenue comme objet : un joueur perdu ne la reprend que si son portrait est vraiment reconnu. Les objets n'ont pas de **?** sur la carte du panneau.
:::

### Un joueur n'entend personne : le relais (TURN)

Les voix vont **directement** d'un navigateur à l'autre. Certaines connexions l'empêchent : **partage de connexion 4G/5G**, certaines box, réseaux d'école ou d'entreprise. Ce joueur voit « 0 joueur(s) relié(s) ». La solution : un **serveur relais**. Le navigateur essaie toujours le direct d'abord, et passe par le relais seulement s'il le faut ; les joueurs n'ont rien à faire.

**Avec Cloudflare** (gratuit jusqu'à 1000 Go par mois, largement assez) :

1. Crée un compte sur [dash.cloudflare.com](https://dash.cloudflare.com) (gratuit).
2. Menu **Realtime** → **TURN Server** → **Create** : note le **Turn Token ID** et l'**API Token**.
3. Crée le fichier `config/turn.json` dans le dossier du programme :

   ```json
   {"cloudflare": {"key_id": "le Turn Token ID", "api_token": "l'API Token"}}
   ```

4. Relance l'observateur : la console affiche `Relais (TURN) du salon vocal : Cloudflare`.

Le programme demande à Cloudflare des identifiants **temporaires** (24 h) pour chaque joueur : l'API Token ne quitte jamais ton PC. Ce fichier n'est jamais envoyé sur GitHub.

**Avec un autre service** (metered.ca, ton propre serveur coturn…) :

```json
{"urls": ["turn:serveur.exemple.com:3478", "turns:serveur.exemple.com:443?transport=tcp"],
 "username": "identifiant", "credential": "mot de passe"}
```

Ici, l'identifiant et le mot de passe sont envoyés aux joueurs qui entrent dans le salon (avec le code).

Pour vérifier : sur la page du joueur, la ligne de qualité affiche **(par le relais)** à côté des joueurs reliés par le relais. Sans fichier `config/turn.json`, rien ne change (voix en direct seulement). Un fichier mal écrit est ignoré, avec un message dans la console.

## Mode grande carte (touche M) <Badge type="tip" text="nouveau" />

Au lieu de la petite minimap, l'observateur peut laisser la **grande carte ouverte** (touche **M**) : les icônes sont plus grosses et la carte ne tourne jamais.

::: steps

1. **Calibrer sur la grande carte**

   Ouvre la carte avec **M**, puis lance la calibration et trace le rectangle autour de **la carte entière** :

   ```powershell
   python calibrer.py --map breeze
   ```

2. **Vérifier la détection**

   ```powershell
   python tester_detection.py --map breeze --grande-carte
   ```

   Chaque joueur doit être entouré, et rien d'autre (ni les portes rouges, ni les cercles du décor). Les joueurs morts apparaissent avec un carré **MORT** sur leur croix.

3. **Lancer avec `--grande-carte`**

   ```powershell
   python observateur.py --map breeze --joueurs Alice,Bob,Chloe,David --grande-carte
   ```

:::

::: warning À savoir
- La carte doit faire **au moins 600 pixels de large** à l'écran (plus petite, les icônes et les croix sont trop petites).
- **Morts automatiques** : quand une croix apparaît là où un joueur vient de disparaître, et qu'il ne réapparaît pas dans la seconde, il passe **mort** tout seul (message dans le panneau). S'il réapparaît, c'était la croix de quelqu'un d'autre (un joueur hors salon). Tu peux toujours le **ranimer** à la main : la même croix ne le retuera pas. À la manche suivante, les croix disparaissent et tout repart.
- Le porteur du **spike** est trouvé même si l'icône du spike cache une partie de son cercle.
- Si M doit être **maintenue** dans tes réglages, passe-la en mode « bascule » (appuyer une fois pour ouvrir).
- Réglé sur de vraies captures en mode observateur (Breeze). Sur une autre map, vérifie d'abord avec `tester_detection.py`.
:::

::: tip Un bug de repérage ? Enregistre la partie
Ajoute `--enregistrer` : la carte (telle que capturée) et ce que le programme en a fait sont gardés dans `data/enregistrements/<date-heure>/`, seulement quand la carte est ouverte. Ça permet de rejouer la partie pour trouver et corriger le bug. Rien n'est envoyé nulle part ; les 3 dernières parties sont gardées (environ 1 Go par heure de carte ouverte), les plus anciennes sont effacées.
:::

::: info La minimap tourne ?
Ajoute `--rotation`. L'angle est retrouvé automatiquement, mais c'est plus lent. Le plus simple reste de mettre la minimap en orientation fixe dans Valorant. → [Lire la minimap](../fonctionnement/minimap/)
:::

## Préparer les joueurs

Les joueurs n'ont presque rien à faire si tu leur envoies les bonnes choses.

::: steps

1. **Le kit joueur**

   ```powershell
   .\.venv\Scripts\python.exe faire_kit_joueur.py
   ```

   Ça fabrique **`kit_joueur.zip`** (environ 40 Ko) avec juste ce qu'il faut aux joueurs : pas ton `.venv`, ni tes captures. Envoie-le par Discord, clé USB… Refais-le après chaque mise à jour du projet.

2. **Ton adresse**

   ```powershell
   ipconfig
   ```

   Ligne **« Adresse IPv4 »** (par exemple `192.168.1.20`).

3. **Le nom de chacun**, exactement comme dans `--joueurs`.

4. **Le lien vers la page [Côté joueur](./joueur/)** : tout y est expliqué pas à pas. Le fichier `LISEZ-MOI_JOUEUR.txt` du dossier en est un résumé, pour ceux qui n'ont pas la doc.

:::

::: warning Ton Wi-Fi doit être en profil « Privé »
En profil **Public**, Windows bloque les connexions des autres PC, même si tu as accepté le pare-feu. *Paramètres > Réseau et Internet > Wi-Fi > (ton réseau) > Type de profil réseau : **Privé***.
:::

## Joueurs sur d'autres réseaux

Les joueurs doivent joindre ton PC : le serveur Mumble (port **64738**) et `observateur.py` (port **47800**). Chez toi, la box et Windows bloquent ça. Le plus simple : **Tailscale**, un réseau privé gratuit entre vos PC, sans rien ouvrir sur la box.

::: steps

1. **Installe Tailscale sur ton PC**

   ```powershell
   winget install --id Tailscale.Tailscale -e
   ```

   Puis icône Tailscale près de l'horloge → **Log in** (compte Google, Microsoft ou GitHub, gratuit).

2. **Note ton adresse Tailscale**

   ```powershell
   & "C:\Program Files\Tailscale\tailscale.exe" ip -4
   ```

   Elle commence par **100.** : c'est elle que les joueurs tapent, pour l'observateur **et** pour Mumble.

3. **Invite les joueurs**

   Sur [login.tailscale.com](https://login.tailscale.com) → **Users** → **Invite users**, ou partage ton PC (**Share**). Envoie-leur le lien.

4. **Côté joueurs**

   `INSTALLER_JOUEUR.bat` pose la question « Tu joues depuis un autre endroit ? » : ils répondent **o**, il installe Tailscale, ils ouvrent ton lien et se connectent. Puis ils tapent ton adresse en **100.**

:::

::: tip Même maison
Sur le même Wi-Fi, Tailscale marche aussi : utile si la box empêche les appareils de se voir (réseau invité, 2,4 / 5 GHz séparés).
:::

Autre solution, plus technique : ouvrir les ports **47800 (TCP)** et **64738 (TCP et UDP)** sur la box.
