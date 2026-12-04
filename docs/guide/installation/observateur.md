---
title: Côté observateur
permalink: /guide/installation/observateur/
---

Une seule personne fait l'observateur : elle rejoint la partie personnalisée **en mode observateur** et lance `observateur.py`.

## Installation

::: steps

1. **Python 3 et les paquets**

   ```powershell
   pip install -r requirements.txt
   ```

   (`mss` pour capturer l'écran, `opencv-python` et `numpy` pour lire l'image.)

2. **Calibrer la minimap, une fois par map**

   Lance la calibration avec Valorant ouvert sur la map (la capture est prise après 5 secondes) :

   ```powershell
   python calibrer.py --map ascent
   ```

   Ou sur une capture d'écran :

   ```powershell
   python calibrer.py --map ascent --image data/screenshots/ascent.png
   ```

   Dans la fenêtre : **trace un rectangle** autour de la minimap, puis **Entrée**.

3. **Vérifier**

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

## Joueurs sur d'autres réseaux

`joueur.py` doit joindre l'observateur sur le port **47800**. Deux solutions :

- un **VPN de jeu** (Tailscale, ZeroTier, Radmin VPN…), le plus simple : on utilise l'adresse de l'observateur dans ce réseau ;
- ou ouvrir le port **47800 (TCP)** sur la box de l'observateur.
