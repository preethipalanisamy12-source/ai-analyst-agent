"""Router evaluation: how often does offline matching pick the right catalog entry?
Run:  python evaluate.py     (also used by tests/test_core.py)"""
from analyst import catalog, router

# (question, expected kind, expected id)
CASES = [
    ("Give me an overview of the business", "question", "kpi_summary"),
    ("How much did we sell in total?", "question", "kpi_summary"),
    ("How has revenue changed over time?", "question", "revenue_trend"),
    ("Show me monthly sales", "question", "revenue_trend"),
    ("Are we growing?", "question", "growth_mom"),
    ("What is our monthly growth rate?", "question", "growth_mom"),
    ("Is the average basket size changing?", "question", "aov_trend"),
    ("Which day of the week sells most?", "question", "weekday_pattern"),
    ("Are weekends better for sales?", "question", "weekday_pattern"),
    ("Which months are our peak season?", "question", "seasonality"),
    ("What are my top products?", "question", "top_products"),
    ("Which products bring the most revenue?", "question", "top_products"),
    ("Which products sell the least?", "question", "bottom_products"),
    ("What are the worst performing products?", "question", "bottom_products"),
    ("Which category earns the most?", "question", "category_share"),
    ("Which products are bought together?", "question", "basket_pairs"),
    ("What can I bundle?", "question", "basket_pairs"),
    ("How many new customers do we get each month?", "question", "new_customers_trend"),
    ("How many customers buy again?", "question", "repeat_rate"),
    ("What is our repeat purchase rate?", "question", "repeat_rate"),
    ("Who are my best customers?", "question", "top_customers_pareto"),
    ("How dependent are we on our top customers?", "question", "top_customers_pareto"),
    ("Segment my customers", "question", "rfm_segments"),
    ("How well do we retain customers?", "question", "cohort_retention"),
    ("Which customers are we losing?", "question", "churn_risk"),
    ("Who has stopped buying from us?", "question", "churn_risk"),
    ("Which channel brings the most sales?", "question", "revenue_by_channel"),
    ("Which channel is most profitable?", "question", "margin_by_channel"),
    ("Which regions perform best?", "question", "revenue_by_region"),
    ("Which products make the most profit?", "question", "profit_by_product"),
    ("Are any products losing money?", "question", "profit_by_product"),
    ("Which category has the best margin?", "question", "margin_by_category"),
    ("Were there any unusual weeks?", "question", "anomalies"),
    ("What will sales be next quarter?", "question", "forecast"),
    ("Is my data clean?", "question", "data_health"),
    ("Help me plan marketing for next quarter", "strategy", "marketing_plan"),
    ("How should I split my ad budget?", "strategy", "marketing_plan"),
    ("How can we grow faster?", "strategy", "growth_plan"),
    ("What should we focus on to increase sales?", "strategy", "growth_plan"),
    ("How can we improve profit?", "strategy", "profit_plan"),
    ("How do we keep customers longer?", "strategy", "retention_plan"),
    ("Plan a win-back campaign", "strategy", "retention_plan"),
    ("Which products should we stock more or drop?", "strategy", "product_plan"),
    ("What risks should I worry about?", "strategy", "risk_review"),
    ("What data do I need to collect?", "readiness", None),
    ("Tell me a joke about cats", "none", None),
    ("What is the weather in Paris?", "none", None),
]

# Held-out set: written AFTER tuning, never used to adjust keywords. Honest accuracy estimate.
HELD_OUT = [
    ("What is the overall sales number so far?", "question", "kpi_summary"),
    ("Is revenue going up or down over the months?", "question", "revenue_trend"),
    ("Which items do customers purchase most often?", "question", "top_products"),
    ("Which of our products earn the least?", "question", "bottom_products"),
    ("How many people came back to buy a second time?", "question", "repeat_rate"),
    ("Which customers haven't ordered in a long time?", "question", "churn_risk"),
    ("Which sales channel gives the best margin?", "question", "margin_by_channel"),
    ("Does revenue differ between cities?", "question", "revenue_by_region"),
    ("Was there any strange jump in sales?", "question", "anomalies"),
    ("Can you predict next month's revenue?", "question", "forecast"),
    ("Where should I put my advertising money?", "strategy", "marketing_plan"),
    ("What can we do to make more money?", "strategy", "profit_plan"),
    ("How do I get customers to buy again?", "strategy", "retention_plan"),
    ("Who won the cricket match yesterday?", "none", None),
    ("Write me a poem", "none", None),
]

# Held-out set v2: written fresh after the synonym fix, for an honest estimate.
HELD_OUT_2 = [
    ("What is the total amount we have earned?", "question", "kpi_summary"),
    ("Which items are our best sellers?", "question", "top_products"),
    ("How are sales changing month by month?", "question", "revenue_trend"),
    ("Are there seasons when we sell more?", "question", "seasonality"),
    ("Which customers buy the most from us?", "question", "top_customers_pareto"),
    ("Which city should we focus on?", "question", "revenue_by_region"),
    ("Which products are not profitable?", "question", "profit_by_product"),
    ("Show me the clients we may lose", "question", "churn_risk"),
    ("How can we reduce our costs?", "strategy", "profit_plan"),
    ("What should our ad strategy be?", "strategy", "marketing_plan"),
    ("Which goods should we keep in stock?", "strategy", "product_plan"),
    ("What is the capital of France?", "none", None),
]


def evaluate(verbose=False, cases=None, detail=False):
    data, ok, wrong = catalog.load(), 0, 0
    cases = cases or CASES
    for q, kind, eid in cases:
        r = router.route_keywords(q, data)
        hit = r["kind"] == kind and (eid is None or eid in r["ids"][:1])
        ok += hit
        wrong += (not hit) and r["kind"] not in ("none", "readiness")   # confidently answered the wrong thing
        if verbose and not hit:
            print(f"MISS: {q!r} -> {r['kind']} {r['ids'][:2]} (expected {kind} {eid})")
    return (ok, len(cases), wrong) if detail else (ok, len(cases))


if __name__ == "__main__":
    ok, n = evaluate(verbose=True)
    print(f"Tuning set (offline keywords): {ok}/{n} = {ok / n:.0%}")
    ok, n = evaluate(verbose=True, cases=HELD_OUT)
    print(f"Held-out set 1 (seen while fixing synonyms): {ok}/{n} = {ok / n:.0%}")
    ok, n, wrong = evaluate(verbose=True, cases=HELD_OUT_2, detail=True)
    print(f"Held-out set 2 (unseen, offline keywords): {ok}/{n} = {ok / n:.0%} correct, "
          f"{wrong} confidently wrong, {n - ok - wrong} safely declined (offered closest options)")
