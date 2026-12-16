"""Read character positions for the reviewer's source selection."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from itertools import groupby
import json
import re
from subprocess import CalledProcessError
from threading import Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from PIL import Image

from research.data.shared_ocr import covering_box

from .ocr import ExtractionDeadline, InvalidDocument, MAX_PAGES, ocr_output, page_images
from .ocr_preprocessing import normalize_shading


_LOCAL_NAME = '{http://www.w3.org/1999/xhtml}'
_CHAR_BOX = re.compile(r'\bx_bboxes (\d+) (\d+) (\d+) (\d+)')
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_MEDIA_TYPES = {'application/pdf', 'image/png', 'image/jpeg'}


def hocr_characters(payload, pixel_box, page_size, ocr_size):
    left, top, right, bottom = pixel_box
    width, height = page_size
    scale_x = (right - left) / ocr_size[0]
    scale_y = (bottom - top) / ocr_size[1]
    root = ElementTree.fromstring(payload)
    characters = []
    lines = (tag for tag in root.iter(_LOCAL_NAME + 'span')
             if tag.get('class') in ('ocr_line', 'ocr_header', 'ocr_textfloat'))
    for line_index, line in enumerate(lines):
        words = (tag for tag in line.iter(_LOCAL_NAME + 'span') if tag.get('class') == 'ocrx_word')
        for word_index, word in enumerate(words):
            for tag in word.iter(_LOCAL_NAME + 'span'):
                if tag.get('class') != 'ocrx_cinfo':
                    continue
                match = _CHAR_BOX.search(tag.get('title', ''))
                text = ''.join(tag.itertext()).strip()
                if not match or not text:
                    continue
                x0, y0, x1, y1 = map(int, match.groups())
                if x0 < x1 and y0 < y1:
                    characters.append({'text': text, 'line': line_index, 'word': word_index, 'bbox': [
                        max(0, (left + x0 * scale_x) / width), max(0, (top + y0 * scale_y) / height),
                        min(1, (left + x1 * scale_x) / width), min(1, (top + y1 * scale_y) / height),
                    ]})
    return characters


def _overlaps_line(first, second):
    x0, y0, x1, y1 = first
    left, top, right, bottom = second
    width = min(x1, right) - max(x0, left)
    height = min(y1, bottom) - max(y0, top)
    return width > .4 * min(x1 - x0, right - left) and height > .5 * min(y1 - y0, bottom - top)


def _line_segments(characters):
    # Full-page OCR can group text in distant columns into one line.
    for _, group in groupby(characters, key=lambda character: character['line']):
        segment = []
        for character in group:
            if segment and character['bbox'][0] - segment[-1]['bbox'][2] > .04:
                yield segment
                segment = []
            segment.append(character)
        if segment:
            yield segment


def recover_shaded_lines(original, contrast):
    """Keep the original reading order and add distinct lines seen through shading."""
    known = [covering_box([character['bbox'] for character in segment]) for segment in _line_segments(original)]
    if not known:
        return contrast
    characters = list(original)
    next_line = max(character['line'] for character in original) + 1
    for segment in _line_segments(contrast):
        box = covering_box([character['bbox'] for character in segment])
        if any(_overlaps_line(box, previous) for previous in known):
            continue
        known.append(box)
        characters.extend({**character, 'line': next_line} for character in segment)
        next_line += 1
    return characters


def source_characters(content, media_type, page_index, region=None):
    deadline = monotonic() + 18
    with closing(page_images(content, media_type, page_index=page_index)) as pages:
        raster, width, height = next(pages)
    pixel_box = (0, 0, width, height)
    ocr_size = (width, height)
    if region is not None:
        left, top, right, bottom = region
        pixel_box = (max(0, int((left - .004) * width)), max(0, int((top - .004) * height)),
                     min(width, int((right + .004) * width) + 1), min(height, int((bottom + .004) * height) + 1))
        with Image.open(BytesIO(raster)) as image, image.crop(pixel_box) as crop, BytesIO() as buffer:
            scale = min(3, max(1, 1400 / max(crop.size)))
            ocr_size = tuple(round(length * scale) for length in crop.size)
            with crop.resize(ocr_size, Image.Resampling.LANCZOS) as enlarged:
                enlarged.save(buffer, format='PNG')
            raster = buffer.getvalue()
    def read_characters(image):
        layout = '6' if region is not None else '3'
        payload = ocr_output(image, deadline, layout, '-c', 'hocr_char_boxes=1', 'hocr')
        return hocr_characters(payload, pixel_box, (width, height), ocr_size)

    original = read_characters(raster)
    try:
        return recover_shaded_lines(original, read_characters(normalize_shading(raster)))
    except (ExtractionDeadline, CalledProcessError, ElementTree.ParseError, OSError):
        return original


class SourceTextHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def do_POST(self):
        request = urlsplit(self.path)
        if request.path != '/source-text':
            self.send_error(404)
            return
        try:
            query = parse_qs(request.query)
            page_index = int(query['page'][0])
            content_length = int(self.headers['Content-Length'])
            media_type = self.headers.get_content_type()
            region = tuple(map(float, query['region'][0].split(','))) if 'region' in query else None
            if (not 0 <= page_index < MAX_PAGES or not 0 < content_length <= _MAX_UPLOAD_BYTES
                    or media_type not in _MEDIA_TYPES
                    or (region is not None and (len(region) != 4
                        or not (0 <= region[0] < region[2] <= 1 and 0 <= region[1] < region[3] <= 1)))):
                raise ValueError
            content = self.rfile.read(content_length)
            if len(content) != content_length:
                raise ValueError
            result = source_characters(content, media_type, page_index, region)
        except (KeyError, TypeError, ValueError, InvalidDocument):
            self.send_error(400)
            return
        except (OSError, ExtractionDeadline, CalledProcessError, ElementTree.ParseError):
            self.send_error(503)
            return
        payload = json.dumps(result, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


def serve_source_text(port):
    server = HTTPServer(('0.0.0.0', port), SourceTextHandler)
    Thread(target=server.serve_forever, name='review-source-text', daemon=True).start()
