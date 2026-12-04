---
title: Présentation
permalink: /guide/
---

Le **Proximity Chat** est un chat vocal *de proximité* pour **Valorant** : tu entends les autres joueurs **plus ou moins fort selon leur distance** sur la carte. Collé à un coéquipier, tu l'entends parfaitement. À l'autre bout de la map, plus rien. Il est pensé pour les parties personnalisées entre amis, avec un joueur en **mode observateur** qui voit tout le monde.

::: info Le principe en une phrase
Un PC observateur **lit la minimap** pour connaître la position de chaque joueur, et envoie ces positions à **Mumble**, qui règle le volume de chaque voix selon la distance.
:::

## Pourquoi Mumble et pas Discord ?

Discord ne permet pas à un bot de régler **le volume d'un joueur pour un autre joueur**. Il faudrait que chacun baisse lui-même le volume de chacun, en continu. **Mumble**, lui, fait ça tout seul : c'est son **audio positionnel**. Un jeu (ou un programme) lui donne la position de chaque joueur, et Mumble fait le reste, y compris placer la voix **à gauche ou à droite**.

## Les trois morceaux

```mermaid
flowchart TB
  subgraph OBS[PC observateur]
    V[Valorant<br/>mode observateur] --> O[observateur.py<br/>lit la minimap]
    O --> P[Panneau de contrôle<br/>navigateur]
  end
  subgraph J[Chaque joueur]
    JP[joueur.py] --> M[Mumble<br/>plugin Link]
  end
  O -- positions<br/>par le réseau --> JP
  M <-- voix + position --> S[(Serveur Mumble)]
```

| Morceau | Qui le lance | Rôle |
|---|---|---|
| `observateur.py` | une seule personne, en mode observateur | lit la minimap et envoie les positions |
| `joueur.py` | **chaque joueur** | reçoit sa position et la donne à Mumble |
| Serveur Mumble | une fois pour tout le groupe | transporte les voix |

## Ce qu'il faut

- Une **partie personnalisée** avec un **observateur**. C'est lui qui voit tous les joueurs sur la minimap.
- **Mumble** chez tout le monde (gratuit) et un serveur Mumble.
- **Python 3** chez tout le monde.

::: tip Par où commencer ?
Suis le [Démarrage rapide](./demarrage-rapide/). Ensuite, fais un essai avec le [Simulateur](./utilisation/simulateur/) **avant** la vraie partie, pour vérifier que Mumble est bien réglé chez tout le monde.
:::

## Crédits

::: info Inspiration
Ce projet et sa documentation s'inspirent beaucoup du **Loup-Garou UHC** d'**UHC World** : le principe du mode de jeu, et la forme de [sa documentation](https://doc.uhcworld.fr/loup-garou/). Merci à eux ! Ce projet n'est pas affilié à UHC World, ni à Riot Games.
:::

- **Thème de la documentation** : [Plume](https://theme-plume.vuejs.press/) par pengzhanbo (licence MIT), le même que celui de la doc d'UHC World.
- **Son positionnel** : [Mumble](https://www.mumble.info), logiciel libre.
