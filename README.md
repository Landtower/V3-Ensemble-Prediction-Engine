# V3 Ensemble Prediction Engine

A reproducible football data, forecasting and leakage-safe walk-forward backtesting project for the 2026/27 season.

## Verified status

The latest Open-Matchday synchronization, [run #30](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47189412511), completed successfully. It processed 4,151 fixtures and 1,752 settled results; the refreshed source snapshot and generated reports were verified in [commit 6813f93](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/commit/6813f932f87e1cce1dc15e79a3149b4308a058de). Python test workflows [#134](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47189252578), [#135](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47189293320) and [#136](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47192380886) passed.

Run #30 generated the full-time forecast table, a V3.1 ensemble, first-half forecasts, model validation and eight sensitivity scenarios, and a scorer-event coverage audit. The committed ensemble report records eleven configured full-time streams, 4,151 prediction rows, 1,752 settled results, 100,000 simulations per match, 1,000 bootstrap resamples, and 1X2, totals, BTTS, correct-score, first-half and team-goal markets. Player-effect and market-odds models are implemented, but run #30 had zero source coverage for both optional streams, so neither entered fixture-level stacking.

Implemented full-time streams:
- Poisson / Model A
- Time-decayed Poisson
- Elo-adjusted Poisson
- Dixon–Coles
- Bivariate Poisson
- Bayesian Gamma–Poisson
- xG–Skellam
- XGBoost
- LightGBM

V3.1 combines available model probabilities and goal rates using chronological stacking, then calibrates from earlier out-of-sample forecasts. The model and documentation test workflows are green: [Python tests](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47174000690) and [documentation tests](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47173287877).

## Remaining data limits

The current Open-Matchday feed does not provide timestamped odds, confirmed lineups or player availability. The optional PitchAPI ingestion and player-effect model are wired into the workflow, but the latest report records `skipped_no_api_key`, zero player-stat rows, zero lineup rows and zero confirmed-lineup coverage. To enable the free PitchAPI source, create an API key and add it to the repository Actions secrets as `PITCHAPI_API_KEY`; the key must never be committed or pasted into chat. The optional StrikerAPI daily-odds importer and odds-weighted score model are also wired, but the latest report records `skipped_no_api_key` and zero eligible prices. Add a free `STRIKERAPI_API_KEY` Actions secret to enable it. Each daily odds request uses 10 of the provider's 500 free monthly credits; only same-day odds are fetched, and coverage is limited to leagues the provider supports. Raw prices are not committed to this public repository. Its goal-event rows are post-match events, not evidence that a player appeared or was available before kickoff. The [scorer coverage audit](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/blob/main/data/reports/player_goal_scorer_coverage_2627.csv) records these events without treating them as pre-match features.

Historical xG is available only for five competitions through 2025/26; the current season has no xG feed yet. Therefore xG–Skellam is fixture-specific and is not available in every competition. The player-effect model will join the ensemble only for fixtures with complete confirmed lineups and earlier player history. Odds forecasts only use source snapshots captured strictly before kickoff. The optional free-tier source supports a subset of registered competitions and does not backfill historical odds, so odds-aware training and validation coverage grows only as daily snapshots accumulate.

Open-Matchday is free for informational, non-commercial use, requires attribution for public use, and is not licensed for paid products or commercial redistribution without rights-holder permission. See [docs/OPENPLAY_ADAPTER.md](docs/OPENPLAY_ADAPTER.md).

## Scope

- Official competitive fixtures across 15 domestic leagues and the three UEFA league phases (Champions, Europa and Conference). Knockout, qualifying and extra-time results are not enabled for the 90-minute UEFA markets.
- Predictions use only earlier match dates; same-day results are excluded because kickoff UTC offsets are not reliably available in the primary feed.
- Results, shots, cards, corners and goal events are post-match fields and must not be used as pre-match features.
- Missing market or player data is reported as unavailable, not imputed.
- Eerste Divisie (Netherlands tier 2), Saudi Pro League and Segunda División (Spain tier 2) use [Open-Matchday fixtures and results](https://github.com/oladeeayo/open-matchday/blob/master/LEAGUE_INDEX.md). Their future fixtures are limited to what that source publishes; historical xG, confirmed lineups and timestamped odds are not guaranteed.

## Repository layout

- `config/`: competition registry and project settings.
- `data/raw/`: pinned or retrieved source snapshots.
- `data/processed/`: normalized fixtures, results and team-match data.
- `data/predictions/`: model forecasts and ensemble outputs.
- `data/reports/`: quality, validation, bootstrap, scenario and coverage reports.
- `docs/`: data contracts, methodology and source notes.
- `src/v3_engine/`: synchronization, validation, features, models and backtesting.
- `tests/`: automated tests.

## Quick start

Requires Python 3.11 or later.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Data synchronization

The Open-Matchday workflow runs daily at 00:30 UTC and can also be started from **Actions → Sync Open-Matchday data → Run workflow**. It downloads documented fixture, result and goal-event CSVs, validates and normalizes them, runs the forecast pipeline, and commits the source snapshot and reports.

For a local run:

```bash
v3-sync-open-matchday
v3-validate-open-matchday
```

Open-Matchday's compilation is restricted to informational, non-commercial use. Underlying provider terms also apply; do not use the compilation in paid products or commercial redistribution without permission.
