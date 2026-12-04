---
title: Côté joueur
permalink: /guide/installation/joueur/
---

À faire par **chaque joueur**, une seule fois.

::: steps

1. **Installer Mumble**

   Le client Mumble se télécharge sur [mumble.info](https://www.mumble.info). Rejoins le serveur du groupe et le salon de la partie.

2. **Activer le plugin Link**

   *Configurer > Réglages* (coche **« Avancé »** en bas si des options manquent), onglet **Plugins** :
   - coche **« Lier au jeu et transmettre la position »** (*Link to Game and Transmit Position*) ;
   - vérifie que le plugin **Link** est activé.

3. **Régler l'audio positionnel**

   Onglet **Sortie audio > Audio positionnel** : active-le, puis mets
   - Distance minimale : **2 m**
   - Distance maximale : **6 m** (= 5 % de la largeur de la carte : au-delà, on n'entend plus)
   - Volume minimal : **0 %**

4. **Installer Python 3**

   Sur [python.org](https://www.python.org), en cochant **« Add to PATH »**. **Aucun paquet à installer** : la partie joueur n'utilise que Python de base.

5. **Récupérer le projet**

   Au minimum `joueur.py` et le dossier `proximite/`.

6. **Lancer joueur.py**

   Avec l'adresse que l'observateur te donne :

   ```powershell
   python joueur.py --observateur 192.168.1.20 --nom Alice --partie soiree1
   ```

:::

::: warning « Mumble n'est pas lancé ! »
`joueur.py` vérifie toutes les 5 secondes que Mumble tourne sur ton PC. Sinon, il l'écrit dans la console, et l'observateur le voit dans son panneau.
:::

::: tip Tout marche quand…
la console affiche `connecté - vu x=… m, z=… m`. Si tu vois `NON connecté`, voir le [Dépannage](../depannage/).
:::

## Les options

:::: field-group
::: field --observateur
@type `adresse IP`
@required
L'adresse du PC observateur (affichée quand il lance `observateur.py`).
:::
::: field --nom
@type `texte`
@required
**Ton** nom, exactement celui que l'observateur utilise pour toi.
:::
::: field --partie
@type `texte`
@default `valorant-proximite`
Le même mot pour tout le monde. Seuls ceux qui ont le même s'entendent en proximité.
:::
::: field --taille-carte
@type `mètres`
@default `120`
Largeur de la carte en mètres. Doit être identique pour tous (c'est vérifié automatiquement).
:::
::: field --orientation
@type `option`
**(Essai)** La voix des autres arrive à gauche ou à droite selon ta **direction de marche**, au lieu du haut de la minimap.
:::
::: field --port
@type `nombre`
@default `47800`
Le port de l'observateur, s'il en a choisi un autre.
:::
::::
