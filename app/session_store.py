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
import time
from pathlib import Path

import streamlit as st

from app.core.app_logging import logger

SESSION_TTL_HOURS = 12
SESSION_ROOT = Path(tempfile.gettempdir()) / 'vto_sessions'
_SESSION_ID = re.compile(r'^[0-9a-f]{32}$')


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
    try:
        st.session_state.runs = pickle.loads((folder / 'runs.pkl').read_bytes())
    except (OSError, pickle.PickleError, EOFError):
        st.session_state.runs = []
    try:
        state = json.loads((folder / 'state.json').read_text('utf-8'))
    except (OSError, ValueError):
        state = {}
    st.session_state.activity_log = state.get('activity_log', [])
    for key in ('selected_user', 'selected_product'):
        if state.get(key):
            st.session_state[key] = state[key]


def save_runs():
    """Persist generated runs (including image bytes); call after the runs list or a run changes."""
    try:
        folder = _folder()
        folder.mkdir(parents=True, exist_ok=True)
        _write_atomic(folder / 'runs.pkl', pickle.dumps(st.session_state.runs))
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
