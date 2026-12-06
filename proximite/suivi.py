"""Savoir QUI est chaque icône, d'une capture à l'autre.

Les icônes détectées n'ont pas de nom. Au début, l'observateur clique sur chaque icône pour
lui attribuer un joueur ; ensuite, à chaque capture, chaque joueur nommé est relié à l'icône
la plus proche de l'endroit où il DEVRAIT être (sa position + sa vitesse), de la même couleur.

Ce qui peut mal tourner, et ce qu'on fait :
  - deux joueurs collés : une seule icône visible (l'une cache l'autre). Celui qui n'est plus
    vu, s'il était juste à côté d'une icône vue, est « caché dessous » : il suit cette icône ;
  - un joueur qui disparaît (fumée, menu, icône ratée) : il continue un peu sur sa lancée,
    puis reste à sa dernière position. Il « doit être pas loin » : on le cherche autour, dans
    un rayon qui grandit avec le temps, mais PAS au bout de la carte ;
  - une fausse icône (quelque chose de coloré vu à travers la carte) : un joueur ne peut pas
    sauter dessus, sauf si elle est tout près de là où il devrait être ; et un joueur perdu
    ne la reprend que si elle est là deux captures de suite ;
  - deux joueurs qui se croisent : chacun garde sa direction de marche, la prédiction évite
    l'échange des noms.

Les distances sont en fraction de largeur de carte (la carte fait environ 120 m) et les
temps en captures (4 par seconde par défaut).
"""

import math
from dataclasses import dataclass, field

import numpy as np


def toutes_les_empreintes() -> dict:
    from .agents import toutes_les_empreintes as empreintes   # (OpenCV chargé seulement si besoin)
    return empreintes()


DEPLACEMENT_MAX = 0.04   # écart toléré avec la position prévue, à chaque capture (~5 m)
CROISSANCE = 0.02        # + ça par capture sans le voir (~2,5 m : il marche quelque part)
LIMITE_MAX = 0.25        # jamais plus loin que ça (~30 m) : pas de saut au bout de la carte
MEME_ICONE = 0.01        # deux positions plus proches que ça = la même icône
SOUS_UNE_AUTRE = 0.035   # un joueur perdu à moins de ça d'une icône vue = caché dessous (~4 m)
CONFIRMATION = 0.03      # une icône « confirmée » était déjà là (à ça près) à la capture d'avant
ELAN = 4                 # captures pendant lesquelles un joueur perdu continue sur sa lancée
OUBLI = 40               # captures sans le voir avant d'oublier sa position (~10 s)
GARDER_VOIX = 240        # ... mais pour la voix, un joueur perdu (pas mort) reste entendu à sa
                         # dernière position pendant ~1 min, au lieu de devenir muet au bout de 10 s
# Portrait de l'agent : chaque joueur a sa tête (un seul exemplaire de chaque agent par équipe)
PORTRAIT_DIFFERENT = 0.6  # plus que ça : sûrement pas le même agent (mesuré : même 0,21-0,47, autre 0,66+)
PORTRAIT_SUR = 0.45       # moins que ça : sûrement le même agent
POIDS_PORTRAIT = 0.05     # dans le choix : 0,1 d'écart de portrait vaut 0,005 de distance
LIMITE_PORTRAIT = 0.45    # perdu, mais reconnu à son portrait : on peut le retrouver jusque-là (~55 m)
APPRENTISSAGE = 0.1       # le portrait de référence s'ajuste doucement (transparence de la carte...)
# Remettre les bons noms après un mélange : deux joueurs qui viennent d'être collés, dont les
# icônes sont de nouveau nettes, et dont les portraits collent MIEUX une fois échangés
CONTACT = 0.07            # deux joueurs plus proches que ça (~8 m) sont « en contact »
SOUVENIR_CONTACT = 40     # ... et peuvent être rééchangés pendant 40 captures (~10 s) après
ICONE_NETTE = 0.035       # aucune autre icône à moins de ça : le portrait n'est pas mélangé
MARGE_ECHANGE = 0.12      # les portraits doivent coller nettement mieux une fois échangés
PREUVES_ECHANGE = 3       # ... et ce, 3 captures de suite
# Objets posés (tourelle, caméra, piège...) : icône sans nom qui ne bouge pas. Un joueur perdu
# ne la reprend que si son portrait est vraiment reconnu (une tourelle n'a pas sa tête).
OBJET_PRES = 0.012        # même endroit (à ça près) d'une capture à l'autre
OBJET_CAPTURES = 8        # immobile et sans nom pendant 8 captures (~2 s) : c'est un objet
OBJET_OUBLI = 8           # plus vu à cet endroit pendant 8 captures : on l'oublie
# Retrouvailles : un joueur perdu (mort puis nouvelle manche, téléporté au spawn, changement
# d'équipe, déplacé par l'organisateur...) reprend une icône sans nom N'IMPORTE OÙ sur la carte
# si son portrait colle. Mesuré sur de vraies captures : même agent 0,21 à 0,50 (même après un
# changement d'équipe), agents différents 0,62 et plus.
RETROUVE_MEME_EQUIPE = 0.55
RETROUVE_AUTRE_EQUIPE = 0.45   # changement d'équipe : on exige plus (deux Skye, une par équipe)
RETROUVE_OBJET = 0.50         # icône immobile depuis 2 s (tourelle ? joueur qui attend au spawn ?)
MARGE_RETROUVE = 0.08          # et nettement mieux que les autres possibilités (sinon on attend)
PREUVES_RETROUVE = 3           # ... 3 captures de suite au même endroit (~0,75 s)
# Agent choisi dans le panneau (« Luno joue Skye ») : l'icône officielle de l'agent sert de
# portrait de référence, fixe. Mesuré : bon agent 0,26-0,32, agent suivant 0,41-0,50.
RETROUVE_AGENT = 0.45          # pour placer tout seul (ou remettre) un joueur, si en plus...
TOLERANCE_AGENT = 0.03         # ... l'icône ressemble à son agent autant qu'aux 29 autres (à ça près)
MARGE_AGENT = 0.08             # icône nettement plus proche de l'agent d'un autre joueur : pas la sienne
AUTRE_AGENT = 0.12             # agent connu : l'icône ressemble NETTEMENT plus à un des 30 agents (un ennemi…)
MEME_AGENT = 0.05              # deux joueurs avec le même agent (un par équipe) : pas comparés entre eux
# Couleur d'équipe : sur un cône de vision turquoise, l'anneau d'une icône cyan est parfois lu
# rouge (vu en vraie partie : la Clove immobile au spawn, une capture sur deux). Le joueur ne
# change d'équipe qu'après l'avoir vu dans l'autre couleur plusieurs fois de suite.
CHANGE_COULEUR = 3
LISSAGE_VITESSE = 0.5
LISSAGE_REGARD = 0.5     # 1 = direction brute, plus petit = plus lisse
DEMI_TOUR = 100.0        # un changement de regard de plus de 100° doit être vu 2 fois de suite


@dataclass
class Piste:
    nom: str
    nx: float
    ny: float
    couleur: str
    absences: int = 0
    direction: float | None = None   # où il regarde (degrés), la dernière fois qu'on l'a vu
    vx: float = 0.0                  # vitesse (fraction de carte par capture)
    vy: float = 0.0
    cache_par: str | None = None     # caché sous l'icône de ce joueur
    decalage: tuple = (0.0, 0.0)     # ... et à quel point il était à côté (garde son côté)
    vu_x: float | None = None        # là où on l'a VU la dernière fois (pas estimé)
    vu_y: float | None = None
    regard_attente: float | None = field(default=None, repr=False)
    portrait: object = field(default=None, repr=False)   # portrait de référence de son agent
    portrait_vu: object = field(default=None, repr=False)  # portrait vu à cette capture, si l'icône est nette
    fixe: bool = False               # portrait = icône de son agent (choisi dans le panneau) : ne bouge pas
    autre_couleur: tuple = (None, 0)  # (couleur, captures de suite) vue différente de la sienne

    def prevue(self) -> tuple[float, float]:
        """Où il devrait être à la prochaine capture (sur sa lancée, s'il bouge encore)."""
        if self.absences >= ELAN:
            return self.nx, self.ny
        return self.nx + self.vx, self.ny + self.vy


GROUPE_MAX = 7   # au-delà, attribution « le plus proche d'abord » (trop de combinaisons)
EQUIPES = ("rouge", "cyan")   # le jaune (spike, joueur suivi) n'est pas une équipe : neutre


def equipe(couleur) -> str:
    """Couleur d'équipe d'une icône ("rouge", "cyan") ou "inconnue" (jaune compris)."""
    return couleur if couleur in EQUIPES else "inconnue"


def ecart_portraits(a, b) -> float | None:
    """0 = même portrait, 1 = rien à voir (distance de Bhattacharyya). None si l'un manque."""
    if a is None or b is None:
        return None
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.sum() <= 0 or b.sum() <= 0:
        return None
    return float(np.sqrt(max(0.0, 1.0 - np.sqrt(a / a.sum() * b / b.sum()).sum())))


def meilleure_attribution(paires: list) -> dict:
    """[(coût, nom, détection)] -> {nom: détection}.

    Le plus de joueurs retrouvés possible, puis le plus petit total des écarts. On ne cherche
    pas « le plus proche d'abord » : quand deux joueurs collés se séparent, celui qui était
    caché a parfois une icône un peu plus loin, et le plus proche d'abord les échangerait.
    Les joueurs sont traités par groupes (ceux qui se disputent des icônes) : petits groupes.
    """
    voisins: dict = {}
    for cout, nom, i in paires:
        voisins.setdefault(nom, []).append((cout, i))
    # Groupes : joueurs reliés par une icône qu'ils pourraient tous les deux prendre
    groupes, deja = [], set()
    for depart in voisins:
        if depart in deja:
            continue
        groupe, a_voir, icones = [], [depart], set()
        while a_voir:
            nom = a_voir.pop()
            if nom in deja:
                continue
            deja.add(nom)
            groupe.append(nom)
            icones |= {i for _, i in voisins[nom]}
            a_voir += [n for n in voisins if n not in deja and any(i in icones for _, i in voisins[n])]
        groupes.append(groupe)

    resultat = {}
    for groupe in groupes:
        if len(groupe) > GROUPE_MAX:
            prises = set()
            for cout, nom, i in sorted(p for p in paires if p[1] in groupe):
                if nom not in resultat and i not in prises:
                    resultat[nom] = i
                    prises.add(i)
            continue
        meilleur = [(-1, 0.0), {}]   # ((nombre retrouvés, -total), choix)
        positifs = all(c >= 0 for nom in groupe for c, _ in voisins[nom])

        def essayer(k, prises, total, choix):
            # Branche inutile : même en retrouvant tous les joueurs restants, on ne fera pas mieux
            # (sans ça : presque 1 s par capture avec 7 joueurs collés)
            possible = len(choix) + len(groupe) - k
            if possible < meilleur[0][0] or (positifs and possible == meilleur[0][0]
                                              and -total <= meilleur[0][1]):
                return
            if k == len(groupe):
                score = (len(choix), -total)
                if score > meilleur[0]:
                    meilleur[0], meilleur[1] = score, dict(choix)
                return
            nom = groupe[k]
            for cout, i in voisins[nom]:
                if i not in prises:
                    choix[nom] = i
                    essayer(k + 1, prises | {i}, total + cout, choix)
                    del choix[nom]
            essayer(k + 1, prises, total, choix)   # ou : pas retrouvé cette fois

        essayer(0, frozenset(), 0.0, {})
        resultat.update(meilleur[1])
    return resultat


class Suivi:
    def __init__(self, deplacement_max: float = DEPLACEMENT_MAX, oubli: int = OUBLI):
        self.deplacement_max, self.oubli = deplacement_max, oubli
        self.pistes: dict[str, Piste] = {}
        self.sans_nom: list = []      # détections de la dernière capture non attribuées
        self._precedentes: list = []  # détections de la capture d'avant (pour confirmer)
        self.contacts: dict = {}      # {(nom1, nom2): captures depuis qu'ils étaient collés}
        self.preuves: dict = {}       # {(nom1, nom2): captures de suite où l'échange colle mieux}
        self.echanges: list = []      # [(nom1, nom2)] remis à l'endroit à la dernière capture
        self.objets: list = []        # [[nx, ny, captures vu sans nom, captures pas vu]]
        self.retrouvailles: dict = {} # {nom: (nx, ny, captures de suite)} : en train d'être retrouvé
        self.agents: dict = {}        # {nom: empreinte de l'icône de son agent} (choisi dans le panneau)
        self.places_seuls: list = []  # joueurs placés tout seuls (grâce à leur agent) à la dernière capture
        self.corrections: dict = {}   # {nom: (nx, ny, captures de suite)} : son agent est vu ailleurs
        self.corriges: list = []      # joueurs remis sur la bonne icône (agent) à la dernière capture
        self._ecarts_fixes: list = []   # par icône : {joueur: écart à son agent} (voir _identites)
        self._meilleur_agent: list = [] # par icône : écart au plus ressemblant des 30 agents

    def definir_agent(self, nom: str, empreinte) -> None:
        """L'organisateur dit quel agent joue `nom` (empreinte de l'icône), ou None pour oublier."""
        if empreinte is None:
            self.agents.pop(nom, None)
            if nom in self.pistes:
                self.pistes[nom].fixe = False
            return
        self.agents[nom] = np.asarray(empreinte, float)
        if nom in self.pistes:
            self.pistes[nom].portrait, self.pistes[nom].fixe = self.agents[nom], True

    def attribuer(self, nom: str, detection) -> None:
        """L'observateur dit : "cette icône, c'est `nom`". Remplace une attribution précédente.

        Si un autre joueur était déjà sur cette icône, il perd son nom (une icône = un joueur).
        """
        for autre in [p for p in self.pistes.values() if p.nom != nom
                      and math.hypot(p.nx - detection.nx, p.ny - detection.ny) < MEME_ICONE]:
            # Celui qui était (à tort) sur cette icône n'est pas effacé : il est « perdu », et
            # sera retrouvé ailleurs grâce à son portrait (plus besoin de le replacer à la main)
            autre.absences = max(autre.absences, self.oubli + 1)
            autre.cache_par, autre.vu_x, autre.vu_y = None, None, None
            autre.vx = autre.vy = 0.0
        self.retrouvailles.pop(nom, None)
        self.objets = [o for o in self.objets   # l'organisateur dit que c'est un joueur
                       if math.hypot(o[0] - detection.nx, o[1] - detection.ny) >= OBJET_PRES]
        # Son agent est connu : on garde l'icône de l'agent comme référence (même si on l'a
        # placé sur la mauvaise icône par erreur, sa référence reste juste)
        self.pistes[nom] = Piste(nom, detection.nx, detection.ny, equipe(detection.couleur),
                                 direction=getattr(detection, "direction", None),
                                 portrait=self.agents.get(nom, getattr(detection, "portrait", None)),
                                 vu_x=detection.nx, vu_y=detection.ny, fixe=nom in self.agents)

    def retirer(self, nom: str) -> None:
        self.pistes.pop(nom, None)
        self.retrouvailles.pop(nom, None)
        self.corrections.pop(nom, None)
        for dico in (self.contacts, self.preuves):
            for cle in [c for c in dico if nom in c]:
                del dico[cle]

    def limite(self, piste: Piste) -> float:
        return min(self.deplacement_max + CROISSANCE * piste.absences, LIMITE_MAX)

    def mettre_a_jour(self, detections: list, morts=()) -> dict:
        """Relie les détections aux joueurs. Renvoie {nom: (nx, ny)} des joueurs VUS maintenant.

        morts : noms des joueurs morts. Leur icône n'existe plus (une croix à la place) : ils ne
        prennent aucune icône (sinon ils voleraient celle d'un coéquipier à côté).
        (Les joueurs cachés ou perdus n'y sont pas : voir positions_estimees().)
        """
        morts = {" ".join(str(n).split()).casefold() for n in morts}
        est_mort = lambda piste: " ".join(piste.nom.split()).casefold() in morts
        confirmees = {i for i, d in enumerate(detections)
                      if any(math.hypot(d.nx - a.nx, d.ny - a.ny) < CONFIRMATION for a in self._precedentes)}
        objets = {i for i, d in enumerate(detections)
                  if (o := self._objet_ici(d)) is not None and o[2] >= OBJET_CAPTURES}

        self._identites(detections)

        # Toutes les paires (joueur, détection) possibles, de la plus proche de la position
        # prévue à la plus lointaine
        paires = []
        for piste in self.pistes.values():
            if est_mort(piste):
                continue
            px, py = piste.prevue()
            for i, d in enumerate(detections):
                portrait = ecart_portraits(piste.portrait, getattr(d, "portrait", None))
                if portrait is not None and portrait > PORTRAIT_DIFFERENT:
                    continue  # ce n'est pas son agent
                if self._a_un_autre(piste, i, portrait):
                    continue  # agents connus : cette icône est nettement celle d'un autre joueur
                reconnu = portrait is not None and portrait < PORTRAIT_SUR and self._le_sien(piste, i, portrait)
                if "inconnue" not in (equipe(piste.couleur), equipe(d.couleur)) \
                        and piste.couleur != d.couleur \
                        and not (reconnu and math.hypot(d.nx - px, d.ny - py) < self.deplacement_max):
                    continue  # un rouge ne devient pas cyan (sauf couleur mal lue : même tête, même endroit)
                if piste.absences > 1 and not piste.cache_par and i not in confirmees and not reconnu:
                    continue  # un joueur perdu ne reprend pas une icône qui vient d'apparaître
                if piste.absences > 1 and i in objets and not reconnu:
                    continue  # ni un objet posé (tourelle, caméra...) qui n'a pas sa tête
                if piste.absences > self.oubli and not reconnu:
                    continue  # perdu depuis longtemps : seulement par les retrouvailles (portrait)
                distance = math.hypot(d.nx - px, d.ny - py)
                if piste.vu_x is not None and piste.absences:
                    # Perdu ou « caché » à tort : il peut réapparaître autour de là où on l'a vu
                    distance = min(distance, math.hypot(d.nx - piste.vu_x, d.ny - piste.vu_y))
                limite = self.limite(piste)
                if reconnu and piste.absences > ELAN:
                    limite = max(limite, LIMITE_PORTRAIT)   # reconnu à sa tête : il peut être plus loin
                if piste.absences > self.oubli and reconnu:
                    limite = 2.0                            # nouvelle manche : retrouvé où qu'il soit
                if distance <= limite:
                    # À distance égale, ceux qu'on voyait (ou cachés) passent avant les perdus ;
                    # et le portrait le plus ressemblant gagne
                    perdu = 0 if piste.cache_par else min(piste.absences, 3)
                    cout = distance + 0.005 * perdu + POIDS_PORTRAIT * (portrait if portrait is not None else 0.5)
                    paires.append((cout, piste.nom, i))

        vus, attribution = {}, meilleure_attribution(paires)
        for nom, i in attribution.items():
            piste = self.pistes[nom]
            seul = all(math.hypot(detections[i].nx - p.nx, detections[i].ny - p.ny) > 3 * SOUS_UNE_AUTRE
                       for p in self.pistes.values() if p is not piste)
            self._apprendre_portrait(piste, getattr(detections[i], "portrait", None), seul)
            self._vu(piste, detections[i])
            vus[nom] = (detections[i].nx, detections[i].ny)
        prises = set(attribution.values())
        self._retrouver(detections, prises, confirmees, vus, est_mort, objets)
        self._corriger_agents(detections, attribution, prises, confirmees, vus)
        for nom, piste in self.pistes.items():   # portrait d'une icône nette (pas collée à une autre)
            i = attribution.get(nom, next((j for j, d in enumerate(detections)
                                           if vus.get(nom) == (d.nx, d.ny)), None))
            nette = i is not None and all(math.hypot(detections[i].nx - d.nx, detections[i].ny - d.ny) > ICONE_NETTE
                                          for j, d in enumerate(detections) if j != i)
            piste.portrait_vu = getattr(detections[i], "portrait", None) if nette else None

        # Ceux qu'on n'a pas vus : cachés sous un autre joueur, ou perdus
        for nom, piste in self.pistes.items():
            if nom in vus:
                continue
            px, py = piste.prevue()
            piste.absences += 1
            if est_mort(piste):
                piste.cache_par, piste.vx, piste.vy = None, 0.0, 0.0
                continue
            dessus = [(math.hypot(x - px, y - py), autre) for autre, (x, y) in vus.items()]
            dessus = [t for t in dessus if t[0] < SOUS_UNE_AUTRE]
            if piste.cache_par in vus:
                dessus = [(0.0, piste.cache_par)]   # toujours sous le même : il le suit
            if dessus:
                _, autre = min(dessus)
                if piste.cache_par != autre:      # vient de passer dessous : on retient son côté
                    piste.decalage = (piste.nx - vus[autre][0], piste.ny - vus[autre][1])
                piste.cache_par = autre
                # Il bouge avec l'icône qui le cache (deux coéquipiers qui marchent ensemble),
                # en gardant son petit décalage (pour savoir qui est qui quand ils se séparent)
                piste.nx, piste.ny = vus[autre][0] + piste.decalage[0], vus[autre][1] + piste.decalage[1]
                piste.vx, piste.vy = self.pistes[autre].vx, self.pistes[autre].vy
            else:
                piste.cache_par = None
                if piste.absences <= ELAN:        # sur sa lancée, puis il s'arrête
                    piste.nx, piste.ny = min(1.0, max(0.0, px)), min(1.0, max(0.0, py))
                else:
                    piste.vx = piste.vy = 0.0

        self._remettre_les_noms(vus)
        self.sans_nom = [d for i, d in enumerate(detections) if i not in prises]
        self._retenir_objets(detections, prises)
        self._precedentes = list(detections)
        return vus

    def _retrouver(self, detections, prises: set, confirmees: set, vus: dict, est_mort, objets=()) -> None:
        """Joueurs perdus depuis plus d'une seconde : on cherche leur portrait parmi les icônes
        sans nom, partout sur la carte. Il faut que ça colle nettement (pas d'hésitation entre
        deux joueurs ou deux icônes) et plusieurs captures de suite."""
        perdus = [p for p in self.pistes.values() if p.nom not in vus and p.absences > ELAN
                  and not p.cache_par and not est_mort(p) and p.portrait is not None]
        # Pas encore placés mais leur agent est connu : on les cherche aussi (placement tout seul)
        # (« perdus depuis longtemps » : pas de vitesse calculée depuis le milieu de la carte)
        absents = {nom: Piste(nom, 0.5, 0.5, "inconnue", absences=self.oubli + 1, portrait=empreinte, fixe=True)
                   for nom, empreinte in self.agents.items()
                   if nom not in self.pistes and not est_mort(Piste(nom, 0, 0, "inconnue"))}
        perdus += list(absents.values())
        self.places_seuls = []
        libres = [i for i, d in enumerate(detections) if i not in prises and i in confirmees
                  and getattr(d, "portrait", None) is not None]
        paires = []
        for p in perdus:
            for i in libres:
                d = detections[i]
                ecart = ecart_portraits(p.portrait, d.portrait)
                if ecart is None:
                    continue
                meme = "inconnue" in (equipe(p.couleur), equipe(d.couleur)) or p.couleur == d.couleur
                seuil = RETROUVE_MEME_EQUIPE if meme else RETROUVE_AUTRE_EQUIPE
                if i in objets:
                    seuil = min(seuil, RETROUVE_OBJET)
                if p.nom in absents:
                    seuil = min(seuil, RETROUVE_AGENT)
                if p.fixe and (not self._le_sien(p, i, ecart) or self._a_un_autre(p, i, ecart)):
                    continue   # l'icône ressemble plus à un autre agent
                if ecart < seuil:
                    paires.append((ecart, p.nom, i))
        encore = {}
        for nom, i in meilleure_attribution(paires).items():
            ecart = next(c for c, n, j in paires if n == nom and j == i)
            if any(n != nom and j == i and c - ecart < MARGE_RETROUVE for c, n, j in paires) \
                    or any(n == nom and j != i and c - ecart < MARGE_RETROUVE for c, n, j in paires):
                continue   # hésitation : on attend que ce soit clair
            d = detections[i]
            avant = self.retrouvailles.get(nom)
            fois = avant[2] + 1 if avant and math.hypot(avant[0] - d.nx, avant[1] - d.ny) < CONFIRMATION else 1
            if fois < PREUVES_RETROUVE:
                encore[nom] = (d.nx, d.ny, fois)
                continue
            if nom in absents:   # placé tout seul, reconnu à son agent
                self.pistes[nom] = absents[nom]
                self.places_seuls.append(nom)
            piste = self.pistes[nom]
            piste.cache_par = None
            self._vu(piste, d)   # sa couleur suit l'icône (changement d'équipe)
            vus[nom] = (d.nx, d.ny)
            prises.add(i)
        self.retrouvailles = encore

    def _identites(self, detections) -> None:
        """Pour chaque icône : son écart à l'agent de chaque joueur (agents choisis dans le
        panneau) et au plus ressemblant des 30 agents. Les couleurs des agents se ressemblent
        parfois (Jett et Clove à 0,46, Sova et Chamber à 0,31) : on juge donc en relatif."""
        tous = toutes_les_empreintes() if self.agents else {}
        self._ecarts_fixes, self._meilleur_agent = [], []
        for d in detections:
            p = getattr(d, "portrait", None)
            if p is None or not self.agents:
                self._ecarts_fixes.append({})
                self._meilleur_agent.append(None)
                continue
            self._ecarts_fixes.append({n: ecart_portraits(ref, p) for n, ref in self.agents.items()})
            ecarts = [e for e in (ecart_portraits(ref, p) for ref in tous.values()) if e is not None]
            self._meilleur_agent.append(min(ecarts) if ecarts else None)

    def _a_un_autre(self, piste: Piste, i: int, portrait) -> bool:
        """Agent connu : cette icône ressemble nettement plus à l'agent d'un AUTRE joueur du salon,
        ou à un autre des 30 agents (un joueur hors salon, un ennemi)."""
        if not piste.fixe or portrait is None or i >= len(self._ecarts_fixes):
            return False
        meilleur = self._meilleur_agent[i]
        if meilleur is not None and portrait > meilleur + AUTRE_AGENT:
            return True   # ex. vu en vraie partie : Luno (Skye) pris sur le Sova jaune d'en face
        return any(n != piste.nom and e is not None and e < portrait - MARGE_AGENT
                   and ecart_portraits(self.agents[n], piste.portrait) > MEME_AGENT   # (pas le même agent)
                   for n, e in self._ecarts_fixes[i].items())

    def _le_sien(self, piste: Piste, i: int, portrait) -> bool:
        """Agent connu : l'icône ressemble à SON agent au moins autant qu'aux 29 autres."""
        if not piste.fixe or portrait is None or i >= len(self._meilleur_agent):
            return True
        meilleur = self._meilleur_agent[i]
        return meilleur is None or portrait <= meilleur + TOLERANCE_AGENT

    def _corriger_agents(self, detections, attribution: dict, prises: set, confirmees: set, vus: dict) -> None:
        """Agent connu, mais sur une icône qui n'a pas sa tête (le spike posé par terre, un
        coéquipier), alors qu'une icône libre a nettement sa tête : on l'y remet.

        Vu en vraie partie : Luno (Skye) restait collé au spike posé par terre, maxwellcat (Clove)
        sur l'icône d'un coéquipier ; « vus » à chaque capture, ils n'étaient jamais cherchés ailleurs.
        """
        self.corriges, encore = [], {}
        libres = [j for j, d in enumerate(detections) if j not in prises and j in confirmees
                  and getattr(d, "portrait", None) is not None]
        for nom, i in list(attribution.items()):
            piste = self.pistes[nom]
            if not piste.fixe or vus.get(nom) != (detections[i].nx, detections[i].ny):
                continue
            actuel = ecart_portraits(piste.portrait, getattr(detections[i], "portrait", None))
            if actuel is not None and actuel < PORTRAIT_SUR and self._le_sien(piste, i, actuel):
                continue   # c'est bien sa tête
            ecarts = sorted((e, j) for j in libres
                            if (e := ecart_portraits(piste.portrait, detections[j].portrait)) is not None
                            and self._le_sien(piste, j, e) and not self._a_un_autre(piste, j, e)
                            and ("inconnue" in (equipe(piste.couleur), equipe(detections[j].couleur))
                                 or piste.couleur == detections[j].couleur))
            net = ecarts and ecarts[0][0] < RETROUVE_AGENT \
                and (len(ecarts) == 1 or ecarts[1][0] - ecarts[0][0] >= MARGE_RETROUVE) \
                and (actuel is None or actuel - ecarts[0][0] >= MARGE_RETROUVE)
            if not net:
                continue   # rien de net ailleurs
            j = ecarts[0][1]
            d = detections[j]
            avant = self.corrections.get(nom)
            fois = avant[2] + 1 if avant and math.hypot(avant[0] - d.nx, avant[1] - d.ny) < CONFIRMATION else 1
            if fois < PREUVES_RETROUVE:
                encore[nom] = (d.nx, d.ny, fois)
                continue
            piste.absences = 1   # pas de vitesse calculée sur ce saut
            self._vu(piste, d)
            vus[nom] = (d.nx, d.ny)
            attribution[nom] = j
            prises.discard(i)
            prises.add(j)
            libres.remove(j)
            self.corriges.append(nom)
        self.corrections = encore

    def est_objet(self, d) -> bool:
        """Icône prise pour un objet posé (immobile et sans nom depuis un moment) ?"""
        objet = self._objet_ici(d)
        return objet is not None and objet[2] >= OBJET_CAPTURES

    def _objet_ici(self, d):
        """L'objet retenu à l'endroit de cette détection (ou None)."""
        return next((o for o in self.objets if math.hypot(o[0] - d.nx, o[1] - d.ny) < OBJET_PRES), None)

    def _retenir_objets(self, detections: list, prises: set) -> None:
        """Compte depuis combien de captures chaque icône sans nom est immobile."""
        vus = set()
        for i, d in enumerate(detections):
            objet = self._objet_ici(d)
            if i in prises:   # un joueur est dessus : ce n'est pas (ou plus) un objet seul
                if objet is not None:
                    self.objets.remove(objet)
                continue
            if objet is None:
                objet = [d.nx, d.ny, 0, 0]
                self.objets.append(objet)
            objet[2] += 1
            objet[3] = 0
            vus.add(id(objet))
        for objet in self.objets:
            if id(objet) not in vus:
                objet[3] += 1
        self.objets = [o for o in self.objets if o[3] <= OBJET_OUBLI][-50:]   # 50 au plus

    def _remettre_les_noms(self, vus: dict) -> None:
        """Deux joueurs collés ont pu être échangés (même équipe, la position seule ne suffit
        pas). Une fois séparés, si chaque portrait ressemble plus à celui de l'autre, plusieurs
        captures de suite, on échange leurs noms."""
        self.echanges = []
        noms = sorted(self.pistes)
        for k, a in enumerate(noms):
            for b in noms[k + 1:]:
                pa, pb = self.pistes[a], self.pistes[b]
                cle = (a, b)
                colles = (math.hypot(pa.nx - pb.nx, pa.ny - pb.ny) < CONTACT
                          or pa.cache_par == b or pb.cache_par == a)
                if colles:
                    self.contacts[cle] = 0
                elif cle in self.contacts:
                    self.contacts[cle] += 1
                    if self.contacts[cle] > SOUVENIR_CONTACT:
                        del self.contacts[cle]
                        self.preuves.pop(cle, None)
                if cle not in self.contacts or a not in vus or b not in vus or pa.couleur != pb.couleur:
                    self.preuves.pop(cle, None)
                    continue
                ecarts = [ecart_portraits(pa.portrait, pa.portrait_vu), ecart_portraits(pb.portrait, pb.portrait_vu),
                          ecart_portraits(pa.portrait, pb.portrait_vu), ecart_portraits(pb.portrait, pa.portrait_vu)]
                if None in ecarts:
                    continue   # une icône pas nette : on attend, sans effacer les preuves
                gain = (ecarts[0] + ecarts[1]) - (ecarts[2] + ecarts[3])
                if gain <= MARGE_ECHANGE:
                    self.preuves.pop(cle, None)
                    continue
                self.preuves[cle] = self.preuves.get(cle, 0) + 1
                if self.preuves[cle] >= PREUVES_ECHANGE:
                    self._echanger(pa, pb, vus)
                    self.preuves.pop(cle, None)
                    self.echanges.append(cle)

    @staticmethod
    def _echanger(pa: Piste, pb: Piste, vus: dict) -> None:
        """Les noms changent d'icône : chacun prend la position (et le mouvement) de l'autre."""
        for champ in ("nx", "ny", "vx", "vy", "absences", "cache_par", "decalage", "vu_x", "vu_y",
                      "direction", "regard_attente", "portrait_vu"):
            va, vb = getattr(pa, champ), getattr(pb, champ)
            setattr(pa, champ, vb)
            setattr(pb, champ, va)
        for p in (pa, pb):
            if p.cache_par in (pa.nom, pb.nom):
                p.cache_par = None
        if pa.nom in vus and pb.nom in vus:
            vus[pa.nom], vus[pb.nom] = vus[pb.nom], vus[pa.nom]

    def _vu(self, piste: Piste, d) -> None:
        if piste.absences == 0 and not piste.cache_par:
            vx, vy = d.nx - piste.nx, d.ny - piste.ny
            piste.vx += LISSAGE_VITESSE * (vx - piste.vx)
            piste.vy += LISSAGE_VITESSE * (vy - piste.vy)
        else:
            piste.vx = piste.vy = 0.0   # retrouvé : sa vitesse d'avant ne veut plus rien dire
        piste.nx, piste.ny, piste.absences, piste.cache_par = d.nx, d.ny, 0, None
        piste.vu_x, piste.vu_y = d.nx, d.ny
        self._couleur_vue(piste, d.couleur)
        self._regarder(piste, getattr(d, "direction", None))

    @staticmethod
    def _couleur_vue(piste: Piste, couleur) -> None:
        """Change d'équipe seulement si l'autre couleur est vue plusieurs fois de suite."""
        if equipe(couleur) == "inconnue" or couleur == piste.couleur:
            piste.autre_couleur = (None, 0)
            return
        if equipe(piste.couleur) == "inconnue":
            piste.couleur, piste.autre_couleur = couleur, (None, 0)
            return
        fois = piste.autre_couleur[1] + 1 if piste.autre_couleur[0] == couleur else 1
        if fois >= CHANGE_COULEUR:
            piste.couleur, piste.autre_couleur = couleur, (None, 0)
        else:
            piste.autre_couleur = (couleur, fois)

    @staticmethod
    def _apprendre_portrait(piste: Piste, portrait, seul: bool) -> None:
        """Le portrait de référence s'ajuste, seulement quand le joueur est seul (pas de mélange)."""
        if portrait is None or not seul or piste.fixe:
            return
        if piste.portrait is None:
            piste.portrait = np.asarray(portrait, float)
            return
        ecart = ecart_portraits(piste.portrait, portrait)
        if ecart is not None and ecart < PORTRAIT_SUR:
            piste.portrait = (1 - APPRENTISSAGE) * np.asarray(piste.portrait, float) + APPRENTISSAGE * np.asarray(portrait, float)

    @staticmethod
    def _regarder(piste: Piste, angle: float | None) -> None:
        """Direction du regard, lissée ; un brusque demi-tour doit être confirmé."""
        if angle is None:
            return
        if piste.direction is None:
            piste.direction = angle
            return
        ecart = (angle - piste.direction + 180) % 360 - 180
        if abs(ecart) > DEMI_TOUR:
            attente, piste.regard_attente = piste.regard_attente, angle
            if attente is None or abs((angle - attente + 180) % 360 - 180) > 45:
                return               # vu une seule fois : sûrement une erreur
            piste.direction = angle  # vu deux fois de suite : il s'est vraiment retourné
            piste.regard_attente = None
            return
        piste.regard_attente = None
        piste.direction = (piste.direction + LISSAGE_REGARD * ecart) % 360

    def directions(self) -> dict:
        """{nom: degrés} : où regarde chaque joueur vu récemment (si on le sait)."""
        return {p.nom: p.direction for p in self.pistes.values()
                if p.direction is not None and p.absences <= self.oubli}

    def positions_estimees(self) -> dict:
        """{nom: (nx, ny)} : vus, cachés sous un autre ou perdus depuis peu (« pas loin »)."""
        return {p.nom: (p.nx, p.ny) for p in self.pistes.values() if p.absences <= self.oubli or p.cache_par}

    def positions_voix(self) -> dict:
        """Comme positions_estimees(), plus les joueurs perdus depuis moins de GARDER_VOIX captures,
        figés là où on les a vus en dernier : mieux vaut l'entendre « à peu près là » que plus du
        tout. (Les morts sont retirés ensuite par le contrôle ; un nom déplacé à la main sur une
        autre icône n'a plus de position connue : vu_x effacé.)"""
        return {p.nom: (p.nx, p.ny) for p in self.pistes.values()
                if p.absences <= self.oubli or p.cache_par
                or (p.absences <= GARDER_VOIX and p.vu_x is not None)}

    def positions_connues(self) -> dict:
        """Ancien nom de positions_estimees()."""
        return self.positions_estimees()
