"""Editable configuration for wardrobe photo auto-tagging.

Contains text prompts, candidate label sets for zero-shot CLIP classification,
and the reference CIELAB color table for K-Means color mapping.
"""

# ==============================================================================
# 1. CIELAB Reference Color Table
# ==============================================================================
# Documented nearest-color mapping table: Veyra color name -> (L*, a*, b*) in D65 standard illuminant.
# Calculated from representative sRGB hex codes.
# Euclidean distance (Delta E 1976) in LAB space models human perceptual color differences.
REFERENCE_COLOR_TABLE = {
    "white": {"rgb": (250, 250, 250), "lab": (98.0, -0.0, -0.0)},
    "black": {"rgb": (20, 20, 20), "lab": (7.0, 0.0, 0.0)},
    "gray": {"rgb": (128, 128, 128), "lab": (53.6, 0.0, 0.0)},
    "charcoal": {"rgb": (54, 57, 63), "lab": (24.0, -0.6, -3.2)},
    "navy": {"rgb": (15, 29, 65), "lab": (12.5, 4.8, -25.2)},
    "blue": {"rgb": (37, 99, 235), "lab": (45.3, 16.5, -67.8)},
    "sky-blue": {"rgb": (125, 211, 252), "lab": (81.5, -14.6, -26.9)},
    "light-blue": {"rgb": (186, 230, 253), "lab": (89.8, -9.6, -15.1)},
    "indigo": {"rgb": (49, 46, 129), "lab": (23.8, 26.5, -45.7)},
    "teal": {"rgb": (13, 148, 136), "lab": (54.5, -34.8, -4.5)},
    "beige": {"rgb": (230, 220, 195), "lab": (87.8, -0.5, 14.5)},
    "cream": {"rgb": (253, 248, 230), "lab": (97.5, -2.1, 10.4)},
    "khaki": {"rgb": (195, 176, 145), "lab": (72.4, 1.8, 19.3)},
    "tan": {"rgb": (210, 180, 140), "lab": (74.8, 5.8, 25.1)},
    "camel": {"rgb": (193, 154, 107), "lab": (65.2, 8.8, 32.1)},
    "brown": {"rgb": (101, 67, 33), "lab": (32.1, 12.8, 25.4)},
    "olive": {"rgb": (85, 107, 47), "lab": (43.2, -18.5, 30.5)},
    "sage": {"rgb": (158, 179, 147), "lab": (70.6, -12.8, 13.9)},
    "forest-green": {"rgb": (34, 100, 50), "lab": (38.1, -33.4, 21.6)},
    "burgundy": {"rgb": (100, 20, 40), "lab": (21.5, 37.8, 14.2)},
    "maroon": {"rgb": (128, 0, 0), "lab": (25.3, 47.8, 37.8)},
    "wine": {"rgb": (114, 47, 55), "lab": (28.4, 30.2, 11.8)},
    "rust": {"rgb": (183, 65, 14), "lab": (44.5, 45.8, 48.9)},
    "red": {"rgb": (220, 38, 38), "lab": (46.8, 66.8, 48.2)},
    "orange": {"rgb": (234, 88, 12), "lab": (54.8, 52.8, 61.2)},
    "yellow": {"rgb": (234, 179, 8), "lab": (75.8, 12.5, 78.5)},
    "gold": {"rgb": (212, 160, 23), "lab": (68.5, 8.5, 68.2)},
    "pink": {"rgb": (244, 114, 182), "lab": (66.5, 54.8, -10.5)},
    "peach": {"rgb": (251, 191, 150), "lab": (81.2, 16.5, 27.8)},
    "coral": {"rgb": (248, 113, 113), "lab": (63.8, 51.5, 27.2)},
    "purple": {"rgb": (147, 51, 234), "lab": (41.2, 60.5, -67.5)},
    "lavender": {"rgb": (216, 180, 254), "lab": (77.8, 24.5, -31.8)},
    "terracotta": {"rgb": (204, 78, 54), "lab": (48.5, 48.2, 40.5)},
    "denim": {"rgb": (43, 76, 126), "lab": (32.8, 1.5, -34.8)},
}

# ==============================================================================
# 2. Zero-Shot Candidate Label Sets & Text Prompts
# ==============================================================================
# Pre-engineered prompts to maximize cosine separation in CLIP multimodal latent space.

CATEGORY_PROMPTS = {
    "template": "a photo of a {label}",
    "labels": [
        "shirt",
        "t-shirt",
        "polo",
        "sweater",
        "hoodie",
        "jacket",
        "blouse",
        "dress",
        "kurta",
        "kurti",
        "saree",
        "trousers",
        "chinos",
        "jeans",
        "shorts",
        "skirt",
        "sneakers",
        "loafers",
        "boots",
        "sandals",
        "watch",
        "bag",
        "belt",
        "scarf",
        "glasses",
        "hat",
        "necklace",
        "earrings",
    ],
}

PATTERN_PROMPTS = {
    "template": "a clothing item with a {label} pattern",
    "labels": ["solid", "striped", "plaid", "checkered", "graphic", "floral"],
}

SILHOUETTE_PROMPTS = {
    "template": "clothing with a {label} silhouette cut",
    "labels": ["fitted", "straight", "relaxed", "wide_leg", "cropped", "flowy"],
}

NECKLINE_PROMPTS = {
    "template": "garment with a {label} neckline design",
    "labels": ["crew", "v_neck", "collared", "scoop", "boat", "none"],
}

LENGTH_PROMPTS = {
    "template": "clothing of {label} length",
    "labels": ["short", "regular", "long"],
}

# Configurable global confidence cutoff (predictions below this return None)
DEFAULT_CONFIDENCE_THRESHOLD = 0.45
