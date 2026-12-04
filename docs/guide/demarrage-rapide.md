---
title: Démarrage rapide
permalink: /guide/demarrage-rapide/
---

En résumé, de zéro à la première partie. Chaque étape est détaillée dans les pages *Installation*.

::: important Toujours dans le dossier du projet
Les commandes `python …` se lancent **depuis le dossier du projet** (celui qui contient `observateur.py`), pas depuis `docs` ni depuis `C:\Users\toi` :

```powershell
cd "C:\Users\TonNom\Desktop\chat proximité valorant"
```

(Adapte le chemin. Astuce : dans l'explorateur, ouvre le dossier puis clic droit dans le vide → **Ouvrir dans le Terminal**.)

Si tu as installé les paquets dans un **`.venv`**, remplace `python` par `.\.venv\Scripts\python.exe` dans toutes les commandes. → [Côté observateur](./installation/observateur/)
:::

::: tip Le plus simple : le lien
Plus besoin de Mumble : lance l'observateur avec `--internet` et envoie le lien affiché aux joueurs. Ils l'ouvrent, choisissent leur nom, autorisent le micro. → [Le lien pour les joueurs](./installation/observateur/#le-lien-pour-les-joueurs-salon-vocal)

Les étapes ci-dessous sont celles de la méthode **Mumble**.
:::

::: steps

1. **Un serveur Mumble pour le groupe**

   Une personne installe *Mumble Server*, ou vous en louez un. Tout le monde rejoint **le même salon**. → [Serveur Mumble](./installation/serveur-mumble/)

2. **Chaque joueur double-clique sur `INSTALLER_JOUEUR.bat`**

   Il installe et règle Mumble tout seul (plugin Link, audio positionnel **2 m / 6 m / 0 %**), puis retient le nom du joueur et ton adresse. Pour jouer : **`LANCER_JOUEUR.bat`**. → [Côté joueur](./installation/joueur/)

3. **Essai sans Valorant**

   L'observateur lance le simulateur, les joueurs double-cliquent sur `LANCER_JOUEUR.bat` :

   ```powershell
   python simulateur.py --joueurs Alice,Bob,Chloe
   ```

   On rapproche et on éloigne les points : le volume doit suivre. → [Simulateur](./utilisation/simulateur/)

4. **Calibrer la minimap (une fois par map)**

   ```powershell
   python calibrer.py --map ascent
   ```

   → [Côté observateur](./installation/observateur/)

5. **La partie**

   ```powershell
   python observateur.py --map ascent --joueurs Alice,Bob,Chloe
   ```

   Ouvre **http://127.0.0.1:8080** et place chaque joueur d'un clic sur son icône. → [Panneau de contrôle](./utilisation/panneau/)

:::

::: warning Le même nom partout
Le nom donné à `joueur.py --nom` doit être celui que l'observateur utilise (`--joueurs`). Les majuscules et les espaces en trop ne comptent pas (`alice` = `Alice`), mais une faute de frappe, si : le panneau la signale.
:::
