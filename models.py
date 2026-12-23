import json
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="farmer", index=True)
    phone = db.Column(db.String(25), nullable=True)
    location = db.Column(db.String(160), nullable=True)
    preferred_language = db.Column(db.String(5), nullable=False, default="en")
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    uploads = db.relationship("UploadedImage", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    detections = db.relationship("DetectionHistory", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    feedback_items = db.relationship("Feedback", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    admin_logs = db.relationship("AdminActivityLog", back_populates="admin", cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password, method="pbkdf2:sha256", salt_length=16)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def initials(self) -> str:
        parts = [p for p in (self.full_name or "").strip().split() if p]
        if not parts:
            return "U"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()


class Crop(db.Model):
    __tablename__ = "crops"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    name_ta = db.Column(db.String(140), nullable=True)
    scientific_name = db.Column(db.String(140), nullable=True)
    description = db.Column(db.Text, nullable=True)
    description_ta = db.Column(db.Text, nullable=True)
    season = db.Column(db.String(100), nullable=True)
    climate = db.Column(db.String(160), nullable=True)
    image_icon = db.Column(db.String(60), nullable=False, default="fa-seedling")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    diseases = db.relationship("Disease", back_populates="crop", lazy="dynamic")
    detections = db.relationship("DetectionHistory", back_populates="crop", lazy="dynamic")

    def localized_name(self, lang: str = "en") -> str:
        return self.name_ta if lang == "ta" and self.name_ta else self.name

    def localized_description(self, lang: str = "en") -> str:
        return self.description_ta if lang == "ta" and self.description_ta else (self.description or "")


class Disease(db.Model):
    __tablename__ = "diseases"

    id = db.Column(db.Integer, primary_key=True)
    crop_id = db.Column(db.Integer, db.ForeignKey("crops.id", ondelete="RESTRICT"), nullable=False, index=True)
    model_class_name = db.Column(db.String(160), unique=True, nullable=True)
    name = db.Column(db.String(160), nullable=False)
    name_ta = db.Column(db.String(220), nullable=True)
    is_healthy = db.Column(db.Boolean, nullable=False, default=False, index=True)
    severity_level = db.Column(db.String(20), nullable=False, default="Moderate")
    description = db.Column(db.Text, nullable=False)
    description_ta = db.Column(db.Text, nullable=True)
    symptoms = db.Column(db.Text, nullable=False)
    symptoms_ta = db.Column(db.Text, nullable=True)
    causes = db.Column(db.Text, nullable=True)
    causes_ta = db.Column(db.Text, nullable=True)
    prevention_methods = db.Column(db.Text, nullable=True)
    prevention_methods_ta = db.Column(db.Text, nullable=True)
    is_supported = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    crop = db.relationship("Crop", back_populates="diseases")
    treatment = db.relationship(
        "DiseaseTreatment", back_populates="disease", uselist=False, cascade="all, delete-orphan"
    )
    detections = db.relationship("DetectionHistory", back_populates="disease", lazy="dynamic")

    def localized(self, field: str, lang: str = "en") -> str:
        if lang == "ta":
            val_ta = getattr(self, f"{field}_ta", None)
            if val_ta:
                return val_ta
        return getattr(self, field, None) or ""

    @property
    def severity_badge(self) -> str:
        mapping = {
            "None": "success",
            "Low": "info",
            "Moderate": "warning",
            "High": "danger",
            "Critical": "dark",
        }
        return mapping.get(self.severity_level, "secondary")


class DiseaseTreatment(db.Model):
    __tablename__ = "disease_treatments"

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(
        db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    management_practices = db.Column(db.Text, nullable=False)
    management_practices_ta = db.Column(db.Text, nullable=True)
    organic_treatment = db.Column(db.Text, nullable=False)
    organic_treatment_ta = db.Column(db.Text, nullable=True)
    chemical_guidance = db.Column(db.Text, nullable=False)
    chemical_guidance_ta = db.Column(db.Text, nullable=True)
    preventive_practices = db.Column(db.Text, nullable=False)
    preventive_practices_ta = db.Column(db.Text, nullable=True)
    irrigation_care = db.Column(db.Text, nullable=False)
    irrigation_care_ta = db.Column(db.Text, nullable=True)
    safety_note = db.Column(db.Text, nullable=True)
    safety_note_ta = db.Column(db.Text, nullable=True)
    reviewed_source = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    disease = db.relationship("Disease", back_populates="treatment")

    def localized(self, field: str, lang: str = "en") -> str:
        if lang == "ta":
            val_ta = getattr(self, f"{field}_ta", None)
            if val_ta:
                return val_ta
        return getattr(self, field, None) or ""


class UploadedImage(db.Model):
    __tablename__ = "uploaded_images"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), unique=True, nullable=False)
    file_path = db.Column(db.String(320), nullable=False)  # relative to static/, e.g., uploads/abc.jpg
    mime_type = db.Column(db.String(80), nullable=False)
    file_size_bytes = db.Column(db.Integer, nullable=False)
    width = db.Column(db.Integer, nullable=True)
    height = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="uploads")
    detection = db.relationship("DetectionHistory", back_populates="image", uselist=False, cascade="all, delete-orphan")


class DetectionHistory(db.Model):
    __tablename__ = "detection_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    image_id = db.Column(db.Integer, db.ForeignKey("uploaded_images.id", ondelete="CASCADE"), nullable=False)
    crop_id = db.Column(db.Integer, db.ForeignKey("crops.id", ondelete="SET NULL"), nullable=True, index=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="SET NULL"), nullable=True, index=True)
    predicted_class = db.Column(db.String(160), nullable=False)
    predicted_label = db.Column(db.String(180), nullable=False)
    confidence_score = db.Column(db.Float, nullable=False)
    is_healthy = db.Column(db.Boolean, nullable=False, default=False)
    is_low_confidence = db.Column(db.Boolean, nullable=False, default=False)
    is_unknown_image = db.Column(db.Boolean, nullable=False, default=False)
    leaf_score = db.Column(db.Float, nullable=True)
    top_predictions_json = db.Column(db.Text, nullable=True)
    model_version = db.Column(db.String(80), nullable=True)
    report_pdf_path = db.Column(db.String(320), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    detected_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    user = db.relationship("User", back_populates="detections")
    image = db.relationship("UploadedImage", back_populates="detection")
    crop = db.relationship("Crop", back_populates="detections")
    disease = db.relationship("Disease", back_populates="detections")
    feedback_items = db.relationship("Feedback", back_populates="detection", cascade="all, delete-orphan", lazy="dynamic")

    @property
    def top_predictions(self) -> list[dict]:
        if not self.top_predictions_json:
            return []
        try:
            data = json.loads(self.top_predictions_json)
            return data if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []

    def set_top_predictions(self, predictions: list[dict]) -> None:
        self.top_predictions_json = json.dumps(predictions)


class Feedback(db.Model):
    __tablename__ = "feedback"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    detection_id = db.Column(
        db.Integer, db.ForeignKey("detection_history.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating = db.Column(db.Integer, nullable=False)
    was_helpful = db.Column(db.Boolean, nullable=False, default=True)
    actual_disease_note = db.Column(db.String(200), nullable=True)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="feedback_items")
    detection = db.relationship("DetectionHistory", back_populates="feedback_items")


class AdminActivityLog(db.Model):
    __tablename__ = "admin_activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    action = db.Column(db.String(120), nullable=False)
    target_type = db.Column(db.String(80), nullable=False)
    target_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    admin = db.relationship("User", back_populates="admin_logs")
