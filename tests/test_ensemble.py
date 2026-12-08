import numpy as np

from v3_engine.ensemble import optimize_weights, simplex, temperature_scale


def test_simplex_projection_is_normalized_and_nonnegative():
    projected = simplex(np.array([2.0, -1.0, 0.5]))
    assert np.all(projected >= 0)
    assert np.isclose(projected.sum(), 1.0)


def test_stacking_favors_the_predictive_model():
    rows = []
    for i in range(60):
        label = i % 3
        perfect = np.full(3, 0.05)
        perfect[label] = 0.90
        perfect /= perfect.sum()
        poor = np.full(3, 0.40)
        poor[label] = 0.20
        poor /= poor.sum()
        rows.append((np.stack([perfect, poor]), label))
    weights = optimize_weights(rows, 2)
    assert weights[0] > weights[1]


def test_temperature_scaling_preserves_probability_simplex():
    p = temperature_scale(np.array([[0.7, 0.2, 0.1]]), 0.8)
    assert np.allclose(p.sum(axis=1), 1.0)
    assert np.all((p >= 0) & (p <= 1))


def test_ensemble_uses_available_model_subsets():
    from v3_engine.ensemble import compatible_training_rows

    history = [
        (("model_a", "xg"), np.array([[0.7, 0.2, 0.1], [0.6, 0.3, 0.1]]), 0),
        (("model_a",), np.array([[0.5, 0.3, 0.2]]), 1),
    ]
    subset = compatible_training_rows(history, ["model_a"])
    full = compatible_training_rows(history, ["model_a", "xg"])
    assert len(subset) == 2
    assert len(full) == 1
    assert subset[0][0].shape == (1, 3)


def test_csv_fieldnames_allow_later_rows_with_richer_source_schema():
    from v3_engine.ensemble import prediction_fieldnames

    assert prediction_fieldnames([
        {"match_id": "cup", "model": "ensemble"},
        {"match_id": "league", "model": "ensemble", "source_url": "example"},
    ]) == ["match_id", "model", "source_url"]
