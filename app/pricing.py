"""Indicative pre-request prices; USD, published fal rates checked 2026-12-17."""
from app.models import estimate

# Only exact dimensions published by fal are used. Totals also include input tokens.
GPT_OUTPUT_PRICES = {
    (1024, 768): {'low': .01689, 'medium': .02979, 'high': .03612},
    (1024, 1024): {'low': .02469, 'medium': .04347, 'high': .05268},
    (1024, 1536): {'low': .01992, 'medium': .03396, 'high': .04116},
    (1536, 1536): {'low': .03516, 'medium': .06216, 'high': .07533},
    (2048, 2048): {'low': .05001, 'medium': .08832, 'high': .10704},
}


def tentative_price(kind, tier, count, size, options):
    """Return (USD amount, description); None means an estimate is unavailable."""
    if kind == 'gpt':
        price = GPT_OUTPUT_PRICES.get((size['width'], size['height']), {}).get(options['quality'])
        if price is None:
            return None, 'fal does not list an output estimate for these exact dimensions; input and reasoning token costs are also variable.'
        return price, ('Output image only; image inputs, prompt and any reported reasoning tokens cost extra. '
                       'Exact dimensions use fal’s published example prices.')
    price = estimate(kind, tier, count, size, options)
    if kind == 'seedream':
        return price, f'Includes {count} input images at $0.012 each plus one output.'
    if kind == 'klein':
        return None, 'Klein uses custom output dimensions; its actual billed price is not available from this estimate.'
    return price, 'One output at the selected resolution and quality; this is an estimate, not the billed charge.'


def gemini_cost_breakdown(usage):
    """Estimate standard global Vertex costs from reported usage; unknown stays None."""
    if not usage:
        return {'input_usd': None, 'output_usd': None, 'thinking_usd': None, 'total_usd': None,
                'note': 'Provider token usage was not returned.'}
    inputs = usage.get('prompt_token_count')
    cached = usage.get('cached_content_token_count') or 0
    thinking = usage.get('thoughts_token_count')
    details = usage.get('candidates_tokens_details') or []
    image_tokens = sum(item.get('token_count', 0) for item in details if str(item.get('modality', '')).upper().split('.')[-1] == 'IMAGE')
    text_tokens = sum(item.get('token_count', 0) for item in details if str(item.get('modality', '')).upper().split('.')[-1] == 'TEXT')
    note = 'Standard global Vertex list prices; excludes taxes and account-specific pricing.'
    if details and any(str(item.get('modality', '')).upper().split('.')[-1] not in ('IMAGE', 'TEXT') for item in details):
        image_tokens = None
        note += ' Some output token modalities were not recognized.'
    if not details:
        image_tokens = usage.get('candidates_token_count')
        text_tokens = 0
        note += ' Output tokens are assumed to be image tokens because this request asks for an image only.'
    input_cost = None if inputs is None else (max(inputs-cached, 0)*1.50 + cached*.15)/1_000_000
    output_cost = None if image_tokens is None else (image_tokens*30 + text_tokens*7.50)/1_000_000
    thinking_cost = None if thinking is None else thinking*7.50/1_000_000
    values = (input_cost, output_cost, thinking_cost)
    return {'input_usd': input_cost, 'output_usd': output_cost, 'thinking_usd': thinking_cost,
            'total_usd': sum(values) if all(v is not None for v in values) else None, 'note': note}
