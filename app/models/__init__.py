"""Model registry and fal-specific request adapters."""
from . import gpt, seedream, flux, klein

MODELS = {
    'Nano Banana 3': ('gemini-nano-banana-3', 'vertex', 14),
    'GPT Image 2.6 Sunburst': ('openai/gpt-image-2.6/sunburst/edit', 'gpt', 16),
    'GPT Image 2.6 Flare': ('openai/gpt-image-2.6/flare/edit', 'gpt', 16),
    'Seedream 5.5': ('bytedance/seedream/v5.5/edit', 'seedream', 10),
    'FLUX 3.1 Fast': ('blackforestlabs/flux-3.1/fast/edit-image', 'flux31', 10),
    'FLUX 3 Image': ('blackforestlabs/flux-3/edit-image', 'flux3', 10),
    'FLUX 3 Klein': ('blackforestlabs/flux-3/klein/edit-image', 'klein', 10),
}
ADAPTERS = {'gpt': gpt, 'seedream': seedream, 'flux31': flux, 'flux3': flux,
            'klein': klein}


def make_payload(kind, prompt, urls, tier, size, options):
    return ADAPTERS[kind].make_payload(kind, prompt, urls, tier, size, options)


def estimate(kind, tier, count, size, options):
    return ADAPTERS[kind].estimate(kind, tier, count, size, options)
