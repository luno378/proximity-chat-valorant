"""Rôles secrets : tirage au hasard, chacun ne reçoit que le sien, pouvoir de la voyante."""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import proximite.salon_vocal as sv  # noqa: E402
from proximite.controle import Controle, lire_roles  # noqa: E402
from proximite.salon_vocal import SalonVocal  # noqa: E402
from tests.test_salon_vocal import port_libre  # noqa: E402

LOUPS = "Infect Père des Loups\nLoup-Garou\nVoyante\nAssassin"
JOUEURS = ["Luno", "Star", "Falka", "Alex", "Sam", "Noa"]


def messages(participant, type_="roles"):
    """Vide la file d'un participant et renvoie ses messages d'un type."""
    trouves = []
    while not participant.file.empty():
        m = participant.file.get_nowait()
        if m and m.get("type") == type_:
            trouves.append(m)
    return trouves


class TestLireRoles(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(lire_roles("Loup-Garou x2\n3 Voyante\n\n  Assassin  ", "Villageois", 7)[0],
                         ["Loup-Garou", "Loup-Garou", "Voyante", "Voyante", "Voyante", "Assassin", "Villageois"])
        self.assertEqual(lire_roles("Loup ×2", "", 2)[0], ["Loup", "Loup"])

    def test_erreurs(self):
        self.assertIn("pour 2 joueur", lire_roles(LOUPS, "Villageois", 2)[1])
        self.assertIn("il manque", lire_roles("Loup", "", 3)[1])
        self.assertIn("aucun joueur", lire_roles("Loup", "Villageois", 0)[1])
        self.assertIsNotNone(lire_roles("x" * 41, "", 1)[1])
        self.assertIsNotNone(lire_roles(None, "", 1)[1])


class TestTirage(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(JOUEURS)

    def tirer(self):
        return self.controle.envoyer({"action": "roles", "valeur": "tirer", "liste": LOUPS, "autres": "Villageois"})

    def test_le_panneau_ne_voit_pas_qui_a_quoi(self):
        self.assertIsNone(self.tirer())
        public = self.controle.instantane()["roles"]
        self.assertEqual(public["composition"], {"Infect Père des Loups": 1, "Loup-Garou": 1, "Voyante": 1,
                                                 "Assassin": 1, "Villageois": 2})
        self.assertIsNone(public["reveles"])
        texte = str(self.controle.instantane())
        roles = {n: self.controle.role_de(n) for n in JOUEURS}
        for nom, role in roles.items():   # ni « Luno : Voyante », ni aucune paire nom/rôle
            self.assertNotIn(f"'{nom}': '{role}'", texte)
        self.assertEqual(Counter(roles.values()), Counter(public["composition"]))

    def test_composition_ne_trahit_pas_l_ordre(self):
        for _ in range(20):
            self.tirer()
            compo = list(self.controle.instantane()["roles"]["composition"])
            self.assertEqual(compo, sorted(compo))
            self.assertEqual(self.controle.instantane()["roles"]["joueurs"], JOUEURS)   # ordre de la liste

    def test_vraiment_au_hasard(self):
        voyantes = Counter()
        for _ in range(300):
            self.tirer()
            voyantes[next(n for n in JOUEURS if self.controle.role_de(n) == "Voyante")] += 1
        self.assertEqual(set(voyantes), set(JOUEURS))   # chacun a été voyante au moins une fois
        self.assertLess(max(voyantes.values()), 100)    # personne ne l'est trop souvent (50 en moyenne)

    def test_reveler_effacer_supprimer(self):
        self.assertEqual(self.controle.envoyer({"action": "roles", "valeur": "reveler"}), "pas de rôles à révéler")
        self.tirer()
        self.controle.envoyer({"action": "roles", "valeur": "reveler"})
        self.assertEqual(len(self.controle.instantane()["roles"]["reveles"]), 6)
        self.controle.envoyer({"action": "supprimer", "nom": "Noa"})
        self.controle.traiter(None, [])
        self.assertIsNone(self.controle.role_de("Noa"))
        self.controle.envoyer({"action": "roles", "valeur": "effacer"})
        self.assertIsNone(self.controle.instantane()["roles"]["tirage"])
        self.assertIsNone(self.controle.role_de("Luno"))
        self.assertIsNotNone(self.controle.envoyer({"action": "roles", "valeur": "n'importe quoi"}))


class TestSalon(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(JOUEURS)
        self.salon = SalonVocal(self.controle, port_libre())
        self.ids = {n: self.salon.rejoindre(n)[1] for n in JOUEURS[:4]}

    def tearDown(self):
        self.salon.fermer()

    def participant(self, nom):
        return self.salon.participants[self.ids[nom]["id"]]

    def tirer(self):
        self.controle.envoyer({"action": "roles", "valeur": "tirer", "liste": LOUPS, "autres": "Villageois"})

    def test_chacun_recoit_le_sien_seulement(self):
        self.tirer()
        for nom in JOUEURS[:4]:
            (m,) = messages(self.participant(nom))
            self.assertEqual(m["role"], self.controle.role_de(nom))
            self.assertIsNone(m["reveles"])
            autres = [self.controle.role_de(n) for n in JOUEURS if n != nom]
            self.assertNotIn("roles", m)   # pas la liste complète
            self.assertEqual(set(m["composition"]), {"Infect Père des Loups", "Loup-Garou", "Voyante",
                                                     "Assassin", "Villageois"})
            self.assertTrue(autres)

    def test_qui_arrive_apres_recoit_le_sien(self):
        self.tirer()
        r = self.salon.rejoindre("Sam")[1]
        (m,) = messages(self.salon.participants[r["id"]])
        self.assertEqual(m["role"], self.controle.role_de("Sam"))

    def voyante(self):
        """Refait des tirages jusqu'à ce que la voyante soit dans le salon."""
        while True:
            self.tirer()
            for nom in JOUEURS[:4]:
                if self.controle.role_de(nom) == "Voyante":
                    return nom

    def test_pouvoir_de_la_voyante(self):
        maintenant = [1000.0]
        ancien = sv.time.monotonic
        sv.time.monotonic = lambda: maintenant[0]
        try:
            voyante = self.voyante()
            autre = next(n for n in JOUEURS[:4] if n != voyante)
            jeton = self.ids[voyante]["jeton"]
            m = messages(self.participant(voyante))[-1]
            self.assertEqual(m["pouvoir"]["pret_dans"], 0)
            self.assertEqual(sorted(m["joueurs"]), sorted(JOUEURS))
            code, r = self.salon.voir(jeton, "noa")   # pas dans le salon mais dans la liste : OK
            self.assertEqual(code, 200, r)
            self.assertEqual((code, r["nom"], r["role"]), (200, "Noa", self.controle.role_de("Noa")))
            code, r = self.salon.voir(jeton, autre)
            self.assertEqual(code, 429)                  # 5 minutes à attendre
            maintenant[0] += 299
            self.assertEqual(self.salon.voir(jeton, autre)[0], 429)
            maintenant[0] += 2
            code, r = self.salon.voir(jeton, autre)
            self.assertEqual((code, r["role"]), (200, self.controle.role_de(autre)))
            maintenant[0] += 400
            self.assertEqual(self.salon.voir(jeton, voyante)[0], 400)    # pas soi-même
            self.assertEqual(self.salon.voir(jeton, "Inconnu")[0], 400)
            # Les autres n'ont pas ce pouvoir, et un faux jeton ne marche pas
            self.assertEqual(self.salon.voir(self.ids[autre]["jeton"], voyante)[0], 403)
            self.assertEqual(self.salon.voir("faux", autre)[0], 404)
            # Nouveau tirage : le délai repart de zéro pour la nouvelle voyante
            nouvelle = self.voyante()
            self.assertEqual(self.salon.voir(self.ids[nouvelle]["jeton"],
                                             next(n for n in JOUEURS if n != nouvelle))[0], 200)
        finally:
            sv.time.monotonic = ancien

    def test_reveler_envoie_tout_a_tout_le_monde(self):
        self.tirer()
        self.controle.envoyer({"action": "roles", "valeur": "reveler"})
        m = messages(self.participant("Star"))[-1]
        self.assertEqual(m["reveles"], {n: self.controle.role_de(n) for n in JOUEURS})


if __name__ == "__main__":
    unittest.main()
