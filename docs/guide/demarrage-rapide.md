---
title: Démarrage rapide
permalink: /guide/demarrage-rapide/
---

En résumé, de zéro à la première partie. Chaque étape est détaillée dans les pages *Installation*.

::: steps

1. **Un serveur Mumble pour le groupe**

   Une personne installe *Mumble Server*, ou vous en louez un. Tout le monde rejoint **le même salon**. → [Serveur Mumble](./installation/serveur-mumble/)

2. **Chaque joueur règle Mumble**

   Dans *Configurer > Réglages* : plugin **Link** activé, **« Lier au jeu et transmettre la position »** coché, audio positionnel **6 m / 24 m / 0 %**. → [Côté joueur](./installation/joueur/)

3. **Essai sans Valorant**

   L'observateur lance le simulateur, les joueurs lancent `joueur.py` :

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
