from __future__ import annotations

import io

from PIL import Image


def make_preview(data: bytes, max_size: tuple[int, int] = (512, 512)) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        image.thumbnail(max_size)
        output = io.BytesIO()
        image.convert("RGBA").save(output, format="PNG")
        return output.getvalue()
