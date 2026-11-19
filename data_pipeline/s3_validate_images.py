"""S3 validates pixels and creates an aspect-preserving 300px WebP thumbnail."""
import io
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError

MIN_SHORT_EDGE = 200
THUMBNAIL_EDGE = 300
WEBP_QUALITY = 85


class InvalidImage(Exception):
    pass


def validate_image(body):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(body)) as source:
                source.verify()
            with Image.open(io.BytesIO(body)) as source:
                source.load()
                content_type = Image.MIME.get(source.format, "application/octet-stream")
                image = ImageOps.exif_transpose(source).convert("RGB")
                width, height = image.size
                if min(width, height) < MIN_SHORT_EDGE:
                    raise InvalidImage("short_edge_below_200")
                # Preserve aspect ratio; do not crop or enlarge small valid originals.
                image.thumbnail((THUMBNAIL_EDGE, THUMBNAIL_EDGE), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, format="WEBP", quality=WEBP_QUALITY)
                return output.getvalue(), width, height, content_type
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise InvalidImage("decode_failed") from None


def validate_and_store(body, asset, store):
    thumbnail, width, height, content_type = validate_image(body)
    key = f"images/thumb/{asset['item_id']}.webp"
    store.put(key, thumbnail, "image/webp", original_sha256=asset["sha256"])
    return {**asset, "thumb_key": key, "width": width, "height": height,
            "content_type": content_type, "status": "ok", "failure_reason": None}
