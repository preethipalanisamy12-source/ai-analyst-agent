"""Optional AI layer (free tiers: Google Gemini or Groq).

The app works fully WITHOUT a key (offline mode). With a key, the AI is used
for two things only: (1) matching a free-text question to the catalog and
(2) explaining results in plain language. It never computes numbers, and it
only receives summary facts, never raw data rows.
"""
import json
import os
import re
import requests


class LLMError(Exception):
    pass


def _secret(name):
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.environ.get(name)


def get_config():
    if _secret("GEMINI_API_KEY"):
        return {"provider": "gemini", "key": _secret("GEMINI_API_KEY"),
                "model": _secret("GEMINI_MODEL") or "gemini-2.5-flash"}
    if _secret("GROQ_API_KEY"):
        return {"provider": "groq", "key": _secret("GROQ_API_KEY"),
                "model": _secret("GROQ_MODEL") or "llama-3.3-70b-versatile"}
    return None


def complete(cfg, system, prompt, temperature=0.2, timeout=40):
    try:
        if cfg["provider"] == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent"
            r = requests.post(url, headers={"x-goog-api-key": cfg["key"]}, timeout=timeout, json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": temperature}})
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=timeout,
                          headers={"Authorization": f"Bearer {cfg['key']}"},
                          json={"model": cfg["model"], "temperature": temperature,
                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:                       # network, quota (429), bad key, bad model name...
        raise LLMError(str(e)[:200]) from e


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise LLMError("no JSON in reply")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise LLMError("bad JSON") from e


NARRATE_SYSTEM = (
    "You are a senior business data analyst advising a small-company owner who is not technical. "
    "Use ONLY the numbers in the EVIDENCE. Never invent or estimate figures. If the evidence cannot answer "
    "the question, say so plainly. Write in simple language, under 250 words, in this format:\n"
    "**Answer** - 2 or 3 sentences that directly answer the question.\n"
    "**Evidence** - 3 to 5 bullets quoting the key numbers.\n"
    "**Recommended actions** - ONLY if the question asks for a decision or plan: 3 to 5 prioritised, concrete steps, "
    "each tied to a number from the evidence.\n"
    "**Caveats** - 1 or 2 honest limits (data gaps, short history, correlation is not causation).")


def narrate(cfg, question, results, goal=None, missing_note=None):
    ev = []
    for r in results:
        ev.append(f"## {r['title']}\n" + "\n".join(f"- {f}" for f in r["facts"]))
        t = r.get("table")
        if t is not None and "Customer" not in t.columns and "customer" not in t.columns:
            ev.append(t.head(8).to_csv(index=False))
    prompt = f"QUESTION: {question}\n"
    if goal:
        prompt += f"TASK: {goal}\n"
    if missing_note:
        prompt += f"DATA NOT AVAILABLE (mention as a caveat): {missing_note}\n"
    prompt += "\nEVIDENCE:\n" + "\n".join(ev)
    return complete(cfg, NARRATE_SYSTEM, prompt)
