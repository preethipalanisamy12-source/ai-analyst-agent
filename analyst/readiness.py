"""Readiness engine: can each catalog question be answered with THIS data?

For every question it checks (1) are the needed columns present and filled,
(2) is there enough history/rows. If not, it says what to collect, how, and
roughly when to come back. Rules are deterministic, so advice is consistent.
"""
import math
from analyst.mapping import ROLES

COLLECT_HINTS = {
    "date": "Make sure every sale is saved with its date (most billing/POS systems have this; export it).",
    "revenue": "Export the sale amount for every order line from your billing or e-commerce platform.",
    "order_id": "Export the order/invoice number so lines of the same order can be grouped.",
    "customer": "Capture a customer ID at checkout (login, phone number or email can be turned into an ID).",
    "product": "Export the product or SKU name for each order line.",
    "category": "Add a product-category column to your product list and join it to sales.",
    "channel": "Record where each customer came from: add UTM tags to ad/email links, or ask 'How did you hear about us?' at checkout.",
    "region": "Record the delivery or store location (city/state) for each order.",
    "cost": "Get unit cost (purchase price or COGS) per product from supplier invoices or accounting software and multiply by quantity.",
    "quantity": "Export the number of units on each order line.",
}


def fmt_days(days):
    days = max(1, int(math.ceil(days)))
    if days < 14:
        return f"{days} days"
    if days < 60:
        return f"{round(days / 7)} weeks"
    return f"{round(days / 30)} months"


def span_days(std):
    if "date" not in std or std["date"].notna().sum() == 0:
        return 0
    return int((std["date"].max() - std["date"].min()).days) + 1


def _role_ok(std, role, min_fill=0.5):
    return role in std.columns and std[role].notna().mean() >= min_fill


def check(entry, std):
    """Return status: ready | needs_data | needs_history, plus an explanation."""
    missing = [r for r in entry["requires"] if not _role_ok(std, r)]
    days, rows = span_days(std), len(std)
    out = {"id": entry["id"], "missing": missing, "status": "ready", "message": "Ready to answer.", "return_days": 0}
    if missing:
        need = max(entry["min_days"], 14)
        out.update(status="needs_data", return_days=need)
        names = ", ".join(ROLES[m].split(" (")[0].lower() for m in missing)
        out["message"] = (f"Missing: {names}. Start collecting it now, then come back after about "
                          f"{fmt_days(need)} so there is enough history.")
        return out
    if entry["min_days"] and days < entry["min_days"]:
        remaining = entry["min_days"] - days
        out.update(status="needs_history", return_days=remaining)
        out["message"] = (f"Needs at least {fmt_days(entry['min_days'])} of history (you have {fmt_days(days)}). "
                          f"Come back in about {fmt_days(remaining)}.")
        return out
    if rows < entry["min_rows"]:
        per_day = rows / max(days, 1)
        remaining = math.ceil((entry["min_rows"] - rows) / per_day) if per_day > 0 else 14
        out.update(status="needs_history", return_days=remaining)
        out["message"] = (f"Needs at least {entry['min_rows']} rows (you have {rows}). "
                          f"At your current pace, come back in about {fmt_days(remaining)}.")
    return out


def evaluate_all(entries, std):
    return {e["id"]: check(e, std) for e in entries}


def collection_plan(entries, checks):
    """Which missing columns would unlock the most questions? (ranked)"""
    unlock = {}
    for e in entries:
        c = checks[e["id"]]
        if c["status"] == "needs_data":
            for r in c["missing"]:
                unlock.setdefault(r, []).append(e["title"])
    plan = [{"role": r, "name": ROLES[r].split(" (")[0], "unlocks": len(t), "questions": t,
             "how": COLLECT_HINTS[r]} for r, t in unlock.items()]
    return sorted(plan, key=lambda p: -p["unlocks"])
