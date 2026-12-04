"""Programme à lancer par CHAQUE joueur, à côté de Mumble.

Il reçoit sa position depuis le PC observateur et la donne à Mumble (plugin Link).
Mumble règle alors le volume des autres joueurs selon la distance.

Exemple :
    python joueur.py --observateur 192.168.1.20 --nom Alice --partie soiree1

  --nom    : ton nom de joueur, EXACTEMENT celui donné à l'observateur
  --partie : le même mot pour tout le monde (seuls ceux qui ont le même s'entendent en proximité)
  --orientation : (essai) gauche/droite selon ta direction de marche au lieu du nord de la carte

Dans Mumble : Configurer > Réglages > Plugins > cocher "Link", et activer
"Lier au jeu et transmettre la position". Voir MUMBLE.md.
Ctrl+C pour quitter.
"""

import argparse
import math
import time

from proximite.mumble_link import POSITION_LOIN, TAILLE_CARTE_M, MumbleLink, vers_metres
from proximite.reseau import PORT_DEFAUT, ClientPositions, nom_normalise

FREQUENCE = 50          # Mumble lit la position 50 fois par seconde
DELAI_ABSENCE = 3.0     # s : sans nouvelle de sa position depuis ce délai -> "loin de tout"
VITESSE_LISSAGE = 12.0  # plus grand = suit plus vite la position reçue (moins lisse)
PAS_ORIENTATION = 1.5   # m : il faut avoir bougé de ça pour changer de direction (évite le tremblement)
VITESSE_ROTATION = 6.0  # plus grand = tourne plus vite vers la nouvelle direction
NORD = (0.0, 0.0, 1.0)  # haut de la minimap


class PositionJoueur:
    """Transforme les messages reçus (quelques fois par seconde) en position fluide (50x/s)."""

    def __init__(self, nom: str, taille_carte: float = TAILLE_CARTE_M,
                 delai_absence: float = DELAI_ABSENCE, vitesse: float = VITESSE_LISSAGE):
        self.nom, self.taille = nom_normalise(nom), taille_carte
        self.delai_absence, self.vitesse = delai_absence, vitesse
        self.actuelle = None        # position lissée, en mètres (None = pas encore vue)
        self.vue_a = None           # dernier instant où on a eu notre position

    def mettre_a_jour(self, positions: dict, age_message: float, maintenant: float, dt: float,
                      loin=()):
        """Renvoie la position (mètres) à donner à Mumble, et un petit état lisible."""
        if age_message < self.delai_absence and self.nom in {nom_normalise(n) for n in loin}:
            self.actuelle, self.vue_a = POSITION_LOIN, None
            return POSITION_LOIN, "mis à l'écart par l'observateur (mort / silence)"
        positions = {nom_normalise(nom): p for nom, p in positions.items()}
        if self.nom in positions and age_message < self.delai_absence:
            cible = vers_metres(*positions[self.nom], self.taille)
            self.vue_a = maintenant - age_message
            if self.actuelle is None or self.actuelle == POSITION_LOIN:
                self.actuelle = cible  # première fois (ou retour) : on saute directement
            else:
                # Rattrapage exponentiel : indépendant de la fréquence d'appel
                k = 1.0 - math.exp(-self.vitesse * dt)
                self.actuelle = tuple(a + k * (c - a) for a, c in zip(self.actuelle, cible))
            return self.actuelle, "vu"
        if self.vue_a is not None and maintenant - self.vue_a < self.delai_absence \
                and self.actuelle is not None:
            return self.actuelle, "perdu (garde la dernière position)"
        self.actuelle = POSITION_LOIN
        return POSITION_LOIN, "absent (loin de tout)"


class Orientation:
    """Devine où regarde le joueur : la direction dans laquelle il marche.

    L'observateur ne voit pas le regard (le cône de vision n'est pas détecté) ; la direction de
    marche est une approximation : juste quand on avance, fausse quand on recule ou qu'on
    marche en crabe. Immobile, on garde la dernière direction.
    """

    def __init__(self, pas: float = PAS_ORIENTATION, vitesse: float = VITESSE_ROTATION):
        self.pas, self.vitesse = pas, vitesse
        self.repere = None       # dernière position où on a mesuré la direction
        self.cible = NORD        # direction de marche mesurée
        self.devant = NORD       # direction donnée à Mumble (tourne doucement vers la cible)

    def mettre_a_jour(self, position, dt: float):
        if position == POSITION_LOIN:
            self.repere, self.cible, self.devant = None, NORD, NORD
            return NORD
        if self.repere is None:
            self.repere = position
        dx, dz = position[0] - self.repere[0], position[2] - self.repere[2]
        longueur = math.hypot(dx, dz)
        if longueur >= self.pas:
            self.cible, self.repere = (dx / longueur, 0.0, dz / longueur), position
        # Rotation douce, par l'angle (cap) : marche aussi pour un demi-tour complet
        actuel = math.atan2(self.devant[0], self.devant[2])
        ecart = math.atan2(self.cible[0], self.cible[2]) - actuel
        ecart = (ecart + math.pi) % (2 * math.pi) - math.pi      # le plus court chemin
        cap = actuel + (1.0 - math.exp(-self.vitesse * dt)) * ecart
        self.devant = (math.sin(cap), 0.0, math.cos(cap))
        return self.devant


def main():
    parser = argparse.ArgumentParser(description="Proximity chat : côté joueur (Mumble Link)")
    parser.add_argument("--observateur", required=True, help="adresse IP du PC observateur")
    parser.add_argument("--port", type=int, default=PORT_DEFAUT)
    parser.add_argument("--nom", required=True, help="ton nom de joueur (comme chez l'observateur)")
    parser.add_argument("--partie", default="valorant-proximite",
                        help="même valeur pour tous les joueurs de la partie")
    parser.add_argument("--taille-carte", type=float, default=TAILLE_CARTE_M,
                        help="largeur de la carte en mètres (même valeur pour tous)")
    parser.add_argument("--orientation", action="store_true",
                        help="(essai) voix à gauche/droite selon ta direction de marche")
    args = parser.parse_args()

    # Le contexte contient la taille de carte : des réglages différents = pas de proximité
    # entre eux (plutôt que des distances fausses).
    contexte = f"{args.partie}|{args.taille_carte:g}"
    lien = MumbleLink(identite=args.nom, contexte=contexte)
    client = ClientPositions(args.observateur, args.port, nom=args.nom)
    suivi = PositionJoueur(args.nom, args.taille_carte)
    orientation = Orientation() if args.orientation else None
    print(f"Joueur '{args.nom}', partie '{args.partie}'. Connexion à {args.observateur}:{args.port}...")

    periode = 1.0 / FREQUENCE
    precedent = time.monotonic()
    dernier_affichage, dernier_etat = 0.0, None
    try:
        while True:
            maintenant = time.monotonic()
            positions, loin, age = client.dernier_message()
            position, etat = suivi.mettre_a_jour(positions, age, maintenant, maintenant - precedent, loin)
            devant = orientation.mettre_a_jour(position, maintenant - precedent) if orientation else NORD
            lien.ecrire(position, devant)
            precedent = maintenant
            etat_complet = f"{'connecté' if client.connecte else 'NON connecté'} - {etat}"
            if etat_complet != dernier_etat or maintenant - dernier_affichage > 10:
                x, _, z = position
                coords = "" if position == POSITION_LOIN else f" x={x:.1f} m, z={z:.1f} m"
                print(f"[{time.strftime('%H:%M:%S')}] {etat_complet}{coords}")
                dernier_affichage, dernier_etat = maintenant, etat_complet
            time.sleep(max(0.0, periode - (time.monotonic() - maintenant)))
    except KeyboardInterrupt:
        print("Arrêt.")
    finally:
        client.fermer()
        lien.fermer()


if __name__ == "__main__":
    main()
