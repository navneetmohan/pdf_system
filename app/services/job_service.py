"""
Job Service — background task queue.

Primary: RQ (Redis Queue) — async, reliable, inspectable
Fallback: In-process threading — zero dependencies, works without Redis

The fallback is intentional for local dev / simple deployments.
In production, set REDIS_URL to enable proper async processing.

Usage:
    enqueue_index_job(file_id, file_path)
    # → If Redis available: queued to RQ worker
    # → Otherwise: runs in background thread immediately
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Optional

logger = logging.getLogger(__name__)

_rq_available = False
_queue = None
_queue_url = None
_worker_app = None
_worker_app_lock = threading.Lock()

try:
    import redis
    import rq
    _rq_available = True
except ImportError:
    logger.info("RQ/Redis not available. Using in-process thread fallback for background jobs.")


def _get_worker_app():
    """Lazily create and cache a Flask app for standalone RQ worker processes."""
    global _worker_app
    if _worker_app is None:
        with _worker_app_lock:
            if _worker_app is None:
                from .. import create_app
                from ..config import get_config
                cfg = get_config(os.getenv("FLASK_ENV", "production"))
                _worker_app = create_app(cfg)
    return _worker_app


def _reset_queue():
    """Clear cached RQ queue so subsequent calls re-attempt Redis connection."""
    global _queue, _queue_url
    _queue = None
    _queue_url = None


def _get_queue(redis_url: str):
    global _queue, _queue_url
    if not _rq_available or not redis_url:
        return None
    if _queue is not None and _queue_url == redis_url:
        try:
            _queue.connection.ping()
            return _queue
        except Exception as e:
            logger.warning("Cached Redis connection lost (%s). Reconnecting...", e)
            _reset_queue()
    try:
        conn = redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=5)
        conn.ping()  # Fail fast if Redis is down
        _queue = rq.Queue("pdf_indexing", connection=conn, default_timeout=300)
        _queue_url = redis_url
        logger.info("RQ queue connected to %s", redis_url)
    except Exception as e:
        logger.warning("Redis unavailable (%s). Falling back to thread-based jobs.", e)
        _reset_queue()
    return _queue


def enqueue_index_job(file_id: int, file_path: str, redis_url: str = None) -> Optional[str]:
    """
    Enqueue a PDF indexing job.
    Returns job ID if queued via RQ, None if running in-process.
    """
    from flask import current_app
    redis_url = redis_url or current_app.config.get("REDIS_URL", "")
    queue = _get_queue(redis_url) if redis_url else None

    if queue is not None:
        job_id = f"index-file-{file_id}"
        try:
            existing = queue.fetch_job(job_id)
            if existing is not None:
                status = existing.get_status(refresh=True)
                if status in ("queued", "started", "deferred", "scheduled"):
                    logger.info("Index job already active: file_id=%s job_id=%s status=%s", file_id, existing.id, status)
                    return existing.id
                # Clean up finished/failed/canceled job before re-enqueueing
                existing.delete()

            job = queue.enqueue(
                _index_job_task,
                file_id,
                file_path,
                job_id=job_id,
                job_timeout=300,
                result_ttl=3600,
                failure_ttl=86400,
            )
            logger.info("Queued index job: file_id=%s job_id=%s", file_id, job.id)
            return job.id
        except Exception as e:
            logger.warning("RQ enqueue failed (%s). Falling back to thread.", e)
            _reset_queue()

    # Fallback: run in background thread
    _run_in_thread(file_id, file_path)
    return None


def _run_in_thread(file_id: int, file_path: str):
    """Run indexing in a daemon thread. No job tracking; fire-and-forget."""
    from flask import current_app
    app = current_app._get_current_object()  # Detach from request context

    def worker():
        with app.app_context():
            try:
                _index_job_task(file_id, file_path)
            except Exception as e:
                logger.error("Thread-based index job failed: file_id=%s error=%s", file_id, e)

    t = threading.Thread(target=worker, daemon=True, name=f"index-{file_id}")
    t.start()


def _index_job_task(file_id: int, file_path: str):
    """
    Actual indexing work. Runs inside RQ worker or thread.
    Must be importable at module level (RQ requirement).
    Pushes a Flask application context if executed in a standalone RQ worker.
    """
    from flask import has_app_context
    from .pdf_service import index_file

    def _run():
        logger.info("Starting index job: file_id=%s path=%s", file_id, file_path)
        page_count, status = index_file(file_id, file_path)
        logger.info("Index job complete: file_id=%s pages=%s status=%s", file_id, page_count, status)
        return {"file_id": file_id, "page_count": page_count, "status": status}

    if has_app_context():
        return _run()

    app = _get_worker_app()
    with app.app_context():
        return _run()


def recover_stale_processing_files() -> int:
    """
    Mark any files left in 'processing' state (e.g., after a worker crash) as 'failed'
    so they are never permanently stuck and can be inspected or re-indexed.
    Returns number of recovered records.
    """
    from ..extensions import db
    with db.transaction():
        cursor = db.execute(
            """
            UPDATE files
            SET index_status = 'failed',
                index_error = 'Indexing interrupted by worker or application restart.'
            WHERE index_status = 'processing'
            """
        )
        return cursor.rowcount
