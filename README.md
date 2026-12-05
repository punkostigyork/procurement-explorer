# Hungarian Public Procurement Explorer and Red-Flag Detector

A searchable website of Hungarian public tenders (2021–2026) that computes corruption-risk
indicators, ranks awards with an anomaly model, explains why individual awards and
buyer–supplier relationships stand out, and shows buyer–supplier networks.

*AI In Practice, BME MSc 2026: homework #48.*

**Live demo:** https://punkostigyork.github.io/procurement-explorer/
(the app runs entirely in your browser; the first load takes 20–40 seconds while Python starts)

New to the site? Start with the **How to use** page in the app's sidebar: guided
walkthroughs, how to read every number, and a glossary.

> These are **risk indicators**, not evidence of corruption. A flagged tender is a reason to
> look closer, nothing more.

---

## What it does

| Page | What you can do |
| --- | --- |
| **Overview** | Headline numbers and yearly trends of contract value, single bidding, the risk index and each red flag. Sidebar filters by year, procedure type, buyer type, market (CPV) and minimum risk. |
| **How to use** | Guided walkthroughs, how to read the scores and colours, and a glossary of procedure types and terms. |
| **Tender explorer** | Search titles, buyers and suppliers; sort by risk, anomaly score, value or date; open an award to see its facts, which flags fired, **why it is unusual compared with similar awards**, and a link to the official notice. Download results as CSV. |
| **Network** | Pick any buyer or supplier and see its partners as an interactive graph. Edges are colored by risk and **typed** (repeat winner, one large contract, regular partner, occasional); hover an edge for the relationship's story. Lists small isolated clusters of organizations that only contract with each other. |
| **Model and method** | Indicator definitions, the anomaly model's evaluation, an ablation study, the top 10 anomalies, data-quality decisions and limitations. |

**Scale:** 101,252 awards (lot × winning supplier) from 35,223 tenders, about €44.7 billion;
7,198 buyers and 13,075 suppliers.

### Screenshots

| Overview | Award detail | Network |
| --- | --- | --- |
| ![Overview](docs/img/overview.png) | ![Award detail](docs/img/tender-detail.png) | ![Network](docs/img/network.png) |

### How the brief maps to the implementation

| Brief (#48) | Implementation |
| --- | --- |
| Searchable website of EU and Hungarian public tenders | Hungarian tenders published both at EU level (TED, above threshold) and nationally, as combined by OpenTender. Other EU countries are out of scope. |
| Single-bid tenders | `flag_single_bid` |
| Short deadlines | `flag_short_submission` (shortest 10% of call-to-deadline periods, same procedure type and year) |
| Repeat winners | `flag_concentration` (supplier holds over 50% of a buyer's spending) and the **"Repeat winner"** relationship type on the Network page |
| Anomaly detection | Isolation Forest with evaluation and ablation |
| Supplier–buyer network graphs | Network page (Plotly + NetworkX) |

---

## Architecture

All heavy work runs **offline** in a Python pipeline. It writes small Parquet files (about
20 MB) that are committed to the repo. The website is **static**: GitHub Pages serves the
files, and the Streamlit app runs inside the visitor's browser through stlite (Python compiled
to WebAssembly), so there is no server.

### Data pipeline

```mermaid
flowchart LR
    RAW[("OpenTender Hungary CSV<br/>2021-2026, 1.45 GB")]
    CLEAN["clean.py<br/>one row per award<br/>value split, name normalization"]
    AWARDS[("data/interim/<br/>awards.parquet")]
    FEAT["features.py<br/>6 red flags + CRI"]
    TENDERS[("tenders.parquet")]
    MODEL["model.py<br/>Isolation Forest<br/>evaluation + ablation"]
    NET["network.py<br/>buyer-supplier graph<br/>relationship types"]
    EXPL["explain.py<br/>peer percentiles"]
    SCORES[("scores.parquet<br/>eval.json")]
    GRAPH[("edges.parquet<br/>nodes.parquet")]
    EXPLS[("explanations.parquet")]

    RAW --> CLEAN --> AWARDS --> FEAT --> TENDERS
    TENDERS --> MODEL --> SCORES
    TENDERS --> NET --> GRAPH
    TENDERS --> EXPL --> EXPLS
```

### Web app

```mermaid
flowchart LR
    USER(("Visitor"))
    PAGES["GitHub Pages<br/>static files"]
    INDEX["index.html<br/>stlite loader"]
    PYODIDE["Pyodide<br/>Python in the browser"]
    APP["Streamlit app<br/>Overview, How to use,<br/>Tender explorer, Network,<br/>Model and method"]
    DATA[("data/processed/<br/>Parquet + eval.json")]
    CODE["Overview.py, pages/, src/"]

    USER --> PAGES --> INDEX --> PYODIDE --> APP
    DATA --> INDEX
    CODE --> INDEX
```

---

## How to run it

### Requirements
Python 3.14 (tested), on Linux / WSL.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Data
Download the **Hungary CSV export** from [opentender.eu](https://opentender.eu)
(Government Transparency Institute) and unzip it into `data/raw/`
(files named `data-hu-2021.csv` … `data-hu-2026.csv`). Raw files are not committed.
The processed data the app needs is committed in `data/processed/` (about 20 MB), so the
app runs without re-running the pipeline.

### Pipeline
```bash
make data    # clean.py (awards), features.py (red flags, CRI)
make model   # model.py (Isolation Forest + evaluation), network.py, explain.py
make test    # unit tests for flags, relationship types and explanations
```

### App
```bash
make app     # Streamlit server: http://localhost:8501
make serve   # the static in-browser (stlite) version, as on GitHub Pages: http://localhost:8000
```

A `Dockerfile` is included to run the app as a normal Streamlit server in a container.

### Repository structure
```text
Overview.py                 # Streamlit entry page
pages/                      # How to use, Tender explorer, Network, Model and method
src/                        # data loading, flags, relationship types, explanations
pipeline/                   # clean, features, model, network, explain, explore
tests/                      # pytest unit tests
data/processed/             # Parquet files and eval.json used by the app
docs/img/                   # screenshots for this README
index.html, .nojekyll       # static deployment with stlite on GitHub Pages
NOTES.md                    # working log (source of the lessons-learned section)
```

---

## Method

### Data
OpenTender Hungary export, **2021–2026** (2026 runs to the November export). The export starts
in 2002, but coverage is thin before about 2013; recent years keep the in-browser download
small and the analysis focused. Each row is one **award**: an awarded lot and its winning
supplier (only `AWARDED` lots, winning bids).

### Red flags and the risk index (CRI)

| Flag | Definition |
| --- | --- |
| Single bid | Only one bid received |
| Non-open procedure | Negotiated (with or without publication), outright award, approaching bidders, other |
| No call published | No call for tender published (source indicator; not computed from June 2025, see below) |
| Short submission period | Shortest 10% of call-to-deadline periods within the same procedure type and year |
| Unusual decision period | Shortest or longest 10% of deadline-to-award periods, same procedure type and year |
| Concentrated buyer–supplier tie | Supplier holds over 50% of the buyer's spending; buyer has at least 3 tenders |

The **CRI** is the share of *computable* flags that are raised (0 to 1), so missing data lowers
coverage, not the score. Awards whose CRI rests on 2 or fewer flags are labelled
**low evidence** in the app.

### Anomaly model (the analysis component)
- **Isolation Forest** (scikit-learn, 300 trees, 5% contamination, seed 42) on 77 features:
  log value, submission and decision periods, the supplier's share of the buyer's spending,
  buyer concentration (HHI), number of winners, award month, procedure type, market and buyer
  type. **Bid count and the flags are not inputs**, so they can serve as independent checks
  (there are no ground-truth corruption labels).
- **Evaluation:**

| Metric | Value |
| --- | --- |
| Spearman ρ, anomaly score vs CRI | 0.35 |
| Single-bid rate, top 5% anomalies vs overall | 39.2% vs 24.7% (lift **1.64×**) |
| Single-bid lift within open procedures only | 0.85× |
| Logistic regression predicting single bid (train 2021–2024, test 2025), ROC-AUC | 0.72 |

- **Ablation** over three feature sets showed what the forest actually isolates: with
  missing-value indicators, **data gaps**; without them, **unusual procedure types** (final
  model, best agreement with the CRI); without procedure type, **large construction projects**
  (single-bid lift falls to 0.63×).
- **Conclusion:** the anomaly score is a **complementary "unusualness" ranking**, not a
  corruption detector. Its top 5% are single-bid 1.6× as often as average, but within open
  procedures it does not beat the rules. The aggregate metrics are stable; the exact top-10
  list changes with small settings such as feature order.

### Explainability
- **Awards:** for six key features, each award's percentile within **similar awards** (same
  procedure type and market; fallback to procedure type if fewer than 30 peers). The app shows
  the up to three most extreme features as sentences, e.g. *"Decision period: 714 days, longer
  than 98% of similar awards (typical: 184 days)"*. 58% of awards have at least one unusual
  feature. This is a plain-language approximation; the model weighs all features together.
- **Relationships:** each buyer–supplier pair gets a rule-based type, judged from the buyer's
  side: **Repeat winner** (≥ 3 tenders and ≥ 10% of the buyer's tenders), **One large
  contract** (≤ 2 tenders but ≥ 20% of the buyer's spending), **Regular partner**,
  **Occasional**. Repeat winners are 5% of pairs and 15% of value, and have the **highest mean
  CRI (0.18 vs 0.12 for occasional ties)**, an independent confirmation, since the rule does
  not use the CRI.

### Data-quality decisions
- **Consortia and joint purchases:** a bid's price was first counted once per consortium member
  and per joint buyer, which inflated totals about twofold. Each bid's price is now split evenly
  across the rows that share it.
- **Suspect values:** awards above 100× the median of their CPV division are marked, not
  removed. Most are real megaprojects; a few look like data errors.
- **Per-year thresholds:** short-submission and decision-period flags compare tenders within
  the same procedure type *and year*; pooled thresholds had inflated 2023 and 2025.
- **No-call flag cut at June 2025:** from that month, open procedures (which legally require a
  call) lack a linked call in 30–65% of cases while the open-procedure share stays stable. That
  points to a source linkage gap. The hypothesis of a policy change after the 2026 change of
  government was tested against the monthly data and rejected: the break predates it, and
  May–June 2026 were *lower*.
- **Dependency uses distinct tenders:** joint purchases split into many lots made small
  institutions look fully dependent on one supplier.

### Limitations
- Risk indicators are not evidence of wrongdoing; some single bidding is structural (e.g.
  energy markets with few licensed suppliers).
- Coverage is limited to what OpenTender links and publishes; recent call notices are
  incompletely linked.
- Organization matching relies on source IDs and normalized names, without full entity
  resolution.
- Value-based concentration is sensitive to single very large or erroneous contracts; the
  concentration flag needs at least 3 tenders per buyer.
- The anomaly model has no labels; its evaluation relies on proxies.

---

## Deployment
The app is a **static site on GitHub Pages** using **stlite**: the same Streamlit code runs in
the visitor's browser (Python compiled to WebAssembly via Pyodide), so no server is needed.
`index.html` mounts the Python files and the processed data; `.nojekyll` stops GitHub Pages
from skipping `src/__init__.py`.

---

## AI tools used and lessons learned

### Tools
- **Claude (claude.ai chat, with file and code tools):** planning and architecture, data
  exploration scripts, pipeline and app code, debugging, and reviewing results.
- **Kiro, OpenAI Codex and GitHub Copilot:** final testing and ongoing debugging throughout
  the project. Using several assistants on the same code worked as a cross-check, with the
  data outputs as the final arbiter.

### Key prompts
- *"I want you to plan the architecture of this homework and write it down to me"*: produced
  the architecture plan (data sources, pipeline, indicators, model, app, timeline).
- Pasting raw outputs (`explore_output.txt`, missing-value rates, per-year tables) and asking
  for the next step: column mapping and design decisions were made from the real data, not
  assumed.
- *"But is it not possible that the data is good and there were no calls published because of
  the government change in Hungary this April?"*: led to the monthly test that rejected the
  hypothesis.
- *"Should we not add a more detailed date?"*, *"Should we not give more explainability to the
  network?"*, *"Is there a detailed description of how someone should use the site?"*: drove
  the award-date column, the relationship types, the per-award explanations and the
  How to use page.
- *"Always give me the whole files"*: complete files instead of snippets avoided
  copy-paste errors.

### What had to be fixed by hand (and what I learned)
| Problem | Fix / lesson |
| --- | --- |
| File named `Docker` instead of `Dockerfile`; `git add .` run inside `data/raw/` | `git mv`; run git from the repo root and check `git status` |
| DuckDB's newer API removed `fetchone()`; Python 3.14 locally vs 3.11 in Docker | Use `fetchall()`; keep runtime versions aligned |
| Booleans stored as `yes`/`no` in the raw CSV: the filter silently matched nothing | Inspect raw values before filtering |
| Contract value counted once per consortium member and joint buyer (totals ≈ 2× too high) | Split each bid's price across its rows; sanity-check totals against known scale |
| Relative thresholds pooled across years inflated some years | Compute thresholds per procedure type and year |
| 2026 looked far riskier: OpenTender's call-notice linkage breaks from June 2025 | Monthly check, the flag is cut there; a plausible alternative explanation was tested, not assumed |
| Isolation Forest first flagged data gaps, then mostly rare procedure types | Ablation study; present the score honestly as an "unusualness" ranking |
| Joint purchases made small institutions look 100% dependent on one supplier | Count distinct tenders, not contracts |
| Hugging Face made Docker/Gradio Spaces paid (July 2026); Vercel cannot host a Streamlit server | Run the same Streamlit app in the browser with stlite on GitHub Pages |
| A copy-paste cut a line in half (`SyntaxError`) | Shorter lines; always paste complete files |
| Supplier view crashed on organizations with no name | Fill missing names with their ID; separate widget state per role |

**Main lesson:** the AI was fast at producing code and plausible designs, but nearly every
substantive problem was found by **checking outputs against the data**: totals, rates per year,
per-month breaks, top-10 lists. The most valuable prompts were the ones that pasted real results
back and asked "does this make sense?"

**Time spent:** about <N> hours.

---

## Data source and license
Data: [OpenTender](https://opentender.eu), Government Transparency Institute (DIGIWHIST),
Hungary export, licensed **CC BY-NC-SA 4.0**. The processed data in this repository is derived
from it and shared under the same license for non-commercial use.