---
title: Dépannage
permalink: /guide/depannage/
---

Les problèmes les plus courants, et quoi faire.

::: details joueur.py affiche « NON connecté »
- L'adresse `--observateur` est-elle la bonne ? Elle est affichée quand l'observateur se lance.
- L'observateur (ou le simulateur) tourne-t-il ?
- **Pare-feu Windows** chez l'observateur : Python doit être autorisé sur les réseaux privés.
- Pas sur le même réseau ? Il faut un VPN de jeu ou le port 47800 ouvert. → [Côté observateur](./installation/observateur/#joueurs-sur-d-autres-reseaux)
:::

::: details Connecté, mais « absent (loin de tout) »
L'observateur ne te voit pas sur la carte :
- ton nom est-il dans la liste du panneau ? Une faute de frappe y est signalée en orange ;
- as-tu été **placé** ? Dans le panneau, il faut cliquer sur ton icône au début de la partie.
:::

::: details « can't open file '…\\calibrer.py' » (ou observateur.py, joueur.py…)
Le terminal n'est pas dans le dossier du projet (par exemple encore dans `docs`). Va dans le dossier qui contient le script :

```powershell
cd "C:\Users\termi\OneDrive\Bureau\chat proximité valorant"
```
:::

::: details « No module named 'cv2' » (ou 'mss', 'numpy')
Les paquets ne sont pas installés dans ce Python. Soit tu les installes : `python -m pip install -r requirements.txt`. Soit ils sont dans le `.venv` du projet, et il faut lancer `.\.venv\Scripts\python.exe` au lieu de `python`. → [Côté observateur](../installation/observateur/)
:::

::: details « Could not read package.json » en lançant la doc
`npm` doit être lancé dans le dossier `docs` du projet :

```powershell
cd "C:\Users\termi\OneDrive\Bureau\chat proximité valorant\docs"
npm run dev
```
:::

::: details Le panneau affiche « Mumble pas lancé »
Le joueur a lancé `joueur.py` mais pas Mumble (ou Mumble a planté). Il doit ouvrir Mumble et rejoindre le salon : le panneau se met à jour tout seul en quelques secondes.
:::

::: details J'entends tout le monde à plein volume
- Le plugin **Link** et **« Lier au jeu et transmettre la position »** sont-ils activés dans Mumble ?
- L'**audio positionnel** est-il activé, avec un volume minimal à **0 %** ?
- L'autre joueur a-t-il lancé `joueur.py` ? Sans lui, Mumble le fait entendre normalement.
- Avez-vous le même `--partie` ?
:::

::: details Les voix sont inversées gauche / droite
Par défaut, tout le monde « regarde » vers le haut de la minimap, quelle que soit ta direction dans le jeu. C'est normal. Tu peux essayer `--orientation`. → [Son et distances](./fonctionnement/son/#gauche-et-droite)
:::

::: details Les noms de deux joueurs s'inversent
Quand deux joueurs se croisent, le suivi peut se tromper. Dans le panneau : **Replacer**, puis reclique sur la bonne icône.
:::

::: details L'observateur dit « Impossible d'ouvrir le port »
Un observateur (ou un simulateur) tourne déjà. Ferme-le, ou choisis un autre port avec `--port` (et les joueurs aussi).
:::

::: details La minimap n'est pas retrouvée (score bas)
- La calibration a-t-elle été faite **pour cette map** ?
- La minimap tourne-t-elle ? Ajoute `--rotation`, ou mets-la en orientation fixe dans Valorant.
- La taille de l'interface ou la résolution a changé ? Refais `calibrer.py`.
:::

::: details Aucun joueur détecté en mode observateur
Les couleurs d'équipe sont peut-être différentes : → [Couleurs d'équipe](./utilisation/couleurs/)
:::
