# Application image: pipeline, dashboard and API. Contains code only: no data, no trained models, no credentials.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# OpenMP runtime, needed by LightGBM
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY .streamlit .streamlit
COPY config config
COPY database database
COPY ingestion ingestion
COPY scripts scripts
COPY models models
COPY api api
COPY dashboard dashboard
COPY run_pipeline.py .

# The folders the pipeline writes to belong to the app user; compose mounts volumes over them
RUN useradd --create-home app \
    && mkdir -p database/data artifacts reports \
    && chown -R app:app database/data artifacts reports
USER app

EXPOSE 8000 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.address=0.0.0.0", "--server.headless=true"]
