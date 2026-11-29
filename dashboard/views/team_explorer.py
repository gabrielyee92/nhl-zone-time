"""
Team Explorer: one team in depth, in four tabs.

    Team stats     - Corsi, zone starts, faceoffs, shots, power play, penalty kill (with ranks)
    Zone time      - model view and zone time by game situation
    Season history - any stat across seasons, zone time vs the model
    Compare        - side-by-side z-scores with other teams

Season stats come from the same NHL data the model uses (dashboard/data.load); the extra
power play / penalty kill counts and faceoffs by zone are downloaded per season on demand.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import theme
from dashboard.data import (FEATURE_INFO, FEATURES, HIGHER_IS_BETTER, SITUATIONS, season_label,
                            team_details, team_extras)
from dashboard.views.common import (add_ranks, fmt_season, fmt_stat, gp_note, limitations,
                                    season_options, season_rows, short_name, stat_label, stat_scale)


def render(d):
    st.title("Team Explorer")
    theme.legend_note()
    h, cur = d["history"], d["current"]

    latest_season = int(h["season"].max())
    latest = season_rows(d, latest_season).sort_values("name")
    name = st.sidebar.selectbox("Team", latest["name"].tolist(), key="te_team")
    team_row = latest[latest["name"] == name].iloc[0]
    team_id, franchise = int(team_row["team_id"]), int(team_row["franchise_id"])

    ranked = add_ranks(season_rows(d, latest_season))
    row = ranked[ranked["team_id"] == team_id].iloc[0]
    n = len(ranked)
    st.subheader(f"{name} - {season_label(latest_season, cur)}")
    note = gp_note(d, ranked[ranked["team_id"] == team_id])
    if note:
        st.info(note)

    theme.section("Zone time this season", "actual", "NHL EDGE, all situations. Ranks are out of "
                  f"{n} teams (derived).")
    c = st.columns(4)
    c[0].metric("Offensive zone %", f"{row['oz_pct']:.1f}%", f"rank {row['oz_rank']} of {n}",
                delta_color="off")
    c[1].metric("Neutral zone %", f"{row['nz_pct']:.1f}%")
    c[2].metric("Defensive zone %", f"{row['dz_pct']:.1f}%", f"rank {row['dz_rank']} of {n}",
                delta_color="off", help="Rank 1 = least time in own end")
    gp = row.get("gp")
    c[3].metric("Games played", "-" if pd.isna(gp) else int(gp))

    tabs = st.tabs(["Team stats", "Zone time", "Season history", "Compare"])
    with tabs[0]:
        _team_stats(d, franchise)
    with tabs[1]:
        _zone_time(d, name, team_id, latest_season)
    with tabs[2]:
        _history(d, franchise, team_id)
    with tabs[3]:
        _compare(d, name)
    limitations(d)


# --------------------------------------------------------------------------- team stats

def _rank(sdf, col, team_id):
    """League rank for one stat, respecting which direction is good (1 = best, or most if neutral)."""
    ascending = HIGHER_IS_BETTER.get(col) is False
    r = sdf[col].rank(ascending=ascending, method="min")
    return int(r[sdf["team_id"] == team_id].iloc[0])


def _card(box, sdf, me, col, label=None):
    n = len(sdf)
    rank = _rank(sdf, col, int(me["team_id"]))
    most = " (most)" if HIGHER_IS_BETTER.get(col) is None else ""
    box.metric(label or stat_label(col), fmt_stat(col, me[col]), f"rank {rank} of {n}{most}",
               delta_color="off",
               help=f"League average {fmt_stat(col, sdf[col].mean())}. {FEATURE_INFO[col][2]}")


def _team_stats(d, franchise):
    h, cur = d["history"], d["current"]
    seasons = sorted(h.loc[h["franchise_id"] == franchise, "season"].unique(), reverse=True)
    season = st.selectbox("Season", [int(s) for s in seasons], format_func=fmt_season(d),
                          key=f"te_stats_season_{franchise}")
    sdf = season_rows(d, season).copy()
    sdf["shot_diff_pg"] = sdf["shots_for_pg"] - sdf["shots_against_pg"]
    me = sdf[sdf["franchise_id"] == franchise].iloc[0]
    team_id = int(me["team_id"])
    extras = team_extras(season, cur)
    ex = extras[extras["team_id"] == team_id] if extras is not None else None
    ex = ex.iloc[0] if ex is not None and not ex.empty else None

    theme.section("Possession and faceoffs", "actual",
                  "NHL stats. Ranks are among all teams this season (derived). Hover a card for the "
                  "league average and definition.")
    c = st.columns(3)
    _card(c[0], sdf, me, "corsi_pct")
    _card(c[1], sdf, me, "zone_start_pct")
    _card(c[2], sdf, me, "faceoff_pct")

    theme.section("Shots", "actual", "Shots on goal per game. Differential = for minus against (derived).")
    c = st.columns(3)
    _card(c[0], sdf, me, "shots_for_pg")
    _card(c[1], sdf, me, "shots_against_pg")
    diff_rank = int(sdf["shot_diff_pg"].rank(ascending=False, method="min")[sdf["team_id"] == team_id].iloc[0])
    c[2].metric("Shot differential per game", f"{me['shot_diff_pg']:+.1f}",
                f"rank {diff_rank} of {len(sdf)}", delta_color="off",
                help=f"Shots for minus shots against per game (derived). League average "
                     f"{sdf['shot_diff_pg'].mean():+.1f}.")

    theme.section("Special teams", "actual")
    c = st.columns(2)
    _card(c[0], sdf, me, "pp_pct")
    _card(c[1], sdf, me, "pk_pct")
    if ex is not None:
        st.caption(f"Power play: {int(ex['pp_goals'])} goals on {int(ex['pp_opps'])} opportunities, "
                   f"{int(ex['sh_goals_against'])} short-handed goals allowed. Penalty kill: "
                   f"{int(ex['ppga'])} goals allowed on {int(ex['times_sh'])} times short-handed, "
                   f"{int(ex['sh_goals_for'])} short-handed goals scored.")
    else:
        st.caption("Goal and opportunity counts could not be downloaded right now.")

    theme.section("Where the team sits in the league", "actual",
                  "Every dot is a team this season; the larger blue dot is this team. Dotted lines = "
                  "league averages (derived). Hover for names.")
    left, right = st.columns(2)
    with left:
        _league_scatter(sdf, team_id, "shots_for_pg", "shots_against_pg",
                        "Shots: for vs against", reverse_y=True,
                        note="Top-right = more shots for and fewer against.")
    with right:
        _league_scatter(sdf, team_id, "pp_pct", "pk_pct", "Special teams: power play vs penalty kill",
                        note="Top-right = strong on both.")
    left, right = st.columns(2)
    with left:
        _league_scatter(sdf, team_id, "zone_start_pct", "corsi_pct",
                        "Possession: zone starts vs Corsi (5-on-5)",
                        note="More offensive-zone starts usually make Corsi easier; teams above the "
                             "trend out-possess their deployment.")
    with right:
        _faceoffs_by_zone(ex, extras)

    _profile(sdf, team_id, season, cur)


def _league_scatter(sdf, team_id, x, y, title, reverse_y=False, note=None):
    xs, ys = sdf[x] * stat_scale(x), sdf[y] * stat_scale(y)
    mine = sdf["team_id"] == team_id
    fig = go.Figure()
    fig.add_scatter(x=xs[~mine], y=ys[~mine], mode="markers", name="Other teams",
                    marker=dict(size=9, color=theme.NEUTRAL, opacity=0.6),
                    customdata=sdf.loc[~mine, ["name"]],
                    hovertemplate="%{customdata[0]}<br>%{x:.1f}, %{y:.1f}<extra></extra>")
    fig.add_scatter(x=xs[mine], y=ys[mine], mode="markers+text", name=short_name(sdf.loc[mine, "name"].iloc[0]),
                    text=[short_name(sdf.loc[mine, "name"].iloc[0])], textposition="top center",
                    marker=dict(size=16, color=theme.ACTUAL, line=dict(width=2, color=theme.TEXT)),
                    hovertemplate="%{text}<br>%{x:.1f}, %{y:.1f}<extra></extra>")
    fig.add_hline(y=ys.mean(), line_dash="dot", line_color=theme.MUTED)
    fig.add_vline(x=xs.mean(), line_dash="dot", line_color=theme.MUTED)
    unit = lambda c: " (%)" if stat_scale(c) == 100 else ""
    fig.update_xaxes(title=stat_label(x) + unit(x))
    fig.update_yaxes(title=stat_label(y) + unit(y), autorange="reversed" if reverse_y else True)
    fig.update_layout(title=dict(text=title, font=dict(size=14)), showlegend=False)
    theme.chart(fig, 380)
    if note:
        st.caption(note)


def _faceoffs_by_zone(ex, extras):
    if ex is None:
        st.info("Faceoffs by zone could not be downloaded right now.")
        return
    zones = ["Offensive zone", "Neutral zone", "Defensive zone"]
    keys = ["oz", "nz", "dz"]
    fig = go.Figure()
    fig.add_bar(x=zones, y=[ex[f"{k}_fo_share"] for k in keys], name="Share of team's faceoffs",
                marker_color=[theme.ZONE[z] for z in zones],
                text=[f"{ex[f'{k}_fo_share']:.1f}%" for k in keys], textposition="outside",
                customdata=[[int(ex[f"{k}_fo"]), ex[f"{k}_fo_win"]] for k in keys],
                hovertemplate="%{x}: %{y:.1f}% of faceoffs (%{customdata[0]})<br>"
                              "Won %{customdata[1]:.1f}%<extra></extra>")
    fig.add_scatter(x=zones, y=[extras[f"{k}_fo_share"].mean() for k in keys], mode="markers",
                    name="League average", marker=dict(symbol="circle-open", size=14, color=theme.TEXT,
                                                       line=dict(width=2)),
                    hovertemplate="League average %{y:.1f}%<extra></extra>")
    fig.update_yaxes(title="Share of faceoffs (%)", range=[0, 50])
    fig.update_layout(title=dict(text="Faceoffs by zone (all situations)", font=dict(size=14)),
                      showlegend=False)
    theme.chart(fig, 380)
    st.caption("Bars = this team, circles = league average. Shares calculated from NHL faceoff "
               "counts (derived). Win % by zone: "
               + ", ".join(f"{z.split()[0].lower()} {ex[f'{k}_fo_win']:.1f}%" for z, k in zip(zones, keys))
               + ".")


def _profile(sdf, team_id, season, cur):
    theme.section(f"Stat profile vs league, {season_label(season, cur)}", "derived",
                  "Percentile among all teams (100 = highest value). Higher is not always better, "
                  "e.g. shots against or giveaways.")
    pct = {stat_label(f): sdf[f].rank(pct=True)[sdf["team_id"] == team_id].iloc[0] * 100 for f in FEATURES}
    pct = pd.Series(pct).sort_values()
    fig = go.Figure(go.Bar(x=pct.values, y=pct.index, orientation="h", marker_color=theme.ACTUAL,
                           text=[f"{v:.0f}" for v in pct.values], textposition="outside",
                           hovertemplate="%{y}: %{x:.0f}th percentile<extra></extra>"))
    fig.add_vline(x=50, line_dash="dot", line_color=theme.MUTED)
    fig.update_xaxes(range=[0, 110], title="Percentile")
    theme.chart(fig, 420)


# --------------------------------------------------------------------------- zone time

def _zone_time(d, name, team_id, latest_season):
    cur = d["current"]
    preds = d["preds"]
    p = preds[preds["team"] == name]
    fc = d["forecast"]["table"] if d["forecast"] else None
    f = fc[fc["team"] == name] if fc is not None else None
    if not p.empty:
        theme.section("Model view", "model",
                      "Expected = what the team's other stats predict. Forecast = predicted final "
                      "regular-season value.")
        p = p.iloc[0]
        c = st.columns(4)
        c[0].metric("Expected OZ %", f"{p['expected_oz']:.1f}%",
                    f"{p['oz_diff']:+.1f} pts actual vs expected", delta_color="normal")
        c[1].metric("Expected DZ %", f"{p['expected_dz']:.1f}%",
                    f"{p['dz_diff']:+.1f} pts actual vs expected", delta_color="inverse")
        if f is not None and not f.empty:
            f = f.iloc[0]
            c[2].metric("Forecast final OZ %", f"{f['forecast_oz']:.1f}%",
                        f"80% range {f['oz_low']:.1f}-{f['oz_high']:.1f}", delta_color="off")
            c[3].metric("Forecast final DZ %", f"{f['forecast_dz']:.1f}%")
        else:
            c[2].caption(d.get("forecast_note") or "Forecast not available.")

    theme.section("By game situation", "actual",
                  "NHL EDGE for this team and season. Dots = league average.")
    det = team_details(team_id, latest_season, cur)
    if det is None:
        st.warning("Situation data could not be downloaded for this team.")
        return
    det = det.set_index("situation").reindex(list(SITUATIONS)).dropna(how="all").reset_index()
    labels = [SITUATIONS[s] for s in det["situation"]]
    fig = go.Figure()
    for col, lg, label in (("oz_pct", "oz_league", "Offensive zone"),
                           ("nz_pct", "nz_league", "Neutral zone"),
                           ("dz_pct", "dz_league", "Defensive zone")):
        rank = col.replace("pct", "rank")
        fig.add_bar(x=labels, y=det[col], name=label, marker_color=theme.ZONE[label],
                    text=det[col].map("{:.1f}%".format), textposition="outside",
                    customdata=det[[rank, lg]],
                    hovertemplate=label + " %{y:.1f}%<br>Rank %{customdata[0]}"
                                          "<br>League avg %{customdata[1]:.1f}%<extra></extra>")
        fig.add_scatter(x=labels, y=det[lg], mode="markers", showlegend=False,
                        marker=dict(symbol="circle-open", size=12, color=theme.TEXT,
                                    line=dict(width=2)),
                        hovertemplate="League avg %{y:.1f}%<extra></extra>")
    fig.update_layout(barmode="group", scattermode="group")
    fig.update_yaxes(title="Share of time (%)", range=[0, max(70, det[["oz_pct", "dz_pct"]].max().max() + 8)])
    theme.chart(fig, 420)


# --------------------------------------------------------------------------- history

def _history(d, franchise, team_id):
    h, cur = d["history"], d["current"]
    hist = h[h["franchise_id"] == franchise].sort_values("season")
    xs = [season_label(s, cur) for s in hist["season"]]
    if len(hist) < 2:
        st.caption("Only one season of data for this team.")
    if hist["name"].nunique() > 1:
        st.caption("Team name changed over these seasons: " + ", ".join(hist["name"].unique()))

    # ---- any stat over time
    theme.section("Any stat over time", "actual",
                  "Solid = this team (NHL data). Dotted = league team average; shaded = league range "
                  "from lowest to highest team (derived).")
    options = ["oz_pct", "dz_pct", "nz_pct"] + FEATURES
    stat = st.selectbox("Stat", options, format_func=stat_label, key="te_hist_stat")
    scale = stat_scale(stat)
    league = h.groupby("season")[stat].agg(["mean", "min", "max"]).loc[hist["season"]] * scale
    fig = go.Figure()
    fig.add_scatter(x=xs, y=league["min"], mode="lines", line=dict(width=0), showlegend=False,
                    hoverinfo="skip")
    fig.add_scatter(x=xs, y=league["max"], mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(144,164,174,0.15)", name="League range", hoverinfo="skip")
    fig.add_scatter(x=xs, y=league["mean"], mode="lines", name="League average",
                    line=dict(color=theme.MUTED, dash="dot", width=2),
                    hovertemplate="League avg %{y:.1f}<extra></extra>")
    fig.add_scatter(x=xs, y=hist[stat] * scale, mode="lines+markers", name=hist["name"].iloc[-1],
                    line=dict(color=theme.ACTUAL, width=3), marker=dict(size=9),
                    hovertemplate="%{x}: %{y:.1f}<extra></extra>")
    fig.update_yaxes(title=stat_label(stat) + (" (%)" if scale == 100 or stat in ("oz_pct", "dz_pct", "nz_pct") else ""))
    theme.chart(fig, 400)
    if stat in FEATURE_INFO:
        st.caption(FEATURE_INFO[stat][2])

    # ---- zone time vs the model
    league_z = h.groupby("season")[["oz_pct", "dz_pct"]].mean()
    cv = d["cv"]
    cv_oz = cv[cv["team_id"].isin(hist["team_id"]) & (cv["target"] == "oz_pct")].set_index("season")["predicted"]
    theme.section("Zone time vs the model", "actual",
                  "Solid = NHL EDGE actual. Dotted grey = league team average (derived). "
                  "Dashed orange = model's cross-validated expected OZ% (MODEL: trained without that season).")
    fig = go.Figure()
    fig.add_scatter(x=xs, y=hist["oz_pct"], name="Offensive zone % (actual)", mode="lines+markers",
                    line=dict(color=theme.GOOD, width=3))
    fig.add_scatter(x=xs, y=hist["dz_pct"], name="Defensive zone % (actual)", mode="lines+markers",
                    line=dict(color=theme.BAD, width=3))
    fig.add_scatter(x=xs, y=league_z.loc[hist["season"], "oz_pct"].values, name="League avg OZ/DZ",
                    mode="lines", line=dict(color=theme.MUTED, dash="dot"))
    fig.add_scatter(x=xs, y=[cv_oz.get(s) for s in hist["season"]], name="Expected OZ % (model)",
                    mode="lines+markers", line=dict(color=theme.MODEL, dash="dash"),
                    marker=dict(symbol="diamond-open", size=10), connectgaps=False)
    fig.update_yaxes(title="Share of time (%)")
    theme.chart(fig, 400)

    show = hist.assign(Season=xs)[["Season", "oz_pct", "nz_pct", "dz_pct"] + FEATURES].copy()
    for f in FEATURES:
        show[f] = show[f] * stat_scale(f)
    show = show.rename(columns={c: stat_label(c) for c in ["oz_pct", "nz_pct", "dz_pct"] + FEATURES})
    st.dataframe(show.round(1), hide_index=True, width="stretch")

    with st.expander("Load situation splits for every season (one download per season)"):
        if st.button("Load", key=f"te_hist_{team_id}"):
            frames = []
            for s, tid in zip(hist["season"], hist["team_id"]):
                det_s = team_details(int(tid), int(s), cur)
                if det_s is not None:
                    frames.append(det_s.assign(season=season_label(s, cur)))
            if not frames:
                st.warning("No situation data could be downloaded.")
            else:
                allx = pd.concat(frames)
                fig = go.Figure()
                for sit in ("es", "pp", "pk"):
                    sub = allx[allx["situation"] == sit]
                    fig.add_scatter(x=sub["season"], y=sub["oz_pct"], name=f"{SITUATIONS[sit]} OZ %",
                                    mode="lines+markers")
                fig.update_yaxes(title="Offensive zone % (actual)")
                theme.chart(fig, 380)


# --------------------------------------------------------------------------- compare

def _compare(d, name):
    """Side-by-side z-scores for the selected team and up to 3 others."""
    h = d["history"]
    theme.section("Compare with other teams", "derived",
                  "z-score = how many standard deviations a team is from that season's league average "
                  "(0 = average). Computed within the chosen season.")
    opts = season_options(d)
    s1, s2 = st.columns([1, 3])
    season = s1.selectbox("Season", opts, format_func=fmt_season(d), key="te_cmp_season")
    sdf = h[h["season"] == season]
    names = sorted(sdf["name"])
    default = [name] if name in names else names[:1]
    picks = s2.multiselect("Teams (up to 4)", names, default=default, max_selections=4,
                           key=f"te_cmp_{name}_{season}")
    if not picks:
        return
    cols = ["oz_pct", "dz_pct"] + FEATURES
    z = (sdf[cols] - sdf[cols].mean()) / sdf[cols].std(ddof=0)
    z["name"] = sdf["name"]
    fig = go.Figure()
    for n in picks:
        zr = z[z["name"] == n].iloc[0]
        fig.add_bar(x=[stat_label(c) for c in cols], y=[zr[c] for c in cols], name=n)
    fig.add_hline(y=0, line_color=theme.MUTED)
    fig.update_layout(barmode="group")
    fig.update_xaxes(tickangle=-35)
    fig.update_yaxes(title="z-score")
    theme.chart(fig, 460)
    raw = sdf[sdf["name"].isin(picks)].set_index("name")[cols].T
    raw.index = [stat_label(c) for c in raw.index]
    st.dataframe(raw.round(3), width="stretch")
