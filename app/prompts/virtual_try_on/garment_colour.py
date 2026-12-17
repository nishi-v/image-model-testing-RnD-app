"""COLOUR CHANGE section of the VTO prompts (every gender).

Added only when the request asks for a colour change. Everything about the
colour change is in this one section, so removing it from a prompt's SECTIONS
removes the feature from that prompt. The changes arrive as (piece, colour)
pairs, e.g. [("Lehenga", "#0F6E6E"), ("Dupatta", "#8B1E3F")].
"""

from app.prompts.virtual_try_on.prompt_utils import Ctx, pick


def colour_change(ctx: Ctx) -> str:
    """COLOUR CHANGE section: which garment photo shows each piece, and its new colour."""
    changes = ctx["colour_changes"]
    if not changes:
        return ""
    fabric = ctx["product"].get("fabric")
    fabric_note = f" ({fabric})" if fabric else ""
    change_lines = "\n".join(f"- {piece}: change the base fabric to {colour}" for piece, colour in changes)
    match_note = pick(ctx, "", "\n- The front try-on already shows these colours: keep the same colours on the same areas.")
    return f"""COLOUR CHANGE (colour only; the design stays exactly the same)
Render the garment in these colours:
{change_lines}
- Only the base fabric of each named piece changes, so it looks as if it was made in that colour.
- Embroidery, borders and motifs keep their existing colours unless they belong to a named piece.
- Metal work (zari, gota, sequins, mirrors, stones, beads) never changes colour.
- The fabric keeps its look{fabric_note}: silk stays shiny, cotton matte, sheer fabric see-through.
- The new colour is even, with natural shading in folds and no patches of the old colour.{match_note}"""
