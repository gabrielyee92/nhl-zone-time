"""
Historical Trends: any stat (zone time or team stats) across every season with EDGE data.

    League trend          - is the whole league changing?
    By team and season    - heatmap of every team, every season
    Compare teams         - chosen teams' lines vs the league average
    Change between seasons- who moved most, with biggest-mover cards
    Unusual performances  - seasons far from the league (and big model misses for zone time)
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import theme
from dashboard.data import HIGHER_IS_BETTER, season_label
from dashboard.views.common import (ALL_STATS, add_league_band, fmt_season, is_pct, limitations,
                                    season_options, short_name, stat_colorscale, stat_label,
                                    stat_scale, stat_source)


def render(d):
    st.title("Historical Trends")
    theme.legend_note()
    h, cur = d["history"].copy(), d["current"]
    stat = st.sidebar.selectbox("Stat", ALL_STATS, format_func=stat_label, key="ht_stat")
    label, pct, source = stat_label(stat), is_pct(stat), stat_source(stat)
    unit = "%" if pct else ""
    diff_unit = " pts" if pct else ""
    h["v"] = h[stat] * stat_scale(stat)  # display units (e.g. 0.591 -> 59.1)
    h["Season"] = h["season"].map(lambda s: season_label(s, cur))
    order = [season_label(s, cur) for s in sorted(h["season"].unique())]
    good_high = HIGHER_IS_BETTER.get(stat)
    direction = {True: "Higher is better.", False: "Lower is better."}.get(
        good_high, "Neither higher nor lower is better in itself.")
    st.caption(f"{label}: {source}, all teams. {direction}"
               + (f" {season_label(cur, cur)} is partial (season to date)." if h["is_current"].any() else ""))

    _league_trend(h, order, label, unit, cur)
    pivot = _heatmap(h, stat, order, label, unit, source, good_high)
    _team_lines(h, order, label, unit, source, pivot.index.tolist())
    _changes(d, h, label, unit, diff_unit, good_high)
    _unusual(d, h, stat, order, label, unit, cur)
    limitations(d)


def _league_trend(h, order, label, unit, cur):
    theme.section(f"League trend: {label}", "derived",
                  "Average of all teams each season, with the range from the lowest to the highest team.")
    by = h.groupby("Season")["v"].agg(["mean", "min", "max"]).reindex(order)
    fig = go.Figure()
    add_league_band(fig, order, by["mean"], by["min"], by["max"])
    fig.update_yaxes(title=label + (f" ({unit})" if unit else ""))
    theme.chart(fig, 320)
    if label.startswith(("Corsi", "Faceoff win")):
        st.caption("This is a head-to-head share (every attempt or faceoff won by one team is lost by "
                   "another), so the league average is always about 50%. The spread between teams is "
                   "the part that changes.")
        return
    done = h[~h["is_current"]].groupby("season")["v"].mean().sort_index()
    if len(done) >= 2:
        first, last = done.index[0], done.index[-1]
        st.caption(f"League average went from {done.iloc[0]:.1f}{unit} in {season_label(first)} to "
                   f"{done.iloc[-1]:.1f}{unit} in {season_label(last)} "
                   f"({done.iloc[-1] - done.iloc[0]:+.1f}{' pts' if unit else ''}, completed seasons only).")


def _heatmap(h, stat, order, label, unit, source, good_high):
    theme.section(f"{label} by team and season", "actual",
                  f"{source}. Teams sorted by their latest value, best first. Green = good for the team "
                  "(single colour when neither direction is better). Blank = no data that season.")
    pivot = h.pivot_table(index="team", columns="Season", values="v")[order]
    pivot = pivot.sort_values(order[-1], ascending=(good_high is False), na_position="last")
    text = pivot.round(1).astype(object).where(pivot.notna(), "")
    fig = go.Figure(go.Heatmap(z=pivot.values, x=pivot.columns, y=pivot.index,
                               colorscale=stat_colorscale(stat), text=text.values, texttemplate="%{text}",
                               textfont=dict(size=10), hoverongaps=False,
                               hovertemplate="%{y}<br>%{x}: %{z:.1f}" + unit + "<extra></extra>"))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    theme.chart(fig, 900)
    return pivot


def _team_lines(h, order, label, unit, source, teams):
    theme.section("Compare teams over time", "actual",
                  f"{source}. Dotted = league team average; shaded = league range (derived).")
    picks = st.multiselect("Teams", teams, default=teams[:3], key="ht_teams")
    by = h.groupby("Season")["v"].agg(["mean", "min", "max"]).reindex(order)
    fig = go.Figure()
    add_league_band(fig, order, by["mean"], by["min"], by["max"])
    for t in picks:
        g = h[h["team"] == t].set_index("Season").reindex(order)
        fig.add_scatter(x=order, y=g["v"], name=t, mode="lines+markers", connectgaps=False,
                        line=dict(width=3), hovertemplate=t + "<br>%{x}: %{y:.1f}" + unit + "<extra></extra>")
    fig.update_yaxes(title=label + (f" ({unit})" if unit else ""))
    theme.chart(fig, 420)


def _changes(d, h, label, unit, diff_unit, good_high):
    cur = d["current"]
    theme.section("Change between two seasons", "derived",
                  "Teams present in both seasons. Utah Hockey Club and Utah Mammoth count as one team.")
    opts = season_options(d)
    c1, c2 = st.columns(2)
    to = c2.selectbox("To", opts, index=0, format_func=fmt_season(d), key="ht_to")
    frm = c1.selectbox("From", opts, index=min(1, len(opts) - 1), format_func=fmt_season(d), key="ht_from")
    a = h[h["season"] == frm].set_index("franchise_id")
    b = h[h["season"] == to].set_index("franchise_id")
    both = a.index.intersection(b.index)
    if frm == to or len(both) == 0:
        st.info("Pick two different seasons that share teams.")
        return
    chg = (b.loc[both, "v"] - a.loc[both, "v"]).rename("chg").to_frame()
    chg["team"] = b.loc[both, "team"]

    # Biggest movers: "improvement" only means something when one direction is better.
    sign = {True: 1, False: -1}.get(good_high, 1)
    best, worst = chg.loc[(chg["chg"] * sign).idxmax()], chg.loc[(chg["chg"] * sign).idxmin()]
    up, down = ("Biggest improvement", "Biggest decline") if good_high is not None else \
        ("Biggest increase", "Biggest decrease")
    span = f"{season_label(frm, cur)} to {season_label(to, cur)}"
    league_chg = b["v"].mean() - a["v"].mean()
    c = st.columns(3)
    c[0].metric(up, short_name(best["team"]), f"{best['chg']:+.1f}{diff_unit}", delta_color="off",
                help=best["team"])
    c[1].metric(down, short_name(worst["team"]), f"{worst['chg']:+.1f}{diff_unit}", delta_color="off",
                help=worst["team"])
    c[2].metric("League average change", f"{league_chg:+.1f}{diff_unit}", span, delta_color="off")

    chg = chg.sort_values("chg", ascending=(good_high is False))
    if good_high is None:
        colors = theme.ACTUAL
    else:
        colors = [theme.GOOD if (v >= 0) == good_high else theme.BAD for v in chg["chg"]]
    fig = go.Figure(go.Bar(y=chg["team"], x=chg["chg"], orientation="h", marker_color=colors,
                           text=chg["chg"].map("{:+.1f}".format), textposition="outside",
                           hovertemplate="%{y}: %{x:+.2f}" + diff_unit + "<extra></extra>"))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig.update_xaxes(title=f"Change in {label}{' (pts)' if unit else ''}, {span}")
    theme.chart(fig, 820)
    dropped = len(a) + len(b) - 2 * len(both)
    if dropped:
        st.caption(f"{dropped} team-season(s) left out because the team isn't in both seasons "
                   "(Arizona Coyotes, 2021-24, has no successor in the data).")


def _unusual(d, h, stat, order, label, unit, cur):
    model_note = (" or when the model's cross-validated prediction missed by 2x its typical error (MODEL)"
                  if stat in ("oz_pct", "dz_pct") else "")
    theme.section("Unusual team performances", "derived",
                  "Flagged when a team is 2+ standard deviations from that season's average"
                  f"{model_note}.")
    h["z"] = h.groupby("season")["v"].transform(lambda s: (s - s.mean()) / s.std(ddof=0))
    flags = h[h["z"].abs() >= 2][["Season", "team", "v", "z"]].copy()
    flags["Why flagged"] = flags["z"].map(lambda v: f"{abs(v):.1f} SD {'above' if v > 0 else 'below'} league")
    if model_note:
        cv = d["cv"][d["cv"]["target"] == stat].copy()
        rmse = d["metrics"][stat]["rmse"]
        miss = cv[cv["error"].abs() >= 2 * rmse].copy()
        miss["Season"] = miss["season"].map(lambda s: season_label(s, cur))
        miss = miss.merge(h[["season", "team_id", "team", "v"]], on=["season", "team_id"])
        miss["Why flagged"] = miss["error"].map(
            lambda e: f"Model missed by {abs(e):.1f} pts ({'over' if e > 0 else 'under'}-predicted)")
        flags = pd.concat([flags, miss[["Season", "team", "v", "Why flagged"]]], ignore_index=True)
    col = f"{label} (actual)"
    if flags.empty:
        st.info("No team-seasons meet the threshold for this stat.")
    else:
        flags = flags.sort_values(["Season", "team"], ascending=[False, True])
        st.dataframe(flags[["Season", "team", "v", "Why flagged"]].rename(columns={"team": "Team", "v": col}),
                     hide_index=True, width="stretch",
                     column_config={col: st.column_config.NumberColumn(format="%.1f%%" if unit else "%.1f")})

    fig = go.Figure()
    for s in order:
        g = h[h["Season"] == s]
        fig.add_scatter(x=[s] * len(g), y=g["z"], mode="markers", showlegend=False,
                        marker=dict(size=9, color=[theme.BAD if abs(v) >= 2 else theme.ACTUAL for v in g["z"]],
                                    opacity=0.85),
                        customdata=g[["team", "v"]],
                        hovertemplate="%{customdata[0]}<br>" + label + " %{customdata[1]:.1f}" + unit
                                      + "<br>z = %{y:.2f}<extra></extra>")
    for y in (-2, 2):
        fig.add_hline(y=y, line_dash="dot", line_color=theme.BAD)
    fig.update_yaxes(title="z-score within season")
    theme.chart(fig, 380)
