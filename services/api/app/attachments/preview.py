from __future__ import annotations

import io

from PIL import Image, ImageOps


def make_preview(data: bytes, max_size: tuple[int, int] = (512, 512)) -> bytes:
    """Build an aspect-ratio-preserving PNG thumbnail.

    EXIF orientation is applied first so phone photos keep their displayed
    portrait/landscape shape, and ``thumbnail`` scales down without cropping
    or upscaling small images.
    """
    with Image.open(io.BytesIO(data)) as image:
        oriented = ImageOps.exif_transpose(image)
        oriented.thumbnail(max_size, Image.Resampling.LANCZOS)
        output = io.BytesIO()
        oriented.convert("RGBA").save(output, format="PNG")
        return output.getvalue()
