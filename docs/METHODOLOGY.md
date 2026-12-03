# Evaluation methodology

## Walk-forward protocol

For each fixture in chronological kickoff order:

1. Freeze the information set at the prediction cutoff.
2. Exclude any feature whose event/publication timestamp is later than that cutoff.
3. Fit or update the model using only eligible earlier matches.
4. Generate and persist the prediction before joining the final result.
5. After settlement, append the actual outcome and calculate metrics.

## Model definitions

- **Model A:** features demonstrably available before kickoff.
- **Model B:** Model A plus confirmed starting lineups, provided the lineup publication timestamp is before kickoff. If publication time cannot be verified, the lineup feature is excluded.

## Model A baseline

The initial Model A is an independent-Poisson score baseline using only full-time scores from earlier matches in the same competition.

- Home and away scoring/conceding rates are estimated separately, with league averages and fixed pseudo-count priors to shrink small team samples.
- The model uses an expanding history. It excludes every match from the target's source-local calendar date because reliable kickoff UTC offsets are unavailable; this avoids using a same-day result that may have started earlier in another timezone.
- The forecast is generated before actual goals and result labels are attached. The backtest reports 1X2 accuracy, log loss, multiclass Brier score, and home/away goal MAE.
- The current snapshot only includes 2026/27 season-to-date results, so early fixtures have a cold start and there is no previous-season warm start.\n\n- Every fixture is also sampled 100,000 times per current forecast stream (team-rate Poisson Model A and league-average benchmark) using deterministic match/model seeds. These Monte Carlo draws produce 1X2, goals-total, both-teams-to-score, team-goals and most-likely-score estimates; the analytical probabilities remain available for backtest metrics.
- This baseline does not use odds, lineups, or post-match statistics. It is a starting point for comparison, not a performance claim or betting recommendation.

## Historical xG Skellam stream\n\nThe pinned OpenPlay CC BY 4.0 snapshot supplies match xG for five competitions from 2014/15 through 2025/26. For each 2026/27 fixture, only xG rows whose conservative availability date is strictly earlier than the fixture's local date are eligible. Team home/away xG for and against rates are exponentially weighted with a 730-day half-life and shrunk toward competition rates. Independent Poisson goals are sampled 100,000 times; their goal difference follows the Skellam distribution. The stream currently forecasts 1,752 fixtures and was evaluated on 598 completed matches across the five supported competitions. It does not provide live 2026/27 xG, confirmed lineups or player availability.\n\n## Additional full-time score models

The statistical suite uses the same strict prior-local-date cutoff as Model A and runs 100,000 deterministic draws per model and fixture. It emits 1X2, totals 0.5–5.5, BTTS, team-goal lines and modal score for each stream.

- Time-decayed Poisson weights earlier same-competition scores with a 365-day half-life.
- Elo-adjusted Poisson updates team ratings only after the target date is forecast; its K-factor and home adjustment are fixed, not optimized.
- Dixon–Coles applies a low-score correction with fixed rho = -0.08; rho has not yet been fitted.
- Bivariate Poisson adds a shared scoring component.
- Bayesian Gamma–Poisson draws rates from a Gamma posterior before sampling goals.

In the current 2026/27 snapshot, every stream forecasts 4,151 fixtures and has 1,752 settled full-time outcomes. Accuracy, log loss and Brier score are recorded per model in `data/reports/statistical_model_suite_2627.json`. These are separate out-of-sample streams, not a stacked or calibrated ensemble.

## First-half baseline

A separate independent-Poisson first-half score model is evaluated chronologically using only prior half-time goals. It excludes all target-day outcomes for the same timezone reason. Team scoring and conceding rates are shrunk toward competition-level first-half averages with fixed pseudo-count priors. Each fixture receives 100,000 deterministic Monte Carlo draws, producing first-half 1X2, totals 0.5–5.5, BTTS, team-goal lines and the modal half-time score. These outputs and metrics are stored separately from full-time forecasts. The model currently uses only 2026/27 results and is not part of a calibrated ensemble.

## Post-match statistics

The normalized `team_match_stats_2627.csv` table preserves shots, shots on target, fouls, corners and cards from completed Open-Matchday results. Every row carries `feature_timing=post_match_only`; these values are never valid for that match's pre-match forecast. They may only be used for later fixtures after their source-local match date, with same-day results excluded.

## Market coverage

Only evaluate markets with a verifiable pre-match price and a verifiable settled outcome. Store bookmaker, market, selection, odds and odds timestamp separately. Do not synthesize missing odds or outcomes.

## Leakage controls

Every time-dependent feature must carry an availability timestamp. The backtest must assert that feature availability is less than or equal to the prediction cutoff. Final scores, post-match statistics and closing prices published after kickoff are not valid pre-match inputs unless the exact timestamp proves otherwise.
