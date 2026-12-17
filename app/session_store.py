"""Keep a browser session's runs and live log on the server so a page refresh restores them.

The session ID lives in the page URL (?session=...); anyone with that link can see the session.
Sessions expire after SESSION_TTL_HOURS and are removed from disk.
"""
import json
import os
import pickle
import re
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

import streamlit as st

from app.core.app_logging import logger

SESSION_TTL_HOURS = 12
SESSION_ROOT = Path(tempfile.gettempdir()) / 'vto_sessions'
_SESSION_ID = re.compile(r'^[0-9a-f]{32}$')
# The page and background generations both write runs.pkl.
_runs_lock = threading.Lock()


def _write_atomic(path, data):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_bytes(data)
    os.replace(temp, path)


def _remove_expired():
    if not SESSION_ROOT.exists():
        return
    cutoff = time.time() - SESSION_TTL_HOURS * 3600
    for folder in SESSION_ROOT.iterdir():
        try:
            if folder.stat().st_mtime < cutoff:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass  # Another worker may have removed it already.


def _folder():
    return SESSION_ROOT / st.session_state.session_id


def restore_session():
    """Bind this browser tab to a session ID and load any saved, unexpired history."""
    if 'session_id' in st.session_state:
        return
    _remove_expired()
    session_id = st.query_params.get('session', '')
    if not _SESSION_ID.match(session_id) or not (SESSION_ROOT / session_id).is_dir():
        session_id = secrets.token_hex(16)
        st.query_params['session'] = session_id
    st.session_state.session_id = session_id
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    st.session_state.runs = _load_runs(folder)
    try:
        state = json.loads((folder / 'state.json').read_text('utf-8'))
    except (OSError, ValueError):
        state = {}
    st.session_state.activity_log = state.get('activity_log', [])
    for key in ('selected_user', 'selected_product'):
        if state.get(key):
            st.session_state[key] = state[key]


def _load_runs(folder):
    try:
        return pickle.loads((folder / 'runs.pkl').read_bytes())
    except (OSError, pickle.PickleError, EOFError):
        return []


def _write_runs(folder, runs):
    folder.mkdir(parents=True, exist_ok=True)
    _write_atomic(folder / 'runs.pkl', pickle.dumps(runs))
    # Small summary so the previous-sessions list doesn't load every image.
    summary = {'updated': time.time(), 'runs': len(runs),
               'models': list(dict.fromkeys(run.get('model', '') for run in runs)),
               'products': list(dict.fromkeys(run.get('product_name') or '' for run in runs if run.get('product_name'))),
               'people': list(dict.fromkeys(run.get('user_name') or '' for run in runs if run.get('user_name')))}
    _write_atomic(folder / 'summary.json', json.dumps(summary, ensure_ascii=False).encode('utf-8'))


def save_runs():
    """Persist this tab's runs (including image bytes); runs a background job already saved are kept."""
    try:
        folder = _folder()
        with _runs_lock:
            runs = st.session_state.runs
            known = {run.get('request_id') for run in runs}
            # A finished background run may be on disk before this page has picked it up.
            missing = [run for run in _load_runs(folder) if run.get('request_id') not in known]
            if missing:
                runs[:0] = missing
            _write_runs(folder, runs)
    except Exception:
        logger.exception('Could not save session runs')  # Saving must never break a paid generation.


def save_state():
    """Persist the live log and current person/product selections."""
    state = {
        'activity_log': st.session_state.get('activity_log', []),
        'selected_user': st.session_state.get('selected_user'),
        'selected_product': st.session_state.get('selected_product'),
    }
    try:
        folder = _folder()
        folder.mkdir(parents=True, exist_ok=True)
        _write_atomic(folder / 'state.json', json.dumps(state, ensure_ascii=False, default=str).encode('utf-8'))
    except Exception:
        logger.exception('Could not save session state')


def list_sessions(limit=15):
    """Other unexpired sessions that have generations, newest first."""
    if not SESSION_ROOT.exists():
        return []
    sessions = []
    for folder in SESSION_ROOT.iterdir():
        if folder.name == st.session_state.get('session_id') or not _SESSION_ID.match(folder.name):
            continue
        try:
            summary = json.loads((folder / 'summary.json').read_text('utf-8'))
        except (OSError, ValueError):
            continue
        if summary.get('runs'):
            sessions.append({'id': folder.name, **summary})
    return sorted(sessions, key=lambda item: item.get('updated', 0), reverse=True)[:limit]


def open_session(session_id):
    """Switch this tab to a saved session; restore_session() loads it on the rerun."""
    for key in ('session_id', 'runs', 'activity_log', 'activity_selections', 'selected_user',
                'selected_product', 'job_error', 'job_entries_shown'):
        st.session_state.pop(key, None)
    st.query_params['session'] = session_id


def store_run(session_id, run):
    """Save one run from a background job (no Streamlit APIs): replace it if present, else add it first.
    The result is on disk even if the page reruns, refreshes or switches session meanwhile."""
    folder = SESSION_ROOT / session_id
    try:
        with _runs_lock:
            runs = _load_runs(folder)
            if any(item.get('request_id') == run.get('request_id') for item in runs):
                runs = [run if item.get('request_id') == run.get('request_id') else item for item in runs]
            else:
                runs.insert(0, run)
            _write_runs(folder, runs)
    except Exception:
        logger.exception('Could not save run %s', run.get('request_id'))
