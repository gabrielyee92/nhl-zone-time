"""
Plain-English explanations of model output.

Every sentence here is built from numbers the model produced; nothing is typed in by
hand. Keeping the words separate from the charts (dashboard/views/prediction_lab.py)
means they can be unit-tested on their own (tests/test_explain.py).
"""

SECONDS_PER_POINT = 36  # 1 percentage point of a 60-minute game = 0.6 min = 36 s


def seconds(points):
    """Percentage points of zone time -> seconds per 60 minutes."""
    return abs(points) * SECONDS_PER_POINT


def accuracy_sentences(m, zone_label):
    """Model evaluation metrics (MAE, RMSE, baseline, R^2) in plain words."""
    zl = zone_label.lower()
    return [
        f"On a season it has never seen, the model's estimate of a team's {zl} is typically off by "
        f"**{m['mae']:.2f} points** - about **{seconds(m['mae']):.0f} seconds per game**.",
        f"Simply guessing the league average for every team would be off by {m['baseline_mae']:.2f} "
        f"points, so the model's typical miss is **{m['baseline_mae'] / m['mae']:.1f}x smaller**.",
        f"It explains about **{m['r2']:.0%}** of the differences between teams (R²). The rest comes "
        "from things these stats don't capture, plus luck.",
        f"RMSE ({m['rmse']:.2f}) is a bit higher than the typical miss because it weighs big misses "
        "more heavily.",
    ]


def share_at_least(errors, size):
    """Fraction of past errors at least this big (0-1)."""
    errors = [abs(e) for e in errors]
    return sum(e >= abs(size) for e in errors) / len(errors) if errors else 0.0


def gap_verdict(gap, mae, rmse, good_high=True):
    """
    How notable an actual-minus-expected gap is. Returns (phrase, tone) where tone is
    "neutral", "good" or "bad" for the team.

    Smaller than the typical miss  -> in line with its stats
    Up to 2 x RMSE                  -> somewhat more / less than expected
    2 x RMSE or more                -> a lot more / less (only ~5% of past misses were this big)
    """
    if abs(gap) < mae:
        return "in line with what its stats predict", "neutral"
    strength = "a lot" if abs(gap) >= 2 * rmse else "somewhat"
    direction = "more" if gap > 0 else "less"
    tone = "good" if (gap > 0) == good_high else "bad"
    return f"{strength} {direction} time there than its stats predict", tone


def team_prediction(team, actual, expected, zone_label, mae, rmse, past_errors, good_high=True):
    """One team's expected-vs-actual zone time, explained."""
    gap = actual - expected
    phrase, _ = gap_verdict(gap, mae, rmse, good_high)
    zl = zone_label.lower().replace(" %", "")
    text = (f"**{team}** spend **{actual:.1f}%** of the game in the {zl}. Based on their shot, "
            f"faceoff and other stats, the model expected **{expected:.1f}%**. ")
    if abs(gap) < mae:
        return text + (f"The gap ({gap:+.1f} points) is smaller than the model's typical miss of "
                       f"{mae:.2f}, so this is **{phrase}**.")
    rare = share_at_least(past_errors, gap)
    return text + (f"That is **{abs(gap):.1f} points {'more' if gap > 0 else 'less'}** - about "
                   f"{seconds(gap):.0f} seconds per game - so the team spends **{phrase}**. "
                   f"Only {rare:.0%} of the model's past predictions missed by this much or more.")


def forecast_sentence(team, now, forecast, low, high, zone_label, weight_this_season):
    """One team's end-of-season forecast, explained."""
    zl = zone_label.lower().replace(" %", "")
    return (f"**{team}** are at **{now:.1f}%** {zl} time so far. The forecast for the end of the "
            f"regular season is **{forecast:.1f}%**, most likely between **{low:.1f}% and {high:.1f}%** "
            f"(80% range). It leans about {1 - weight_this_season:.0%} on last season and "
            f"{weight_this_season:.0%} on this season's stats so far, because early-season numbers "
            "tend to drift back toward a team's usual level.")


def coverage(actuals, forecasts, half_width):
    """Fraction of past results that landed inside forecast +/- half_width (0-1)."""
    pairs = list(zip(actuals, forecasts))
    return sum(abs(a - f) <= half_width for a, f in pairs) / len(pairs) if pairs else 0.0


def top_drivers(coef, label, n=3):
    """The n stats with the biggest effect, as a sentence. coef: {stat: points per 1 SD}."""
    ranked = sorted(coef.items(), key=lambda kv: -abs(kv[1]))[:n]
    parts = [f"{label(f)} ({'+' if c > 0 else '-'}{abs(c):.2f})" for f, c in ranked]
    return ("The stats that move the prediction most are " + ", ".join(parts[:-1])
            + f" and {parts[-1]}. Numbers are points of zone time per one-standard-deviation change.")


GLOSSARY = {
    "Expected zone time": "What the model predicts a team's zone time should be, given its other stats "
                          "(shots, faceoffs, hits and so on). Like 'expected goals', but for zone time.",
    "Actual zone time": "What NHL EDGE puck tracking measured. This is real data, not a prediction.",
    "Forecast": "The model's estimate of where a team's zone time will finish at the end of the regular "
                "season.",
    "80% range": "The forecast's likely window: in past seasons, final values landed inside a range "
                 "this wide about 80% of the time.",
    "MAE (typical error)": "Mean absolute error: the average size of a miss, ignoring direction.",
    "RMSE": "Root mean squared error: like MAE, but big misses count more. Always at least as big as MAE.",
    "Baseline": "A simple comparison point: guess the league average for every team. A useful model "
                "must beat it.",
    "R² (out-of-sample)": "The share of team-to-team differences the model explains on seasons it never "
                          "saw. 1.0 would be perfect; 0 is no better than the baseline.",
    "Cross-validation (leave-one-season-out)": "Hide one season, train on the rest, predict the hidden "
                                               "season, and repeat for every season. It shows how the "
                                               "model does on data it hasn't seen.",
    "Ridge regression": "A straight-line style model that is kept from over-reacting to any single stat. "
                        "Good when stats overlap, as they do here.",
    "Ridge penalty (alpha)": "How strongly the model is kept cautious. Chosen automatically by "
                             "cross-validation.",
    "Coefficient": "How much the prediction changes when one stat rises by one standard deviation, "
                   "holding the others fixed.",
    "Standard deviation (SD)": "A typical distance from the average. About two-thirds of teams sit within "
                               "one SD of the league average.",
    "Correlation (r)": "How closely two stats move together, from -1 (opposite) through 0 (unrelated) to "
                       "+1 (together).",
}
