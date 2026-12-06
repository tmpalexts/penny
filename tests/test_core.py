"""Test senza dipendenze pesanti: cuore, profilo e frasi di Penny & Friends."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "penny"))

from penny.geometry import default_pet_x, prop_target_x, reachable_prop_x  # noqa: E402
from penny.profile import QUESTION_OPTIONS, QUESTIONS, Profile  # noqa: E402
from penny.rhythm import BehaviorRhythm  # noqa: E402
from penny.tips import JOKES, TIPS, _Bag  # noqa: E402


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "profilo.json"
        self.profile = Profile(path=str(self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_nasce_e_salva_un_profilo_locale(self):
        self.assertTrue(self.path.exists())
        self.assertEqual(len(self.profile.install_id), 12)
        again = Profile(path=str(self.path))
        self.assertEqual(again.install_id, self.profile.install_id)

    def test_rinomina_con_cronologia_e_limite(self):
        self.profile.rename_pet("nina", "Fuffy", "Nina")
        name = self.profile.rename_pet("nina", "  Nome lunghissimo oltre il limite  ", "Nina")
        self.assertEqual(len(name), 18)
        pet = self.profile.snapshot()["pets"]["nina"]
        self.assertEqual(pet["name_history"], ["Fuffy"])

    def test_domande_senza_ripetizioni_fino_a_esaurimento(self):
        asked = set()
        for _ in range(len(QUESTIONS)):
            qid, _text = self.profile.next_question()
            self.assertNotIn(qid, asked)
            asked.add(qid)
            self.profile.record_question(qid)
        self.assertEqual(asked, {q[0] for q in QUESTIONS})

    def test_domanda_annunciata_e_quella_mostrata_nel_menu(self):
        qid, text = self.profile.prepare_question("menu", gap_hint=2700)
        self.assertFalse(self.profile.question_due())
        self.assertEqual(self.profile.next_question("menu"), (qid, text))
        self.assertNotIn(qid, self.profile.data["user"]["questions_asked"])
        self.profile.record_question(qid)
        self.assertIn(qid, self.profile.data["user"]["questions_asked"])
        self.assertIsNone(self.profile.data.get("ready_question"))

    def test_tutte_le_domande_hanno_risposte_cliccabili(self):
        for qid, _text, _tags in QUESTIONS:
            self.assertTrue(QUESTION_OPTIONS.get(qid), qid)

    def test_risposte_diventano_interessi_locali(self):
        topics = self.profile.record_answer(
            "q_music", "Che musica ami?", "Ascolto jazz mentre cucino", ["jazz"]
        )
        self.assertIn("jazz", topics)
        self.assertIn("jazz", self.profile.top_interests())
        snap = self.profile.snapshot()
        self.assertEqual(snap["answers_count"], 1)

    def test_chat_online_non_contiene_dati_del_profilo(self):
        self.profile.rename_pet("nina", "Fuffy", "Nina")
        self.profile.record_answer(
            "q_music", "Che musica ami?", "Ascolto jazz mentre cucino", ["jazz"]
        )
        safe = self.profile.chat_persona("nina")
        self.assertIn("Fuffy", safe)
        self.assertNotIn("jazz", safe.lower())
        self.assertNotIn("cucino", safe.lower())
        # L'anteprima locale può contenere i dati, ma non va mai usata online.
        self.assertIn("jazz", self.profile.persona_extra("nina").lower())

    def test_momenti_locali_e_cancellazione_semplice(self):
        self.profile.add_moment("gratitudine", "Il sole sul tavolo")
        self.profile.add_moment("checkin", mood="Sereno")
        self.assertEqual(len(self.profile.moments()), 2)
        self.assertTrue(self.profile.delete_moment(0))
        self.assertEqual(self.profile.moments()[0]["mood"], "Sereno")
        self.profile.erase_local_data()
        self.assertEqual(self.profile.moments(), [])
        self.assertFalse(self.profile.wellbeing_pref("reminders"))
        self.assertTrue(self.path.exists())

    def test_personalita_limitata_fra_zero_e_uno(self):
        for _ in range(100):
            self.profile.reward("buddy", "playful", 0.1)
        self.assertEqual(self.profile.axes("buddy")["playful"], 1.0)
        for _ in range(100):
            self.profile.reward("buddy", "playful", -0.1)
        self.assertEqual(self.profile.axes("buddy")["playful"], 0.0)


class GeometryTests(unittest.TestCase):
    def test_fila_iniziale_resta_dentro_schermi_stretti_e_larghi(self):
        for width in (800, 1024, 1920):
            xs = [default_pet_x(0, width - 1, 260, i, 3) for i in range(3)]
            for x in xs:
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x + 260, width)
            # Penny resta a destra; gli altri seguono verso sinistra.
            self.assertGreater(xs[0], xs[1])
            self.assertGreater(xs[1], xs[2])
        self.assertEqual(default_pet_x(0, 799, 260, 2, 3), 3)

    def test_biscotto_resta_raggiungibile_anche_dal_bordo_destro(self):
        right = 799
        pet_home = default_pet_x(0, right, 260, 0, 3)
        x = reachable_prop_x(pet_home + 300, 30, 260, 0, right)
        target = prop_target_x(x, 260, 0, right)
        pet_x = max(4, min(target, right - 260 - 4 + 1))
        pet_center = pet_x + 130
        prop_center = x + 15
        self.assertLessEqual(abs(prop_center - pet_center), 70)
        self.assertLessEqual(x + 30, right + 1)

    def test_target_oggetto_non_supera_i_limiti_del_monitor(self):
        self.assertEqual(prop_target_x(-500, 260, 0, 1919), 4)
        self.assertEqual(prop_target_x(5000, 260, 0, 1919), 1919 - 260 - 4 + 1)

    def test_stesso_blocco_stesso_seme(self):
        now = datetime(2026, 12, 6, 18, 20)
        a = BehaviorRhythm("cat", "Nina")
        b = BehaviorRhythm("cat", "Nina")
        a.reseed(now)
        b.reseed(now)
        self.assertEqual([a._rng.random() for _ in range(5)], [b._rng.random() for _ in range(5)])

    def test_energia_circadiana_sempre_nei_limiti(self):
        for kind in ("cat", "dog", "pen"):
            rhythm = BehaviorRhythm(kind, "Test")
            for hour in range(24):
                energy = rhythm.circadian(datetime(2026, 12, 6, hour))
                self.assertGreaterEqual(energy, 0.35)
                self.assertLessEqual(energy, 1.0)

    def test_azioni_e_pause_sempre_valide(self):
        rhythm = BehaviorRhythm("dog", "Buddy")
        valid = {"walk", "sound", "jump", "gesture", "signature", "play", "curiosity", "pause"}
        last = None
        for _ in range(100):
            last = rhythm.pick_action(last, energy=75, happiness=80)
            self.assertIn(last, valid)
            pause = rhythm.next_pause_ms(last)
            self.assertGreaterEqual(pause, 1800)
            self.assertLessEqual(pause, 16000)

    def test_camminata_resta_sul_pavimento(self):
        rhythm = BehaviorRhythm("cat", "Nina")
        for _ in range(20):
            x, y = rhythm.next_walk_target(500, 777, (0, 0, 1920, 1080))
            self.assertEqual(y, 777)
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x, 1920)


class TipsTests(unittest.TestCase):
    def test_sacchetto_non_ripete_finche_ha_alternative(self):
        pool = [f"frase-{i}" for i in range(30)]
        bag = _Bag(pool)
        drawn = [bag.next() for _ in range(100)]
        for previous, current in zip(drawn, drawn[1:]):
            self.assertNotEqual(previous, current)

    def test_contenuti_adatti_a_tutti(self):
        self.assertGreaterEqual(len(TIPS), 30)
        self.assertGreaterEqual(len(JOKES), 15)
        for text in TIPS + JOKES:
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)


if __name__ == "__main__":
    unittest.main()
