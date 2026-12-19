"""Image tagging service for wardrobe garments.

Provides automated color extraction via K-Means in CIELAB color space,
and zero-shot attribute classification (category, pattern, silhouette, neckline, length)
using pretrained CLIP-family models behind a clean provider interface.

Lazily imports ML dependencies. If ML packages are absent, gracefully falls back
to color-only extraction with clear diagnostic flags.
"""

from abc import ABC, abstractmethod
import logging
import math
from typing import Dict, Any, Tuple, Optional, List
import numpy as np
from PIL import Image

from backend.app.recommendation.tagging_config import (
    REFERENCE_COLOR_TABLE,
    CATEGORY_PROMPTS,
    PATTERN_PROMPTS,
    SILHOUETTE_PROMPTS,
    NECKLINE_PROMPTS,
    LENGTH_PROMPTS,
    DEFAULT_CONFIDENCE_THRESHOLD,
)
from backend.app.schemas.constants import CATEGORY_TO_SLOT

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. CIELAB Color Space Transformation & Euclidean Distance (Delta E 1976)
# ==============================================================================

def rgb_to_lab(rgb_array: np.ndarray) -> np.ndarray:
    """Convert RGB numpy array [0..255] to CIELAB space using D65 reference white.
    
    Uses standard sRGB to XYZ matrix, followed by nonlinear XYZ to LAB mapping.
    """
    # 1. Normalize sRGB to [0, 1]
    rgb = rgb_array.astype(np.float64) / 255.0

    # 2. Linearize sRGB gamma
    mask = rgb > 0.04045
    rgb[mask] = np.power((rgb[mask] + 0.055) / 1.055, 2.4)
    rgb[~mask] = rgb[~mask] / 12.92

    # 3. Convert to XYZ (sRGB D65 matrix)
    x = rgb[:, 0] * 0.4124564 + rgb[:, 1] * 0.3575761 + rgb[:, 2] * 0.1804375
    y = rgb[:, 0] * 0.2126729 + rgb[:, 1] * 0.7151522 + rgb[:, 2] * 0.0721750
    z = rgb[:, 0] * 0.0193339 + rgb[:, 1] * 0.1191920 + rgb[:, 2] * 0.9503041

    # D65 Reference White Point
    xn, yn, zn = 0.95047, 1.00000, 1.08883
    x = x / xn
    y = y / yn
    z = z / zn

    # 4. Nonlinear XYZ to LAB transform
    epsilon = 0.008856
    kappa = 903.3

    def f(val):
        res = np.empty_like(val)
        m = val > epsilon
        res[m] = np.cbrt(val[m])
        res[~m] = (kappa * val[~m] + 16.0) / 116.0
        return res

    fx = f(x)
    fy = f(y)
    fz = f(z)

    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b = 200.0 * (fy - fz)

    return np.stack([L, a, b], axis=-1)


def rgb_to_cielab(r: int, g: int, b: int) -> Tuple[float, float, float]:
    """Convert a single sRGB triple (0-255) to CIELAB (L*, a*, b*)."""
    arr = np.array([[r, g, b]], dtype=np.float32)
    lab = rgb_to_lab(arr)[0]
    return float(lab[0]), float(lab[1]), float(lab[2])


def find_nearest_reference_color(lab_point: Tuple[float, float, float]) -> Tuple[str, float]:
    """Find closest reference color in CIELAB table using Delta E Euclidean distance.
    
    Returns (color_name, confidence).
    """
    target_l, target_a, target_b = lab_point
    best_color = "gray"
    min_dist = float("inf")

    for color_name, info in REFERENCE_COLOR_TABLE.items():
        ref_l, ref_a, ref_b = info["lab"]
        dist = math.sqrt(
            (target_l - ref_l) ** 2 +
            (target_a - ref_a) ** 2 +
            (target_b - ref_b) ** 2
        )
        if dist < min_dist:
            min_dist = dist
            best_color = color_name

    # Confidence heuristic: distance <= 10 is near-exact (~0.98), distance >= 55 is marginal (~0.30)
    confidence = max(0.1, min(0.99, 1.0 - (min_dist / 60.0)))
    return best_color, round(confidence, 3)


def extract_colors_from_image(
    image: Image.Image,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
) -> Dict[str, Any]:
    """Extract dominant primary and secondary colors using K-Means in CIELAB space.
    
    Ignores transparent cutout margins and near-white canvas borders.
    """
    img_rgba = image.convert("RGBA")
    arr = np.array(img_rgba)

    # Filter foreground pixels: alpha > 45, and ignore near-white backgrounds (e.g. >248 on RGB)
    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3]

    is_foreground = (alpha > 45)
    # If the image was not background-removed, filter out pure white backgrounds
    is_pure_white = (rgb[:, :, 0] > 248) & (rgb[:, :, 1] > 248) & (rgb[:, :, 2] > 248)
    valid_mask = is_foreground & (~is_pure_white)

    foreground_pixels = rgb[valid_mask]

    # If foreground pixel count is too low, fall back to center crop
    if len(foreground_pixels) < 100:
        h, w, _ = arr.shape
        center_crop = rgb[int(h * 0.25):int(h * 0.75), int(w * 0.25):int(w * 0.75)]
        foreground_pixels = center_crop.reshape(-1, 3)

    if len(foreground_pixels) == 0:
        return {
            "primary": {"value": None, "confidence": 0.0},
            "secondary": {"value": None, "confidence": 0.0},
        }

    # Downsample if too large for fast K-Means
    if len(foreground_pixels) > 5000:
        indices = np.random.RandomState(42).choice(len(foreground_pixels), size=5000, replace=False)
        foreground_pixels = foreground_pixels[indices]

    # Convert RGB pixels to CIELAB
    lab_pixels = rgb_to_lab(foreground_pixels)

    # K-Means clustering (k=3)
    k = min(3, len(lab_pixels))
    try:
        from sklearn.cluster import KMeans
        kmeans = KMeans(n_clusters=k, n_init=3, random_state=42)
        labels = kmeans.fit_predict(lab_pixels)
        centers = kmeans.cluster_centers_

        counts = np.bincount(labels, minlength=k)
        sorted_indices = np.argsort(counts)[::-1]
    except Exception:
        # Fallback to median LAB point if sklearn is unavailable
        median_lab = np.median(lab_pixels, axis=0)
        best_col, conf = find_nearest_reference_color((median_lab[0], median_lab[1], median_lab[2]))
        val = best_col if conf >= confidence_threshold else None
        return {
            "primary": {"value": val, "confidence": conf},
            "secondary": {"value": None, "confidence": 0.0},
        }

    # 1. Primary Color
    primary_idx = sorted_indices[0]
    prim_lab = centers[primary_idx]
    primary_color, prim_conf = find_nearest_reference_color((prim_lab[0], prim_lab[1], prim_lab[2]))
    primary_val = primary_color if prim_conf >= confidence_threshold else None

    # 2. Secondary Color (must represent >= 15% of pixels and be perceptually distinct)
    secondary_val = None
    sec_conf = 0.0
    total_pix = len(lab_pixels)

    if len(sorted_indices) > 1:
        sec_idx = sorted_indices[1]
        sec_prop = counts[sec_idx] / total_pix
        if sec_prop >= 0.15:
            sec_lab = centers[sec_idx]
            dist_to_prim = math.sqrt(
                (sec_lab[0] - prim_lab[0]) ** 2 +
                (sec_lab[1] - prim_lab[1]) ** 2 +
                (sec_lab[2] - prim_lab[2]) ** 2
            )
            if dist_to_prim > 15.0:
                candidate_sec, s_conf = find_nearest_reference_color((sec_lab[0], sec_lab[1], sec_lab[2]))
                if candidate_sec != primary_color:
                    sec_conf = s_conf
                    if sec_conf >= confidence_threshold:
                        secondary_val = candidate_sec

    return {
        "primary": {"value": primary_val, "confidence": prim_conf, "raw_color": primary_color},
        "secondary": {"value": secondary_val, "confidence": sec_conf},
    }


# ==============================================================================
# 2. Zero-Shot Multimodal Model Providers (Clean Interface)
# ==============================================================================

class BaseTaggingProvider(ABC):
    """Abstract interface for zero-shot garment attribute classification."""

    @abstractmethod
    def predict_attributes(self, image: Image.Image) -> Dict[str, Tuple[str, float]]:
        """Predict (label, confidence) for category, pattern, silhouette, neckline, length."""
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        pass


class OpenCLIPProvider(BaseTaggingProvider):
    """Zero-shot attribute classifier powered by open_clip (OpenAI ViT-B/32)."""

    def __init__(self):
        import torch
        import open_clip

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("Initializing OpenCLIPProvider on device %s...", self.device)
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            "ViT-B-32", pretrained="openai"
        )
        self.model = self.model.to(self.device).eval()
        self.tokenizer = open_clip.get_tokenizer("ViT-B-32")

        # Precompute and cache text prompt embeddings for all attribute configs
        self._text_features_cache = self._precompute_all_text_features()

    def _precompute_all_text_features(self) -> Dict[str, Any]:
        """Precompute normalized text feature tensors for all candidate categories."""
        import torch
        features_map = {}

        attribute_configs = {
            "category": CATEGORY_PROMPTS,
            "pattern": PATTERN_PROMPTS,
            "silhouette": SILHOUETTE_PROMPTS,
            "neckline": NECKLINE_PROMPTS,
            "length": LENGTH_PROMPTS,
        }

        with torch.no_grad():
            for attr_name, cfg in attribute_configs.items():
                template = cfg["template"]
                labels = cfg["labels"]
                prompts = [template.format(label=lbl.replace("_", " ")) for lbl in labels]
                tokens = self.tokenizer(prompts).to(self.device)
                text_features = self.model.encode_text(tokens)
                text_features = text_features / text_features.norm(dim=-1, keepdim=True)
                features_map[attr_name] = {
                    "labels": labels,
                    "features": text_features,
                }

        return features_map

    @property
    def model_name(self) -> str:
        return "open_clip/ViT-B-32"

    def predict_attributes(self, image: Image.Image) -> Dict[str, Tuple[str, float]]:
        import torch

        # Preprocess PIL image (RGB mode)
        img_tensor = self.preprocess(image.convert("RGB")).unsqueeze(0).to(self.device)

        predictions = {}
        with torch.no_grad():
            image_features = self.model.encode_image(img_tensor)
            image_features = image_features / image_features.norm(dim=-1, keepdim=True)

            for attr_name, cache in self._text_features_cache.items():
                labels = cache["labels"]
                text_features = cache["features"]

                # Cosine similarity scaled for softmax logits
                similarity = (100.0 * image_features @ text_features.T).squeeze(0)
                probs = torch.softmax(similarity, dim=-1).cpu().numpy()

                top_idx = int(np.argmax(probs))
                top_label = labels[top_idx]
                top_prob = float(probs[top_idx])

                predictions[attr_name] = (top_label, round(top_prob, 3))

        return predictions


class FashionCLIPProvider(BaseTaggingProvider):
    """Zero-shot attribute classifier powered by Fashion-CLIP (fine-tuned on apparel)."""

    def __init__(self):
        from fashion_clip.fashion_clip import FashionCLIP
        logger.info("Initializing FashionCLIPProvider...")
        self.fclip = FashionCLIP("fashion-clip")
        self._candidate_configs = {
            "category": CATEGORY_PROMPTS,
            "pattern": PATTERN_PROMPTS,
            "silhouette": SILHOUETTE_PROMPTS,
            "neckline": NECKLINE_PROMPTS,
            "length": LENGTH_PROMPTS,
        }

    @property
    def model_name(self) -> str:
        return "fashion-clip"

    def predict_attributes(self, image: Image.Image) -> Dict[str, Tuple[str, float]]:
        # FashionCLIP accepts list of PIL images or image paths
        rgb_img = image.convert("RGB")
        image_embeddings = self.fclip.encode_images([rgb_img], batch_size=1)
        image_embeddings = image_embeddings / np.linalg.norm(image_embeddings, axis=-1, keepdims=True)

        predictions = {}
        for attr_name, cfg in self._candidate_configs.items():
            template = cfg["template"]
            labels = cfg["labels"]
            prompts = [template.format(label=lbl.replace("_", " ")) for lbl in labels]
            text_embeddings = self.fclip.encode_text(prompts, batch_size=len(prompts))
            text_embeddings = text_embeddings / np.linalg.norm(text_embeddings, axis=-1, keepdims=True)

            dot_product = 100.0 * np.dot(image_embeddings, text_embeddings.T)[0]
            # Softmax
            exp_scores = np.exp(dot_product - np.max(dot_product))
            probs = exp_scores / np.sum(exp_scores)

            top_idx = int(np.argmax(probs))
            top_label = labels[top_idx]
            top_prob = float(probs[top_idx])
            predictions[attr_name] = (top_label, round(top_prob, 3))

        return predictions


class ColorOnlyProvider(BaseTaggingProvider):
    """Fallback provider when no multimodal ML dependencies are installed."""

    @property
    def model_name(self) -> str:
        return "none"

    def predict_attributes(self, image: Image.Image) -> Dict[str, Tuple[str, float]]:
        return {
            "category": ("shirt", 0.0),
            "pattern": ("solid", 0.0),
            "silhouette": ("straight", 0.0),
            "neckline": ("collared", 0.0),
            "length": ("regular", 0.0),
        }


# ==============================================================================
# 3. Model Registry & Singleton Cache
# ==============================================================================

_PROVIDER_INSTANCE: Optional[BaseTaggingProvider] = None


def get_model_provider() -> BaseTaggingProvider:
    """Retrieve or lazily initialize the singleton multimodal tagging provider.
    
    Tries OpenCLIP first (MIT license, universal reliability), then Fashion-CLIP,
    then cleanly falls back to ColorOnlyProvider without throwing errors.
    """
    global _PROVIDER_INSTANCE
    if _PROVIDER_INSTANCE is not None:
        return _PROVIDER_INSTANCE

    # Attempt OpenCLIP
    try:
        import torch
        import open_clip
        _PROVIDER_INSTANCE = OpenCLIPProvider()
        return _PROVIDER_INSTANCE
    except (ImportError, Exception) as exc:
        logger.info("OpenCLIP not available (%s); checking FashionCLIP...", exc)

    # Attempt Fashion-CLIP
    try:
        from fashion_clip.fashion_clip import FashionCLIP
        _PROVIDER_INSTANCE = FashionCLIPProvider()
        return _PROVIDER_INSTANCE
    except (ImportError, Exception) as exc:
        logger.info("FashionCLIP not available (%s); using ColorOnlyProvider fallback.", exc)

    # Fallback
    _PROVIDER_INSTANCE = ColorOnlyProvider()
    return _PROVIDER_INSTANCE


# ==============================================================================
# 4. Public High-Level Tagging API
# ==============================================================================

class ImageTaggingService:
    """High-level service interface for auto-tagging garment photos."""

    @classmethod
    def tag_image(
        cls,
        image: Image.Image,
        confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
        provider: Optional[BaseTaggingProvider] = None,
    ) -> Dict[str, Any]:
        """Perform end-to-end auto-tagging on a garment image.
        
        Extracts primary & secondary colors via K-Means in CIELAB,
        and predicts category, pattern, silhouette, neckline, and length.
        
        Returns a structured dictionary where low-confidence fields (< threshold)
        have their 'value' set to None ("not sure, please choose").
        """
        active_provider = provider or get_model_provider()
        ml_available = active_provider.model_name != "none"

        # 1. Color Extraction in CIELAB space
        color_results = extract_colors_from_image(image, confidence_threshold=confidence_threshold)
        primary_color_info = color_results["primary"]
        secondary_color_info = color_results["secondary"]

        # 2. Attribute predictions via zero-shot provider
        attr_predictions = active_provider.predict_attributes(image)

        # 3. Apply confidence threshold (below threshold -> value is None)
        structured_tags = {}
        for attr, (label, conf) in attr_predictions.items():
            is_confident = conf >= confidence_threshold
            structured_tags[attr] = {
                "value": label if (is_confident and ml_available) else None,
                "confidence": conf if ml_available else 0.0,
                "raw_prediction": label if ml_available else None,
            }

        # 4. Map predicted category to slot
        pred_cat = structured_tags["category"]["value"] or structured_tags["category"]["raw_prediction"]
        cat_conf = structured_tags["category"]["confidence"]
        slot_value = CATEGORY_TO_SLOT.get(pred_cat, "top") if pred_cat else None

        structured_tags["slot"] = {
            "value": slot_value if structured_tags["category"]["value"] else None,
            "confidence": cat_conf,
        }

        # 5. Integrate colors
        structured_tags["color"] = {
            "value": primary_color_info["value"],
            "confidence": primary_color_info["confidence"],
            "raw_prediction": primary_color_info.get("raw_color"),
        }
        structured_tags["secondary_color"] = {
            "value": secondary_color_info["value"],
            "confidence": secondary_color_info["confidence"],
        }

        metadata = {
            "ml_available": ml_available,
            "colors_only": not ml_available,
            "model_name": active_provider.model_name,
            "confidence_threshold": confidence_threshold,
        }

        return {
            "suggested_tags": structured_tags,
            "metadata": metadata,
        }


# Aliases for compatibility
get_tagging_provider = get_model_provider
extract_dominant_colors_lab = extract_colors_from_image

