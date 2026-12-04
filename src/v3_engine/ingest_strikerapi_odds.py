"""Fetch today's timestamped StrikerAPI odds without persisting raw prices in the repo.

One daily date request costs 10 free-tier credits. Only pre-kickoff captures are
written to a temporary, untracked CSV for same-run model generation.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/processed/strikerapi_odds_today.csv"
FIXTURES = ROOT / "data/processed/fixtures_2627.csv"
REPORT = ROOT / "data/reports/strikerapi_odds_import.json"
UPCOMING_WINDOW_DAYS = 4
COMPETITION_TIMEZONES = {
    "ENG-PREMIER-LEAGUE": "Europe/London", "ENG-CHAMPIONSHIP": "Europe/London",
    "GER-BUNDESLIGA": "Europe/Berlin", "GER-2-BUNDESLIGA": "Europe/Berlin",
    "ESP-LA-LIGA": "Europe/Madrid", "ITA-SERIE-A": "Europe/Rome",
    "FRA-LIGUE-1": "Europe/Paris", "NED-EREDIVISIE": "Europe/Amsterdam",
    "POR-PRIMEIRA-LIGA": "Europe/Lisbon", "TUR-SUPER-LIG": "Europe/Istanbul",
    "TUR-1-LIG": "Europe/Istanbul", "JPN-J1-LEAGUE": "Asia/Tokyo",
}
URL = "https://mcp.strikerapi.com/v1/get_odds"
FIELDS = [
    "game_id", "date_utc", "starts_at_utc", "home_team", "away_team",
    "bookmaker", "source", "captured_at_utc", "home_ml", "draw_ml", "away_ml",
    "total_line", "over_odds", "under_odds",
]


def american_decimal(value: object) -> float | None:
    try:
        odds = float(value)
    except (TypeError, ValueError):
        return None
    if odds == 0:
        return None
    return 1 + odds / 100 if odds > 0 else 1 + 100 / abs(odds)


def fair_probabilities(home: object, draw: object, away: object) -> tuple[float, float, float] | None:
    decimals = [american_decimal(value) for value in (home, draw, away)]
    if any(value is None for value in decimals):
        return None
    implied = [1 / value for value in decimals if value]
    total = sum(implied)
    if total <= 0:
        return None
    return tuple(value / total for value in implied)


def parse_response(payload: dict, now: datetime) -> list[dict]:
    games = payload.get("games", [])
    rows = []
    for game in games if isinstance(games, list) else []:
        if not isinstance(game, dict):
            continue
        starts = game.get("starts_at")
        try:
            kickoff = datetime.fromisoformat(str(starts).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        home = game.get("home") or {}
        away = game.get("away") or {}
        for book in game.get("books", []) or []:
            if not isinstance(book, dict):
                continue
            captured = book.get("captured_at")
            try:
                captured_dt = datetime.fromisoformat(str(captured).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            # Conservative cutoff: never use a line fetched at/after the kickoff.
            if captured_dt >= kickoff or captured_dt > now:
                continue
            # Do not keep the book-level data in git; this CSV stays untracked in CI.
            rows.append({
                "game_id": str(game.get("game_id") or ""),
                "date_utc": str(game.get("date") or ""),
                "starts_at_utc": kickoff.astimezone(timezone.utc).isoformat(),
                "home_team": str(home.get("name") or ""),
                "away_team": str(away.get("name") or ""),
                "bookmaker": str(book.get("provider") or ""),
                "source": str(book.get("source") or ""),
                "captured_at_utc": captured_dt.astimezone(timezone.utc).isoformat(),
                "home_ml": book.get("home_ml_close") if book.get("home_ml_close") is not None else book.get("home_ml_open"),
                "draw_ml": book.get("draw_ml_close") if book.get("draw_ml_close") is not None else book.get("draw_ml_open"),
                "away_ml": book.get("away_ml_close") if book.get("away_ml_close") is not None else book.get("away_ml_open"),
                "total_line": book.get("total_close") if book.get("total_close") is not None else book.get("total_open"),
                "over_odds": book.get("over_odds"),
                "under_odds": book.get("under_odds"),
            })
    return rows


def request_schedule(api_key: str, days: int = UPCOMING_WINDOW_DAYS) -> dict:
    body = json.dumps({"days": days, "league": "soccer"}).encode("utf-8")
    request = Request("https://mcp.strikerapi.com/v1/get_schedule", data=body, method="POST", headers={
        "x-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"StrikerAPI schedule fallback failed with HTTP {error.code}") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError(f"StrikerAPI schedule fallback failed: {error}") from error
    if not isinstance(payload, dict):
        raise RuntimeError("StrikerAPI schedule response is not a JSON object.")
    return payload


def parse_schedule(payload: dict, now: datetime) -> list[dict]:
    """Normalize pre-kickoff median lines from get_schedule as request-time snapshots."""
    rows = []
    games = payload.get("games", [])
    for game in games if isinstance(games, list) else []:
        if not isinstance(game, dict):
            continue
        try:
            kickoff = datetime.fromisoformat(str(game.get("starts_at")).replace("Z", "+00:00"))
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        kickoff = kickoff.astimezone(timezone.utc)
        if kickoff <= now:
            continue
        line = game.get("line") or {}
        if any(line.get(key) is None for key in ("home_ml", "draw_ml", "away_ml")):
            continue
        home, away = game.get("home") or {}, game.get("away") or {}
        rows.append({
            "game_id": str(game.get("game_id") or ""),
            "date_utc": str(game.get("date") or kickoff.date().isoformat()),
            "starts_at_utc": kickoff.isoformat(),
            "home_team": str(home.get("name") or ""), "away_team": str(away.get("name") or ""),
            "bookmaker": f"StrikerAPI median ({line.get('books', 0)} books)",
            "source": "get_schedule_median", "captured_at_utc": now.isoformat(),
            "home_ml": line.get("home_ml"), "draw_ml": line.get("draw_ml"),
            "away_ml": line.get("away_ml"), "total_line": line.get("total"),
            "over_odds": None, "under_odds": None,
        })
    return rows


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def fixture_kickoff_utc(row: dict[str, str]) -> datetime | None:
    raw_utc = (row.get("kickoff_utc") or "").strip()
    if raw_utc:
        try:
            return datetime.fromisoformat(raw_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            pass
    date_local = (row.get("kickoff_date_local") or "").strip()
    time_local = (row.get("kickoff_time_local") or "").strip()
    if not date_local:
        return None
    try:
        local = datetime.fromisoformat(f"{date_local}T{time_local or '00:00'}")
    except ValueError:
        return None
    zone_name = COMPETITION_TIMEZONES.get(row.get("competition_id", ""))
    if not zone_name:
        return None
    try:
        local = local.replace(tzinfo=ZoneInfo(zone_name))
    except ZoneInfoNotFoundError:
        return None
    return local.astimezone(timezone.utc)


def upcoming_odds_date(now: datetime) -> tuple[str | None, int]:
    """Select the nearest fixture UTC date covered by StrikerAPI's four-day window."""
    if not FIXTURES.exists():
        return None, 0
    with FIXTURES.open(encoding="utf-8-sig", newline="") as handle:
        fixtures = list(csv.DictReader(handle))
    latest = now + timedelta(days=UPCOMING_WINDOW_DAYS)
    eligible = []
    for row in fixtures:
        if (row.get("match_status") or "").strip().casefold() not in {"scheduled", "upcoming", "not_started"}:
            continue
        kickoff = fixture_kickoff_utc(row)
        if kickoff is None or kickoff < now or kickoff > latest:
            continue
        eligible.append(kickoff)
    if not eligible:
        return None, 0
    nearest = min(eligible).date().isoformat()
    return nearest, sum(value.date().isoformat() == nearest for value in eligible)


def request_odds(api_key: str, date_utc: str) -> dict:
    body = json.dumps({"date": date_utc, "league": "soccer"}).encode("utf-8")
    request = Request(URL, data=body, method="POST", headers={
        "x-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"StrikerAPI odds request failed with HTTP {error.code}") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError(f"StrikerAPI odds request failed: {error}") from error
    if not isinstance(payload, dict):
        raise RuntimeError("StrikerAPI odds response is not a JSON object.")
    return payload


def run(api_key: str | None = None, now: datetime | None = None, force: bool = False) -> dict:
    key = api_key or os.getenv("STRIKERAPI_API_KEY", "")
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    request_date_utc = now.date().isoformat()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    if not key:
        report = {
            "provider": "StrikerAPI", "status": "skipped_no_api_key",
            "request_date_utc": request_date_utc,
            "note": "Set the STRIKERAPI_API_KEY Actions secret to enable this free-tier source.",
        }
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        write_csv(OUT, [])
        return report

    date_utc, eligible_fixture_count = upcoming_odds_date(now)
    if not date_utc:
        report = {
            "provider": "StrikerAPI", "status": "skipped_no_fixture_in_odds_window",
            "request_date_utc": request_date_utc, "retrieved_at_utc": now.isoformat(),
            "upcoming_window_days": UPCOMING_WINDOW_DAYS, "eligible_fixture_count": 0,
            "note": "No scheduled Open-Matchday fixture falls inside the provider's upcoming odds window; no credits were spent.",
        }
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        write_csv(OUT, [])
        return report

    previous = {}
    if REPORT.exists():
        try:
            previous = json.loads(REPORT.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = {}
    if not force and previous.get("request_date_utc") == request_date_utc and previous.get("request_made"):
        if not previous.get("pre_kickoff_book_rows") and not previous.get("schedule_fallback_requested"):
            schedule_payload = request_schedule(key)
            schedule_rows = parse_schedule(schedule_payload, now)
            write_csv(OUT, schedule_rows)
            schedule_games = schedule_payload.get("games", [])
            report = {
                **previous,
                "market_coverage_status": "available_from_schedule_fallback" if schedule_rows else "no_pre_kickoff_odds",
                "schedule_fallback_requested": True,
                "schedule_fallback_games_returned": len(schedule_games) if isinstance(schedule_games, list) else 0,
                "schedule_fallback_pre_kickoff_rows": len(schedule_rows),
                "credits_spent_by_fallback": 2,
                "current_pre_kickoff_rows": len(schedule_rows),
                "note": "The daily odds request was already used; one free-tier schedule fallback was used to check for pre-kickoff median prices.",
            }
            REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            return report
        report = {
            **previous, "status": "skipped_already_fetched_today",
            "note": "The daily request and any eligible schedule fallback were already used in this UTC day; no credits were spent on a retry.",
        }
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        write_csv(OUT, [])
        return report

    payload = request_odds(key, date_utc)
    rows = parse_response(payload, now)
    games = payload.get("games", [])
    schedule_rows, schedule_games_count, schedule_requested = [], 0, False
    if not rows:
        schedule_payload = request_schedule(key)
        schedule_games = schedule_payload.get("games", [])
        schedule_games_count = len(schedule_games) if isinstance(schedule_games, list) else 0
        schedule_rows = parse_schedule(schedule_payload, now)
        schedule_requested = True
        if schedule_rows:
            rows = schedule_rows
    write_csv(OUT, rows)
    report = {
        "provider": "StrikerAPI", "status": "success", "request_date_utc": request_date_utc,
        "date_utc": date_utc, "retrieved_at_utc": now.isoformat(),
        "eligible_fixture_count_for_query_date": eligible_fixture_count,
        "upcoming_window_days": UPCOMING_WINDOW_DAYS,
        "games_returned": len(games) if isinstance(games, list) else 0,
        "pre_kickoff_book_rows": len(parse_response(payload, now)),
        "games_with_pre_kickoff_odds": len({r["game_id"] for r in rows}),
        "market_coverage_status": "available_from_daily_feed" if not schedule_requested and rows else ("available_from_schedule_fallback" if schedule_rows else "no_pre_kickoff_odds"),
        "schedule_fallback_requested": schedule_requested,
        "schedule_fallback_games_returned": schedule_games_count,
        "schedule_fallback_pre_kickoff_rows": len(schedule_rows),
        "request_made": True, "credits_per_daily_request": 10,
        "credits_spent_by_fallback": 2 if schedule_requested else 0,
        "free_monthly_credit_allowance": 500,
        "storage_policy": "Raw book prices are not committed; only derived per-match forecasts and aggregate coverage reports are stored.",
        "limitations": ["Coverage depends on the provider's supported leagues and same-day odds availability.",
                        "Historical source captures are not backfilled by this daily sync."],
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--force", action="store_true", help="Fetch again even if today's data was already fetched.")
    args = parser.parse_args()
    print(json.dumps(run(args.api_key, force=args.force), indent=2))


if __name__ == "__main__":
    main()
