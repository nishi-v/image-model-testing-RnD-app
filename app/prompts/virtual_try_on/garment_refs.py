"""Garment photo list for the VTO prompts.

Image order sent to Gemini: IMAGE 1 is always the user image, the garment
photos follow from IMAGE 2 in the slot order below, and for the back view the
front try-on result comes last. garment_block() writes that list for the
prompt; the prompts call the garment photos together "the garment photos".

Slot keys match the API's upload fields (`garment_<key>_file` in
routes/virtual_try_on.py), in the same order; keep them in sync.
"""

from dataclasses import dataclass

# How the prompts refer to all garment photos together.
GARMENT_PHOTOS = "the garment photos"


@dataclass(frozen=True)
class GarmentSlot:
    key: str
    label: str
    group: str  # "front" | "back" | "angle" | "closeup"
    role: str   # what the photo shows


GARMENT_SLOTS: tuple[GarmentSlot, ...] = (
    GarmentSlot("front_1", "FRONT 1", "front", "full front view; the main reference for the front"),
    GarmentSlot("front_2", "FRONT 2", "front", "another front view"),
    GarmentSlot("back_1", "BACK 1", "back", "full back view; the main reference for the back"),
    GarmentSlot("back_2", "BACK 2", "back", "another back view"),
    GarmentSlot("side_1", "SIDE 1", "angle", "side or three-quarter view"),
    GarmentSlot("side_2", "SIDE 2", "angle", "another side view"),
    GarmentSlot("top_closeup", "TOP CLOSE-UP 1", "closeup", "close-up of the upper part (neckline, blouse, shoulders)"),
    GarmentSlot("top_closeup_2", "TOP CLOSE-UP 2", "closeup", "another close-up of the upper part"),
    GarmentSlot("bottom_closeup", "BOTTOM CLOSE-UP 1", "closeup", "close-up of the lower part (hem, border, pleats)"),
    GarmentSlot("bottom_closeup_2", "BOTTOM CLOSE-UP 2", "closeup", "another close-up of the lower part"),
)

_SLOTS_BY_KEY = {s.key: s for s in GARMENT_SLOTS}


def garment_block(garment_keys: list[str], view: str) -> str:
    """
    Write the GARMENT PHOTOS list: which image is which garment photo, and how to read them.

    Args:
        1. garment_keys: the garment slots sent (front_1, back_1, side_1 ...), in slot order.
        2. view: "front" or "back"; the back view adds the front try-on as the last image.

    Returns:
        1. The text embedded in every prompt.
    """
    lines = ["GARMENT PHOTOS: one product, seen from different angles."]
    lines += [
        f"- IMAGE {n} = {_SLOTS_BY_KEY[k].label}: {_SLOTS_BY_KEY[k].role}."
        for n, k in enumerate(garment_keys, start=2)
    ]
    if view == "back":
        lines.append(f"- IMAGE {len(garment_keys) + 2} (the last image) = the FRONT TRY-ON already made of this person.")
    lines += [
        "",
        "HOW TO READ THE GARMENT PHOTOS",
        "- Full views decide where each design sits. Close-ups only add fine detail for their own area.",
        "- Some photos may show the set with a layer (dupatta, jacket, cape) taken off. The product still includes that layer.",
        "- The people in these photos are only mannequins: copy the clothes, never their body, face, skin, hair, pose, jewellery or footwear.",
    ]
    if not any(_SLOTS_BY_KEY[k].group == "back" for k in garment_keys):
        lines.append("- There is no back photo: make the back from what the side and close-up photos show, otherwise plain in the same fabric.")
    return "\n".join(lines)
