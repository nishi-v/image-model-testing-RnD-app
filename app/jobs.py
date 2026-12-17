"""Run generations in background threads so Streamlit reruns (changing settings, refreshing) don't cancel them.

Jobs are keyed by the browser session ID; the worker never touches Streamlit APIs.
"""
import threading

_jobs = {}
_lock = threading.Lock()


class Job:
    def __init__(self, description):
        self.description = description
        self.entries = []
        self.run = None
        self.error = None
        self.done = False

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
