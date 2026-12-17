"""Optional Langfuse tracing for every try-on call, fal and Gemini alike.

Each call is one generation named virtual_try_on_image_edit and tagged local or deployed.
Tracing is skipped when the langfuse package or keys are missing, and a tracing error never fails a run.
"""
import threading

from app.core.app_logging import logger

TRACE_NAME = 'virtual_try_on_image_edit'
_client = None
_lock = threading.Lock()


def deployment_tag(explicit=''):
    """DEPLOYMENT_TAG from secrets.toml; 'local' when it is not set."""
    return explicit or 'local'


def configure(public_key, secret_key, base_url=''):
    """Start the Langfuse client once; call from the Streamlit script, not the worker thread."""
    global _client
    if _client or not (public_key and secret_key):
        return
    with _lock:
        if _client:
            return
        try:
            from langfuse import Langfuse
            from opentelemetry.sdk.trace import TracerProvider
            # Own TracerProvider so only these generations go to Langfuse.
            _client = Langfuse(public_key=public_key, secret_key=secret_key,
                               base_url=base_url or 'https://cloud.langfuse.com',
                               tracer_provider=TracerProvider())
        except Exception:
            logger.exception('[Langfuse] Tracing disabled: client could not start')


def _clean(values):
    return {key: value for key, value in values.items() if value is not None}


def run_usage(run):
    """Token usage and USD cost in Langfuse's usage_details/cost_details shape."""
    if run.get('provider') == 'Vertex AI':
        usage = run.get('usage') or {}
        cost = run.get('cost_breakdown') or {}
        return {
            'usage': _clean({'input': usage.get('prompt_token_count'), 'output': usage.get('candidates_token_count'),
                             'thinking': usage.get('thoughts_token_count'), 'total': usage.get('total_token_count')}),
            'cost': _clean({'input': cost.get('input_usd'), 'output': cost.get('output_usd'),
                            'thinking': cost.get('thinking_usd'), 'total': cost.get('total_usd')}),
        }
    counts = run.get('token_counts') or {}
    billed = (run.get('billing') or {}).get('cost_total') or run.get('fal_units_usd')
    return {
        'usage': _clean({'input': counts.get('input_tokens'), 'output': counts.get('output_tokens'),
                         'total': counts.get('total_tokens')}),
        'cost': _clean({'total': float(billed) if billed is not None else None}),
    }


class GenerationTrace:
    def __init__(self, observation=None):
        self._observation = observation

    def finish(self, output=None, usage=None, cost=None, metadata=None, error=None, end_time_ns=None):
        if not self._observation:
            return
        try:
            fields = {'output': output, 'metadata': metadata}
            if usage:
                fields['usage_details'] = usage
            if cost:
                fields['cost_details'] = cost
            if error:
                fields.update(level='ERROR', status_message=error)
            self._observation.update(**_clean(fields))
            # end_time_ns keeps the latency right when billing is recorded later.
            self._observation.end(end_time=end_time_ns) if end_time_ns else self._observation.end()
            # Flush in the background so a slow Langfuse never delays showing the result.
            threading.Thread(target=_client.flush, daemon=True).start()
        except Exception:
            logger.exception('[Langfuse] Failed to record generation')


def start_generation(model, endpoint, provider, tier, environment, input_data, metadata=None, extra_tags=()):
    """Open a Langfuse generation before the provider call; finish() it with the result or error."""
    if not _client:
        return GenerationTrace()
    try:
        from langfuse import propagate_attributes
        tags = [TRACE_NAME, environment, *extra_tags, 'gemini' if provider == 'Vertex AI' else 'fal', model, tier]
        with propagate_attributes(trace_name=TRACE_NAME, tags=[str(tag) for tag in tags if tag]):
            observation = _client.start_observation(
                name=TRACE_NAME, as_type='generation', model=endpoint,
                input=input_data, metadata=_clean({**(metadata or {}), 'environment': environment}))
        return GenerationTrace(observation)
    except Exception:
        logger.exception('[Langfuse] Failed to start generation')
        return GenerationTrace()
