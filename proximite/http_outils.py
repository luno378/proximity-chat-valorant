"""Petits outils communs aux deux serveurs web (panneau et salon vocal).

lire_json : lit le corps d'une requête POST en entier, même quand on le refuse. Sinon, avec une
connexion qui reste ouverte, le reste du corps serait lu comme une nouvelle requête (mélange).
hote_local : vrai si l'adresse demandée est ce PC ou une adresse IP (pas un nom de site web).
"""

import ipaddress
import json


def lire_json(requete, maximum: int) -> tuple[int, dict | None]:
    """(200, message) si tout va bien, sinon (code d'erreur HTTP, None)."""
    if requete.headers.get("Transfer-Encoding"):   # corps en morceaux : on ne gère pas, on coupe
        requete.close_connection = True
        return 411, None
    try:
        longueur = int(requete.headers.get("Content-Length", 0))
    except ValueError:
        longueur = -1
    if longueur < 0 or longueur > maximum:
        requete.close_connection = True   # on ne lit pas un corps géant : on ferme la connexion
        return 413, None
    corps = requete.rfile.read(longueur)
    type_contenu = requete.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if type_contenu != "application/json":   # bloque les formulaires envoyés par d'autres sites
        return 415, None
    try:
        message = json.loads(corps)
    except (ValueError, RecursionError):   # RecursionError : JSON piégé ([[[[[[...)
        return 400, None
    if not isinstance(message, dict):
        return 400, None
    return 200, message


def hote_local(entete: str | None) -> bool:
    """L'en-tête Host vise-t-il ce PC (localhost) ou une adresse IP ? Un site web piégé qui
    se fait passer pour 127.0.0.1 (« DNS rebinding ») envoie son propre nom : refusé."""
    hote = (entete or "").strip().lower()
    if hote.startswith("["):   # IPv6 : [::1]:8080
        hote = hote[1:hote.find("]")] if "]" in hote else ""
    elif hote.count(":") == 1:
        hote = hote.split(":")[0]
    if hote == "localhost":
        return True
    try:
        ipaddress.ip_address(hote)
        return True
    except ValueError:
        return False
