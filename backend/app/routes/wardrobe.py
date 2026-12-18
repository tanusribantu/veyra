import os
from flask import Blueprint, request, jsonify, g, send_from_directory, current_app
from pydantic import ValidationError
from backend.app.schemas import WardrobeCreateSchema, WardrobeUpdateSchema, format_validation_error
from backend.app.services.wardrobe_service import WardrobeService
from backend.app.services.storage_service import StorageService
from backend.app.services.image_tagging import ImageTaggingService
from backend.app.models.wardrobe import WardrobeItem
from backend.app.auth import require_auth, get_current_user_id
from backend.app.limiter import limiter

bp = Blueprint("wardrobe", __name__)


def _get_auth_user_id() -> str:
    user = getattr(g, "current_user", None)
    if user and user.auth_user_id:
        return user.auth_user_id
    if user and user.id:
        return user.id
    return get_current_user_id()


def _validate_image_paths_ownership(auth_user_id: str, data: dict):
    """Return a 403 JSON error response if image_path or image_thumb_path escapes user's folder."""
    for field in ("image_path", "image_thumb_path"):
        path_val = data.get(field)
        if path_val is not None and not StorageService.validate_user_object_path(auth_user_id, path_val):
            return jsonify({
                "error": "Forbidden",
                "message": f"'{field}' must belong to the authenticated user's folder.",
            }), 403
    return None


@bp.route("/wardrobe", methods=["GET"])
@require_auth
def list_wardrobe():
    """List all garments belonging to current user with signed image URLs."""
    user_id = get_current_user_id()
    auth_user_id = _get_auth_user_id()
    slot = request.args.get("slot")
    category = request.args.get("category")

    items = WardrobeService.list_items(user_id=user_id, slot=slot, category=category)
    return jsonify([WardrobeService.serialize_item(item, auth_user_id) for item in items]), 200


@bp.route("/wardrobe", methods=["POST"])
@require_auth
def add_wardrobe_item():
    """Add a clothing item manually to the user's wardrobe."""
    user_id = get_current_user_id()
    auth_user_id = _get_auth_user_id()
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Request body must be valid JSON"}), 400

    try:
        validated = WardrobeCreateSchema(**payload).model_dump()
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": format_validation_error(err)}), 400

    ownership_err = _validate_image_paths_ownership(auth_user_id, validated)
    if ownership_err:
        return ownership_err

    item = WardrobeService.create_item(user_id=user_id, data=validated)
    return jsonify(WardrobeService.serialize_item(item, auth_user_id)), 201


@bp.route("/wardrobe/<string:item_id>", methods=["GET"])
@require_auth
def get_wardrobe_item(item_id: str):
    """Retrieve details of a single wardrobe item."""
    user_id = get_current_user_id()
    auth_user_id = _get_auth_user_id()
    item = WardrobeService.get_item(user_id=user_id, item_id=item_id)
    if not item:
        return jsonify({"error": f"Item '{item_id}' not found"}), 404
    return jsonify(WardrobeService.serialize_item(item, auth_user_id)), 200


@bp.route("/wardrobe/<string:item_id>", methods=["PATCH"])
@require_auth
def update_wardrobe_item(item_id: str):
    """Update attributes of a single wardrobe item."""
    user_id = get_current_user_id()
    auth_user_id = _get_auth_user_id()
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Request body must be valid JSON"}), 400

    try:
        validated = WardrobeUpdateSchema(**payload).model_dump(exclude_unset=True)
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": format_validation_error(err)}), 400

    ownership_err = _validate_image_paths_ownership(auth_user_id, validated)
    if ownership_err:
        return ownership_err

    item = WardrobeService.update_item(user_id=user_id, item_id=item_id, updates=validated)
    if not item:
        return jsonify({"error": f"Item '{item_id}' not found"}), 404

    return jsonify(WardrobeService.serialize_item(item, auth_user_id)), 200


@bp.route("/wardrobe/<string:item_id>", methods=["DELETE"])
@require_auth
def delete_wardrobe_item(item_id: str):
    """Delete a clothing item and its images from the user's wardrobe."""
    user_id = get_current_user_id()
    deleted = WardrobeService.delete_item(user_id=user_id, item_id=item_id)
    if not deleted:
        return jsonify({"error": f"Item '{item_id}' not found"}), 404
    return jsonify({"message": f"Item '{item_id}' deleted successfully"}), 200


@bp.route("/wardrobe/upload", methods=["POST"])
@require_auth
@limiter.limit("30 per minute")
def upload_garment_photo():
    """Receive photo, validate magic bytes/size, strip EXIF, convert to WebP, and auto-tag."""
    auth_user_id = _get_auth_user_id()

    if "image" not in request.files:
        return jsonify({"error": "No file uploaded. Please supply an 'image' form field."}), 400

    file = request.files["image"]
    if not file.filename:
        return jsonify({"error": "No file selected."}), 400

    file_bytes = file.read()
    if not file_bytes:
        return jsonify({"error": "Uploaded file is empty."}), 400

    # 1. Validate magic bytes, strip EXIF, optionally remove background, resize to WebP
    try:
        full_bytes, thumb_bytes, processed_img, bg_removed = StorageService.process_upload(file_bytes)
    except ValueError as val_err:
        return jsonify({"error": "Validation failed", "message": str(val_err)}), 400
    except Exception as exc:
        return jsonify({"error": "Image processing error", "message": str(exc)}), 422

    # 2. Store full and thumbnail WebP images
    try:
        image_path, image_thumb_path = StorageService.save_image_pair(
            auth_user_id=auth_user_id,
            full_bytes=full_bytes,
            thumb_bytes=thumb_bytes,
        )
    except Exception as exc:
        return jsonify({"error": "Storage upload failed", "message": str(exc)}), 500

    # 3. Generate signed URLs (or local authenticated URLs)
    image_url = StorageService.get_signed_url(auth_user_id, image_path)
    thumb_url = StorageService.get_signed_url(auth_user_id, image_thumb_path)

    # 4. Multimodal Auto-Tagging
    threshold = current_app.config.get("TAGGING_CONFIDENCE_THRESHOLD", 0.45)
    tagging_result = ImageTaggingService.tag_image(processed_img, confidence_threshold=threshold)
    metadata = tagging_result.get("metadata", {})
    metadata["background_removed"] = bg_removed

    return jsonify({
        "image_path": image_path,
        "image_thumb_path": image_thumb_path,
        "image_url": image_url,
        "thumb_url": thumb_url,
        "suggested_tags": tagging_result.get("suggested_tags", {}),
        "tagging_metadata": metadata,
    }), 200


@bp.route("/wardrobe/images/<path:filepath>", methods=["GET"])
@require_auth
def serve_local_wardrobe_image(filepath: str):
    """Serve images from local development uploads folder with strict user isolation."""
    auth_user_id = _get_auth_user_id()
    clean_user_id = auth_user_id.replace("/", "_").replace("\\", "_")

    # Enforce folder-level user isolation
    if not filepath.startswith(f"{clean_user_id}/"):
        return jsonify({"error": "Forbidden", "message": "Access to another user's files is prohibited."}), 403

    local_dir = current_app.config.get("LOCAL_UPLOAD_DIR", "backend/uploads")
    relative_filename = filepath[len(clean_user_id) + 1:]
    user_folder = os.path.join(local_dir, clean_user_id)

    return send_from_directory(user_folder, relative_filename, mimetype="image/webp")


@bp.route("/wardrobe/analytics/tag-acceptance", methods=["GET"])
@require_auth
def get_tag_acceptance_report():
    """Calculate and return acceptance rates for model-suggested garment attributes."""
    user_id = get_current_user_id()

    # Query items that have both suggested and confirmed tags recorded
    items = WardrobeItem.query.filter_by(user_id=user_id).filter(
        WardrobeItem.suggested_tags.isnot(None),
        WardrobeItem.confirmed_tags.isnot(None),
    ).all()

    attributes = ["category", "slot", "color", "pattern", "silhouette", "neckline", "length"]
    stats = {
        attr: {
            "suggested_count": 0,
            "accepted_count": 0,
            "acceptance_rate_pct": 0.0,
        }
        for attr in attributes
    }

    for item in items:
        sug = item.suggested_tags or {}
        conf = item.confirmed_tags or {}

        for attr in attributes:
            sug_entry = sug.get(attr)
            sug_val = sug_entry.get("value") if isinstance(sug_entry, dict) else sug_entry
            conf_val = conf.get(attr) or getattr(item, attr, None)

            if sug_val is not None:
                stats[attr]["suggested_count"] += 1
                if conf_val and str(sug_val).strip().lower() == str(conf_val).strip().lower():
                    stats[attr]["accepted_count"] += 1

    for attr in attributes:
        s_cnt = stats[attr]["suggested_count"]
        a_cnt = stats[attr]["accepted_count"]
        stats[attr]["acceptance_rate_pct"] = round((a_cnt / s_cnt * 100.0), 1) if s_cnt > 0 else 0.0

    return jsonify({
        "total_tagged_items": len(items),
        "attributes": stats,
    }), 200
