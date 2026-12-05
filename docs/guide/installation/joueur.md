---
title: Côté joueur
permalink: /guide/installation/joueur/
---

**Rien à installer, rien à régler.** Tu as juste besoin d'un navigateur (Chrome, Edge, Firefox…) et d'un **casque avec micro**.

## Rejoindre la partie

::: steps

1. **Ouvre le lien**

   L'organisateur t'envoie un lien (sur Discord par exemple). Il ressemble à ça :

   ```text
   https://son-pc.xxxx.ts.net/
   ```

   Clique dessus : une page **« Chat de proximité »** s'ouvre.

2. **Choisis ton nom**

   Prends ton nom dans la liste, puis clique sur **Rejoindre**.

3. **Autorise le micro**

   Le navigateur te demande d'utiliser le micro : clique sur **Autoriser**.

4. **Lance Valorant**

   **Laisse la page ouverte** (tu peux la réduire) et va jouer. Tu entends les autres **fort quand ils sont près de toi**, de moins en moins quand ils s'éloignent, et plus du tout au-delà de quelques mètres.

:::

::: tip Ça marche quand…
- en haut de la page, la pastille est **verte** ;
- la barre de **« Mon micro »** bouge quand tu parles (elle devient verte quand les autres t'entendent) ;
- dans **Joueurs**, chaque nom a une pastille **verte**.
:::

## Ton rôle secret

Si l'organisateur distribue des rôles (loup-garou…), une **roue** apparaît en haut de ta page et s'arrête sur **ton** rôle. Personne d'autre ne le voit, pas même l'organisateur. **🙈 Cacher mon rôle** le floute (pratique si tu partages ton écran ou si tu streames).

Si tu es **Voyante** : clique sur le nom d'un joueur pour découvrir son rôle, une fois toutes les 5 minutes. Tes découvertes restent affichées sous les boutons.

## Tes réglages

Tout se règle sur la page, et ton navigateur s'en souvient pour la prochaine fois.

| Tu veux… | Fais ça |
|---|---|
| changer de micro (casque, webcam…) | liste **Micro utilisé** |
| que les autres t'entendent plus fort | curseur **Volume de mon micro** |
| que ton micro s'allume seulement quand tu parles | **Quand je parle**, puis règle la **Sensibilité** : quand tu parles, la barre doit dépasser le trait jaune ; quand tu te tais, elle doit rester dessous |
| parler seulement en appuyant sur une touche | **Touche (talkie)**, puis clique pour choisir la touche |
| couper ton micro | bouton **🎤 Couper mon micro**, ou la touche **M** (modifiable) |
| t'entendre toi-même pour tester | case **M'entendre** (avec un casque) |
| changer de casque / haut-parleurs | liste **Casque / haut-parleurs** (Chrome et Edge) |
| entendre tout le monde plus fort | curseur **Volume général** |
| baisser ou couper **un seul** joueur | son curseur dans **Joueurs**, ou le bouton 🔊 à côté |
| quitter | ferme l'onglet |

::: warning Les touches ne marchent que si la page est devant
Pendant que tu joues, Valorant a le clavier : le navigateur ne voit pas tes touches. Les touches (talkie, couper) marchent donc seulement quand **l'onglet du chat est devant**. **En jeu, choisis « Quand je parle »** : ton micro s'allume tout seul dès que tu parles.
:::

Tu es **mort** dans la partie ? Selon ce que l'organisateur a choisi, tu n'entends personne, seulement les autres morts, ou les vivants (sans qu'ils t'entendent). La page te dit lequel. Tout revient à la manche suivante.

## Un souci ?

::: details La page demande un « Code du salon »
L'organisateur a mis un code pour que personne d'autre n'entre. Demande-lui le **lien complet** (il contient le code, `…/?code=…`) et ouvre celui-là. Tu peux aussi taper le code dans la case.
:::

::: details Le navigateur ne m'a pas demandé le micro / « Micro refusé »
Clique sur l'icône juste à gauche de l'adresse (le cadenas 🔒), mets **Micro : Autoriser**, puis recharge la page (touche **F5**). Vérifie aussi que ton casque est bien branché.
:::

::: details Mon micro marche, mais la barre ne bouge pas / « Aucun son ne vient de ce micro »
La page a pris un autre micro que le tien (souvent celui de la webcam, ou un micro « virtuel »).
1. Dans **Micro utilisé**, choisis ton casque, puis parle : la barre doit bouger.
2. Toujours rien ? Vérifie que le micro n'est pas coupé sur le casque (bouton ou molette), et dans Windows : **Paramètres → Système → Son → Entrée**.
3. Si une autre appli (Discord…) utilise le micro en mode exclusif, ferme-la et réessaie.
:::

::: details Le son est mauvais, « compressé », on se comprend mal
1. **Recharge la page** (F5) : la dernière version envoie la voix en meilleure qualité. Tous les joueurs doivent recharger.
2. Dans **Mon micro → Qualité du son**, laisse **Anti-écho**, **Anti-bruit** et **Volume automatique** décochés (c'est le réglage de départ) : ces traitements du navigateur abîment la voix.
3. Coche **Anti-écho** seulement si tu n'as pas de casque, et **Anti-bruit** seulement si on entend ton clavier ou ton ventilateur.
5. Toujours mauvais ? Ouvre **Qualité du son** : la page affiche ce que tu reçois de chaque joueur. Moins de 40 kbit/s ou plus de 3 % perdus : c'est la connexion Internet de ce joueur (Wi-Fi faible, téléchargement en cours…).
:::

::: details Les autres m'entendent couper au début de mes phrases
En mode **Quand je parle**, la sensibilité est trop haute : baisse un peu le curseur **Sensibilité** (le trait jaune vers la gauche).
:::

::: details La page dit « Pas encore vu sur la carte »
L'organisateur doit encore te placer sur la carte. Attends quelques secondes ou préviens-le.
:::

::: details J'entends les autres en écho, ou ils m'entendent en écho
Il faut un **casque**. Avec des haut-parleurs, ton micro réenregistre la voix des autres. Sans casque, coche **Anti-écho** dans **Mon micro → Qualité du son**.
:::

::: details Un joueur reste sur « connexion… » ou « connexion impossible »
Votre voix passe directement d'un PC à l'autre. Certains réseaux (école, travail, certains partages de connexion de téléphone) bloquent ça. Essaie depuis la box de chez toi.
:::

::: details La page dit « L'observateur ne répond pas »
Le programme de l'organisateur est arrêté : préviens-le. Personne ne s'entend en attendant.
:::

::: details Je n'entends personne alors que tout est vert
- Les autres sont peut-être juste **trop loin** de toi sur la carte : c'est voulu.
- Tu es peut-être **mort**, ou l'organisateur a mis le mode **Silence**.
- Vérifie le son de ton PC, le curseur **Volume général**, et le curseur de ce joueur dans **Joueurs**.
:::

::: info Ton groupe utilise Mumble ?
Il existe aussi une méthode avec Mumble, plus longue à installer : [Joueur avec Mumble](./joueur-mumble/).
:::
