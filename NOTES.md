# Working notes

Raw log of the work: tools, key prompts, decisions, and what had to be fixed by hand.
The README's "AI tools used and lessons learned" section is a summary of this file.

Tools:
- **Claude** (claude.ai chat, with file and code tools): planning, architecture, code
  drafting, debugging and reviewing results.
- **Kiro, OpenAI Codex and GitHub Copilot:** final testing and ongoing debugging
  throughout the project.

All code was run and checked locally in WSL Ubuntu (PyCharm Pro, Python 3.14 venv).

---

## 2026-12-05: Planning and setup

- **Prompt:** "I want you to plan the architecture of this homework and write it down to me"
  → architecture plan: OpenTender data, offline Python pipeline, red flags + CRI,
  Isolation Forest, Streamlit app, deployment, timeline to the Dec 7 deadline.
- **Decision:** primary source OpenTender (DIGIWHIST/GTI) Hungary export; fallbacks were
  the TED Search API and the GTI Mendeley dataset. Access confirmed the same evening.
- **Repo setup:** created by hand (I asked for suggestions, not a generated repo):
  folder structure, `.gitignore`, `requirements.txt`, `Makefile`, venv in WSL,
  PyCharm interpreter `/home/walle/projects/procurement-explorer/.venv/bin/python`.
- **Fixed by hand:**
  - Named the file `Docker` instead of `Dockerfile` → `git mv Docker Dockerfile`.
  - `git add .` run inside `data/raw/` (git-ignored) staged nothing → run git from
    the repo root, check `git status` before committing.
  - README code block broken by invisible characters in a copied snippet → retyped
    the fences.

## 2026-12-05: Data exploration

- **Download:** CSV export (chosen over NDJSON/JSON: flat, one row per lot, readable by
  DuckDB). 2.8 GB, one file per year, 2002–2026.
- **Scope decision:** 2021–2026. Coverage before about 2013 is thin (2002–2004 files are a
  few KB); recent years keep the in-browser download small (about 20 MB) and the analysis
  focused.
- **Exploration (`pipeline/explore.py`):** 182 columns; 2024 has 66,036 rows at
  tender × lot × bid level. Key fields have low missing rates (bid count 5.5%, bid deadline
  5.6%, call date 9%). OpenTender's own risk indicators are 68–100% empty, so the flags
  were computed independently.
- **Fixed by hand:**
  - DuckDB's newer API removed `fetchone()` on relations → `fetchall()[0][0]`.
  - Python 3.14 in the venv vs `python:3.11-slim` in the Dockerfile → aligned to 3.14.

## 2026-12-05: Cleaning (`pipeline/clean.py`)

- **Unit of analysis:** one row per award = lot × winning bidder; `AWARDED` lots only.
- **Fixed by hand:**
  - Empty result: with `all_varchar=true`, booleans are the raw strings `yes`/`no`, so
    `bid_isWinning = 'true'` matched nothing → found by grouping on raw values.
  - **Value double-counting:** totals of €18–22 bn per year looked too high. The top 15
    showed consortia (M100 road: 3 members × €594.8 M) and joint purchases (MÁV fuel:
    4 buyers × €566.6 M) counted once per row; two thirds of the value came from
    multi-winner rows. Fix: identify each bid by `bid_row_nr` and split its price across
    the rows sharing it. Totals dropped to €5.5–10.6 bn per year, a realistic scale.
  - Added `value_suspect` (above 100 × the median of the CPV division): marked, not
    removed. Most are real megaprojects; a €637 M "corrosion testing" is likely an error.
- **Result:** 101,252 awards, 35,223 tenders, single-bid rate 17–30% by year.

## 2026-12-05: Red flags (`src/flags.py`, `pipeline/features.py`)

- Six flags + CRI (share of computable flags raised), unit-tested with toy rows.
- **Implementation check:** our single-bid flag agrees 100% with OpenTender's indicator
  on 32,243 rows (same source field, so it checks the code, not the method).
- **Fixed by hand:**
  - Relative thresholds pooled across years inflated 2023 (short submission 30%) and 2025
    → thresholds per procedure type **and year**.
  - **2026 looked far riskier (CRI 0.25 vs 0.12–0.16).** Cause: the "no call published"
    flag jumped to 17% (2025) and 52% (2026). The flag fires exactly when no call date is
    linked; awards without a linked call rose from about 15% to 28% and 65%.
  - **Prompt:** "But is it not possible that the data is good and there were no calls
    published because of the government change in Hungary this April?" → tested by month:
    open procedures (which legally require a call) had 0–1% missing calls until May 2025,
    then 30–65%; Jan–Mar 2026 were already affected; May–June 2026 (after the new
    government took office) were *lower*. Hypothesis rejected: a source linkage gap
    starting June 2025. Flag cut at 2025-06-01 (cutoff by date, not year, to keep
    Jan–May 2025).
- **Result:** CRI flat across years (0.12–0.16); no-call coverage 83%.

## 2026-12-05: Anomaly model (`pipeline/model.py`)

- Isolation Forest (300 trees, contamination 5%, seed 42). Bid count and flags excluded
  from the inputs so they can serve as independent checks.
- **Run 1** (with missing-value indicators): ρ = 0.30, single-bid lift 1.53×, but the top 10
  was 7 rows of the same tender with a missing value: the model flagged data gaps.
- **Run 2** (indicators off): top 10 all negotiated procedures; open-only lift 0.41×: the
  model mostly rediscovered procedure type.
- **Ablation** (3 variants in one run):

  | Variant | Spearman vs CRI | Single-bid lift | Lift, open only | LogReg AUC 2025 |
  | --- | --- | --- | --- | --- |
  | A: missing indicators on | 0.338 | 1.816 | 0.921 (80 rows) | 0.776 |
  | **B: indicators off (final)** | **0.351** | **1.638** | 0.845 (334 rows) | 0.716 |
  | C: no procedure type | 0.117 | 0.625 | 0.541 | 0.685 |

- **Conclusion:** the forest isolates rarity (data gaps / unusual procedures / large
  construction projects), not risk as such. B is final, presented as a complementary
  "unusualness" ranking. Aggregate metrics are stable, but the top 10 changes with feature
  order, so it's shown as examples.
- **Fixed by hand:** a pasted line was cut in half (`SyntaxError: '{' was never closed`) →
  re-pasted the complete file.

## 2026-12-05: Network (`pipeline/network.py`)

- 44,872 buyer–supplier pairs; 7,198 buyers, 13,075 suppliers; 407 components, the largest
  has 95.1% of organizations; 324 isolated pairs and a few small closed clusters.
- **Fixed by hand:** the "most dependent buyers" list was full of small institutions with
  identical values: joint purchases split into many lots → dependency now counts
  **distinct tenders** (at least 10).
- **Known limitation:** value-based shares are dominated by single huge contracts
  (BKK bus lines, Magyar Földgáztároló's suspect €637 M).

## 2026-12-05: App and deployment

- Streamlit app: Overview, Tender explorer, Network, Model and method; shared cached data
  loading and sidebar filters (`src/data.py`).
- **Deployment, plan changed twice:**
  - Hugging Face Spaces (Docker) → since July 2026, Docker and Gradio Spaces need a paid
    plan; only static Spaces are free.
  - Vercel → free Hobby plan, but it cannot host a Streamlit server.
  - **Solution:** stlite runs the same Streamlit code in the browser (Pyodide 314 bundles
    pyarrow, so Parquet works); served as a static site on **GitHub Pages**. Needed
    `.nojekyll` (Jekyll skips `src/__init__.py`) and Parquet zstd compression.
  - Tested locally with `python -m http.server 8000`. Pages switched off and the repo kept
    private until submission.
- **Fixed by hand:**
  - PyVis dropped in favour of Plotly + NetworkX (fewer dependencies in the browser).
  - Supplier view crashed (`TypeError` in the selectbox): some suppliers have no name →
    fill with the ID; separate selectbox state per role.
  - Tender table: year → full award date (my request); tie-breaker in sorting (many CRI = 1.00).

## 2026-12-05/06: Explainability

- **Prompts:** "What would you add for better explainability?", "And should we not give
  more explainability to the network?"
- **Relationship types** (`src/relationships.py`, tested): Repeat winner / One large
  contract / Regular partner / Occasional, judged from the buyer's side. Repeat winners are
  5% of pairs, 15% of value, with the **highest mean CRI (0.182 vs 0.119 occasional)**:
  an independent confirmation, since the rule doesn't use the CRI. Edges are hoverable,
  with the relationship's story.
- **Per-award explanations** (`src/explain.py`, `pipeline/explain.py`, tested): percentile
  of six key features within similar awards (procedure type × CPV, fallback below 30
  peers). 98 peer groups; 58% of awards have at least one unusual feature. Example: SCADA
  system, decision period 714 days vs a typical 184; supplier share 64% vs a typical 1%.
  Framed as an approximation of the model.
- **Coverage / low evidence:** a CRI based on 2 or fewer flags is labelled "low evidence"
  (e.g. NEPTUN support: CRI 1.00 from only 2 of 6 flags).

## 2026-12-06: Polish and documentation

- `app.py` → `Overview.py` (sidebar label); line-chart y-axes start at 0; Makefile without
  the ingest step, plus a `serve` target; `pyvis` removed from requirements.
- README written: usage, method, evaluation, explainability, data-quality decisions,
  limitations, lessons learned.
- `.gitignore`: local AI-assistant config files (Claude Code, Codex, Kiro, Copilot).

## Throughout: testing and debugging with Kiro, Codex and GitHub Copilot

- Final testing and ongoing debugging were done with **Kiro**, **OpenAI Codex** and
  **GitHub Copilot**, alongside the work above.
- Using several assistants on the same code worked as a cross-check: an issue that one tool
  produced or missed could be caught by another, with the data outputs as the final arbiter.

## Still to do (submission, Dec 7)

- Make the repo public; turn GitHub Pages on (main, root); check the live URL loads.
- Submit the repo link and the URL on Moodle.
- Optional: 3-minute demo video.