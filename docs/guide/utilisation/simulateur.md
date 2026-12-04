---
title: Simulateur
permalink: /guide/utilisation/simulateur/
---

Le simulateur **remplace l'observateur et Valorant** : les joueurs sont des points que tu déplaces à la souris. Il sert à vérifier que **Mumble est bien réglé chez tout le monde**, avant la vraie partie.

```powershell
python simulateur.py --joueurs Alice,Bob,Chloe
```

Les joueurs lancent `joueur.py` **exactement comme d'habitude**, avec l'adresse affichée.

<figure class="illustration">
  <img src="/images/simulateur.png" alt="La fenêtre du simulateur">
  <figcaption>Le cercle vert : plein volume (6 m). Le cercle rouge : on n'entend plus (24 m). David est mort.</figcaption>
</figure>

## Dans la fenêtre

| Action | Effet |
|---|---|
| clic gauche + glisser un point | déplacer ce joueur |
| clic droit sur un point | le cacher / le remontrer (= joueur « non détecté ») |
| touche **B** | balade automatique on / off |
| touche **Q** ou **Échap** | quitter |

Les cercles autour du joueur sélectionné montrent la portée : **vert** = plein volume, **rouge** = plus rien.

## Le test à faire

::: steps

1. **Rapproche Alice et Bob** (dans le cercle vert) : ils s'entendent à plein volume.
2. **Éloigne-les** progressivement : le volume baisse.
3. **Au-delà du cercle rouge** : plus rien.
4. **Mets Bob à droite d'Alice** : Alice doit l'entendre dans l'oreille droite.

:::

::: warning Quelqu'un entend tout le monde à fond ?
Son Mumble n'a pas le plugin Link activé, ou son `joueur.py` ne tourne pas, ou son `--partie` est différent. → [Dépannage](../depannage/)
:::

## Avec le panneau

Le [panneau de contrôle](./panneau/) marche aussi avec le simulateur : **http://127.0.0.1:8080**. Tu peux y essayer les modes et « Mort ». Là, un clic sur la carte **déplace directement** le joueur choisi.

## Options

| Option | Défaut | Rôle |
|---|---|---|
| `--joueurs` | *obligatoire* | noms séparés par des virgules |
| `--map` | — | une map calibrée, affichée en fond |
| `--balade` | non | les joueurs bougent tout seuls dès le départ |
| `--min` / `--max` | 6 / 24 | distances réglées dans Mumble, pour dessiner les cercles |
| `--taille-carte` | 120 | largeur de la carte en mètres |
| `--port` / `--panneau` | 47800 / 8080 | ports réseau |
| `--panneau-public` | non | panneau accessible depuis le réseau local |
