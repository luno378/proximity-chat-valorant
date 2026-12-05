"""Serveur relais (TURN) pour le salon vocal : facultatif.

Sans relais, les voix vont directement d'un navigateur à l'autre. Certaines connexions
l'empêchent (partage 4G/5G, certaines box, réseaux d'école ou d'entreprise) : ce joueur
n'entend alors personne. Avec un relais, le navigateur essaie d'abord en direct, et passe
par le relais seulement si le direct ne marche pas (tout seul, rien à faire pour les joueurs).

Réglage : fichier config/turn.json (absent = pas de relais). Deux façons :

1) Cloudflare (gratuit jusqu'à 1000 Go par mois) : identifiants temporaires créés à la demande,
   la clé secrète ne quitte jamais le PC de l'organisateur.
   {"cloudflare": {"key_id": "...", "api_token": "..."}}

2) Identifiants fixes (metered.ca, ton propre serveur coturn...) :
   {"urls": ["turn:exemple.com:3478", "turns:exemple.com:443?transport=tcp"],
    "username": "...", "credential": "..."}
   Attention : ces identifiants sont envoyés aux joueurs qui entrent dans le salon (avec le code).
"""

import json
import threading
import time
import urllib.request

CLOUDFLARE_URL = "https://rtc.live.cloudflare.com/v1/turn/keys/{}/credentials/generate-ice-servers"
DUREE = 24 * 3600          # durée de vie des identifiants Cloudflare (secondes)
RENOUVELER = 12 * 3600     # on en redemande avant qu'ils expirent
REESSAYER = 60             # après un échec, on réessaie au plus une fois par minute


class ErreurRelais(Exception):
    pass


def _liste_urls(valeur) -> list[str]:
    urls = [valeur] if isinstance(valeur, str) else valeur
    if not isinstance(urls, list) or not urls or not all(isinstance(u, str) for u in urls):
        raise ErreurRelais("« urls » doit être une adresse ou une liste d'adresses")
    for u in urls:
        if not u.startswith(("turn:", "turns:", "stun:")):
            raise ErreurRelais(f"adresse « {u} » : elle doit commencer par turn:, turns: ou stun:")
    return urls


def lire_reglage(donnees) -> dict:
    """Vérifie le contenu de config/turn.json. Renvoie un réglage propre, ou lève ErreurRelais."""
    if not isinstance(donnees, dict):
        raise ErreurRelais("le fichier doit contenir un objet JSON { ... }")
    if "cloudflare" in donnees:
        cf = donnees["cloudflare"]
        if not isinstance(cf, dict) or not all(isinstance(cf.get(c), str) and cf.get(c).strip()
                                               for c in ("key_id", "api_token")):
            raise ErreurRelais("« cloudflare » doit contenir key_id et api_token")
        return {"cloudflare": {"key_id": cf["key_id"].strip(), "api_token": cf["api_token"].strip()}}
    urls = _liste_urls(donnees.get("urls"))
    if any(u.startswith(("turn:", "turns:")) for u in urls):
        if not all(isinstance(donnees.get(c), str) and donnees.get(c) for c in ("username", "credential")):
            raise ErreurRelais("un serveur turn: a besoin de « username » et « credential »")
    serveur = {"urls": urls}
    for cle in ("username", "credential"):
        if isinstance(donnees.get(cle), str):
            serveur[cle] = donnees[cle]
    return {"fixe": [serveur]}


def _serveurs_cloudflare(reponse) -> list[dict]:
    """Réponse de Cloudflare -> liste de serveurs pour le navigateur (formats ancien et nouveau)."""
    serveurs = reponse.get("iceServers") if isinstance(reponse, dict) else None
    if isinstance(serveurs, dict):
        serveurs = [serveurs]
    propres = []
    for s in serveurs or []:
        if isinstance(s, dict) and s.get("urls"):
            propre = {"urls": _liste_urls(s["urls"])}
            for cle in ("username", "credential"):
                if isinstance(s.get(cle), str):
                    propre[cle] = s[cle]
            propres.append(propre)
    if not propres:
        raise ErreurRelais("réponse de Cloudflare sans serveur")
    return propres


class Relais:
    """Donne la liste des serveurs relais à envoyer aux navigateurs (liste vide = pas de relais)."""

    def __init__(self, fichier=None, demander=None, horloge=time.monotonic, sortie=print):
        self.reglage = None
        self.description = "aucun (voix en direct seulement)"
        self._demander = demander or self._demander_cloudflare
        self._horloge = horloge
        self._sortie = sortie
        self._verrou = threading.Lock()
        self._cache: list[dict] = []
        self._cache_jusqua = 0.0
        self._prochain_essai = 0.0
        if fichier is None or not fichier.exists():
            return
        try:
            self.reglage = lire_reglage(json.loads(fichier.read_text(encoding="utf-8")))
        except (OSError, ValueError, ErreurRelais) as erreur:
            sortie(f"Relais (TURN) ignoré : {fichier.name} illisible ({erreur})")
            return
        if "cloudflare" in self.reglage:
            self.description = "Cloudflare"
        else:
            self.description = ", ".join(self.reglage["fixe"][0]["urls"])

    @property
    def actif(self) -> bool:
        return self.reglage is not None

    def serveurs(self) -> list[dict]:
        if self.reglage is None:
            return []
        if "fixe" in self.reglage:
            return self.reglage["fixe"]
        maintenant = self._horloge()
        with self._verrou:
            if self._cache and maintenant < self._cache_jusqua:
                return self._cache
            if maintenant < self._prochain_essai:
                return self._cache   # échec récent : on garde les anciens (ou rien)
            try:
                self._cache = _serveurs_cloudflare(self._demander(self.reglage["cloudflare"]))
                self._cache_jusqua = maintenant + RENOUVELER
            except Exception as erreur:   # réseau coupé, clé fausse... : la voix directe marche quand même
                self._prochain_essai = maintenant + REESSAYER
                self._sortie(f"Relais (TURN) : impossible d'obtenir les identifiants Cloudflare ({erreur})")
            return self._cache

    @staticmethod
    def _demander_cloudflare(cf: dict) -> dict:
        requete = urllib.request.Request(
            CLOUDFLARE_URL.format(cf["key_id"]), method="POST",
            data=json.dumps({"ttl": DUREE}).encode(),
            headers={"Authorization": f"Bearer {cf['api_token']}", "Content-Type": "application/json"})
        with urllib.request.urlopen(requete, timeout=5) as reponse:
            return json.loads(reponse.read(100000))
