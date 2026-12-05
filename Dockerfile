FROM python:3.14-slim

# Runs the app as a normal Streamlit server (alternative to the static GitHub Pages version)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --upgrade -r requirements.txt

COPY --chown=user . .

EXPOSE 8501
CMD ["streamlit", "run", "Overview.py", "--server.port=8501", "--server.address=0.0.0.0"]