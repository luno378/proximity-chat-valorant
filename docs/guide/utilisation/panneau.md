---
title: Panneau de contrôle
permalink: /guide/utilisation/panneau/
badge: { text: 'NEW', type: 'tip' }
---

Le panneau de contrôle est une **page web** ouverte par l'observateur (ou par le simulateur). Elle sert à tout piloter pendant la partie, sans toucher au terminal.

```text
http://127.0.0.1:8080
```

<figure class="illustration">
  <img src="/images/panneau.jpg" alt="Le panneau de contrôle">
  <figcaption>Le panneau : la minimap en direct à gauche, les modes et les joueurs à droite</figcaption>
</figure>

## Placer les joueurs

Au début de la partie, le programme ne sait pas **quelle icône est quel joueur**. Il faut le lui dire une fois :

::: steps

1. **Choisis un joueur** dans la liste (il est encadré).
2. **Clique sur son icône** sur la minimap. Le panneau confirme « Alice placé » et **passe tout seul au joueur suivant** pas encore placé.
3. **Recommence** jusqu'au dernier.

:::

Ensuite, chaque icône est **suivie automatiquement** d'image en image. Si deux joueurs se croisent et que les noms s'inversent : bouton **Replacer**, puis reclique sur la bonne icône.

::: tip Clic à côté ?
Le panneau affiche « Pas d'icône à cet endroit pour … ». Il faut cliquer à moins de 5 % de la carte de l'icône.
:::

## Agents : le plus fiable

Dans le bloc **🧑‍🚀 Agents**, choisis l'agent de chaque joueur (Luno → Skye, Mael → Jett…). Le programme compare alors chaque icône de la carte à **l'icône officielle de l'agent**, qui ne se brouille jamais :

- les noms ne s'inversent plus quand les joueurs sont **collés** puis se séparent ;
- après une **mort**, une **nouvelle manche** ou un **changement d'équipe**, chacun est retrouvé tout seul ;
- un joueur **pas encore placé** est placé tout seul dès que son agent est bien reconnu (« Luno placé tout seul (reconnu : skye) »).

Les choix sont gardés dans le navigateur et redonnés à l'observateur s'il redémarre. À refaire à chaque partie si les gens changent d'agent.

::: tip Deux fois le même agent ?
Possible seulement une fois par équipe (une Skye rouge, une Skye bleue) : la couleur de l'icône fait la différence.
:::

## La liste des joueurs

Pour chaque joueur, le panneau affiche :

| Indication | Signification |
|---|---|
| **connecté** / pas connecté | son `joueur.py` est-il relié à l'observateur ? |
| **vu sur la carte** | son icône est-elle détectée en ce moment ? |
| **Mumble ✓** / Mumble pas lancé | Mumble tourne-t-il sur son PC ? (vérifié toutes les 5 s par `joueur.py`) |
| nom barré | joueur **mort** (bouton *Ranimer* pour le remettre) |

Boutons : **Mort / Ranimer**, **Replacer**. En bas : **Ajouter un joueur** arrivé en cours de route.

Bloc **Salon vocal** : le lien à envoyer aux joueurs (bouton **Copier le lien**), avec le code du salon dedans. **Mettre un code / Nouveau code**, **Choisir…** et **Enlever le code** ; le bandeau dit si le salon est 🔒 protégé ou ⚠️ ouvert à tous. Le bouton **✕** d'un joueur le sort aussi du salon vocal.

À côté du titre **Joueurs**, un compteur résume la partie (`9 · 7 connectés · 9 vus · 2 morts`). Dès qu'un joueur est mort, le bouton **Nouvelle manche : tout le monde vivant** apparaît : un clic ranime tout le monde d'un coup. La liste des joueurs est juste sous **Mode**, pour l'avoir sous la main à 8 ou plus.

::: tip Supprimer un joueur
Le bouton **✕** au bout de sa ligne l'enlève de la liste (une faute de frappe, un joueur parti…). **Replacer** ne fait qu'oublier sa position sur la carte. Si ce joueur est encore dans le salon vocal, il revient dans la liste la prochaine fois qu'il rejoint.
:::

## Les alertes

Le panneau prévient quand quelque chose cloche :

::: warning Nom inconnu
Quelqu'un s'est connecté sous un nom qui n'est pas dans la liste, souvent une faute de frappe (« Alcie » au lieu d'« Alice »). Ce joueur ne recevra aucune position : il doit relancer `joueur.py` avec le bon `--nom`, ou tu l'ajoutes.
:::

::: warning Même nom sur deux PC
Deux `joueur.py` utilisent le même nom : l'un des deux joue sous le mauvais nom.
:::

::: info joueur.py ancien
Un joueur utilise une ancienne version qui n'annonce pas son nom. Ça marche, mais le panneau ne peut pas dire qui c'est.
:::

## Modes de jeu

Trois boutons en haut à droite changent le son **pour toute la partie**. → [Modes et morts](./modes/)

## Son de proximité

Ce bloc règle le son du **salon vocal** (le lien des joueurs), en direct, pour tout le monde :

| Réglage | Ce que ça fait |
|---|---|
| **Portée** | au-delà de cette distance, on n'entend plus rien (6 m au départ ; la carte fait environ 120 m) |
| **Plein volume jusqu'à** | plus près que ça, on s'entend à fond (2 m au départ) |
| **Comment le son baisse** | *Doucement* : reste fort longtemps, puis chute près de la portée. *Régulier* : baisse régulière. *Vite* : baisse dès qu'on s'éloigne. Le petit dessin montre la courbe |
| **Les morts s'entendent entre eux** | les joueurs morts se parlent à plein volume (les vivants ne les entendent pas) |
| **Les morts entendent les vivants** | les morts écoutent la partie, sans être entendus |

::: tip Point de départ
Pour une partie de Valorant, essaie une **portée de 15 à 20 m** avec **plein volume jusqu'à 3 m** et la courbe **Doucement**, puis ajuste.
:::

Ces réglages sont **retenus** d'une partie à l'autre (fichier `config/reglages_son.json`).

Avec Mumble, la portée se règle dans Mumble lui-même (ces réglages ne s'appliquent qu'au salon vocal).

## Rôles secrets (loup-garou…)

Bloc **🎭 Rôles secrets** : tu distribues des rôles au hasard **sans savoir qui a quoi**.

1. Pour chaque rôle, règle **combien** avec **−** et **+**. Au départ : 2 *Loup-Garou*, 1 *Infect Père des Loups*, 1 *Voyante*, 1 *Assassin*, 0 *Villageois*. **+ Ajouter un rôle** pour en créer un (tape son nom), **✕** pour l'enlever ; **Remettre les rôles du loup-garou** revient au départ. Tes choix sont retenus pour la prochaine fois.
2. **S'il reste des joueurs, ils sont** : le rôle de ceux qui n'en ont pas eu (au départ *Villageois*). La ligne du dessous fait le compte : « 6 rôles choisis pour 8 joueurs : les 2 autres seront Villageois », ou « 1 de trop » en orange.
3. Vérifie que la **liste des joueurs** du panneau contient bien ceux qui jouent (supprime les autres avec ✕), puis **🎲 Go : tirer les rôles**.

Chaque joueur voit sur sa page une **roue** qui tourne et s'arrête sur **son** rôle. Le panneau n'affiche que la composition (« 1 Voyante, 3 Villageois… »), jamais qui a quoi, et la console non plus. Comme tu joues aussi, tu découvres le tien sur ta page, comme les autres.

- **Voyante** : sur sa page, elle peut cliquer sur un joueur pour voir son rôle, **une fois toutes les 5 minutes** (le délai est compté par le serveur : recharger la page n'aide pas). Elle seule voit la réponse.
- **Nouveau tirage** : chacun reçoit un nouveau rôle (la roue retourne). **Révéler à tous** (fin de partie) : le rôle de chacun s'affiche sur toutes les pages et dans le panneau. **Effacer** : plus de rôles.
- Un joueur qui arrive ou recharge sa page après le tirage retrouve son rôle (sans refaire tourner la roue). Un joueur ajouté **après** le tirage n'a pas de rôle : refais un tirage.
- Seuls les joueurs du **salon vocal** (le lien) voient leur rôle ; ceux qui passent par Mumble n'ont pas la page.

## Accès depuis un téléphone

Par sécurité, le panneau n'est accessible **que depuis le PC observateur**. Pour le piloter depuis un téléphone ou un autre PC du réseau :

```powershell
python observateur.py --map ascent --joueurs Alice,Bob --panneau-public
```

et ouvre l'adresse affichée au lancement (`http://192.168.x.x:8080`).

::: info Sécurité
Les commandes doivent être envoyées en JSON : un autre site web ouvert dans ton navigateur ne peut donc pas piloter le panneau à ta place.
:::
