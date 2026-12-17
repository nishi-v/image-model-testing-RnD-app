"""ByteDance Seedream 5.5 edit API."""
def make_payload(kind, prompt, urls, tier, size, options):
    return {'prompt': prompt, 'image_urls': urls, 'image_size': size,
            'output_format': options['output_format'], 'num_images': 1,
            'watermark': False, 'background': 'auto'}


def estimate(kind, tier, count, size, options):
    pixels = size['width'] * size['height']
    return (.03 if pixels <= 2601123 else .0525 if pixels <= 4624220 else .1185) + .012 * count
