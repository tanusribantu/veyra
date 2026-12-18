"""Storage service for wardrobe garment photo uploads, processing, and signed URL generation.

Supports private Supabase Storage bucket with per-user folder isolation,
as well as an authenticated local development filesystem fallback.
"""

import io
import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import Dict, Any, Tuple, Optional, List
from PIL import Image
import requests
from flask import current_app

logger = logging.getLogger(__name__)

# Allowed magic bytes signatures for image formats
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
RIFF_MAGIC = b"RIFF"
WEBP_MAGIC = b"WEBP"


def validate_magic_bytes(data: bytes) -> str:
    """Validate file content using initial magic bytes rather than user-supplied extensions.
    
    Returns detected MIME type string or raises ValueError.
    """
    if len(data) < 12:
        raise ValueError("Uploaded file is too small to be a valid image.")

    if data.startswith(JPEG_MAGIC):
        return "image/jpeg"
    if data.startswith(PNG_MAGIC):
        return "image/png"
    if data.startswith(RIFF_MAGIC) and data[8:12] == WEBP_MAGIC:
        return "image/webp"

    raise ValueError("Unsupported file format. Please upload a JPEG, PNG, or WebP image.")


def optional_remove_background(image: Image.Image) -> Tuple[Image.Image, bool]:
    """Optional background removal using rembg.
    
    If rembg is not installed or processing fails, returns the original image
    with a flag indicating background removal was not performed.
    """
    try:
        from rembg import remove  # lazy import
        # Convert to RGBA for clean alpha cutout
        rgba_img = image.convert("RGBA")
        cutout = remove(rgba_img)
        return cutout, True
    except ImportError:
        logger.info("rembg is not installed; continuing with original image.")
        return image, False
    except Exception as exc:
        logger.warning("rembg execution failed (%s); continuing with original image.", exc)
        return image, False


class StorageService:
    """Manages secure validation, EXIF stripping, processing, and storage of wardrobe images."""

    @classmethod
    def get_storage_config(cls) -> Dict[str, Any]:
        """Fetch storage configuration values from current_app or environment."""
        if current_app:
            return {
                "supabase_url": current_app.config.get("SUPABASE_URL", "").rstrip("/"),
                "supabase_secret_key": (
                    current_app.config.get("SUPABASE_SECRET_KEY")
                    or current_app.config.get("SUPABASE_SERVICE_ROLE_KEY")
                    or ""
                ),
                "bucket": current_app.config.get("SUPABASE_WARDROBE_BUCKET", "wardrobe"),
                "max_size": current_app.config.get("MAX_UPLOAD_SIZE_BYTES", 8 * 1024 * 1024),
                "max_dim": current_app.config.get("MAX_IMAGE_DIMENSION", 4096),
                "thumb_dim": current_app.config.get("THUMB_IMAGE_DIMENSION", 400),
                "signed_expiry": current_app.config.get("SIGNED_URL_EXPIRY_SECONDS", 3600),
                "local_dir": Path(current_app.config.get("LOCAL_UPLOAD_DIR", "backend/uploads")),
                "api_prefix": current_app.config.get("API_PREFIX", "/api/v1"),
            }
        return {
            "supabase_url": os.getenv("SUPABASE_URL", "").rstrip("/"),
            "supabase_secret_key": (
                os.getenv("SUPABASE_SECRET_KEY")
                or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
                or ""
            ),
            "bucket": os.getenv("SUPABASE_WARDROBE_BUCKET", "wardrobe"),
            "max_size": int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(8 * 1024 * 1024))),
            "max_dim": int(os.getenv("MAX_IMAGE_DIMENSION", "4096")),
            "thumb_dim": int(os.getenv("THUMB_IMAGE_DIMENSION", "400")),
            "signed_expiry": int(os.getenv("SIGNED_URL_EXPIRY_SECONDS", "3600")),
            "local_dir": Path(os.getenv("LOCAL_UPLOAD_DIR", "backend/uploads")),
            "api_prefix": "/api/v1",
        }

    @classmethod
    def is_supabase_configured(cls) -> bool:
        """Check if Supabase Storage is configured with URL and secret service key."""
        cfg = cls.get_storage_config()
        return bool(cfg["supabase_url"] and cfg["supabase_secret_key"])

    @classmethod
    def process_upload(cls, file_bytes: bytes) -> Tuple[bytes, bytes, Image.Image, bool]:
        """Validate, strip EXIF metadata, optionally remove background, and convert to WebP.
        
        Returns:
            (full_webp_bytes, thumb_webp_bytes, processed_pil_image, bg_removed_bool)
        """
        cfg = cls.get_storage_config()

        # 1. Size validation
        if len(file_bytes) > cfg["max_size"]:
            max_mb = cfg["max_size"] / (1024 * 1024)
            raise ValueError(f"Image exceeds maximum allowable size of {max_mb:.1f} MB.")

        # 2. Magic bytes validation (reject by content, never by filename extension)
        validate_magic_bytes(file_bytes)

        # 3. Open image with PIL and validate dimensions
        try:
            with Image.open(io.BytesIO(file_bytes)) as pil_img:
                # Force image decode to detect truncation or corruption
                pil_img.verify()
        except Exception as exc:
            raise ValueError(f"Corrupted or invalid image file: {exc}")

        # Reopen after verify() closes the stream
        with Image.open(io.BytesIO(file_bytes)) as pil_img:
            width, height = pil_img.size
            if width > cfg["max_dim"] or height > cfg["max_dim"]:
                raise ValueError(
                    f"Image dimensions ({width}x{height}) exceed maximum allowed {cfg['max_dim']}x{cfg['max_dim']} px."
                )

            # 4. Strip EXIF by constructing a fresh image buffer without source metadata
            # Also handle palette / P mode conversion
            if pil_img.mode in ("RGBA", "LA") or (pil_img.mode == "P" and "transparency" in pil_img.info):
                clean_img = pil_img.convert("RGBA")
            else:
                clean_img = pil_img.convert("RGB")

            # 5. Optional background removal
            processed_img, bg_removed = optional_remove_background(clean_img)

            # Ensure proper mode for WebP saving
            if bg_removed or processed_img.mode == "RGBA":
                processed_img = processed_img.convert("RGBA")
            else:
                processed_img = processed_img.convert("RGB")

            # 6. Proportionally resize full image to max 1600px if larger
            max_full = 1600
            if processed_img.width > max_full or processed_img.height > max_full:
                processed_img.thumbnail((max_full, max_full), Image.Resampling.LANCZOS)

            # Save full image to WebP (stripping all EXIF metadata by omitting exif param)
            full_io = io.BytesIO()
            processed_img.save(full_io, format="WEBP", quality=85, method=6)
            full_bytes = full_io.getvalue()

            # 7. Create thumbnail (max 400x400)
            thumb_img = processed_img.copy()
            thumb_img.thumbnail((cfg["thumb_dim"], cfg["thumb_dim"]), Image.Resampling.LANCZOS)
            thumb_io = io.BytesIO()
            thumb_img.save(thumb_io, format="WEBP", quality=80, method=6)
            thumb_bytes = thumb_io.getvalue()

            return full_bytes, thumb_bytes, processed_img, bg_removed

    @classmethod
    def save_image_pair(
        cls, auth_user_id: str, full_bytes: bytes, thumb_bytes: bytes
    ) -> Tuple[str, str]:
        """Save full and thumb WebP images into storage under {auth_user_id}/{uuid}.webp.
        
        Returns:
            (image_path, image_thumb_path)
        """
        cfg = cls.get_storage_config()
        clean_user_id = auth_user_id.replace("/", "_").replace("\\", "_")
        file_uuid = uuid.uuid4().hex

        image_path = f"{clean_user_id}/{file_uuid}.webp"
        image_thumb_path = f"{clean_user_id}/{file_uuid}_thumb.webp"

        if cls.is_supabase_configured():
            cls._upload_to_supabase(image_path, full_bytes, cfg)
            cls._upload_to_supabase(image_thumb_path, thumb_bytes, cfg)
        else:
            cls._save_to_local_fs(image_path, full_bytes, cfg)
            cls._save_to_local_fs(image_thumb_path, thumb_bytes, cfg)

        return image_path, image_thumb_path

    @classmethod
    def _upload_to_supabase(cls, object_path: str, data: bytes, cfg: Dict[str, Any]) -> None:
        """Upload raw WebP bytes to private Supabase Storage bucket."""
        url = f"{cfg['supabase_url']}/storage/v1/object/{cfg['bucket']}/{object_path}"
        headers = {
            "Authorization": f"Bearer {cfg['supabase_secret_key']}",
            "apikey": cfg["supabase_secret_key"],
            "Content-Type": "image/webp",
            "x-upsert": "true",
        }
        resp = requests.post(url, headers=headers, data=data, timeout=15)
        if resp.status_code not in (200, 201):
            logger.error("Supabase Storage upload failed [%s]: %s", resp.status_code, resp.text)
            raise RuntimeError(f"Storage upload failed with status {resp.status_code}")

    @classmethod
    def _save_to_local_fs(cls, object_path: str, data: bytes, cfg: Dict[str, Any]) -> None:
        """Save file bytes into local uploads folder."""
        dest = cfg["local_dir"] / object_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    @classmethod
    def validate_user_object_path(cls, auth_user_id: str, object_path: Optional[str]) -> bool:
        """Ensure a client-supplied storage path belongs to the authenticated user's folder."""
        if not object_path:
            return True
        if not auth_user_id or not isinstance(object_path, str):
            return False
        if "\\" in object_path or ".." in object_path or object_path.startswith("/"):
            return False
        clean_user_id = auth_user_id.replace("/", "_").replace("\\", "_")
        prefix = f"{clean_user_id}/"
        if not object_path.startswith(prefix):
            return False
        return len(object_path) > len(prefix)

    @classmethod
    def get_signed_url(cls, auth_user_id: str, object_path: Optional[str]) -> Optional[str]:
        """Generate a short-lived signed URL for an image path, enforcing user isolation."""
        if not object_path:
            return None

        # Verify path belongs to this user
        if not cls.validate_user_object_path(auth_user_id, object_path):
            logger.warning("User %s attempted unauthorized access to path %s", auth_user_id, object_path)
            return None

        cfg = cls.get_storage_config()

        if cls.is_supabase_configured():
            return cls._sign_supabase_url(object_path, cfg)
        else:
            # Return authenticated backend local serving route
            api_prefix = cfg.get("api_prefix", "/api/v1").rstrip("/")
            return f"{api_prefix}/wardrobe/images/{object_path}"

    @classmethod
    def _sign_supabase_url(cls, object_path: str, cfg: Dict[str, Any]) -> Optional[str]:
        """Request short-lived signed URL from Supabase Storage."""
        url = f"{cfg['supabase_url']}/storage/v1/object/sign/{cfg['bucket']}/{object_path}"
        headers = {
            "Authorization": f"Bearer {cfg['supabase_secret_key']}",
            "apikey": cfg["supabase_secret_key"],
            "Content-Type": "application/json",
        }
        payload = {"expiresIn": cfg["signed_expiry"]}
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                signed_path = data.get("signedURL")
                if signed_path:
                    if signed_path.startswith("http"):
                        return signed_path
                    return f"{cfg['supabase_url']}/storage/v1{signed_path}"
            logger.warning("Supabase signed URL generation failed [%s]: %s", resp.status_code, resp.text)
        except Exception as exc:
            logger.warning("Failed to contact Supabase for signed URL: %s", exc)
        return None

    @classmethod
    def delete_file(cls, auth_user_id: str, object_path: Optional[str]) -> bool:
        """Delete an image file from storage, verifying user ownership."""
        if not object_path:
            return True

        clean_user_id = auth_user_id.replace("/", "_").replace("\\", "_")
        if not object_path.startswith(f"{clean_user_id}/"):
            logger.warning("Denying deletion of %s by user %s", object_path, auth_user_id)
            return False

        cfg = cls.get_storage_config()

        if cls.is_supabase_configured():
            try:
                url = f"{cfg['supabase_url']}/storage/v1/object/{cfg['bucket']}/{object_path}"
                headers = {
                    "Authorization": f"Bearer {cfg['supabase_secret_key']}",
                    "apikey": cfg["supabase_secret_key"],
                }
                resp = requests.delete(url, headers=headers, timeout=10)
                return resp.status_code in (200, 204, 404)
            except Exception as exc:
                logger.warning("Failed to delete file from Supabase Storage: %s", exc)
                return False
        else:
            file_path = cfg["local_dir"] / object_path
            if file_path.exists():
                try:
                    file_path.unlink()
                except Exception as exc:
                    logger.warning("Failed to remove local file %s: %s", file_path, exc)
                    return False
            return True

    @classmethod
    def delete_all_user_files(cls, auth_user_id: str) -> bool:
        """Cascade deletion: delete all files in the user's folder."""
        clean_user_id = auth_user_id.replace("/", "_").replace("\\", "_")
        cfg = cls.get_storage_config()

        success = True
        if cls.is_supabase_configured():
            try:
                # 1. List files in folder
                list_url = f"{cfg['supabase_url']}/storage/v1/object/list/{cfg['bucket']}"
                headers = {
                    "Authorization": f"Bearer {cfg['supabase_secret_key']}",
                    "apikey": cfg["supabase_secret_key"],
                    "Content-Type": "application/json",
                }
                list_resp = requests.post(
                    list_url,
                    headers=headers,
                    json={"prefix": f"{clean_user_id}/", "limit": 1000},
                    timeout=10,
                )
                if list_resp.status_code == 200:
                    objects = list_resp.json()
                    prefixes = [f"{clean_user_id}/{obj['name']}" for obj in objects if "name" in obj]
                    if prefixes:
                        del_url = f"{cfg['supabase_url']}/storage/v1/object/{cfg['bucket']}"
                        requests.delete(del_url, headers=headers, json={"prefixes": prefixes}, timeout=15)
            except Exception as exc:
                logger.warning("Failed to cascade delete Supabase storage files for %s: %s", clean_user_id, exc)
                success = False

        # Also purge any local directory files for this user
        user_local_dir = cfg["local_dir"] / clean_user_id
        if user_local_dir.exists() and user_local_dir.is_dir():
            try:
                shutil.rmtree(user_local_dir)
            except Exception as exc:
                logger.warning("Failed to remove local user directory %s: %s", user_local_dir, exc)
                success = False

        return success
