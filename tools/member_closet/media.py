"""Content signatures, not filename extensions. Never transcode source bytes."""
def media_type(data):
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':return 'image/webp'
    if data.startswith(b'\xff\xd8\xff'):return 'image/jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):return 'image/png'
    if data.startswith((b'GIF87a', b'GIF89a')):return 'image/gif'
    raise ValueError('unsupported_or_invalid_image_bytes')
