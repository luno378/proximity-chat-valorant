---
title: Lire la minimap
permalink: /guide/fonctionnement/minimap/
---

Tout part de la **minimap** de l'observateur : `observateur.py` la capture **4 fois par seconde** et y cherche les joueurs.

## 1. Retrouver la minimap

À la calibration, on enregistre une image de référence de la map. À chaque capture, le programme compare cette référence à l'écran pour retrouver **où est la minimap, à quelle taille et avec quel angle**.

<div style="display:flex;gap:16px;flex-wrap:wrap;justify-content:center">
<figure class="illustration" style="flex:1;min-width:240px">
  <img src="/images/minimap-brute.jpg" alt="Minimap telle qu'à l'écran">
  <figcaption>À l'écran : la minimap est tournée d'environ 9°</figcaption>
</figure>
<figure class="illustration" style="flex:1;min-width:240px">
  <img src="/images/minimap-redressee.jpg" alt="Minimap redressée">
  <figcaption>Après recherche de l'angle : redressée</figcaption>
</figure>
</div>

Le **score** (de 0 à 1) dit à quel point la minimap retrouvée ressemble à la référence. Mesures sur trois vraies captures :

::: chartjs Score de reconnaissance de la minimap
```json
{
  "type": "bar",
  "data": {
    "labels": ["Capture 1 (−1,9°)", "Capture 2 (0°)", "Capture 3 (−9,4°)"],
    "datasets": [
      { "label": "Sans chercher l'angle", "data": [0.897, 0.996, 0.524], "backgroundColor": "rgba(150, 150, 150, 0.6)" },
      { "label": "En cherchant l'angle (--rotation)", "data": [0.969, 0.996, 0.973], "backgroundColor": "rgba(255, 70, 85, 0.85)" }
    ]
  },
  "options": {
    "scales": { "y": { "min": 0, "max": 1, "title": { "display": true, "text": "score (1 = identique)" } } }
  }
}
```
:::

::: info En dessous de 0,5
La minimap est considérée comme **introuvable** (écran de chargement, menu…). Les positions restent figées quelques secondes, puis les joueurs sont mis « loin de tout ».
:::

## 2. Trouver les joueurs

Le sol de la minimap est **gris**. Le programme apprend, au fil des images, quels pixels sont du sol. Un pixel de sol qui n'est **plus gris** veut dire qu'une icône est posée dessus. Il cherche aussi les **anneaux de couleur** (rouge et cyan) autour des icônes.

<figure class="illustration">
  <img src="/images/detection.jpg" alt="Détection des joueurs">
  <figcaption>Sur une vraie capture : les deux icônes de joueurs sont trouvées, entourées et nommées. La lettre R indique l'équipe (anneau rouge).</figcaption>
</figure>

## 3. Suivre chaque joueur

Une fois qu'on a dit au programme **qui est qui** (un clic dans le [panneau](../utilisation/panneau/)), il suit chaque icône d'image en image : l'icône la plus proche de la même couleur. Quand une icône disparaît (cachée sous une autre), la dernière position est gardée **3 secondes**.

## Avec la grande carte (touche M)

La méthode « ce qui cache le sol » se trompe beaucoup sur la grande carte : elle est pleine de traits colorés fixes (portes rouges, barrières turquoise), on voit le jeu à travers ses trous et les cônes de vision colorent le sol. Sur 3 vraies captures, elle voyait **12 à 19 fausses icônes par image**.

Avec `--grande-carte`, le programme fait autrement :

1. **Pas de recherche** : la grande carte ne bouge pas, la zone calibrée suffit.
2. Il cherche les **cercles de la taille d'une icône** (environ 1,5 % de la largeur de la carte).
3. Il garde ceux dont le **contour est en couleur d'équipe vive** : les cercles du décor (pose du spike, piliers) sont gris ou blancs.
4. Il garde ceux qui ont un **portrait dedans** (zone contrastée) : un bord de cône de vision est un aplat de couleur.
5. Il rejette ceux qui ont un **anneau blanc** (Mid Pillar, cercle du site B, même quand on voit le jeu à travers) et ceux qui n'ont **pas de sol gris autour** (mains, arme ou décor du jeu vus à travers la carte).
6. **Couleur d'équipe** : rouge ou turquoise. Le joueur que tu suis en observateur a un anneau jaune, mais sa pointe garde la couleur d'équipe : le jaune ne compte qu'en dernier.
7. **Spike** : l'icône jaune du spike cache une partie du cercle de celui qui le porte. Le programme cherche une deuxième fois, moins exigeant, juste autour du spike.
8. **Morts** : une **croix** bleue ou rouge (vérifiée par sa forme : centre plein, quatre branches, pas un carré ni un trait). Elle met mort le joueur de cette couleur qui vient de disparaître à moins de 4 % de carte.

Résultat sur 8 vraies captures en mode observateur (Breeze, jusqu'à 2 joueurs, joueurs collés, spike, carte transparente, un mort) : **tous les joueurs trouvés avec la bonne couleur, 1 seule fausse icône** au total, et la croix du mort trouvée. 7 joueurs sur 7 quand on recopie une icône à plusieurs endroits.

## Limites connues

| Situation | Effet |
|---|---|
| Carte de moins de 600 px de large | des icônes et des croix manquées |
| Deux joueurs l'un sur l'autre | un seul trouvé tant qu'ils se recouvrent |
| Deux joueurs collés | une seule icône pendant un moment, puis ils se séparent |
| Couleurs du mode observateur différentes | à régler une fois : [Couleurs d'équipe](../utilisation/couleurs/) |
