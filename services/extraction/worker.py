"""Process uploaded invoices using the CPU OCR baseline."""
import hashlib
import logging
import os
import subprocess
from time import monotonic, sleep

from mysql import connector

from . import repository
from .image_table_recovery import recover_image_grand_total, recover_image_table
from .numbered_tables import numbered_table_rows
from .ocr import ExtractionDeadline, InvalidDocument, read_upload
from .pdf_text_tables import recover_pdf_text_rows
from .pipeline import configured_extractor
from .predictions import extract, initial_record


LOGGER = logging.getLogger(__name__)
JOB_TIMEOUT_SECONDS = 180
POLL_SECONDS = 2


def extract_upload(job, deadline: float, ocr_revision: str, extractor=extract):
    if hashlib.sha256(job.content).hexdigest() != job.sha256:
        raise InvalidDocument('The stored file failed its integrity check. Upload it again.')
    ocr = read_upload(job.content, job.media_type, deadline)
    raw = extractor(job, deadline, ocr_revision, ocr=ocr)
    record = initial_record(raw, ocr)
    if raw['method']['name'] == 'ocr_rules':
        if rows := numbered_table_rows(job, ocr, record['lineItems'], deadline):
            record['lineItems'] = rows
        record['lineItems'] = recover_image_table(job, record['lineItems'], deadline, ocr=ocr)
        recover_image_grand_total(job, record, deadline)
        record['lineItems'] = recover_pdf_text_rows(job, record, deadline)
    return raw, record


def process(connection, job, deadline: float, ocr_revision: str, extractor=extract) -> None:
    try:
        raw, record = extract_upload(job, deadline, ocr_revision, extractor)
    except InvalidDocument as error:
        repository.fail(connection, job.id, str(error))
    except ExtractionDeadline:
        LOGGER.info('Extraction reached its processing deadline.')
    except Exception as error:
        LOGGER.warning('Extraction failed (%s).', type(error).__name__)
        repository.fail(connection, job.id, 'Extraction failed while reading this invoice.')
    else:
        repository.finish(connection, job.id, raw, record)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    extractor = configured_extractor(os.environ)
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
                        process(connection, job, started + JOB_TIMEOUT_SECONDS, revision, extractor)
        except connector.Error as error:
            LOGGER.warning('Database operation failed (code %s). Reconnecting.', error.errno)
            sleep(POLL_SECONDS)


if __name__ == '__main__':
    main()
