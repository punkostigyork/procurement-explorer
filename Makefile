data:
	python -m pipeline.ingest
	python -m pipeline.clean
	python -m pipeline.features
model:
	python -m pipeline.model
	python -m pipeline.network
app:
	streamlit run app.py
