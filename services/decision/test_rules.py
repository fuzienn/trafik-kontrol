"""Karar kurallarının testleri: python -m unittest discover -s services/decision"""
import unittest

from rules import IntersectionRules

THRESHOLDS = {
    "density_levels": {"medium": {"max_occupancy": 40, "max_queue": 8}},
    "hysteresis": {"exit_high_occupancy": 12, "exit_high_queue": 2},
    "control": {"consecutive_windows": 3, "min_control_interval_s": 120, "default_plan": "balanced"},
}


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.t = IntersectionRules(THRESHOLDS), 0

    def feed(self, main_queue=0, side_queue=0, main_occ=0, n=1, step=20):
        """n pencere işler, plan değişikliklerini (zaman, plan) olarak döndürür."""
        out = []
        for _ in range(n):
            self.t += step
            d = self.rules.update({"sim_time": self.t, "plan": self.rules.plan,
                                   "main_queue": main_queue, "main_occupancy": main_occ,
                                   "side_queue": side_queue, "side_occupancy": 0})
            if d:
                out.append((self.t, d[0]))
        return out

    def test_ancak_uc_ardisik_yogun_pencerede_degisir(self):
        self.assertEqual(self.feed(main_queue=9, n=2), [])
        self.assertEqual(self.feed(main_queue=9), [(60, "main_priority")])

    def test_arada_dusen_yogunluk_sayaci_sifirlar(self):
        self.feed(main_queue=9, n=2)
        self.feed(main_queue=0)
        self.assertEqual(self.feed(main_queue=9, n=2), [])

    def test_doluluk_tek_basina_yeterlidir(self):
        self.assertEqual(self.feed(main_occ=41, n=3), [(60, "main_priority")])

    def test_yan_yol_ve_iki_yonlu_yogunluk(self):
        self.assertEqual(self.feed(side_queue=9, n=3), [(60, "side_priority")])
        self.assertEqual(self.feed(main_queue=9, side_queue=9, n=10), [(180, "balanced")])

    def test_hysteresis_ara_degerde_plani_korur(self):
        self.feed(main_queue=9, n=3)
        self.assertEqual(self.feed(main_queue=5, n=20), [])      # çıkış eşiğinin (2) üstünde
        self.assertEqual([p for _, p in self.feed(main_queue=1, n=3)], ["balanced"])

    def test_en_az_kontrol_araligi(self):
        self.feed(main_queue=9, n=3)                             # t=60'ta değişti
        self.assertEqual(self.feed(main_queue=0, n=10), [(180, "balanced")])


if __name__ == "__main__":
    unittest.main()
