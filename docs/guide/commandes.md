---
title: Commandes
permalink: /guide/commandes/
---

Toutes les commandes du projet, à lancer dans un terminal depuis le dossier du projet.

::: important Toujours dans le dossier du projet
Les commandes `python …` se lancent **depuis le dossier du projet** (celui qui contient `observateur.py`), pas depuis `docs` ni depuis `C:\Users\toi` :

```powershell
cd "C:\Users\termi\OneDrive\Bureau\chat proximité valorant"
```

(Adapte le chemin. Astuce : dans l'explorateur, ouvre le dossier puis clic droit dans le vide → **Ouvrir dans le Terminal**.)

Si tu as installé les paquets dans un **`.venv`**, remplace `python` par `.\.venv\Scripts\python.exe` dans toutes les commandes. → [Côté observateur](./installation/observateur/)
:::

## Pendant la partie

::: code-tabs
@tab Observateur
```powershell
python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David
```
@tab Joueur
```powershell
python joueur.py --observateur 192.168.1.20 --nom Alice --partie soiree1
```
@tab Simulateur
```powershell
python simulateur.py --joueurs Alice,Bob,Chloe
```
:::

### observateur.py

| Option | Défaut | Rôle |
|---|---|---|
| `--map` | *obligatoire* | nom de la map calibrée |
| `--joueurs` | — | noms séparés par des virgules |
| `--rotation` | non | la minimap tourne avec la caméra |
| `--grande-carte` | non | lire la grande carte (touche M, laissée ouverte) au lieu de la minimap |
| `--frequence` | 4 | captures par seconde |
| `--port` | 47800 | port pour les joueurs |
| `--panneau` | 8080 | port du panneau de contrôle |
| `--panneau-public` | non | panneau accessible depuis les autres PC du réseau |
| `--fenetre` | non | afficher aussi l'ancienne fenêtre de contrôle (touches 1 à 9 + clic) |
| `--image` | — | (test) une capture fixe au lieu de l'écran |

### joueur.py

| Option | Défaut | Rôle |
|---|---|---|
| `--observateur` | *obligatoire* | adresse IP du PC observateur |
| `--nom` | *obligatoire* | ton nom, comme chez l'observateur |
| `--partie` | `valorant-proximite` | même mot pour tous les joueurs de la partie |
| `--taille-carte` | 120 | largeur de la carte en mètres (même valeur pour tous) |
| `--orientation` | non | (essai) gauche/droite selon ta direction de marche |
| `--port` | 47800 | port de l'observateur |

### simulateur.py

Voir la page [Simulateur](./utilisation/simulateur/#options).

## Préparation

| Commande | Rôle |
|---|---|
| `python calibrer.py --map ascent` | indiquer où est la minimap (une fois par map). `--image` pour partir d'une capture, `--ecran 2` pour un autre écran, `--delai` avant la capture |
| `python regler_couleurs.py --image capture.png` | régler les couleurs d'équipe |
| `python tester_capture.py --map ascent` | vérifier que la minimap est bien retrouvée (`--image` : une capture ou un dossier) |
| `python tester_detection.py --map ascent` | vérifier la détection des joueurs (`--rotation` si la carte tourne, `--grande-carte` pour la carte M) |

## Vérifier que tout marche

```powershell
python -m unittest discover tests
```

Lance les **106 tests automatiques** : lecture de la minimap, détection, réseau, Mumble Link, panneau de contrôle, fichiers abîmés…
