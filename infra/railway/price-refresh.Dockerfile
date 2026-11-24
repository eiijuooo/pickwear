FROM python:3.12-slim
WORKDIR /app
COPY requirements-m1a.txt requirements-m1b.txt requirements-m2.txt requirements-m3.txt requirements-m4.txt ./
RUN pip install --no-cache-dir -r requirements-m4.txt
COPY common ./common
COPY data_pipeline ./data_pipeline
COPY persona/persona_registry.json ./persona/persona_registry.json
COPY tools/price_refresh.py tools/price_refresh_job.py tools/price_catalog_handoff.py ./tools/
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AI_DISABLED=1
ENTRYPOINT ["python", "/app/tools/price_refresh_job.py"]
