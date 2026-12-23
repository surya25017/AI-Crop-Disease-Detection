"""AgroAI: AI-Powered Crop Disease Detection & Smart Agriculture Assistant.

Main Flask application entry point with authentication, real CNN inference,
bilingual UI (English & Tamil), Chart.js analytics APIs, Admin CRUD panel,
and downloadable ReportLab PDF reports.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import func, or_
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from config import Config
from database import SAFETY_NOTE_EN, SAFETY_NOTE_TA, configure_database, init_db
from models import (
    AdminActivityLog,
    Crop,
    DetectionHistory,
    Disease,
    DiseaseTreatment,
    Feedback,
    UploadedImage,
    User,
    db,
    utcnow,
)
from prediction import CropDiseasePredictor, InvalidImageError, ModelNotReadyError
from reports_generator import generate_detection_pdf
from translations import translate

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

csrf = CSRFProtect()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure required folders exist
    for folder in (app.config["UPLOAD_FOLDER"], app.config["REPORT_FOLDER"], app.config["MODEL_DIR"]):
        Path(folder).mkdir(parents=True, exist_ok=True)

    # Database setup (MySQL primary, optional SQLite fallback for local dev)
    configure_database(app)
    db.init_app(app)
    csrf.init_app(app)
    init_db(app)

    # Lazy-loading CNN predictor
    predictor = CropDiseasePredictor(
        model_path=app.config["MODEL_PATH"],
        class_names_path=app.config["CLASS_NAMES_PATH"],
        metrics_path=app.config["MODEL_METRICS_PATH"],
        image_size=app.config["IMAGE_SIZE"],
        low_confidence_threshold=app.config["LOW_CONFIDENCE_THRESHOLD"],
        unknown_leaf_score_threshold=app.config["UNKNOWN_LEAF_SCORE_THRESHOLD"],
        high_entropy_threshold=app.config["HIGH_ENTROPY_THRESHOLD"],
    )
    app.extensions["predictor"] = predictor

    # ------------------------------------------------------------------
    # Request lifecycle & helpers
    # ------------------------------------------------------------------
    def current_lang() -> str:
        lang = session.get("lang")
        if lang in app.config["SUPPORTED_LANGUAGES"]:
            return lang
        if getattr(g, "current_user", None) and g.current_user.preferred_language in app.config["SUPPORTED_LANGUAGES"]:
            return g.current_user.preferred_language
        return app.config["DEFAULT_LANGUAGE"]

    @app.before_request
    def load_request_context():
        g.current_user = None
        user_id = session.get("user_id")
        if user_id:
            user = db.session.get(User, user_id)
            if user and user.is_active:
                g.current_user = user
                if "lang" not in session and user.preferred_language in app.config["SUPPORTED_LANGUAGES"]:
                    session["lang"] = user.preferred_language
            else:
                session.clear()
        g.lang = current_lang()

    @app.context_processor
    def inject_globals():
        lang = getattr(g, "lang", "en")
        return {
            "current_user": getattr(g, "current_user", None),
            "lang": lang,
            "t": lambda key: translate(key, lang),
            "app_name": app.config["APP_NAME"],
            "db_backend": app.config.get("DB_BACKEND", "mysql"),
            "db_fallback_active": app.config.get("DB_FALLBACK_ACTIVE", False),
            "model_status": predictor.get_status(),
            "now_year": datetime.now().year,
        }

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not g.current_user:
                flash("Please sign in to access this page.", "warning")
                return redirect(url_for("login", next=request.path))
            return fn(*args, **kwargs)

        return wrapper

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not g.current_user:
                flash("Please sign in as an administrator.", "warning")
                return redirect(url_for("login", next=request.path))
            if not g.current_user.is_admin:
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    def log_admin_action(action: str, target_type: str, target_id: int | None = None, details: str = "") -> None:
        if not g.current_user or not g.current_user.is_admin:
            return
        entry = AdminActivityLog(
            admin_id=g.current_user.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            ip_address=request.headers.get("X-Forwarded-For", request.remote_addr),
        )
        db.session.add(entry)
        db.session.commit()

    def build_analytics(user_id: int | None = None) -> dict:
        """Compute real detection KPIs and Chart.js series from the database."""
        q = DetectionHistory.query
        if user_id is not None:
            q = q.filter(DetectionHistory.user_id == user_id)
        records = q.order_by(DetectionHistory.detected_at.asc()).all()

        total = len(records)
        healthy = sum(1 for r in records if r.is_healthy and not r.is_unknown_image)
        unknown = sum(1 for r in records if r.is_unknown_image)
        infected = sum(1 for r in records if not r.is_healthy and not r.is_unknown_image)
        low_conf = sum(1 for r in records if r.is_low_confidence)
        avg_conf = round(sum(r.confidence_score for r in records) / total, 1) if total else 0.0

        # Disease distribution (all scanned labels for the chart, plus infected-only for top_disease)
        disease_counts: Counter[str] = Counter()
        infected_counts: Counter[str] = Counter()
        for r in records:
            label = r.disease.name if r.disease else r.predicted_label
            disease_counts[label] += 1
            if not r.is_healthy and not r.is_unknown_image:
                infected_counts[label] += 1
        top_diseases = disease_counts.most_common(8)
        top_infected_disease = infected_counts.most_common(1)[0][0] if infected_counts else None

        # Monthly trend (last 6 months including current)
        today = utcnow()
        months = []
        y, m = today.year, today.month
        for _ in range(6):
            months.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        months.reverse()
        month_keys = [f"{yy}-{mm:02d}" for yy, mm in months]
        month_labels = [datetime(yy, mm, 1).strftime("%b %Y") for yy, mm in months]
        month_healthy = defaultdict(int)
        month_infected = defaultdict(int)
        for r in records:
            key = r.detected_at.strftime("%Y-%m")
            if r.is_healthy and not r.is_unknown_image:
                month_healthy[key] += 1
            else:
                month_infected[key] += 1

        # Crop-wise healthy vs infected
        crop_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"healthy": 0, "infected": 0})
        for r in records:
            cname = r.crop.name if r.crop else "Unknown"
            if r.is_healthy and not r.is_unknown_image:
                crop_stats[cname]["healthy"] += 1
            else:
                crop_stats[cname]["infected"] += 1

        crop_labels = sorted(crop_stats.keys())

        # Outbreak trend alert (most frequent infected disease in last 14 days >= 3 detections)
        two_weeks_ago = today - timedelta(days=14)
        recent_infected = [
            r.disease.name if r.disease else r.predicted_label
            for r in records
            if r.detected_at >= two_weeks_ago and not r.is_healthy and not r.is_unknown_image
        ]
        outbreak_alert = None
        if recent_infected:
            top_recent, count = Counter(recent_infected).most_common(1)[0]
            if count >= 2:
                outbreak_alert = {"disease": top_recent, "count": count, "days": 14}

        return {
            "total": total,
            "healthy": healthy,
            "infected": infected,
            "unknown": unknown,
            "low_confidence": low_conf,
            "avg_confidence": avg_conf,
            "top_disease": top_infected_disease,
            "outbreak_alert": outbreak_alert,
            "charts": {
                "disease_dist": {
                    "labels": [k for k, _ in top_diseases],
                    "values": [v for _, v in top_diseases],
                },
                "monthly": {
                    "labels": month_labels,
                    "healthy": [month_healthy[k] for k in month_keys],
                    "infected": [month_infected[k] for k in month_keys],
                },
                "crop_wise": {
                    "labels": crop_labels,
                    "healthy": [crop_stats[c]["healthy"] for c in crop_labels],
                    "infected": [crop_stats[c]["infected"] for c in crop_labels],
                },
                "health_ratio": {
                    "labels": ["Healthy", "Infected", "Unknown/Non-Leaf"],
                    "values": [healthy, infected, unknown],
                },
            },
        }

    # ------------------------------------------------------------------
    # Error handlers
    # ------------------------------------------------------------------
    @app.errorhandler(403)
    def err_403(_):
        return render_template("error.html", code=403, title="Access Denied", message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def err_404(_):
        return render_template("error.html", code=404, title="Page Not Found", message="The page you requested could not be found."), 404

    @app.errorhandler(RequestEntityTooLarge)
    def err_413(_):
        flash("Uploaded image exceeds the 5 MB file size limit.", "danger")
        return redirect(url_for("detect"))

    @app.errorhandler(500)
    def err_500(exc):
        db.session.rollback()
        logger.exception("Internal server error: %s", exc)
        return render_template("error.html", code=500, title="Server Error", message="An unexpected error occurred. Please try again."), 500

    # ------------------------------------------------------------------
    # Public routes
    # ------------------------------------------------------------------
    @app.route("/")
    def index():
        stats = {
            "total_detections": DetectionHistory.query.count(),
            "supported_crops": Crop.query.filter_by(is_active=True).count(),
            "supported_diseases": Disease.query.filter_by(is_supported=True, is_healthy=False).count(),
            "registered_users": User.query.filter_by(is_active=True).count(),
        }
        crops = Crop.query.filter_by(is_active=True).order_by(Crop.name.asc()).all()
        return render_template("index.html", stats=stats, crops=crops)

    @app.route("/set-language/<lang_code>")
    def set_language(lang_code: str):
        if lang_code in app.config["SUPPORTED_LANGUAGES"]:
            session["lang"] = lang_code
            if g.current_user:
                g.current_user.preferred_language = lang_code
                db.session.commit()
        ref = request.referrer
        if ref and ref.startswith(request.host_url):
            return redirect(ref)
        return redirect(url_for("dashboard" if g.current_user else "index"))

    # ------------------------------------------------------------------
    # Authentication routes
    # ------------------------------------------------------------------
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.current_user:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            location = request.form.get("location", "").strip()
            pref_lang = request.form.get("preferred_language", "en").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if len(full_name) < 2:
                flash("Please enter your full name (at least 2 characters).", "danger")
                return render_template("register.html", form=request.form)
            if not EMAIL_RE.match(email):
                flash("Please enter a valid email address.", "danger")
                return render_template("register.html", form=request.form)
            if len(password) < 8:
                flash("Password must be at least 8 characters long.", "danger")
                return render_template("register.html", form=request.form)
            if password != confirm_password:
                flash("Passwords do not match.", "danger")
                return render_template("register.html", form=request.form)
            if User.query.filter_by(email=email).first():
                flash("An account with this email already exists. Please sign in.", "warning")
                return redirect(url_for("login"))

            if pref_lang not in app.config["SUPPORTED_LANGUAGES"]:
                pref_lang = "en"

            user = User(
                full_name=full_name,
                email=email,
                phone=phone or None,
                location=location or None,
                preferred_language=pref_lang,
                role="farmer",
                is_active=True,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            session.clear()
            session["user_id"] = user.id
            session["lang"] = user.preferred_language
            session.permanent = True
            flash("Account created successfully! Welcome to AgroAI.", "success")
            return redirect(url_for("dashboard"))

        return render_template("register.html", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.current_user:
            return redirect(url_for("admin_dashboard" if g.current_user.is_admin else "dashboard"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            remember = request.form.get("remember") == "on"

            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password):
                flash("Invalid email address or password.", "danger")
                return render_template("login.html", email=email)
            if not user.is_active:
                flash("Your account has been deactivated. Please contact the administrator.", "danger")
                return render_template("login.html", email=email)

            user.last_login_at = utcnow()
            db.session.commit()

            session.clear()
            session["user_id"] = user.id
            session["lang"] = user.preferred_language or "en"
            session.permanent = remember
            flash(f"Welcome back, {user.full_name}!", "success")

            next_url = request.args.get("next", "")
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("admin_dashboard" if user.is_admin else "dashboard"))

        return render_template("login.html", email="")

    @app.route("/logout", methods=["POST", "GET"])
    def logout():
        session.clear()
        flash("You have been signed out safely.", "info")
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # Farmer dashboard & profile
    # ------------------------------------------------------------------
    @app.route("/dashboard")
    @login_required
    def dashboard():
        analytics = build_analytics(user_id=None if g.current_user.is_admin else g.current_user.id)
        recent_q = DetectionHistory.query
        if not g.current_user.is_admin:
            recent_q = recent_q.filter_by(user_id=g.current_user.id)
        recent = recent_q.order_by(DetectionHistory.detected_at.desc()).limit(6).all()
        return render_template("dashboard.html", analytics=analytics, recent=recent)

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            action = request.form.get("action", "update_profile")
            if action == "update_profile":
                full_name = request.form.get("full_name", "").strip()
                phone = request.form.get("phone", "").strip()
                location = request.form.get("location", "").strip()
                pref_lang = request.form.get("preferred_language", "en")

                if len(full_name) < 2:
                    flash("Full name must be at least 2 characters.", "danger")
                else:
                    g.current_user.full_name = full_name
                    g.current_user.phone = phone or None
                    g.current_user.location = location or None
                    if pref_lang in app.config["SUPPORTED_LANGUAGES"]:
                        g.current_user.preferred_language = pref_lang
                        session["lang"] = pref_lang
                    db.session.commit()
                    flash("Profile updated successfully.", "success")
            elif action == "change_password":
                current_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")
                confirm_pw = request.form.get("confirm_password", "")
                if not g.current_user.check_password(current_pw):
                    flash("Current password is incorrect.", "danger")
                elif len(new_pw) < 8:
                    flash("New password must be at least 8 characters long.", "danger")
                elif new_pw != confirm_pw:
                    flash("New passwords do not match.", "danger")
                else:
                    g.current_user.set_password(new_pw)
                    db.session.commit()
                    flash("Password changed successfully.", "success")
            return redirect(url_for("profile"))

        detection_count = DetectionHistory.query.filter_by(user_id=g.current_user.id).count()
        healthy_count = DetectionHistory.query.filter_by(
            user_id=g.current_user.id, is_healthy=True, is_unknown_image=False
        ).count()
        return render_template("profile.html", detection_count=detection_count, healthy_count=healthy_count)

    # ------------------------------------------------------------------
    # AI Crop Disease Detection & Results
    # ------------------------------------------------------------------
    @app.route("/detect", methods=["GET", "POST"])
    @login_required
    def detect():
        if request.method == "POST":
            file = request.files.get("leaf_image")
            notes = request.form.get("notes", "").strip()
            if not file or not file.filename:
                flash("Please choose a plant leaf image to upload.", "danger")
                return redirect(url_for("detect"))

            original_name = secure_filename(file.filename) or "leaf.jpg"
            ext = Path(original_name).suffix.lower().lstrip(".")
            if ext not in app.config["ALLOWED_EXTENSIONS"]:
                flash("Invalid file type. Only JPG, JPEG, and PNG images are allowed.", "danger")
                return redirect(url_for("detect"))

            stored_name = f"{uuid.uuid4().hex}.{ext}"
            upload_path = Path(app.config["UPLOAD_FOLDER"]) / stored_name
            file.save(str(upload_path))
            file_size = upload_path.stat().st_size

            try:
                result = predictor.predict(
                    upload_path,
                    allowed_extensions=app.config["ALLOWED_EXTENSIONS"],
                    top_k=5,
                )
            except InvalidImageError as exc:
                upload_path.unlink(missing_ok=True)
                flash(str(exc), "danger")
                return redirect(url_for("detect"))
            except ModelNotReadyError as exc:
                upload_path.unlink(missing_ok=True)
                flash(str(exc), "warning")
                return redirect(url_for("detect"))
            except Exception as exc:
                upload_path.unlink(missing_ok=True)
                logger.exception("Prediction failed: %s", exc)
                flash("Unable to analyze image right now. Please try again.", "danger")
                return redirect(url_for("detect"))

            # Persist UploadedImage
            img_rec = UploadedImage(
                user_id=g.current_user.id,
                original_filename=original_name,
                stored_filename=stored_name,
                file_path=f"uploads/{stored_name}",
                mime_type=result["mime_type"],
                file_size_bytes=file_size,
                width=result["image_width"],
                height=result["image_height"],
            )
            db.session.add(img_rec)
            db.session.flush()

            # Map predicted class name to seeded Disease & Crop
            disease = Disease.query.filter_by(model_class_name=result["predicted_class"]).first()
            crop_id = disease.crop_id if disease else None
            disease_id = disease.id if disease else None

            detection = DetectionHistory(
                user_id=g.current_user.id,
                image_id=img_rec.id,
                crop_id=crop_id,
                disease_id=disease_id,
                predicted_class=result["predicted_class"],
                predicted_label=result["predicted_label"],
                confidence_score=result["confidence"],
                is_healthy=result["is_healthy"],
                is_low_confidence=result["is_low_confidence"],
                is_unknown_image=result["is_unknown_image"],
                leaf_score=result["leaf_score"],
                model_version=result["model_version"],
                notes=notes or None,
            )
            detection.set_top_predictions(result["top_predictions"])
            db.session.add(detection)
            db.session.commit()

            for w in result["warnings"]:
                flash(w, "warning")
            return redirect(url_for("result_detail", detection_id=detection.id))

        crops = Crop.query.filter_by(is_active=True).order_by(Crop.name.asc()).all()
        return render_template("detection.html", crops=crops)

    def _get_authorized_detection(detection_id: int) -> DetectionHistory:
        detection = db.get_or_404(DetectionHistory, detection_id)
        if not g.current_user.is_admin and detection.user_id != g.current_user.id:
            abort(403)
        return detection

    @app.route("/result/<int:detection_id>")
    @login_required
    def result_detail(detection_id: int):
        detection = _get_authorized_detection(detection_id)
        existing_feedback = Feedback.query.filter_by(detection_id=detection.id, user_id=g.current_user.id).first()
        return render_template("result.html", detection=detection, existing_feedback=existing_feedback)

    @app.route("/feedback/<int:detection_id>", methods=["POST"])
    @login_required
    def submit_feedback(detection_id: int):
        detection = _get_authorized_detection(detection_id)
        try:
            rating = max(1, min(5, int(request.form.get("rating", 5))))
        except ValueError:
            rating = 5
        was_helpful = request.form.get("was_helpful", "yes") == "yes"
        actual_note = request.form.get("actual_disease_note", "").strip()
        comment = request.form.get("comment", "").strip()

        fb = Feedback.query.filter_by(detection_id=detection.id, user_id=g.current_user.id).first()
        if fb:
            fb.rating = rating
            fb.was_helpful = was_helpful
            fb.actual_disease_note = actual_note or None
            fb.comment = comment or None
        else:
            fb = Feedback(
                user_id=g.current_user.id,
                detection_id=detection.id,
                rating=rating,
                was_helpful=was_helpful,
                actual_disease_note=actual_note or None,
                comment=comment or None,
            )
            db.session.add(fb)
        db.session.commit()
        flash("Thank you! Your feedback helps improve our agricultural guidance.", "success")
        return redirect(url_for("result_detail", detection_id=detection.id))

    # ------------------------------------------------------------------
    # Disease Information & Treatment Recommendations
    # ------------------------------------------------------------------
    @app.route("/diseases")
    def diseases_catalog():
        search = request.args.get("q", "").strip()
        crop_id = request.args.get("crop_id", type=int)
        severity = request.args.get("severity", "").strip()

        query = Disease.query.join(Crop)
        if crop_id:
            query = query.filter(Disease.crop_id == crop_id)
        if severity:
            query = query.filter(Disease.severity_level == severity)
        if search:
            like = f"%{search}%"
            query = query.filter(
                or_(Disease.name.ilike(like), Disease.name_ta.ilike(like), Disease.symptoms.ilike(like), Crop.name.ilike(like))
            )

        diseases = query.order_by(Crop.name.asc(), Disease.is_healthy.asc(), Disease.name.asc()).all()
        crops = Crop.query.filter_by(is_active=True).order_by(Crop.name.asc()).all()
        return render_template(
            "diseases.html",
            diseases=diseases,
            crops=crops,
            filters={"q": search, "crop_id": crop_id, "severity": severity},
        )

    @app.route("/disease/<int:disease_id>")
    def disease_details(disease_id: int):
        disease = db.get_or_404(Disease, disease_id)
        related = (
            Disease.query.filter(Disease.crop_id == disease.crop_id, Disease.id != disease.id)
            .order_by(Disease.is_healthy.asc(), Disease.name.asc())
            .all()
        )
        return render_template("disease_details.html", disease=disease, related=related)

    @app.route("/treatments")
    @app.route("/treatment/<int:disease_id>")
    def treatments(disease_id: int | None = None):
        diseases = Disease.query.join(Crop).order_by(Crop.name.asc(), Disease.is_healthy.asc(), Disease.name.asc()).all()
        selected = None
        if disease_id:
            selected = db.get_or_404(Disease, disease_id)
        elif diseases:
            selected = next((d for d in diseases if not d.is_healthy), diseases[0])
        return render_template("treatment.html", diseases=diseases, selected=selected)

    # ------------------------------------------------------------------
    # Detection History, Comparison & PDF Reports
    # ------------------------------------------------------------------
    @app.route("/history")
    @login_required
    def history():
        search = request.args.get("q", "").strip()
        crop_id = request.args.get("crop_id", type=int)
        status = request.args.get("status", "").strip()
        date_from = request.args.get("date_from", "").strip()
        date_to = request.args.get("date_to", "").strip()

        query = DetectionHistory.query
        if not g.current_user.is_admin:
            query = query.filter(DetectionHistory.user_id == g.current_user.id)
        if crop_id:
            query = query.filter(DetectionHistory.crop_id == crop_id)
        if status == "healthy":
            query = query.filter(DetectionHistory.is_healthy.is_(True), DetectionHistory.is_unknown_image.is_(False))
        elif status == "infected":
            query = query.filter(DetectionHistory.is_healthy.is_(False), DetectionHistory.is_unknown_image.is_(False))
        elif status == "uncertain":
            query = query.filter(or_(DetectionHistory.is_low_confidence.is_(True), DetectionHistory.is_unknown_image.is_(True)))
        if date_from:
            try:
                dt_from = datetime.strptime(date_from, "%Y-%m-%d")
                query = query.filter(DetectionHistory.detected_at >= dt_from)
            except ValueError:
                pass
        if date_to:
            try:
                dt_to = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
                query = query.filter(DetectionHistory.detected_at < dt_to)
            except ValueError:
                pass
        if search:
            like = f"%{search}%"
            query = query.outerjoin(Crop, DetectionHistory.crop_id == Crop.id).outerjoin(
                Disease, DetectionHistory.disease_id == Disease.id
            ).filter(
                or_(
                    DetectionHistory.predicted_label.ilike(like),
                    Crop.name.ilike(like),
                    Disease.name.ilike(like),
                )
            )

        records = query.order_by(DetectionHistory.detected_at.desc()).all()
        crops = Crop.query.order_by(Crop.name.asc()).all()
        return render_template(
            "history.html",
            records=records,
            crops=crops,
            filters={"q": search, "crop_id": crop_id, "status": status, "date_from": date_from, "date_to": date_to},
        )

    @app.route("/history/delete/<int:detection_id>", methods=["POST"])
    @login_required
    def delete_detection(detection_id: int):
        detection = _get_authorized_detection(detection_id)
        if detection.image and detection.image.file_path:
            img_path = Path(app.static_folder) / detection.image.file_path
            img_path.unlink(missing_ok=True)
        if detection.report_pdf_path:
            Path(detection.report_pdf_path).unlink(missing_ok=True)
        img_rec = detection.image
        db.session.delete(detection)
        if img_rec:
            db.session.delete(img_rec)
        db.session.commit()
        flash("Detection record deleted.", "info")
        return redirect(url_for("history"))

    @app.route("/report/<int:detection_id>")
    @login_required
    def report_view(detection_id: int):
        detection = _get_authorized_detection(detection_id)
        return render_template("report.html", detection=detection)

    @app.route("/report/<int:detection_id>/pdf")
    @login_required
    def report_pdf(detection_id: int):
        detection = _get_authorized_detection(detection_id)
        pdf_path = generate_detection_pdf(
            detection=detection,
            static_dir=Path(app.static_folder),
            report_dir=Path(app.config["REPORT_FOLDER"]),
            lang=g.lang,
        )
        detection.report_pdf_path = str(pdf_path)
        db.session.commit()
        return send_file(
            pdf_path,
            as_attachment=True,
            download_name=f"AgroAI_Report_{detection.id}.pdf",
            mimetype="application/pdf",
        )

    # ------------------------------------------------------------------
    # Admin routes
    # ------------------------------------------------------------------
    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        analytics = build_analytics(user_id=None)
        summary = {
            "users": User.query.count(),
            "farmers": User.query.filter_by(role="farmer").count(),
            "crops": Crop.query.count(),
            "diseases": Disease.query.count(),
            "feedback": Feedback.query.count(),
            "avg_rating": round(float(db.session.query(func.avg(Feedback.rating)).scalar() or 0), 1),
        }
        recent_logs = AdminActivityLog.query.order_by(AdminActivityLog.created_at.desc()).limit(8).all()
        recent_detections = DetectionHistory.query.order_by(DetectionHistory.detected_at.desc()).limit(6).all()
        return render_template(
            "admin_dashboard.html",
            analytics=analytics,
            summary=summary,
            recent_logs=recent_logs,
            recent_detections=recent_detections,
        )

    @app.route("/admin/users", methods=["GET"])
    @admin_required
    def admin_users():
        search = request.args.get("q", "").strip()
        query = User.query
        if search:
            like = f"%{search}%"
            query = query.filter(or_(User.full_name.ilike(like), User.email.ilike(like), User.location.ilike(like)))
        users = query.order_by(User.created_at.desc()).all()
        return render_template("admin_users.html", users=users, search=search)

    @app.route("/admin/users/<int:user_id>/toggle", methods=["POST"])
    @admin_required
    def admin_toggle_user(user_id: int):
        user = db.get_or_404(User, user_id)
        if user.id == g.current_user.id:
            flash("You cannot deactivate your own admin account.", "warning")
            return redirect(url_for("admin_users"))
        user.is_active = not user.is_active
        db.session.commit()
        state = "activated" if user.is_active else "deactivated"
        log_admin_action(f"user_{state}", "user", user.id, f"Account {user.email} {state}")
        flash(f"User {user.email} {state}.", "success")
        return redirect(url_for("admin_users"))

    @app.route("/admin/users/<int:user_id>/role", methods=["POST"])
    @admin_required
    def admin_change_role(user_id: int):
        user = db.get_or_404(User, user_id)
        new_role = request.form.get("role", "farmer")
        if new_role not in {"farmer", "admin"}:
            abort(400)
        if user.id == g.current_user.id and new_role != "admin":
            flash("You cannot remove your own admin privileges.", "warning")
            return redirect(url_for("admin_users"))
        user.role = new_role
        db.session.commit()
        log_admin_action("user_role_changed", "user", user.id, f"Changed {user.email} role to {new_role}")
        flash(f"Role updated to {new_role} for {user.email}.", "success")
        return redirect(url_for("admin_users"))

    @app.route("/admin/crops", methods=["GET", "POST"])
    @admin_required
    def admin_crops():
        if request.method == "POST":
            crop_id = request.form.get("crop_id", type=int)
            name = request.form.get("name", "").strip()
            name_ta = request.form.get("name_ta", "").strip()
            scientific_name = request.form.get("scientific_name", "").strip()
            season = request.form.get("season", "").strip()
            climate = request.form.get("climate", "").strip()
            description = request.form.get("description", "").strip()
            description_ta = request.form.get("description_ta", "").strip()
            image_icon = request.form.get("image_icon", "fa-seedling").strip() or "fa-seedling"
            is_active = request.form.get("is_active") == "on"

            if not name:
                flash("Crop name is required.", "danger")
                return redirect(url_for("admin_crops"))

            if crop_id:
                crop = db.get_or_404(Crop, crop_id)
                crop.name = name
                crop.name_ta = name_ta or None
                crop.scientific_name = scientific_name or None
                crop.season = season or None
                crop.climate = climate or None
                crop.description = description or None
                crop.description_ta = description_ta or None
                crop.image_icon = image_icon
                crop.is_active = is_active
                db.session.commit()
                log_admin_action("crop_updated", "crop", crop.id, f"Updated crop {crop.name}")
                flash(f"Crop '{crop.name}' updated.", "success")
            else:
                if Crop.query.filter_by(name=name).first():
                    flash(f"Crop '{name}' already exists.", "warning")
                else:
                    crop = Crop(
                        name=name,
                        name_ta=name_ta or None,
                        scientific_name=scientific_name or None,
                        season=season or None,
                        climate=climate or None,
                        description=description or None,
                        description_ta=description_ta or None,
                        image_icon=image_icon,
                        is_active=True,
                    )
                    db.session.add(crop)
                    db.session.commit()
                    log_admin_action("crop_created", "crop", crop.id, f"Added crop {crop.name}")
                    flash(f"Crop '{crop.name}' added.", "success")
            return redirect(url_for("admin_crops"))

        crops = Crop.query.order_by(Crop.name.asc()).all()
        return render_template("admin_crops.html", crops=crops)

    @app.route("/admin/crops/<int:crop_id>/delete", methods=["POST"])
    @admin_required
    def admin_delete_crop(crop_id: int):
        crop = db.get_or_404(Crop, crop_id)
        if crop.diseases.count() > 0:
            flash("Cannot delete a crop that has linked diseases. Disable it instead.", "warning")
            return redirect(url_for("admin_crops"))
        name = crop.name
        db.session.delete(crop)
        db.session.commit()
        log_admin_action("crop_deleted", "crop", crop_id, f"Deleted crop {name}")
        flash(f"Crop '{name}' removed.", "info")
        return redirect(url_for("admin_crops"))

    @app.route("/admin/diseases", methods=["GET", "POST"])
    @admin_required
    def admin_diseases():
        if request.method == "POST":
            disease_id = request.form.get("disease_id", type=int)
            crop_id = request.form.get("crop_id", type=int)
            model_class_name = request.form.get("model_class_name", "").strip() or None
            name = request.form.get("name", "").strip()
            name_ta = request.form.get("name_ta", "").strip()
            severity = request.form.get("severity_level", "Moderate")
            is_healthy = request.form.get("is_healthy") == "on"
            is_supported = request.form.get("is_supported") == "on"
            description = request.form.get("description", "").strip()
            symptoms = request.form.get("symptoms", "").strip()
            causes = request.form.get("causes", "").strip()
            prevention = request.form.get("prevention_methods", "").strip()

            if not (crop_id and name and description and symptoms):
                flash("Crop, name, description, and symptoms are required.", "danger")
                return redirect(url_for("admin_diseases"))

            if disease_id:
                d = db.get_or_404(Disease, disease_id)
                d.crop_id = crop_id
                d.model_class_name = model_class_name
                d.name = name
                d.name_ta = name_ta or None
                d.severity_level = severity
                d.is_healthy = is_healthy
                d.is_supported = is_supported
                d.description = description
                d.symptoms = symptoms
                d.causes = causes or None
                d.prevention_methods = prevention or None
                db.session.commit()
                log_admin_action("disease_updated", "disease", d.id, f"Updated disease {d.name}")
                flash(f"Disease '{d.name}' updated.", "success")
            else:
                d = Disease(
                    crop_id=crop_id,
                    model_class_name=model_class_name,
                    name=name,
                    name_ta=name_ta or None,
                    severity_level=severity,
                    is_healthy=is_healthy,
                    is_supported=is_supported,
                    description=description,
                    symptoms=symptoms,
                    causes=causes or None,
                    prevention_methods=prevention or None,
                )
                db.session.add(d)
                db.session.commit()
                log_admin_action("disease_created", "disease", d.id, f"Added disease {d.name}")
                flash(f"Disease '{d.name}' added.", "success")
            return redirect(url_for("admin_diseases"))

        crops = Crop.query.order_by(Crop.name.asc()).all()
        diseases = Disease.query.join(Crop).order_by(Crop.name.asc(), Disease.name.asc()).all()
        return render_template("admin_diseases.html", crops=crops, diseases=diseases)

    @app.route("/admin/diseases/<int:disease_id>/delete", methods=["POST"])
    @admin_required
    def admin_delete_disease(disease_id: int):
        d = db.get_or_404(Disease, disease_id)
        name = d.name
        db.session.delete(d)
        db.session.commit()
        log_admin_action("disease_deleted", "disease", disease_id, f"Deleted disease {name}")
        flash(f"Disease '{name}' deleted.", "info")
        return redirect(url_for("admin_diseases"))

    @app.route("/admin/treatments", methods=["GET", "POST"])
    @admin_required
    def admin_treatments():
        if request.method == "POST":
            disease_id = request.form.get("disease_id", type=int)
            disease = db.get_or_404(Disease, disease_id)
            tr = disease.treatment or DiseaseTreatment(disease_id=disease.id)
            tr.management_practices = request.form.get("management_practices", "").strip()
            tr.organic_treatment = request.form.get("organic_treatment", "").strip()
            tr.chemical_guidance = request.form.get("chemical_guidance", "").strip()
            tr.preventive_practices = request.form.get("preventive_practices", "").strip()
            tr.irrigation_care = request.form.get("irrigation_care", "").strip()
            tr.safety_note = request.form.get("safety_note", "").strip() or SAFETY_NOTE_EN
            tr.safety_note_ta = tr.safety_note_ta or SAFETY_NOTE_TA
            tr.reviewed_source = request.form.get("reviewed_source", "").strip() or None
            if not tr.id:
                db.session.add(tr)
            db.session.commit()
            log_admin_action("treatment_saved", "disease_treatment", tr.id, f"Saved treatment for {disease.name}")
            flash(f"Treatment guidance saved for '{disease.name}'.", "success")
            return redirect(url_for("admin_treatments"))

        diseases = Disease.query.join(Crop).order_by(Crop.name.asc(), Disease.name.asc()).all()
        return render_template("admin_treatments.html", diseases=diseases)

    @app.route("/admin/detections")
    @admin_required
    def admin_detections():
        records = DetectionHistory.query.order_by(DetectionHistory.detected_at.desc()).limit(250).all()
        return render_template("admin_detections.html", records=records)

    @app.route("/admin/detections/export")
    @admin_required
    def admin_export_detections():
        records = DetectionHistory.query.order_by(DetectionHistory.detected_at.desc()).all()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["ID", "Date (UTC)", "User", "Email", "Crop", "Predicted Disease", "Confidence (%)", "Healthy", "Low Confidence", "Unknown Image", "Model Version"]
        )
        for r in records:
            writer.writerow(
                [
                    r.id,
                    r.detected_at.strftime("%Y-%m-%d %H:%M:%S"),
                    r.user.full_name if r.user else "",
                    r.user.email if r.user else "",
                    r.crop.name if r.crop else "",
                    r.disease.name if r.disease else r.predicted_label,
                    f"{r.confidence_score:.2f}",
                    "Yes" if r.is_healthy else "No",
                    "Yes" if r.is_low_confidence else "No",
                    "Yes" if r.is_unknown_image else "No",
                    r.model_version or "",
                ]
            )
        log_admin_action("detections_exported", "detection_history", None, f"Exported {len(records)} detection records to CSV")
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=agroai_detections.csv"},
        )

    @app.route("/admin/feedback")
    @admin_required
    def admin_feedback():
        items = Feedback.query.order_by(Feedback.created_at.desc()).all()
        return render_template("admin_feedback.html", items=items)

    @app.route("/admin/logs")
    @admin_required
    def admin_logs():
        logs = AdminActivityLog.query.order_by(AdminActivityLog.created_at.desc()).limit(200).all()
        return render_template("admin_logs.html", logs=logs)

    # ------------------------------------------------------------------
    # JSON APIs
    # ------------------------------------------------------------------
    @app.route("/api/health")
    def api_health():
        return jsonify({"status": "ok", "db_backend": app.config.get("DB_BACKEND"), "model": predictor.get_status()["ready"]})

    @app.route("/api/model-status")
    def api_model_status():
        return jsonify(predictor.get_status())

    @app.route("/api/dashboard-stats")
    @login_required
    def api_dashboard_stats():
        uid = None if (g.current_user.is_admin and request.args.get("scope") == "all") else g.current_user.id
        return jsonify(build_analytics(user_id=uid))

    @app.route("/api/admin-stats")
    @admin_required
    def api_admin_stats():
        return jsonify(build_analytics(user_id=None))

    return app


app = create_app()

if __name__ == "__main__":
    import os

    debug_mode = os.getenv("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=debug_mode)
