"""Run generations in background threads so Streamlit reruns (changing settings, refreshing) don't cancel them.

Jobs are keyed by the browser session ID; the worker never touches Streamlit APIs.
"""
import threading

from app.core.app_logging import logger

_jobs = {}
_lock = threading.Lock()


class Job:
    def __init__(self, description):
        self.description = description
        self.entries = []
        self.run = None
        self.error = None
        self.done = False
        # Optional follow-up work(job) set by the worker; runs after the result is shown.
        self.after = None
        # Progress entries already copied into the live log (kept on the job so a refresh doesn't repeat them).
        self.shown = 0

    def log(self, entry):
        self.entries.append(entry)


def start(session_id, description, work):
    """Start work(job) in the background; its return value becomes job.run."""
    job = Job(description)
    def target():
        try:
            job.run = work(job)
        except Exception as exc:
            job.error = exc
        finally:
            job.done = True
        if job.after:
            try:
                job.after(job)
            except Exception:
                logger.exception('Background follow-up failed')
    with _lock:
        _jobs[session_id] = job
    threading.Thread(target=target, daemon=True).start()
    return job


def current(session_id):
    with _lock:
        return _jobs.get(session_id)


def clear(session_id):
    with _lock:
        _jobs.pop(session_id, None)
