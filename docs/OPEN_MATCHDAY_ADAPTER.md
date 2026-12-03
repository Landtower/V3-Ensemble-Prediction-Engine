# Open-Matchday source adapter notes

## Source verified

- Repository: https://github.com/oladeeayo/open-matchday
- Season code: `2627` (2026/27)
- Summary: `build_summary.json`
- Raw CSV base: `https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data`
- Upstream README describes access as free for non-commercial use. Commercial use must not be assumed to be permitted; review the upstream license and attribution terms first.

## Supported competitions

The project manifest `config/data_sources.json` maps all 12 target competitions to their exact upstream folders.

## Observed CSV formats

- Fixtures: `gw,date,time,home,away`
- Results: `gw,date,time,home,away,ft_home,ft_away,ft_result,ht_home,ht_away,ht_result,home_shots,away_shots,home_target,away_target,home_fouls,away_fouls,home_corners,away_corners,home_corners_1h,away_corners_1h,home_corners_2h,away_corners_2h,home_yellow,away_yellow,home_red,away_red,goal_minutes,source`
- Detailed odds: `match_id,event_id,bookmaker,market,scope,line,selection,selection_index,odds,odds_open`

## Critical controls before model use

1. The upstream fixtures/results CSVs do not expose a canonical kickoff timezone. The data dictionary describes a fixed CET-1 convention for `time`; this must be normalized carefully and must not be mistaken for each venue's local timezone.
2. The observed detailed odds file has no explicit observation timestamp. Do not treat `odds` as a historically available price at a known prediction cutoff. It can support market inventory/coverage exploration, but strict odds-based backtests need a timestamped odds source.
3. Results statistics are post-match. They are valid for historical feature engineering only after the match is completed and only for later predictions.
4. The source summary reports daily totals and warnings; capture it with every sync. A successful download is not proof that every competition is complete.
5. Preserve raw source files and source commit/retrieval metadata separately from normalized project tables.

## Verified source snapshot

The source `build_summary.json` inspected for this adapter was generated at `2026-12-02T20:56:31Z`. The 12 mapped competitions were present in that summary. Counts and freshness are snapshot-specific and must be refreshed on every run.


## License and redistribution restrictions

The upstream README and DISCLAIMER were inspected directly. The dataset is for **informational, non-commercial use**. The upstream expressly prohibits selling, licensing, sublicensing or charging for access to the data, and requires attribution for public use. Underlying provider terms also apply. This project must not place these data into a paid product, paid feed, or commercial redistribution without permission from the relevant rights holders.

The automated sync intentionally downloads only the documented core files: fixtures, results and goal events where available. It does not bulk-copy the large odds-market exports into this public repository. Odds files are not part of the core documented layout and require separate schema, timestamp and rights review before ingestion.

## Normalized tables

The sync workflow now validates the raw snapshot, then runs
`v3-normalize-open-matchday` before committing it. It writes two linked tables:

- `data/processed/fixtures_2627.csv`: one row per unique source match, with source-local kickoff date/time, teams, match status and provenance.
- `data/processed/results_2627.csv`: settled full-time outcomes and half-time scores where present, linked by the deterministic `match_id`.
- `data/processed/team_match_stats_2627.csv`: one row per completed result, linked by `match_id`, preserving shots, shots on target, fouls, corners and cards. Every row is marked `post_match_only`; these cannot be features for that same match.

The adapter matches fixture and result rows by competition, date and normalized home/away names. If a result has no matching fixture row, it adds a completed fixture row so the historical result is not lost. It keeps source team names and leaves team IDs blank until an explicit crosswalk exists. Full-time outcomes live in a separate table to reduce the chance that a prediction feature pipeline reads the target score as an input.

`kickoff_utc` remains blank. The source does not provide a reliable timezone offset for every match, and the observed results time convention can be off during summer time. The adapter preserves the original `kickoff_date_local` and `kickoff_time_local`; it does not guess a UTC conversion. Goal-event CSVs remain archived raw until an event-level canonical contract is designed.
