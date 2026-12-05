"""Import the pinned, CC BY 4.0 OpenPlay historical xG snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RELEASE = "data-v0.1.0"
BASE_URL = f"https://github.com/nlbair/openplay/releases/download/{RELEASE}"
ASSETS = {
    "matches.parquet": "99017d55a38c1c03eda15ffc500e23be7c6e5a380839809732f48e531f8526ac",
    "shots.parquet": "1b8f5750af5fcce93a1c4dc6b14026b5df6c038463fb792f2764e9b27478e4c5",
}
COMPETITIONS = {
    "eng": "ENG-PREMIER-LEAGUE",
    "esp": "ESP-LA-LIGA",
    "ita": "ITA-SERIE-A",
    "ger": "GER-BUNDESLIGA",
    "fra": "FRA-LIGUE-1",
}
RAW_DIR = ROOT / "data" / "raw" / "openplay" / RELEASE
OUTPUT_CSV = ROOT / "data" / "processed" / "openplay_xg_history.csv"
REPORT_JSON = ROOT / "data" / "reports" / "openplay_xg_import.json"
ATTRIBUTION = "openplay (Noah Bair), data-v0.1.0, CC BY 4.0"


def fetch_verified(name: str, expected_sha256: str, raw_dir: Path = RAW_DIR) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    destination = raw_dir / name
    if destination.exists():
        existing = hashlib.sha256(destination.read_bytes()).hexdigest()
        if existing == expected_sha256:
            return destination
    request = urllib.request.Request(
        f"{BASE_URL}/{name}",
        headers={"User-Agent": "V3-Ensemble-Prediction-Engine/0.1"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = response.read()
    actual = hashlib.sha256(payload).hexdigest()
    if actual != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {name}: expected {expected_sha256}, got {actual}")
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(destination)
    return destination


def optional_int(value) -> int | str:
    """Preserve incomplete score fields as blank instead of failing the whole import."""
    if pd.isna(value):
        return ""
    return int(value)


def normalize_tables(matches: pd.DataFrame, shots: pd.DataFrame) -> tuple[list[dict], dict]:
    required_match = {
        "match_id", "comp", "season", "date", "home_team", "away_team",
        "home_score_90", "away_score_90", "home_ht_score", "away_ht_score",
        "url", "xg_model", "in_v1_scope", "score_matches_events",
    }
    required_shot = {
        "match_id", "comp", "is_home", "is_shootout", "is_own_goal", "xg",
    }
    if missing := required_match - set(matches.columns):
        raise ValueError(f"OpenPlay matches schema missing columns: {sorted(missing)}")
    if missing := required_shot - set(shots.columns):
        raise ValueError(f"OpenPlay shots schema missing columns: {sorted(missing)}")

    selected = matches[
        matches["comp"].astype(str).isin(COMPETITIONS)
        & matches["in_v1_scope"].fillna(False).astype(bool)
        & matches["score_matches_events"].fillna(False).astype(bool)
    ].copy()
    selected["match_id"] = pd.to_numeric(selected["match_id"], errors="raise").astype("int64")

    shot_rows = shots[
        shots["comp"].astype(str).isin(COMPETITIONS)
        & ~shots["is_shootout"].fillna(False).astype(bool)
        & ~shots["is_own_goal"].fillna(False).astype(bool)
    ].copy()
    shot_rows["match_id"] = pd.to_numeric(shot_rows["match_id"], errors="raise").astype("int64")
    shot_rows["xg"] = pd.to_numeric(shot_rows["xg"], errors="coerce")
    grouped_xg = shot_rows.groupby(["match_id", "is_home"], dropna=False)["xg"].agg(
        ["sum", "count", "size"]
    )
    xg_lookup = {}
    for (match_id, is_home), values in grouped_xg.iterrows():
        xg_lookup[(int(match_id), bool(is_home))] = (
            float(values["sum"]) if int(values["count"]) > 0 else None,
            int(values["size"]),
        )

    rows = []
    for match in selected.to_dict("records"):
        match_id = int(match["match_id"])
        match_date = pd.Timestamp(match["date"]).date()
        home_xg, home_shots = xg_lookup.get((match_id, True), (None, 0))
        away_xg, away_shots = xg_lookup.get((match_id, False), (None, 0))
        rows.append({
            "source_match_id": str(match_id),
            "competition_id": COMPETITIONS[str(match["comp"])],
            "source_competition": str(match["comp"]),
            "season": str(match["season"]),
            "match_date": match_date.isoformat(),
            # No exact event/lineup publication time is available; use the next
            # source-local day as a conservative availability date.
            "features_available_after_local_date": (match_date + timedelta(days=1)).isoformat(),
            "home_team": str(match["home_team"]),
            "away_team": str(match["away_team"]),
            "home_goals": optional_int(match["home_score_90"]),
            "away_goals": optional_int(match["away_score_90"]),
            "half_time_home_goals": optional_int(match["home_ht_score"]),
            "half_time_away_goals": optional_int(match["away_ht_score"]),
            "home_xg": "" if home_xg is None else f"{home_xg:.6f}",
            "away_xg": "" if away_xg is None else f"{away_xg:.6f}",
            "home_xg_shot_count": home_shots,
            "away_xg_shot_count": away_shots,
            "xg_model": str(match["xg_model"]),
            "source": "openplay",
            "source_release": RELEASE,
            "source_url": str(match["url"]),
            "license_attribution": ATTRIBUTION,
        })
    rows.sort(key=lambda row: (row["competition_id"], row["match_date"], row["source_match_id"]))
    coverage = {}
    for source_comp, competition_id in COMPETITIONS.items():
        subset = [r for r in rows if r["competition_id"] == competition_id]
        coverage[competition_id] = {
            "matches": len(subset),
            "home_xg_coverage": sum(bool(r["home_xg"]) for r in subset),
            "away_xg_coverage": sum(bool(r["away_xg"]) for r in subset),
            "seasons": sorted({r["season"] for r in subset}),
        }
    summary = {
        "release": RELEASE,
        "source": "https://github.com/nlbair/openplay",
        "license": "CC BY 4.0",
        "attribution": ATTRIBUTION,
        "matches": len(rows),
        "competition_coverage": coverage,
        "current_season_available": False,
        "limitations": [
            "Historical snapshot only, ending with 2025/26; no 2026/27 live xG.",
            "Coverage is limited to five top-flight leagues.",
            "No historical lineup publication timestamps are provided.",
            "Exact match kickoff timezone offsets are not available; features are conservatively available from the next local calendar day.",
        ],
    }
    return rows, summary


def ingest(raw_dir: Path = RAW_DIR, output_csv: Path = OUTPUT_CSV, report_json: Path = REPORT_JSON) -> dict:
    try:
        matches_path = fetch_verified("matches.parquet", ASSETS["matches.parquet"], raw_dir)
        shots_path = fetch_verified("shots.parquet", ASSETS["shots.parquet"], raw_dir)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        # The pinned historical snapshot is already committed as a processed CSV.
        # Keep the workflow usable during upstream release outages, while clearly
        # marking that this invocation reused cached data rather than downloading.
        if not output_csv.is_file() or not report_json.is_file():
            raise
        report = json.loads(report_json.read_text(encoding="utf-8"))
        cached_rows = len(pd.read_csv(output_csv, usecols=["source_match_id"]))
        expected_rows = int(report.get("matches", -1))
        if cached_rows != expected_rows:
            raise ValueError(
                f"Cached OpenPlay snapshot has {cached_rows} rows, but its report records {expected_rows}."
            ) from error
        report["status"] = "success_cached_snapshot"
        report["fresh_snapshot_downloaded"] = False
        report["cached_output"] = str(output_csv.name)
        report["source_download_attempted_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["source_download_error"] = f"{type(error).__name__}: {error}"
        report.setdefault("limitations", []).append(
            "The upstream release could not be downloaded during this run; the previously committed historical xG snapshot was reused."
        )
        report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
    matches = pd.read_parquet(matches_path, columns=[
        "match_id", "comp", "season", "date", "home_team", "away_team",
        "home_score_90", "away_score_90", "home_ht_score", "away_ht_score",
        "url", "xg_model", "in_v1_scope", "score_matches_events",
    ])
    shots = pd.read_parquet(shots_path, columns=[
        "match_id", "comp", "is_home", "is_shootout", "is_own_goal", "xg",
    ])
    rows, report = normalize_tables(matches, shots)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else []
    pd.DataFrame(rows, columns=fields).to_csv(output_csv, index=False)
    report["asset_sha256"] = ASSETS
    report["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT_CSV)
    parser.add_argument("--report", type=Path, default=REPORT_JSON)
    args = parser.parse_args()
    report = ingest(args.raw_dir, args.output, args.report)
    print(json.dumps({
        "release": report["release"], "matches": report["matches"],
        "competitions": report["competition_coverage"],
        "current_season_available": report["current_season_available"],
    }, indent=2))


if __name__ == "__main__":
    main()
