"""Small helpers shared by every VTO prompt file.

Every prompt section is a function that takes the prompt context (ctx) and
returns its text, or "" when it does not apply. A prompt file lists its
sections in order (SECTIONS); build_sections() runs them. To drop a section
from a prompt, remove it from that list.

ctx keys:
    view            "front" or "back"
    garment_keys    the garment slots sent, in image order
    product         the product attributes sent ({} if none)
    colour_changes  [(piece, colour), ...] or None
    child           "boy" or "girl" (kids' prompts only)
"""

from typing import Any, Callable

Ctx = dict[str, Any]
Section = Callable[[Ctx], str]


def tidy(text: str) -> str:
    """
    Remove the code indentation from a prompt section (it only costs tokens).

    Args:
        1. text: the section text as written in the code.

    Returns:
        1. The same text with each line's leading and trailing spaces removed.
    """
    return "\n".join(line.strip() for line in text.strip().splitlines())


def pick(ctx: Ctx, front: str, back: str) -> str:
    """
    Choose the wording for the current view.

    Args:
        1. ctx: the prompt context.
        2. front: text for the front view.
        3. back: text for the back view.

    Returns:
        1. front or back, matching ctx["view"].
    """
    return front if ctx["view"] == "front" else back


def build_sections(sections: list[Section], image_refs: dict | None, view: str) -> dict[str, str]:
    """
    Run a prompt's sections in order and keep the ones that apply.

    Args:
        1. sections: the section functions, in prompt order.
        2. image_refs: garment_keys and, when sent, product, colour_changes and child.
        3. view: "front" or "back".

    Returns:
        1. A dict of {section name: text}, in prompt order; prompt_loader joins them.
    """
    ctx: Ctx = {"garment_keys": ["front_1", "back_1", "side_1"], "colour_changes": None, "child": "girl", **(image_refs or {})}
    ctx["product"] = ctx.get("product") or {}
    ctx["view"] = view
    out = {}
    for section in sections:
        text = section(ctx)
        if text:
            out[section.__name__] = text
    return out
