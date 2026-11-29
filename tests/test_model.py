"""
Automated checks for the zone time model and data collector.

Run from the project folder:
    python -m unittest discover tests

They run offline: NHL responses are faked with unittest.mock, and the model tests
use the real saved data in zone_model_cache.json. Test-only numbers (like the
made-up line y = 3 + 2a - b below) are never shown in the dashboard.
"""

import json
import os
import unittest
from unittest import mock

import nhl_zone_model as zm
import nhl_zone_time as zt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "zone_model_cache.json")


def load_cached():
    """(rows, seasons, current, cache) from zone_model_cache.json."""
    with open(CACHE, encoding="utf-8") as f:
        cache = json.load(f)
    seasons = sorted(int(k) for k in cache if "|" not in k)
    rows = [r for k in cache if "|" not in k for r in cache[k]]
    return rows, seasons, max(seasons), cache


# --------------------------------------------------------------------------- math

class TestSolve(unittest.TestCase):
    def test_two_by_two(self):
        # 2x + y = 5 and x + 3y = 10  ->  x = 1, y = 3
        x = zm.solve([[2, 1], [1, 3]], [5, 10])
        self.assertAlmostEqual(x[0], 1)
        self.assertAlmostEqual(x[1], 3)


class TestRidgeModel(unittest.TestCase):
    def setUp(self):
        # A made-up exact relationship: y = 3 + 2a - b
        self.rows = [{"a": a, "b": b, "y": 3 + 2 * a - b}
                     for a in range(5) for b in range(5)]

    def test_recovers_a_known_line(self):
        m = zm.RidgeModel(alpha=1e-9).fit(self.rows, "y", feats=["a", "b"])
        for r in self.rows:
            self.assertAlmostEqual(m.predict(r), r["y"], places=6)

    def test_penalty_shrinks_coefficients(self):
        loose = zm.RidgeModel(alpha=1e-9).fit(self.rows, "y", feats=["a", "b"])
        tight = zm.RidgeModel(alpha=100).fit(self.rows, "y", feats=["a", "b"])
        for f in ("a", "b"):
            self.assertLess(abs(tight.coef[f]), abs(loose.coef[f]))


# --------------------------------------------------------------------------- dates & cache

class TestSameDateIn(unittest.TestCase):
    def test_autumn_uses_start_year(self):
        self.assertEqual(zm.same_date_in(20242025, "2026-11-26"), "2024-11-26")

    def test_spring_uses_end_year(self):
        self.assertEqual(zm.same_date_in(20242025, "2027-03-15"), "2025-03-15")

    def test_leap_day_into_non_leap_year(self):
        self.assertEqual(zm.same_date_in(20242025, "2028-02-29"), "2025-02-28")

    def test_leap_day_into_leap_year(self):
        self.assertEqual(zm.same_date_in(20232024, "2028-02-29"), "2024-02-29")


class TestStatsToDateCache(unittest.TestCase):
    def test_keeps_one_snapshot_per_season(self):
        cache = {}
        fake = {1: {"name": "Team"}}
        with mock.patch.object(zm, "fetch_team_stats", return_value=fake) as fetch:
            zm.stats_to_date(20232024, "2023-11-26", cache)
            zm.stats_to_date(20232024, "2023-11-26", cache)  # second call: from cache
            self.assertEqual(fetch.call_count, 1)
            zm.stats_to_date(20232024, "2023-11-27", cache)  # next day replaces it
        keys = [k for k in cache if k.startswith("todate|20232024|")]
        self.assertEqual(keys, ["todate|20232024|2023-11-27"])

    def test_removes_leftover_snapshots_already_in_cache(self):
        cache = {"todate|20232024|2023-11-26": {}, "todate|20232024|2023-11-27": {}}
        zm.stats_to_date(20232024, "2023-11-27", cache)  # already cached: no download
        self.assertEqual(list(cache), ["todate|20232024|2023-11-27"])

    def test_today_is_never_cached(self):
        cache = {}
        today = zm.datetime.date.today().isoformat()
        with mock.patch.object(zm, "fetch_team_stats", return_value={}):
            zm.stats_to_date(20992100, today, cache)
        self.assertEqual(cache, {})


# --------------------------------------------------------------------------- full model

@unittest.skipUnless(os.path.exists(CACHE), "zone_model_cache.json not found")
class TestFitAll(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.seasons, cls.current, cls.cache = load_cached()

    def test_fits_and_beats_guessing_the_average(self):
        res = zm.fit_all(self.rows, self.seasons, self.current, self.cache, forecast=False)
        train = [r for r in self.rows if r["season"] != self.current]
        for t in zm.TARGETS:
            m = res["metrics"][t]
            self.assertLess(m["mae"], m["baseline_mae"])
            self.assertIn(res["alpha"][t], zm.ALPHA_GRID)
        self.assertEqual(len(res["cv"]), len(train) * len(zm.TARGETS))

    def test_early_season_skips_forecast_instead_of_crashing(self):
        # Early October: past seasons had no games yet on this date.
        with mock.patch.object(zm, "stats_to_date", return_value={}):
            res = zm.fit_all(self.rows, self.seasons, self.current, self.cache,
                             today="2026-10-01", forecast=True)
        self.assertIsNone(res["forecast"])
        self.assertIn("not available yet", res["forecast_note"])

    def test_forecast_ranges_are_ordered(self):
        snapshots = {int(k.split("|")[1]): v for k, v in self.cache.items() if k.startswith("todate|")}
        current_rows = {r["team_id"]: r for r in self.rows if r["season"] == self.current}

        def fake_stats(season, until, cache):  # saved data instead of downloads
            if season == self.current:
                return current_rows
            return {int(k): v for k, v in snapshots.get(season, {}).items()}

        if len(snapshots) < zm.MIN_FORECAST_SEASONS:
            self.skipTest("not enough saved snapshots")
        with mock.patch.object(zm, "stats_to_date", side_effect=fake_stats):
            res = zm.fit_all(self.rows, self.seasons, self.current, self.cache, forecast=True)
        fc = res["forecast"]
        self.assertIsNotNone(fc)
        self.assertEqual(len(fc["forecast"]), len(current_rows))
        for p in fc["forecast"]:
            self.assertLess(p["oz_low"], p["forecast_oz"])
            self.assertLess(p["forecast_oz"], p["oz_high"])
            self.assertAlmostEqual(p["forecast_oz"] + p["forecast_dz"] + p["forecast_nz"], 100)


# --------------------------------------------------------------------------- collector

class TestCurrentTeams(unittest.TestCase):
    STANDINGS = {"standings": [{"teamAbbrev": {"default": "UTA"}, "teamName": {"default": "Utah Mammoth"}}]}

    def _run(self, team_list):
        def fake_get_json(url, retries=3):
            return self.STANDINGS if "standings" in url else {"data": team_list}
        with mock.patch.object(zt, "get_json", side_effect=fake_get_json):
            return zt.get_current_teams()

    def test_picks_current_utah_in_either_order(self):
        old = {"id": 59, "triCode": "UTA", "fullName": "Utah Hockey Club"}
        new = {"id": 68, "triCode": "UTA", "fullName": "Utah Mammoth"}
        self.assertEqual(self._run([old, new])["UTA"]["id"], 68)
        self.assertEqual(self._run([new, old])["UTA"]["id"], 68)


if __name__ == "__main__":
    unittest.main()
