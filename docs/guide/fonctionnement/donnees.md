---
title: Données et vie privée
permalink: /guide/fonctionnement/donnees/
---

Cette page dit **exactement** ce que le chat de proximité voit, envoie et garde. Tout est vérifiable dans le code (il est lisible, en Python et JavaScript, sans rien de caché).

::: tip En une phrase
Ta voix va **directement** de ton navigateur à celui des autres joueurs, chiffrée. Elle n'est **jamais enregistrée**, ni par l'organisateur, ni par personne. Le seul « fichier » qui te concerne est ton pseudo, gardé en mémoire le temps de la partie.
:::

## Qui fait quoi

| Rôle | Ce qu'il fait |
|---|---|
| **Organisateur** | Lance `observateur.py` sur son PC. Il est observateur dans une partie personnalisée Valorant et le programme lit la carte de son écran. Il héberge la page du salon vocal. |
| **Joueur** | Ouvre le lien du salon dans son navigateur, choisit un pseudo, autorise le micro. Rien à installer. |

## Ce qui est collecté, et pourquoi

| Donnée | D'où | Pourquoi | Où elle va | Combien de temps |
|---|---|---|---|---|
| **Pseudo** (celui que tu tapes, pas ton compte Riot) | toi | savoir quelle icône de la carte est à toi | PC de l'organisateur et navigateurs des autres joueurs du salon | mémoire vive, **effacé quand l'observateur s'arrête** |
| **Voix** | ton micro | le principe du chat | **directement** aux autres joueurs (pair à pair), chiffrée (DTLS-SRTP, standard WebRTC) ; par un relais chiffré seulement si le direct est impossible (voir [Adresse IP](#adresse-ip)) | **pas gardée** : diffusée en direct seulement, aucun enregistrement |
| **Position sur la carte** (x, y), vivant / mort | lue sur l'écran de l'observateur | régler le volume selon la distance | navigateurs des joueurs du salon | mémoire vive, rien d'écrit |
| **Adresse IP** | ta connexion | indispensable pour que les voix passent | voir [Adresse IP](#adresse-ip) | pas enregistrée par le programme |

| **Rôle secret** (si l'organisateur en distribue) | tiré au hasard par le programme | jeux à rôles (loup-garou…) | **ta page seulement** ; personne d'autre, ni le panneau ni la console de l'organisateur (sauf « Révéler à tous » en fin de partie) | mémoire vive, effacé à l'arrêt |

**Rien d'autre** : pas de compte, pas d'e-mail, pas de mot de passe, pas de compte Riot, pas de publicité, pas de statistiques, pas de traceur, pas de cookies publicitaires.

## Ce qui n'est jamais fait

- **Aucun enregistrement de la voix.** Le code n'utilise aucune fonction d'enregistrement (pas de `MediaRecorder`) : la voix ne passe même pas par le PC de l'organisateur.
- **Aucune lecture du jeu des joueurs.** Les joueurs n'installent rien et rien ne tourne sur leur PC à part une page web. Seul l'écran de l'**observateur** est lu.
- **Aucune modification du jeu**, aucune lecture de la mémoire du jeu, aucune injection : le programme fait une capture d'écran, comme OBS ou Discord en partage d'écran.
- **Aucune capture d'écran gardée** pendant la partie : les images sont analysées en mémoire puis jetées. Le seul fichier appris pendant la partie est la forme du sol de la carte (`zone_grande_carte_v2.npz`, un masque noir et blanc, sans joueur).
- **Pas de journaux** : le programme n'écrit pas de fichier de logs. La console de l'organisateur affiche juste « Pseudo arrive », « Pseudo part ».

## Adresse IP

Pour que deux navigateurs se parlent directement, ils doivent connaître leurs adresses IP. C'est le fonctionnement normal de tout appel WebRTC (Google Meet en pair à pair, Discord en partie, etc.). Concrètement :

- **Les autres joueurs du salon** peuvent voir ton adresse IP publique (avec les outils développeur du navigateur). Ne rejoins un salon qu'avec des gens de confiance, ou utilise un VPN si ça te gêne.
- **Serveurs STUN** (Google et Cloudflare) : ton navigateur leur demande « quelle est mon adresse publique ? ». Ils voient ton IP le temps de la question, comme n'importe quel site.
- **Tailscale Funnel** : le lien `https://….ts.net` passe par Tailscale, qui achemine la connexion chiffrée (HTTPS) jusqu'au PC de l'organisateur sans pouvoir lire son contenu.
- **Le PC de l'organisateur** relaie les messages de mise en relation (qui contiennent les adresses) mais **ne les enregistre pas**.
- **Relais (TURN), seulement si l'organisateur en a activé un** (Cloudflare par exemple) : pour un joueur dont la connexion bloque le direct (4G…), la voix passe par ce relais. Elle reste **chiffrée de bout en bout** : le relais transporte les paquets sans pouvoir les écouter. Il voit les adresses IP des deux côtés.

## Ce que garde ton navigateur

Dans le stockage local du navigateur (`localStorage`, sur ton PC uniquement) : ton pseudo, le code du salon et tes réglages (volume, touche talkie…). Pour tout effacer : bouton **Oublier le code** sur la page, ou effacer les données du site dans le navigateur.

## Ce que garde le PC de l'organisateur

| Fichier | Contenu |
|---|---|
| `config/salon.json` | le code du salon |
| `config/reglages_son.json` | portée et réglages du son |
| `config/calibration.json` | où est la carte sur l'écran |
| `config/turn.json` (facultatif) | identifiants du relais (TURN) de l'organisateur |
| `data/maps/…` | image de référence et forme du sol de la carte |

Aucun de ces fichiers ne contient de pseudo, de voix ou d'adresse IP.

## Sécurité

- **Code du salon** : sans le code (dans le lien), impossible d'entrer ni même de voir la liste des pseudos.
- **Jeton secret par joueur** : personne ne peut parler ou quitter le salon à ta place.
- L'organisateur peut **retirer** un joueur ou **changer le code** à tout moment depuis son panneau (accessible seulement depuis son PC).
- Salon limité à 16 joueurs, limite de connexions par minute, messages trop gros refusés.

## Tes droits (RGPD)

Ce projet est utilisé entre joueurs qui se connaissent, sans but commercial : c'est en principe un usage « personnel ou domestique », que le RGPD ne couvre pas (article 2.2.c). On applique quand même ses principes :

- **Minimisation** : seulement le pseudo, la voix en direct, la position et l'IP technique.
- **Transparence** : cette page, et le code lisible.
- **Durée limitée** : rien n'est gardé après la partie.
- **Consentement** : tu choisis de rejoindre, d'autoriser le micro, et tu peux couper ton micro (touche M) ou partir à tout moment.
- **Effacement** : quitter la page suffit ; l'organisateur n'a rien à effacer de son côté.

::: warning Ce que ce projet n'est pas
Ce n'est **pas un outil officiel de Riot Games** et il n'est ni approuvé ni testé par Riot. Il ne touche pas au jeu (simple capture d'écran de l'observateur), mais à utiliser **en parties personnalisées** entre volontaires, jamais en partie classée. Cette page décrit le fonctionnement technique, ce n'est pas un avis juridique.
:::
