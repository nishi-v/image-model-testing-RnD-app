"""Garment rules for the women's VTO prompts (front and back).

One section per piece of clothing (blouse, lehenga, kurta, dupatta, saree,
jacket), then the design and the fit rules that apply to every piece. Each
section only matters when the product has that piece. Wording that differs
between the front and back view is in FRONT and BACK below.
"""

from app.prompts.virtual_try_on.prompt_utils import tidy

# Wording that changes with the view.
FRONT = {
    "neck": "Neckline: the same shape, width and depth as in the photos. Its lowest point sits at the same place on her body as on the model in the photos (base of the throat, collarbones, mid-chest or bust line).",
    "blouse_extra": "",
    "dupatta_default": "over her right shoulder, falling down the front",
    "saree_wear": "Draped in the style the photos show (Nivi if unclear): waist tuck, an even fan of front pleats, one wrap round the hips, pallu over the shoulder.",
    "uncovered": "her skin or the background",
}
BACK = {
    "neck": "Back neck: the same shape and depth as in the back photos (nape, upper back or shoulder-blade level).",
    "blouse_extra": "\n- Hooks, tie-up dori and latkans only as the back photos show them.\n- Her hair may cover part of the blouse back but never changes its design.",
    "dupatta_default": "over her right shoulder, its back end falling down her back",
    "saree_wear": "From behind: the wrap round her hips and the pallu falling from the shoulder down her back, as the photos show.",
    "uncovered": "her skin, hair or the background",
}


def build_garment_sections(view: str) -> dict[str, str]:
    """
    Write the piece-by-piece garment sections of the women's prompts.

    Args:
        1. view: "front" or "back".

    Returns:
        1. A dict of {section name: text}, in prompt order.
    """
    v = FRONT if view == "front" else BACK
    return {
        "blouse": tidy(f"""
            BLOUSE OR TOP (if the product has one)
            - {v["neck"]}
            - Never raise, close or fill the neckline, and never cut it deeper. The opening shows her own skin. The same goes for cut-outs and sheer panels.
            - Sleeves: the same type, length and border.
            - Its own colour and work only; motifs from other pieces never move onto a plain blouse.{v["blouse_extra"]}
        """),

        "lehenga": tidy("""
            LEHENGA OR SKIRT (if the product has one)
            - The same length: it ends where it ends in the photos (ankle or floor).
            - The same fullness and flare, with the same panels, pleats and hem border. Soft and natural, never a stiff bell.
            - Waistband, tassels and latkans only as the photos show them.
        """),

        "kurta": tidy("""
            KURTA, DRESS OR TUNIC (if the product has one)
            - The same length (hip, knee or calf), cut, side slits and hem as in the photos.
            - Bottoms (palazzo, sharara, salwar, churidar, pants) keep their own shape, width and length.
        """),

        "dupatta": tidy(f"""
            DUPATTA (if the product has one)
            - Its own design, never replaced: base colour, sheerness, borders, buttas and end panels as the photos show.
            - Worn the way the photos suggest (if unclear: {v["dupatta_default"]}).
            - It rests on her shoulder or arm, or is held in her hand. It never floats and never hides her face.
        """),

        "saree": tidy(f"""
            SAREE (if the product is a saree)
            - {v["saree_wear"]} The folds are new, not copied from the photos.
            - The border runs along the hem, every pleat edge and the pallu.
            - The pallu keeps its own motifs and borders. Its end-piece is copied band by band, never replaced by plain stripes or the body border.
            - The pleats end just above the floor.
        """),

        "outer_layer": tidy("""
            JACKET, CAPE OR SHRUG (if the product has one)
            - A separate layer with its own edges and length, worn over the outfit as the photos show.
            - If it leaves an inner layer visible that is not part of the set, that inner is a plain fitted black top.
        """),

        "design": tidy("""
            DESIGN AND EMBROIDERY (every piece)
            - The same motifs, technique, colours, size, count, spacing and placement as in the photos.
            - Plain areas stay plain. Decorated areas stay fully decorated, also inside folds and pleats.
            - Never add work, and never drop work that is visible.
            - Zari, gota and zardozi keep their exact metal tone: gold stays gold, silver stays silver.
            - Sequins, mirrors, stones and beads show as small separate glints. Prints stay flat.
            - Borders keep their width, band order and colours, unbroken through folds.
            - Edges keep their finish (piping, lace, scallops, gota).
        """),

        "fit": tidy(f"""
            FIT AND DRAPE
            - The garment is fitted to her body as it is; her body never changes to fit the garment.
            - Each hem and sleeve ends at the same place on her body as on the model in the photos. Extra length becomes folds, never extra height.
            - The folds are new and natural for her body and pose; never copy the folds or shape of the photo.
            - It looks worn, not pasted: soft gravity folds and contact shadows, nothing stiff or floating.
            - Each fabric keeps its look: silk and satin shine, cotton and linen are matte, georgette, net and organza are see-through. Lit by the light of IMAGE 1.
            - Her old clothes are fully replaced. Where they were bigger than the new garment, show {v["uncovered"]}.
        """),
    }
