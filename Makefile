PY ?= python

.PHONY: setup data model app test all

setup:
	$(PY) -m pip install -r requirements.txt

data:
	$(PY) -m pipeline.ingest
	$(PY) -m pipeline.clean
	$(PY) -m pipeline.features

model:
	$(PY) -m pipeline.model
	$(PY) -m pipeline.network
	$(PY) -m pipeline.explain

app:
	streamlit run app.py

test:
	$(PY) -m pytest -q

all: data model