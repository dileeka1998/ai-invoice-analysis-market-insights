"""Read private uploads into the shared, normalized OCR word format."""
import hashlib
from io import BytesIO
import math
import subprocess
from time import monotonic

from PIL import Image, ImageOps, UnidentifiedImageError
import pymupdf

from research.data.shared_ocr import SharedOCR, Word


MAX_PAGES = 25
MAX_IMAGE_PIXELS = 25_000_000
MAX_OCR_EDGE = 3000


class InvalidDocument(Exception):
    """A user-visible document error with a safe, static message."""


class ExtractionDeadline(Exception):
    """The job exhausted its processing time."""


def page_images(content: bytes, media_type: str, *, page_index: int | None = None):
    if media_type == 'application/pdf':
        try:
            with pymupdf.open(stream=content, filetype='pdf') as document:
                if not document.is_pdf or document.needs_pass or not 1 <= document.page_count <= MAX_PAGES:
                    raise InvalidDocument('Use an unlocked PDF containing 1 to 25 pages.')
                if page_index is not None and not 0 <= page_index < document.page_count:
                    raise InvalidDocument('Choose a page from this invoice.')
                for page in document if page_index is None else (document[page_index],):
                    edge = max(page.rect.width, page.rect.height)
                    if not math.isfinite(edge) or edge <= 0:
                        raise InvalidDocument('A PDF page has invalid dimensions.')
                    scale = min(200 / 72, MAX_OCR_EDGE / edge)
                    pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB)
                    yield pixels.tobytes('png'), pixels.width, pixels.height
        except (pymupdf.FileDataError, pymupdf.EmptyFileError, ValueError):
            raise InvalidDocument('The PDF could not be decoded.') from None
        return

    if page_index not in (None, 0):
        raise InvalidDocument('Choose a page from this invoice.')
    try:
        with Image.open(BytesIO(content), formats=['PNG' if media_type == 'image/png' else 'JPEG']) as original:
            if original.width * original.height > MAX_IMAGE_PIXELS or getattr(original, 'n_frames', 1) != 1:
                raise InvalidDocument('Use a single image of at most 25 megapixels.')
            with ImageOps.exif_transpose(original) as oriented:
                with oriented.convert('RGBA') as image:
                    image.thumbnail((MAX_OCR_EDGE, MAX_OCR_EDGE))
                    with Image.new('RGB', image.size, 'white') as background:
                        background.paste(image, mask=image.getchannel('A'))
                        buffer = BytesIO()
                        background.save(buffer, format='PNG')
                        yield buffer.getvalue(), background.width, background.height
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise InvalidDocument('The image could not be decoded.') from None


def words_from_tsv(payload: bytes, width: int, height: int) -> tuple[Word, ...]:
    words = []
    lines = {}
    for row in payload.decode('utf-8').splitlines()[1:]:
        columns = row.split('\t', 11)
        if len(columns) != 12 or columns[0] != '5' or not columns[11].strip():
            continue
        left, top, box_width, box_height = map(int, columns[6:10])
        x0, y0 = max(0, left), max(0, top)
        x1, y1 = min(width, left + box_width), min(height, top + box_height)
        if x0 < x1 and y0 < y1:
            line = tuple(columns[2:5])
            bbox = (x0 / width, y0 / height, x1 / width, y1 / height)
            words.append(Word(columns[11].strip(), bbox, lines.setdefault(line, len(lines))))
    return tuple(words)


def ocr_output(image: bytes, deadline: float, psm: str, *options: str) -> bytes:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ExtractionDeadline
    try:
        return subprocess.run(
            ['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', psm, *options],
            input=image, capture_output=True, check=True, timeout=remaining,
        ).stdout
    except subprocess.TimeoutExpired:
        raise ExtractionDeadline from None


def ocr_tsv(image: bytes, deadline: float, psm: str = '3') -> bytes:
    return ocr_output(image, deadline, psm, 'tsv')


def read_upload(content: bytes, media_type: str, deadline: float) -> SharedOCR:
    pages = []
    fingerprint = hashlib.sha256()
    for image, width, height in page_images(content, media_type):
        tsv = ocr_tsv(image, deadline)
        fingerprint.update(f'{width}:{height}:{len(tsv)}:'.encode())
        fingerprint.update(tsv)
        pages.append(words_from_tsv(tsv, width, height))
    return SharedOCR(tuple(pages), fingerprint.hexdigest())
