"""Claim jobs and commit extraction records using MySQL transactions."""
from contextlib import contextmanager
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class ClaimedJob:
    id: str
    media_type: str
    sha256: str
    content: bytes
    pipeline: str | None = None
    compare: bool = False


@contextmanager
def _transaction(connection):
    connection.start_transaction(isolation_level='READ COMMITTED')
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def claim(connection, timeout_seconds: int) -> ClaimedJob | None:
    with _transaction(connection) as cursor:
        cursor.execute("""
            SELECT id, media_type, sha256, content, pipeline, compare_methods FROM upload_jobs
            WHERE status = 'queued' ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED
        """)
        row = cursor.fetchone()
        if row is None:
            return None
        cursor.execute("""
            UPDATE upload_jobs SET status = 'processing',
                processing_deadline_at = TIMESTAMPADD(SECOND, %s, UTC_TIMESTAMP(3))
            WHERE id = %s
        """, (timeout_seconds, row[0]))
        return ClaimedJob(*row)


def finish(connection, job_id: str, raw: dict, record: dict, alternatives=None) -> bool:
    with _transaction(connection) as cursor:
        cursor.execute("""
            UPDATE upload_jobs SET status = 'completed'
            WHERE id = %s AND status = 'processing' AND processing_deadline_at > UTC_TIMESTAMP(3)
        """, (job_id,))
        if cursor.rowcount != 1:
            return False
        cursor.execute('INSERT INTO extraction_predictions (job_id, result, alternatives) VALUES (%s, %s, %s)',
                       (job_id, json.dumps(raw), json.dumps(alternatives) if alternatives else None))
        cursor.execute('INSERT INTO extracted_invoices (job_id, record) VALUES (%s, %s)',
                       (job_id, json.dumps(record)))
        return True


def fail(connection, job_id: str, reason: str) -> None:
    with _transaction(connection) as cursor:
        cursor.execute("""
            UPDATE upload_jobs SET status = 'failed', failure_reason = %s
            WHERE id = %s AND status = 'processing' AND processing_deadline_at > UTC_TIMESTAMP(3)
        """, (reason, job_id))
