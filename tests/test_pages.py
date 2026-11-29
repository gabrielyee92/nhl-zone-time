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

from streamlit.testing.v1 import AppTest

import nhl_zone_model as zm
import nhl_zone_time as zt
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
    def test_app_shell_uses_new_name_and_four_sections(self):
        at = self._run(AppTest.from_file(APP, default_timeout=TIMEOUT))
        self.assertEqual(at.title[0].value, "League Overview")
        self.assertIn("Hockey Analytics Hub", at.sidebar.markdown[0].value)

    # ---- each section
    def test_overview(self):
        at = self.page("overview")
        at.sidebar.radio(key="ov_sit").set_value("pp")  # live splits unavailable -> fallback
        self._run(at)
        self.assertTrue(any("could not be downloaded" in w.value for w in at.warning))

    def test_team_explorer(self):
        at = self.page("team_explorer")
        at.sidebar.selectbox(key="te_team").set_value("Utah Mammoth")
        self._run(at)
        self.assertIn("Utah Mammoth", at.subheader[0].value)

    def test_historical_trends(self):
        at = self.page("trends")
        at.sidebar.radio(key="ht_metric").set_value("dz_pct")
        self._run(at)

    def test_prediction_lab(self):
        at = self.page("prediction_lab")
        self.assertEqual(at.title[0].value, "Prediction Lab")
        self.assertEqual([t.label for t in at.tabs],
                         ["Predictions", "Season forecast", "Accuracy", "How the model thinks"])
        at.sidebar.radio(key="pl_t").set_value("dz_pct")
        self._run(at)


if __name__ == "__main__":
    unittest.main()
