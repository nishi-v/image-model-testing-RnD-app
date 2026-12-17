"""fal request preparation and cost estimates for the VTO test app."""
import io
import math
from PIL import Image, ImageOps

from app.models import MODELS, make_payload, estimate


def image_size(data, tier, kind):
    """Scale long edge while retaining the original aspect ratio, within API constraints."""
    with Image.open(io.BytesIO(data)) as img:
        width, height = ImageOps.exif_transpose(img).size
    ratio = width / height
    if ratio < 1/3 or ratio > 3:
        raise ValueError('Person image aspect ratio must be between 1:3 and 3:1.')
    side = {'1K': 1024, '1.5K': 1536, '2K': 2048}[tier]
    # Providers have different minimum output areas.
    w, h = (side, side / ratio) if ratio >= 1 else (side * ratio, side)
    min_area = 921600 if kind == 'seedream' else 655360 if kind == 'gpt' else 0
    if w * h < min_area:
        scale = math.sqrt(min_area / (w*h)) * 1.002
        w, h = w*scale, h*scale
    step = 16
    w = max(step, round(w / step) * step)
    h = max(step, round(h / step) * step)
    if max(w, h) > 2048:
        raise ValueError('This aspect ratio cannot meet the selected model minimum while staying within the 2K long-edge cap.')
    return {'width': w, 'height': h}

