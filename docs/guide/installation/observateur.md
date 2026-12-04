---
title: Côté observateur
permalink: /guide/installation/observateur/
---

Une seule personne fait l'observateur : elle rejoint la partie personnalisée **en mode observateur** et lance `observateur.py`.

## Installation

::: steps

1. **Ouvrir un terminal dans le dossier du projet**

   ```powershell
   cd "C:\Users\termi\OneDrive\Bureau\chat proximité valorant"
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

## Mode grande carte (touche M) <Badge type="tip" text="nouveau" />

Au lieu de la petite minimap, l'observateur peut laisser la **grande carte ouverte** (touche **M**) : les icônes sont plus grosses et la carte ne tourne jamais.

::: steps

1. **Calibrer sur la grande carte**

   Ouvre la carte avec **M**, puis lance la calibration et trace le rectangle autour de **la carte entière** :

   ```powershell
   python calibrer.py --map ascent
   ```

2. **Vérifier la détection**

   ```powershell
   python tester_detection.py --map ascent --grande-carte
   ```

   Chaque joueur doit être entouré, et rien d'autre (ni les portes rouges, ni les cercles du décor).

3. **Lancer avec `--grande-carte`**

   ```powershell
   python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David --grande-carte
   ```

:::

::: warning À savoir
- La carte doit faire **au moins 500 pixels de large** à l'écran (plus petite, les icônes sont trop petites).
- Si M doit être **maintenue** dans tes réglages, passe-la en mode « bascule » (appuyer une fois pour ouvrir).
- Réglé sur des captures en vue joueur : à vérifier en vrai en mode observateur.
:::

::: info La minimap tourne ?
Ajoute `--rotation`. L'angle est retrouvé automatiquement, mais c'est plus lent. Le plus simple reste de mettre la minimap en orientation fixe dans Valorant. → [Lire la minimap](../fonctionnement/minimap/)
:::

## Préparer les joueurs

Les joueurs n'ont presque rien à faire si tu leur envoies les bonnes choses.

::: steps

1. **Le dossier du jeu, en .zip**

   Clic droit sur le dossier du projet → **Compresser en fichier ZIP**. Il leur faut au minimum `joueur.py`, `installer_joueur.py`, le dossier `proximite`, `INSTALLER_JOUEUR.bat`, `LANCER_JOUEUR.bat` et `LISEZ-MOI_JOUEUR.txt`. Ne mets pas ton dossier `.venv` : il est lourd et ne marche que sur ton PC.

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

`joueur.py` doit joindre l'observateur sur le port **47800**. Deux solutions :

- un **VPN de jeu** (Tailscale, ZeroTier, Radmin VPN…), le plus simple : on utilise l'adresse de l'observateur dans ce réseau ;
- ou ouvrir le port **47800 (TCP)** sur la box de l'observateur.
