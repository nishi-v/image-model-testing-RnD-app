"""FLUX 3 and FLUX 3.1 Fast image editing APIs."""
def make_payload(kind, prompt, urls, tier, size, options):
    return {'prompt': prompt, 'image_urls': urls, 'resolution': tier.lower(),
            'aspect_ratio': 'auto', 'enable_prompt_expansion': False,
            'output_format': options['output_format']}


def estimate(kind, tier, count, size, options):
    prices = {'flux31': {'1K': .015, '2K': .04},
              'flux3': {'1K': .048, '1.5K': .07, '2K': .10}}
    return prices[kind][tier]
