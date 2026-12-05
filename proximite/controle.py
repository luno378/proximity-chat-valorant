"""Ce que l'organisateur contrôle pendant la partie : modes de jeu et état des joueurs.

Modes (pour toute la partie) :
  - "proximite" : chacun entend selon la distance (le mode normal)
  - "tous"      : tout le monde s'entend à plein volume (discussion de village, vote...)
  - "silence"   : personne ne s'entend en proximité (nuit, pause...)
État de chaque joueur :
  - "vivant" : suit le mode
  - "mort"   : mis à l'écart, n'entend personne et personne ne l'entend en proximité
             (sauf si les réglages du son disent que les morts s'entendent / écoutent)

Les commandes arrivent du panneau web (autre fil d'exécution) : elles sont mises en file et
appliquées par la boucle principale, entre deux captures. Rien n'est modifié en même temps
par deux fils.
"""

import json
import math
import queue
import re
import secrets
import string
import threading
from pathlib import Path

from proximite.reseau import nom_normalise

MODES = ("proximite", "tous", "silence")
ETATS = ("vivant", "mort")
POINT_COMMUN = (0.5, 0.5)    # mode "tous" : tout le monde au même endroit = plein volume
RAYON_CLIC = 0.07            # un clic attribue l'icône la plus proche, à moins de 7 % de carte
ESSAIS_CLIC = 8              # icône pas vue à cette capture : on réessaie (8 captures = 2 s)
RAYON_CROIX = 0.04           # une croix (mort) à moins de 4 % de la dernière position d'un joueur
OUBLI_CROIX = 30             # captures sans voir une croix avant de l'oublier (nouvelle manche)

# Réglages du son de proximité (salon vocal du navigateur), modifiables depuis le panneau
COURBES = ("douce", "lineaire", "forte")
SON_DEFAUT = {
    "plein": 2.0,             # plein volume jusqu'à cette distance (mètres)
    "portee": 6.0,            # plus rien au-delà (mètres)
    "courbe": "lineaire",     # comment le son baisse entre les deux
    "morts_entre_eux": False,  # les morts s'entendent entre eux (plein volume)
    "morts_ecoutent": False,   # les morts entendent les vivants (sans être entendus)
}
CODE_FORME = re.compile(r"[A-Za-z0-9_-]{4,32}")   # code du salon : lettres, chiffres, - et _
JOUEURS_MAX = 24             # sécurité : le lien du salon est public, on ne laisse pas remplir la liste
PORTEE_MAX = 60.0            # la carte fait ~120 m : au-delà, autant passer en mode "tous"


def verifier_son(changements: dict, actuel: dict) -> tuple[dict | None, str | None]:
    """Réglages du son -> (nouveaux réglages complets, None) ou (None, message d'erreur)."""
    nouveau = dict(actuel)
    for cle in ("plein", "portee"):
        if cle in changements:
            try:
                valeur = float(changements[cle])
            except (TypeError, ValueError):
                return None, f"{cle} : nombre attendu"
            if not math.isfinite(valeur) or not 0 <= valeur <= PORTEE_MAX:
                return None, f"{cle} : entre 0 et {PORTEE_MAX:g} m"
            nouveau[cle] = round(valeur, 2)
    if "courbe" in changements:
        if changements["courbe"] not in COURBES:
            return None, f"courbe inconnue (possibles : {', '.join(COURBES)})"
        nouveau["courbe"] = changements["courbe"]
    for cle in ("morts_entre_eux", "morts_ecoutent"):
        if cle in changements:
            if not isinstance(changements[cle], bool):
                return None, f"{cle} : oui ou non attendu"
            nouveau[cle] = changements[cle]
    if nouveau["portee"] < 0.5:
        return None, "portée trop petite (0,5 m minimum)"
    if nouveau["plein"] >= nouveau["portee"]:
        # on garde la valeur qui vient de changer, on ajuste l'autre
        if "plein" in changements and "portee" not in changements:
            nouveau["portee"] = min(PORTEE_MAX, nouveau["plein"] + 0.5)
            if nouveau["plein"] >= nouveau["portee"]:
                nouveau["plein"] = nouveau["portee"] - 0.5
        else:
            nouveau["plein"] = max(0.0, nouveau["portee"] - 0.5)
    return nouveau, None


class Controle:
    def __init__(self, joueurs=(), fichier_son: Path | None = None, fichier_salon: Path | None = None):
        """fichier_son / fichier_salon : où retenir les réglages du son et le code du salon
        d'un lancement à l'autre (None = nulle part)."""
        self.verrou = threading.Lock()
        self.joueurs: list[str] = []
        self.mode = "proximite"
        self.etats: dict[str, str] = {}
        self.commandes: queue.Queue = queue.Queue()
        self.croix: list[list] = []   # croix déjà utilisées : [nx, ny, captures sans la voir]
        self.son: dict = dict(SON_DEFAUT)
        self.fichier_son = fichier_son
        self._charger_son()
        self.code: str | None = None       # code du salon vocal (None = ouvert à tous)
        self.lien_salon: str | None = None # lien du salon, sans le code (donné par ouvrir_salon)
        self.fichier_salon = fichier_salon
        self._charger_salon()
        for nom in joueurs:
            self._ajouter(nom)

    # --- appelé depuis n'importe quel fil (panneau web) ---------------------------------

    def envoyer(self, commande: dict) -> str | None:
        """Vérifie une commande et la met en file. Renvoie un message d'erreur, ou None."""
        action = commande.get("action")
        if action == "mode":
            if commande.get("valeur") not in MODES:
                return f"mode inconnu (possibles : {', '.join(MODES)})"
        elif action == "etat":
            if commande.get("valeur") not in ETATS or not self._connu(commande.get("nom")):
                return "joueur ou état inconnu"
        elif action == "attribuer":
            try:
                nx, ny = float(commande["nx"]), float(commande["ny"])
            except (KeyError, TypeError, ValueError):
                return "position manquante"
            if not (math.isfinite(nx) and math.isfinite(ny)) or not self._connu(commande.get("nom")):
                return "joueur ou position invalide"
        elif action in ("retirer", "supprimer"):
            if not self._connu(commande.get("nom")):
                return "joueur inconnu"
        elif action == "ajouter":
            nom = " ".join(str(commande.get("nom", "")).split())
            if not nom or len(nom) > 32:
                return "nom vide ou trop long (32 caractères max)"
            with self.verrou:
                plein = self._vrai_nom(nom) is None and len(self.joueurs) >= JOUEURS_MAX
            if plein:
                return f"trop de joueurs ({JOUEURS_MAX} au plus) : supprime ceux qui ne jouent pas"
        elif action == "code":
            if commande.get("valeur") not in ("nouveau", "aucun", "choisir"):
                return "valeur inconnue (nouveau, aucun ou choisir)"
            if commande["valeur"] == "choisir" and not CODE_FORME.fullmatch(str(commande.get("code", "")).strip()):
                return "code : 4 à 32 lettres ou chiffres (sans espace ni accent)"
        elif action == "son":
            with self.verrou:
                _, erreur = verifier_son(commande, self.son)
            if erreur:
                return erreur
        else:
            return "action inconnue"
        self.commandes.put(dict(commande))
        return None

    def instantane(self) -> dict:
        with self.verrou:
            return {"mode": self.mode, "joueurs": list(self.joueurs), "etats": dict(self.etats),
                    "son": dict(self.son), "code": self.code, "lien_salon": self.lien_salon}

    def definir_code(self, code: str | None) -> None:
        """Change le code du salon tout de suite (--code au démarrage). None = ouvert à tous."""
        code = (code or "").strip() or None
        if code is not None and not CODE_FORME.fullmatch(code):
            raise SystemExit("--code : 4 à 32 lettres ou chiffres (sans espace ni accent).")
        with self.verrou:
            self.code = code
            self._sauver_salon()

    @staticmethod
    def nouveau_code() -> str:
        """10 caractères au hasard, faciles à lire (pas de 0/o, 1/l)."""
        lettres = "".join(c for c in string.ascii_lowercase + string.digits if c not in "0o1l")
        return "".join(secrets.choice(lettres) for _ in range(10))

    def regler_son(self, changements: dict) -> str | None:
        """Change les réglages du son tout de suite (au démarrage). Renvoie une erreur, ou None."""
        with self.verrou:
            nouveau, erreur = verifier_son(changements, self.son)
            if nouveau:
                self.son = nouveau
        return erreur

    # --- appelé par la boucle principale ------------------------------------------------

    def traiter(self, suivi, detections, placer_libre=None, supprimer_libre=None) -> list[str]:
        """Applique les commandes en attente. Renvoie des messages pour la console.

        placer_libre(nom, nx, ny) : si fourni (simulateur), "attribuer" place le joueur à
        l'endroit cliqué au lieu de chercher une icône ; "ajouter" l'ajoute aussi au simulateur.
        supprimer_libre(nom) : si fourni (simulateur), "supprimer" l'enlève aussi du simulateur.
        """
        messages, a_reessayer = [], []
        while True:
            try:
                commande = self.commandes.get_nowait()
            except queue.Empty:
                for commande in a_reessayer:   # aux captures suivantes
                    self.commandes.put(commande)
                return messages
            action = commande["action"]
            with self.verrou:
                if action in ("etat", "attribuer") and self._vrai_nom(commande.get("nom")) is None:
                    # Supprimé entre le clic et maintenant (✕, autre onglet) : on ignore
                    messages.append(f"{commande.get('nom')} : joueur supprimé entre-temps, commande ignorée")
                    continue
                if action == "mode":
                    self.mode = commande["valeur"]
                    messages.append(f"Mode : {self.mode}")
                elif action == "etat":
                    nom = self._vrai_nom(commande["nom"])
                    self.etats[nom] = commande["valeur"]
                    messages.append(f"{nom} : {commande['valeur']}")
                elif action == "ajouter":
                    nom = self._ajouter(commande["nom"])
                    if nom is None:
                        messages.append(f"Pas ajouté : déjà {JOUEURS_MAX} joueurs")
                        continue
                    if placer_libre:
                        placer_libre(nom, 0.5, 0.5)
                    messages.append(f"Joueur ajouté : {nom}")
                elif action == "son":
                    nouveau, _ = verifier_son(commande, self.son)
                    if nouveau:
                        self.son = nouveau
                        self._sauver_son()
                        messages.append(f"Son : plein volume jusqu'à {nouveau['plein']:g} m, "
                                        f"plus rien après {nouveau['portee']:g} m ({nouveau['courbe']})")
                elif action == "code":
                    if commande["valeur"] == "nouveau":
                        self.code = self.nouveau_code()
                    elif commande["valeur"] == "choisir":
                        self.code = str(commande["code"]).strip()
                    else:
                        self.code = None
                    self._sauver_salon()
                    messages.append("Salon vocal : nouveau code (envoie le nouveau lien aux joueurs)" if self.code
                                    else "Salon vocal : plus de code, ouvert à tous ceux qui ont le lien")
                elif action == "supprimer":
                    nom = self._vrai_nom(commande["nom"])
                    if nom is None:
                        continue   # déjà supprimé (double clic)
                    self.joueurs.remove(nom)
                    self.etats.pop(nom, None)
                    if suivi is not None:
                        suivi.retirer(nom)
                    if supprimer_libre:
                        supprimer_libre(nom)
                    messages.append(f"Joueur supprimé : {nom}")
                elif action == "retirer":
                    nom = self._vrai_nom(commande["nom"])
                    if nom is None:
                        continue
                    if suivi is not None:
                        suivi.retirer(nom)
                    messages.append(f"{nom} n'est plus placé")
                elif action == "attribuer" and placer_libre:
                    nom = self._vrai_nom(commande["nom"])
                    placer_libre(nom, min(1.0, max(0.0, float(commande["nx"]))),
                                 min(1.0, max(0.0, float(commande["ny"]))))
                    messages.append(f"{nom} déplacé")
                elif action == "attribuer":
                    nom = self._vrai_nom(commande["nom"])
                    cible = _plus_proche(detections, float(commande["nx"]), float(commande["ny"]))
                    if cible is None and commande.get("essais", 0) < ESSAIS_CLIC:
                        # L'icône clignote parfois (cônes de vision, carte transparente) : on
                        # réessaie aux captures suivantes avant d'abandonner
                        a_reessayer.append(dict(commande, essais=commande.get("essais", 0) + 1))
                    elif cible is None:
                        messages.append(f"Pas d'icône à cet endroit pour {nom} : clique bien sur son icône "
                                        f"(grande carte ouverte, touche M)")
                    else:
                        suivi.attribuer(nom, cible)
                        messages.append(f"{nom} placé")

    def morts_vues(self, croix, pistes: dict, vus: dict) -> list[str]:
        """Grande carte : une croix apparaît là où un joueur a disparu -> il est mort.

        croix : détections "mort" (avec nx, ny, couleur) ; pistes : Suivi.pistes ;
        vus : joueurs vus vivants à cette capture (ceux-là ne peuvent pas être morts).
        Chaque croix ne sert qu'une fois : si l'organisateur remet le joueur vivant, la croix
        restée sur la carte ne le retue pas. Renvoie des messages pour la console.
        """
        messages = []
        for ancienne in self.croix:
            ancienne[2] += 1
        for c in croix:
            deja = next((a for a in self.croix if math.hypot(a[0] - c.nx, a[1] - c.ny) < RAYON_CROIX / 2), None)
            if deja:
                deja[0], deja[1], deja[2] = c.nx, c.ny, 0
                continue
            self.croix.append([c.nx, c.ny, 0])
            with self.verrou:
                candidats = [(math.hypot(p.nx - c.nx, p.ny - c.ny), p.nom) for p in pistes.values()
                             if p.nom not in vus and p.couleur in (c.couleur, "inconnue")
                             and self.etats.get(self._vrai_nom(p.nom) or p.nom) != "mort"]
                candidats = [t for t in candidats if t[0] <= RAYON_CROIX]
                if candidats:
                    nom = self._vrai_nom(min(candidats)[1]) or min(candidats)[1]
                    self.etats[nom] = "mort"
                    messages.append(f"{nom} : mort (croix sur la carte)")
        self.croix = [a for a in self.croix if a[2] <= OUBLI_CROIX]
        return messages

    def appliquer(self, positions: dict) -> tuple[dict, set]:
        """Positions vues -> (positions à envoyer, joueurs à mettre "loin")."""
        with self.verrou:
            morts = {nom for nom, etat in self.etats.items() if etat == "mort"}
            mode, joueurs = self.mode, list(self.joueurs)
        morts_norm = {nom_normalise(n) for n in morts}
        vivants = {nom: p for nom, p in positions.items() if nom_normalise(nom) not in morts_norm}
        tout_le_monde = set(joueurs) | set(positions)
        if mode == "silence":
            return {}, tout_le_monde
        if mode == "tous":
            vivants_tous = {nom for nom in tout_le_monde if nom_normalise(nom) not in morts_norm}
            return {nom: POINT_COMMUN for nom in vivants_tous}, morts
        return vivants, morts

    # --- interne -------------------------------------------------------------------------

    def _charger_son(self) -> None:
        if not self.fichier_son or not Path(self.fichier_son).exists():
            return
        try:
            garde = json.loads(Path(self.fichier_son).read_text(encoding="utf-8"))
            nouveau, erreur = verifier_son(garde if isinstance(garde, dict) else {}, self.son)
        except (OSError, ValueError) as e:
            nouveau, erreur = None, str(e)
        if nouveau:
            self.son = nouveau
        else:
            print(f"Réglages du son illisibles ({self.fichier_son} : {erreur}), réglages de départ.")

    def _sauver_son(self) -> None:
        if not self.fichier_son:
            return
        try:
            chemin = Path(self.fichier_son)
            chemin.parent.mkdir(parents=True, exist_ok=True)
            temporaire = chemin.with_suffix(".tmp")   # écrit à côté puis remplacé : jamais à moitié écrit
            temporaire.write_text(json.dumps(self.son, ensure_ascii=False, indent=2), encoding="utf-8")
            temporaire.replace(chemin)
        except OSError as e:
            print(f"Impossible d'enregistrer les réglages du son ({e}).")

    def _charger_salon(self) -> None:
        if not self.fichier_salon or not Path(self.fichier_salon).exists():
            return
        try:
            garde = json.loads(Path(self.fichier_salon).read_text(encoding="utf-8"))
            code = garde.get("code") if isinstance(garde, dict) else None
        except (OSError, ValueError) as e:
            print(f"Code du salon illisible ({self.fichier_salon} : {e}) : salon sans code.")
            return
        if code is None or (isinstance(code, str) and CODE_FORME.fullmatch(code)):
            self.code = code

    def _sauver_salon(self) -> None:
        if not self.fichier_salon:
            return
        try:
            chemin = Path(self.fichier_salon)
            chemin.parent.mkdir(parents=True, exist_ok=True)
            temporaire = chemin.with_suffix(".tmp")
            temporaire.write_text(json.dumps({"code": self.code}, indent=2), encoding="utf-8")
            temporaire.replace(chemin)
        except OSError as e:
            print(f"Impossible d'enregistrer le code du salon ({e}).")

    def _connu(self, nom) -> bool:
        with self.verrou:
            return self._vrai_nom(nom) is not None

    def _vrai_nom(self, nom):
        cle = nom_normalise(nom or "")
        return next((j for j in self.joueurs if nom_normalise(j) == cle), None)

    def _ajouter(self, nom: str) -> str | None:
        nom = " ".join(str(nom).split())
        existant = self._vrai_nom(nom)
        if existant:
            return existant
        if len(self.joueurs) >= JOUEURS_MAX:
            return None
        self.joueurs.append(nom)
        self.etats.setdefault(nom, "vivant")
        return nom


def _plus_proche(detections, nx, ny):
    meilleure, distance_min = None, RAYON_CLIC
    for d in detections:
        distance = math.hypot(d.nx - nx, d.ny - ny)
        if distance <= distance_min:
            meilleure, distance_min = d, distance
    return meilleure
