# Proximity Chat pour VALORANT

Chat vocal de proximité pour jouer entre potes (Loup-Garou, cache-cache…) : plus vous
êtes proches sur la carte, plus vous vous entendez fort.

**Site :** https://proximitychat.fr

## Comment ça marche

1. Sur le site, un joueur **crée un salon** et partage le code (6 caractères). Les autres le
   **rejoignent** avec le code et un pseudo. La voix passe par le navigateur.
2. Chaque joueur lance le **logiciel Proximity Chat** (Windows). Il se relie tout seul au salon
   ouvert dans le navigateur (sinon : taper le code de liaison affiché sur le site).
3. Le logiciel lit **sa propre minimap** à l'écran, 4 fois par seconde, et envoie sa position au
   salon. Le serveur calcule qui entend qui, et à quel volume.

Réglages de la minimap dans VALORANT (Paramètres → Général → Minimap) :
**Rotation : fixe**, **Garder le joueur au centre : désactivé**, zoom assez petit pour voir
**toute la carte**. L'assistant du logiciel les montre au premier lancement.

## Ce que fait le logiciel, et ce qu'il ne fait pas

- Il capture **seulement le coin de l'écran où se trouve la minimap** (lecture d'écran) et le
  traite sur ton PC.
- Il envoie seulement ta **position sur la carte** (en mètres) et un état (minimap détectée,
  position OK…). Les autres joueurs ne reçoivent **jamais ta position**, seulement les volumes.
- Il ne lit **jamais** la mémoire du jeu, n'injecte rien, ne lit pas le réseau du jeu et ne
  simule ni clavier ni souris.
- Chaque version de l'installateur est analysée par **Microsoft Defender** et **VirusTotal**
  (plus de 70 antivirus). Les résultats et l'empreinte SHA-256 sont sur la page
  [Sécurité](https://proximitychat.fr/verifier), où tu peux aussi
  vérifier ton fichier téléchargé directement dans ton navigateur.
- **Riot Games n'a pas validé officiellement ce logiciel** : tu l'utilises sous ta responsabilité.
  Projet de fans, non affilié à Riot Games. VALORANT est une marque de Riot Games, Inc.
- Les formes des cartes (`logiciel/cartes`) viennent des minimaps du jeu, via le projet communautaire
  valorant-api.com (`installateur/telecharger_cartes.py`). Elles appartiennent à Riot Games.

## Organisation du code

| Dossier | Rôle |
|---|---|
| `site/public/` | Le site (page d'accueil, page salon et voix WebRTC) |
| `serveur/` | Le serveur Cloudflare (Workers + Durable Objects) : salons, mise en relation, volumes |
| `logiciel/` | Le logiciel joueur (Python) : capture, calage de la minimap, position, liaison |
| `logiciel/ui/` | La fenêtre du logiciel (assistant, état) |
| `logiciel/cartes/` | Les références des cartes (sol de chaque carte) |
| `installateur/` | Fabrication de l'exe (PyInstaller) et de l'installateur (Inno Setup) |
| `prototype/` | Essais et mesures de précision |
| `tests/`, `serveur/tests/` | Tests automatiques |

L'ancienne version (observateur, Mumble, bot Discord) est encore dans `proximite/` et les
scripts à la racine.

## Développer

```powershell
# Serveur et site en local (http://127.0.0.1:8787)
npm install
npx wrangler dev --port 8787

# Logiciel joueur (Python 3.12)
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m logiciel.app --serveur http://127.0.0.1:8787

# Tests
.\.venv\Scripts\python -m unittest discover tests
npm test        # avec le serveur local lancé

# Installateur : dist\ProximityChat-Setup.exe (Inno Setup 6 requis), puis analyse antivirus
# (Defender + VirusTotal) publiée dans site\public\securite.json
powershell -ExecutionPolicy Bypass -File installateur\construire.ps1

# Clé d'API VirusTotal (une seule fois, gardée chiffrée sur ce PC, jamais dans git)
powershell -ExecutionPolicy Bypass -File installateur\cle_virustotal.ps1
```

Publier une version : joindre `dist\ProximityChat-Setup.exe` à une *release* GitHub (le site
renvoie vers la dernière), et pousser en même temps le `securite.json` de **ce même fichier** :
sinon la page Sécurité annoncerait une empreinte différente.

Le relais TURN de Cloudflare (pour les réseaux qui bloquent les connexions directes) s'active en
ajoutant les secrets `TURN_KEY_ID` et `TURN_KEY_API_TOKEN` au Worker.

## Licence

MIT, voir [LICENSE](LICENSE).
