FROM python:3.12-slim
WORKDIR /app
COPY requirements-m0.txt requirements-m1a.txt requirements-m1b.txt ./
RUN pip install --no-cache-dir -r requirements-m1b.txt
COPY common ./common
COPY data_pipeline ./data_pipeline
COPY persona ./persona
ENTRYPOINT ["python", "-u", "-m", "data_pipeline.run_images"]
