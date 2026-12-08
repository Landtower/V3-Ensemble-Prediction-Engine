"""Optional free PitchAPI enrichment sync for player form and matchday lineups.

Set PITCHAPI_API_KEY to enable. The API's free tier provides 15,000 requests/day.
This importer preserves response envelopes under data/raw and normalized rows under
data/processed. It never treats unconfirmed predicted lineups as confirmed.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "config" / "data_sources.json"
FIXTURES = ROOT / "data" / "processed" / "fixtures_2627.csv"
RAW = ROOT / "data" / "raw" / "pitchapi" / "current"
PLAYER_ROWS = ROOT / "data" / "processed" / "pitchapi_player_match_stats.csv"
LINEUP_ROWS = ROOT / "data" / "processed" / "pitchapi_lineups.csv"
REPORT = ROOT / "data" / "reports" / "pitchapi_import.json"
BASE_URL = "https://api.pitchapi.dev/v1"
LEAGUES = {
    "ENG-PREMIER-LEAGUE": ("England", ("Premier League",)),
    "ENG-CHAMPIONSHIP": ("England", ("Championship", "EFL Championship")),
    "GER-BUNDESLIGA": ("Germany", ("Bundesliga",)),
    "GER-2-BUNDESLIGA": ("Germany", ("2. Bundesliga",)),
    "ESP-LA-LIGA": ("Spain", ("LaLiga", "La Liga")),
    "ITA-SERIE-A": ("Italy", ("Serie A",)),
    "FRA-LIGUE-1": ("France", ("Ligue 1",)),
    "NED-EREDIVISIE": ("Netherlands", ("Eredivisie", "Dutch Eredivisie")),
    "POR-PRIMEIRA-LIGA": ("Portugal", ("Liga Portugal", "Liga Portugal Betclic", "Primeira Liga")),
    "TUR-SUPER-LIG": ("Türkiye", ("Super Lig", "Süper Lig")),
    "TUR-1-LIG": ("Türkiye", ("1. Lig Türkiye", "1. Lig", "TFF 1. Lig", "Trendyol 1. Lig")),
    "JPN-J1-LEAGUE": ("Japan", ("J. League", "J League", "J1 League")),
}
PLAYER_FIELDS = [
    "competition_id", "season", "match_id", "match_date_utc", "kickoff_utc",
    "home_team", "away_team", "home_team_id", "away_team_id", "team_id",
    "player_id", "player_name", "minutes", "rating", "xg", "xa", "goals",
    "assists", "source_url", "retrieved_at_utc",
]
LINEUP_FIELDS = [
    "competition_id", "season", "match_id", "match_date_utc", "kickoff_utc",
    "home_team", "away_team", "team_id", "side", "confirmed", "lineup_type",
    "formation", "player_id", "player_name", "is_starting", "position_id",
    "retrieved_at_utc", "source_url",
]


def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())


COUNTRY_ALIASES = {
    "england": {"gb", "gbr", "uk", "eng", "england", "united kingdom", "great britain"},
    "germany": {"de", "deu", "ger", "germany"}, "spain": {"es", "esp", "spain"},
    "italy": {"it", "ita", "italy"}, "france": {"fr", "fra", "france"},
    "netherlands": {"nl", "nld", "ned", "netherlands", "holland"}, "portugal": {"pt", "prt", "por", "portugal"},
    "turkiye": {"tr", "tur", "turkey", "türkiye"}, "japan": {"jp", "jpn", "japan"},
}


def league_name_matches(league: dict, names: tuple[str, ...]) -> bool:
    return normalize(league.get("name")) in {normalize(name) for name in names}


def matching_leagues(catalogue: list[dict], country: str, names: tuple[str, ...]) -> list[dict]:
    """Prefer country-qualified matches; use a unique exact name if metadata is absent/inconsistent."""
    named = [league for league in catalogue if isinstance(league, dict) and league_name_matches(league, names)]
    qualified = [league for league in named if league_country_matches(league, country)]
    if qualified:
        return qualified
    return named if len(named) == 1 else []


def league_country_matches(league: dict, country: str) -> bool:
    """PitchAPI's catalogue uses country_code (ISO codes), not the country names."""
    raw = league.get("country_code") or league.get("country") or ""
    if isinstance(raw, dict):
        raw = raw.get("code") or raw.get("name") or raw.get("label") or ""
    accepted = COUNTRY_ALIASES.get(normalize(country), {normalize(country)})
    return normalize(raw) in {normalize(value) for value in accepted}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def unwrap(payload: dict, key: str | None = None):
    data = payload.get("data", payload)
    if key and isinstance(data, dict):
        return data.get(key, [])
    return data


def get_json(path: str, api_key: str, params: dict | None = None) -> dict:
    query = "?" + urlencode(params) if params else ""
    url = f"{BASE_URL}{path}{query}"
    request = Request(url, headers={"X-API-KEY": api_key, "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            if error.code == 404:
                return {}
            if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                body = error.read().decode("utf-8", errors="replace")
                try:
                    detail = json.loads(body).get("error", {})
                except (json.JSONDecodeError, AttributeError):
                    detail = {}
                code = str(detail.get("code") or "UNKNOWN")
                message = str(detail.get("message") or body[:240] or error.reason)
                raise RuntimeError(
                    f"PitchAPI request failed with HTTP {error.code} ({code}) at {path}: {message}"
                ) from error
            retry_after = error.headers.get("Retry-After", "")
            delay = float(retry_after) if retry_after.isdigit() else 2 ** attempt
            time.sleep(min(delay, 30))
        except (URLError, TimeoutError) as error:
            if attempt == 3:
                raise RuntimeError(f"PitchAPI request failed: {path}: {error}") from error
            time.sleep(2 ** attempt)
    raise RuntimeError(f"PitchAPI request failed after retries: {path}")


def scalar_stats(player_row: dict) -> dict[str, float | int | None]:
    """Normalize PitchAPI's raw stat object, while accepting older grouped responses."""
    wanted = {
        "minutes": {"minutes", "minutes played", "minutes_played"}, "rating": {"rating"},
        "xg": {"xg", "expected goals", "expected_goals"},
        "xa": {"xa", "expected assists", "expected_assists"},
        "goals": {"goals"}, "assists": {"assists"},
    }
    values: dict[str, float | int | None] = {name: None for name in wanted}

    def assign(key: object, value: object) -> None:
        key_normalized = normalize(key)
        output = next((name for name, aliases in wanted.items()
                       if key_normalized in {normalize(alias) for alias in aliases}), None)
        if isinstance(value, dict):
            value = value.get("value")
        if output is None or value is None or isinstance(value, (dict, list, bool)):
            return
        try:
            number = float(value)
            if not math.isfinite(number) or number < 0:
                return
            if output in ("minutes", "goals", "assists") and not number.is_integer():
                return
            values[output] = int(number) if output in ("minutes", "goals", "assists") else number
        except (TypeError, ValueError):
            return

    def visit(node: object, label: str = "") -> None:
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if "items" in node or "stats" in node:
                for child in ("items", "stats"):
                    if child in node:
                        visit(node[child])
            elif "stat" in node or "value" in node:
                value = node.get("value")
                assign(node.get("key") or label, node.get("stat") if value is None else value)
            else:
                for key, item in node.items():
                    visit(item, key)
        else:
            assign(label, node)

    visit(player_row.get("stats", {}))
    return values

def player_rows(payload: dict, match: dict, competition_id: str, season: str,
                retrieved_at: str) -> list[dict]:
    data = unwrap(payload)
    if isinstance(data, dict):
        data = data.get("players", [])
    if not isinstance(data, list):
        return []
    home = match.get("home_team") or match.get("home") or {}
    away = match.get("away_team") or match.get("away") or {}
    home_id, away_id = str(home.get("id") or home.get("team_id") or ""), str(away.get("id") or away.get("team_id") or "")
    rows = []
    for item in data:
        if not isinstance(item, dict):
            continue
        player = item.get("player") or {}
        team = item.get("team") or {}
        team_id = str(item.get("team_id") or team.get("id") or team.get("team_id") or "")
        p_id = str(player.get("id") or item.get("player_id") or "")
        if not p_id or not team_id:
            continue
        row = {
            "competition_id": competition_id, "season": season,
            "match_id": str(match.get("id") or match.get("match_id") or ""),
            "match_date_utc": str(match.get("date") or match.get("starts_at") or "")[:10],
            "kickoff_utc": str(match.get("starts_at") or match.get("time_utc") or ""),
            "home_team": str(home.get("name") or ""), "away_team": str(away.get("name") or ""),
            "home_team_id": home_id, "away_team_id": away_id, "team_id": team_id,
            "player_id": p_id, "player_name": str(player.get("name") or item.get("name") or ""),
            "source_url": f"{BASE_URL}/matches/{match.get('id')}/players",
            "retrieved_at_utc": retrieved_at,
        }
        row.update(scalar_stats(item))
        rows.append(row)
    return rows


def lineup_rows(payload: dict, match: dict, competition_id: str, season: str,
                retrieved_at: str) -> list[dict]:
    data = unwrap(payload)
    if not isinstance(data, dict):
        return []
    home = match.get("home_team") or match.get("home") or {}
    away = match.get("away_team") or match.get("away") or {}
    rows = []
    for side, team in (("home", home), ("away", away)):
        lineup = data.get(side) or {}
        confirmed = bool(lineup.get("confirmed", False))
        starters = lineup.get("starters", lineup.get("starting_xi", [])) or []
        bench = lineup.get("subs", lineup.get("bench", lineup.get("substitutes", []))) or []
        for is_starting, squad in ((True, starters), (False, bench)):
            for player in squad:
                p_id = str(player.get("player_id") or player.get("id") or "")
                if not p_id:
                    continue
                rows.append({
                    "competition_id": competition_id, "season": season,
                    "match_id": str(match.get("id") or match.get("match_id") or ""),
                    "match_date_utc": str(match.get("date") or match.get("starts_at") or "")[:10],
                    "kickoff_utc": str(match.get("starts_at") or match.get("time_utc") or ""),
                    "home_team": str(home.get("name") or ""), "away_team": str(away.get("name") or ""),
                    "team_id": str(team.get("id") or team.get("team_id") or ""),
                    "side": side, "confirmed": str(confirmed).lower(),
                    "lineup_type": str(lineup.get("lineup_type") or ""),
                    "formation": str(lineup.get("formation") or ""),
                    "player_id": p_id, "player_name": str(player.get("name") or ""),
                    "is_starting": str(is_starting).lower(),
                    "position_id": player.get("position_id"),
                    "retrieved_at_utc": retrieved_at,
                    "source_url": f"{BASE_URL}/matches/{match.get('id')}/lineups",
                })
    return rows


def latest_seasons(values: list[object], limit: int = 2) -> tuple[str, ...]:
    """Return the newest catalogue seasons; catalogue order is not guaranteed."""
    seasons = {str(value) for value in values if value}
    return tuple(sorted(
        seasons,
        key=lambda value: max((int(year) for year in re.findall(r"\d{4}", value)), default=0),
    )[-limit:])


def match_datetime(match: dict) -> datetime | None:
    for key in ("starts_at", "time_utc", "date"):
        value = match.get(key)
        if not value:
            continue
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def completed_match(match: dict, now: datetime) -> bool:
    status = str(match.get("status") or "").casefold().replace("-", "_").replace(" ", "_")
    if status in {"postponed", "cancelled", "canceled", "abandoned", "not_started", "scheduled", "upcoming"}:
        return False
    score_home = match.get("score_home")
    score_away = match.get("score_away")
    if score_home is None and score_away is None:
        score = match.get("score")
        if isinstance(score, dict):
            score_home = score.get("home")
            score_away = score.get("away")
    if score_home is not None and score_away is not None:
        return True
    kickoff = match_datetime(match)
    return kickoff is not None and kickoff < now and status not in {"live", "in_play", "half_time"}


def lineup_in_window(
    match: dict, now: datetime, days: int = 4, hours: int | None = None
) -> bool:
    status = str(match.get("status") or "").casefold().replace("-", "_").replace(" ", "_")
    if status not in {"not_started", "scheduled", "upcoming"}:
        return False
    kickoff = match_datetime(match)
    horizon = timedelta(hours=hours) if hours is not None else timedelta(days=days)
    return kickoff is not None and now <= kickoff <= now + horizon


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except json.JSONDecodeError:
                continue
    return rows


def append_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = read_jsonl(path)
    seen = {(str(row.get("match_id")), str(row.get("retrieved_at_utc"))) for row in existing}
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            key = (str(row.get("match_id")), str(row.get("retrieved_at_utc")))
            if key in seen:
                continue
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            seen.add(key)


def reprocess_cached_player_stats(rows: list[dict], records: list[dict]) -> tuple[list[dict], dict]:
    """Fill blanks using only the matching source observation, without recoding its date."""
    index = {}
    for record in records:
        prefix = tuple(record.get(key) for key in ("competition_id", "match_id", "retrieved_at_utc"))
        if not all(prefix):
            continue
        payload = record.get("payload")
        data = unwrap(payload) if isinstance(payload, dict) else None
        if isinstance(data, dict):
            data = data.get("players")
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict):
                continue
            player, team = item.get("player") or {}, item.get("team") or {}
            if not isinstance(player, dict) or not isinstance(team, dict):
                continue
            player_id = str(player.get("id") or item.get("player_id") or "")
            team_id = str(item.get("team_id") or team.get("id") or team.get("team_id") or "")
            if player_id and team_id:
                key = prefix + (team_id, player_id)
                if key in index:
                    index[key] = None  # an ambiguous source must not fill any blanks
                else:
                    index[key] = scalar_stats(item)
    repaired, recovered, matches = [], {}, {}
    for old in rows:
        row = dict(old)
        key = tuple(row.get(k) for k in ("competition_id", "match_id", "retrieved_at_utc", "team_id", "player_id"))
        normalized = index.get(key)
        if normalized:
            for field, value in normalized.items():
                if value is None or (row.get(field) is not None and str(row[field]).strip() != ""):
                    continue
                row[field] = value
                recovered[field] = recovered.get(field, 0) + 1
                if field == "xg":
                    matches.setdefault(row["competition_id"], set()).add(row["match_id"])
        repaired.append(row)
    report = {"rows_preserved": len(repaired), "recovered_values": recovered,
              "xg_matches_recovered": {comp: len(ids) for comp, ids in sorted(matches.items())},
              "source": "saved post-match PitchAPI payloads; exact original observation time",
              "api_requests": 0}
    return repaired, report


def rebuild_local_player_cache() -> dict:
    raw = read_jsonl(RAW / "player_stats.jsonl")
    current = read_csv(PLAYER_ROWS)
    if not raw or not current:
        raise RuntimeError("Existing PitchAPI raw and normalized player caches are required.")
    rows, report = reprocess_cached_player_stats(current, raw)
    if report["recovered_values"]:
        write_csv(PLAYER_ROWS, PLAYER_FIELDS, rows)
    return report


def run(api_key: str | None = None, lineup_window_hours: int | None = None) -> dict:
    key = api_key or os.getenv("PITCHAPI_API_KEY", "")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    if not key:
        report = {
            "provider": "PitchAPI", "status": "skipped_no_api_key",
            "note": "Set the PITCHAPI_API_KEY GitHub Actions secret to enable this optional free-source sync.",
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report))
        return report

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    registry = {row["id"]: row for row in manifest["competitions"]}
    catalogue = unwrap(get_json("/leagues", key), "leagues")
    if not isinstance(catalogue, list):
        raise RuntimeError("PitchAPI /leagues response has no data.leagues array.")
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat()
    cached_players = read_csv(PLAYER_ROWS)
    cached_player_match_ids = {str(row.get("match_id")) for row in cached_players if row.get("match_id")}
    cached_raw_players = read_jsonl(RAW / "player_stats.jsonl")
    cached_player_match_ids.update(str(row.get("match_id")) for row in cached_raw_players if row.get("match_id"))
    players, lineups, raw_players, raw_lineups = [], [], [], []
    league_report = {}
    for competition_id, (country, names) in LEAGUES.items():
        if competition_id not in registry:
            continue
        candidates = matching_leagues(catalogue, country, names)
        if len(candidates) != 1:
            league_report[competition_id] = {
                "status": "ambiguous_or_missing_provider_league",
                "candidate_count": len(candidates),
            }
            continue
        league_id = str(candidates[0].get("id") or "")
        available_seasons = candidates[0].get("seasons") or []
        if isinstance(available_seasons, list) and available_seasons:
            seasons = latest_seasons(available_seasons)
        else:
            seasons = ("2025", "2026") if competition_id == "JPN-J1-LEAGUE" else ("2025/2026", "2026/2027")
        matches_by_id = {}
        for season in seasons:
            payload = get_json(f"/leagues/{league_id}/matches", key, {"season": season, "status": "all"})
            matches = unwrap(payload, "matches")
            if isinstance(matches, list):
                for match in matches:
                    match_id = str(match.get("id") or match.get("match_id") or "")
                    if match_id:
                        matches_by_id[match_id] = (match, season)

        all_matches = list(matches_by_id.values())
        completed = [(match, season) for match, season in all_matches if completed_match(match, now_dt)]
        completed.sort(key=lambda item: match_datetime(item[0]) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        candidates_for_stats = completed[:12]
        uncached = [(match, season) for match, season in candidates_for_stats
                    if str(match.get("id") or match.get("match_id")) not in cached_player_match_ids]
        upcoming = [
            (match, season) for match, season in all_matches
            if lineup_in_window(match, now_dt, hours=lineup_window_hours)
        ]
        for match, season in uncached:
            match_id = str(match.get("id") or match.get("match_id"))
            response = get_json(f"/matches/{match_id}/players", key)
            raw_players.append({
                "competition_id": competition_id, "season": season, "match_id": match_id,
                "retrieved_at_utc": now, "payload": response,
            })
            players.extend(player_rows(response, match, competition_id, season, now))
        for match, season in upcoming:
            match_id = str(match.get("id") or match.get("match_id"))
            response = get_json(f"/matches/{match_id}/lineups", key)
            raw_lineups.append({
                "competition_id": competition_id, "season": season, "match_id": match_id,
                "retrieved_at_utc": now, "payload": response,
            })
            lineups.extend(lineup_rows(response, match, competition_id, season, now))
        league_report[competition_id] = {
            "status": "ok", "provider_league_id": league_id,
            "matches_seen": len(all_matches), "completed_matches_candidates": len(completed),
            "player_matches_selected": len(candidates_for_stats),
            "player_matches_requested": len(uncached), "cached_player_matches": len(candidates_for_stats) - len(uncached),
            "lineup_matches_in_window": len(upcoming),
            "lineup_window_hours": lineup_window_hours,
        }

    merged_players = {}
    for row in cached_players + players:
        key_row = (str(row.get("competition_id")), str(row.get("match_id")), str(row.get("player_id")))
        if key_row[1] and key_row[2]:
            merged_players[key_row] = row
    write_csv(PLAYER_ROWS, PLAYER_FIELDS, list(merged_players.values()))
    refreshed_match_ids = {str(row.get("match_id")) for row in raw_lineups}
    cached_lineups = read_csv(LINEUP_ROWS)
    protected_match_ids = {
        str(row.get("match_id")) for row in cached_lineups
        if str(row.get("match_id")) and row.get("confirmed", "").casefold() == "true"
    }
    merged_lineups = [
        row for row in cached_lineups
        if str(row.get("match_id")) not in refreshed_match_ids
        or str(row.get("match_id")) in protected_match_ids
    ] + [
        row for row in lineups
        if str(row.get("match_id")) not in protected_match_ids
    ]
    write_csv(LINEUP_ROWS, LINEUP_FIELDS, merged_lineups)
    append_jsonl(RAW / "player_stats.jsonl", raw_players)
    append_jsonl(RAW / "lineups.jsonl", raw_lineups)
    report = {
        "provider": "PitchAPI", "status": "success", "retrieved_at_utc": now,
        "free_plan_request_limit_per_day": 15000,
        "catalogue_leagues_seen": len(catalogue),
        "competitions_matched": sum(item.get("status") == "ok" for item in league_report.values()),
        "competitions_unmatched": sum(item.get("status") != "ok" for item in league_report.values()),
        "player_stat_rows_new": len(players), "player_stat_rows_total": len(merged_players),
        "lineup_window_hours": lineup_window_hours,
        "lineup_player_rows": len(merged_lineups),
        "lineups_confirmed": sum(row["confirmed"] == "true" for row in merged_lineups),
        "lineups_unconfirmed": sum(row["confirmed"] == "false" for row in merged_lineups),
        "competitions": league_report,
        "limits": [
            "At most 12 recent completed matches per competition are considered; already cached match data is not requested again.",
            "Daily mode refreshes scheduled fixtures in the next four days; near-kickoff mode refreshes only its requested hours. Confirmed cached lineups are preserved.",
            "Historical player stats are post-match measurements and are eligible only for later kickoff dates.",
            "Only lineups marked confirmed=true may be treated as confirmed; retrieval time is recorded.",
            "This importer does not add odds; a separate odds source is still needed.",
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-key", default=None, help="Prefer PITCHAPI_API_KEY environment variable.")
    parser.add_argument("--lineup-window-hours", type=int, default=None)
    parser.add_argument("--reprocess-cached-player-stats", action="store_true",
                        help="Repair processed historical rows from saved responses without calling PitchAPI.")
    args = parser.parse_args()
    if args.reprocess_cached_player_stats:
        print(json.dumps(rebuild_local_player_cache(), indent=2))
    else:
        run(args.api_key, args.lineup_window_hours)


if __name__ == "__main__":
    main()
