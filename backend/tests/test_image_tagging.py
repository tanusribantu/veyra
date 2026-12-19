"""Unit tests for color extraction, CLIP zero-shot auto-tagging, and confidence thresholding."""

from PIL import Image
import pytest
from unittest.mock import MagicMock, patch

from backend.app.services.image_tagging import (
    extract_colors_from_image,
    extract_dominant_colors_lab,
    rgb_to_cielab,
    get_model_provider,
    get_tagging_provider,
    BaseTaggingProvider,
    ColorOnlyProvider,
    ImageTaggingService,
)
import backend.app.services.image_tagging as it_module


def make_synthetic_image(primary_rgb, secondary_rgb=None, size=(100, 100), with_alpha=False):
    """Helper to generate a synthetic image with exact color zones."""
    if with_alpha:
        # Create transparent canvas (alpha = 0)
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        # Draw opaque foreground in center
        for x in range(25, 75):
            for y in range(25, 75):
                img.putpixel((x, y), (*primary_rgb, 255))
        return img

    img = Image.new("RGB", size, primary_rgb)
    if secondary_rgb:
        # Paint the right half with secondary color
        for x in range(size[0] // 2, size[0]):
            for y in range(size[1]):
                img.putpixel((x, y), secondary_rgb)
    return img


class TestColorExtraction:
    """Tests for CIELAB conversion, K-Means clustering, and nearest-color table mapping."""

    def test_rgb_to_cielab_conversion(self):
        """Standard white and black RGB convert to expected LAB luminance values."""
        # Pure White (255, 255, 255) -> L* ≈ 100, a* ≈ 0, b* ≈ 0
        white_l, white_a, white_b = rgb_to_cielab(255, 255, 255)
        assert 98 <= white_l <= 100.5
        assert abs(white_a) < 2
        assert abs(white_b) < 2

        # Pure Black (0, 0, 0) -> L* ≈ 0
        black_l, black_a, black_b = rgb_to_cielab(0, 0, 0)
        assert black_l < 1.0

    def test_solid_navy_extraction(self):
        """A solid navy swatch (approx 20, 30, 60) must extract 'navy'."""
        navy_img = make_synthetic_image((24, 40, 72))
        res = extract_dominant_colors_lab(navy_img)
        assert res["primary"]["value"] == "navy"
        assert res["primary"]["confidence"] >= 0.70

    def test_solid_olive_extraction(self):
        """A solid olive swatch (approx 107, 114, 82) must extract 'olive'."""
        olive_img = make_synthetic_image((107, 114, 82))
        res = extract_dominant_colors_lab(olive_img)
        assert res["primary"]["value"] == "olive"
        assert res["primary"]["confidence"] >= 0.70

    def test_two_tone_dominant_colors(self):
        """An image half Olive and half Terracotta must extract both colors."""
        olive_rgb = (107, 114, 82)
        terracotta_rgb = (184, 80, 56)
        two_tone = make_synthetic_image(olive_rgb, terracotta_rgb)
        res = extract_dominant_colors_lab(two_tone)

        colors_found = {res["primary"]["value"], res["secondary"]["value"]}
        assert "olive" in colors_found
        assert "terracotta" in colors_found

    def test_transparent_pixels_ignored(self):
        """Transparent background pixels (alpha < 45) must not corrupt color extraction."""
        # Burgundy center on 75% transparent background
        burgundy_rgb = (100, 20, 40)
        alpha_img = make_synthetic_image(burgundy_rgb, with_alpha=True)
        res = extract_dominant_colors_lab(alpha_img)
        assert res["primary"]["value"] == "burgundy"


class MockTaggingProvider(BaseTaggingProvider):
    """Mock provider with controllable predictions for testing thresholding."""

    def __init__(self, mocked_predictions):
        self.mocked_predictions = mocked_predictions

    @property
    def model_name(self) -> str:
        return "mock_clip"

    def predict_attributes(self, image: Image.Image):
        return self.mocked_predictions


class TestTaggingConfidenceAndThresholding:
    """Tests covering model mocking, confidence thresholding, and null return values."""

    def test_low_confidence_returns_null(self):
        """Any suggested field below the threshold (default 0.45) must have its value set to None."""
        mock_provider = MockTaggingProvider({
            "category": ("jacket", 0.88),       # High confidence -> keep
            "pattern": ("floral", 0.32),        # Below 0.45 -> null
            "silhouette": ("relaxed", 0.76),    # High confidence -> keep
            "neckline": ("scoop", 0.22),        # Below 0.45 -> null
            "length": ("regular", 0.44),        # Below 0.45 -> null
        })

        navy_img = make_synthetic_image((24, 40, 72))
        result = ImageTaggingService.tag_image(
            navy_img,
            confidence_threshold=0.45,
            provider=mock_provider,
        )

        tags = result["suggested_tags"]
        assert tags["category"]["value"] == "jacket"
        assert tags["category"]["confidence"] == 0.88

        # Low-confidence fields MUST return None ('not sure')
        assert tags["pattern"]["value"] is None
        assert tags["pattern"]["confidence"] == 0.32

        assert tags["silhouette"]["value"] == "relaxed"
        assert tags["silhouette"]["confidence"] == 0.76

        assert tags["neckline"]["value"] is None
        assert tags["length"]["value"] is None

        # Colors should be extracted
        assert tags["color"]["value"] == "navy"

    def test_color_only_provider_fallback_without_ml(self):
        """When ML libraries are unavailable, ColorOnlyProvider still tags colors and returns null for attributes."""
        provider = ColorOnlyProvider()
        test_img = make_synthetic_image((24, 40, 72))  # Navy

        result = ImageTaggingService.tag_image(
            test_img,
            confidence_threshold=0.45,
            provider=provider,
        )

        assert result["metadata"]["ml_available"] is False
        assert result["metadata"]["colors_only"] is True
        assert result["suggested_tags"]["color"]["value"] == "navy"

        # CLIP-based attributes should all have value None
        assert result["suggested_tags"]["category"]["value"] is None
        assert result["suggested_tags"]["silhouette"]["value"] is None
        assert result["suggested_tags"]["neckline"]["value"] is None
        assert result["suggested_tags"]["length"]["value"] is None
        assert result["suggested_tags"]["pattern"]["value"] is None

    def test_model_provider_singleton_cached(self):
        """The tagging provider must be cached as a singleton and loaded once, not per request."""
        p1 = get_model_provider()
        p2 = get_model_provider()
        assert p1 is p2
        assert isinstance(p1, BaseTaggingProvider)

