"""Automated tests covering authentication, database schema, i18n, CRUD, PDF reports, and honest model readiness."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["DB_BACKEND"] = "sqlite"
os.environ["ALLOW_SQLITE_FALLBACK"] = "true"

from config import Config
from models import Crop, DetectionHistory, Disease, Feedback, UploadedImage, User, db


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    DB_BACKEND = "sqlite"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    ALLOW_SQLITE_FALLBACK = False
    MODEL_PATH = ROOT / "model" / "_nonexistent_test_model.keras"
    CLASS_NAMES_PATH = ROOT / "model" / "_nonexistent_classes.json"


@pytest.fixture()
def client(tmp_path):
    from app import create_app

    TestConfig.UPLOAD_FOLDER = tmp_path / "uploads"
    TestConfig.REPORT_FOLDER = tmp_path / "reports"
    app = create_app(TestConfig)
    with app.app_context():
        yield app.test_client()


def test_public_pages_render(client):
    for route in ["/", "/diseases", "/treatments", "/login", "/register", "/api/health", "/api/model-status"]:
        resp = client.get(route)
        assert resp.status_code == 200, f"Route {route} failed with {resp.status_code}"


def test_seed_data_and_model_honesty(client):
    with client.application.app_context():
        assert Crop.query.count() == 3
        assert Disease.query.count() == 15
        assert User.query.filter_by(role="admin").count() == 1
        assert User.query.filter_by(role="farmer").count() == 1

    status = client.get("/api/model-status").get_json()
    assert status["ready"] is False
    assert status["model_exists"] is False


def test_auth_and_role_guards(client):
    # Farmer dashboard requires login
    assert client.get("/dashboard").status_code == 302
    assert client.get("/admin").status_code == 302

    # Register new farmer
    resp = client.post(
        "/register",
        data={
            "full_name": "Priya Devi",
            "email": "priya@example.com",
            "phone": "9876543210",
            "location": "Salem, TN",
            "preferred_language": "ta",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Priya Devi" in resp.data

    # Farmer cannot access admin panel
    assert client.get("/admin").status_code == 403

    # Language toggle works
    assert client.get("/set-language/ta").status_code == 302
    assert client.get("/set-language/en").status_code == 302

    # Logout and sign in as admin
    client.post("/logout")
    resp_admin = client.post(
        "/login",
        data={"email": TestConfig.ADMIN_EMAIL, "password": TestConfig.ADMIN_PASSWORD},
        follow_redirects=True,
    )
    assert resp_admin.status_code == 200
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/users").status_code == 200
    assert client.get("/admin/crops").status_code == 200
    assert client.get("/admin/diseases").status_code == 200
    assert client.get("/admin/treatments").status_code == 200
    assert client.get("/admin/detections").status_code == 200
    assert client.get("/admin/feedback").status_code == 200
    assert client.get("/admin/logs").status_code == 200
    assert client.get("/admin/detections/export").status_code == 200


def test_admin_crop_crud_and_logs(client):
    client.post("/login", data={"email": TestConfig.ADMIN_EMAIL, "password": TestConfig.ADMIN_PASSWORD})
    resp = client.post(
        "/admin/crops",
        data={"name": "Chilli", "name_ta": "மிளகாய்", "scientific_name": "Capsicum frutescens", "season": "Kharif"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Chilli" in resp.data
    with client.application.app_context():
        assert Crop.query.filter_by(name="Chilli").first() is not None


def test_detect_rejects_missing_model_honestly(client):
    client.post("/login", data={"email": TestConfig.DEMO_FARMER_EMAIL, "password": TestConfig.DEMO_FARMER_PASSWORD})
    # Fake tiny PNG bytes
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00 \x00\x00\x00 \x08\x02\x00\x00\x00\xfc\x18\xed\xa3"
        b"\x00\x00\x00\x0cIDATx\x9cc\x64\xf8\xcf\x80\x0f\x00\x00\xc3\x00\x64\x5f\x3e\x21\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    resp = client.post(
        "/detect",
        data={"leaf_image": (io.BytesIO(png_bytes), "leaf.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with client.application.app_context():
        # Must NOT create fake detection records when model is missing
        assert DetectionHistory.query.count() == 0


def test_pdf_report_generation_and_history_views(client):
    from PIL import Image
    from prediction import assess_leaf_likeness
    import numpy as np

    # Verify foliage heuristic separates green leaf-like image vs solid gray image
    green_img = np.zeros((224, 224, 3), dtype=np.uint8)
    green_img[..., 1] = 155
    green_img[40:180, 40:180, 0] = 45
    green_img[80:140, 80:140, 1] = 200
    gray_img = np.full((224, 224, 3), 120, dtype=np.uint8)
    assert assess_leaf_likeness(green_img) > 0.5
    assert assess_leaf_likeness(gray_img) == 0.0

    # Sign in as farmer
    client.post("/login", data={"email": TestConfig.DEMO_FARMER_EMAIL, "password": TestConfig.DEMO_FARMER_PASSWORD})

    # Seed a realistic saved detection record solely to test report view, PDF generation, feedback, & history filters
    with client.application.app_context():
        farmer = User.query.filter_by(email=TestConfig.DEMO_FARMER_EMAIL).first()
        disease = Disease.query.filter_by(model_class_name="Tomato_Early_blight").first()
        uploads_dir = Path(client.application.static_folder) / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        temp_img = uploads_dir / "_pytest_sample_leaf.png"
        Image.fromarray(green_img).save(temp_img)
        try:
            img_rec = UploadedImage(
                user_id=farmer.id,
                original_filename="sample_tomato.png",
                stored_filename="_pytest_sample_leaf.png",
                file_path="uploads/_pytest_sample_leaf.png",
                mime_type="image/png",
                file_size_bytes=temp_img.stat().st_size,
                width=224,
                height=224,
            )
            db.session.add(img_rec)
            db.session.flush()
            det = DetectionHistory(
                user_id=farmer.id,
                image_id=img_rec.id,
                crop_id=disease.crop_id,
                disease_id=disease.id,
                predicted_class=disease.model_class_name,
                predicted_label="Tomato Early blight",
                confidence_score=87.4,
                is_healthy=False,
                is_low_confidence=False,
                is_unknown_image=False,
                leaf_score=0.92,
                model_version="pytest-fixture",
            )
            det.set_top_predictions([
                {"class_name": "Tomato_Early_blight", "label": "Tomato Early blight", "confidence": 87.4},
                {"class_name": "Tomato_Late_blight", "label": "Tomato Late blight", "confidence": 8.1},
            ])
            db.session.add(det)
            db.session.commit()
            det_id = det.id

            # Exercise result, history, disease detail, treatment, feedback, report preview, and PDF download
            assert client.get(f"/result/{det_id}").status_code == 200
            assert client.get(f"/disease/{disease.id}").status_code == 200
            assert client.get(f"/treatment/{disease.id}").status_code == 200
            assert client.get("/history?status=infected").status_code == 200
            assert client.get("/dashboard").status_code == 200
            assert client.get("/api/dashboard-stats").get_json()["total"] == 1
            assert client.get(f"/report/{det_id}").status_code == 200

            pdf_resp = client.get(f"/report/{det_id}/pdf")
            assert pdf_resp.status_code == 200
            assert pdf_resp.mimetype == "application/pdf"
            assert pdf_resp.data.startswith(b"%PDF")

            fb_resp = client.post(
                f"/feedback/{det_id}",
                data={"rating": 5, "was_helpful": "yes", "comment": "Very clear guidance"},
                follow_redirects=True,
            )
            assert fb_resp.status_code == 200
            assert Feedback.query.filter_by(detection_id=det_id).count() == 1

            # Tamil language page check
            client.get("/set-language/ta")
            ta_resp = client.get(f"/result/{det_id}")
            assert ta_resp.status_code == 200
            assert "தக்காளி".encode("utf-8") in ta_resp.data
        finally:
            temp_img.unlink(missing_ok=True)

