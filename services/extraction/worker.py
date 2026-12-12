"""Process uploaded invoices using the CPU OCR baseline."""
import hashlib
import logging
import os
import subprocess
from time import monotonic, sleep

from mysql import connector

from . import repository
from .ocr import ExtractionDeadline, InvalidDocument
from .predictions import extract, initial_record


LOGGER = logging.getLogger(__name__)
JOB_TIMEOUT_SECONDS = 180
POLL_SECONDS = 2


def process(connection, job, deadline: float, ocr_revision: str) -> None:
    try:
        if hashlib.sha256(job.content).hexdigest() != job.sha256:
            raise InvalidDocument('The stored file failed its integrity check. Upload it again.')
        raw = extract(job, deadline, ocr_revision)
        record = initial_record(raw)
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
                        process(connection, job, started + JOB_TIMEOUT_SECONDS, revision)
        except connector.Error as error:
            LOGGER.warning('Database operation failed (code %s). Reconnecting.', error.errno)
            sleep(POLL_SECONDS)


if __name__ == '__main__':
    main()
