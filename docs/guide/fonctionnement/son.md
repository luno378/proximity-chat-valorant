---
title: Son et distances
permalink: /guide/fonctionnement/son/
---

Le volume, c'est **Mumble** qui le calcule, à partir des positions que `joueur.py` lui donne. Ce programme se contente de lui dire **où est chacun**.

## De la minimap aux mètres

La minimap est convertie en mètres : sa largeur vaut **120 m** par défaut (option `--taille-carte`). Un joueur au milieu de la carte est donc à 60 m de chaque bord.

## La courbe de volume

Avec les réglages conseillés (**6 m / 24 m / 0 %**), voici le volume auquel tu entends quelqu'un selon sa distance. Courbe calculée avec la formule du code source de Mumble :

::: chartjs Volume selon la distance (réglages 6 m / 24 m / 0 %)
```json
{
  "type": "line",
  "data": {
    "labels": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30],
    "datasets": [{
      "label": "Volume (%)",
      "data": [100, 100, 100, 100, 55.5, 30.8, 17.1, 9.5, 5.3, 2.9, 1.6, 0.9, 0, 0, 0, 0],
      "borderColor": "rgba(255, 70, 85, 1)",
      "backgroundColor": "rgba(255, 70, 85, 0.15)",
      "fill": true,
      "tension": 0.3
    }]
  },
  "options": {
    "scales": {
      "x": { "title": { "display": true, "text": "distance (m)" } },
      "y": { "min": 0, "max": 100, "title": { "display": true, "text": "volume (%)" } }
    }
  }
}
```
:::

- **Jusqu'à 6 m** : plein volume.
- **De 6 à 24 m** : le volume baisse vite au début, puis plus doucement (l'oreille perçoit ça comme une baisse régulière).
- **Au-delà de 24 m** : silence complet.

::: tip Changer la portée
Pour un chat plus « intime », réduisez la distance maximale (par exemple 15 m). Pour entendre de plus loin, augmentez-la. **Tout le monde doit mettre la même valeur.**
:::

## Gauche et droite

Mumble place aussi chaque voix **à gauche ou à droite** selon où regarde celui qui écoute. L'observateur ne voit pas la direction du regard, donc par défaut tout le monde « regarde » vers **le haut de la minimap**.

::: details L'option --orientation (essai)
Avec `python joueur.py ... --orientation`, la direction est celle dans laquelle tu **marches**. Il faut avoir fait environ 1,5 m pour qu'elle change ; immobile, la dernière direction est gardée. C'est juste quand on avance, faux quand on recule ou qu'on se déplace en crabe. À tester en jeu !
:::

## Le « contexte » de partie

`joueur.py` donne à Mumble un **contexte** fait du mot de partie et de la taille de carte (`soiree1|120`). Mumble n'applique la proximité qu'entre joueurs du **même contexte**. Des réglages différents ne donnent donc pas de distances fausses : ces joueurs s'entendent simplement normalement.
