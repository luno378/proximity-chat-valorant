---
title: Son et distances
permalink: /guide/fonctionnement/son/
---

Le volume, c'est **Mumble** qui le calcule, à partir des positions que `joueur.py` lui donne. Ce programme se contente de lui dire **où est chacun**.

## De la minimap aux mètres

La minimap est convertie en mètres : sa largeur vaut **120 m** par défaut (option `--taille-carte`). Un joueur au milieu de la carte est donc à 60 m de chaque bord.

## La courbe de volume

Avec les réglages conseillés (**2 m / 6 m / 0 %**), voici le volume auquel tu entends quelqu'un selon sa distance. Courbe calculée avec la formule du code source de Mumble :

::: chartjs Volume selon la distance (réglages 2 m / 6 m / 0 %)
```json
{
  "type": "line",
  "data": {
    "labels": [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8],
    "datasets": [{
      "label": "Volume (%)",
      "data": [100, 100, 100, 100, 100, 51.6, 26.6, 13.7, 7.1, 3.6, 1.9, 1, 0, 0, 0, 0, 0],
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

- **Jusqu'à 2 m** (icônes presque collées) : plein volume.
- **De 2 à 6 m** : le volume baisse vite au début, puis plus doucement (l'oreille perçoit ça comme une baisse régulière).
- **Au-delà de 6 m**, soit **5 % de la largeur de la carte** : silence complet. Assez court pour parler en privé ou espionner derrière un mur.

::: tip Changer la portée
Pour entendre de plus loin, augmentez la distance maximale (par exemple 12 m = 10 % de la carte). Le simulateur dessine la portée sur la vraie map : `python simulateur.py --joueurs Alice,Bob --map ascent --min 2 --max 6`. **Tout le monde doit mettre la même valeur.**
:::

## Gauche et droite

Mumble place aussi chaque voix **à gauche ou à droite** selon où regarde celui qui écoute. L'observateur ne voit pas la direction du regard, donc par défaut tout le monde « regarde » vers **le haut de la minimap**.

::: details L'option --orientation (essai)
Avec `python joueur.py ... --orientation`, la direction est celle dans laquelle tu **marches**. Il faut avoir fait environ 1,5 m pour qu'elle change ; immobile, la dernière direction est gardée. C'est juste quand on avance, faux quand on recule ou qu'on se déplace en crabe. À tester en jeu !
:::

## Le « contexte » de partie

`joueur.py` donne à Mumble un **contexte** fait du mot de partie et de la taille de carte (`soiree1|120`). Mumble n'applique la proximité qu'entre joueurs du **même contexte**. Des réglages différents ne donnent donc pas de distances fausses : ces joueurs s'entendent simplement normalement.
