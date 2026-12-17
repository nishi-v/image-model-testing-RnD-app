"""Build the original React women front-view VTO prompt."""
from app.prompts.prompt_loader import fetch_prompt
from app.prompts.virtual_try_on.garment_refs import GARMENT_SLOTS


def build_prompt(garment_keys, colour_changes=None, product=None):
    return fetch_prompt("women", "front", garment_keys, colour_changes, product)
