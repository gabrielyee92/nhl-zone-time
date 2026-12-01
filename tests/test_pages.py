"""
Smoke tests for the Streamlit app: every page must render without an error.

Uses Streamlit's built-in AppTest (no browser needed) and runs offline: the NHL
downloads are replaced with the saved data in zone_model_cache.json, and live
per-team requests are made to "fail" so the pages' fallback messages are exercised.

    python -m unittest discover tests
"""

import os
import unittest
from unittest import mock

import pandas as pd
from streamlit.testing.v1 import AppTest

import nhl_zone_model as zm
import nhl_zone_time as zt
import player_game_logs as pgl
from tests.test_model import CACHE, load_cached

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "streamlit_app.py")
TIMEOUT = 120


def _page_script(view_name):
    """Runs inside AppTest: render one page on its own."""
    import importlib

    from dashboard import data, theme
    theme.register_plotly()
    importlib.import_module(f"dashboard.views.{view_name}").render(data.load())


@unittest.skipUnless(os.path.exists(CACHE), "zone_model_cache.json not found")
class TestPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows, seasons, current, cache = load_cached()
        snapshots = {int(k.split("|")[1]): v for k, v in cache.items() if k.startswith("todate|")}
        current_rows = {r["team_id"]: r for r in rows if r["season"] == current}

        def fake_stats_to_date(season, until, cache):
            if season == current:
                return current_rows
            return {int(k): v for k, v in snapshots.get(season, {}).items()}

        def offline(*args, **kwargs):
            raise RuntimeError("offline test")

        cls.patches = [
            mock.patch.object(zm, "current_season", return_value=current),
            mock.patch.object(zm, "build_dataset", side_effect=lambda s, c, cache: list(rows)),
            mock.patch.object(zm, "stats_to_date", side_effect=fake_stats_to_date),
            mock.patch.object(zt, "get_json", side_effect=offline),
            mock.patch.object(pgl, "get_json", side_effect=offline),  # imported by name there
        ]
        for p in cls.patches:
            p.start()
        from dashboard import data
        data.load.clear()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()

    def _run(self, at):
        at.run(timeout=TIMEOUT)
        self.assertEqual([e.value for e in at.exception], [], "page raised an error")
        return at

    def page(self, view_name):
        return self._run(AppTest.from_function(_page_script, args=(view_name,),
                                               default_timeout=TIMEOUT))

    # ---- the app shell
    def test_app_shell_uses_new_name(self):
        at = self._run(AppTest.from_file(APP, default_timeout=TIMEOUT))
        self.assertEqual(at.title[0].value, "League Overview")
        self.assertIn("Yee Hockey Data", at.sidebar.markdown[0].value)
        captions = " ".join(c.value for c in at.sidebar.caption)
        self.assertIn("https://yee-platform.vercel.app/products/hockey", captions)
        self.assertIn("not affiliated with or endorsed by the NHL", captions)

    def test_app_shell_has_studios_bar(self):
        at = self._run(AppTest.from_file(APP, default_timeout=TIMEOUT))
        bars = [m.value for m in at.main.markdown if 'class="studios-bar"' in m.value]
        self.assertEqual(len(bars), 1)
        for path in ("/", "/products", "/about", "/contact"):
            self.assertIn(f'href="https://yee-platform.vercel.app{path}" target="_blank"', bars[0])

    # ---- Player Explorer
    def _clear_player_caches(self):
        from dashboard import data
        for fn in (data.player_teams, data.team_roster, data.player_profile,
                   data._game_log_live, data._game_log_past):
            fn.clear()

    def test_player_explorer_offline(self):
        self._clear_player_caches()
        at = self.page("player_explorer")
        self.assertTrue(any("could not be downloaded" in w.value for w in at.warning))

    def test_player_explorer_skater_and_goalie(self):
        from tests.test_player_game_logs import GOALIE_GAMES, ROSTERS, SKATER_GAMES
        rows, _, current, _ = load_cached()
        prev = current - 10001  # e.g. 20262027 -> 20252026
        landing = {  # test-only profiles with official-style season totals
            11: {"firstName": {"default": "Tim"}, "lastName": {"default": "Stützle"}, "position": "C",
                 "sweaterNumber": 18, "currentTeamAbbrev": "AAA", "seasonTotals": [
                     {"leagueAbbrev": "NHL", "season": prev, "gameTypeId": 2, "gamesPlayed": 80, "goals": 30,
                      "assists": 40, "points": 70, "teamName": {"default": "Team A"}},
                     {"leagueAbbrev": "NHL", "season": current, "gameTypeId": 2, "gamesPlayed": 2, "goals": 2,
                      "assists": 2, "points": 4, "teamName": {"default": "Team A"}}]},
            12: {"firstName": {"default": "Sam"}, "lastName": {"default": "Smith"}, "position": "G",
                 "sweaterNumber": 30, "currentTeamAbbrev": "AAA", "seasonTotals": [
                     {"leagueAbbrev": "NHL", "season": current, "gameTypeId": 2, "gamesPlayed": 3, "wins": 1,
                      "losses": 0, "otLosses": 1, "shotsAgainst": 60, "goalsAgainst": 4,
                      "teamName": {"default": "Team A"}}]},
        }

        def fake(url, retries=3):
            if "/roster/" in url:
                return ROSTERS[url.split("/roster/")[1].split("/")[0]]
            pid = int(url.split("/player/")[1].split("/")[0])
            if "/landing" in url:
                return landing[pid]
            return {"gameLog": list(GOALIE_GAMES if pid == 12 else SKATER_GAMES)}

        self._clear_player_caches()
        teams = {"AAA": {"name": "Team A"}, "BBB": {"name": "Team B"}}
        try:
            with mock.patch.object(pgl, "get_json", side_effect=fake), \
                 mock.patch.object(zt, "get_current_teams", return_value=teams):
                at = self.page("player_explorer")
                self.assertEqual([t.label for t in at.tabs], ["Season", "Game log", "Career"])
                at.sidebar.selectbox(key="pe_player_AAA").set_value(11)
                self._run(at)
                self.assertIn("Tim Stützle", at.subheader[0].value)
                metrics = {m.label: m.value for m in at.metric}
                self.assertEqual(metrics["Points"], "4")
                self.assertEqual(metrics["Shooting %"], "25.0%")

                at.sidebar.selectbox(key="pe_player_AAA").set_value(12)  # the goalie
                self._run(at)
                metrics = {m.label: m.value for m in at.metric}
                self.assertEqual(metrics["Record"], "1-0-1")
                self.assertEqual(metrics["Save %"], "0.933")
        finally:
            self._clear_player_caches()

    # ---- each section
    def test_overview(self):
        at = self.page("overview")
        at.sidebar.radio(key="ov_sit").set_value("pp")  # live splits unavailable -> fallback
        self._run(at)
        self.assertTrue(any("could not be downloaded" in w.value for w in at.warning))

    def test_team_explorer(self):
        at = self.page("team_explorer")
        self.assertEqual([t.label for t in at.tabs], ["Team stats", "Zone time", "Season history", "Compare"])
        labels = [m.label for m in at.metric]
        for expected in ("Corsi % (5-on-5)", "Offensive-zone start % (5-on-5)", "Faceoff win %",
                         "Shots for per game", "Shots against per game", "Power play %", "Penalty kill %"):
            self.assertIn(expected, labels)
        # Extras are "offline" in this test class: the page must say so, not crash.
        self.assertTrue(any("could not be downloaded" in c.value for c in at.caption))

        at.sidebar.selectbox(key="te_team").set_value("Utah Mammoth")
        self._run(at)
        self.assertIn("Utah Mammoth", at.subheader[0].value)
        # Utah's 2024-25 season was played under another team id (Utah Hockey Club).
        at.selectbox(key="te_stats_season_68").set_value(20242025)
        at.selectbox(key="te_hist_stat").set_value("corsi_pct")
        self._run(at)

    def test_team_explorer_with_extra_stats(self):
        from dashboard import data
        rows, _, current, _ = load_cached()
        fake = pd.DataFrame([{  # test-only numbers, same for every team
            "team_id": r["team_id"], "name": r["name"], "pp_goals": 10, "pp_opps": 40,
            "sh_goals_against": 1, "ppga": 8, "times_sh": 38, "sh_goals_for": 2,
            "oz_fo": 400, "nz_fo": 300, "dz_fo": 300, "oz_fo_win": 50.0, "nz_fo_win": 50.0,
            "dz_fo_win": 50.0, "oz_fo_share": 40.0, "nz_fo_share": 30.0, "dz_fo_share": 30.0}
            for r in rows if r["season"] == current])
        data._extras_live.clear()
        try:
            with mock.patch.object(data, "_fetch_extras", return_value=fake):
                at = self.page("team_explorer")
            self.assertTrue(any("10 goals on 40 opportunities" in c.value for c in at.caption))
        finally:
            data._extras_live.clear()

    def test_historical_trends_any_stat(self):
        at = self.page("trends")
        cases = {  # stat -> label expected on the first "biggest mover" card
            "dz_pct": "Biggest improvement",          # zone time, lower is better (+ model misses)
            "corsi_pct": "Biggest improvement",       # team stat, higher is better
            "shots_against_pg": "Biggest improvement",  # team stat, lower is better
            "zone_start_pct": "Biggest increase",     # neither direction is "better"
        }
        for stat, first_card in cases.items():
            with self.subTest(stat=stat):
                at.sidebar.selectbox(key="ht_stat").set_value(stat)
                self._run(at)
                self.assertEqual(at.title[0].value, "Historical Trends")
                self.assertEqual(at.metric[0].label, first_card)

    def test_prediction_lab(self):
        at = self.page("prediction_lab")
        self.assertEqual(at.title[0].value, "Prediction Lab")
        self.assertEqual([t.label for t in at.tabs],
                         ["Predictions", "Season forecast", "Accuracy", "How the model thinks"])
        text = " ".join(m.value for m in at.markdown)
        self.assertIn("In plain English", text)
        self.assertIn("seconds per game", text)                       # accuracy explained
        self.assertIn("the model expected", text)                     # one team explained
        self.assertIn("forecast for the end of the regular season", text)
        self.assertIn("move the prediction most", text)               # top drivers
        self.assertIn("Glossary", [e.label for e in at.expander])
        self.assertTrue(any("landed inside the range" in c.value for c in at.caption))

        # Explaining another team and switching to the defensive zone must still work.
        other = at.selectbox(key="pl_explain_team").options[-1]
        at.selectbox(key="pl_explain_team").set_value(other)
        at.sidebar.radio(key="pl_t").set_value("dz_pct")
        self._run(at)
        self.assertIn(other, " ".join(m.value for m in at.markdown))


if __name__ == "__main__":
    unittest.main()
