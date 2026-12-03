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
