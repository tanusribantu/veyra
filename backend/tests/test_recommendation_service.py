"""Tests for RecommendationService module."""

import pytest
from backend.app.services.recommendation_service import RecommendationService


def test_generate_recommendations_success(app, sample_wardrobe, sample_user_and_profile):
    user, _ = sample_user_and_profile
    service = RecommendationService()

    recs = service.generate_recommendations(
        user_id=user.id,
        occasion="casual",
        result_limit=2,
    )
    assert len(recs) == 2
    # Check that highest score is ranked first
    assert recs[0]["score"] >= recs[1]["score"]
    # Check item structure: each rec must have 3 items (top, bottom, footwear)
    assert len(recs[0]["items"]) == 3
    # Check breakdown presence
    assert "color_score" in recs[0]["breakdown"]
    # Check reasons presence
    assert len(recs[0]["reasons"]) > 0


def test_generate_recommendations_empty_wardrobe(app, sample_user_and_profile):
    service = RecommendationService()
    recs = service.generate_recommendations(
        user_id="empty_user",
        occasion="casual",
        result_limit=3,
    )
    assert recs == []


def test_feedback_submission(app, sample_wardrobe, sample_user_and_profile):
    user, _ = sample_user_and_profile
    service = RecommendationService()

    recs = service.generate_recommendations(user_id=user.id, occasion="casual", result_limit=1)
    rec_id = recs[0]["id"]

    feedback = service.submit_feedback(
        user_id=user.id,
        recommendation_id=rec_id,
        feedback_type="like",
        reason="matches_my_style",
    )
    assert feedback is not None
    assert feedback["feedback_type"] == "like"
    assert feedback["reason"] == "matches_my_style"

    # Verify retrieval
    rec_detail = service.get_recommendation(user_id=user.id, recommendation_id=rec_id)
    assert rec_detail is not None
    assert rec_detail["feedback"]["feedback_type"] == "like"


def test_recommendations_include_signed_photo_urls(app, sample_wardrobe, sample_user_and_profile):
    user, _ = sample_user_and_profile
    auth_id = user.auth_user_id or user.id

    # Attach stored photo paths to the first wardrobe item
    from backend.app.models.base import db
    photo_item = sample_wardrobe[0]
    photo_item.image_path = f"{auth_id}/photo_full.webp"
    photo_item.image_thumb_path = f"{auth_id}/photo_thumb.webp"
    db.session.commit()

    service = RecommendationService()
    recs = service.generate_recommendations(
        user_id=user.id,
        occasion="casual",
        constraints=[
            {
                "constraint_type": "must_include",
                "target_type": "item_id",
                "target_value": photo_item.id,
                "strength": "hard",
            }
        ],
        result_limit=1,
        auth_user_id=auth_id,
    )
    assert len(recs) == 1

    gen_item = next(it for it in recs[0]["items"] if it["id"] == photo_item.id)
    assert gen_item["image_url"] is not None
    assert gen_item["thumb_url"] is not None
    assert f"/wardrobe/images/{auth_id}/photo_full.webp" in gen_item["image_url"]
    assert f"/wardrobe/images/{auth_id}/photo_thumb.webp" in gen_item["thumb_url"]

    # Historical list & detail endpoints also serialize signed photo URLs
    rec_detail = service.get_recommendation(
        user_id=user.id,
        recommendation_id=recs[0]["id"],
        auth_user_id=auth_id,
    )
    detail_item = next(it for it in rec_detail["items"] if it["id"] == photo_item.id)
    assert detail_item["image_url"] == gen_item["image_url"]
    assert detail_item["thumb_url"] == gen_item["thumb_url"]

    history = service.list_recommendations(user_id=user.id, limit=5, auth_user_id=auth_id)
    hist_item = next(it for it in history[0]["items"] if it["id"] == photo_item.id)
    assert hist_item["thumb_url"] == gen_item["thumb_url"]
