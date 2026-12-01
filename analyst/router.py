"""Question router: decide which catalog entries a free-text question needs.

Two methods, same output:
  * keywords - offline, instant, deterministic (always available)
  * llm      - uses the free AI API to understand unusual wording; falls back
               to keywords if the API fails or returns something invalid
"""
import re
from analyst import llm

STOP = set("the a an of to in on for and or is are was were be do does did we our my me i you it this that what which who how "
           "can should would could will with by at from as about show tell give please much many".split())
READINESS_PHRASES = ["what data", "which data", "data do i need", "data should i collect", "what should i collect",
                     "need to collect", "what is missing", "what's missing", "how to collect", "start collecting",
                     "when can i come back", "what can i ask", "what can you do"]


# Everyday wording -> catalog wording (plain phrase replacement before matching)
SYNONYMS = {"items": "products", "item": "product", "cities": "region", "city": "region", "advertising": "ad",
            "ad money": "ad budget", "overall sales": "total sales", "sales number": "total sales",
            "second time": "buy again", "up or down": "growth", "earn the least": "sell the least",
            "haven t ordered": "stopped buying", "not ordered": "stopped buying", "purchase": "buy"}


def _norm(s):
    s = re.sub(r"[^a-z0-9/ ]+", " ", s.lower())
    for a, b in SYNONYMS.items():
        s = re.sub(r"\b" + a + r"\b", b, s)
    return s


def _tokens(s):
    return {t.rstrip("s") for t in _norm(s).split() if t not in STOP and len(t) > 2}


def _score(entry, q, qt, strategy=False):
    s = 0.0
    for kw in entry["keywords"]:
        if re.search(r"\b" + re.escape(_norm(kw).strip()), q):
            s += 2 + len(kw.split()) + (2 if strategy else 0)
    text = entry["title"] + " " + " ".join(entry["examples"])
    s += 0.5 * len(qt & _tokens(text))
    return s


def route_keywords(question, data):
    q, qt = " " + _norm(question) + " ", _tokens(question)
    if any(p in q for p in READINESS_PHRASES):
        return {"kind": "readiness", "ids": [], "method": "keywords", "confidence": 1.0}
    intents = sorted(((_score(e, q, qt), e["id"]) for e in data["questions"]), reverse=True)
    strats = sorted(((_score(e, q, qt, True), e["id"]) for e in data["strategies"]), reverse=True)
    top_i, top_s = intents[0], strats[0]
    if top_s[0] >= 4 and top_s[0] >= top_i[0]:
        return {"kind": "strategy", "ids": [top_s[1]], "method": "keywords", "confidence": min(1, top_s[0] / 10)}
    if top_i[0] >= 2.5:
        ids = [i for s, i in intents[:3] if s >= 2.5 and s >= 0.6 * top_i[0]]
        return {"kind": "question", "ids": ids, "method": "keywords", "confidence": min(1, top_i[0] / 8)}
    close = [i for s, i in (intents[:3] + strats[:2]) if s > 0]
    return {"kind": "none", "ids": close, "method": "keywords", "confidence": 0.0}


def route_llm(question, data, cfg):
    cat = "\n".join(f"{e['id']} | {e['title']} | e.g. {e['examples'][0]}" for e in data["questions"])
    strat = "\n".join(f"{e['id']} | {e['title']} | e.g. {e['examples'][0]}" for e in data["strategies"])
    system = ("You route business questions to an analysis catalog. Reply with ONLY JSON: "
              '{"kind": "question" | "strategy" | "readiness" | "none", "ids": [catalog ids], "confidence": 0-1}. '
              "Use kind=question with 1 to 3 ids for fact questions; kind=strategy with exactly 1 id for decisions/plans; "
              "kind=readiness if the user asks what data they need or what they can ask; kind=none if nothing fits. "
              "Use only ids from the lists.")
    reply = llm.complete(cfg, system, f"QUESTIONS CATALOG:\n{cat}\n\nSTRATEGIES:\n{strat}\n\nUSER QUESTION: {question}", temperature=0)
    out = llm.parse_json(reply)
    valid = {e["id"] for e in data["questions"]} | {e["id"] for e in data["strategies"]}
    ids = [i for i in out.get("ids", []) if i in valid][:3]
    kind = out.get("kind", "none")
    if kind in ("question", "strategy") and not ids:
        raise llm.LLMError("no valid ids")
    return {"kind": kind, "ids": ids, "method": "llm", "confidence": float(out.get("confidence", 0.7))}


def route(question, data, cfg=None):
    if cfg:
        try:
            return route_llm(question, data, cfg)
        except llm.LLMError as e:
            r = route_keywords(question, data)
            r["note"] = f"AI matching unavailable ({e}); used offline matching."
            return r
    return route_keywords(question, data)
