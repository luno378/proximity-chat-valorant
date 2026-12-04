"""Installation côté joueur, pas à pas. Le plus simple : double-clic sur INSTALLER_JOUEUR.bat.

Ce que ça fait :
  1. installe Mumble s'il manque (avec ton accord) ;
  2. règle Mumble : plugin Link + audio positionnel 2 m / 6 m / 0 % ;
  3. si tu joues depuis chez toi : installe Tailscale (le réseau commun avec l'observateur) ;
  4. retient ton nom et l'adresse de l'observateur (pour LANCER_JOUEUR.bat).
On peut le relancer autant de fois qu'on veut (pour changer de nom ou d'adresse).
"""

import ipaddress
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from joueur import mumble_lance
from proximite.reglages_mumble import (FICHIER_JOUEUR, charger_joueur, configurer_mumble,
                                       sauver_joueur, trouver_mumble)

ID_WINGET = "Mumble.Mumble.Client"
ID_TAILSCALE = "Tailscale.Tailscale"
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")


def titre(texte):
    print(f"\n=== {texte} ===")


def demander(question, defaut=""):
    suffixe = f" [{defaut}]" if defaut else ""
    reponse = input(f"{question}{suffixe} : ").replace("﻿", "").strip()   # ﻿ : caractère invisible parfois collé
    return reponse or defaut


def oui(question):
    return demander(question + " (o/n)", "o").lower().startswith(("o", "y"))


def adresse_valide(texte):
    """Une adresse IP (192.168.1.20) ou un nom (mon-pc.local), avec un port facultatif."""
    hote, _, port = texte.partition(":")
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        return False
    try:
        ipaddress.ip_address(hote)
        return True
    except ValueError:
        return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", hote) is not None


def installer_mumble():
    titre("1. Mumble")
    mumble = trouver_mumble()
    if mumble:
        print(f"OK, Mumble est installé ({mumble}).")
        return mumble
    print("Mumble n'est pas installé.")
    if not shutil.which("winget"):
        print("Installe-le depuis https://www.mumble.info (bouton Download, version Windows),")
        print("puis relance ce programme.")
        return None
    if not oui("Je l'installe maintenant (téléchargement officiel, environ 50 Mo) ?"):
        print("D'accord. Installe-le depuis https://www.mumble.info puis relance ce programme.")
        return None
    print("Installation... (Windows peut te demander l'autorisation : clique Oui)")
    subprocess.call(["winget", "install", "--id", ID_WINGET, "--exact", "--source", "winget",
                     "--accept-package-agreements", "--accept-source-agreements"])
    mumble = trouver_mumble()
    print("OK, Mumble est installé." if mumble else "L'installation n'a pas marché : installe-le depuis https://www.mumble.info")
    return mumble


def regler_mumble(mumble):
    titre("2. Réglages de Mumble")
    while mumble_lance():
        print("Mumble est ouvert : ferme-le complètement (aussi l'icône près de l'horloge),")
        input("puis appuie sur Entrée...")
    for ligne in configurer_mumble(mumble=mumble):
        print(f"OK, {ligne}")


def installer_tailscale(chemin=TAILSCALE):
    """Tailscale : un réseau privé entre l'observateur et toi, même si vous êtes chacun chez vous."""
    titre("3. Jouer depuis chez toi (Tailscale)")
    if chemin.exists():
        print("OK, Tailscale est installé. Vérifie qu'il est connecté (icône près de l'horloge).")
        return True
    print("Même maison / même Wi-Fi que l'observateur : pas besoin, réponds n.")
    print("Chacun chez soi : il faut Tailscale (gratuit). L'observateur t'envoie une invitation.")
    if not oui("Tu joues depuis un autre endroit que l'observateur ?"):
        return False
    if not shutil.which("winget"):
        print("Installe-le depuis https://tailscale.com/download puis connecte-toi.")
        return False
    print("Installation... (Windows peut te demander l'autorisation : clique Oui)")
    subprocess.call(["winget", "install", "--id", ID_TAILSCALE, "--exact", "--source", "winget",
                     "--accept-package-agreements", "--accept-source-agreements"])
    if not chemin.exists():
        print("L'installation n'a pas marché : installe-le depuis https://tailscale.com/download")
        return False
    print("OK, Tailscale est installé. Maintenant :")
    print("  1. ouvre le lien d'invitation que l'observateur t'a envoyé ;")
    print("  2. connecte-toi (Google, Microsoft...) puis clique sur l'icône Tailscale > Log in.")
    print("L'adresse de l'observateur commencera alors par 100. (il te la donne).")
    input("Appuie sur Entrée quand c'est fait...")
    return True


def retenir_joueur():
    titre("4. Toi et la partie")
    ancien = charger_joueur()
    print("L'observateur te donne son adresse (elle s'affiche quand il lance son programme).")
    nom = ""
    while not nom:
        nom = demander("Ton nom de joueur (le même que celui que l'observateur a mis)", ancien.get("nom", ""))
    observateur = ""
    while not adresse_valide(observateur):
        observateur = demander("Adresse de l'observateur (ex : 192.168.1.20)", ancien.get("observateur", ""))
    serveur = demander("Adresse du serveur Mumble (Entrée = la même)", ancien.get("serveur_mumble", observateur))
    partie = demander("Nom de la partie (le même pour tout le monde)", ancien.get("partie", "valorant-proximite"))
    sauver_joueur({"nom": nom, "observateur": observateur, "serveur_mumble": serveur, "partie": partie})
    print(f"OK, retenu dans {FICHIER_JOUEUR.name}.")


def main():
    print("Installation du chat de proximité, côté joueur.")
    mumble = installer_mumble()
    if mumble is None:
        input("\nAppuie sur Entrée pour fermer.")
        return 1
    regler_mumble(mumble)
    installer_tailscale()
    retenir_joueur()
    titre("C'est prêt !")
    print("Pour jouer : double-clic sur LANCER_JOUEUR.bat.")
    print("Au tout premier lancement, Mumble pose quelques questions (micro, casque, certificat) :")
    print("réponds-y, puis accepte le certificat du serveur s'il le demande.")
    input("\nAppuie sur Entrée pour fermer.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nAnnulé.")
        time.sleep(1)
