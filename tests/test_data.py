"""
Tests for the dashboard's data helpers (no network: NHL responses are faked).

    python -m unittest discover tests
"""

import unittest
from unittest import mock

import pandas as pd

from dashboard import data
from dashboard.views import common, team_explorer


def _fake_get_json(url, retries=3):
    """Two made-up teams, in the shape the NHL stats API returns (test-only numbers)."""
    rows = {
        "powerplay": [
            {"teamId": 1, "teamFullName": "Team A", "powerPlayGoalsFor": 10, "ppOpportunities": 40,
             "shGoalsAgainst": 1},
            {"teamId": 2, "teamFullName": "Team B", "powerPlayGoalsFor": 5, "ppOpportunities": 50,
             "shGoalsAgainst": 0}],
        "penaltykill": [
            {"teamId": 1, "teamFullName": "Team A", "ppGoalsAgainst": 6, "timesShorthanded": 30,
             "shGoalsFor": 2},
            {"teamId": 2, "teamFullName": "Team B", "ppGoalsAgainst": 9, "timesShorthanded": 35,
             "shGoalsFor": 0}],
        "faceoffpercentages": [
            {"teamId": 1, "teamFullName": "Team A", "offensiveZoneFaceoffs": 50,
             "neutralZoneFaceoffs": 30, "defensiveZoneFaceoffs": 20, "offensiveZoneFaceoffPct": 0.55,
             "neutralZoneFaceoffPct": 0.5, "defensiveZoneFaceoffPct": 0.45},
            {"teamId": 2, "teamFullName": "Team B", "offensiveZoneFaceoffs": 20,
             "neutralZoneFaceoffs": 30, "defensiveZoneFaceoffs": 50, "offensiveZoneFaceoffPct": 0.45,
             "neutralZoneFaceoffPct": 0.5, "defensiveZoneFaceoffPct": 0.55}],
    }
    endpoint = url.split("/team/")[1].split("?")[0]
    return {"data": rows[endpoint]}


class TestExtras(unittest.TestCase):
    def test_merges_endpoints_and_computes_zone_shares(self):
        with mock.patch.object(data.zt, "get_json", side_effect=_fake_get_json):
            df = data._fetch_extras(20252026).set_index("team_id")
        self.assertEqual(df.loc[1, "pp_goals"], 10)
        self.assertEqual(df.loc[2, "times_sh"], 35)
        self.assertAlmostEqual(df.loc[1, "oz_fo_share"], 50.0)   # 50 of 100 faceoffs
        self.assertAlmostEqual(df.loc[2, "dz_fo_share"], 50.0)
        self.assertAlmostEqual(df.loc[1, "oz_fo_win"], 55.0)     # 0.55 -> 55%
        shares = df[["oz_fo_share", "nz_fo_share", "dz_fo_share"]].sum(axis=1)
        self.assertTrue((shares.round(9) == 100).all())

    def test_offline_returns_none_instead_of_crashing(self):
        with mock.patch.object(data.zt, "get_json", side_effect=RuntimeError("offline")):
            self.assertIsNone(data._extras(20252026))


class TestStatHelpers(unittest.TestCase):
    def test_ranks_respect_which_direction_is_good(self):
        sdf = pd.DataFrame({"team_id": [1, 2, 3],
                            "shots_against_pg": [25.0, 30.0, 28.0],   # lower is better
                            "corsi_pct": [0.48, 0.55, 0.50]})          # higher is better
        self.assertEqual(team_explorer._rank(sdf, "shots_against_pg", 1), 1)
        self.assertEqual(team_explorer._rank(sdf, "corsi_pct", 2), 1)

    def test_formatting(self):
        self.assertEqual(common.fmt_stat("corsi_pct", 0.591), "59.1%")
        self.assertEqual(common.fmt_stat("shots_for_pg", 32.158), "32.2")
        self.assertEqual(common.fmt_stat("oz_pct", 41.23), "41.2%")
        self.assertEqual(common.fmt_stat("corsi_pct", float("nan")), "-")

    def test_colors_follow_which_direction_is_good(self):
        self.assertEqual(common.stat_colorscale("corsi_pct"), "RdYlGn")          # higher is better
        self.assertEqual(common.stat_colorscale("dz_pct"), "RdYlGn_r")           # lower is better
        self.assertEqual(common.stat_colorscale("zone_start_pct"), "Blues")      # neither

    def test_every_stat_has_a_direction_and_label(self):
        for col in common.ALL_STATS:
            self.assertIn(col, data.HIGHER_IS_BETTER)
            self.assertTrue(common.stat_label(col))

    def test_corsi_is_labelled_five_on_five(self):
        self.assertIn("5-on-5", common.stat_label("corsi_pct"))


if __name__ == "__main__":
    unittest.main()
