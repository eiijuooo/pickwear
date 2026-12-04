"""S2: single-worker image-only downloads, including rate-limited retries."""
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REQUEST_INTERVAL_SECONDS = 0.51
RETRY_DELAYS_SECONDS = (1, 2, 4)
REQUEST_TIMEOUT_SECONDS = 20
MAX_IMAGE_BYTES = 30 * 1024 * 1024
ALLOWED_IMAGE_HOSTS = {"image.msscdn.net"}
LOCAL_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


class StopRequested(Exception):
    pass


class ImageFetchError(Exception):
    def __init__(self, reason, attempts=0):
        self.reason, self.attempts = reason, attempts


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Downloader:
    def __init__(self, stop=lambda: False, log=lambda event: None,
                 clock=time.monotonic, sleep=time.sleep, opener=None):
        self.stop, self.log, self.clock, self.sleep = stop, log, clock, sleep
        self.opener = opener or build_opener(NoRedirect())
        self.last_request = None
        self.requests = 0
        self.retries = 0

    def wait(self, seconds):
        end = self.clock() + seconds
        while True:
            if self.stop():
                raise StopRequested()
            remaining = end - self.clock()
            if remaining <= 0:
                break
            self.sleep(min(REQUEST_INTERVAL_SECONDS, remaining))
        if self.stop():
            raise StopRequested()

    def fetch(self, url, item_id):
        parsed = urlsplit(url or "")
        if parsed.scheme not in ("https", "http") or parsed.hostname not in ALLOWED_IMAGE_HOSTS:
            raise ImageFetchError("image_host_not_allowed")
        reason = "download_failed"
        for attempt in range(len(RETRY_DELAYS_SECONDS) + 1):
            if attempt:
                self.wait(RETRY_DELAYS_SECONDS[attempt - 1])
            if self.last_request is not None:
                self.wait(max(0, REQUEST_INTERVAL_SECONDS - (self.clock() - self.last_request)))
            self.wait(0)
            self.last_request = self.clock()
            self.requests += 1
            self.retries += int(attempt > 0)
            self.log({"event": "image_request", "item_id": item_id, "attempt": attempt + 1,
                      "monotonic": self.last_request})
            try:
                request = Request(url, headers={"User-Agent": "CatalogImageCollector/1.0"})
                with self.opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                    body = response.read(MAX_IMAGE_BYTES + 1)
                    if len(body) > MAX_IMAGE_BYTES:
                        raise ImageFetchError("image_too_large", attempt + 1)
                    return body, response.headers.get_content_type(), attempt + 1
            except HTTPError as error:
                reason = "not_found" if error.code == 404 else f"http_{error.code}"
                error.close()
            except (URLError, TimeoutError, OSError, HTTPException):
                reason = "network_error"
        raise ImageFetchError(reason, len(RETRY_DELAYS_SECONDS) + 1)


def store_image(product, store, downloader, from_dir=None):
    item_id, url = product["id"], product["image_url"]
    if any(char in item_id for char in ("/", "\\", "\x00")) or item_id in (".", ".."):
        raise ImageFetchError("unsafe_item_id")
    key = f"images/original/{item_id}.jpg"
    source_hash = hashlib.sha256((url or "").encode()).hexdigest()
    existing = store.head(key)
    attempts = 0
    if existing and existing.get("Metadata", {}).get("source") == source_hash:
        body = store.get(key)
        content_type = existing["ContentType"]
        fetched_at = existing["Metadata"].get("fetched_at")
    else:
        if from_dir:
            path = next((from_dir / (item_id + ext) for ext in LOCAL_EXTENSIONS
                         if (from_dir / (item_id + ext)).is_file()), None)
            if path is None:
                raise ImageFetchError("local_image_missing")
            if path.stat().st_size > MAX_IMAGE_BYTES:
                raise ImageFetchError("image_too_large")
            body, content_type = path.read_bytes(), "application/octet-stream"
        else:
            body, content_type, attempts = downloader.fetch(url, item_id)
        fetched_at = datetime.now(timezone.utc).isoformat()
        store.put(key, body, content_type, source=source_hash, fetched_at=fetched_at)
    return body, {"item_id": item_id, "object_key": key,
                  "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                  "content_type": content_type, "fetched_at": fetched_at,
                  "source_url": url, "attempts": attempts,
                  "reused_original": bool(existing and existing.get("Metadata", {}).get("source") == source_hash)}
