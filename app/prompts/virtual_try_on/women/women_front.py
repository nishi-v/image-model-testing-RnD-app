"""Front-view virtual try-on prompt (women).

The sections, in prompt order. Each one is defined in women_sections.py (or
garment_product.py / garment_colour.py); remove a name to drop that section.
"""

from app.prompts.virtual_try_on.garment_colour import colour_change
from app.prompts.virtual_try_on.garment_product import product_details
from app.prompts.virtual_try_on.prompt_utils import build_sections
from app.prompts.virtual_try_on.women.women_sections import (
    blouse, design, dupatta, final_check, fit, frame, images, kurta, lehenga,
    outer_layer, person, pose, product, saree, task,
)

SECTIONS = [
    images,
    task,
    person,
    frame,
    pose,
    product,
    product_details,   # only when product attributes are sent
    blouse,
    lehenga,
    kurta,
    dupatta,
    saree,
    outer_layer,
    design,
    fit,
    colour_change,     # only when colour_change is true
    final_check,
]


def build_prompt(image_refs: dict | None = None) -> dict[str, str]:
    """
    Build the women's front-view prompt.

    Args:
        1. image_refs: garment_keys and, when sent, colour_changes and product.

    Returns:
        1. A dict of {section name: text}, in prompt order; prompt_loader joins them.
    """
    return build_sections(SECTIONS, image_refs, view="front")
