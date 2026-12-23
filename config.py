import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _build_database_uri() -> tuple[str, str]:
    """Return (SQLALCHEMY_DATABASE_URI, db_backend_name).

    Prefers an explicit DATABASE_URL or MySQL settings from environment.
    If DB_BACKEND is set to 'sqlite' (or MySQL is not configured during local dev),
    uses a local SQLite database inside instance/ so the app remains runnable.
    """
    explicit_url = os.getenv("DATABASE_URL", "").strip()
    if explicit_url:
        backend = "mysql" if explicit_url.startswith("mysql") else "sqlite" if explicit_url.startswith("sqlite") else "other"
        return explicit_url, backend

    backend = os.getenv("DB_BACKEND", "auto").strip().lower()
    if backend == "sqlite":
        sqlite_path = BASE_DIR / "instance" / "agroai.db"
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{sqlite_path.as_posix()}", "sqlite"

    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "3306")
    db_user = os.getenv("DB_USER", "root")
    db_password = quote_plus(os.getenv("DB_PASSWORD", ""))
    db_name = os.getenv("DB_NAME", "crop_disease_db")
    mysql_uri = f"mysql+pymysql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}?charset=utf8mb4"
    return mysql_uri, "mysql"


class Config:
    BASE_DIR = BASE_DIR
    SECRET_KEY = os.getenv("SECRET_KEY", "agroai-dev-secret-change-in-production-2026")
    SQLALCHEMY_DATABASE_URI, DB_BACKEND = _build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }
    ALLOW_SQLITE_FALLBACK = os.getenv("ALLOW_SQLITE_FALLBACK", "true").lower() in ("1", "true", "yes")
    SQLITE_FALLBACK_PATH = BASE_DIR / "instance" / "agroai.db"

    # Session & security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # File uploads
    UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
    REPORT_FOLDER = BASE_DIR / "reports"
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB

    # AI / CNN Model
    MODEL_DIR = BASE_DIR / "model"
    MODEL_PATH = Path(os.getenv("MODEL_PATH", str(MODEL_DIR / "crop_disease_model.keras")))
    CLASS_NAMES_PATH = Path(os.getenv("CLASS_NAMES_PATH", str(MODEL_DIR / "class_names.json")))
    MODEL_METRICS_PATH = Path(os.getenv("MODEL_METRICS_PATH", str(MODEL_DIR / "metrics.json")))
    IMAGE_SIZE = (224, 224)
    LOW_CONFIDENCE_THRESHOLD = float(os.getenv("LOW_CONFIDENCE_THRESHOLD", "60.0"))
    UNKNOWN_LEAF_SCORE_THRESHOLD = float(os.getenv("UNKNOWN_LEAF_SCORE_THRESHOLD", "0.18"))
    HIGH_ENTROPY_THRESHOLD = float(os.getenv("HIGH_ENTROPY_THRESHOLD", "0.68"))

    # UI & i18n
    SUPPORTED_LANGUAGES = ("en", "ta")
    DEFAULT_LANGUAGE = "en"
    APP_NAME = "AgroAI"
    APP_FULL_NAME = "AI Crop Disease Detection & Smart Agriculture Assistant"

    # Demo / initial seed credentials (override in .env for production)
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@agroai.com")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@123")
    DEMO_FARMER_EMAIL = os.getenv("DEMO_FARMER_EMAIL", "farmer@agroai.com")
    DEMO_FARMER_PASSWORD = os.getenv("DEMO_FARMER_PASSWORD", "Farmer@123")
