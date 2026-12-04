---
title: Côté joueur
permalink: /guide/installation/joueur/
---

Tu veux juste **jouer et entendre les autres selon la distance** ? Cette page est pour toi.

## Avec le lien (le plus simple) <Badge type="tip" text="nouveau" />

**Rien à installer.** L'observateur t'envoie un lien, tu l'ouvres dans ton navigateur (Chrome, Edge, Firefox…), et c'est parti.

::: steps

1. **Ouvre le lien de l'observateur**

   Il ressemble à `https://son-pc.xxxx.ts.net/`. Un **casque** est obligatoire : sans casque, les autres s'entendent en écho.

2. **Choisis ton nom et clique sur « Rejoindre »**

   Prends ton nom dans la liste (c'est celui que l'observateur a mis pour toi).

3. **Autorise le micro**

   Le navigateur demande « Autoriser le micro ? » : clique **Autoriser**. La barre jaune « Ton micro » bouge quand tu parles.

4. **Laisse l'onglet ouvert et lance Valorant**

   Tu peux réduire le navigateur. Pendant la partie, tu entends les autres **plus fort quand ils sont près de toi**, et plus du tout au-delà de 6 m.

:::

::: tip C'est bon quand…
- en haut : **« Vu sur la carte ✔ »** (sinon, l'observateur doit encore te placer) ;
- dans **Joueurs** : une pastille **verte** devant chaque nom, avec la distance et une barre de volume.
:::

::: details « Micro refusé ou introuvable »
Clique sur l'icône à gauche de l'adresse (cadenas ou réglages) → **Micro : Autoriser**, puis recharge la page. Vérifie aussi que ton micro est bien branché.
:::

::: details Un joueur reste sur « connexion… » ou « connexion impossible »
La voix va directement de ton PC au sien. Certains réseaux très fermés (réseau d'école, d'entreprise, certains partages de connexion 4G) l'empêchent. Essaie un autre réseau (la box de chez toi).
:::

::: details « L'observateur ne répond pas »
Son programme est arrêté ou la carte n'est plus lue : personne ne s'entend tant que ça dure. Préviens-le.
:::

## Avec Mumble (autre méthode)

Si ton groupe utilise Mumble plutôt que le lien : deux fichiers à double-cliquer sur un PC Windows. Mumble et Python s'installent tout seuls si besoin.

### Ce que l'observateur t'envoie

Avant de commencer, demande à celui qui fait l'observateur :

| | Exemple |
|---|---|
| **Le kit joueur** (un fichier `.zip`) | `kit_joueur.zip` |
| **Son adresse** | `192.168.1.20` |
| **Ton nom de joueur**, tel qu'il l'a écrit | `Bob` |

### Installation (une seule fois)

::: steps

1. **Extraire le dossier**

   Clic droit sur `kit_joueur.zip` → **Extraire tout…** → **Extraire**. Tu obtiens un dossier `chat-proximite-valorant` : range-le où tu veux (sur le Bureau, c'est très bien).

   ::: caution Pas depuis le zip
   Si tu double-cliques dans le `.zip` sans l'extraire, rien ne marchera. Ouvre bien le dossier **extrait**.
   :::

2. **Double-clic sur `INSTALLER_JOUEUR.bat`**

   Une fenêtre noire s'ouvre et te guide. Elle :
   - installe **Mumble** s'il manque (elle te demande d'abord) ;
   - le **règle toute seule** : plugin Link, audio positionnel 2 m / 6 m / 0 % ;
   - si tu joues **depuis chez toi** (pas chez l'observateur), installe **Tailscale** : réponds **o**, puis ouvre le lien d'invitation de l'observateur et connecte-toi ;
   - te demande **ton nom** et **l'adresse de l'observateur** (tape-les, puis Entrée). Avec Tailscale, elle commence par **100.**

   Ça ressemble à ça :

   ```text
   === 1. Mumble ===
   OK, Mumble est installé.

   === 2. Réglages de Mumble ===
   OK, audio positionnel activé (2 m / 6 m / 0%)
   OK, plugin Link activé

   === 3. Toi et la partie ===
   Ton nom de joueur : Bob
   Adresse de l'observateur (ex : 192.168.1.20) : 192.168.1.20
   Adresse du serveur Mumble (Entrée = la même) [192.168.1.20] :
   Nom de la partie (le même pour tout le monde) [valorant-proximite] :

   === C'est prêt ! ===
   ```

   Pour les deux dernières questions, appuie juste sur **Entrée**, sauf si l'observateur t'a dit autre chose.

   ::: details « Windows a protégé votre ordinateur »
   Windows se méfie des fichiers `.bat` venus d'Internet. Clique sur **Informations complémentaires**, puis **Exécuter quand même**. Tu peux ouvrir le fichier avec le Bloc-notes avant : il ne fait que lancer `installer_joueur.py`.
   :::

   ::: details « Python n'est pas installé »
   La fenêtre propose de l'installer : réponds **O**. Quand c'est fini, **ferme la fenêtre** et **double-clique à nouveau** sur `INSTALLER_JOUEUR.bat`.
   :::

   ::: details « Mumble est ouvert : ferme-le complètement »
   Mumble doit être fermé pendant qu'on le règle. Ferme sa fenêtre, **et** son icône près de l'horloge (clic droit → Quitter). Puis appuie sur Entrée.
   :::

3. **Double-clic sur `LANCER_JOUEUR.bat`**

   Mumble s'ouvre, **déjà connecté au serveur**, et la fenêtre noire suit ta position.

   **La toute première fois**, Mumble pose quelques questions :
   - **Assistant audio** : choisis ton **micro** et ton **casque**, puis suis les étapes ;
   - **Certificat** : laisse « Créer automatiquement », puis Suivant ;
   - **« Le serveur présente un certificat… »** : clique **Oui** / **Accepter** (c'est le serveur de l'observateur).

:::

::: tip C'est bon quand…
- la fenêtre noire affiche **`connecté - vu x=… m, z=… m`** (ou `connecté - absent` avant le début de la partie) ;
- tu es dans **le même salon** Mumble que les autres ;
- le journal de Mumble (le grand cadre de texte) affiche **« Link linked »**.
:::

### À chaque partie

::: steps

1. **Double-clic sur `LANCER_JOUEUR.bat`**

   Mumble s'ouvre et se connecte tout seul.

2. **Laisse la fenêtre noire ouverte**

   C'est elle qui donne ta position à Mumble. Tu peux la réduire.

3. **À la fin, ferme-la**

   Ou Ctrl+C dedans. Tu peux fermer Mumble aussi.

:::

L'adresse de l'observateur a changé, ou tu changes de nom ? Relance **`INSTALLER_JOUEUR.bat`** : il propose tes anciennes réponses, change juste ce qu'il faut.

### Si ça ne marche pas

::: details La fenêtre affiche « NON connecté »
Le programme de l'observateur ne répond pas.
- L'observateur a-t-il **lancé son programme** ?
- L'**adresse** est-elle la bonne ? Relance `INSTALLER_JOUEUR.bat` pour la corriger.
- Vous n'êtes pas sur le même Wi-Fi ? Il faut **Tailscale** : relance `INSTALLER_JOUEUR.bat` et réponds **o**. L'icône Tailscale doit être **connectée**. Voir [Côté observateur](./observateur/#joueurs-sur-d-autres-reseaux).
- Sur le PC de l'observateur, le Wi-Fi doit être en profil **Privé** (sinon Windows bloque).
:::

::: details Mumble ne se connecte pas au serveur
Même causes que ci-dessus, mais pour le **serveur Mumble** : il doit être lancé chez l'observateur, et son pare-feu doit l'autoriser.
:::

::: details J'entends tout le monde à plein volume
Le plugin Link n'est pas relié. Vérifie que la fenêtre noire est ouverte et affiche « connecté », puis dans Mumble : *Configurer > Réglages > Plugins* → **Link** coché et **« Lier au jeu et transmettre la position »** coché. Si ce n'est pas le cas, ferme Mumble et relance `INSTALLER_JOUEUR.bat`.
:::

::: details Je n'entends personne
- Êtes-vous dans **le même salon** Mumble ?
- L'observateur est peut-être en mode **Silence**, ou tu es **mort** dans le panneau.
- Les autres sont peut-être juste **trop loin** : au-delà de 6 m (5 % de la carte), on n'entend plus rien, c'est voulu.
:::

D'autres soucis : [Dépannage](../depannage/).

### Méthode à la main (sans les fichiers .bat)

::: details Pour ceux qui préfèrent tout régler eux-mêmes
1. Installe **Mumble** ([mumble.info](https://www.mumble.info)) et **Python 3** ([python.org](https://www.python.org), coche **« Add python.exe to PATH »**).
2. Dans Mumble, *Configurer > Réglages* (coche **« Avancé »** en bas) :
   - onglet **Plugins** : coche **« Lier au jeu et transmettre la position »** et active **Link** ;
   - onglet **Sortie audio > Audio positionnel** : active-le, distance minimale **2 m**, maximale **6 m**, volume minimal **0 %**.
3. Connecte-toi au serveur de l'observateur et rejoins le salon.
4. Dans un terminal ouvert **dans le dossier du jeu** :

   ```powershell
   python joueur.py --observateur 192.168.1.20 --nom Bob
   ```
:::

### Les options de joueur.py

Pour les curieux. Sans option, `joueur.py` reprend ce que `INSTALLER_JOUEUR.bat` a retenu (fichier `joueur_reglages.json`).

:::: field-group
::: field --observateur
@type `adresse IP`
L'adresse du PC observateur.
:::
::: field --nom
@type `texte`
**Ton** nom, exactement celui que l'observateur utilise pour toi.
:::
::: field --ouvrir-mumble
@type `option`
Ouvre Mumble déjà connecté au serveur, s'il n'est pas lancé (c'est ce que fait `LANCER_JOUEUR.bat`).
:::
::: field --serveur-mumble
@type `adresse`
@default celle de l'observateur
Si le serveur Mumble est ailleurs (serveur loué, par exemple).
:::
::: field --partie
@type `texte`
@default `valorant-proximite`
Le même mot pour tout le monde. Seuls ceux qui ont le même s'entendent en proximité.
:::
::: field --taille-carte
@type `mètres`
@default `120`
Largeur de la carte en mètres. Doit être identique pour tous (c'est vérifié automatiquement).
:::
::: field --orientation
@type `option`
**(Essai)** La voix des autres arrive à gauche ou à droite selon ta **direction de marche**, au lieu du haut de la carte.
:::
::: field --port
@type `nombre`
@default `47800`
Le port de l'observateur, s'il en a choisi un autre.
:::
::::
