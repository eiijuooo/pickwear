"""Serving only approved/flagged assets; upload lifecycle is prefix-scoped."""
import json
from pathlib import Path
from uuid import uuid4
import pyarrow.parquet as pq
from botocore.config import Config
from botocore.exceptions import ClientError,BotoCoreError
from common.object_store import ObjectStore,StoreUnavailable

UPLOAD_DAYS=7
HTTP_CACHE_SECONDS=86400
STORE_TIMEOUT=0.25


class Images:
    def __init__(self,data,version,store=None):
        self.assets={r["item_id"]:r for r in pq.read_table(Path(data)/"index"/version/"assets.snapshot.parquet").to_pylist()}
        self.store=store or ObjectStore(timeout=STORE_TIMEOUT,attempts=1)
        self.lifecycle_ready=False
    def upload(self,body):
        if not self.lifecycle_ready:self.ensure_upload_lifecycle()
        key="uploads/"+str(uuid4())+(".png" if body.startswith(b"\x89PNG") else ".jpg")
        self.store.put(key,body,"image/png" if key.endswith(".png") else "image/jpeg")
        return key.split("/",1)[1]
    def get(self,item_id,size):
        asset=self.assets[item_id]
        key=asset["thumb_key"] if size=="thumb" else asset["object_key"]
        if self.store.head(key) is None:raise KeyError("image_not_found")
        return self.store.get(key),"image/webp" if size=="thumb" else asset.get("content_type","image/jpeg")
    def ensure_upload_lifecycle(self):
        try:
            previous=self.store.client.get_bucket_lifecycle_configuration(Bucket=self.store.bucket).get("Rules",[])
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("NoSuchLifecycleConfiguration","NoSuchLifecycle"):raise StoreUnavailable("lifecycle_unavailable") from None
            previous=[]
        except BotoCoreError:raise StoreUnavailable("lifecycle_unavailable") from None
        rule={"ID":"uploads-seven-days","Status":"Enabled","Filter":{"Prefix":"uploads/"},"Expiration":{"Days":UPLOAD_DAYS}}
        existing=[r for r in previous if r.get("ID")!="uploads-seven-days"]
        self.store.call("put_bucket_lifecycle_configuration",LifecycleConfiguration={"Rules":[*existing,rule]})
        self.lifecycle_ready=True
