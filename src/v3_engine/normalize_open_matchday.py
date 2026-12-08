"""Normalize the pinned Open-Matchday snapshot into leakage-aware project tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "config" / "data_sources.json"
LEAGUES = ROOT / "config" / "leagues.json"
DEFAULT_INPUT = ROOT / "data" / "raw" / "open_matchday" / "current"
DEFAULT_OUTPUT = ROOT / "data" / "processed"

FIXTURE_FIELDS = [
    "match_id",
    "source_match_id",
    "competition_id",
    "season",
    "kickoff_date_local",
    "kickoff_time_local",
    "kickoff_utc",
    "home_team_id",
    "home_team",
    "away_team_id",
    "away_team",
    "match_status",
    "match_type",
    "source",
    "source_url",
    "retrieved_at_utc",
]
STAT_FIELDS = [
    "match_id", "competition_id", "match_date_local", "home_team", "away_team",
    "home_shots", "away_shots", "home_shots_on_target", "away_shots_on_target",
    "home_fouls", "away_fouls", "home_corners", "away_corners",
    "home_corners_first_half", "away_corners_first_half",
    "home_corners_second_half", "away_corners_second_half",
    "home_yellow_cards", "away_yellow_cards", "home_red_cards", "away_red_cards",
    "feature_timing", "source", "source_url", "retrieved_at_utc",
]
RESULT_FIELDS = [
    "match_id",
    "home_goals",
    "away_goals",
    "half_time_home_goals",
    "half_time_away_goals",
    "result_status",
    "source",
    "source_url",
    "retrieved_at_utc",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def normalized_team(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def make_match_id(competition_id: str, season: str, row: dict[str, str]) -> str:
    parts = (
        competition_id,
        season,
        row["date"].strip(),
        normalized_team(row["home"]),
        normalized_team(row["away"]),
    )
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:20]
    return f"om-{digest}"


def score_or_blank(value: str | None) -> str:
    if value is None or not value.strip():
        return ""
    score = int(value)
    if score < 0:
        raise ValueError(f"Negative score is invalid: {value}")
    return str(score)


def stat_or_blank(value: str | None) -> str:
    """Validate an optional non-negative integer match statistic."""
    if value is None or not value.strip():
        return ""
    number = int(value)
    if number < 0:
        raise ValueError(f"Negative match statistic is invalid: {value}")
    return str(number)


def normalize(
    input_dir: Path = DEFAULT_INPUT,
    output_dir: Path = DEFAULT_OUTPUT,
) -> dict[str, int]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    league_config = json.loads(LEAGUES.read_text(encoding="utf-8"))
    season = league_config["season"]
    sync_report_path = input_dir / "sync_report.json"
    sync_report = (
        json.loads(sync_report_path.read_text(encoding="utf-8"))
        if sync_report_path.exists()
        else {}
    )
    retrieved_at = sync_report.get("retrieved_at_utc", "")
    upstream_commit = sync_report.get("upstream_commit")
    raw_base = manifest["raw_base_url"].rstrip("/")
    raw_base = f"{raw_base}/{upstream_commit}" if upstream_commit else f"{raw_base}/master"

    fixtures_by_key: dict[tuple[str, str, str, str], dict[str, str]] = {}
    results_by_key: dict[tuple[str, str, str, str], dict[str, str]] = {}
    stats_by_key: dict[tuple[str, str, str, str], dict[str, str]] = {}

    def key_for(competition_id: str, row: dict[str, str]) -> tuple[str, str, str, str]:
        return (
            competition_id,
            row["date"].strip(),
            normalized_team(row["home"]),
            normalized_team(row["away"]),
        )

    def eligible(competition: dict, row: dict[str, str]) -> bool:
        rounds = competition.get("league_phase_rounds")
        if rounds is None:
            return True
        # Cup knockout results may include extra time or penalties. Only the
        # verified numeric league-stage matchday export is eligible for 90-min models.
        matchday = (row.get("gw") or "").strip()
        return matchday.isascii() and matchday.isdecimal() and 1 <= int(matchday) <= rounds

    def add_fixture(competition: dict, row: dict[str, str], source_url: str) -> None:
        comp_id = competition["id"]
        key = key_for(comp_id, row)
        if key in fixtures_by_key:
            raise ValueError(f"Duplicate fixture match key: {key}")
        fixtures_by_key[key] = {
            "match_id": make_match_id(comp_id, season, row),
            "source_match_id": "",
            "competition_id": comp_id,
            "season": season,
            "kickoff_date_local": row["date"].strip(),
            "kickoff_time_local": row.get("time", "").strip(),
            # The source does not provide a trustworthy UTC offset for each kickoff.
            "kickoff_utc": "",
            "home_team_id": "",
            "home_team": row["home"].strip(),
            "away_team_id": "",
            "away_team": row["away"].strip(),
            "match_status": "scheduled",
            "match_type": "cup_league_phase" if competition.get("league_phase_rounds") else "league",
            "source": "open-matchday",
            "source_url": source_url,
            "retrieved_at_utc": retrieved_at,
        }

    for competition in manifest["competitions"]:
        folder = input_dir / competition["folder"]
        fixture_name = "fixtures_2627.csv"
        result_name = "results_2627.csv"
        fixture_path = folder / fixture_name
        result_path = folder / result_name
        if not fixture_path.exists() or not result_path.exists():
            raise FileNotFoundError(
                f"Required source files missing for {competition['id']}"
            )

        fixture_url = f"{raw_base}/{competition['folder']}/{fixture_name}"
        result_url = f"{raw_base}/{competition['folder']}/{result_name}"
        for row in read_csv(fixture_path):
            if eligible(competition, row):
                add_fixture(competition, row, fixture_url)

        seen_results: set[tuple[str, str, str, str]] = set()
        for row in read_csv(result_path):
            if not eligible(competition, row):
                continue
            key = key_for(competition["id"], row)
            if key in seen_results:
                raise ValueError(f"Duplicate result match key: {key}")
            seen_results.add(key)

            home_goals = score_or_blank(row.get("ft_home"))
            away_goals = score_or_blank(row.get("ft_away"))
            if not home_goals or not away_goals:
                continue

            if key not in fixtures_by_key:
                add_fixture(competition, row, result_url)
            fixtures_by_key[key]["match_status"] = "completed"
            results_by_key[key] = {
                "match_id": fixtures_by_key[key]["match_id"],
                "home_goals": home_goals,
                "away_goals": away_goals,
                "half_time_home_goals": score_or_blank(row.get("ht_home")),
                "half_time_away_goals": score_or_blank(row.get("ht_away")),
                "result_status": "final",
                "source": "open-matchday",
                "source_url": result_url,
                "retrieved_at_utc": retrieved_at,
            }
            stats_by_key[key] = {
                "match_id": fixtures_by_key[key]["match_id"],
                "competition_id": competition["id"],
                "match_date_local": row["date"].strip(),
                "home_team": row["home"].strip(),
                "away_team": row["away"].strip(),
                "home_shots": stat_or_blank(row.get("home_shots")),
                "away_shots": stat_or_blank(row.get("away_shots")),
                "home_shots_on_target": stat_or_blank(row.get("home_target")),
                "away_shots_on_target": stat_or_blank(row.get("away_target")),
                "home_fouls": stat_or_blank(row.get("home_fouls")),
                "away_fouls": stat_or_blank(row.get("away_fouls")),
                "home_corners": stat_or_blank(row.get("home_corners")),
                "away_corners": stat_or_blank(row.get("away_corners")),
                "home_corners_first_half": stat_or_blank(row.get("home_corners_1h")),
                "away_corners_first_half": stat_or_blank(row.get("away_corners_1h")),
                "home_corners_second_half": stat_or_blank(row.get("home_corners_2h")),
                "away_corners_second_half": stat_or_blank(row.get("away_corners_2h")),
                "home_yellow_cards": stat_or_blank(row.get("home_yellow")),
                "away_yellow_cards": stat_or_blank(row.get("away_yellow")),
                "home_red_cards": stat_or_blank(row.get("home_red")),
                "away_red_cards": stat_or_blank(row.get("away_red")),
                "feature_timing": "post_match_only",
                "source": "open-matchday",
                "source_url": result_url,
                "retrieved_at_utc": retrieved_at,
            }

    output_dir.mkdir(parents=True, exist_ok=True)
    fixture_rows = sorted(
        fixtures_by_key.values(),
        key=lambda row: (
            row["competition_id"],
            row["kickoff_date_local"],
            row["kickoff_time_local"],
            row["match_id"],
        ),
    )
    result_rows = sorted(
        results_by_key.values(),
        key=lambda row: row["match_id"],
    )
    for filename, fields, rows in (
        ("fixtures_2627.csv", FIXTURE_FIELDS, fixture_rows),
        ("results_2627.csv", RESULT_FIELDS, result_rows),
        ("team_match_stats_2627.csv", STAT_FIELDS, sorted(stats_by_key.values(), key=lambda row: row["match_id"])),
    ):
        with (output_dir / filename).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    return {
        "fixture_count": len(fixture_rows),
        "result_count": len(result_rows),
        "result_only_matches": sum(
            row["source_url"].endswith("results_2627.csv")
            for row in fixture_rows
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(normalize(args.input_dir, args.output_dir), indent=2))


if __name__ == "__main__":
    main()
