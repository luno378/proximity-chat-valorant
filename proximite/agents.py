"""Les agents de Valorant : leur icône (data/agents/*.png) et son « empreinte » de couleurs.

L'organisateur dit dans le panneau « Luno joue Skye » : le suivi compare alors chaque icône de
la carte à l'empreinte de Skye, qui ne bouge jamais (contrairement au portrait appris pendant la
partie, qui peut se brouiller quand les joueurs sont collés).

Mesuré sur une vraie partie : la Skye de la carte est à 0,26 de l'icône de Skye (l'agent suivant
le plus proche à 0,41) ; un Gekko à 0,32 (le suivant à 0,50).

Les icônes viennent de valorant-api.com (réduites à 96 px).
"""

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .grande_carte import empreinte_portrait

DOSSIER = Path(__file__).resolve().parent.parent / "data" / "agents"
TAILLE = 22   # diamètre d'une icône sur la grande carte, en pixels (à peu près)
FOND = 90     # gris derrière le portrait sur la carte


@lru_cache(maxsize=1)
def liste_agents() -> dict:
    """{identifiant: nom affiché}, ex. {"kayo": "KAY/O", "skye": "Skye"}. Vide si le dossier manque."""
    try:
        noms = json.loads((DOSSIER / "agents.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {s: n for s, n in sorted(noms.items(), key=lambda t: t[1].casefold())
            if isinstance(s, str) and s.isalnum() and (DOSSIER / f"{s}.png").exists()}


def fichier_icone(agent: str) -> Path | None:
    """Chemin de l'icône d'un agent connu (jamais un chemin choisi par quelqu'un d'autre)."""
    return DOSSIER / f"{agent}.png" if agent in liste_agents() else None


@lru_cache(maxsize=64)
def empreinte_agent(agent: str) -> np.ndarray | None:
    """Empreinte de couleurs de l'icône de l'agent, comme si elle était sur la carte."""
    fichier = fichier_icone(agent)
    if fichier is None:
        return None
    # cv2.imread ne sait pas lire les chemins avec des accents (« proximité ») : on passe par numpy
    image = cv2.imdecode(np.fromfile(str(fichier), np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3:
        return None
    image = cv2.resize(image, (TAILLE, TAILLE), interpolation=cv2.INTER_AREA).astype(float)
    if image.shape[2] == 4:   # posée sur le gris de la carte (la transparence)
        alpha = image[..., 3:] / 255
        image = image[..., :3] * alpha + FOND * (1 - alpha)
    hsv = cv2.cvtColor(image.astype(np.uint8), cv2.COLOR_BGR2HSV)
    return empreinte_portrait(hsv, TAILLE / 2, TAILLE / 2, TAILLE / 2)


@lru_cache(maxsize=1)
def toutes_les_empreintes() -> dict:
    """{agent: empreinte} pour les 30 agents : pour savoir si une icône ressemble PLUS à un
    autre agent (même un qui n'est pas dans le salon : ennemis, coéquipiers hors salon)."""
    empreintes = {a: empreinte_agent(a) for a in liste_agents()}
    return {a: e for a, e in empreintes.items() if e is not None}
