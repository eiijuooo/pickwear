FROM python:3.12-slim
WORKDIR /app
COPY requirements-m2.txt requirements-m3.txt requirements-m4.txt ./
RUN pip install --no-cache-dir -r requirements-m4.txt
COPY common ./common
ENTRYPOINT ["python", "/app/common/operator_start.py"]
COPY search_engine ./search_engine
COPY rec_models ./rec_models
COPY api_gateway ./api_gateway
COPY ct_pipeline ./ct_pipeline
COPY persona ./persona
COPY evaluation/*.py evaluation/*.jsonl ./evaluation/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AI_DISABLED=1
CMD ["python","-m","ct_pipeline.monitor"]
