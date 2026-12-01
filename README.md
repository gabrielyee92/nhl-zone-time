# Yee Hockey Data

Part of Yee Hockey, by [Yee Studios](https://yee-platform.vercel.app/products/hockey).
Independent project; not affiliated with or endorsed by the NHL or its teams.

A web-based NHL team analytics platform. It shows where the puck spends the game for every team
(offensive, neutral and defensive zone time from NHL EDGE puck tracking) alongside team stats,
what a ridge regression model expects zone time to be, and where each team is forecast to finish.
Built with Streamlit, Plotly and Pandas.

## Sections

| Section | What it shows |
|---|---|
| **Overview** | League-wide rankings and comparisons for a chosen season and game situation. |
| **Team Explorer** | One team, in tabs. **Team stats:** Corsi % (5-on-5), offensive-zone start % (5-on-5), faceoffs (overall and by zone), shots for/against, power play and penalty kill with league ranks, plus league scatter charts. **Zone time:** model view and situation splits. **Season history:** any stat over time vs the league average and range. **Compare:** z-scores against other teams. |
| **Player Explorer** | Pick a team, then a player (skater or goalie). **Season:** totals, rates and game-by-game charts with a rolling average. **Game log:** every game, downloadable. **Career:** official NHL season-by-season totals. All NHL data or simple calculations from it; there is no player model. |
| **Historical Trends** | Pick any stat (zone time or team stats): league trend, team × season heatmap, team lines over time, season-to-season change with biggest movers, and unusual seasons. |
| **Prediction Lab** | Model predictions vs actual with a plain-English explanation for any team, end-of-season forecast with its 80% range and how often past results landed inside it, accuracy by past season, how the model thinks (coefficients and correlations), and a glossary. |

## Project layout

| File | What it does |
|---|---|
| `nhl_zone_time.py` | Downloads current zone time for all teams (all / even strength / power play / penalty kill). CLI + CSV. |
| `nhl_zone_model.py` | Builds the training data (2021-22 onward), fits the ridge model, validates it, predicts the current season and forecasts end-of-season values. `fit_all()` returns everything as data; `main()` prints it. |
| `nhl_zone_live.py` | Re-runs everything when EDGE updates (watch mode or `--once` for Task Scheduler). |
| `nhl_zone_excel.py` | Builds the Excel workbook with charts. |
| `player_game_logs.py` | Finds a player (name, accents optional, or `--id`) and prints their game-by-game stats for a season with a summary; `--csv` saves every game. Skaters and goalies. Also powers the app's Player Explorer section. Example: `python player_game_logs.py mcdavid --last 20`. |
| `zone_model_cache.json` | Downloaded data for completed seasons. **Commit this**: the dashboard reads it so it doesn't re-download history. |
| `streamlit_app.py` | App entry point: name, sidebar navigation, data status. |
| `dashboard/data.py` | The only bridge between the app and the model/APIs. All caching lives here. |
| `dashboard/theme.py` | Dark theme, Plotly template, ACTUAL / MODEL / DERIVED labels. |
| `dashboard/explain.py` | Turns model numbers into plain-English sentences and holds the glossary (tested on its own). |
| `dashboard/views/*.py` | One file per section: `overview`, `team_explorer`, `player_explorer`, `trends`, `prediction_lab` (+ shared helpers in `common`). |
| `tests/` | Automated checks: `test_model.py` (model math, dates, cache, team lookup) and `test_pages.py` (every section renders). Run offline. |

## Run the tests

```bash
python -m unittest discover tests
```

All tests run offline in about 15-30 seconds. Run them before every commit.

## Run the app locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

It opens at http://localhost:8501. The first load fetches the current season (about 30-60 s);
after that it is cached for 6 hours. Use **Refresh data now** in the sidebar to force an update.

While the app is running it may not notice code changes (the project lives in a OneDrive folder).
After editing a `.py` file, stop the app (Ctrl+C) and run `streamlit run streamlit_app.py` again.

## Deploy to Streamlit Community Cloud

1. Put this folder in a GitHub repository (include `zone_model_cache.json`; `.gitignore` already
   excludes local CSV/Excel outputs).
2. At https://share.streamlit.io choose **Create app → Deploy a public app from GitHub**, pick the
   repo and branch, and set **Main file path** to `streamlit_app.py`.
3. Under **Advanced settings**, choose Python **3.12** (or the newest version offered).
4. Deploy. Streamlit installs `requirements.txt` automatically.

To keep the hosted history current, re-run `python nhl_zone_model.py` locally after each season
(or whenever you like) and commit the updated `zone_model_cache.json`. The current season is always
downloaded live by the app.

## How the data flows

```
NHL EDGE (zone time) + NHL stats API (team stats)
        │
nhl_zone_model.build_dataset()  ← completed seasons from zone_model_cache.json, current season live
        │
nhl_zone_model.fit_all()        ← ridge model, leave-one-season-out validation, forecast
        │
dashboard/data.load()           ← converts to DataFrames, cached 6 h (st.cache_data)
        │
dashboard/views/*               ← charts and tables only; no model logic
```

API calls per cold start: about 40 with the cache file present (current season + "stats to date"
for past seasons), about 200 without it. Team situation splits are downloaded only when a page asks
for them, and completed seasons are cached permanently.

## Reading the dashboard

- **ACTUAL** = NHL data as published. **MODEL** = model output (expected, forecast, errors).
  **DERIVED** = calculated from NHL data (averages, ranks, z-scores, correlations).
- Model values use orange, dashed lines and open/diamond markers; actual values use solid colors.
- 1 percentage point of zone time ≈ 36 seconds per 60 minutes.

## Limitations

- EDGE zone time starts in 2021-22, so the model trains on ~160 team-seasons.
- The current season is partial; early numbers are noisy.
- EDGE and the NHL stats API are public but undocumented; they may change or rate-limit cloud servers.
  If the current season can't be downloaded, the dashboard shows completed seasons only and says so.
- Neutral zone % = 100 − OZ% − DZ%.
- Arizona Coyotes data ends in 2023-24. Utah Hockey Club (2024-25) and Utah Mammoth (2025-26 on)
  have different NHL team ids; the dashboard links them as one team, the model does not.
- The forecast is backtested by calendar date and does not use actual zone time to date. Its 80%
  range is ±1.28 × backtest RMSE; past results landed inside it about 77% (OZ) and 82% (DZ) of the
  time as of November 2026 (the app shows the current figure), measured on the same seasons that set its width (a sanity check, not an independent test).
- Coefficients show association, not causation; several predictors are strongly correlated.
- The NHL's Corsi field (`satPct`) is not all-situations (checked against one game's shot attempts),
  and the NHL lists it with its 5-on-5 stats, so it is labelled 5-on-5. Faceoff-by-zone shares are
  all situations, calculated from NHL faceoff counts.
