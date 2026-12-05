"""Serveur relais (TURN) du salon vocal : lecture du réglage, Cloudflare, envoi aux joueurs."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.controle import Controle  # noqa: E402
from proximite.relais import ErreurRelais, Relais, lire_reglage  # noqa: E402
from proximite.salon_vocal import SalonVocal  # noqa: E402
from tests.test_salon_vocal import port_libre  # noqa: E402


def fichier(dossier, contenu):
    chemin = Path(dossier) / "turn.json"
    chemin.write_text(contenu if isinstance(contenu, str) else json.dumps(contenu), encoding="utf-8")
    return chemin


class TestReglage(unittest.TestCase):
    def test_pas_de_fichier(self):
        relais = Relais(Path(tempfile.gettempdir()) / "existe_pas_turn.json")
        self.assertFalse(relais.actif)
        self.assertEqual(relais.serveurs(), [])
        self.assertFalse(Relais(None).actif)

    def test_identifiants_fixes(self):
        with tempfile.TemporaryDirectory() as d:
            relais = Relais(fichier(d, {"urls": "turn:exemple.com:3478", "username": "u", "credential": "c"}))
        self.assertTrue(relais.actif)
        self.assertEqual(relais.serveurs(), [{"urls": ["turn:exemple.com:3478"], "username": "u", "credential": "c"}])
        self.assertIn("exemple.com", relais.description)

    def test_fichiers_faux_ignores_sans_planter(self):
        messages = []
        for contenu in ("pas du json", [], {"urls": "http://site.com"}, {"urls": "turn:x.com"},
                        {"cloudflare": {"key_id": "a"}}, {"urls": []}):
            with tempfile.TemporaryDirectory() as d:
                relais = Relais(fichier(d, contenu), sortie=messages.append)
            self.assertFalse(relais.actif, contenu)
            self.assertEqual(relais.serveurs(), [])
        self.assertEqual(len(messages), 6)
        self.assertTrue(all("ignoré" in m for m in messages))

    def test_lire_reglage(self):
        with self.assertRaises(ErreurRelais):
            lire_reglage({"urls": ["turn:a.com", 3]})
        self.assertEqual(lire_reglage({"urls": "stun:a.com"}), {"fixe": [{"urls": ["stun:a.com"]}]})


class TestCloudflare(unittest.TestCase):
    def relais(self, reponses, horloge):
        demandes = []

        def demander(cf):
            demandes.append(cf)
            reponse = reponses.pop(0)
            if isinstance(reponse, Exception):
                raise reponse
            return reponse

        with tempfile.TemporaryDirectory() as d:
            r = Relais(fichier(d, {"cloudflare": {"key_id": "cle", "api_token": "secret"}}),
                       demander=demander, horloge=lambda: horloge[0], sortie=lambda m: None)
        return r, demandes

    def test_nouveau_format_et_cache(self):
        horloge = [0.0]
        nouveau = {"iceServers": [{"urls": ["stun:stun.cloudflare.com:3478"]},
                                  {"urls": ["turn:turn.cloudflare.com:3478?transport=udp"],
                                   "username": "u1", "credential": "c1"}]}
        r, demandes = self.relais([nouveau, {"iceServers": {"urls": "turn:t.com", "username": "u2",
                                                             "credential": "c2"}}], horloge)
        self.assertEqual(r.description, "Cloudflare")
        self.assertEqual(r.serveurs()[1]["username"], "u1")
        self.assertEqual(r.serveurs()[1]["username"], "u1")   # gardé en mémoire : pas de 2e demande
        self.assertEqual(len(demandes), 1)
        self.assertEqual(demandes[0], {"key_id": "cle", "api_token": "secret"})
        horloge[0] = 13 * 3600   # identifiants bientôt périmés : on en redemande (ancien format)
        self.assertEqual(r.serveurs(), [{"urls": ["turn:t.com"], "username": "u2", "credential": "c2"}])
        self.assertEqual(len(demandes), 2)

    def test_echec_n_insiste_pas(self):
        horloge = [0.0]
        r, demandes = self.relais([OSError("pas de réseau"), {"iceServers": []},
                                   {"iceServers": [{"urls": "turn:t.com", "username": "u", "credential": "c"}]}],
                                  horloge)
        self.assertEqual(r.serveurs(), [])   # échec : voix directe seulement, pas de plantage
        self.assertEqual(r.serveurs(), [])
        self.assertEqual(len(demandes), 1)   # pas de nouvelle demande avant une minute
        horloge[0] = 61
        self.assertEqual(r.serveurs(), [])   # réponse vide : refusée aussi
        horloge[0] = 122
        self.assertEqual(r.serveurs()[0]["urls"], ["turn:t.com"])


class TestSalonEnvoieLeRelais(unittest.TestCase):
    def test_rejoindre_donne_les_serveurs(self):
        with tempfile.TemporaryDirectory() as d:
            relais = Relais(fichier(d, {"urls": "turn:exemple.com", "username": "u", "credential": "c"}))
        salon = SalonVocal(Controle(["Alice"]), port_libre(), relais=relais)
        try:
            code, r = salon.rejoindre("Alice")
            self.assertEqual(code, 200)
            self.assertEqual(r["ice"], [{"urls": ["turn:exemple.com"], "username": "u", "credential": "c"}])
        finally:
            salon.fermer()
        salon = SalonVocal(Controle(["Alice"]), port_libre())
        try:
            self.assertEqual(salon.rejoindre("Alice")[1]["ice"], [])
        finally:
            salon.fermer()


if __name__ == "__main__":
    unittest.main()
