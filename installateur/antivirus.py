"""Analyse antivirus de l'installateur, résultats publiés sur le site (site/public/securite.json).

1. Empreinte SHA-256 et taille du fichier.
2. Microsoft Defender (l'antivirus de Windows) analyse l'installateur et le logiciel emballé.
3. VirusTotal (60 à 70 antivirus) : on demande d'abord si le fichier est déjà connu ; sinon on
   l'envoie et on attend la fin de l'analyse. Il faut une clé d'API VirusTotal (compte gratuit) :
   variable d'environnement VT_API_KEY, ou fichier installateur/.virustotal.key créé par
   installateur/cle_virustotal.ps1 (chiffré pour ton compte Windows, jamais envoyé sur GitHub).

    python installateur/antivirus.py                 tout
    python installateur/antivirus.py --sans-virustotal
"""

import argparse
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
VT = "https://www.virustotal.com/api/v3"
FICHIER_CLE = RACINE / "installateur" / ".virustotal.key"


def maintenant():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


# --- Microsoft Defender -----------------------------------------------------------------------

def trouver_mpcmdrun():
    candidats = sorted(Path(os.environ.get("ProgramData", r"C:\ProgramData"), "Microsoft", "Windows Defender", "Platform").glob("*/MpCmdRun.exe"), reverse=True)
    candidats.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files"), "Windows Defender", "MpCmdRun.exe"))
    return next((c for c in candidats if c.exists()), None)


def defender(chemins):
    outil = trouver_mpcmdrun()
    if outil is None:
        return {"resultat": "Microsoft Defender introuvable sur ce PC", "menace": None, "date": maintenant()}
    menaces = []
    for chemin in chemins:
        r = subprocess.run([str(outil), "-Scan", "-ScanType", "3", "-File", str(chemin), "-DisableRemediation"],
                           capture_output=True, text=True, errors="replace")
        # 0 : rien trouvé ; 2 : menace trouvée ; autre : analyse impossible
        if r.returncode == 2:
            menaces.append(f"{chemin.name} : {r.stdout.strip()[-300:]}")
        elif r.returncode != 0:
            return {"resultat": f"analyse impossible (code {r.returncode})", "menace": None, "date": maintenant(),
                    "detail": (r.stdout + r.stderr).strip()[-300:]}
    return {"resultat": "Aucune menace détectée" if not menaces else "Menace signalée", "menace": bool(menaces),
            "detail": menaces, "date": maintenant(), "version_moteur": signature_defender()}


def signature_defender():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-MpComputerStatus).AntivirusSignatureVersion"],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


# --- VirusTotal -------------------------------------------------------------------------------

def cle_virustotal():
    if os.environ.get("VT_API_KEY"):
        return os.environ["VT_API_KEY"].strip()
    if not FICHIER_CLE.exists():
        return None
    # Fichier écrit par ConvertFrom-SecureString : blob DPAPI en hexadécimal (déchiffrable
    # seulement par ce compte Windows, sur ce PC)
    blob = bytes.fromhex(FICHIER_CLE.read_text(encoding="ascii").strip())

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]

    entree = DATA_BLOB(len(blob), ctypes.cast(ctypes.create_string_buffer(blob, len(blob)), ctypes.POINTER(ctypes.c_char)))
    sortie = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie)):
        raise SystemExit("Clé VirusTotal illisible : relance installateur/cle_virustotal.ps1")
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData).decode("utf-16-le").strip()
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.pbData)


def requete(cle, methode, url, corps=None, entetes=None):
    r = urllib.request.Request(url, data=corps, method=methode, headers={"x-apikey": cle, "accept": "application/json", **(entetes or {})})
    try:
        with urllib.request.urlopen(r, timeout=600) as rep:
            return json.loads(rep.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code == 429:
            print("VirusTotal : trop de demandes (compte gratuit : 4 par minute), pause d'une minute…")
            time.sleep(61)
            return requete(cle, methode, url, corps, entetes)
        raise SystemExit(f"VirusTotal a répondu {e.code} : {e.read()[:300]!r}")


def envoyer_fichier(cle, chemin: Path):
    limite = 32 * 1024 * 1024
    url = f"{VT}/files"
    if chemin.stat().st_size > limite:   # gros fichier : adresse d'envoi spéciale
        url = requete(cle, "GET", f"{VT}/files/upload_url")["data"]
    frontiere = uuid.uuid4().hex
    corps = (f"--{frontiere}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{chemin.name}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + chemin.read_bytes() + f"\r\n--{frontiere}--\r\n".encode()
    rep = requete(cle, "POST", url, corps, {"Content-Type": f"multipart/form-data; boundary={frontiere}"})
    return rep["data"]["id"]


def virustotal(cle, chemin: Path, empreinte: str):
    infos = requete(cle, "GET", f"{VT}/files/{empreinte}")
    if infos is None or not infos["data"]["attributes"].get("last_analysis_results"):
        print("VirusTotal : envoi du fichier…")
        analyse = envoyer_fichier(cle, chemin)
        debut = time.time()
        while True:
            time.sleep(20)
            etat = requete(cle, "GET", f"{VT}/analyses/{analyse}")
            statut = etat["data"]["attributes"]["status"]
            print(f"VirusTotal : analyse {statut} ({int(time.time() - debut)} s)")
            if statut == "completed":
                break
            if time.time() - debut > 900:
                raise SystemExit("VirusTotal : analyse trop longue, réessaie plus tard (le fichier est déjà envoyé).")
        infos = requete(cle, "GET", f"{VT}/files/{empreinte}")
    a = infos["data"]["attributes"]
    stats = a.get("last_analysis_stats", {})
    alertes = sorted(nom for nom, r in a.get("last_analysis_results", {}).items() if r.get("category") in ("malicious", "suspicious"))
    total = sum(stats.get(k, 0) for k in ("malicious", "suspicious", "undetected", "harmless"))
    date = a.get("last_analysis_date")
    return {"lien": f"https://www.virustotal.com/gui/file/{empreinte}",
            "malveillant": stats.get("malicious", 0), "suspect": stats.get("suspicious", 0), "total": total,
            "moteurs_alerte": alertes,
            "date": datetime.fromtimestamp(date, timezone.utc).isoformat() if date else maintenant()}


def version_du_logiciel():
    """La version affichée par le logiciel (logiciel/liaison.py) : une seule source pour tout."""
    texte = (RACINE / "logiciel" / "liaison.py").read_text(encoding="utf-8")
    return re.search(r'^VERSION = "([^"]+)"', texte, re.M).group(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fichier", default=str(RACINE / "dist" / "ProximityChat-Setup.exe"))
    p.add_argument("--logiciel", default=str(RACINE / "build" / "pyinstaller" / "ProximityChat"))
    p.add_argument("--version", default=version_du_logiciel())
    p.add_argument("--sortie", default=str(RACINE / "site" / "public" / "securite.json"))
    p.add_argument("--sans-virustotal", action="store_true")
    args = p.parse_args()

    fichier = Path(args.fichier)
    if not fichier.exists():
        raise SystemExit(f"{fichier} introuvable : lance d'abord installateur/construire.ps1")
    empreinte = sha256(fichier)
    print(f"{fichier.name} : {fichier.stat().st_size / 1e6:.1f} Mo, SHA-256 {empreinte}")
    rapport = {"version": args.version, "fichier": fichier.name, "taille_octets": fichier.stat().st_size,
               "sha256": empreinte, "date": maintenant(), "defender": None, "virustotal": None}

    chemins = [fichier] + ([Path(args.logiciel)] if Path(args.logiciel).exists() else [])
    print("Microsoft Defender : analyse…")
    rapport["defender"] = defender(chemins)
    print("Microsoft Defender :", rapport["defender"]["resultat"])

    # Garder l'ancien résultat VirusTotal s'il concerne ce même fichier
    sortie = Path(args.sortie)
    try:
        ancien = json.loads(sortie.read_text(encoding="utf-8"))
        if ancien.get("sha256") == empreinte:
            rapport["virustotal"] = ancien.get("virustotal")
    except (OSError, ValueError):
        pass
    if not args.sans_virustotal:
        cle = cle_virustotal()
        if cle:
            rapport["virustotal"] = virustotal(cle, fichier, empreinte)
            vt = rapport["virustotal"]
            print(f"VirusTotal : {vt['malveillant'] + vt['suspect']} / {vt['total']} antivirus signalent un problème"
                  + (f" ({', '.join(vt['moteurs_alerte'])})" if vt["moteurs_alerte"] else ""))
            print("Rapport :", vt["lien"])
        else:
            print("VirusTotal : pas de clé (lance installateur/cle_virustotal.ps1), étape sautée.")
    sortie.write_text(json.dumps(rapport, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Résultats écrits dans", sortie)


if __name__ == "__main__":
    sys.exit(main())
