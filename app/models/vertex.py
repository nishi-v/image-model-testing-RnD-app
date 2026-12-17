"""Nano Banana 3 generation using a Vertex service-account credential."""
import io
from PIL import Image, ImageOps
from google import genai
from google.genai import types
from google.oauth2 import service_account

MODEL_ID = 'gemini-nano-banana-3'


def closest_aspect_ratio(data):
    with Image.open(io.BytesIO(data)) as image:
        width, height = ImageOps.exif_transpose(image).size
    ratios = [(1,1),(1,4),(1,8),(2,3),(3,2),(3,4),(4,3),(4,5),(5,4),(4,1),(8,1),(9,16),(16,9),(21,9)]
    w, h = min(ratios, key=lambda pair: abs(pair[0] / pair[1] - width / height))
    return f'{w}:{h}'


def generate(prompt, images, tier, credentials_info, project_id):
    credentials = service_account.Credentials.from_service_account_info(
        credentials_info, scopes=['https://www.googleapis.com/auth/cloud-platform'])
    client = genai.Client(vertexai=True, project=project_id, location='global', credentials=credentials,
                          http_options=types.HttpOptions(timeout=180000))
    aspect = closest_aspect_ratio(images[0])
    parts = [prompt]
    for data in images:
        with Image.open(io.BytesIO(data)) as image:
            parts.append(ImageOps.exif_transpose(image).convert('RGB').copy())
    response = client.models.generate_content(
        model=MODEL_ID, contents=parts,
        config=types.GenerateContentConfig(response_modalities=['Image'],
            image_config=types.ImageConfig(image_size=tier, aspect_ratio=aspect),
            thinking_config=types.ThinkingConfig(thinking_level='minimal')))
    usage = response.usage_metadata.model_dump(mode='json', exclude_none=True) if response.usage_metadata else None
    for candidate in response.candidates or []:
        if candidate.content:
            for part in candidate.content.parts or []:
                if part.inline_data and part.inline_data.data:
                    return bytes(part.inline_data.data), usage, getattr(response, 'response_id', None), aspect
    raise ValueError('Vertex returned no image; the request may have been blocked or failed.')
