"""PRODUCT DETAILS section of the VTO prompts (every gender).

Added only when the request sends product attributes (product_name,
product_type, fabric, embroidery, craft, fit, components); each one is used as
sent. The photos stay the authority for the exact design.
"""

from app.prompts.virtual_try_on.prompt_utils import Ctx

# Attribute -> label in the prompt, in prompt order.
LABELS = (
    ("product_name", "Product"),
    ("product_type", "Type"),
    ("components", "Pieces"),
    ("fabric", "Fabric"),
    ("embroidery", "Work"),
    ("craft", "Craft"),
    ("fit", "Fit (at the wearer's own size)"),
)


def product_details(ctx: Ctx) -> str:
    """
    PRODUCT DETAILS section; only the attributes that were sent appear.

    Args:
        1. ctx: the prompt context; uses ctx["product"].

    Returns:
        1. The section text, or "" when no attributes were sent.
    """
    product = ctx["product"]
    lines = [f"- {label}: {product[key]}" for key, label in LABELS if product.get(key)]
    if not lines:
        return ""
    return "PRODUCT DETAILS (from the catalogue; if they disagree with the photos, the photos win)\n" + "\n".join(lines)
