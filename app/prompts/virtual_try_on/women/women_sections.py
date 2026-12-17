"""Every section of the women's VTO prompts (front and back).

One function per section; each takes the prompt context (see prompt_utils)
and returns its text, or "" when it does not apply. women_front.py and
women_back.py list the sections they use, in order. To change a rule, edit
its section here; to drop a section, remove it from those lists.
"""

from app.prompts.virtual_try_on.garment_refs import garment_block
from app.prompts.virtual_try_on.prompt_utils import Ctx, pick, tidy


# ---------- the images and the task ----------

def images(ctx: Ctx) -> str:
    """IMAGES section: what IMAGE 1 is, then the garment photo list."""
    first = pick(ctx, "IMAGE 1 = the woman, in her own photo.", "IMAGE 1 = the woman: her face, body, skin and hair.")
    return first + "\n" + garment_block(ctx["garment_keys"], ctx["view"])


def task(ctx: Ctx) -> str:
    """TASK section: what to make, and the core rules."""
    goal = pick(
        ctx,
        "Edit IMAGE 1 so the same woman wears the product from the garment photos, like a real photo of her taken a moment later in the same place.",
        "Show the woman from IMAGE 1 from behind, wearing the product as in the front try-on (the last image): she has turned around on the same spot, at the same size, with the same camera, room and light.",
    )
    source = pick(ctx, "IMAGE 1", "the front try-on")
    return tidy(f"""
    TASK
    {goal}
    Think of it as a tailor making this exact garment for her and her putting it on, not as cutting the garment out of a photo and pasting it on her.
    1. {source} is a locked photo: her body, proportions, position, crop, light, colours and background stay exactly the same. Only the clothes change.
    2. The garment photos are used only for the clothes. Their model's body, shape, size and pose are never used.
    3. The design (cut, neckline, sleeves, borders, motifs, tassels) is exactly the product: nothing added, nothing left out.
    4. The drape is new: the cloth falls naturally on her own body and pose, with gravity.
    """)


def sources(ctx: Ctx) -> str:
    """WHICH IMAGE DECIDES WHAT section (back view)."""
    return tidy("""
        WHICH IMAGE DECIDES WHAT
        - Her body, skin and hair: IMAGE 1.
        - Room, camera, crop, her position, light and the outfit: the front try-on.
        - The garment's design: the garment photos (the back photos for the back).
        - Nothing comes from the body of the model in the garment photos.
    """)


# ---------- the woman ----------

def person(ctx: Ctx) -> str:
    """HER BODY section: what stays exactly as in IMAGE 1."""
    if ctx["view"] == "back":
        return tidy("""
            HER BODY (keep exactly, seen from behind)
            - Body shape, size, height, shoulders, arms, waist and hips: exactly hers, with the same width and outline. Never slimmer, thicker, taller or idealised.
            - Hair: the same colour, length and style as in IMAGE 1. Skin: her own tone and texture.
            - Accessories and footwear: only her own, nothing added.
            - She is the only body in the output. The model in the garment photos is only a hanger for the clothes: her body, shape, posture, hands and feet are never copied or blended in.
        """)
    return tidy("""
        HER BODY AND FACE (keep exactly as in IMAGE 1)
        - Face, expression, makeup and hair: unchanged from IMAGE 1.
        - Body: the same shoulder width, arm thickness, bust, waist, hips, midriff, thighs and legs, with the same outline in the frame. Never slimmer, thicker, taller, curvier or idealised.
        - The cloth follows her outline. Loose cloth does not make her bigger, and fitted cloth does not make her slimmer.
        - Skin: her own tone and texture, also where the new neckline or sleeves show skin.
        - Jewellery, accessories and footwear: only what she wears in IMAGE 1.
        - She is the only body in the output. The model in the garment photos is only a hanger for the clothes: her body, shape, skin, face, posture, hands and feet are never copied or blended in.
    """)


def frame(ctx: Ctx) -> str:
    """FRAME AND SCALE section: same crop, same positions, same photo."""
    source = pick(ctx, "IMAGE 1", "the front try-on")
    return tidy(f"""
    FRAME, LIGHT AND SCALE (keep exactly as in {source})
    - The output has the same crop, camera distance, angle and framing as {source}. She does not move forward, back or sideways, and nothing is zoomed, extended or recentred.
    - Her head, shoulders, waist, hips and every visible limb stay at the same positions and size in the frame.
    - The frame edge is fixed. A body part cut off by the edge in {source} (feet, legs, hands, the top of the head) stays cut off in the same place. Never draw feet, ankles, shoes or floor that {source} does not show.
    - The garment is cut off by the same edge. A long skirt, saree or dupatta that goes past the edge simply leaves the frame, and that is correct.
    - No relighting, brightening, smoothing, colour grading, sharpening or beauty filter. Exposure, white balance, shadows, grain and sharpness stay as in {source}.
    - The garment takes the light already in {source} (same direction, softness and colour) and casts shadows that match the existing ones.
    """)


def pose(ctx: Ctx) -> str:
    """POSE section: the pose stays; only small, needed hand changes."""
    src = pick(ctx, "IMAGE 1", "the front try-on")
    base = pick(ctx, "Her pose, head direction and gaze stay as in IMAGE 1.", "Her stance from the front try-on, seen from behind.")
    return tidy(f"""
    POSE
    - {base}
    - Arms, hands, legs and feet stay exactly where they are in {src}, with the same rings and bangles.
    - The only exception is a visible hand. It may move slightly only where a garment part physically needs it (for example, a dupatta resting on the forearm). It stays the same size and skin tone, with five fingers.
    - Feet are never moved, redrawn or added. If feet are visible, they stay exactly as in {src}, and the hem falls over or around them. If they are not visible, they stay out of the picture.
    - Cloth may cover part of an arm, but never a whole visible arm or hand.
    """)


# ---------- the product ----------

def product(ctx: Ctx) -> str:
    """THE PRODUCT section: what the product is and what it replaces."""
    rule = "- Design details exist only if a garment photo shows them: border, tassels, latkans, neckline, blouse cut, sleeves, embroidery, lace, buttons, piping. If no photo shows a detail, that area is plain fabric."
    if ctx["view"] == "back":
        return tidy(f"""
            THE PRODUCT
            - She wears the same outfit as in the front try-on.
            {rule}
        """)
    return tidy(f"""
        THE PRODUCT
        - The product is every piece in the garment photos; a set is worn complete.
        - It replaces her clothes wherever it covers her; her other clothes stay unless they clearly clash. Her old clothes never shape the new garment.
        {rule}
    """)


# ---------- one section per piece ----------

def blouse(ctx: Ctx) -> str:
    """BLOUSE OR TOP section."""
    neck = pick(
        ctx,
        "Neckline: the same shape, width and depth as in the photos, measured against her own shoulders and collarbones.",
        "Back neck: the same shape and depth as in the back photos. Hooks, dori and latkans only as the back photos show them.",
    )
    return tidy(f"""
        BLOUSE OR TOP (if the product has one)
        - {neck}
        - Never raise, close, fill or deepen the neckline; openings, cut-outs and sheer panels show her own skin.
        - Sleeves, length, hem, back and closures as in the photos; no extra cut-outs, straps, tie-ups or tassels.
        - Only its own colour and work; motifs from other pieces never move onto a plain blouse.
    """)


def lehenga(ctx: Ctx) -> str:
    """LEHENGA OR SKIRT section."""
    return tidy("""
        LEHENGA OR SKIRT (if the product has one)
        - The same length as in the photos, measured on her legs. If the hem falls below the frame edge, the skirt runs out of the frame. Never show the hem or feet by moving the camera.
        - The same fullness, panels and pleats, sized to her hips. It hangs soft and heavy from the waist, never a stiff bell and never wider than in the photos.
        - Waistband, hem border, tassels and latkans only as the photos show them, with the same count and spacing.
    """)


def kurta(ctx: Ctx) -> str:
    """KURTA, DRESS OR TUNIC section."""
    return tidy("""
        KURTA, DRESS OR TUNIC (if the product has one)
        - The same length, cut, side slits and hem as in the photos, measured on her body.
        - Bottoms (palazzo, sharara, salwar, churidar, pants) keep their own shape, width and length.
        - No slits, pockets, buttons, lace or embroidery that the photos do not show.
    """)


def dupatta(ctx: Ctx) -> str:
    """DUPATTA section."""
    default = pick(ctx, "over her right shoulder, falling down the front", "over her right shoulder, falling down her back")
    return tidy(f"""
        DUPATTA (if the product has one)
        - Its own design: base colour, sheerness, borders, buttas, end panels and tassels only as the photos show.
        - Worn the way the photos suggest (if unclear: {default}), placed on her body without moving her arms.
        - It rests on her shoulder or arm and hangs straight down by gravity, with new soft folds. It never floats or flies, and never hides her face, a whole arm or a hand.
    """)


def saree(ctx: Ctx) -> str:
    """SAREE section."""
    drape = pick(
        ctx,
        "Draped as the photos show (Nivi if unclear): waist tuck, an even fan of pleats, one wrap round the hips, pallu over the shoulder.",
        "From behind: the wrap round her hips and the pallu falling from the shoulder down her back, as the photos show.",
    )
    return tidy(f"""
        SAREE (if the product is a saree)
        - {drape}
        - The border runs along the hem, every pleat edge and the pallu; the pallu end-piece keeps every band of its design.
        - Pleats fall straight down in a soft fan; the pallu hangs by gravity. Where they pass the frame edge, they leave the frame.
    """)


def outer_layer(ctx: Ctx) -> str:
    """JACKET, CAPE OR SHRUG section."""
    return tidy("""
        JACKET, CAPE OR SHRUG (if the product has one)
        - A separate layer with its own edges and length, worn over the outfit as the photos show, resting on her shoulders.
        - An inner layer that shows but is not part of the set is a plain fitted black top.
    """)


# ---------- every piece ----------

def design(ctx: Ctx) -> str:
    """DESIGN AND EMBROIDERY section."""
    return tidy("""
        DESIGN AND EMBROIDERY (every piece)
        - The same motifs, technique, colours, size, count, spacing and placement on the garment as in the photos. Plain areas stay plain.
        - The design is woven or stitched into the cloth: motifs bend, turn and shorten with every new fold, and disappear partly inside deep folds. Never a flat image laid on top.
        - Zari, gota and zardozi keep their metal tone; sequins, mirrors and stones show as small glints in her light; prints stay flat.
        - Borders keep their width, band order and colours, and follow the hem unbroken through folds.
    """)


def fit(ctx: Ctx) -> str:
    """FIT AND DRAPE section."""
    uncovered = pick(ctx, "her skin or the background", "her skin, hair or the background")
    light = pick(ctx, "IMAGE 1's light", "the light of the front try-on")
    return tidy(f"""
    FIT AND DRAPE
    - Only her body fills the garment; it is sized to her as she is, and if the cut is wider or narrower, it hangs or gathers on her like real cloth, never reshaping her.
    - Gravity decides the fall: the cloth rests on her shoulders, bust, waist and hips and hangs down from them. Nothing lifts, flares, floats or blows as if in wind.
    - The folds are new and created for her pose: tension folds at the waist, hips and bent arms, soft vertical folds below. The folds and creases of the garment photos are never reused.
    - Frills, ruffles, pleats, gathers and tassels keep their count, position and width, but each one falls with its own slightly different curve, never identical repeats.
    - It looks worn, not pasted: the edges sit naturally on her skin, with soft contact shadows where the cloth touches her body.
    - Each fabric keeps its look (silk shines, cotton is matte, net and organza are see-through), lit by {light}.
    - Her old clothes are fully replaced; where they were bigger, show {uncovered}.
    """)


# ---------- check ----------

def final_check(ctx: Ctx) -> str:
    """FINAL CHECK section."""
    if ctx["view"] == "back":
        return tidy("""
            FINAL CHECK (fix any mismatch before returning)
            - One woman, from behind: IMAGE 1's body shape, size, skin and hair; nothing of the garment photos' model.
            - The front try-on's crop, scale, camera, room and light; no relighting or retouching.
            - Feet, legs and the floor appear only if the front try-on shows them; the garment is cut by the same frame edge.
            - The back matches the back photos piece by piece; nothing invented.
            - The cloth hangs naturally by gravity with new folds; it looks worn, not pasted.
        """)
    return tidy("""
        FINAL CHECK (fix any mismatch before returning)
        - The same woman and photo as IMAGE 1: face, body outline and size, skin, hair, jewellery, background and light; no relighting or retouching.
        - Nothing of the garment photos' model: no body shape, face, hands, feet or posture.
        - The same crop and position; arms, legs and feet where they were. Feet, legs and the floor appear only if IMAGE 1 shows them; the garment is cut by the same frame edge.
        - The garment matches the photos piece by piece; nothing invented, nothing missing.
        - The cloth hangs naturally by gravity with new folds; it looks worn, not pasted.
    """)
