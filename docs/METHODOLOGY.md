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

## Market coverage

Only evaluate markets with a verifiable pre-match price and a verifiable settled outcome. Store bookmaker, market, selection, odds and odds timestamp separately. Do not synthesize missing odds or outcomes.

## Leakage controls

Every time-dependent feature must carry an availability timestamp. The backtest must assert that feature availability is less than or equal to the prediction cutoff. Final scores, post-match statistics and closing prices published after kickoff are not valid pre-match inputs unless the exact timestamp proves otherwise.
