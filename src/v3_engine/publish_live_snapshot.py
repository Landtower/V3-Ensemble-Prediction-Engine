"""Publish a minimal, timestamped live score snapshot using a server-side key."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__:
    from .ingest_pitchapi import LEAGUES, get_json, normalize, unwrap
else:
    from ingest_pitchapi import LEAGUES, get_json, normalize, unwrap

EXTRA_LEAGUES = {
    "NED-EERSTE-DIVISIE": ("Eerste Divisie", "Keuken Kampioen Divisie"),
    "SAU-PRO-LEAGUE": ("Saudi Pro League", "Roshn Saudi League"),
    "ESP-SEGUNDA-DIVISION": ("LaLiga 2", "LaLiga2", "Segunda División", "LaLiga Hypermotion"),
    "UEFA-CHAMPIONS-LEAGUE": ("UEFA Champions League", "Champions League"),
    "UEFA-EUROPA-LEAGUE": ("UEFA Europa League", "Europa League"),
    "UEFA-CONFERENCE-LEAGUE": ("UEFA Conference League", "Conference League", "UEFA Europa Conference League"),
}
NAMES = {normalize(name): key for key, aliases in
         ({k: v[1] for k, v in LEAGUES.items()} | EXTRA_LEAGUES).items() for name in aliases}
IN_PLAY = {"started", "live", "in_play", "half_time", "halftime", "1h", "2h"}


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def live_row(summary, live, now):
    if live.get("live") is not True or live.get("status") != "started":
        return None
    if live.get("match_id") != summary.get("id"):
        return None
    clock = live.get("clock") or {}
    minute, h, a = clock.get("minute"), live.get("score_home"), live.get("score_away")
    if not all(type(x) is int and x >= 0 for x in (minute, h, a)):
        return None
    observed = timestamp(live.get("fetched_at"))
    kickoff = timestamp(summary.get("time_utc"))
    if (live.get("stale") or not kickoff or not observed or observed < kickoff
            or not -30 <= (now-observed).total_seconds() <= 180):
        return None
    home = (summary.get("home_team") or {}).get("name")
    away = (summary.get("away_team") or {}).get("name")
    if not home or not away:
        return None
    return {
        "id": summary["id"], "competition_id": NAMES[normalize((summary.get("league") or {}).get("name"))],
        "home_team": home, "away_team": away, "home_goals": h, "away_goals": a,
        "minute": minute, "clock": clock.get("display") or str(minute), "period": clock.get("period"),
        "kickoff_utc": kickoff.isoformat(), "observed_at": observed.isoformat(),
    }


def snapshot(api_key, now, fetch=get_json):
    if not api_key:
        raise ValueError("PitchAPI key unavailable in Actions.")
    event_ids = {}
    days = [now.date()] if now.hour >= 4 else [(now - timedelta(days=1)).date(), now.date()]
    for d in days:
        payload = fetch(f"/date/{d}", api_key, {"status": "all"})
        matches = unwrap(payload, "matches")
        if not isinstance(payload.get("data"), dict) or not isinstance(matches, list):
            raise ValueError("Unexpected PitchAPI fixture response.")
        for row in matches:
            if not isinstance(row, dict) or not re.fullmatch(r"m_[A-Za-z0-9]{1,32}", str(row.get("id"))):
                continue
            league = normalize((row.get("league") or {}).get("name"))
            status = str(row.get("status") or "").casefold().replace(" ", "_").replace("-", "_")
            if status in IN_PLAY and league in NAMES:
                event_ids[row["id"]] = row
    live_matches, misses = [], 0
    # Even across simultaneous fixtures this stays below the provider's 60/minute live cap.
    bounded_matches = list(event_ids.values())[:40]
    for row in bounded_matches:
        try:
            payload = fetch(f"/matches/{row['id']}/live", api_key)
            live = unwrap(payload)
            score = live_row(row, live, now)
            if score:
                live_matches.append(score)
            else:
                misses += 1
        except (RuntimeError, KeyError, ValueError, AttributeError, TypeError):
            misses += 1
    return {"version": 1, "generated_at": now.isoformat(), "source": "PitchAPI",
            "active_count": len(event_ids), "unavailable_count": misses + len(event_ids)-len(bounded_matches),
            "matches": live_matches}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    result = snapshot(os.getenv("PITCHAPI_API_KEY"), datetime.now(UTC))
    args.output.write_text(json.dumps(result, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Live rows: {len(result['matches'])}; unavailable: {result['unavailable_count']}")


if __name__ == "__main__":
    main()
