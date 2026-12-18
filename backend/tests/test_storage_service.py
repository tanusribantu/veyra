"""Unit and integration tests for StorageService and image routes in Veyra."""

import io
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from PIL import Image, ExifTags

from backend.app.services.storage_service import StorageService, validate_magic_bytes
from backend.app.services.wardrobe_service import WardrobeService
from backend.app.models.base import db
from backend.app.models.user import User
from backend.app.models.wardrobe import WardrobeItem


def create_test_image(format="JPEG", size=(200, 200), color=(100, 150, 200), with_exif=False):
    """Helper to generate in-memory test image bytes with optional EXIF."""
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()

    if with_exif and format.upper() == "JPEG":
        exif = img.getexif()
        # 0x010F = Make, 0x0131 = Software
        exif[0x010F] = "VeyraCamera"
        exif[0x0131] = "TestSoftware"
        # GPS IFD
        gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps_ifd[1] = "N"  # GPSLatitudeRef
        gps_ifd[2] = (37.0, 46.0, 29.64)  # GPSLatitude
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format=format)

    buf.seek(0)
    return buf.getvalue()


class TestStorageServiceValidation:
    """Tests covering file validation, magic bytes, dimensions, EXIF stripping, and WebP conversion."""

    def test_bad_magic_bytes_rejected(self, app):
        """A text file or random binary payload must fail validation despite any extension."""
        fake_data = b"This is a text file posing as an image. Not valid JPEG/PNG."
        with pytest.raises(ValueError, match="Unsupported file format"):
            validate_magic_bytes(fake_data)

        with app.app_context():
            with pytest.raises(ValueError, match="Unsupported file format"):
                StorageService.process_upload(fake_data)

    def test_oversize_image_rejected(self, app):
        """Files exceeding max_bytes must be rejected."""
        valid_img = create_test_image("JPEG", (100, 100))
        with app.app_context():
            with patch.dict(app.config, {"MAX_UPLOAD_SIZE_BYTES": 50}):
                with pytest.raises(ValueError, match="exceeds maximum allowable size"):
                    StorageService.process_upload(valid_img)

    def test_exif_and_gps_stripped(self, app):
        """EXIF metadata including GPS must be completely removed in the output WebP."""
        img_bytes = create_test_image("JPEG", (250, 250), with_exif=True)
        with app.app_context():
            full_bytes, thumb_bytes, pil_img, _ = StorageService.process_upload(img_bytes)

            # Output must be WebP
            assert full_bytes[:4] == b"RIFF"
            assert full_bytes[8:12] == b"WEBP"

            # Read back processed WebP and verify EXIF is absent or empty
            processed_img = Image.open(io.BytesIO(full_bytes))
            exif_data = processed_img.getexif()
            assert len(exif_data) == 0

    def test_large_dimensions_resized(self, app):
        """Images between 1600 and max_dim (2048) must be resized down to 1600 proportionally."""
        big_img = create_test_image("JPEG", (2000, 1000))
        with app.app_context():
            full_bytes, thumb_bytes, pil_img, _ = StorageService.process_upload(big_img)
            proc_img = Image.open(io.BytesIO(full_bytes))
            assert proc_img.width <= 1600
            assert proc_img.height <= 1600
            assert proc_img.width == 1600
            assert proc_img.height == 800

    def test_exceeding_max_dimension_rejected(self, app):
        """Images exceeding max_dim (2048px) must be rejected with 400 validation error."""
        huge_img = create_test_image("JPEG", (3000, 3000))
        with app.app_context():
            with pytest.raises(ValueError, match="exceed maximum allowed"):
                StorageService.process_upload(huge_img)

    def test_png_and_webp_accepted(self, app):
        """PNG and WebP magic bytes must be properly recognized and processed."""
        png_bytes = create_test_image("PNG", (150, 150))
        assert validate_magic_bytes(png_bytes) == "image/png"

        webp_bytes = create_test_image("WEBP", (150, 150))
        assert validate_magic_bytes(webp_bytes) == "image/webp"

        with app.app_context():
            proc_bytes, thumb_bytes, _, _ = StorageService.process_upload(png_bytes)
            assert proc_bytes[:4] == b"RIFF"
            assert proc_bytes[8:12] == b"WEBP"


class TestStoragePathsAndIsolation:
    """Tests covering storage object paths, signed URLs, and local fallback isolation."""

    def test_object_path_sanitization_and_uuid(self, app):
        """Stored object path must follow {user_id}/{uuid}.webp and never use client filename."""
        raw_bytes = create_test_image("JPEG", (100, 100))
        user_id = "user_safe_99"

        with app.app_context():
            full_b, thumb_b, _, _ = StorageService.process_upload(raw_bytes)
            img_path, thumb_path = StorageService.save_image_pair(user_id, full_b, thumb_b)

            assert img_path.startswith(f"{user_id}/")
            assert img_path.endswith(".webp")
            assert thumb_path.endswith("_thumb.webp")
            assert "client_filename" not in img_path

            # Verify local file exists in upload dir
            cfg = StorageService.get_storage_config()
            local_path = cfg["local_dir"] / img_path
            assert local_path.exists()
            assert local_path.is_file()

    def test_signed_url_generation_mock(self, app):
        """When Supabase Storage is configured, backend requests a short-lived signed URL."""
        with app.app_context():
            with patch.object(StorageService, "is_supabase_configured", return_value=True):
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.json.return_value = {
                    "signedURL": "/object/sign/wardrobe/usr1/item1.webp?token=xyz"
                }

                with patch("requests.post", return_value=mock_resp):
                    url = StorageService.get_signed_url("usr1", "usr1/item1.webp")
                    assert url is not None
                    assert "token=xyz" in url

    def test_local_image_route_user_isolation(self, client, app):
        """User A must NOT be able to access User B's local storage image route."""
        user_a = User(id="user_alpha", email="alpha@veyra.style")
        user_b = User(id="user_beta", email="beta@veyra.style")
        with app.app_context():
            db.session.add(user_a)
            db.session.add(user_b)
            db.session.commit()

            raw_bytes = create_test_image("JPEG", (80, 80))
            full_b, thumb_b, _, _ = StorageService.process_upload(raw_bytes)
            img_path, _ = StorageService.save_image_pair(user_a.id, full_b, thumb_b)

        # Request image as user_b (forbidden)
        resp_forbidden = client.get(
            f"/api/v1/wardrobe/images/{img_path}",
            headers={"X-User-ID": "user_beta"},
        )
        assert resp_forbidden.status_code == 403

        # Request image as user_a (permitted)
        resp_allowed = client.get(
            f"/api/v1/wardrobe/images/{img_path}",
            headers={"X-User-ID": "user_alpha"},
        )
        assert resp_allowed.status_code == 200
        assert resp_allowed.mimetype == "image/webp"

    def test_create_and_update_validate_image_path_ownership(self, client, app):
        """POST/PATCH /wardrobe must reject image_path or image_thumb_path outside user's folder."""
        user_a = User(id="owner_a", auth_user_id="auth_owner_a", email="ownera@veyra.style")
        user_b = User(id="owner_b", auth_user_id="auth_owner_b", email="ownerb@veyra.style")
        with app.app_context():
            db.session.add_all([user_a, user_b])
            db.session.commit()

        # Cross-user image_path on create -> 403
        resp = client.post(
            "/api/v1/wardrobe",
            headers={"X-User-ID": "owner_a"},
            json={
                "name": "Sneaky Shirt",
                "category": "shirt",
                "color": "navy",
                "image_path": "auth_owner_b/secret.webp",
            },
        )
        assert resp.status_code == 403

        # Cross-user image_thumb_path on create -> 403
        resp = client.post(
            "/api/v1/wardrobe",
            headers={"X-User-ID": "owner_a"},
            json={
                "name": "Sneaky Thumb Shirt",
                "category": "shirt",
                "color": "navy",
                "image_path": "auth_owner_a/mine.webp",
                "image_thumb_path": "auth_owner_b/secret_thumb.webp",
            },
        )
        assert resp.status_code == 403

        # Path traversal attempt on create -> 403
        resp = client.post(
            "/api/v1/wardrobe",
            headers={"X-User-ID": "owner_a"},
            json={
                "name": "Traversal Shirt",
                "category": "shirt",
                "color": "navy",
                "image_path": "auth_owner_a/../auth_owner_b/secret.webp",
            },
        )
        assert resp.status_code == 403

        # Own paths on create -> 201
        resp_ok = client.post(
            "/api/v1/wardrobe",
            headers={"X-User-ID": "owner_a"},
            json={
                "name": "My Valid Shirt",
                "category": "shirt",
                "color": "navy",
                "image_path": "auth_owner_a/valid.webp",
                "image_thumb_path": "auth_owner_a/valid_thumb.webp",
            },
        )
        assert resp_ok.status_code == 201
        item_id = resp_ok.get_json()["id"]

        # Cross-user image_path on update -> 403
        resp_bad_patch = client.patch(
            f"/api/v1/wardrobe/{item_id}",
            headers={"X-User-ID": "owner_a"},
            json={"image_path": "auth_owner_b/other.webp"},
        )
        assert resp_bad_patch.status_code == 403

        # Cross-user image_thumb_path on update -> 403
        resp_bad_thumb_patch = client.patch(
            f"/api/v1/wardrobe/{item_id}",
            headers={"X-User-ID": "owner_a"},
            json={"image_thumb_path": "auth_owner_b/other_thumb.webp"},
        )
        assert resp_bad_thumb_patch.status_code == 403

        # Own paths on update -> 200
        resp_good_patch = client.patch(
            f"/api/v1/wardrobe/{item_id}",
            headers={"X-User-ID": "owner_a"},
            json={
                "image_path": "auth_owner_a/updated.webp",
                "image_thumb_path": "auth_owner_a/updated_thumb.webp",
            },
        )
        assert resp_good_patch.status_code == 200


class TestDeletionCascade:
    """Tests covering storage deletion cascade upon item deletion and account deletion."""

    def test_item_deletion_removes_stored_image(self, app):
        """Deleting a wardrobe item must remove the stored images from disk/storage."""
        user = User(id="user_cascade_1", email="cascade1@veyra.style")
        with app.app_context():
            db.session.add(user)
            db.session.commit()

            raw_bytes = create_test_image("JPEG", (100, 100))
            full_b, thumb_b, _, _ = StorageService.process_upload(raw_bytes)
            img_path, thumb_path = StorageService.save_image_pair(user.id, full_b, thumb_b)

            cfg = StorageService.get_storage_config()
            local_img = cfg["local_dir"] / img_path
            local_thumb = cfg["local_dir"] / thumb_path
            assert local_img.exists()
            assert local_thumb.exists()

            item = WardrobeItem(
                id="item_to_delete",
                user_id=user.id,
                name="Silk Shirt",
                category="shirt",
                slot="top",
                color="navy",
                image_path=img_path,
                image_thumb_path=thumb_path,
            )
            db.session.add(item)
            db.session.commit()

            # Call WardrobeService.delete_item
            deleted = WardrobeService.delete_item(user.id, "item_to_delete")
            assert deleted is True

            # Files must now be deleted
            assert not local_img.exists()
            assert not local_thumb.exists()

    def test_account_deletion_removes_all_user_images(self, client, app):
        """Account deletion cascade deletes all files stored under the user's ID."""
        user = User(id="user_del_all", email="delall@veyra.style")
        with app.app_context():
            db.session.add(user)
            db.session.commit()

            b1 = create_test_image("JPEG", (50, 50))
            b2 = create_test_image("JPEG", (60, 60))
            f1, t1, _, _ = StorageService.process_upload(b1)
            f2, t2, _, _ = StorageService.process_upload(b2)
            p1_full, p1_thumb = StorageService.save_image_pair(user.id, f1, t1)
            p2_full, p2_thumb = StorageService.save_image_pair(user.id, f2, t2)

            cfg = StorageService.get_storage_config()
            f1_path = cfg["local_dir"] / p1_full
            f2_path = cfg["local_dir"] / p2_full
            assert f1_path.exists()
            assert f2_path.exists()

            item1 = WardrobeItem(id="i1", user_id=user.id, name="I1", category="top", slot="top", color="blue", image_path=p1_full)
            item2 = WardrobeItem(id="i2", user_id=user.id, name="I2", category="top", slot="top", color="black", image_path=p2_full)
            db.session.add_all([item1, item2])
            db.session.commit()

        # Delete account
        resp = client.delete(
            "/api/v1/account",
            headers={"X-User-ID": "user_del_all"},
            json={"confirmation": "DELETE"},
        )
        assert resp.status_code == 200

        with app.app_context():
            assert not f1_path.exists()
            assert not f2_path.exists()
            # User folder should be cleaned up
            user_dir = cfg["local_dir"] / "user_del_all"
            assert not user_dir.exists()
