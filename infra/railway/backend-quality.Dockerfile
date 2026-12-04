FROM python:3.12-slim
WORKDIR /app
COPY requirements-m2.txt requirements-m3.txt requirements-m4.txt ./
RUN pip install --no-cache-dir -r requirements-m4.txt
COPY common ./common
COPY api_gateway ./api_gateway
COPY search_engine ./search_engine
COPY rec_models ./rec_models
COPY persona/persona_registry.json persona/presentation.json persona/style_registry.json ./persona/
COPY persona/policies ./persona/policies
COPY ct_pipeline ./ct_pipeline
COPY simulator ./simulator
COPY evaluation/*.py evaluation/*.jsonl ./evaluation/
COPY tools/import_bundle.py tools/bundle_common.py ./tools/
COPY infra/railway/runtime.py ./infra/railway/runtime.py
# Only an approved publication bundle is staged at this path by the release tool.
# It is immutable image content, not a patch to an operating container or volume.
COPY release-data ./release-data
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
ENTRYPOINT ["python", "/app/infra/railway/runtime.py"]
