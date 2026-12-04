---
title: Modes et morts
permalink: /guide/utilisation/modes/
---

Le panneau permet de changer **qui entend qui**, en un clic.

## Les trois modes

:::: card-grid
::: card title="Proximité" icon="noto:speaker-high-volume"
**Le mode normal.** Chacun entend les autres selon la distance sur la carte.
:::
::: card title="Tout le monde" icon="noto:speaking-head"
Tout le monde s'entend **à plein volume**, où qu'il soit. Pour un débrief, un vote, la pause entre deux manches.
:::
::: card title="Silence" icon="noto:shushing-face"
**Plus personne** ne s'entend en proximité. Pour une phase « nuit », ou pour couper tout le monde d'un coup.
:::
::::

## Mort / Ranimer

Un joueur **mort** n'entend plus personne, et personne ne l'entend en proximité. C'est vrai **dans tous les modes**, même « Tout le monde ».

```mermaid
flowchart TD
  A{Joueur mort ?} -- oui --> L[Loin de tout<br/>n'entend personne]
  A -- non --> B{Mode ?}
  B -- Proximité --> P[Position réelle<br/>volume selon la distance]
  B -- Tout le monde --> T[Tous au même point<br/>plein volume]
  B -- Silence --> L
```

::: tip Parler entre morts
Les morts peuvent passer dans un autre salon Mumble pour discuter entre eux normalement.
:::

## Ce qui se passe techniquement

L'observateur envoie à chaque joueur la liste des positions, plus une liste **« loin »** : les joueurs à éloigner tout de suite. `joueur.py` place alors son joueur à 10 km sous la carte : Mumble ne fait plus entendre personne.

::: details Pourquoi « loin » et pas « position zéro » ?
Pour Mumble, une position (0, 0, 0) veut dire « pas de position » : il fait alors entendre la voix **à plein volume pour tout le monde**. C'est exactement l'inverse de ce qu'on veut pour un mort !
:::
