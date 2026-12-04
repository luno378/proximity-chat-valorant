---
title: Couleurs d'équipe
permalink: /guide/utilisation/couleurs/
---

Sur la minimap, chaque joueur est un **rond avec un anneau de couleur** : la couleur de son équipe. Par défaut, le programme cherche des anneaux **rouges** et **cyan**. Si en mode observateur les couleurs sont différentes, il suffit de les lui montrer.

```powershell
python regler_couleurs.py --image capture_observateur.png
```

::: steps

1. **Clique sur une icône** de joueur (n'importe où dessus).
2. **Appuie sur une lettre** pour nommer sa couleur :

   | Touche | R | C | B | V | O | J | P |
   |---|---|---|---|---|---|---|---|
   | Couleur | rouge | cyan | bleu | vert | orange | jaune | violet |

3. **Recommence** pour l'autre équipe.
4. **S** pour enregistrer.

:::

Touche **Z** : tout effacer. **Q** / **Échap** : quitter sans enregistrer.

::: tip Pris en compte à chaud
Le réglage est écrit dans `config/couleurs.json`. L'observateur le relit tout seul : pas besoin de le relancer.
:::

::: info Seul l'anneau compte
La couleur est mesurée sur **l'anneau extérieur** de l'icône, pas sur le portrait de l'agent. Un coéquipier qui joue un agent au portrait rouge reste donc bien dans son équipe.
:::
