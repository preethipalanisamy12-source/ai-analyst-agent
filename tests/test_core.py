import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import pytest
import evaluate
from analyst import analyses, catalog, mapping, profiling, readiness, router

ROOT = Path(__file__).resolve().parents[1]
CAT = catalog.load()


def prep(name):
    df = pd.read_csv(ROOT / "data" / name)
    m = mapping.guess_mapping(df)
    return df, m, mapping.standardize(df, m)


FULL = prep("sample_ecommerce_full.csv")
SPARSE = prep("sample_ecommerce_sparse.csv")


def test_catalog_is_consistent():
    ids = [q["id"] for q in CAT["questions"]]
    assert len(ids) == len(set(ids))
    for q in CAT["questions"]:
        assert q["fn"] in analyses.REGISTRY and q["category"] in CAT["categories"]
    for s in CAT["strategies"]:
        assert all(u in ids for u in s["uses"])


def test_mapping_detects_all_roles_on_sample():
    assert all(FULL[1][r] for r in mapping.ROLES)


def test_every_question_runs_on_full_data():
    checks = readiness.evaluate_all(CAT["questions"], FULL[2])
    for q in CAT["questions"]:
        assert checks[q["id"]]["status"] == "ready", q["id"]
        r = analyses.run(q["fn"], FULL[2])
        assert r["title"]
        if q["id"] != "data_health":
            assert r["facts"], q["id"]


def test_sparse_data_triggers_readiness_advice():
    checks = readiness.evaluate_all(CAT["questions"], SPARSE[2])
    assert checks["profit_by_product"]["status"] == "needs_data" and "cost" in checks["profit_by_product"]["missing"]
    assert checks["forecast"]["status"] == "needs_history" and checks["forecast"]["return_days"] > 0
    plan = readiness.collection_plan(CAT["questions"], checks)
    assert plan and plan[0]["unlocks"] >= plan[-1]["unlocks"]


def test_numbers_match_pandas_directly():
    r = analyses.run("kpi_summary", FULL[2])
    assert f"{FULL[2]['revenue'].sum():,.0f}" in r["facts"][0]
    t = analyses.run("top_products", FULL[2])["table"]
    assert t.iloc[0, 0] == FULL[2].groupby("product")["revenue"].sum().idxmax()


def test_planted_patterns_are_found():
    loss = analyses.run("profit_by_product", FULL[2])["facts"]
    assert any("Bluetooth Speaker" in f for f in loss)                       # planted loss-maker
    assert "Phone Case" in analyses.run("basket_pairs", FULL[2])["table"].iloc[0, 0]   # planted bundle
    assert analyses.run("seasonality", FULL[2])["facts"][0].startswith("Peak months: December")


def test_profile_flags_planted_duplicates():
    p = profiling.profile(FULL[0], FULL[2])
    assert p["duplicates"] > 0 and any("duplicate" in i for i in p["issues"])


def test_router_accuracy_floors():
    ok, n = evaluate.evaluate()
    assert ok / n >= 0.9
    ok, n, wrong = evaluate.evaluate(cases=evaluate.HELD_OUT_2, detail=True)
    assert wrong / n <= 0.35     # offline matching may decline, but should rarely answer wrongly


def test_router_declines_unrelated():
    assert router.route_keywords("tell me a joke", CAT)["kind"] == "none"


def test_llm_router_validates_ids_and_falls_back(monkeypatch):
    from analyst import llm
    cfg = {"provider": "gemini", "key": "x", "model": "m"}
    monkeypatch.setattr(llm, "complete", lambda *a, **k: 'Sure! {"kind":"question","ids":["top_products","FAKE_ID"],"confidence":0.9}')
    r = router.route("Which goods sell best?", CAT, cfg)
    assert r["method"] == "llm" and r["ids"] == ["top_products"]       # invented id is dropped

    def boom(*a, **k):
        raise llm.LLMError("429 quota")
    monkeypatch.setattr(llm, "complete", boom)
    r = router.route("what are my top products", CAT, cfg)
    assert r["method"] == "keywords" and "unavailable" in r["note"]     # graceful fallback
