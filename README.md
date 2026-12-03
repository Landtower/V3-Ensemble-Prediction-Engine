# V3 Ensemble Prediction Engine

A reproducible football data, prediction and walk-forward backtesting project for the 2026/27 season.

## Project status

The repository now contains a verified data and forecasting pipeline. The latest successful Open-Matchday workflow (#25) committed 4,151 fixtures, 1,752 settled results, per-model forecasts, a stacked V3.1 ensemble and validation outputs.

## Implemented forecast stack

- Full-time streams: Model A Poisson, time-decayed Poisson, Elo-adjusted Poisson, Dixon–Coles, bivariate Poisson, Bayesian Gamma–Poisson, historical xG–Skellam, XGBoost and LightGBM.
- First-half forecasts are generated separately from prior half-time scores.
- Each active full-time and first-half stream runs 100,000 deterministic simulations per fixture. The chronological ensemble also runs 100,000 simulations per fixture.
- V3.1 stacks all available streams for each fixture, tunes simplex weights on earlier settled forecasts, and temperature-calibrates 1X2 probabilities on earlier out-of-sample ensemble forecasts. It records 1,000-resample bootstrap intervals and goal-rate stress scenarios.
- Latest committed outputs: 4,151 full-time and ensemble rows, 4,151 first-half rows and 1,752 xG–Skellam rows. The ensemble validation report records 1,752 settled fixtures.

## Scope

- Official competitive matches only; exclude friendlies and preseason.
- Leagues: Premier League, Championship, Bundesliga, 2. Bundesliga, La Liga, Serie A, Ligue 1, Eredivisie, Primeira Liga, Türkiye Süper Lig, Türkiye 1. Lig and Japan J1 League.
- Chronological walk-forward evaluation: every prediction must use information available before that match's kickoff.
- Model A: pre-match data available before the match.
- Model B: Model A plus confirmed matchday lineups, only where publication time is known to precede kickoff.
- Evaluate all markets for which reliable pre-match odds and settled outcomes are available. Missing market coverage must be reported, not imputed.

## Repository layout

- `config/`: league registry and project settings.
- `data/raw/`: immutable source snapshots, organized by provider.
- `data/processed/`: normalized fixtures, results and team-match features.
- `data/predictions/`: timestamped out-of-sample predictions.
- `data/reports/`: quality and backtest reports.
- `docs/`: data contracts, methodology and source notes.
- `src/v3_engine/`: source synchronization, data validation, feature engineering, models and backtesting.
- `tests/`: automated tests.

## Data integrity rules

1. Keep source files unchanged under `data/raw/`; record provider, retrieval time and source URL.
2. Store match kickoff in ISO-8601 with timezone; normalize to UTC in processing.
3. Never use post-match or post-kickoff information in pre-match features.
4. Keep source timestamps for odds, lineups and other time-sensitive data.
5. Do not silently fill missing values or infer unavailable odds/results.
6. Preserve source identifiers and maintain a mapping to the canonical match ID.
7. Separate training, validation and test periods chronologically.

## Quick start

Requires Python 3.11 or later.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Current implementation status

The repository includes the 12-league registry, pinned-commit Open-Matchday sync, quality validation, full-time and first-half Poisson baselines, and a leakage-safe xG–Skellam stream. Open-Matchday normalizes prior full-time and half-time scores and preserves shots, shots on target, fouls, corners and cards as post-match-only statistics. Each active forecast stream runs 100,000 deterministic Monte Carlo draws per fixture and reports its supported score and goal markets. Latest committed snapshot: 4,151 fixtures, 1,752 completed, 1,752 post-match-stat rows, 4,151 full-time forecasts, 4,151 first-half forecasts, and 1,752 xG–Skellam forecasts across five leagues; the xG model was evaluated on 598 completed fixtures. Only 1,279 completed fixtures have usable half-time labels. The xG input is pinned OpenPlay data through 2025/26, weighted toward recent seasons; it is not current-season xG. The latest successful run produced 4,151 predictions for each of five additional 100,000-draw streams: time-decayed Poisson, Elo-adjusted Poisson, Dixon–Coles, bivariate Poisson and Bayesian Gamma–Poisson. Their 1,752-result evaluation metrics are in `data/reports/statistical_model_suite_2627.json`. XGBoost, LightGBM, player effects, bootstrap/scenario/sensitivity analyses, stacking, optimized ensemble weights and probability calibration remain pending. Open-Matchday does not provide reliable kickoff UTC offsets, timestamped odds or confirmed lineup publication times. See [docs/OPENPLAY_ADAPTER.md](docs/OPENPLAY_ADAPTER.md).

## Data synchronization

The Open-Matchday workflow runs daily at 00:30 UTC and can also be started manually from **Actions → Sync Open-Matchday data → Run workflow**. It downloads the documented fixtures, results and goal-event CSVs into `data/raw/open_matchday/current/`, runs quality checks, and commits the source snapshot plus reports. Large, undocumented odds-market exports are deliberately excluded pending timestamp and rights review.

For a local run:

```bash
v3-sync-open-matchday
v3-validate-open-matchday
```

Open-Matchday is restricted to informational, non-commercial use and requires attribution for public use. Underlying provider terms also apply. Do not use these data in paid products or commercial redistribution without permission; see [docs/OPEN_MATCHDAY_ADAPTER.md](docs/OPEN_MATCHDAY_ADAPTER.md).
