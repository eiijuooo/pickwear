FROM golang:1.24.8-alpine AS build
RUN apk add --no-cache git ca-certificates
ENV CGO_ENABLED=0
RUN go install github.com/minio/minio@RELEASE.2025-10-15T17-29-55Z

FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir boto3==1.44.3 python-dotenv==1.2.4
COPY --from=build /go/bin/minio /usr/local/bin/minio
COPY common/object_store.py ./common/object_store.py
COPY tools/import_bundle.py tools/bundle_common.py ./tools/
COPY infra/railway/minio-start.py ./infra/railway/minio-start.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/app/infra/railway/minio-start.py"]
