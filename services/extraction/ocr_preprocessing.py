"""Normalize mixed background shading without moving text coordinates."""
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter, ImageOps


def normalize_shading(png: bytes) -> bytes:
    with Image.open(BytesIO(png)) as image:
        gray = image.convert('L')
    # Estimate local shading at lower resolution so both light and dark text can stand out.
    reduced = gray.resize((max(1, gray.width // 5), max(1, gray.height // 5)))
    background = reduced.filter(ImageFilter.MedianFilter(15)).resize(gray.size, Image.Resampling.BILINEAR)
    difference = ImageChops.difference(gray, background)
    normalized = ImageOps.invert(difference.point(lambda value: min(255, max(0, value - 14) * 4)))
    with BytesIO() as buffer:
        normalized.save(buffer, format='PNG')
        return buffer.getvalue()
