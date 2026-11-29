"""Helpers shared by several pages."""

import pandas as pd
import streamlit as st

from dashboard import theme
from dashboard.data import FEATURE_INFO, FEATURES, HIGHER_IS_BETTER, TARGET_LABEL, season_label

ALL_STATS = list(TARGET_LABEL) + FEATURES  # zone time first, then the model's team stats


def stat_label(col):
    """Display name for a model stat or zone-time column."""
    return FEATURE_INFO[col][0] if col in FEATURE_INFO else TARGET_LABEL[col]


def stat_scale(col):
    """Multiplier to show a column in display units (0-1 shares become percentages)."""
    return 100 if col in FEATURE_INFO and FEATURE_INFO[col][1] == "share" else 1


def is_pct(col):
    return col in TARGET_LABEL or stat_scale(col) == 100


def fmt_stat(col, value):
    """'59.1%' for percentages and zone time, '32.2' for per-game / per-60 counts."""
    if pd.isna(value):
        return "-"
    v = value * stat_scale(col)
    return f"{v:.1f}%" if is_pct(col) else f"{v:.1f}"


def stat_source(col):
    return "NHL EDGE" if col in TARGET_LABEL else "NHL stats"


def stat_colorscale(col):
    """Green = good for the team. Neutral stats (e.g. zone starts) use a single-hue scale."""
    good_high = HIGHER_IS_BETTER.get(col)
    return {True: "RdYlGn", False: "RdYlGn_r"}.get(good_high, "Blues")


def add_league_band(fig, x, mean, low, high):
    """League range (lowest to highest team) as a shaded band, plus the league average line."""
    fig.add_scatter(x=x, y=low, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=x, y=high, mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(144,164,174,0.15)", name="League range", hoverinfo="skip")
    fig.add_scatter(x=x, y=mean, mode="lines", name="League average",
                    line=dict(color=theme.MUTED, dash="dot", width=2),
                    hovertemplate="League avg %{y:.1f}<extra></extra>")


def short_name(name):
    """'Toronto Maple Leafs' -> 'Maple Leafs', 'Carolina Hurricanes' -> 'Hurricanes'."""
    two_word = ("Maple Leafs", "Golden Knights", "Blue Jackets", "Red Wings")
    for t in two_word:
        if name.endswith(t):
            return t
    return name.split()[-1]


def season_options(d, include_current=True):
    seasons = sorted(d["history"]["season"].unique(), reverse=True)
    if not include_current:
        seasons = [s for s in seasons if s != d["current"]]
    return [int(s) for s in seasons]


def fmt_season(d):
    return lambda s: season_label(s, d["current"])


def season_rows(d, season):
    h = d["history"]
    return h[h["season"] == season].copy()


def add_ranks(df):
    df["oz_rank"] = df["oz_pct"].rank(ascending=False, method="min").astype(int)
    df["dz_rank"] = df["dz_pct"].rank(ascending=True, method="min").astype(int)
    return df


def gp_note(d, df):
    if df["is_current"].any() and df["gp"].notna().any():
        gp = pd.to_numeric(df["gp"], errors="coerce").dropna()
        games = (f"{int(gp.min())} games played" if gp.min() == gp.max()
                 else f"teams have played {int(gp.min())}-{int(gp.max())} games")
        return f"Season in progress: {games}. Early-season numbers move a lot."
    return None


def limitations(d):
    st.divider()
    with st.expander("Data sources and limitations"):
        st.markdown(f"""
- **Sources.** Zone time: NHL EDGE puck tracking (`api-web.nhle.com`). Team stats used by the
  model: NHL stats API (`api.nhle.com`). These are public but undocumented endpoints and may change.
- **Coverage.** EDGE zone time exists from **2021-22** on. That gives {d['history']['season'].nunique() - 1}
  completed seasons ({len(d['history']) - (d['history']['is_current']).sum()} team-seasons) for training.
- **Current season is partial.** Numbers are season-to-date and are less stable early on.
- **Neutral zone %** is calculated as 100 - OZ% - DZ% (matches EDGE, which sums to 100%).
- **Situation splits** (even strength, power play, penalty kill) are downloaded on demand; history
  for completed seasons is only stored for all situations.
- **Franchise changes.** Arizona Coyotes data ends in 2023-24. Utah Hockey Club (2024-25) and
  Utah Mammoth (2025-26 on) have different NHL team ids; the dashboard shows them as one team, but
  the model treats them separately, so its 2025-26 backtest "prior" for Utah used the league average.
- **Model, not fact.** Expected values, forecasts and errors are model output. The forecast is
  backtested by rebuilding past seasons as of the same calendar date (not the same number of games),
  does not use actual zone time to date, and its 80% range is ±1.28 × backtest RMSE. The Prediction
  Lab shows how often past results landed inside it; that check uses the same past seasons that set
  the range's width, so treat it as a sanity check rather than an independent test.
- **Correlation is not causation.** Coefficients describe association within this data. Several
  predictors overlap (e.g. shot share and shots against), which makes individual coefficients unstable.
""")
