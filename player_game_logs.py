"""
NHL player game logs.

Finds a player on the current NHL rosters (or by player id) and downloads their
game-by-game stats for a season from the NHL web API (api-web.nhle.com), the same
source as nhl_zone_time.py. Prints a season summary and the most recent games, and
can save every game to a CSV.

Totals are added up from the NHL's own game-by-game numbers. A few rates are
calculated here (shooting %, points per game, save %, goals-against average) and are
labelled as calculated.

Personal / non-commercial use only: the NHL does not allow commercial use of its data.

Usage:
    python player_game_logs.py "Connor McDavid"          # current season
    python player_game_logs.py mcdavid --last 20          # last 20 games
    python player_game_logs.py "Andersen" --team EDM      # only search one roster (faster)
    python player_game_logs.py --id 8478402 --season 20242025
    python player_game_logs.py --id 8478402 --season 20242025 --playoffs
    python player_game_logs.py mcdavid --csv mcdavid.csv  # save every game
"""

import argparse
import csv
import sys
import unicodedata

from nhl_zone_time import WEB_API, get_current_teams, get_json

POSITIONS = {"C": "Center", "L": "Left wing", "R": "Right wing", "D": "Defense", "G": "Goalie"}


# --------------------------------------------------------------------------- finding players

def normalize(text):
    """Lowercase and strip accents, so 'stutzle' matches 'Stützle'."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower().strip()


def roster(team, season="current"):
    """Players on one team's roster: [{id, name, team, position, number}]."""
    data = get_json(f"{WEB_API}/roster/{team}/{season}")
    players = []
    for group in ("forwards", "defensemen", "goalies"):
        for p in data.get(group, []):
            players.append({
                "id": p["id"],
                "name": f"{p['firstName']['default']} {p['lastName']['default']}",
                "team": team,
                "position": p.get("positionCode", "?"),
                "number": p.get("sweaterNumber"),
            })
    return players


def find_players(query, team=None, season="current"):
    """Players whose name contains every word of `query` (accents and case ignored)."""
    words = normalize(query).split()
    teams = [team.upper()] if team else sorted(get_current_teams())
    matches = []
    for t in teams:
        if not team:
            print(f"Searching rosters... {t}", end="\r", file=sys.stderr)
        for p in roster(t, season):
            if all(w in normalize(p["name"]) for w in words):
                matches.append(p)
    if not team:
        print(" " * 40, end="\r", file=sys.stderr)
    return matches


def get_profile(player_id):
    """Name, position, number, current team and official NHL season totals for one player.

    totals: one row per season, game type (2 = regular season, 3 = playoffs) and team,
    exactly as the NHL publishes them (a player traded mid-season has one row per team).
    """
    d = get_json(f"{WEB_API}/player/{player_id}/landing")
    totals = []
    for s in d.get("seasonTotals", []):
        if s.get("leagueAbbrev") != "NHL":
            continue
        row = {k: v for k, v in s.items() if not isinstance(v, dict)}
        row["team"] = (s.get("teamName") or {}).get("default", "")
        totals.append(row)
    return {"id": player_id, "name": f"{d['firstName']['default']} {d['lastName']['default']}",
            "position": d.get("position"), "number": d.get("sweaterNumber"),
            "team": d.get("currentTeamAbbrev"), "totals": totals}


def get_player(player_id):
    """Name, position and current team for one player id."""
    p = get_profile(player_id)
    return {k: p[k] for k in ("id", "name", "position", "team")}


def career_by_season(totals, game_type=2):
    """Official season totals combined into one row per season (traded players' teams added up).

    Counting stats are summed; save % is recalculated from the summed shots and goals.
    """
    seasons = {}
    for t in totals:
        if t.get("gameTypeId") != game_type:
            continue
        s = seasons.setdefault(t["season"], {"season": t["season"], "teams": []})
        if t.get("team") and t["team"] not in s["teams"]:
            s["teams"].append(t["team"])
        for key in ("gamesPlayed", "goals", "assists", "points", "plusMinus", "pim", "powerPlayPoints",
                    "shots", "wins", "losses", "otLosses", "shotsAgainst", "goalsAgainst", "shutouts"):
            if t.get(key) is not None:
                s[key] = s.get(key, 0) + t[key]
    rows = []
    for s in sorted(seasons.values(), key=lambda r: r["season"]):
        s["teams"] = " / ".join(s["teams"])
        sa = s.get("shotsAgainst")
        s["savePct"] = (sa - s.get("goalsAgainst", 0)) / sa if sa else None  # calculated
        rows.append(s)
    return rows


# --------------------------------------------------------------------------- game logs

def current_season():
    """The season in the current NHL standings, e.g. 20262027."""
    return get_json(f"{WEB_API}/standings/now")["standings"][0]["seasonId"]


def get_game_log(player_id, season=None, game_type=2):
    """{"season", "game_type", "games"} with games oldest first. season=None means current.

    The NHL also has a ".../game-log/now" address, but it returns a player's most recent
    games - last season's playoffs for someone who hasn't played yet this season - so the
    season is always asked for explicitly.
    """
    season = int(season or current_season())
    data = get_json(f"{WEB_API}/player/{player_id}/game-log/{season}/{game_type}")
    games = sorted(data.get("gameLog", []), key=lambda g: g["gameDate"])
    return {"season": season, "game_type": game_type, "games": games}


def toi_minutes(toi):
    """'18:16' -> 18.27 minutes of ice time."""
    if not toi:
        return 0.0
    minutes, seconds = toi.split(":")
    return int(minutes) + int(seconds) / 60


def fmt_minutes(minutes):
    """18.27 -> '18:16'."""
    whole = int(minutes)
    return f"{whole}:{round((minutes - whole) * 60):02d}"


def is_goalie(games, position=None):
    if position:
        return position == "G"
    return any("shotsAgainst" in g for g in games)


def _sum(games, key):
    return sum(g.get(key) or 0 for g in games)


def summarize_skater(games):
    """Season totals (from the NHL's per-game numbers) plus a few calculated rates."""
    gp = len(games)
    goals, assists, shots = _sum(games, "goals"), _sum(games, "assists"), _sum(games, "shots")
    toi = sum(toi_minutes(g.get("toi")) for g in games)
    return {
        "games": gp, "goals": goals, "assists": assists, "points": _sum(games, "points"),
        "plus_minus": _sum(games, "plusMinus"), "pp_points": _sum(games, "powerPlayPoints"),
        "sh_points": _sum(games, "shorthandedPoints"), "gw_goals": _sum(games, "gameWinningGoals"),
        "shots": shots, "pim": _sum(games, "pim"),
        # calculated
        "points_per_game": _sum(games, "points") / gp if gp else 0.0,
        "shooting_pct": goals / shots * 100 if shots else None,
        "avg_toi": toi / gp if gp else 0.0,
    }


def summarize_goalie(games):
    """Season totals (from the NHL's per-game numbers) plus calculated save % and GAA."""
    gp = len(games)
    sa, ga = _sum(games, "shotsAgainst"), _sum(games, "goalsAgainst")
    minutes = sum(toi_minutes(g.get("toi")) for g in games)
    decisions = [g.get("decision") for g in games]
    return {
        "games": gp, "starts": _sum(games, "gamesStarted"),
        "wins": decisions.count("W"), "losses": decisions.count("L"), "ot_losses": decisions.count("O"),
        "shots_against": sa, "goals_against": ga, "shutouts": _sum(games, "shutouts"),
        # calculated
        "save_pct": (sa - ga) / sa if sa else None,
        "gaa": ga * 60 / minutes if minutes else None,
        "minutes": minutes,
    }


def recent_form(games, n, key="points"):
    """Average of `key` over the last n games vs the whole season (skaters)."""
    if not games:
        return None
    last = games[-n:]
    return {"last_n": len(last), "last_avg": _sum(last, key) / len(last),
            "season_avg": _sum(games, key) / len(games)}


# --------------------------------------------------------------------------- output

def season_label(season):
    s = int(season)
    return f"{s // 10000}-{str(s % 10000)[2:]}"


def print_report(player, log, last):
    games = log["games"]
    kind = "Playoffs" if log["game_type"] == 3 else "Regular season"
    pos = POSITIONS.get(player.get("position"), player.get("position") or "")
    print(f"\n{player['name']}  |  {pos}  |  {season_label(log['season'])} {kind}  |  player id {player['id']}")
    teams = sorted({g["teamAbbrev"] for g in games})
    if len(teams) > 1:
        print(f"Played for: {', '.join(teams)}")
    if not games:
        print("\nNo games played in this season / game type.")
        return
    goalie = is_goalie(games, player.get("position"))

    if goalie:
        s = summarize_goalie(games)
        sv = f"{s['save_pct']:.3f}" if s["save_pct"] is not None else "-"
        gaa = f"{s['gaa']:.2f}" if s["gaa"] is not None else "-"
        print(f"\nGP {s['games']}  GS {s['starts']}  Record {s['wins']}-{s['losses']}-{s['ot_losses']}  "
              f"SA {s['shots_against']}  GA {s['goals_against']}  SO {s['shutouts']}")
        print(f"Save % {sv}  GAA {gaa}   (calculated from the game-by-game numbers)")
        header = f"{'Date':<11}{'Opp':<7}{'Dec':<5}{'SA':>4}{'GA':>4}{'SV%':>7}{'TOI':>7}"
        rows = [f"{g['gameDate']:<11}{_opp(g):<7}{(g.get('decision') or '-'):<5}{g.get('shotsAgainst', 0):>4}"
                f"{g.get('goalsAgainst', 0):>4}{_svp(g):>7}{g.get('toi', ''):>7}" for g in games[-last:][::-1]]
    else:
        s = summarize_skater(games)
        sh = f"{s['shooting_pct']:.1f}%" if s["shooting_pct"] is not None else "-"
        print(f"\nGP {s['games']}  G {s['goals']}  A {s['assists']}  P {s['points']}  +/- {s['plus_minus']:+d}  "
              f"PPP {s['pp_points']}  SHP {s['sh_points']}  GWG {s['gw_goals']}  S {s['shots']}  PIM {s['pim']}")
        print(f"Points/game {s['points_per_game']:.2f}  Shooting {sh}  Avg TOI {fmt_minutes(s['avg_toi'])}"
              "   (calculated from the game-by-game numbers)")
        form = recent_form(games, last)
        print(f"Last {form['last_n']} games: {form['last_avg']:.2f} points/game "
              f"(season {form['season_avg']:.2f})")
        header = f"{'Date':<11}{'Opp':<7}{'G':>3}{'A':>3}{'P':>3}{'+/-':>5}{'S':>4}{'PIM':>5}{'TOI':>7}"
        rows = [f"{g['gameDate']:<11}{_opp(g):<7}{g.get('goals', 0):>3}{g.get('assists', 0):>3}"
                f"{g.get('points', 0):>3}{g.get('plusMinus', 0):>+5d}{g.get('shots', 0):>4}{g.get('pim', 0):>5}"
                f"{g.get('toi', ''):>7}" for g in games[-last:][::-1]]

    print(f"\nLast {min(last, len(games))} games (newest first)\n")
    print(header)
    print("-" * len(header))
    print("\n".join(rows))


def _opp(g):
    return ("vs " if g.get("homeRoadFlag") == "H" else "@ ") + g.get("opponentAbbrev", "?")


def _svp(g):
    return f"{g['savePctg']:.3f}" if g.get("savePctg") is not None else "-"


def save_csv(player, log, path):
    """Every game, oldest first, with the player's details on each row."""
    games = log["games"]
    keys = sorted({k for g in games for k, v in g.items() if not isinstance(v, dict)})
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # -sig: Excel reads accents correctly
        w = csv.writer(f)
        w.writerow(["player_id", "player", "season", "game_type"] + keys)
        for g in games:
            w.writerow([player["id"], player["name"], log["season"], log["game_type"]]
                       + [g.get(k) for k in keys])
    print(f"\nSaved {len(games)} games to {path}", file=sys.stderr)


# --------------------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description="NHL player game logs (personal / non-commercial use).")
    p.add_argument("name", nargs="?", help="Player name or part of it, e.g. 'mcdavid'")
    p.add_argument("--id", type=int, help="NHL player id (skips the name search)")
    p.add_argument("--team", help="Only search this team's roster, e.g. EDM (faster)")
    p.add_argument("--season", help="Season like 20242025 (default: current)")
    p.add_argument("--playoffs", action="store_true", help="Playoff games instead of regular season")
    p.add_argument("--last", type=int, default=10, help="How many recent games to list (default 10)")
    p.add_argument("--csv", metavar="FILE", help="Save every game to a CSV file")
    args = p.parse_args()

    if not args.name and not args.id:
        p.error("give a player name or --id")
    if args.playoffs and not args.season:
        p.error("--playoffs needs --season (e.g. --season 20242025)")

    try:
        if args.id:
            player = get_player(args.id)
        else:
            season = args.season if (args.season and args.team) else "current"
            matches = find_players(args.name, args.team, season)
            if not matches:
                sys.exit(f"No player matching '{args.name}' on "
                         f"{'the ' + args.team.upper() + ' roster' if args.team else 'current NHL rosters'}. "
                         "Former players: use --id (find it in the player's NHL.com URL).")
            if len(matches) > 1:
                print(f"{len(matches)} players match '{args.name}'. Add more of the name, --team, or --id:\n")
                for m in matches:
                    print(f"  {m['name']:<26} {m['team']}  {POSITIONS.get(m['position'], m['position'])}"
                          f"  --id {m['id']}")
                sys.exit(1)
            player = matches[0]

        log = get_game_log(player["id"], args.season, 3 if args.playoffs else 2)
    except RuntimeError as exc:
        sys.exit(f"Could not reach the NHL API: {exc}")

    print_report(player, log, args.last)
    if args.csv and log["games"]:
        try:
            save_csv(player, log, args.csv)
        except PermissionError:
            sys.exit(f"Could not save {args.csv} - close it in Excel and try again.")


if __name__ == "__main__":
    main()
