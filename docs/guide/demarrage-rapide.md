---
title: Démarrage rapide
permalink: /guide/demarrage-rapide/
---

Il y a deux rôles : **les joueurs**, qui n'ont presque rien à faire, et **l'organisateur** (une seule personne), qui regarde la partie en mode observateur et fait tourner le programme.

## Tu es joueur

Ouvre le lien de l'organisateur, choisis ton nom, clique **Autoriser** pour le micro, et laisse la page ouverte. C'est tout. → [Côté joueur](./installation/joueur/)

## Tu es l'organisateur

La première fois prend une vingtaine de minutes. Ensuite, une seule commande par partie.

### Une seule fois

::: steps

1. **Installer Python et les paquets**

   Installe **Python 3** depuis [python.org](https://www.python.org) (coche **« Add python.exe to PATH »**). Puis, dans le dossier du projet (clic droit dans le dossier → **Ouvrir dans le Terminal**) :

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. **Installer Tailscale**

   C'est lui qui donne un lien sur Internet à ta partie. Gratuit.

   ```powershell
   winget install --id Tailscale.Tailscale -e
   ```

   Ensuite : icône **Tailscale** près de l'horloge → **Log in** (avec ton compte Google ou Microsoft).

3. **Montrer la carte au programme**

   Lance Valorant en observateur, ouvre la grande carte (touche **M**), puis :

   ```powershell
   python calibrer.py --map breeze
   ```

   Trace un rectangle autour de la carte. À refaire une fois par map.

:::

### À chaque partie

::: steps

1. **Lancer le programme**

   Grande carte ouverte (touche **M**), avec les noms des joueurs :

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

   Ouvre **http://127.0.0.1:8080** : c'est ton panneau de contrôle. Choisis un nom dans la liste, puis clique sur son icône sur la carte. Fais-le pour chaque joueur.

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
