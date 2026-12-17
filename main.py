"""VTO generation workflow: prepare images, call fal, and record the result."""
import io
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from urllib.request import urlopen

import fal_client
from PIL import Image, ImageOps

from app.models import MODELS, make_payload, estimate
from app.vto_backend import image_size
from app.pricing import gemini_cost_breakdown
from app.core.app_logging import logger
from app.response_details import fal_result_with_headers, token_counts


def run_generation(model, garment_keys, person, garments, prompt, tier, options, label_number, vertex_config=None, on_log=None):
    """Run a single paid fal request. Image and result bytes stay on the server."""
    logs = []
    def emit(event, **fields):
        text = json.dumps(fields, default=str)
        key = os.environ.get('FAL_KEY')
        if key:
            text = text.replace(key, '[redacted]')
        text = re.sub(r'https?://[^\s"]+', '[URL omitted]', text)
        entry = {'time': datetime.now(timezone.utc).isoformat(), 'event': event, 'details': json.loads(text)}
        logs.append(entry)
        logger.info('%s', json.dumps(entry))
        if on_log:
            on_log(entry)
    emit('selection', model=model, resolution=tier, options=options,
         garment_slots=garment_keys, input_count=1 + len(garments))
    start = time.perf_counter()
    endpoint, kind, max_images = MODELS[model]
    if not prompt.strip():
        raise ValueError('The prompt cannot be empty.')
    ordered = [person, *garments]
    if len(ordered) > max_images:
        raise ValueError(f'{model} accepts at most {max_images} input images.')
    if kind == 'vertex':
        if not vertex_config:
            raise ValueError('Vertex service-account credentials are not configured.')
        from app.models.vertex import generate
        emit('vertex_request_started')
        request_start = time.perf_counter()
        output, usage, response_id, aspect = generate(prompt, ordered, tier,
            vertex_config['credentials'], vertex_config['project'])
        request_time = round(time.perf_counter() - request_start, 2)
        with Image.open(io.BytesIO(output)) as result_image:
            actual_size = list(result_image.size)
        breakdown = gemini_cost_breakdown(usage)
        return {
            'label': f'{label_number}. {model} · front · {tier}', 'model': model,
            'endpoint': endpoint, 'provider': 'Vertex AI', 'request_id': response_id or uuid.uuid4().hex,
            'time_utc': datetime.now(timezone.utc).isoformat(), 'view': 'front', 'gender': 'women',
            'garment_slots': garment_keys, 'input_count': len(ordered),
            'requested_size': tier, 'aspect_ratio': aspect, 'output_size': actual_size,
            'settings': {'thinking_level': 'minimal', 'resolution': tier}, 'prompt': prompt,
            'prompt_characters': len(prompt), 'usage': usage, 'provider_timings': None,
            'queue_metrics': None, 'provider_response': {'usage_metadata': usage, 'response_id': response_id},
            'seed': None, 'upload_seconds': 0, 'fal_request_seconds': request_time,
            'total_seconds': round(time.perf_counter() - start, 2), 'estimated_usd': breakdown['total_usd'],
            'cost_breakdown': breakdown, 'logs': logs,
            'image': output, 'person': person,
        }
    size = image_size(person, tier, kind)
    normalized = []
    for index, data in enumerate(ordered):
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert('RGB')
            if kind in ('flux3', 'flux31'):
                if min(image.size) < 256:
                    raise ValueError('FLUX requires every input image to be at least 256 pixels on each side.')
                if image.width * image.height > 4_000_000:
                    image.thumbnail((2000, 2000))
            buf = io.BytesIO()
            image.save(buf, format='JPEG', quality=95)
            normalized.append(buf.getvalue())

    upload_start = time.perf_counter()
    urls = []
    for index, data in enumerate(normalized):
        emit('upload_started', image_number=index + 1)
        urls.append(fal_client.upload(data, 'image/jpeg'))
        emit('upload_completed', image_number=index + 1)
    upload_time = time.perf_counter() - upload_start
    payload = make_payload(kind, prompt, urls, tier, size, options)
    request_start = time.perf_counter()
    handle = fal_client.submit(endpoint, arguments=payload)
    emit('fal_submitted', endpoint=endpoint, request_id=handle.request_id)
    seen = set()
    queue_finished = False
    try:
        for status in handle.iter_events(with_logs=True):
            state = type(status).__name__
            if state not in seen:
                emit('fal_status', status=state)
                seen.add(state)
            for item in getattr(status, 'logs', None) or []:
                token = json.dumps(item, sort_keys=True, default=str)
                if token not in seen:
                    emit('fal_log', message=item)
                    seen.add(token)
        queue_finished = True
    except Exception as exc:
        emit('fal_logs_unavailable', error_type=type(exc).__name__)
    response_headers = {}
    if queue_finished:
        try:
            result, response_headers = fal_result_with_headers(handle)
        except Exception as exc:
            emit('fal_headers_unavailable', error_type=type(exc).__name__)
            result = handle.get()
    else:
        result = handle.get()
        try:
            result, response_headers = fal_result_with_headers(handle)
        except Exception as exc:
            emit('fal_headers_unavailable', error_type=type(exc).__name__)
    emit('fal_completed', request_id=handle.request_id, usage=result.get('usage'), timings=result.get('timings'))
    # Completed queue status may contain metrics beyond the model result.
    queue_metrics = None
    try:
        status = handle.status()
        queue_metrics = getattr(status, 'metrics', None)
    except Exception:
        pass  # A status lookup must not discard a successful paid generation.
    fal_time = time.perf_counter() - request_start
    images = result.get('images') or []
    if not images or not images[0].get('url'):
        raise ValueError(f'fal did not return an output image. Request ID: {handle.request_id}')
    with urlopen(images[0]['url'], timeout=120) as response:
        output_bytes = response.read()
    with Image.open(io.BytesIO(output_bytes)) as output:
        actual_size = list(output.size)
    return {
        'label': f'{label_number}. {model} · front · {tier}', 'model': model,
        'endpoint': endpoint, 'request_id': handle.request_id,
        'time_utc': datetime.now(timezone.utc).isoformat(), 'view': 'front', 'gender': 'women',
        'garment_slots': garment_keys, 'input_count': len(ordered),
        'requested_size': size if kind not in ('flux3', 'flux31') else tier,
        'output_size': actual_size, 'settings': options.copy(), 'prompt': prompt,
        'prompt_characters': len(prompt), 'usage': result.get('usage'),
        'provider_timings': result.get('timings'), 'queue_metrics': queue_metrics,
        'provider_response': result, 'seed': result.get('seed'),
        'fal_response_headers': response_headers,
        'fal_billable_units': response_headers.get('billable_units'),
        'token_counts': token_counts(result),
        'upload_seconds': round(upload_time, 2), 'fal_request_seconds': round(fal_time, 2),
        'total_seconds': round(time.perf_counter() - start, 2),
        'estimated_usd': estimate(kind, tier, len(ordered), size, options),
        'image': output_bytes, 'person': person, 'logs': logs,
    }
