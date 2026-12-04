---
title: Installer (organisateur)
permalink: /guide/installation/organisateur/
---

Cette page est pour **l'organisateur** : la personne qui regarde la partie en mode observateur et fait tourner le programme. **Les joueurs n'ont rien à installer** : ils ouvrent juste un lien ([Côté joueur](./joueur/)).

Il faut un **PC Windows**. Compte **20 minutes**, une seule fois.

## 1. Récupérer le dossier du programme

::: steps

1. **Mettre le dossier sur ton PC**

   Tu reçois le programme dans un fichier `.zip` : clic droit dessus → **Extraire tout…** → **Extraire**.

   Range le dossier obtenu **sur le Bureau**, par exemple. Dedans, tu dois voir des fichiers comme `observateur.py`, `simulateur.py` et `requirements.txt`.

   ::: details Pour celui qui a déjà le programme : fabriquer ce .zip
   Dans le Terminal, dans le dossier du programme :
   ```powershell
   python faire_kit_joueur.py --organisateur
   ```
   Ça crée **`kit_organisateur.zip`** (le programme complet, sans tes réglages ni tes captures). Envoie-le à l'autre organisateur.
   :::

:::

## 2. Installer Python

Python est le langage du programme. Gratuit.

::: steps

1. **Télécharger**

   Va sur [python.org/downloads](https://www.python.org/downloads/) et clique sur le gros bouton jaune **Download Python 3…**

2. **Installer**

   Ouvre le fichier téléchargé. Sur la première fenêtre :

   - coche **« Add python.exe to PATH »** en bas (très important) ;
   - puis clique sur **Install Now**.

   ::: caution N'oublie pas la case
   Sans **« Add python.exe to PATH »**, Windows ne trouvera pas Python. Si tu l'as oubliée : relance l'installation, choisis **Modify**, et coche-la.
   :::

:::

## 3. Ouvrir le Terminal dans le dossier

Le Terminal est une fenêtre où l'on tape des commandes. Il faut l'ouvrir **dans le dossier du programme**.

::: steps

1. **Ouvre le dossier du programme** dans l'explorateur de fichiers.

2. **Clic droit dans un espace vide** du dossier (pas sur un fichier) → **Ouvrir dans le Terminal**.

   ::: details Je ne vois pas « Ouvrir dans le Terminal »
   Clique dans la barre d'adresse du dossier (en haut), tape `powershell` à la place du chemin, puis **Entrée**.
   :::

3. **Vérifie** : la ligne du Terminal doit se terminer par le nom du dossier, par exemple :

   ```text
   PS C:\Users\TonNom\Desktop\chat-proximite-valorant>
   ```

:::

::: tip Comment taper une commande
Copie la commande (bouton de copie à droite des cadres gris), colle-la dans le Terminal avec **clic droit** ou **Ctrl+V**, puis appuie sur **Entrée**.
:::

## 4. Installer ce dont le programme a besoin

Dans le Terminal, tape :

```powershell
python -m pip install -r requirements.txt
```

Attends la fin (une minute environ). C'est bon quand la dernière ligne commence par **`Successfully installed`**.

::: details « python n'est pas reconnu… »
Python n'est pas installé, ou la case **« Add python.exe to PATH »** n'a pas été cochée : refais l'étape 2. Puis **ferme et rouvre** le Terminal.
:::

::: details « Microsoft Store » s'ouvre au lieu de Python
Windows propose sa propre version. Ferme le Store, installe Python depuis python.org (étape 2), puis ferme et rouvre le Terminal.
:::

## 5. Installer Tailscale

Tailscale donne à ta partie **un lien sur Internet**, que tu envoies aux joueurs. Gratuit.

::: steps

1. **Télécharger et installer**

   Va sur [tailscale.com/download](https://tailscale.com/download), clique sur **Windows**, ouvre le fichier et suis l'installation.

2. **Te connecter**

   Une icône **Tailscale** apparaît près de l'horloge (peut-être cachée sous la petite flèche **^**). Clique dessus → **Log in** → connecte-toi avec ton compte **Google** ou **Microsoft**. Un compte gratuit se crée tout seul.

:::

## 6. Premier essai (sans Valorant)

::: steps

1. **Lancer le simulateur**

   Dans le Terminal :

   ```powershell
   python simulateur.py --joueurs Alice,Bob --internet
   ```

2. **Autoriser Funnel (la première fois seulement)**

   Le Terminal affiche **« Funnel is not enabled »** avec un lien. Ouvre ce lien, clique sur **Enable**, puis ferme le simulateur (touche **Q** dans sa fenêtre) et relance la commande.

3. **Récupérer le lien**

   Le Terminal affiche :

   ```text
   Salon vocal sur Internet : https://ton-pc.xxxx.ts.net/
   ```

   Ouvre ce lien sur deux appareils (ton PC et un téléphone, par exemple), un en **Alice**, l'autre en **Bob**. Dans la fenêtre du simulateur, rapproche et éloigne les deux points avec la souris : le volume doit changer.

:::

::: tip C'est installé !
Il reste à montrer la carte au programme (une fois par map), puis à lancer une vraie partie : [Démarrage rapide → À chaque partie](../demarrage-rapide/#a-chaque-partie).
:::

## Régler Valorant (une fois)

Dans Valorant : **Paramètres → Vidéo → Général → Mode d'affichage : « Fenêtré plein écran »**.

Le programme lit **seulement la fenêtre de Valorant** : tu peux mettre le navigateur (ton panneau, le salon vocal) **devant** le jeu, il continue de voir la carte. Mais en mode « Plein écran », Valorant se réduit dès que tu changes de fenêtre, et là le programme ne voit plus rien.

::: warning Ne réduis pas Valorant
Pas de clic sur le **—** de la fenêtre, pas de **Windows+D**. Change de fenêtre avec **Alt+Tab** ou la barre des tâches : le jeu reste ouvert derrière.
:::

## Montrer la carte au programme (une fois par map)

::: steps

1. Lance Valorant **en mode observateur** dans ta partie personnalisée, et ouvre la **grande carte** (touche **M**).

2. Dans le Terminal :

   ```powershell
   python calibrer.py --map breeze
   ```

   (Remplace `breeze` par le nom de la map.) Tu as 5 secondes pour revenir sur Valorant : une capture est prise.

3. Une fenêtre montre la capture : **trace un rectangle** autour de la carte avec la souris, puis appuie sur **Entrée**.

:::

::: details Pour aller plus loin
Tous les détails (minimap au lieu de la grande carte, vérifications, options) sont dans [Côté observateur](./observateur/).
:::
