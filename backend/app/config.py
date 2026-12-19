import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def normalize_database_url(url: str | None) -> str | None:
    """Normalize database connection string for SQLAlchemy 2.0+ and PostgreSQL drivers."""
    if not url:
        return url
    # SQLAlchemy requires postgresql:// instead of postgres://
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


class Config:
    """Base application configuration."""
    SECRET_KEY = os.getenv("SECRET_KEY", "veyra-insecure-dev-secret-key-replace-in-prod")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    API_PREFIX = "/api/v1"
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
        if origin.strip()
    ]

    # Supabase Configuration
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
    SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    SUPABASE_SECRET_KEY = (
        os.getenv("SUPABASE_SECRET_KEY")
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or ""
    )
    SUPABASE_SERVICE_ROLE_KEY = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SECRET_KEY")
        or ""
    )
    ALLOW_DEV_AUTH_OVERRIDE = False

    # Wardrobe Storage Configuration (Phase 4C)
    SUPABASE_WARDROBE_BUCKET = os.getenv("SUPABASE_WARDROBE_BUCKET", "wardrobe")
    MAX_UPLOAD_SIZE_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(8 * 1024 * 1024)))  # 8 MB default
    MAX_IMAGE_DIMENSION = int(os.getenv("MAX_IMAGE_DIMENSION", "2048"))
    THUMB_IMAGE_DIMENSION = int(os.getenv("THUMB_IMAGE_DIMENSION", "400"))
    SIGNED_URL_EXPIRY_SECONDS = int(os.getenv("SIGNED_URL_EXPIRY_SECONDS", "3600"))  # 1 hour
    LOCAL_UPLOAD_DIR = Path(os.getenv("LOCAL_UPLOAD_DIR", str(BASE_DIR / "backend" / "uploads")))

    # Auto-Tagging Configuration (Phase 4C)
    TAGGING_CONFIDENCE_THRESHOLD = float(os.getenv("TAGGING_CONFIDENCE_THRESHOLD", "0.45"))


class DevelopmentConfig(Config):
    """Development configuration using SQLite by default, or Supabase Postgres if DATABASE_URL is set."""
    DEBUG = True
    INSTANCE_DIR = BASE_DIR / "instance"
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    raw_url = os.getenv("DATABASE_URL")
    if raw_url:
        SQLALCHEMY_DATABASE_URI = normalize_database_url(raw_url)
    else:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{INSTANCE_DIR / 'veyra.db'}"

    # Explicit flag to allow X-User-ID header strictly during local testing/dev
    ALLOW_DEV_AUTH_OVERRIDE = os.getenv("ALLOW_DEV_AUTH_OVERRIDE", "false").lower() in ("true", "1", "yes")


class TestingConfig(Config):
    """Testing configuration using in-memory SQLite."""
    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ALLOW_DEV_AUTH_OVERRIDE = True


class ProductionConfig(Config):
    """Production configuration with strict security."""
    DEBUG = False
    raw_url = os.getenv("DATABASE_URL", "sqlite:///instance/veyra.db")
    SQLALCHEMY_DATABASE_URI = normalize_database_url(raw_url)
    # Strictly disallow dev auth bypass in production under all circumstances
    ALLOW_DEV_AUTH_OVERRIDE = False


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
