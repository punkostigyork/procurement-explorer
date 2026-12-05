PY ?= python

.PHONY: setup data model app serve test all

setup:
	$(PY) -m pip install -r requirements.txt

# Raw data: download the OpenTender Hungary CSV export and unzip it into data/raw/
data:
	$(PY) -m pipeline.clean
	$(PY) -m pipeline.features

model:
	$(PY) -m pipeline.model
	$(PY) -m pipeline.network
	$(PY) -m pipeline.explain

app:
	streamlit run Overview.py

# The static, in-browser (stlite) version that GitHub Pages serves
serve:
	$(PY) -m http.server 8000

test:
	$(PY) -m pytest -q

all: data model