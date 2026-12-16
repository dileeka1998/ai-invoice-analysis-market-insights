"""Process each upload once, with optional read-only comparison runs."""
import hashlib
import logging
import os
import subprocess
from functools import partial
from time import monotonic, sleep

from . import repository
from .image_table_recovery import recover_image_grand_total, recover_image_table
from .numbered_tables import numbered_table_rows
from .ocr import ExtractionDeadline, InvalidDocument, read_upload
from .pdf_text_tables import recover_pdf_text_rows
from .pipeline import worker_pipelines
from .predictions import extract, initial_record


LOGGER = logging.getLogger(__name__)
JOB_TIMEOUT_SECONDS = 180
POLL_SECONDS = 2


def run_method(job, deadline, ocr_revision, extractor, ocr):
    raw = extractor(job, deadline, ocr_revision, ocr=ocr)
    record = initial_record(raw, ocr)
    if raw['method']['name'] == 'ocr_rules':
        if rows := numbered_table_rows(job, ocr, record['lineItems'], deadline):
            record['lineItems'] = rows
        record['lineItems'] = recover_image_table(job, record['lineItems'], deadline, ocr=ocr)
        recover_image_grand_total(job, record, deadline)
        record['lineItems'] = recover_pdf_text_rows(job, record, deadline)
    return raw, record


def extract_upload(job, deadline: float, ocr_revision: str, extractor=extract):
    """Compatibility entry point for the standalone benchmark."""
    if hashlib.sha256(job.content).hexdigest() != job.sha256:
        raise InvalidDocument('The stored file failed its integrity check. Upload it again.')
    return run_method(job, deadline, ocr_revision, extractor, read_upload(job.content, job.media_type, deadline))


def run_job(job, deadline, ocr_revision, default, methods):
    from .measure import measure
    selected = job.pipeline or default
    enhanced = selected == 'ensemble-plus'
    base = 'ensemble' if enhanced else selected
    order = ('ocr-rules', 'layoutlmv3', 'ensemble') if job.compare else (base,)
    if base not in order or any(name not in methods for name in order):
        raise InvalidDocument('This worker cannot run the requested methods. Check the pipeline configuration.')
    if hashlib.sha256(job.content).hexdigest() != job.sha256:
        raise InvalidDocument('The stored file failed its integrity check. Upload it again.')
    with measure() as shared:
        ocr = read_upload(job.content, job.media_type, deadline)
    records, raw = {}, {}
    layout_candidates = []
    for name in order:
        if monotonic() >= deadline:
            raise ExtractionDeadline
        extractor = methods[name]
        if enhanced and name == 'ensemble':
            extractor = partial(extractor, layout_candidates=layout_candidates)
        with measure() as stats:
            raw[name], records[name] = run_method(job, deadline, ocr_revision, extractor, ocr)
        if records[name]['pipeline'] != name:
            raise ValueError('Worker returned an unexpected method.')
        records[name]['metrics'] = stats
    if enhanced:
        from .ensemble_recovery import enhance
        with measure() as extra:
            records[selected] = enhance(job, ocr, records[base], layout_candidates, deadline)
        original = records[base]['metrics']
        records[selected]['metrics'] = {
            'elapsedMs': round(original['elapsedMs'] + extra['elapsedMs'], 2),
            'peakRssBytes': max(original['peakRssBytes'], extra['peakRssBytes']),
        }
    # Only the selected record enters review. Snapshots stay unchanged after correction.
    record = {**records[selected], 'ocrMetrics': shared}
    if job.compare:
        record['comparison'] = list(records.values())
    # Enhanced review is derived from the exact same frozen prediction payload.
    return raw.pop(base), record, raw


def process(connection, job, deadline, ocr_revision, default, methods) -> None:
    try:
        raw, record, alternatives = run_job(job, deadline, ocr_revision, default, methods)
    except InvalidDocument as error:
        repository.fail(connection, job.id, str(error))
    except ExtractionDeadline:
        LOGGER.info('Extraction reached its processing deadline.')
    except Exception as error:
        LOGGER.warning('Extraction failed (%s).', type(error).__name__)
        repository.fail(connection, job.id, 'Extraction failed while reading this invoice.')
    else:
        repository.finish(connection, job.id, raw, record, alternatives)


def main() -> None:
    from mysql import connector
    logging.basicConfig(level=logging.INFO)
    default, methods = worker_pipelines(os.environ)
    if port := os.environ.get('REVIEW_OCR_PORT'):
        from .source_text import serve_source_text
        serve_source_text(int(port))
    LOGGER.info('Extraction pipeline: %s', os.environ.get('EXTRACTION_PIPELINE', 'ocr-rules'))
    revision = subprocess.check_output(['tesseract', '--version'], text=True).splitlines()[0]
    settings = {
        'host': os.environ['DB_HOST'], 'port': int(os.environ.get('DB_PORT', '3306')),
        'user': os.environ['DB_USER'], 'password': os.environ['DB_PASSWORD'],
        'database': os.environ['DB_NAME'], 'connection_timeout': 5,
    }
    while True:
        try:
            with connector.connect(**settings) as connection:
                while True:
                    started = monotonic()
                    job = repository.claim(connection, JOB_TIMEOUT_SECONDS)
                    if job is None:
                        sleep(POLL_SECONDS)
                    else:
                        process(connection, job, started + JOB_TIMEOUT_SECONDS, revision, default, methods)
        except connector.Error as error:
            LOGGER.warning('Database operation failed (code %s). Reconnecting.', error.errno)
            sleep(POLL_SECONDS)


if __name__ == '__main__':
    main()
