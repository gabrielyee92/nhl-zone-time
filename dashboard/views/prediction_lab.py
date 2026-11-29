"""
Prediction Lab: everything the model produces, in four tabs.

    Predictions          - expected vs actual zone time this season
    Season forecast      - predicted end-of-season values and how the forecast was tested
    Accuracy             - how wrong the model has been on seasons it never saw
    How the model thinks - coefficients, correlations and single-stat relationships

All numbers come from nhl_zone_model.py via dashboard/data.py; this file only draws them.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import theme
from dashboard.data import FEATURE_INFO, FEATURES, TARGET_LABEL, season_label
from dashboard.views.common import fmt_season, limitations, season_options, short_name


def _label(col):
    return FEATURE_INFO[col][0] if col in FEATURE_INFO else TARGET_LABEL[col]


def render(d):
    st.title("Prediction Lab")
    theme.legend_note()
    target = st.sidebar.radio("Zone", ["oz_pct", "dz_pct"], format_func=TARGET_LABEL.get, key="pl_t")
    m = d["metrics"][target]

    theme.section("Model accuracy at a glance (leave-one-season-out)", "model",
                  "The model is trained on all completed seasons but one, then graded on the season it "
                  "never saw, repeated for every season.")
    c = st.columns(5)
    c[0].metric("Typical error (MAE)", f"{m['mae']:.2f} pts")
    c[1].metric("RMSE", f"{m['rmse']:.2f} pts")
    c[2].metric("Out-of-sample R²", f"{m['r2']:.2f}",
                help="Share of team-to-team differences the model explains on unseen seasons.")
    c[3].metric("Baseline MAE", f"{m['baseline_mae']:.2f} pts",
                help="Error from guessing the league average for every team.")
    c[4].metric("Ridge penalty (alpha)", f"{d['alpha'][target]:g}",
                help="Chosen from 0.1-100 by the same cross-validation.")

    tabs = st.tabs(["Predictions", "Season forecast", "Accuracy", "How the model thinks"])
    with tabs[0]:
        _predictions(d, target)
    with tabs[1]:
        _forecast(d, target)
    with tabs[2]:
        _accuracy(d, target)
    with tabs[3]:
        _model_internals(d, target)
    limitations(d)


# --------------------------------------------------------------------------- tabs

def _predictions(d, target):
    cur, m = d["current"], d["metrics"][target]
    is_oz, tl = target == "oz_pct", TARGET_LABEL[target]
    preds = d["preds"]
    if preds.empty:
        st.warning("No current-season data, so there are no current predictions.")
        return
    key = "oz" if is_oz else "dz"
    p = preds.assign(actual=preds[f"actual_{key}"], expected=preds[f"expected_{key}"])
    p["diff"] = p["actual"] - p["expected"]
    good = p["diff"] >= 0 if is_oz else p["diff"] <= 0
    theme.section(f"Expected vs actual {tl}, {season_label(cur, cur)}", "model",
                  "x = model expectation from the team's stats; y = NHL EDGE actual. Points above "
                  "the diagonal have more of this zone than their stats suggest.")
    left, right = st.columns(2)
    with left:
        lo = min(p["actual"].min(), p["expected"].min()) - 0.5
        hi = max(p["actual"].max(), p["expected"].max()) + 0.5
        fig = go.Figure()
        fig.add_scatter(x=[lo, hi], y=[lo, hi], mode="lines", name="actual = expected",
                        line=dict(color=theme.MUTED, dash="dot"))
        big = p["diff"].abs().rank(ascending=False) <= 8  # label the 8 biggest gaps
        fig.add_scatter(x=p["expected"], y=p["actual"], mode="markers+text", name="Teams",
                        text=[short_name(t) if b else "" for t, b in zip(p["team"], big)],
                        textposition="top center",
                        textfont=dict(size=10, color=theme.MUTED),
                        marker=dict(size=11, color=[theme.GOOD if g else theme.BAD for g in good]),
                        customdata=p[["team", "diff"]],
                        hovertemplate="%{customdata[0]}<br>Expected %{x:.1f}% (model)<br>"
                                      "Actual %{y:.1f}% (EDGE)<br>Diff %{customdata[1]:+.2f}<extra></extra>")
        fig.update_xaxes(title=f"Expected {tl} (model)", range=[lo, hi])
        fig.update_yaxes(title=f"Actual {tl} (NHL EDGE)", range=[lo, hi])
        theme.chart(fig, 520)
    with right:
        s = p.sort_values("diff", ascending=not is_oz)
        colors = [theme.GOOD if (v >= 0) == is_oz else theme.BAD for v in s["diff"]]
        fig = go.Figure(go.Bar(y=s["team"], x=s["diff"], orientation="h", marker_color=colors,
                               text=s["diff"].map("{:+.1f}".format), textposition="outside",
                               hovertemplate="%{y}: %{x:+.2f} pts<extra></extra>"))
        fig.update_layout(yaxis=dict(autorange="reversed"))
        fig.update_xaxes(title="Actual minus expected (pts)")
        theme.chart(fig, 520)
    st.caption(f"A gap smaller than the model's typical error ({m['mae']:.2f} pts) is within normal "
               "noise. Green = better than expected for the team.")


def _forecast(d, target):
    is_oz, tl = target == "oz_pct", TARGET_LABEL[target]
    fc = d["forecast"]
    theme.section("End-of-season forecast", "model")
    if not fc:
        st.warning(d.get("forecast_note") or "Forecast unavailable.")
        return
    w = fc["weight"][target]
    st.caption(f"Combines last season's actual {tl} (weight ≈ {1 - w:.0%}) with this season's expected "
               f"value so far (≈ {w:.0%}). Backtested on {fc['n_hist']} team-seasons rebuilt as of "
               f"{fc['as_of'][5:]} (≈{fc['avg_gp']:.0f} games in). Bars = 80% range "
               f"(±1.28 × RMSE; not calibration-checked).")
    t = fc["table"].copy()
    if is_oz:
        t["f"], t["now"], t["lo"], t["hi"] = t["forecast_oz"], t["oz_now"], t["oz_low"], t["oz_high"]
    else:
        half = 1.28 * fc["rmse"]["dz_pct"]
        t["f"], t["now"] = t["forecast_dz"], t["dz_now"]
        t["lo"], t["hi"] = t["f"] - half, t["f"] + half
    t = t.sort_values("f", ascending=not is_oz)
    fig = go.Figure()
    fig.add_scatter(y=t["team"], x=t["f"], mode="markers", name="Forecast final (model)",
                    marker=dict(symbol="diamond", size=11, color=theme.MODEL),
                    error_x=dict(type="data", symmetric=False, array=t["hi"] - t["f"],
                                 arrayminus=t["f"] - t["lo"], color=theme.MODEL, thickness=1.5),
                    hovertemplate="%{y}<br>Forecast %{x:.1f}%<extra></extra>")
    fig.add_scatter(y=t["team"], x=t["now"], mode="markers", name="Season to date (actual)",
                    marker=dict(symbol="circle", size=9, color=theme.ACTUAL),
                    hovertemplate="%{y}<br>Now %{x:.1f}%<extra></extra>")
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig.update_xaxes(title=f"{tl}")
    theme.chart(fig, 860)

    theme.section("Forecast backtest: average error by method", "model",
                  "Lower is better. Each method predicts the final value from the same point in past seasons.")
    mae = pd.Series(fc["mae"][target]).sort_values()
    fig = go.Figure(go.Bar(x=mae.values, y=mae.index, orientation="h",
                           marker_color=[theme.MODEL if k == "forecast" else theme.NEUTRAL for k in mae.index],
                           text=[f"{v:.2f}" for v in mae.values], textposition="outside"))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig.update_xaxes(title="Mean absolute error (pts)")
    theme.chart(fig, 260)
    bt = fc["backtest"]
    bt = bt[bt["target"] == target]
    r = np.corrcoef(bt["forecast"], bt["actual"])[0, 1]
    st.caption(f"Forecast backtest: {len(bt)} team-seasons, correlation between forecast and final "
               f"actual r = {r:.2f}.")


def _accuracy(d, target):
    theme.section("Prediction errors on past seasons", "model",
                  "Cross-validated: each team-season predicted by a model that never saw that season. "
                  "Error = predicted minus actual.")
    cv = d["cv"][d["cv"]["target"] == target].copy()
    cv["Season"] = cv["season"].map(lambda s: season_label(s))
    left, mid, right = st.columns(3)
    with left:
        fig = go.Figure(go.Histogram(x=cv["error"], nbinsx=25, marker_color=theme.MODEL))
        fig.add_vline(x=0, line_color=theme.MUTED, line_dash="dot")
        fig.update_xaxes(title="Error (pts)")
        fig.update_yaxes(title="Team-seasons")
        theme.chart(fig, 340)
    with mid:
        fig = go.Figure()
        for s, g in cv.groupby("Season"):
            fig.add_box(y=g["error"], name=s, marker_color=theme.MODEL, boxpoints="all", jitter=0.4,
                        pointpos=0, customdata=g[["name"]],
                        hovertemplate="%{customdata[0]}<br>%{y:+.2f} pts<extra></extra>")
        fig.add_hline(y=0, line_color=theme.MUTED, line_dash="dot")
        fig.update_layout(showlegend=False)
        fig.update_yaxes(title="Error (pts)")
        theme.chart(fig, 340)
    with right:
        lo, hi = cv[["actual", "predicted"]].min().min() - 0.5, cv[["actual", "predicted"]].max().max() + 0.5
        fig = go.Figure()
        fig.add_scatter(x=[lo, hi], y=[lo, hi], mode="lines", line=dict(color=theme.MUTED, dash="dot"),
                        showlegend=False)
        fig.add_scatter(x=cv["predicted"], y=cv["actual"], mode="markers", showlegend=False,
                        marker=dict(color=theme.MODEL, size=7, opacity=0.8),
                        customdata=cv[["name", "Season"]],
                        hovertemplate="%{customdata[0]} %{customdata[1]}<br>Predicted %{x:.1f}<br>"
                                      "Actual %{y:.1f}<extra></extra>")
        fig.update_xaxes(title="Predicted (model)")
        fig.update_yaxes(title="Actual (EDGE)")
        theme.chart(fig, 340)

    worst = cv.reindex(cv["error"].abs().sort_values(ascending=False).index).head(10)
    st.markdown("**Largest misses**")
    st.dataframe(worst[["Season", "name", "actual", "predicted", "error"]].rename(columns={
        "name": "Team", "actual": "Actual (EDGE)", "predicted": "Predicted (model)", "error": "Error"}),
        hide_index=True, width="stretch",
        column_config={c: st.column_config.NumberColumn(format="%.2f")
                       for c in ("Actual (EDGE)", "Predicted (model)", "Error")})


def _model_internals(d, target):
    """Formerly the Statistical Analysis page: what the model learned, and the data behind it."""
    h, cur = d["history"], d["current"]

    # ---- coefficients (follow the page's Zone choice)
    theme.section(f"What drives the {TARGET_LABEL[target].lower()} model", "model",
                  "Ridge regression coefficients, trained on all completed seasons. Each bar = change in "
                  "predicted zone time for a one-standard-deviation increase in the stat, holding the "
                  "others fixed.")
    par = d["params"][target]
    coef = pd.Series(par["coef"]).sort_values(key=np.abs)
    fig = go.Figure(go.Bar(x=coef.values, y=[_label(f) for f in coef.index], orientation="h",
                           marker_color=[theme.GOOD if v > 0 else theme.BAD for v in coef.values],
                           text=[f"{v:+.2f}" for v in coef.values], textposition="outside",
                           hovertemplate="%{y}: %{x:+.3f} pts per 1 SD<extra></extra>"))
    fig.add_vline(x=0, line_color=theme.MUTED)
    fig.update_xaxes(title=f"Points of {TARGET_LABEL[target].lower()} per 1 SD increase")
    theme.chart(fig, 440)

    rows = []
    for f in coef.index[::-1]:
        share = FEATURE_INFO[f][1] == "share"
        sd = par["std"][f] * (100 if share else 1)
        effect = par["coef"][f]
        direction = "more" if effect > 0 else "less"
        rows.append({
            "Stat": _label(f),
            "1 SD equals": f"{sd:.2f}{' pts' if share else ''}",
            "Effect (pts)": round(effect, 2),
            "Plain English": f"A team {sd:.2f}{' pts' if share else ''} higher on this stat is predicted to "
                             f"spend {abs(effect):.2f} pts {direction} time in the "
                             f"{'offensive' if target == 'oz_pct' else 'defensive'} zone.",
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(f"Intercept (league average) = {par['intercept']:.2f}%. Ridge alpha = {par['alpha']:g}. "
               "Stats overlap heavily (see the heatmap below), so coefficients show association, not "
               "cause; a stat with a small coefficient can still be strongly correlated on its own.")

    # ---- data behind the model: season filter lives here, next to the charts it controls
    opts = season_options(d)
    chosen = st.multiselect("Seasons for the charts below", opts,
                            default=[s for s in opts if s != cur], format_func=fmt_season(d),
                            key="pl_seasons")
    if not chosen:
        st.info("Pick at least one season.")
        return
    df = h[h["season"].isin(chosen)].copy()
    st.caption(f"{len(df)} team-seasons selected."
               + (" Includes the in-progress season (partial data)." if cur in chosen else ""))

    theme.section("How the stats relate to each other and to zone time", "derived",
                  "Pearson correlation across the selected team-seasons. +1 = move together, "
                  "-1 = move opposite, 0 = no linear relationship.")
    cols = ["oz_pct", "dz_pct"] + FEATURES
    corr = df[cols].corr()
    labels = [_label(c) for c in cols]
    fig = go.Figure(go.Heatmap(z=corr.values, x=labels, y=labels, zmin=-1, zmax=1,
                               colorscale="RdBu", text=corr.round(2).values, texttemplate="%{text}",
                               textfont=dict(size=10),
                               hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>"))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig.update_xaxes(tickangle=-40)
    theme.chart(fig, 620)

    theme.section("One stat at a time", "derived")
    a, b = st.columns(2)
    feat = a.selectbox("Stat", FEATURES, format_func=_label, key="pl_feat")
    zone = b.selectbox("Zone time", ["oz_pct", "dz_pct", "nz_pct"], format_func=TARGET_LABEL.get,
                       key="pl_zone")
    scale = 100 if FEATURE_INFO[feat][1] == "share" else 1
    x = df[feat] * scale
    y = df[zone]
    slope, intercept = np.polyfit(x, y, 1)
    r = np.corrcoef(x, y)[0, 1]
    fig = go.Figure()
    for s, g in df.groupby("season"):
        fig.add_scatter(x=g[feat] * scale, y=g[zone], mode="markers", name=season_label(s, cur),
                        marker=dict(size=8, opacity=0.85), customdata=g[["name"]],
                        hovertemplate="%{customdata[0]}<br>%{x:.2f}, %{y:.1f}%<extra></extra>")
    xs = np.linspace(x.min(), x.max(), 50)
    fig.add_scatter(x=xs, y=slope * xs + intercept, mode="lines", name="Linear fit",
                    line=dict(color=theme.TEXT, dash="dash"))
    unit = " (%)" if scale == 100 else ""
    fig.update_xaxes(title=_label(feat) + unit)
    fig.update_yaxes(title=TARGET_LABEL[zone] + " (NHL EDGE)")
    theme.chart(fig, 460)
    st.caption(f"r = {r:.2f}, n = {len(df)}. Fit: each +1{'pt' if unit else ''} in {_label(feat).lower()} "
               f"goes with {slope:+.2f} pts of {TARGET_LABEL[zone].lower()}. {FEATURE_INFO[feat][2]}")
