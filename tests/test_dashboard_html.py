from pathlib import Path


def test_dashboard_renders_verified_score_data_without_browser_poisson():
    html = (Path(__file__).parents[1] / "ui/index.html").read_text(encoding="utf-8")
    assert "fetch('./data/dashboard.json'" in html
    assert "(f.top_scores ?? []).slice(0,3)" in html
    assert "Math.exp" not in html
    assert "İlk yarı" in html and "Sarı kart" in html
    assert "0.5,1.5,2.5,3.5,4.5,5.5" in html
