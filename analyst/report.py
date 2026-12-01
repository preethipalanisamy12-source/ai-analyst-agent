"""Builds a downloadable Markdown summary of the session."""
from datetime import date


def build(source_name, prof, checks, entries, history):
    ready = sum(1 for c in checks.values() if c["status"] == "ready")
    lines = [f"# AI Analyst Report", f"*Generated {date.today():%d %b %Y} from `{source_name}`*", "",
             "## Data overview",
             f"- Rows: {prof['rows']:,} | Columns: {prof['cols']} | Data quality score: {prof['score']}/100",
             f"- Questions answerable now: {ready} of {len(entries)}"]
    if prof["span"]:
        lines.append(f"- Period covered: {prof['span'][0]:%d %b %Y} to {prof['span'][1]:%d %b %Y}")
    for i in prof["issues"]:
        lines.append(f"- Data issue: {i}")
    lines += ["", "## Questions and answers"]
    if not history:
        lines.append("_No questions asked yet._")
    for h in history:
        lines += ["", f"### {h['q']}", h["answer"], "", "**Key numbers**"] + [f"- {f}" for f in h["facts"]]
        if h.get("missing"):
            lines += ["", "**Not yet answerable (data needed)**"] + [f"- {m}" for m in h["missing"]]
    lines += ["", "---", "Numbers are computed with pandas from the uploaded data; AI is used only for wording."]
    return "\n".join(lines)
