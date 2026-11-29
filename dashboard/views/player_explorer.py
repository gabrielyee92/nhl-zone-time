"""
Player Explorer: one player's season, game by game, and career.

    Season   - summary cards and per-game charts
    Game log - every game in a table (downloadable)
    Career   - official NHL season-by-season totals

Data comes from player_game_logs.py through dashboard/data.py. There is no player model,
so everything here is NHL data (ACTUAL) or simple calculations from it (DERIVED).
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import player_game_logs as pgl
from dashboard import data, theme
from dashboard.data import season_label

GAME_TYPES = {2: "Regular season", 3: "Playoffs"}
ROLLING = 10  # games in the rolling average


def render(d):
    st.title("Player Explorer")
    theme.legend_note(model=False)  # no player model: everything here is NHL data or calculated from it
    cur = d["current"]

    teams = data.player_teams()
    if not teams:
        st.warning("The NHL team list could not be downloaded right now. Try again later.")
        return
    team = st.sidebar.selectbox("Team", list(teams), format_func=teams.get, key="pe_team")
    roster = data.team_roster(team)
    if not roster:
        st.warning(f"The {teams[team]} roster could not be downloaded right now.")
        return
    roster = sorted(roster, key=lambda p: p["name"].split()[-1])
    by_id = {p["id"]: p for p in roster}
    pid = st.sidebar.selectbox(
        "Player", list(by_id), key=f"pe_player_{team}",
        format_func=lambda i: f"{by_id[i]['name']} ({pgl.POSITIONS.get(by_id[i]['position'], '?')}"
                              f"{', #' + str(by_id[i]['number']) if by_id[i]['number'] else ''})")

    profile = data.player_profile(pid)
    if not profile:
        st.warning("This player's profile could not be downloaded right now.")
        return
    seasons = sorted({t["season"] for t in profile["totals"]} | {cur}, reverse=True)
    season = st.sidebar.selectbox("Season", seasons, format_func=lambda s: season_label(s, cur),
                                  key=f"pe_season_{pid}")
    has_playoffs = any(t["season"] == season and t["gameTypeId"] == 3 for t in profile["totals"])
    game_type = st.sidebar.radio("Games", [2, 3] if has_playoffs else [2], format_func=GAME_TYPES.get,
                                 key=f"pe_gt_{pid}_{season}")

    position = pgl.POSITIONS.get(profile["position"], profile["position"] or "")
    number = f" · #{profile['number']}" if profile.get("number") else ""
    st.subheader(f"{profile['name']}{number} · {position} · {teams.get(profile['team'], teams[team])}")
    st.caption(f"{season_label(season, cur)} {GAME_TYPES[game_type].lower()}. Player data from the NHL "
               "(public, non-commercial use).")

    log = data.player_game_log(pid, season, game_type, cur)
    if log is None:
        st.warning("Game data could not be downloaded right now.")
        return
    games = log["games"]
    goalie = pgl.is_goalie(games, profile["position"])

    tabs = st.tabs(["Season", "Game log", "Career"])
    with tabs[0]:
        if not games:
            st.info(f"{profile['name']} has no {GAME_TYPES[game_type].lower()} games in "
                    f"{season_label(season, cur)}.")
        elif goalie:
            _goalie_season(games)
        else:
            _skater_season(games)
    with tabs[1]:
        _game_log(games, goalie, profile["name"])
    with tabs[2]:
        _career(profile, game_type, goalie, cur)


# --------------------------------------------------------------------------- helpers

def _frame(games):
    df = pd.DataFrame(games)
    df["game"] = range(1, len(df) + 1)
    df["opp"] = [("vs " if h == "H" else "@ ") + o for h, o in zip(df["homeRoadFlag"], df["opponentAbbrev"])]
    df["toi_min"] = [pgl.toi_minutes(t) for t in df["toi"]]
    return df


# --------------------------------------------------------------------------- season tab

def _skater_season(games):
    s = pgl.summarize_skater(games)
    theme.section("Season totals", "actual", "Added up from the NHL's game-by-game numbers.")
    c = st.columns(5)
    c[0].metric("Games", s["games"])
    c[1].metric("Goals", s["goals"])
    c[2].metric("Assists", s["assists"])
    c[3].metric("Points", s["points"])
    c[4].metric("+/-", f"{s['plus_minus']:+d}")
    c = st.columns(5)
    c[0].metric("Power play points", s["pp_points"])
    c[1].metric("Short-handed points", s["sh_points"])
    c[2].metric("Game-winning goals", s["gw_goals"])
    c[3].metric("Shots", s["shots"])
    c[4].metric("Penalty minutes", s["pim"])

    theme.section("Rates", "derived", "Calculated from the totals above.")
    form = pgl.recent_form(games, ROLLING)
    c = st.columns(4)
    c[0].metric("Points per game", f"{s['points_per_game']:.2f}")
    c[1].metric("Shooting %", f"{s['shooting_pct']:.1f}%" if s["shooting_pct"] is not None else "-",
                help="Goals divided by shots on goal.")
    c[2].metric("Average ice time", pgl.fmt_minutes(s["avg_toi"]))
    c[3].metric(f"Points per game, last {form['last_n']}", f"{form['last_avg']:.2f}",
                f"{form['last_avg'] - form['season_avg']:+.2f} vs season", delta_color="normal")

    df = _frame(games)
    df["rolling"] = df["points"].rolling(ROLLING, min_periods=1).mean()
    theme.section("Points game by game", "actual",
                  f"Bars = goals and assists each game (NHL). Line = average points over the previous "
                  f"{ROLLING} games (derived).")
    fig = go.Figure()
    for col, name, color in (("goals", "Goals", theme.ACTUAL), ("assists", "Assists", "#BA68C8")):
        fig.add_bar(x=df["game"], y=df[col], name=name, marker_color=color,
                    customdata=df[["gameDate", "opp"]],
                    hovertemplate="Game %{x}, %{customdata[0]} %{customdata[1]}<br>" + name
                                  + ": %{y}<extra></extra>")
    fig.add_scatter(x=df["game"], y=df["rolling"], name=f"{ROLLING}-game average", mode="lines",
                    line=dict(color=theme.TEXT, width=2, dash="dot"),
                    hovertemplate="%{y:.2f} points per game<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title="Game")
    fig.update_yaxes(title="Points", dtick=1)
    theme.chart(fig, 340)

    left, right = st.columns(2)
    with left:
        theme.section("Ice time", "actual")
        fig = go.Figure(go.Scatter(x=df["game"], y=df["toi_min"], mode="lines+markers",
                                   line=dict(color=theme.ACTUAL), customdata=df[["gameDate", "opp", "toi"]],
                                   hovertemplate="%{customdata[0]} %{customdata[1]}: %{customdata[2]}"
                                                 "<extra></extra>"))
        fig.add_hline(y=s["avg_toi"], line_dash="dot", line_color=theme.MUTED,
                      annotation_text="season average", annotation_position="top left")
        fig.update_xaxes(title="Game")
        fig.update_yaxes(title="Minutes")
        theme.chart(fig, 300)
    with right:
        theme.section("Shots on goal", "actual")
        fig = go.Figure(go.Bar(x=df["game"], y=df["shots"], marker_color=theme.ACTUAL,
                               customdata=df[["gameDate", "opp", "goals"]],
                               hovertemplate="%{customdata[0]} %{customdata[1]}: %{y} shots, "
                                             "%{customdata[2]} goals<extra></extra>"))
        fig.update_xaxes(title="Game")
        fig.update_yaxes(title="Shots")
        theme.chart(fig, 300)


def _goalie_season(games):
    s = pgl.summarize_goalie(games)
    theme.section("Season totals", "actual", "Added up from the NHL's game-by-game numbers.")
    c = st.columns(6)
    c[0].metric("Games", s["games"])
    c[1].metric("Starts", s["starts"])
    c[2].metric("Record", f"{s['wins']}-{s['losses']}-{s['ot_losses']}", help="Wins-losses-overtime losses")
    c[3].metric("Shots against", s["shots_against"])
    c[4].metric("Goals against", s["goals_against"])
    c[5].metric("Shutouts", s["shutouts"])
    theme.section("Rates", "derived", "Calculated from the totals above.")
    c = st.columns(2)
    c[0].metric("Save %", f"{s['save_pct']:.3f}" if s["save_pct"] is not None else "-",
                help="Saves divided by shots against.")
    c[1].metric("Goals-against average", f"{s['gaa']:.2f}" if s["gaa"] is not None else "-",
                help="Goals against per 60 minutes played.")

    df = _frame(games)
    df["saves"] = df["shotsAgainst"] - df["goalsAgainst"]
    roll = df[["saves", "shotsAgainst"]].rolling(5, min_periods=1).sum()
    df["rolling"] = roll["saves"] / roll["shotsAgainst"]
    df["sv"] = df["saves"] / df["shotsAgainst"].where(df["shotsAgainst"] > 0)
    theme.section("Save % game by game", "actual",
                  "Bars = each game (NHL); green when at or above the season save %. Line = save % over "
                  "the previous 5 games (derived).")
    season_sv = s["save_pct"] or 0
    fig = go.Figure()
    fig.add_bar(x=df["game"], y=df["sv"], name="Save %",
                marker_color=[theme.GOOD if v >= season_sv else theme.BAD for v in df["sv"].fillna(0)],
                customdata=df[["gameDate", "opp", "shotsAgainst", "goalsAgainst"]],
                hovertemplate="%{customdata[0]} %{customdata[1]}<br>%{customdata[2]} shots, "
                              "%{customdata[3]} goals: %{y:.3f}<extra></extra>")
    fig.add_scatter(x=df["game"], y=df["rolling"], name="5-game save %", mode="lines",
                    line=dict(color=theme.TEXT, width=2, dash="dot"))
    fig.update_xaxes(title="Game")
    fig.update_yaxes(title="Save %", range=[max(0.7, df["sv"].min() - 0.02), 1.0], tickformat=".3f")
    theme.chart(fig, 340)

    theme.section("Shots against per game", "actual")
    fig = go.Figure(go.Bar(x=df["game"], y=df["shotsAgainst"], marker_color=theme.ACTUAL,
                           customdata=df[["gameDate", "opp"]],
                           hovertemplate="%{customdata[0]} %{customdata[1]}: %{y} shots<extra></extra>"))
    fig.update_xaxes(title="Game")
    fig.update_yaxes(title="Shots against")
    theme.chart(fig, 280)


# --------------------------------------------------------------------------- game log tab

def _game_log(games, goalie, name):
    if not games:
        st.info("No games to show.")
        return
    theme.section("Every game", "actual",
                  "Newest first. Use the download icon at the top-right of the table to save it as a CSV.")
    df = _frame(games).iloc[::-1]
    if goalie:
        cols = {"gameDate": "Date", "opp": "Opponent", "decision": "Decision", "shotsAgainst": "Shots against",
                "goalsAgainst": "Goals against", "savePctg": "Save %", "toi": "Ice time"}
        fmt = {"Save %": st.column_config.NumberColumn(format="%.3f")}
    else:
        cols = {"gameDate": "Date", "opp": "Opponent", "goals": "G", "assists": "A", "points": "P",
                "plusMinus": "+/-", "powerPlayPoints": "PPP", "shots": "Shots", "pim": "PIM",
                "shifts": "Shifts", "toi": "Ice time"}
        fmt = {"+/-": st.column_config.NumberColumn(format="%+d")}
    table = df[[c for c in cols if c in df]].rename(columns=cols)
    st.dataframe(table, hide_index=True, width="stretch", column_config=fmt)
    st.caption(f"{len(games)} games for {name}.")


# --------------------------------------------------------------------------- career tab

def _career(profile, game_type, goalie, cur):
    rows = pgl.career_by_season(profile["totals"], game_type)
    if not rows:
        st.info(f"No NHL {GAME_TYPES[game_type].lower()} seasons on record.")
        return
    df = pd.DataFrame(rows)
    df["Season"] = [season_label(s, cur) for s in df["season"]]
    theme.section(f"Career by season ({GAME_TYPES[game_type].lower()})", "actual",
                  "Official NHL season totals. Traded players' teams are added together. "
                  + ("Save % is calculated from shots and goals against." if goalie else ""))
    fig = go.Figure()
    if goalie:
        fig.add_bar(x=df["Season"], y=df["savePct"], marker_color=theme.ACTUAL, name="Save %",
                    customdata=df[["gamesPlayed", "teams"]],
                    hovertemplate="%{x}: %{y:.3f} in %{customdata[0]} games<br>%{customdata[1]}<extra></extra>")
        low = df["savePct"].dropna().min()
        fig.update_yaxes(title="Save % (derived)", range=[max(0.8, low - 0.01), 0.94], tickformat=".3f")
        cols = {"Season": "Season", "teams": "Team", "gamesPlayed": "GP", "wins": "W", "losses": "L",
                "otLosses": "OTL", "shotsAgainst": "Shots against", "goalsAgainst": "Goals against",
                "shutouts": "SO", "savePct": "Save %"}
        fmt = {"Save %": st.column_config.NumberColumn(format="%.3f")}
    else:
        fig.add_bar(x=df["Season"], y=df["goals"], name="Goals", marker_color=theme.ACTUAL)
        fig.add_bar(x=df["Season"], y=df["assists"], name="Assists", marker_color="#BA68C8",
                    customdata=df[["gamesPlayed", "points", "teams"]],
                    hovertemplate="%{x}: %{customdata[1]} points in %{customdata[0]} games<br>"
                                  "%{customdata[2]}<extra></extra>")
        fig.update_layout(barmode="stack")
        fig.update_yaxes(title="Points")
        cols = {"Season": "Season", "teams": "Team", "gamesPlayed": "GP", "goals": "G", "assists": "A",
                "points": "P", "plusMinus": "+/-", "powerPlayPoints": "PPP", "shots": "Shots", "pim": "PIM"}
        fmt = {"+/-": st.column_config.NumberColumn(format="%+d")}
    theme.chart(fig, 340)
    if df["season"].max() == cur:
        st.caption(f"{season_label(cur, cur)} is the season in progress.")
    table = df.iloc[::-1][[c for c in cols if c in df]].rename(columns=cols)
    st.dataframe(table, hide_index=True, width="stretch", column_config=fmt)
