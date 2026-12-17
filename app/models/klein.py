"""FLUX 3 Klein edit API."""
def make_payload(kind, prompt, urls, tier, size, options):
    payload = {'prompt': prompt, 'image_urls': urls, 'image_size': size,
               'enable_prompt_expansion': False,
               'output_format': options['output_format'], 'num_images': 1}
    if options.get('seed') is not None: payload['seed'] = options['seed']
    return payload


def estimate(kind, tier, count, size, options):
    return None  # Custom dimensions do not necessarily correspond to listed tier prices.
