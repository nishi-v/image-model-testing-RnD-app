"""Expose provider-reported usage without guessing field names or prices."""


def usage_fields(response):
    """Keep original field paths and values, including zero and nested usage."""
    found = {}
    terms = ('token', 'cost', 'price', 'usage', 'billing', 'billable')
    def visit(value, path=''):
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f'{path}.{key}' if path else str(key)
                if any(term in str(key).lower() for term in terms):
                    found[child_path] = child
                else:
                    visit(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, f'{path}[{index}]')
    visit(response)
    return found


def fal_result_with_headers(handle):
    """Read a completed result with the same retry handling as fal's SDK."""
    from fal_client.client import _maybe_retry_request, _raise_for_status
    response = _maybe_retry_request(handle.client, 'GET', handle.response_url, timeout=120)
    _raise_for_status(response)
    return response.json(), {'billable_units': response.headers.get('x-fal-billable-units')}


def token_counts(response):
    metadata = response.get('metadata') or {}
    usage = response.get('usage') or (metadata.get('usage') if isinstance(metadata, dict) else None) or {}
    if not isinstance(usage, dict):
        usage = {}
    def first(*names):
        return next((usage[name] for name in names if usage.get(name) is not None), None)
    return {
        'input_tokens': first('input_tokens', 'prompt_tokens', 'prompt_token_count', 'text_input_tokens'),
        'output_tokens': first('output_tokens', 'completion_tokens', 'completion_token_count',
                               'candidates_token_count', 'text_output_tokens'),
        'total_tokens': first('total_tokens', 'total_token_count'),
    }


def cost_rows(run):
    """Present explicit USD fields; never infer a split from a billed total."""
    vertex = run.get('provider') == 'Vertex AI'
    usage = run.get('usage') or {}
    if vertex:
        counts = {'input_tokens': usage.get('prompt_token_count'),
                  'output_tokens': usage.get('candidates_token_count'),
                  'thinking_tokens': usage.get('thoughts_token_count'),
                  'total_tokens': usage.get('total_token_count')}
        costs = run.get('cost_breakdown') or {}
    else:
        response = run.get('provider_response') or {}
        counts = token_counts(response)
        costs = {}
        containers = [response, response.get('usage'), response.get('cost_breakdown')]
        metadata = response.get('metadata')
        if isinstance(metadata, dict):
            containers.extend([metadata, metadata.get('usage'), metadata.get('cost_breakdown')])
        for container in containers:
            if isinstance(container, dict):
                for key in ('input_usd', 'output_usd', 'thinking_usd', 'total_usd'):
                    if container.get(key) is not None:
                        costs[key] = container[key]
        billed = (run.get('billing') or {}).get('cost_total')
        if billed is not None:
            costs['total_usd'] = billed
        elif run.get('fal_units_usd') is not None:
            # Until fal posts the charge: billable units × list price.
            costs['total_usd'] = run['fal_units_usd']
    rows = []
    for label, token_key, cost_key in [
        ('Input', 'input_tokens', 'input_usd'),
        ('Output', 'output_tokens', 'output_usd'),
        ('Thinking', 'thinking_tokens', 'thinking_usd'),
        ('Total', 'total_tokens', 'total_usd'),
    ]:
        amount = costs.get(cost_key)
        rows.append({'Component': label,
                     'Tokens': str(counts[token_key]) if counts.get(token_key) is not None else 'Not returned',
                     'Cost (USD)': str(amount) if amount is not None else 'Not returned'})
    return rows
