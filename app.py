"""AI Analyst Agent - Streamlit app.  Run:  streamlit run app.py"""
from pathlib import Path
import pandas as pd
import streamlit as st

from analyst import analyses, catalog, llm, mapping, profiling, readiness, report, router

st.set_page_config(page_title="AI Analyst Agent", page_icon="📊", layout="wide")

DATA = Path(__file__).parent / "data"
SAMPLES = {"Sample: full e-commerce (24 months)": DATA / "sample_ecommerce_full.csv",
           "Sample: sparse (7 weeks, missing columns)": DATA / "sample_ecommerce_sparse.csv"}
ICON = {"ready": "✅ Ready", "needs_data": "🟠 Needs data", "needs_history": "🟡 Needs more history"}

cat = catalog.load()
ENTRIES, STRATS = cat["questions"], cat["strategies"]
BY_ID = {e["id"]: e for e in ENTRIES}
STRAT_BY_ID = {s["id"]: s for s in STRATS}
cfg = llm.get_config()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("📊 AI Analyst Agent")
    st.caption("Upload your business data, ask questions in plain English, and learn what data you still need.")
    source = st.radio("Data source", list(SAMPLES) + ["Upload my own file"])
    uploaded = None
    if source == "Upload my own file":
        uploaded = st.file_uploader("CSV or Excel file", type=["csv", "xlsx", "xls"])
    use_ai = st.toggle("Use AI for wording and matching", value=bool(cfg), disabled=not cfg)
    if cfg:
        st.caption(f"AI connected: {cfg['provider']} ({cfg['model']}). Only summary numbers are sent, never raw rows.")
    else:
        st.caption("Offline mode: no API key found. Everything works; answers use built-in wording.")
    st.divider()
    st.caption("Numbers are always computed with pandas. The AI only helps match your question and explain results.")


@st.cache_data(show_spinner=False)
def read_file(name, content):
    import io
    return pd.read_excel(io.BytesIO(content)) if name.lower().endswith(("xlsx", "xls")) else pd.read_csv(io.BytesIO(content))


raw, source_name = None, ""
if source in SAMPLES:
    raw, source_name = pd.read_csv(SAMPLES[source]), SAMPLES[source].name
elif uploaded is not None:
    try:
        raw, source_name = read_file(uploaded.name, uploaded.getvalue()), uploaded.name
    except Exception as e:
        st.sidebar.error(f"Could not read this file: {e}")

if st.session_state.get("source_key") != (source, source_name):      # new dataset: reset session
    st.session_state.update(source_key=(source, source_name), history=[], last=None, q="")

# ------------------------------------------------------------------ landing
if raw is None:
    st.title("📊 AI Analyst Agent")
    st.subheader("Your company data, explained in plain English")
    c1, c2, c3 = st.columns(3)
    c1.markdown("**1. Upload**\n\nDrop in a CSV or Excel file of your sales. The app checks data health and detects what each column means.")
    c2.markdown("**2. Ask**\n\nAsk simple questions or decision questions such as *\"Help me plan marketing\"*. Numbers come from real calculations.")
    c3.markdown("**3. Know what's missing**\n\nIf your data is not enough, you get what to collect, how, and when to come back.")
    st.info("Pick a sample dataset in the sidebar to try it now, or upload your own file.")
    st.stop()

# ------------------------------------------------------------------ prepare data
guess = mapping.guess_mapping(raw)
tab_health, tab_ask, tab_ready, tab_lib, tab_report = st.tabs(
    ["1 · Data health", "2 · Ask the analyst", "3 · What can I ask?", "4 · Question library", "5 · Report"])

with tab_health:
    st.subheader("Column mapping")
    st.caption("The app guessed what each column means. Fix anything wrong; this is the only setup step.")
    opts, user_map = ["— not available —"] + list(raw.columns), {}
    cols = st.columns(5)
    for i, (role, label) in enumerate(mapping.ROLES.items()):
        default = guess[role] if guess[role] in raw.columns else None
        choice = cols[i % 5].selectbox(label + (" *" if role in mapping.REQUIRED else ""), opts,
                                       index=opts.index(default) if default else 0, key=f"map_{role}_{source_name}")
        user_map[role] = None if choice == opts[0] else choice

std = mapping.standardize(raw, user_map)
prof = profiling.profile(raw, std)
checks = readiness.evaluate_all(ENTRIES, std)
n_ready = sum(c["status"] == "ready" for c in checks.values())

with tab_health:
    if not all(user_map.get(r) for r in mapping.REQUIRED):
        st.warning("Please map at least the **date** and **revenue** columns to unlock most analyses.")
    a, b, c, d = st.columns(4)
    a.metric("Rows", f"{prof['rows']:,}")
    b.metric("Columns", prof["cols"])
    c.metric("Data quality score", f"{prof['score']}/100")
    d.metric("Questions answerable", f"{n_ready} / {len(ENTRIES)}")
    if prof["span"]:
        st.caption(f"Period covered: {prof['span'][0]:%d %b %Y} to {prof['span'][1]:%d %b %Y} ({readiness.fmt_days(readiness.span_days(std))})")
    st.subheader("Issues found")
    for i in prof["issues"] or ["No major issues found."]:
        st.write("• " + i)
    with st.expander("Missing values by column"):
        st.dataframe(prof["missing_table"], width="stretch", hide_index=True)
    with st.expander("Preview of your data"):
        st.dataframe(raw.head(50), width="stretch")


# ------------------------------------------------------------------ answering
def show(res):
    st.markdown(f"#### {res['title']}")
    if res["chart"] is not None:
        st.plotly_chart(res["chart"], width="stretch")
    if res["table"] is not None:
        st.dataframe(res["table"], width="stretch", hide_index=True)


def offline_text(results, strategy):
    lines = ["**What the data shows**"] + [f"- {f}" for r in results for f in r["facts"][:3]]
    if strategy:
        lines += ["", "**Suggested actions (general playbook, check against the numbers above)**"] + [f"- {p}" for p in strategy["playbook"]]
    return "\n".join(lines)


def answer(question):
    ai = cfg if (cfg and use_ai) else None
    rt = router.route(question, cat, ai)
    out = {"q": question, "route": rt, "results": [], "missing": [], "text": "", "facts": [], "note": rt.get("note")}
    if rt["kind"] == "readiness":
        out["text"] = "Here is what your data can and cannot answer today. Open the **3 · What can I ask?** tab for the full plan."
        return out
    if rt["kind"] == "none":
        out["suggestions"] = [BY_ID[i]["examples"][0] if i in BY_ID else STRAT_BY_ID[i]["examples"][0] for i in rt["ids"]]
        out["text"] = ("I couldn't match that to something I can analyse reliably, and I never guess. "
                       + ("Did you mean one of these? Click to run it. " if out["suggestions"] else "")
                       + "You can also rephrase, or browse the **4 · Question library** tab. "
                       + ("" if (cfg and use_ai) else "(Connecting a free AI key lets me understand much more varied wording.)"))
        return out
    strategy = STRAT_BY_ID[rt["ids"][0]] if rt["kind"] == "strategy" else None
    ids = strategy["uses"] if strategy else rt["ids"]
    for i in ids:
        e, c = BY_ID[i], checks[i]
        if c["status"] == "ready":
            out["results"].append(analyses.run(e["fn"], std))
        else:
            out["missing"].append(f"{e['title']}: {c['message']}")
    out["facts"] = [f for r in out["results"] for f in r["facts"]]
    if not out["results"]:
        out["text"] = "Your data can't answer this yet. Here is what's needed:"
        return out
    out["text"] = None
    if ai:
        try:
            out["text"] = llm.narrate(ai, question, out["results"], strategy["goal"] if strategy else None,
                                      "; ".join(out["missing"]) or None)
        except llm.LLMError as e:
            out["note"] = f"AI wording unavailable ({e}); showing built-in summary."
    out["text"] = out["text"] or offline_text(out["results"], strategy)
    return out


with tab_ask:
    st.subheader("Ask a question")
    ready_examples = [e["examples"][0] for e in ENTRIES if checks[e["id"]]["status"] == "ready" and e["id"] != "data_health"][:30]
    pick = [ready_examples[i] for i in (0, 4, 8, 12, 16) if i < len(ready_examples)]
    pick += [s["examples"][0] for s in STRATS[:2]]

    def set_q(t):
        st.session_state.q, st.session_state.run = t, True

    st.caption("Try one:")
    cols = st.columns(len(pick) or 1)
    for col, t in zip(cols, pick):
        col.button(t, key="ex_" + t, on_click=set_q, args=(t,), width="stretch")
    st.text_input("Or type your own question", key="q", placeholder="e.g. Which products are losing money? / Help me plan marketing")
    go = st.button("Analyze", type="primary")
    if (go or st.session_state.pop("run", False)) and st.session_state.q.strip():
        with st.spinner("Analysing..."):
            res = answer(st.session_state.q.strip())
        st.session_state.last = res
        st.session_state.history.append({"q": res["q"], "answer": res["text"] or "", "facts": res["facts"],
                                         "missing": res["missing"]})
    last = st.session_state.last
    if last:
        st.divider()
        st.markdown(f"**Question:** {last['q']}")
        if last["note"]:
            st.caption(last["note"])
        st.markdown(last["text"])
        for t in last.get("suggestions", []):
            st.button(t, key="sg_" + t, on_click=set_q, args=(t,))
        for r in last["results"]:
            show(r)
        if last["missing"]:
            st.warning("**Not available with your current data**\n\n" + "\n".join(f"- {m}" for m in last["missing"]))
        with st.expander("How I got this answer (for transparency)"):
            rt = last["route"]
            st.write(f"Matched as **{rt['kind']}** → `{', '.join(rt['ids']) or 'none'}` using **{rt['method']}** matching.")
            st.write("Every number above is calculated with pandas on your data. Key figures used:")
            for f in last["facts"]:
                st.write("• " + f)

with tab_ready:
    st.subheader("What your data can answer today")
    st.progress(n_ready / len(ENTRIES), text=f"{n_ready} of {len(ENTRIES)} question types are ready")
    plan = readiness.collection_plan(ENTRIES, checks)
    if plan:
        st.markdown("### Data collection plan (biggest unlocks first)")
        for p in plan:
            with st.expander(f"Add **{p['name']}** → unlocks {p['unlocks']} more question(s)"):
                st.write(f"**How to collect:** {p['how']}")
                st.write("**Unlocks:** " + "; ".join(p["questions"]))
    waiting = [(e, checks[e["id"]]) for e in ENTRIES if checks[e["id"]]["status"] == "needs_history"]
    if waiting:
        st.markdown("### Waiting for more history")
        for e, c in sorted(waiting, key=lambda x: x[1]["return_days"]):
            st.write(f"• **{e['title']}**: {c['message']}")
    rows = [{"Category": e["category"], "Question type": e["title"], "Status": ICON[checks[e["id"]]["status"]],
             "Details": "" if checks[e["id"]]["status"] == "ready" else checks[e["id"]]["message"]} for e in ENTRIES]
    st.markdown("### Full status")
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

with tab_lib:
    st.subheader("Everything this analyst can answer")
    st.caption("The question catalog is the project's planned scope: each entry defines the data it needs and the analysis it runs.")
    for category in cat["categories"]:
        with st.expander(category):
            for e in [x for x in ENTRIES if x["category"] == category]:
                st.markdown(f"**{e['title']}**  \n*Examples:* " + " · ".join(f"“{x}”" for x in e["examples"])
                            + f"  \n*Needs:* {', '.join(e['requires']) or 'nothing'}"
                            + (f" · {readiness.fmt_days(e['min_days'])} of history" if e["min_days"] else ""))
    with st.expander("Decision questions (strategy mode)"):
        for s in STRATS:
            st.markdown(f"**{s['title']}**  \n*Examples:* " + " · ".join(f"“{x}”" for x in s["examples"])
                        + "  \n*Combines:* " + ", ".join(BY_ID[u]["title"] for u in s["uses"]))

with tab_report:
    st.subheader("Download your session report")
    md = report.build(source_name, prof, checks, ENTRIES, st.session_state.history)
    st.download_button("Download report (Markdown)", md, file_name="analyst_report.md", mime="text/markdown")
    st.code(md, language="markdown")
