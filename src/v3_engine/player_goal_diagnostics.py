"""Audit the coverage and match linkage of historical goal-scorer events.

This is a data-quality report only. Goal scorers are post-match events and are not
used as pre-match player availability or lineup features.
"""
from __future__ import annotations

import csv
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/open_matchday/current"
FIXTURES = ROOT / "data/processed/fixtures_2627.csv"
MANIFEST = ROOT / "config/data_sources.json"
REPORT = ROOT / "data/reports/player_goal_scorer_coverage_2627.csv"


def key(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join("".join(c.casefold() if c.isalnum() else " " for c in text).split())


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def match_key(competition: str, day: str, home: str, away: str) -> tuple[str, str, str, str]:
    return competition, day[:10], key(home), key(away)


def run(report_path: Path = REPORT) -> list[dict[str, str]]:
    source = json.loads(MANIFEST.read_text(encoding="utf-8"))
    fixtures = read_csv(FIXTURES)
    fixture_keys = {
        match_key(r["competition_id"], r["kickoff_date_local"], r["home_team"], r["away_team"])
        for r in fixtures
    }
    output = []
    for competition in source["competitions"]:
        comp_id, folder = competition["id"], competition["folder"]
        path = RAW / folder / f"goals_{source['season_code']}.csv"
        if not path.exists():
            output.append({
                "competition_id": comp_id, "events": "0", "scorer_names": "0",
                "unmatched_events": "0", "scorer_name_coverage": "",
                "status": "no_goal_event_file",
                "interpretation": "No player model input is available for this competition.",
            })
            continue
        events = read_csv(path)
        scorer_count = 0
        unmatched = 0
        for event in events:
            scorer = (event.get("scorer") or "").strip()
            scorer_count += bool(scorer)
            if match_key(comp_id, event.get("date", ""), event.get("home", ""),
                         event.get("away", "")) not in fixture_keys:
                unmatched += 1
        ratio = scorer_count / len(events) if events else 0.0
        output.append({
            "competition_id": comp_id, "events": str(len(events)),
            "scorer_names": str(scorer_count), "unmatched_events": str(unmatched),
            "scorer_name_coverage": f"{ratio:.6f}" if events else "",
            "status": "post_match_scorer_events_only",
            "interpretation": "Scorer names do not identify appearances, minutes, lineup status, or pre-match availability.",
        })
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    return output


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
