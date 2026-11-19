"""S3-compatible storage; credentials are loaded from the project .env only."""
import hashlib
import os
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
STORE_TIMEOUT_SECONDS = 10
STORE_ATTEMPTS = 3


class StoreUnavailable(RuntimeError):
    pass


def settings(env_file=None):
    values = dotenv_values(env_file or ROOT / ".env", encoding="utf-8-sig")
    required = ("OBJECT_STORE_ENDPOINT", "OBJECT_STORE_BUCKET",
                "OBJECT_STORE_ACCESS_KEY", "OBJECT_STORE_SECRET_KEY")
    result = dict(values)
    # Non-secret connection settings may be overridden for the container network.
    for key in ("OBJECT_STORE_ENDPOINT", "OBJECT_STORE_BUCKET", "DATA_DIR"):
        result[key] = os.environ.get(key) or values.get(key)
    if any(not result.get(key) for key in required):
        raise StoreUnavailable("missing_object_store_configuration")
    return result


class ObjectStore:
    def __init__(self, config=None, timeout=STORE_TIMEOUT_SECONDS, attempts=STORE_ATTEMPTS):
        config = config or settings()
        self.bucket = config["OBJECT_STORE_BUCKET"]
        self.client = boto3.client(
            "s3", endpoint_url=config["OBJECT_STORE_ENDPOINT"],
            aws_access_key_id=config["OBJECT_STORE_ACCESS_KEY"],
            aws_secret_access_key=config["OBJECT_STORE_SECRET_KEY"],
            region_name="us-east-1",
            config=Config(signature_version="s3v4", connect_timeout=timeout,
                          read_timeout=timeout,
                          retries={"total_max_attempts": attempts, "mode": "standard"},
                          s3={"addressing_style": "path"}))

    def call(self, method, **kwargs):
        try:
            return getattr(self.client, method)(Bucket=self.bucket, **kwargs)
        except (BotoCoreError, ClientError, OSError):
            raise StoreUnavailable("object_store_unavailable") from None

    def ensure_bucket(self):
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise StoreUnavailable("bucket_access_failed") from None
            self.call("create_bucket")
        except BotoCoreError:
            raise StoreUnavailable("object_store_unavailable") from None

    def head(self, key):
        try:
            return self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
                return None
            raise StoreUnavailable("object_head_failed") from None
        except BotoCoreError:
            raise StoreUnavailable("object_store_unavailable") from None

    def put(self, key, body, content_type, **metadata):
        metadata["sha256"] = hashlib.sha256(body).hexdigest()
        self.call("put_object", Key=key, Body=body, ContentType=content_type, Metadata=metadata)

    def get(self, key):
        response = self.call("get_object", Key=key)
        try:
            return response["Body"].read()
        except (BotoCoreError, OSError):
            raise StoreUnavailable("object_read_failed") from None
        finally:
            response["Body"].close()

    def list(self, prefix):
        result = {}
        token = None
        while True:
            args = {"Prefix": prefix}
            if token:
                args["ContinuationToken"] = token
            page = self.call("list_objects_v2", **args)
            result.update({obj["Key"]: obj for obj in page.get("Contents", [])})
            if not page.get("IsTruncated"):
                return result
            token = page["NextContinuationToken"]
