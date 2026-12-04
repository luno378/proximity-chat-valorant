---
title: Réseau
permalink: /guide/fonctionnement/reseau/
---

L'observateur et les joueurs communiquent par une simple connexion **TCP** sur le port **47800**. Tout est fait avec Python de base : rien à installer.

```mermaid
sequenceDiagram
  participant J as joueur.py (Alice)
  participant O as observateur.py
  participant M as Mumble (Alice)
  J->>O: connexion + {"nom": "Alice"}
  loop 4 fois par seconde
    O->>J: {"positions": {"Alice": [0.41, 0.63], ...}, "loin": [...]}
  end
  loop 50 fois par seconde
    J->>M: position lissée (mémoire partagée « MumbleLink »)
  end
```

## Les messages

Chaque ligne envoyée par l'observateur ressemble à :

```json
{"t": 1733312345.2, "positions": {"Alice": [0.41, 0.63], "Bob": [0.2, 0.5]}, "loin": ["Chloe"]}
```

- **positions** : où est chaque joueur visible, de 0 à 1 sur la minimap ;
- **loin** : joueurs à éloigner tout de suite (morts, mode silence).

## Lissage

L'observateur envoie 4 positions par seconde, mais Mumble en veut 50. `joueur.py` fait donc **glisser** la position en douceur entre deux messages. Côté observateur, un grand saut (respawn, téléportation) est transmis **directement**, sans glisser à travers la carte.

## Robustesse

| Problème | Comportement |
|---|---|
| L'observateur s'arrête | `joueur.py` se reconnecte tout seul. En attendant, la dernière position est gardée 3 s, puis « loin de tout » |
| Un joueur a une connexion bloquée | il est déconnecté au bout de 0,5 s, les autres ne sont pas gelés |
| Message abîmé ou valeurs absurdes | ignoré |
| Port déjà utilisé | message clair : l'observateur tourne-t-il déjà ? |
