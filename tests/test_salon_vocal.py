"""Salon vocal (page web) : rejoindre, présenter les joueurs, relayer les messages, positions."""

import http.client
import json
import socket
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.controle import Controle  # noqa: E402
from proximite.salon_vocal import SalonVocal, lien_funnel  # noqa: E402


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Flux:
    """Lit le flux d'événements d'un joueur, message par message."""

    def __init__(self, port, id_):
        self.connexion = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        self.connexion.request("GET", f"/flux?id={id_}")
        self.reponse = self.connexion.getresponse()

    def suivant(self, type_=None):
        while True:
            ligne = self.reponse.fp.readline().decode("utf-8").strip()
            if ligne.startswith("data: "):
                message = json.loads(ligne[6:])
                if type_ is None or message["type"] == type_:
                    return message

    def fermer(self):
        self.connexion.close()


class TestSalonVocal(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(["Alice", "Bob"])
        self.salon = SalonVocal(self.controle, port_libre())
        self.flux = []

    def tearDown(self):
        for f in self.flux:
            f.fermer()
        self.salon.fermer()

    def requete(self, methode, chemin, donnees=None, type_contenu="application/json"):
        connexion = http.client.HTTPConnection("127.0.0.1", self.salon.port, timeout=3)
        corps = json.dumps(donnees).encode() if donnees is not None else None
        connexion.request(methode, chemin, corps, {"Content-Type": type_contenu} if corps else {})
        reponse = connexion.getresponse()
        contenu = reponse.read()
        connexion.close()
        try:
            return reponse.status, json.loads(contenu)
        except ValueError:
            return reponse.status, contenu.decode("utf-8")

    def entrer(self, nom):
        code, r = self.requete("POST", "/rejoindre", {"nom": nom})
        self.assertEqual(code, 200, r)
        flux = Flux(self.salon.port, r["id"])
        self.flux.append(flux)
        return r, flux

    def test_page_et_noms(self):
        code, page = self.requete("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("RTCPeerConnection", page)
        self.assertEqual(self.requete("GET", "/noms"), (200, {"noms": ["Alice", "Bob"]}))

    def test_presentation_et_relais(self):
        alice, flux_a = self.entrer("alice")          # écrit autrement : on garde « Alice »
        self.assertEqual(alice["nom"], "Alice")
        self.assertEqual(alice["pairs"], [])
        self.assertEqual(alice["reglages"], {"taille": 120.0, "plein": 2.0, "portee": 6.0,
                                             "courbe": "lineaire", "morts_entre_eux": False,
                                             "morts_ecoutent": False, "mode": "proximite"})
        bob, flux_b = self.entrer("Bob")
        self.assertEqual(bob["pairs"], [{"id": alice["id"], "nom": "Alice"}])
        self.assertEqual(flux_a.suivant("arrivee"), {"type": "arrivee", "id": bob["id"], "nom": "Bob"})
        # Bob appelle Alice : le message passe par le serveur
        offre = {"description": {"type": "offer", "sdp": "v=0"}}
        self.assertEqual(self.requete("POST", "/signal", {"de": bob["id"], "a": alice["id"], "donnees": offre})[0], 200)
        self.assertEqual(flux_a.suivant("signal"), {"type": "signal", "de": bob["id"], "donnees": offre})
        # Positions pour tout le monde
        self.salon.diffuser({"Alice": (0.5, 0.25)}, {"Bob"})
        message = flux_b.suivant("positions")
        while message["positions"] == {}:            # le premier est l'état au moment d'arriver
            message = flux_b.suivant("positions")
        self.assertEqual(message["positions"], {"Alice": [0.5, 0.25]})
        self.assertEqual(message["loin"], ["Bob"])
        self.assertEqual(message["morts"], [])
        self.assertEqual(message["directions"], {})
        # Le panneau change la portée : c'est envoyé avec les positions suivantes
        self.controle.envoyer({"action": "son", "portee": 15, "courbe": "douce", "morts_entre_eux": True})
        self.controle.envoyer({"action": "etat", "nom": "Bob", "valeur": "mort"})
        self.controle.traiter(None, [])
        self.salon.diffuser({"Alice": (0.5, 0.25)}, {"Bob"}, {"Alice": 271.6})
        message = flux_b.suivant("positions")
        self.assertEqual(message["morts"], ["Bob"])
        self.assertEqual(message["directions"], {"Alice": 272})
        self.assertEqual((message["reglages"]["portee"], message["reglages"]["courbe"],
                          message["reglages"]["morts_entre_eux"]), (15.0, "douce", True))
        self.assertEqual(sorted(self.salon.noms_connectes()), ["Alice", "Bob"])
        self.assertEqual(self.salon.etats(), {"Alice": True, "Bob": True})

    def test_depart(self):
        alice, flux_a = self.entrer("Alice")
        bob, _ = self.entrer("Bob")
        self.requete("POST", "/quitter", {"id": bob["id"]})
        self.assertEqual(flux_a.suivant("depart"), {"type": "depart", "id": bob["id"]})
        self.assertEqual(self.salon.noms_connectes(), ["Alice"])

    def test_meme_nom_remplace_l_ancien(self):
        ancien, flux_ancien = self.entrer("Alice")
        self.entrer("ALICE")
        self.assertEqual(flux_ancien.suivant("remplace"), {"type": "remplace"})
        self.assertEqual(self.salon.noms_connectes(), ["Alice"])

    def test_nouveau_nom_ajoute_au_panneau(self):
        self.entrer("Chloé")
        self.controle.traiter(None, [])
        self.assertIn("Chloé", self.controle.instantane()["joueurs"])

    def test_requetes_refusees(self):
        self.assertEqual(self.requete("POST", "/rejoindre", {"nom": "  "})[0], 400)
        self.assertEqual(self.requete("POST", "/rejoindre", {"nom": "x" * 40})[0], 400)
        self.assertEqual(self.requete("POST", "/rejoindre", {"nom": "Bob"}, "text/plain")[0], 415)
        self.assertEqual(self.requete("POST", "/signal", {"de": "faux", "a": "faux", "donnees": {}})[0], 404)
        self.assertEqual(self.requete("GET", "/flux?id=faux")[0], 404)

    def test_oublie_celui_qui_n_ouvre_jamais_le_flux(self):
        code, r = self.requete("POST", "/rejoindre", {"nom": "Alice"})
        self.salon.participants[r["id"]].depuis -= 60
        self.salon.diffuser({}, ())
        self.assertEqual(self.salon.noms_connectes(), [])


class TestFunnel(unittest.TestCase):
    def test_lien(self):
        appels = []

        def executer(commande, **_):
            appels.append(commande[1:])
            sortie = json.dumps({"Self": {"DNSName": "monpc.tailnet-abc.ts.net."}}) if "status" in commande else ""
            return subprocess.CompletedProcess(commande, 0, sortie, "")

        lien = lien_funnel(8090, Path(sys.executable), executer)
        self.assertEqual(lien, "https://monpc.tailnet-abc.ts.net/")
        self.assertEqual(appels[1], ["funnel", "--bg", "8090"])

    def test_funnel_pas_autorise(self):
        def executer(commande, **_):
            if "status" in commande:
                return subprocess.CompletedProcess(commande, 0, json.dumps({"Self": {"DNSName": "pc.ts.net."}}), "")
            return subprocess.CompletedProcess(commande, 1, "", "Funnel is not enabled: https://login.tailscale.com/f/funnel")

        from contextlib import redirect_stdout
        from io import StringIO
        with redirect_stdout(StringIO()) as sortie:
            self.assertIsNone(lien_funnel(8090, Path(sys.executable), executer))
        self.assertIn("login.tailscale.com", sortie.getvalue())

    def test_funnel_attend_l_accord(self):
        def executer(commande, **_):
            if "status" in commande:
                return subprocess.CompletedProcess(commande, 0, json.dumps({"Self": {"DNSName": "pc.ts.net."}}), "")
            raise subprocess.TimeoutExpired(commande, 15, output=b"To enable, visit: https://login.tailscale.com/f/funnel?node=x")

        from contextlib import redirect_stdout
        from io import StringIO
        with redirect_stdout(StringIO()) as sortie:
            self.assertIsNone(lien_funnel(8090, Path(sys.executable), executer))
        self.assertIn("https://login.tailscale.com/f/funnel?node=x", sortie.getvalue())


if __name__ == "__main__":
    unittest.main()
