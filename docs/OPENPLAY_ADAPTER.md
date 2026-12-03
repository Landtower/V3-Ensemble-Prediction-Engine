# OpenPlay historical xG adapter

## Source and rights

The project pins the public OpenPlay `data-v0.1.0` release from [nlbair/openplay](https://github.com/nlbair/openplay/releases/tag/data-v0.1.0). The release states that its data is licensed under **CC BY 4.0** and asks for the attribution **“openplay (Noah Bair)”**. The normalized output retains attribution and source match URLs. The source repository's own license notice governs the data; the project does not redistribute the two source Parquet assets.

## Imported fields

The adapter downloads and SHA-256 verifies only `matches.parquet` and `shots.parquet`. It writes `data/processed/openplay_xg_history.csv` with historical full-time/half-time scores, shot-derived home/away xG, xG shot counts, teams, competition/season identifiers, source URL, attribution, and a conservative feature availability date.

Penalty shootouts and own goals are excluded from shot xG. Matches outside the five configured top-flight leagues, outside the release scope, or where event goals fail to match the source score are excluded. Coverage by competition and season is reported in `data/reports/openplay_xg_import.json`.

## Coverage and restrictions

The pinned snapshot covers the English Premier League, Spanish La Liga, Italian Serie A, German Bundesliga and French Ligue 1 through 2025/26. It does not contain 2026/27 fixtures or live xG, and it does not cover the other seven target competitions. This is a historical feature source for warm starts and later xG model development; it is not a live xG feed or a complete 12-league replacement.

OpenPlay's historical lineup and player tables are not imported by this adapter. The source does not provide a verified lineup publication timestamp, so those records cannot be treated as confirmed pre-match lineups. The Open-Matchday source remains separately restricted to informational, non-commercial use; its restrictions continue to apply to the corresponding Open-Matchday data and any outputs that use it.
