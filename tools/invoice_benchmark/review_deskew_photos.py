"""Review deskewed line items and map their boxes to the original OCR image."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from math import cos, radians, sin
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace

from PIL import Image, ImageDraw

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.prepare_docile_pilot import write_json
from services.extraction.ocr import page_images

from .corpus import MEDIA_TYPES
from .export_ipp import amount, export_record
from .trial_deskew_rows import best_deskew_trial, rotated_rows


def original_polygon(box, width, height, angle):
    """Undo Pillow's fixed-canvas, center-based rotation in pixel coordinates."""
    left, top, right, bottom = box
    centre_x, centre_y = width / 2, height / 2
    cosine, sine = cos(radians(angle)), sin(radians(angle))
    points = []
    for x, y in ((left, top), (right, top), (right, bottom), (left, bottom)):
        dx, dy = x * width - centre_x, y * height - centre_y
        points.append((centre_x + cosine * dx - sine * dy, centre_y + sine * dx + cosine * dy))
    return points


def review(path, output, index, revision):
    from services.extraction.worker import JOB_TIMEOUT_SECONDS, extract_upload

    content = path.read_bytes()
    fingerprint = sha256(content).hexdigest()
    media_type = MEDIA_TYPES[path.suffix.lower()]
    job = SimpleNamespace(id=f'deskew-photo-{index}', content=content, media_type=media_type, sha256=fingerprint)
    _, baseline = extract_upload(job, monotonic() + JOB_TIMEOUT_SECONDS, revision)
    before = export_record(baseline)['line_items']
    result = {'source': path.name, 'sha256': fingerprint, 'before': before, 'angle': None,
              'after': before, 'preview': None}
    if before:
        return result
    chosen = best_deskew_trial(rotated_rows(content, media_type, monotonic() + 60))
    if chosen is None:
        return result

    _, angle, rows, _, _ = chosen
    (png, width, height), = page_images(content, media_type)
    preview = f'photo-{index:02d}-original-highlights.png'
    trial_rows = []
    with Image.open(BytesIO(png)) as image:
        draw = ImageDraw.Draw(image)
        for row_number, row in enumerate(rows, 1):
            fields = {}
            for label, color in ((DESCRIPTION, '#1759d1'), (AMOUNT, '#b42318')):
                if label in row:
                    cell = row[label]
                    points = original_polygon(cell.bbox, width, height, angle)
                    draw.line([*points, points[0]], fill=color, width=3)
                    draw.text((points[0][0], max(0, points[0][1] - 15)), str(row_number),
                              fill=color, stroke_width=1, stroke_fill='white')
                    fields[label] = {'text': cell.text, 'original_polygon_px': points}
            trial_rows.append({'row': row_number,
                               'description': row[DESCRIPTION].text if DESCRIPTION in row else '',
                               'amount': amount(row[AMOUNT].text) if AMOUNT in row else None,
                               'fields': fields})
        image.save(output / preview)
    return {**result, 'angle': angle, 'after': trial_rows, 'preview': preview,
            'preview_width': width, 'preview_height': height}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--photos', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    paths = sorted(path for path in args.photos.iterdir()
                   if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png'))
    if not paths:
        parser.error('The photo folder contains no JPEG or PNG files.')
    output = args.output / 'review.json'
    if output.exists():
        parser.error('Choose a new review output directory.')
    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    photos = []
    for index, path in enumerate(paths, 1):
        result = review(path, args.output, index, revision)
        photos.append(result)
        angle = result['angle']
        status = f'{angle:+g} degrees' if angle is not None else 'no correction applied'
        print(f"{path.name}: {len(result['before'])} -> {len(result['after'])} rows, {status}.", flush=True)
    write_json(output, {'ocr_revision': revision, 'photos': photos})


if __name__ == '__main__':
    main()
