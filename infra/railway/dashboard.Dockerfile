FROM python:3.12-slim
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx-light openssl \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir streamlit==1.55.0 httpx==0.28.1 python-dotenv==1.2.4
COPY common/operator_client.py ./common/operator_client.py
COPY dashboard ./dashboard
COPY infra/railway/runtime.py ./infra/railway/runtime.py
COPY infra/railway/dashboard_start.py infra/railway/dashboard.conf.template ./infra/railway/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
ENV STREAMLIT_THEME_BASE=light STREAMLIT_THEME_PRIMARY_COLOR="#29574c" STREAMLIT_THEME_BACKGROUND_COLOR="#ffffff" STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR="#f6f6f4" STREAMLIT_THEME_TEXT_COLOR="#111614"
ENTRYPOINT ["python", "/app/infra/railway/dashboard_start.py"]
