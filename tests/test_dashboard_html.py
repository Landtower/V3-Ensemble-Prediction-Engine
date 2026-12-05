from pathlib import Path


def test_dashboard_defines_analysis_renderer_before_binding_handlers():
    html = (Path(__file__).parents[1] / "ui/index.html").read_text(encoding="utf-8")
    renderer = html.index("function showAnalysis()")
    handler = html.index("byId('analyze').onclick=showAnalysis")
    loader = html.index("load();", handler)

    assert renderer < handler < loader
    assert "function load(){try{const r=await fetch('./data/dashboard.json'" in html
