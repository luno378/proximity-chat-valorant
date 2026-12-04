# Jouer avec le proximity chat sur Mumble

```
 PC observateur                              Chaque joueur
 ─────────────                               ─────────────
 Valorant (mode observateur)                 Valorant
 observateur.py  ── positions (réseau) ──►   joueur.py ──► Mumble (plugin Link)
   lit la minimap                              écrit SA position     │
                                                                     ▼
                                   Serveur Mumble ◄── voix + position de chacun
```

Mumble baisse le volume de chaque joueur selon la distance, et place même sa voix à
gauche ou à droite. Ce n'est pas possible avec un bot Discord.

---

## 1. Le serveur Mumble (une seule fois, pour tout le groupe)

Deux possibilités :
- **L'héberger soi-même** : installer « Mumble Server » depuis https://www.mumble.info
  (par exemple sur le PC observateur). Les joueurs qui ne sont pas chez toi doivent pouvoir
  le joindre : ouvre le port **64738** (TCP et UDP) sur ta box, ou utilisez un VPN
  (voir la section 4).
- **Louer un serveur Mumble** chez un hébergeur. Ça coûte quelques euros par mois et il n'y a
  rien à ouvrir chez toi.

Créez un salon pour la partie : **tout le monde doit être dans le même salon**.

## 2. Chaque joueur

1. Installer **Mumble** (le client) depuis https://www.mumble.info et rejoindre le serveur.
2. Dans Mumble, **Configurer > Réglages** (cocher « Avancé » en bas si les options sont cachées) :
   - **Plugins** : cocher **« Lier au jeu et transmettre la position »**
     (*Link to Game and Transmit Position*), et vérifier que le plugin **Link** est activé.
   - **Sortie audio > Audio positionnel** : activer, puis mettre
     - Distance minimale : **6 m** (plus près : volume maximal)
     - Distance maximale : **24 m** (plus loin : on n'entend plus)
     - Volume minimal : **0 %** (sinon on entend encore un peu de loin)
   - **Tout le monde doit mettre les mêmes valeurs**, sinon chacun entend différemment.
3. Installer **Python 3** (https://www.python.org, cocher « Add to PATH »). **Aucun paquet à
   installer** : la partie joueur n'utilise que Python de base.
4. Récupérer le dossier du projet (au minimum `joueur.py` et le dossier `proximite/`).
5. Lancer, avec l'adresse que l'observateur affiche :
   ```powershell
   python joueur.py --observateur 192.168.1.20 --nom Alice --partie soiree1
   ```
   - `--nom` : **exactement** le nom que l'observateur utilise pour toi.
   - `--partie` : le même mot pour tout le monde. Seuls ceux qui ont le même s'entendent en
     proximité.

La console affiche `connecté - vu x=… m` quand tout marche.

## 2 bis. Premier essai SANS Valorant (recommandé)

Pour vérifier que Mumble est bien réglé chez tout le monde avant de jouer :
```powershell
python simulateur.py --joueurs Alice,Bob,Chloe
```
Les joueurs lancent `joueur.py` exactement comme d'habitude, avec l'adresse affichée. Dans la
fenêtre, **fais glisser leurs points** : en les rapprochant, ils doivent s'entendre plus fort,
et en les éloignant au-delà du cercle rouge, ne plus s'entendre du tout. Clic droit sur un point
= joueur « non détecté », touche B = les joueurs se baladent tout seuls.

## 3. L'observateur

Une fois `calibrer.py` fait pour la map (et, si les couleurs d'équipe ne sont pas rouge et
cyan en mode observateur, `python regler_couleurs.py --image <capture>` : clic sur une icône
de chaque équipe, une lettre pour la nommer, S pour enregistrer) :
```powershell
python observateur.py --map ascent --joueurs Alice,Bob,Chloe,David --rotation
```
(`--rotation` seulement si la minimap tourne. Le plus simple reste de la mettre en
orientation fixe dans les réglages de Valorant.)

Au début de la partie, dans la fenêtre :
- **touche 1 à 9** : choisir le joueur (affiché en vert en haut) ;
- **clic gauche** sur son icône : il est placé, on passe au joueur suivant ;
- **clic droit** : retirer un nom ;
- si deux joueurs se croisent et que les noms s'inversent : recliquer.

Au premier lancement, Windows demande d'autoriser Python sur le réseau : accepte pour les
**réseaux privés**.

## 4. Si les joueurs ne sont pas sur le même réseau

`joueur.py` doit pouvoir joindre le PC observateur sur le port **47800**. Deux solutions :
- un **VPN de jeu** (Tailscale, ZeroTier, Radmin VPN…) : tout le monde rejoint le même
  réseau virtuel, et on utilise l'adresse de l'observateur dans ce réseau. C'est le plus
  simple, rien à ouvrir sur la box ;
- ou ouvrir le port 47800 (TCP) sur la box de l'observateur.

## Comportements à connaître

| Situation | Ce qui se passe |
|---|---|
| Joueur pas détecté (caché sous une autre icône…) | garde sa dernière position pendant 3 s |
| Joueur absent plus longtemps, ou observateur arrêté | placé « loin de tout » : personne ne l'entend en proximité |
| Joueur sans `joueur.py` lancé | Mumble le fait entendre **normalement, à plein volume** par tous |
| Écran de chargement / menu | positions figées, puis « loin de tout » |
| Deux `--partie` différents | ces joueurs s'entendent normalement, sans proximité |

**Gauche/droite :** on ne connaît pas la direction du regard des joueurs. Mumble considère
donc que tout le monde regarde vers le **haut de la minimap**. Une voix venant de l'est de
la carte arrive dans l'oreille droite, même si tu regardes vers l'ouest dans le jeu. Si
c'est gênant, je peux essayer d'estimer la direction à partir du déplacement.

**Réglage de la portée :** `--taille-carte` (120 m par défaut) convertit la minimap en
mètres. Le plus simple est de jouer sur les distances minimale et maximale dans Mumble.
`--taille-carte` doit être identique pour tous : c'est vérifié automatiquement, puisque des
valeurs différentes donnent des « partie » différentes.
