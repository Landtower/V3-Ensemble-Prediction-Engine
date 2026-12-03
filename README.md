# V3 Ensemble Prediction Engine

A reproducible football data, forecasting and leakage-safe walk-forward backtesting project for the 2026/27 season.

## Verified status

The latest Open-Matchday synchronization, [run #26](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/actions/runs/47174269073), completed successfully. The source snapshot and generated outputs were committed in [8312ca4](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/commit/8312ca4eb48b05c3f439a821537cd514e8e24000).

The run processed 4,151 fixtures and 1,752 settled results. It generated the full-time forecast table, a V3.1 ensemble, first-half forecasts, model validation and scenario reports, and a scorer-event coverage audit. The ensemble report records nine full-time model streams, 100,000 simulation draws per available model/fixture, 1,000 bootstrap resamples, and 1X2, totals, BTTS, correct-score, first-half and team-goal markets.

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

The current Open-Matchday feed does not provide timestamped odds, confirmed lineups or player availability. Its goal-event rows are post-match events, not evidence that a player appeared or was available before kickoff. The [scorer coverage audit](https://github.com/Landtower/V3-Ensemble-Prediction-Engine/blob/main/data/reports/player_goal_scorer_coverage_2627.csv) records these events without treating them as pre-match features.

Historical xG is available only for five competitions through 2025/26; the current season has no xG feed yet. Therefore xG–Skellam is fixture-specific and is not available in every competition. The player-effect and odds-input components remain dependent on a source with usable pre-match timing and terms.

Open-Matchday is free for informational, non-commercial use, requires attribution for public use, and is not licensed for paid products or commercial redistribution without rights-holder permission. See [docs/OPENPLAY_ADAPTER.md](docs/OPENPLAY_ADAPTER.md).

## Scope

- Official competitive fixtures across the 12 registered leagues.
- Predictions use only earlier match dates; same-day results are excluded because kickoff UTC offsets are not reliably available in the primary feed.
- Results, shots, cards, corners and goal events are post-match fields and must not be used as pre-match features.
- Missing market or player data is reported as unavailable, not imputed.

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
