FROM python:3.12-slim
WORKDIR /app
COPY requirements-m2.txt requirements-m3.txt requirements-m4.txt ./
RUN pip install --no-cache-dir -r requirements-m4.txt
COPY common ./common
COPY search_engine ./search_engine
COPY rec_models ./rec_models
COPY api_gateway ./api_gateway
COPY persona/persona_registry.json ./persona/persona_registry.json
COPY persona/presentation.json ./persona/presentation.json
COPY persona/style_registry.json ./persona/style_registry.json
COPY persona/policies ./persona/policies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "api_gateway.app:app", "--host", "0.0.0.0", "--port", "8000"]
