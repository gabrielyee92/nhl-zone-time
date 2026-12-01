"""
Tests for player_game_logs.py. Offline: NHL responses are faked, and every number
below is made up for the test (not real player stats).

    python -m unittest discover tests
"""

import contextlib
import csv
import io
import os
import tempfile
import unittest
from unittest import mock

import player_game_logs as pgl

SKATER_GAMES = [  # deliberately out of date order, as a check that the log gets sorted
    {"gameId": 2, "gameDate": "2026-10-12", "teamAbbrev": "AAA", "opponentAbbrev": "CCC",
     "homeRoadFlag": "R", "goals": 0, "assists": 1, "points": 1, "plusMinus": -1,
     "powerPlayPoints": 1, "shorthandedPoints": 0, "gameWinningGoals": 0, "shots": 2, "pim": 0,
     "toi": "19:30", "commonName": {"default": "A"}},
    {"gameId": 1, "gameDate": "2026-10-10", "teamAbbrev": "AAA", "opponentAbbrev": "BBB",
     "homeRoadFlag": "H", "goals": 2, "assists": 1, "points": 3, "plusMinus": 2,
     "powerPlayPoints": 1, "shorthandedPoints": 0, "gameWinningGoals": 1, "shots": 6, "pim": 2,
     "toi": "20:30", "commonName": {"default": "A"}},
]
GOALIE_GAMES = [
    {"gameDate": "2026-10-10", "teamAbbrev": "AAA", "opponentAbbrev": "BBB", "homeRoadFlag": "H",
     "gamesStarted": 1, "decision": "W", "shotsAgainst": 30, "goalsAgainst": 1, "savePctg": 29 / 30,
     "shutouts": 0, "toi": "60:00"},
    {"gameDate": "2026-10-12", "teamAbbrev": "AAA", "opponentAbbrev": "CCC", "homeRoadFlag": "R",
     "gamesStarted": 1, "decision": "O", "shotsAgainst": 20, "goalsAgainst": 3, "savePctg": 17 / 20,
     "shutouts": 0, "toi": "62:00"},
    {"gameDate": "2026-10-14", "teamAbbrev": "AAA", "opponentAbbrev": "DDD", "homeRoadFlag": "H",
     "gamesStarted": 0, "shotsAgainst": 10, "goalsAgainst": 0, "savePctg": 1.0, "shutouts": 0,
     "toi": "18:00"},  # relief appearance: no decision
]
ROSTERS = {
    "AAA": {"forwards": [{"id": 11, "firstName": {"default": "Tim"}, "lastName": {"default": "Stützle"},
                          "positionCode": "C", "sweaterNumber": 18}],
            "defensemen": [],
            "goalies": [{"id": 12, "firstName": {"default": "Sam"}, "lastName": {"default": "Smith"},
                         "positionCode": "G", "sweaterNumber": 30}]},
    "BBB": {"forwards": [{"id": 21, "firstName": {"default": "Will"}, "lastName": {"default": "Smith"},
                          "positionCode": "C", "sweaterNumber": 2}],
            "defensemen": [], "goalies": []},
}


def fake_get_json(url, retries=3):
    if "/roster/" in url:
        return ROSTERS[url.split("/roster/")[1].split("/")[0]]
    if "/standings/now" in url:
        return {"standings": [{"seasonId": 20262027}]}
    if "/game-log/" in url:
        return {"seasonId": 20262027, "gameTypeId": 2, "gameLog": list(SKATER_GAMES)}
    if "/landing" in url:
        return {"firstName": {"default": "Tim"}, "lastName": {"default": "Stützle"}, "position": "C",
                "currentTeamAbbrev": "AAA"}
    raise AssertionError(f"unexpected url {url}")


class TestHelpers(unittest.TestCase):
    def test_normalize_ignores_accents_and_case(self):
        self.assertEqual(pgl.normalize("  Tim STÜTZLE "), "tim stutzle")

    def test_time_on_ice(self):
        self.assertAlmostEqual(pgl.toi_minutes("18:30"), 18.5)
        self.assertEqual(pgl.toi_minutes(None), 0.0)
        self.assertEqual(pgl.fmt_minutes(18.5), "18:30")

    def test_season_label(self):
        self.assertEqual(pgl.season_label(20262027), "2026-27")


class TestSummaries(unittest.TestCase):
    def test_skater_totals_and_rates(self):
        s = pgl.summarize_skater(SKATER_GAMES)
        self.assertEqual((s["games"], s["goals"], s["assists"], s["points"]), (2, 2, 2, 4))
        self.assertEqual(s["plus_minus"], 1)
        self.assertEqual(s["pp_points"], 2)
        self.assertAlmostEqual(s["points_per_game"], 2.0)
        self.assertAlmostEqual(s["shooting_pct"], 25.0)        # 2 goals on 8 shots
        self.assertAlmostEqual(s["avg_toi"], 20.0)             # (19.5 + 20.5) / 2

    def test_skater_with_no_shots_has_no_shooting_pct(self):
        self.assertIsNone(pgl.summarize_skater([{"goals": 0, "shots": 0, "toi": "10:00"}])["shooting_pct"])

    def test_goalie_record_save_pct_and_gaa(self):
        s = pgl.summarize_goalie(GOALIE_GAMES)
        self.assertEqual((s["wins"], s["losses"], s["ot_losses"]), (1, 0, 1))  # relief game: no decision
        self.assertEqual(s["starts"], 2)
        self.assertAlmostEqual(s["save_pct"], 56 / 60)          # (60 - 4) / 60
        self.assertAlmostEqual(s["gaa"], 4 * 60 / 140)           # 4 GA in 140 minutes

    def test_recent_form(self):
        f = pgl.recent_form(sorted(SKATER_GAMES, key=lambda g: g["gameDate"]), 1)
        self.assertEqual(f["last_n"], 1)
        self.assertEqual(f["last_avg"], 1)      # most recent game: 1 point
        self.assertEqual(f["season_avg"], 2)


class TestNhlRequests(unittest.TestCase):
    def setUp(self):
        self.patch = mock.patch.object(pgl, "get_json", side_effect=fake_get_json)
        self.get_json = self.patch.start()
        self.teams = mock.patch.object(pgl, "get_current_teams", return_value={"AAA": {}, "BBB": {}})
        self.teams.start()

    def tearDown(self):
        self.patch.stop()
        self.teams.stop()

    def test_find_player_without_accent(self):
        with contextlib.redirect_stderr(io.StringIO()):
            found = pgl.find_players("stutzle")
        self.assertEqual([p["id"] for p in found], [11])

    def test_find_lists_every_match(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual({p["id"] for p in pgl.find_players("smith")}, {12, 21})
        self.assertEqual([p["id"] for p in pgl.find_players("smith", team="bbb")], [21])
        self.assertEqual([p["id"] for p in pgl.find_players("will smith", team="BBB")], [21])

    def test_game_log_asks_for_an_explicit_season_and_sorts_oldest_first(self):
        log = pgl.get_game_log(11)
        urls = [c.args[0] for c in self.get_json.call_args_list]
        self.assertTrue(any(u.endswith("/game-log/20262027/2") for u in urls))
        self.assertFalse(any(u.endswith("/game-log/now") for u in urls))
        self.assertEqual([g["gameId"] for g in log["games"]], [1, 2])
        self.assertEqual((log["season"], log["game_type"]), (20262027, 2))

    def test_get_player_by_id(self):
        self.assertEqual(pgl.get_player(11)["name"], "Tim Stützle")


class TestCareer(unittest.TestCase):
    TOTALS = [  # made-up official-style rows; the player was traded during 2025-26
        {"season": 20242025, "gameTypeId": 2, "team": "Team A", "gamesPlayed": 80, "goals": 20,
         "assists": 30, "points": 50},
        {"season": 20252026, "gameTypeId": 2, "team": "Team A", "gamesPlayed": 40, "goals": 10,
         "assists": 10, "points": 20},
        {"season": 20252026, "gameTypeId": 2, "team": "Team B", "gamesPlayed": 42, "goals": 12,
         "assists": 8, "points": 20},
        {"season": 20252026, "gameTypeId": 3, "team": "Team B", "gamesPlayed": 6, "goals": 1,
         "assists": 2, "points": 3},
    ]

    def test_traded_season_is_combined(self):
        rows = pgl.career_by_season(self.TOTALS, game_type=2)
        self.assertEqual([r["season"] for r in rows], [20242025, 20252026])
        self.assertEqual(rows[1]["gamesPlayed"], 82)
        self.assertEqual(rows[1]["points"], 40)
        self.assertEqual(rows[1]["teams"], "Team A / Team B")

    def test_playoffs_are_separate(self):
        rows = pgl.career_by_season(self.TOTALS, game_type=3)
        self.assertEqual([(r["season"], r["points"]) for r in rows], [(20252026, 3)])

    def test_goalie_save_pct_is_recalculated(self):
        rows = pgl.career_by_season([
            {"season": 1, "gameTypeId": 2, "team": "A", "shotsAgainst": 100, "goalsAgainst": 10},
            {"season": 1, "gameTypeId": 2, "team": "B", "shotsAgainst": 100, "goalsAgainst": 6}])
        self.assertAlmostEqual(rows[0]["savePct"], 184 / 200)

    def test_profile_keeps_only_nhl_rows(self):
        landing = {"firstName": {"default": "A"}, "lastName": {"default": "B"}, "position": "D",
                   "sweaterNumber": 4, "currentTeamAbbrev": "AAA", "seasonTotals": [
                       {"leagueAbbrev": "NHL", "season": 1, "gameTypeId": 2, "teamName": {"default": "Team A"}},
                       {"leagueAbbrev": "AHL", "season": 0, "gameTypeId": 2, "teamName": {"default": "Farm"}}]}
        with mock.patch.object(pgl, "get_json", return_value=landing):
            p = pgl.get_profile(5)
        self.assertEqual((p["name"], p["number"]), ("A B", 4))
        self.assertEqual([t["team"] for t in p["totals"]], ["Team A"])


class TestOutput(unittest.TestCase):
    def _report(self, player, games):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pgl.print_report(player, {"season": 20262027, "game_type": 2, "games": games}, last=5)
        return out.getvalue()

    def test_skater_report(self):
        text = self._report({"id": 11, "name": "Tim Stützle", "position": "C"},
                            sorted(SKATER_GAMES, key=lambda g: g["gameDate"]))
        self.assertIn("GP 2  G 2  A 2  P 4", text)
        self.assertIn("Shooting 25.0%", text)
        self.assertLess(text.index("2026-10-12"), text.index("2026-10-10"))  # newest first

    def test_goalie_report(self):
        text = self._report({"id": 12, "name": "Sam Smith", "position": "G"}, GOALIE_GAMES)
        self.assertIn("Record 1-0-1", text)
        self.assertIn("Save % 0.933", text)

    def test_no_games(self):
        self.assertIn("No games played", self._report({"id": 1, "name": "X", "position": "C"}, []))

    def test_csv_has_one_row_per_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "log.csv")
            with contextlib.redirect_stderr(io.StringIO()):
                pgl.save_csv({"id": 11, "name": "Tim Stützle"},
                             {"season": 20262027, "game_type": 2, "games": SKATER_GAMES}, path)
            with open(path, encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["player"], "Tim Stützle")
        self.assertIn("goals", rows[0])
        self.assertNotIn("commonName", rows[0])  # nested fields are left out


if __name__ == "__main__":
    unittest.main()
