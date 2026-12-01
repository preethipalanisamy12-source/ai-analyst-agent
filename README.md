# 📊 AI Analyst Agent

An assistant that lets a company **upload its data, ask business questions in plain English, and find out what data it is still missing**. If the data isn't enough for a question, it says what to collect, how to collect it, and roughly when to come back.

> Institute project built with AI assistance. All demo data is **synthetic**.

## Why it's built this way

| Design choice | Reason |
|---|---|
| **Question catalog** (`analyst/catalog.yaml`): 24 question types + 6 decision plans, planned up front | "Answer anything" fails in practice. A catalog defines the scope, the data each question needs, and the analysis behind it. |
| **pandas computes every number; the AI only explains** | Language models can invent figures. Here the numbers are always real calculations. |
| **Readiness engine** | Checks every question against your data and returns *what to collect, how, and when to return*. Most tools skip this step. |
| **Works offline; AI is optional** | Free-tier APIs have limits. Without a key the app still runs fully; a free key adds smarter matching and nicer wording. |
| **Privacy** | Only summary facts (never raw rows) are sent to the AI; customer-level tables are excluded. |

## How it works

```mermaid
flowchart LR
  A[Upload CSV/Excel] --> B[Profile and column mapping]
  B --> C[Readiness check per question]
  Q[User question] --> R[Router: AI or keywords]
  R --> D[Catalog entry or decision plan]
  C --> D
  D -->|ready| E[pandas analysis + chart]
  D -->|not ready| F[What to collect / when to return]
  E --> G[Explanation: AI or built-in text]
```

* **Decision questions** (e.g. "Help me plan marketing") run several analyses together (channel revenue, margin, seasonality...) and then recommend actions that cite those numbers.
* **Honest declines:** unmatched questions are never guessed; the app offers the closest catalog questions.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```
Open the sidebar and pick a sample dataset. No API key is needed.

## Deploy free (Streamlit Community Cloud)

1. Push this folder to a **public GitHub repo** (see `data/` and `.streamlit/secrets.toml.example` are included; the real `secrets.toml` is git-ignored).
2. Go to https://share.streamlit.io → *Create app* → choose the repo, branch `main`, main file `app.py`.
3. *(Optional)* In **App settings → Secrets**, add `GEMINI_API_KEY = "..."` (free key from https://aistudio.google.com/apikey) or `GROQ_API_KEY`. See `.streamlit/secrets.toml.example`.
4. Deploy. Share the URL.

## Project structure

```
app.py                  Streamlit interface (5 tabs)
analyst/catalog.yaml    The question catalog (scope of the project)
analyst/analyses.py     One tested pandas function per question
analyst/readiness.py    Data-readiness rules and collection plan
analyst/mapping.py      Detects what each column means
analyst/profiling.py    Data health check
analyst/router.py       Question -> catalog entry (AI or keywords)
analyst/llm.py          Optional Gemini / Groq calls
analyst/report.py       Downloadable Markdown report
make_sample_data.py     Generates the synthetic demo data
evaluate.py             Router accuracy evaluation
tests/test_core.py      Automated tests (pytest)
```

## Testing and evaluation

* `python -m pytest tests` → 10 tests: every question runs on the sample data, numbers match direct pandas calculations, planted patterns (a loss-making product, a bundle pair, a December peak) are found, readiness advice appears on the sparse dataset.
* `python evaluate.py` → router accuracy. Honest reading of the results:
  * 47/47 on the set used while tuning keywords (this is **not** a fair estimate).
  * **33% correct on 12 unseen questions with offline matching, but 0 confidently wrong:** it declines and offers the closest options rather than guessing. Offline matching is a safety net; the **AI router is meant for varied wording**.

## Known limitations (be upfront about these)

* The live AI path (Gemini/Groq) was tested with mocked responses only. After adding a key, ask a few paraphrased questions to confirm it works. Model names change, so `GEMINI_MODEL` / `GROQ_MODEL` can be overridden in secrets. If the call fails, the app falls back to offline mode.
* Handles one flat table (CSV/Excel). No live database connections yet.
* Forecast is a simple trend + seasonality baseline, not a full model.
* Margin = (revenue − cost) / revenue; ad spend is not in the data, so true channel ROI is not computed.
* Free-tier API limits and Streamlit's free resources can change.

## Ideas for later (your own upgrades)

Add new catalog questions (one YAML entry + one function), join multiple tables, add ad-spend data for true channel ROI, an A/B-test calculator, saved sessions, a stronger forecasting model.
