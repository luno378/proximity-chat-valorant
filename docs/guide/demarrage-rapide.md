---
title: Démarrage rapide
permalink: /guide/demarrage-rapide/
---

Il y a deux rôles : **les joueurs**, qui n'ont presque rien à faire, et **l'organisateur** (une seule personne), qui regarde la partie en mode observateur et fait tourner le programme.

## Tu es joueur

Ouvre le lien de l'organisateur, choisis ton nom, clique **Autoriser** pour le micro, et laisse la page ouverte. C'est tout. → [Côté joueur](./installation/joueur/)

## Tu es l'organisateur

La première fois prend une vingtaine de minutes. Ensuite, une seule commande par partie.

### Une seule fois : l'installation

Tout est expliqué pas à pas, clic par clic : **[Installer (organisateur)](./installation/organisateur/)**.

En résumé :
1. récupérer le dossier du programme ;
2. installer **Python** (en cochant « Add python.exe to PATH ») ;
3. ouvrir le **Terminal** dans le dossier, et installer ce dont le programme a besoin ;
4. installer **Tailscale** et te connecter ;
5. faire un essai avec le simulateur ;
6. montrer la carte au programme (une fois par map) ;
7. mettre Valorant en **« Fenêtré plein écran »**.

### À chaque partie

L'ordre conseillé : tu lances le programme **avant** la game, les joueurs rejoignent le vocal dans le lobby (mode **« Tout le monde »** dans le panneau), puis tu repasses en **« Proximité »** quand la game démarre.

::: steps

1. **Lancer le programme**

   Avec les noms des joueurs (tu peux aussi les laisser de côté : chaque joueur tape son nom en rejoignant) :

   ```powershell
   python observateur.py --map breeze --joueurs Alice,Bob,Chloe --grande-carte --internet
   ```

   La toute première fois, Tailscale affiche un lien « Funnel is not enabled » : ouvre-le, clique sur **Enable**, puis relance la commande.

2. **Envoyer le lien aux joueurs**

   Le programme affiche une ligne comme celle-ci :

   ```text
   Salon vocal sur Internet : https://ton-pc.xxxx.ts.net/
   ```

   Envoie ce lien aux joueurs (Discord…). Il reste le même à chaque partie.

3. **Placer les joueurs**

   Ouvre la grande carte dans Valorant (touche **M**) et laisse-la ouverte. Puis ouvre **http://127.0.0.1:8080** (tu peux mettre le navigateur devant le jeu) : c'est ton panneau de contrôle. Choisis un nom dans la liste, puis clique sur son icône sur la carte. Fais-le pour chaque joueur, puis passe en mode **« Proximité »**.

:::

::: tip Essayer sans Valorant
```powershell
python simulateur.py --joueurs Alice,Bob --internet
```
Ouvre le lien sur deux PC, puis déplace les points sur la carte du simulateur : le volume doit changer. → [Simulateur](./utilisation/simulateur/)
:::

::: details Avec Mumble à la place du lien
Si ton groupe préfère Mumble : il faut un [serveur Mumble](./installation/serveur-mumble/), et chaque joueur suit [Joueur avec Mumble](./installation/joueur-mumble/). Tu lances l'observateur de la même façon, sans `--internet`.
:::
