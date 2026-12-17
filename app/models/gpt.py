"""GPT Image 2.6 Sunburst and Flare edit API."""
def make_payload(kind, prompt, urls, tier, size, options):
    return {'prompt': prompt, 'image_urls': urls, 'image_size': size,
            'quality': options['quality'], 'reasoning_effort': options['reasoning_effort'],
            'output_format': options['output_format'], 'num_images': 1}


def estimate(kind, tier, count, size, options):
    # The documented output does not guarantee the token usage needed for total cost.
    return None
