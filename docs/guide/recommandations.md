---
title: Recommandations
permalink: /guide/recommandations/
---

Quelques conseils pour que les parties se passent bien.

::: tip Réglages Mumble identiques
Tout le monde doit avoir **les mêmes distances** dans Mumble (2 m / 6 m / 0 % conseillés). Sinon, Alice entend Bob alors que Bob n'entend pas Alice.
:::

::: tip Minimap fixe chez l'observateur
Dans les réglages de Valorant de l'observateur, mets la minimap **en orientation fixe** (elle ne tourne pas avec la caméra). La lecture marche aussi quand elle tourne (option `--rotation`), mais elle est plus lente.
:::

::: tip Un essai avant la partie
Lancez le [Simulateur](./utilisation/simulateur/) cinq minutes avant de jouer. Si quelqu'un entend tout le monde à fond, c'est que son Mumble n'est pas bien réglé, ou que son `joueur.py` ne tourne pas.
:::

::: warning Joueur sans joueur.py
Un joueur qui n'a pas lancé `joueur.py` est entendu **à plein volume par tout le monde**. C'est le comportement normal de Mumble pour quelqu'un qui ne donne pas de position.
:::

## Bonnes pratiques

- **Un salon Mumble pour la partie**, et éventuellement un salon « morts » pour discuter entre éliminés.
- **Un mot de partie** (`--partie soiree1`) différent à chaque soirée. Seuls ceux qui ont le même s'entendent en proximité.
- **Push-to-talk ou détection de voix bien réglée** : un micro ouvert qui capte le jeu s'entend aussi en proximité.
- **Le PC observateur** doit être correct : il capture l'écran 4 fois par seconde. Un PC moyen suffit.

## Portée conseillée

| Distance | Ce qu'on entend |
|---|---|
| 0 à 2 m (icônes presque collées) | plein volume |
| 2 à 6 m | le volume baisse progressivement |
| plus de 6 m (5 % de la largeur de la carte) | plus rien |

La portée est volontairement courte : on peut **parler en privé** à quelqu'un sans que toute la map entende, ou **espionner** derrière un mur en s'approchant.

Pour une portée plus courte ou plus longue, changez **les distances dans Mumble** (tout le monde pareil). → [Son et distances](./fonctionnement/son/)
