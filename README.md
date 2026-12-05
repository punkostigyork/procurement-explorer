# Public Procurement Explorer and Red-Flag Detector

A searchable website of Hungarian public tenders that computes corruption-risk
indicators, ranks tenders with an anomaly model, and shows buyer–supplier networks.
AI In Practice (BME MSc 2026), homework #48.

**Live demo:** _(Hugging Face Space URL, coming)_

## How to run locally
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make data    # ingest, clean, features
make model   # anomaly scores, network edges
make app     # streamlit run app.py
```

## Data
Source: OpenTender (Government Transparency Institute), Hungary export.
License: CC BY-NC-SA 4.0. Raw files are not committed; see `data/raw/`.

## Red-flag indicators
_(table: flag, definition, why it signals risk)_

## Anomaly model and evaluation
_(Isolation Forest setup; Spearman vs. CRI; single-bid lift in top 5%; top-10 review)_

## Limitations
These are risk indicators, not proof of corruption. _(coverage, missing data)_

## AI tools used and lessons learned
_(from NOTES.md: tools, key prompts, what had to be fixed by hand)_