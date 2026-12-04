"""Q1 transport-independent validation of text, image and result count."""
import base64
import binascii
import io
import warnings
from PIL import Image, UnidentifiedImageError
from common.schema import SearchRequest

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_ENCODED_IMAGE = 4 * ((MAX_IMAGE_BYTES + 2) // 3)
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG"}


def validate_request(payload):
    request = SearchRequest.model_validate(payload)
    image = None
    if request.image_base64 is not None:
        if len(request.image_base64) > MAX_ENCODED_IMAGE:
            raise ValueError("image_exceeds_5mb")
        try:
            image = base64.b64decode(request.image_base64, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("invalid_image_base64") from None
        if not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("image_empty_or_exceeds_5mb")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(image)) as picture:
                    if picture.format not in ALLOWED_IMAGE_FORMATS:
                        raise ValueError("image_must_be_jpg_or_png")
                    picture.verify()
                with Image.open(io.BytesIO(image)) as picture:
                    picture.load()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ValueError("invalid_image_content") from None
    if not request.query.strip() and image is None:
        raise ValueError("query_or_image_required")
    return request, image
