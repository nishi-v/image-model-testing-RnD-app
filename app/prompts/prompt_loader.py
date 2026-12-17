"""Picks the prompt file for a gender and view and builds the prompt text.
"""

from importlib import import_module

from ..core.app_logging import logger

# Load every prompt file at startup so the first request does not pay for it.
import_module("app.prompts.virtual_try_on.women.women_front")

def fetch_prompt(
    gender: str,
    view_angle: str,
    garment_keys: list[str],
    colour_changes: list[tuple[str, str]] | None = None,
    product: dict[str, str] | None = None,
) -> str:
    """
    Build the full prompt text for a gender and view: loads
    app/prompts/virtual_try_on/<folder>/<folder>_<view>.py and joins the sections
    its build_prompt() returns. Boys and girls share the kid prompts.

    Args:
        1. gender: "men", "women", "boy" or "girl".
        2. view_angle: "front" or "back".
        3. garment_keys: the garment slots sent, in image order (e.g. ["front_1", "back_1", "side_1"]).
        4. colour_changes: (piece, colour) pairs when colour_change is true, e.g. [("Lehenga", "#0F6E6E"), ("Dupatta", "#8B1E3F")]; else None.
        5. product: the product attributes sent (product_name, fabric, ...), or None.

    Returns:
        1. The prompt text.

    Raises:
        1. ValueError: unknown view or missing prompt file.
    """
    if gender != "women" or view_angle != "front":
        raise ValueError("Only women front-view prompts are supported.")

    module_path = "app.prompts.virtual_try_on.women.women_front"

    try:
        module = import_module(module_path)
    except ModuleNotFoundError as exc:
        raise ValueError(f"Prompt module not found: {module_path}") from exc

    image_refs = {"garment_keys": garment_keys}
    if colour_changes:
        image_refs["colour_changes"] = colour_changes
    if product:
        image_refs["product"] = product

    sections = module.build_prompt(image_refs)
    final_prompt = "\n\n".join(sections.values())

    logger.info(
        f"[Prompt Loader] Prompt ready: module={module_path}, "
        f"sections={list(sections)}, colour_changes={colour_changes}, characters={len(final_prompt)}"
    )

    return final_prompt
