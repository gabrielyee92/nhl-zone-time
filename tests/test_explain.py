"""
Tests for the plain-English explanations (dashboard/explain.py).

The numbers below are made up for the tests; they check that each sentence says
what the numbers mean, picks the right words, and does its arithmetic correctly.

    python -m unittest discover tests
"""

import unittest

from dashboard import explain

METRICS = {"mae": 0.65, "rmse": 0.79, "baseline_mae": 1.18, "r2": 0.76}


class TestUnits(unittest.TestCase):
    def test_one_point_is_36_seconds(self):
        self.assertEqual(explain.seconds(1), 36)
        self.assertEqual(explain.seconds(-2.2), 79.2)  # direction doesn't matter


class TestAccuracySentences(unittest.TestCase):
    def test_states_each_metric_correctly(self):
        text = " ".join(explain.accuracy_sentences(METRICS, "Offensive zone %"))
        self.assertIn("0.65 points", text)
        self.assertIn("23 seconds per game", text)   # 0.65 * 36 = 23.4
        self.assertIn("1.8x smaller", text)          # 1.18 / 0.65 = 1.82
        self.assertIn("76%", text)
        self.assertIn("RMSE (0.79)", text)


class TestGapVerdict(unittest.TestCase):
    def test_small_gap_is_in_line(self):
        self.assertEqual(explain.gap_verdict(0.3, 0.65, 0.79)[1], "neutral")

    def test_medium_gap_is_somewhat(self):
        phrase, tone = explain.gap_verdict(1.0, 0.65, 0.79)
        self.assertTrue(phrase.startswith("somewhat more"))
        self.assertEqual(tone, "good")

    def test_big_gap_is_a_lot(self):
        phrase, tone = explain.gap_verdict(-2.2, 0.65, 0.79)  # 2.2 >= 2 * 0.79
        self.assertTrue(phrase.startswith("a lot less"))
        self.assertEqual(tone, "bad")

    def test_defensive_zone_direction_flips_tone(self):
        # More defensive-zone time than expected is BAD for the team.
        self.assertEqual(explain.gap_verdict(1.5, 0.65, 0.79, good_high=False)[1], "bad")


class TestTeamSentences(unittest.TestCase):
    def test_team_prediction_with_big_gap(self):
        errors = [0.1, -0.2, 0.5, -0.9, 2.5]  # 1 of 5 is at least 2.2 points
        text = explain.team_prediction("Boston Bruins", 39.2, 41.4, "Offensive zone %", 0.65, 0.79, errors)
        self.assertIn("39.2%", text)
        self.assertIn("41.4%", text)
        self.assertIn("2.2 points less", text)
        self.assertIn("79 seconds per game", text)
        self.assertIn("20%", text)
        self.assertIn("offensive zone", text)

    def test_team_prediction_in_line(self):
        text = explain.team_prediction("Team", 41.0, 40.8, "Offensive zone %", 0.65, 0.79, [0.1])
        self.assertIn("in line with what its stats predict", text)

    def test_forecast_sentence(self):
        text = explain.forecast_sentence("Carolina Hurricanes", 45.9, 44.9, 43.9, 46.0,
                                         "Offensive zone %", 0.44)
        for piece in ("45.9%", "44.9%", "43.9% and 46.0%", "56% on last season", "44% on this season"):
            self.assertIn(piece, text)


class TestCoverageAndDrivers(unittest.TestCase):
    def test_coverage(self):
        # misses of 0.5, 1.0, 2.0 against a half-width of 1.0 -> 2 of 3 inside
        self.assertAlmostEqual(explain.coverage([40, 41, 42], [40.5, 40, 40], 1.0), 2 / 3)

    def test_share_at_least(self):
        self.assertEqual(explain.share_at_least([0.1, -1.0, 2.0, -3.0], 1.0), 0.75)

    def test_top_drivers_orders_by_size(self):
        text = explain.top_drivers({"a": 0.1, "b": -0.5, "c": 0.3, "d": 0.05}, str.upper)
        self.assertLess(text.index("B (-0.50)"), text.index("C (+0.30)"))
        self.assertIn("and A (+0.10)", text)
        self.assertNotIn("D (", text)

    def test_glossary_covers_terms_used_on_the_page(self):
        for term in ("MAE (typical error)", "RMSE", "R² (out-of-sample)", "80% range",
                     "Cross-validation (leave-one-season-out)", "Ridge regression"):
            self.assertIn(term, explain.GLOSSARY)


if __name__ == "__main__":
    unittest.main()
