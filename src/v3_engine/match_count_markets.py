"""Walk-forward count-market estimates from published, completed match statistics."""
from collections import Counter, defaultdict

# Lines are model thresholds, not a claim that a bookmaker offers these selections.
LINES = {
    "corners": (7.5, 8.5, 9.5, 10.5, 11.5),
    "corners_first_half": (3.5, 4.5, 5.5),
    "corners_second_half": (3.5, 4.5, 5.5),
    "yellow_cards": (2.5, 3.5, 4.5, 5.5, 6.5),
    "red_cards": (0.5,),
    "shots": (19.5, 21.5, 23.5, 25.5, 27.5),
    "shots_on_target": (5.5, 6.5, 7.5, 8.5, 9.5),
    "fouls": (19.5, 21.5, 23.5, 25.5, 27.5),
}
MIN_LEAGUE_MATCHES = 30
LEAGUE_WEIGHT = 24


def observed_count(row, market):
    sides = [row.get(f"{side}_{market}", "") for side in ("home", "away")]
    if not all(isinstance(v, str) and v.isdecimal() for v in sides):
        return None
    return sum(map(int, sides))


def count_markets(fixtures, stats_by_id, completed_ids):
    """Do not train on another match from the target date, or on incomplete stats."""
    days = defaultdict(list)
    for f in fixtures:
        if all(f.get(k) for k in ("competition_id", "kickoff_date_local", "home_team", "away_team")):
            days[(f["competition_id"], f["kickoff_date_local"])].append(f)
    league_counts, team_counts = defaultdict(Counter), defaultdict(Counter)
    estimates = {}
    for (league, _), day in sorted(days.items()):
        for f in day:
            result = {}
            for market, lines in LINES.items():
                league_dist = league_counts[league, market]
                n = league_dist.total()
                if n < MIN_LEAGUE_MATCHES:
                    continue
                # Teams' previous total counts are pooled, once per team. Head-to-head
                # meetings can inform both team samples; the league prior shrinks them.
                team_dist = sum_counters(team_counts, league, market, f)
                team_n = team_dist.total()
                over = {
                    str(line): round((
                        LEAGUE_WEIGHT * (sum(v for k, v in league_dist.items() if k > line) + 0.5) / (n + 1)
                        + sum(v for k, v in team_dist.items() if k > line)
                    ) / (LEAGUE_WEIGHT + team_n), 5)
                    for line in lines
                }
                result[market] = {"over": over, "league_matches": n, "team_samples": team_n,
                                  "method": "historical_shrunk_frequency"}
            if result:
                estimates[f["match_id"]] = result
        for f in day:
            if f["match_id"] not in completed_ids:
                continue
            observed = stats_by_id.get(f["match_id"], {})
            for market in LINES:
                count = observed_count(observed, market)
                if count is None:
                    continue
                league_counts[league, market][count] += 1
                for side in ("home_team", "away_team"):
                    team_counts[league, market, f[side].casefold()][count] += 1
    return estimates


def sum_counters(team_counts, league, market, fixture):
    return (team_counts[league, market, fixture["home_team"].casefold()]
            + team_counts[league, market, fixture["away_team"].casefold()])
