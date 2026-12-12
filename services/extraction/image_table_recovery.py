"""Retry numbered tables on image uploads with mixed text polarity."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from subprocess import CalledProcessError
from time import monotonic

from PIL import Image, ImageChops, ImageFilter, ImageOps

from research.data.shared_ocr import SharedOCR

from .numbered_tables import numbered_table_rows
from .ocr import ExtractionDeadline, InvalidDocument, ocr_tsv, page_images, words_from_tsv


def _contrast_image(png: bytes) -> bytes:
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


def recover_image_table(job, existing: list[dict], deadline: float) -> list[dict]:
    if existing or job.media_type not in {'image/jpeg', 'image/png'}:
        return existing

    local_deadline = min(deadline - 1, monotonic() + 15)
    if monotonic() >= local_deadline:
        return existing

    try:
        with closing(page_images(job.content, job.media_type)) as images:
            png, width, height = next(images)
        normalized = _contrast_image(png)
        tsv = ocr_tsv(normalized, local_deadline)
        words = words_from_tsv(tsv, width, height)
        ocr = SharedOCR((words,), sha256(normalized).hexdigest())
        # Use the normalized image only for locating the printed columns and references.
        # The numbered-table reader checks the cells on the original image.
        rows = numbered_table_rows(job, ocr, existing, local_deadline)
    except (ExtractionDeadline, InvalidDocument, CalledProcessError, OSError):
        return existing

    return [{**row, 'provenance': 'image_ocr_retry'} for row in rows] if rows else existing
