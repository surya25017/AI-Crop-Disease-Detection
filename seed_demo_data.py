"""Populate (or clear) clearly labeled DEMO sample data for AgroAI dashboards & analytics.

This script DOES NOT train a CNN model and DOES NOT fabricate model/metrics.json.
Every seeded detection is explicitly tagged with model_version='demo-sample-data'
and a note stating it is sample demonstration data so users can test charts,
history filters, side-by-side comparison, outbreak alerts, feedback, and PDF export.

Usage:
    python seed_demo_data.py           # Idempotently seed demo data
    python seed_demo_data.py --clear   # Remove ONLY demo sample data
"""

from __future__ import annotations

import argparse
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from app import app as flask_app
from models import (
    AdminActivityLog,
    Disease,
    DetectionHistory,
    Feedback,
    UploadedImage,
    User,
    db,
    utcnow,
)

DEMO_MODEL_TAG = "demo-sample-data"
DEMO_FARMERS = [
    {
        "full_name": "Priya Sundaram",
        "email": "priya.demo@agroai.com",
        "phone": "+91-9443001001",
        "location": "Salem, Tamil Nadu",
        "preferred_language": "ta",
    },
    {
        "full_name": "Arun Prakash",
        "email": "arun.demo@agroai.com",
        "phone": "+91-9443001002",
        "location": "Madurai, Tamil Nadu",
        "preferred_language": "en",
    },
    {
        "full_name": "Meenakshi Selvam",
        "email": "meena.demo@agroai.com",
        "phone": "+91-9443001003",
        "location": "Coimbatore, Tamil Nadu",
        "preferred_language": "en",
    },
]

# (owner_email, class_name, confidence, days_ago, leaf_score, is_low_conf, is_unknown, note)
DEMO_DETECTIONS = [
    # --- Recent 14 days (includes Late Blight outbreak cluster!) ---
    ("farmer@agroai.com", "Tomato_Late_blight", 91.4, 1, 0.84, False, False, "Lower leaf from Plot B after morning rain"),
    ("priya.demo@agroai.com", "Tomato_Late_blight", 88.7, 3, 0.81, False, False, "Irregular dark patches near leaf tip"),
    ("arun.demo@agroai.com", "Tomato_Late_blight", 85.2, 6, 0.79, False, False, "Cool foggy morning canopy inspection"),
    ("farmer@agroai.com", "Tomato_healthy", 95.6, 2, 0.93, False, False, "Upper canopy control sample, Plot A"),
    ("farmer@agroai.com", "Tomato_Early_blight", 86.3, 5, 0.86, False, False, "Concentric ring spot on older leaf"),
    ("meena.demo@agroai.com", "Pepper__bell___Bacterial_spot", 82.9, 8, 0.80, False, False, "Polyhouse row 3 check"),
    ("farmer@agroai.com", "Potato___Late_blight", 52.4, 10, 0.74, True, False, "Taken in low evening light; retake recommended"),
    ("farmer@agroai.com", "Tomato_healthy", 38.6, 12, 0.06, True, True, "Blurred non-leaf background frame test"),
    # --- 1 to 2 months ago ---
    ("farmer@agroai.com", "Potato___Early_blight", 89.1, 22, 0.85, False, False, "Ridge 4 older leaflet check"),
    ("priya.demo@agroai.com", "Tomato_Septoria_leaf_spot", 84.5, 29, 0.82, False, False, "Small gray-center spots along margin"),
    ("arun.demo@agroai.com", "Pepper__bell___healthy", 94.2, 34, 0.92, False, False, "Routine weekly green-house scout"),
    ("farmer@agroai.com", "Tomato_Leaf_Mold", 87.8, 41, 0.83, False, False, "High humidity greenhouse row 2"),
    ("meena.demo@agroai.com", "Potato___healthy", 93.1, 47, 0.91, False, False, "Healthy post-hilling inspection"),
    ("farmer@agroai.com", "Tomato__Tomato_YellowLeaf__Curl_Virus", 90.3, 52, 0.76, False, False, "Young terminal shoots curling upward"),
    # --- 3 to 5 months ago ---
    ("priya.demo@agroai.com", "Tomato_Bacterial_spot", 83.4, 68, 0.80, False, False, "After heavy shower splashing soil"),
    ("arun.demo@agroai.com", "Tomato_Spider_mites_Two_spotted_spider_mite", 79.6, 75, 0.77, False, False, "Fine webbing noticed in hot dry week"),
    ("farmer@agroai.com", "Tomato_healthy", 96.1, 82, 0.94, False, False, "Mid-season baseline leaf scan"),
    ("meena.demo@agroai.com", "Tomato__Target_Spot", 81.2, 95, 0.81, False, False, "Lower leaf brown rings observed"),
    ("farmer@agroai.com", "Potato___Early_blight", 54.8, 108, 0.73, True, False, "Early faint lesion, uncertain scan"),
    ("arun.demo@agroai.com", "Tomato__Tomato_mosaic_virus", 88.0, 121, 0.82, False, False, "Light and dark green mottled leaf"),
    ("farmer@agroai.com", "Pepper__bell___healthy", 92.7, 134, 0.91, False, False, "Transplant vigor check"),
    ("priya.demo@agroai.com", "Tomato_healthy", 95.0, 146, 0.93, False, False, "Post-pruning healthy sample"),
    ("farmer@agroai.com", "Potato___Late_blight", 86.9, 158, 0.79, False, False, "Cool spell monitoring alert"),
    ("meena.demo@agroai.com", "Pepper__bell___Bacterial_spot", 80.5, 165, 0.80, False, False, "End-of-season field audit"),
]


def _draw_stylized_leaf(out_path: Path, class_name: str, seed: int, is_unknown: bool = False) -> None:
    """Create a clean, realistic-looking stylized leaf PNG thumbnail for demo records."""
    rng = random.Random(seed)
    size = 320
    if is_unknown:
        # Neutral slate geometric non-leaf pattern
        img = Image.new("RGB", (size, size), (125, 132, 140))
        draw = ImageDraw.Draw(img)
        for _ in range(18):
            x0, y0 = rng.randint(0, size - 40), rng.randint(0, size - 40)
            w, h = rng.randint(24, 90), rng.randint(24, 90)
            shade = rng.randint(95, 160)
            draw.rectangle([x0, y0, x0 + w, y0 + h], fill=(shade, shade + 2, shade + 5))
        img = img.filter(ImageFilter.GaussianBlur(1.2))
        img.save(out_path, "PNG")
        return

    # Soft natural backdrop
    bg_tone = rng.randint(226, 240)
    img = Image.new("RGB", (size, size), (bg_tone, bg_tone + 4, bg_tone - 2))
    draw = ImageDraw.Draw(img)

    # Leaf silhouette polygon (subtle variation by crop/seed)
    cx, cy = size // 2, size // 2 + 8
    rx = 92 if "Potato" in class_name else 84 if "Pepper" in class_name else 78
    ry = 112 if "Pepper" in class_name else 118
    pts = []
    for deg in range(0, 360, 10):
        rad = math.radians(deg)
        pinch = 1.0 - 0.34 * max(0.0, -math.sin(rad)) ** 1.4  # tapered tip
        wave = 1.0 + (0.045 * math.sin(rad * 7) if "Tomato" in class_name else 0.0)
        x = cx + math.cos(rad) * rx * pinch * wave
        y = cy + math.sin(rad) * ry * wave
        pts.append((x, y))

    # Base foliage color by condition
    lower = class_name.lower()
    if "healthy" in lower:
        base_rgb = (44, 138, 62)
        vein_rgb = (102, 184, 108)
    elif "yellowleaf" in lower or "curl" in lower:
        base_rgb = (158, 168, 44)
        vein_rgb = (210, 212, 102)
    elif "mosaic" in lower:
        base_rgb = (78, 146, 56)
        vein_rgb = (152, 198, 92)
    else:
        base_rgb = (68, 134, 54)
        vein_rgb = (128, 178, 102)

    # Stem + shadow
    shadow_pts = [(x + 5, y + 7) for x, y in pts]
    draw.polygon(shadow_pts, fill=(195, 206, 192))
    draw.line([(cx, cy + ry - 12), (cx + 4, cy + ry + 30)], fill=(70, 102, 48), width=7)
    draw.polygon(pts, fill=base_rgb, outline=(36, 90, 40))

    # Midrib and lateral veins
    draw.line([(cx, cy - ry + 18), (cx, cy + ry - 8)], fill=vein_rgb, width=4)
    for dy in (-65, -32, 0, 32, 65):
        span = 52 - abs(dy) * 0.45
        draw.line([(cx, cy + dy), (cx - span, cy + dy - 18)], fill=vein_rgb, width=2)
        draw.line([(cx, cy + dy), (cx + span, cy + dy - 18)], fill=vein_rgb, width=2)

    # Disease-specific visual indicators
    if "early_blight" in lower or "target_spot" in lower:
        for _ in range(5):
            sx, sy = cx + rng.randint(-42, 42), cy + rng.randint(-55, 55)
            r = rng.randint(12, 22)
            draw.ellipse([sx - r - 4, sy - r - 4, sx + r + 4, sy + r + 4], fill=(182, 168, 52))
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(96, 58, 32))
            draw.ellipse([sx - r // 2, sy - r // 2, sx + r // 2, sy + r // 2], fill=(64, 38, 20))
    elif "late_blight" in lower:
        for _ in range(4):
            sx, sy = cx + rng.randint(-48, 38), cy + rng.randint(-60, 45)
            rx_b, ry_b = rng.randint(18, 32), rng.randint(14, 28)
            draw.ellipse([sx - rx_b, sy - ry_b, sx + rx_b, sy + ry_b], fill=(74, 62, 42))
            draw.ellipse([sx - rx_b + 6, sy - ry_b + 5, sx + rx_b - 6, sy + ry_b - 5], fill=(44, 38, 30))
    elif "bacterial_spot" in lower or "septoria" in lower:
        for _ in range(18):
            sx, sy = cx + rng.randint(-45, 45), cy + rng.randint(-65, 65)
            r = rng.randint(4, 9)
            draw.ellipse([sx - r - 2, sy - r - 2, sx + r + 2, sy + r + 2], fill=(188, 178, 62))
            fill_c = (182, 178, 165) if "septoria" in lower else (68, 42, 28)
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=fill_c, outline=(52, 34, 22))
    elif "leaf_mold" in lower:
        for _ in range(6):
            sx, sy = cx + rng.randint(-42, 42), cy + rng.randint(-55, 55)
            r = rng.randint(10, 18)
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(192, 184, 72))
    elif "spider_mites" in lower:
        for _ in range(90):
            sx, sy = cx + rng.randint(-48, 48), cy + rng.randint(-70, 70)
            draw.ellipse([sx - 1, sy - 1, sx + 1, sy + 1], fill=(224, 212, 118))
    elif "mosaic" in lower:
        for _ in range(12):
            sx, sy = cx + rng.randint(-40, 40), cy + rng.randint(-60, 60)
            r = rng.randint(8, 18)
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(142, 188, 72))
    elif "yellowleaf" in lower:
        for _ in range(7):
            sx, sy = cx + rng.randint(-38, 38), cy + rng.randint(-58, 58)
            r = rng.randint(10, 20)
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(214, 198, 56))

    img = img.filter(ImageFilter.SMOOTH)
    img.save(out_path, "PNG")


def _top_preds_for(disease: Disease, all_diseases: list[Disease], top_conf: float, seed: int) -> list[dict]:
    rng = random.Random(seed)
    same_crop = [d for d in all_diseases if d.crop_id == disease.crop_id and d.id != disease.id]
    others = [d for d in all_diseases if d.crop_id != disease.crop_id]
    candidates = same_crop[:3] + rng.sample(others, min(1, len(others)))
    rem = max(0.0, 100.0 - top_conf)
    shares = [0.55, 0.25, 0.12, 0.08]
    preds = [{"class_name": disease.model_class_name, "label": disease.name, "confidence": round(top_conf, 2)}]
    for d, sh in zip(candidates, shares):
        preds.append({"class_name": d.model_class_name, "label": d.name, "confidence": round(rem * sh, 2)})
    return preds


def clear_demo_data(app) -> None:
    with app.app_context():
        uploads_dir = Path(app.static_folder) / "uploads"
        demo_dets = DetectionHistory.query.filter_by(model_version=DEMO_MODEL_TAG).all()
        removed_imgs = 0
        for det in demo_dets:
            img = det.image
            if img and img.stored_filename.startswith("demo_"):
                (uploads_dir / img.stored_filename).unlink(missing_ok=True)
                removed_imgs += 1
            if det.report_pdf_path:
                Path(det.report_pdf_path).unlink(missing_ok=True)
            db.session.delete(det)
            if img:
                db.session.delete(img)

        removed_logs = AdminActivityLog.query.filter(AdminActivityLog.details.like("%[DEMO]%")).delete(
            synchronize_session=False
        )
        demo_emails = [u["email"] for u in DEMO_FARMERS]
        removed_users = User.query.filter(User.email.in_(demo_emails)).delete(synchronize_session=False)
        db.session.commit()
        print(
            f"Cleared demo data: {len(demo_dets)} detections, {removed_imgs} images, "
            f"{removed_logs} logs, {removed_users} demo farmers."
        )


def seed_demo_data(app) -> None:
    with app.app_context():
        if DetectionHistory.query.filter_by(model_version=DEMO_MODEL_TAG).count() > 0:
            print("Demo sample data already exists. Use --clear first if you want to regenerate it.")
            return

        uploads_dir = Path(app.static_folder) / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)

        # 1. Seed extra demo farmers
        user_map: dict[str, User] = {u.email: u for u in User.query.all()}
        for spec in DEMO_FARMERS:
            if spec["email"] not in user_map:
                u = User(**spec, role="farmer", is_active=True)
                u.set_password("Farmer@123")
                db.session.add(u)
                db.session.flush()
                user_map[u.email] = u
        db.session.commit()

        # 2. Load diseases
        all_diseases = Disease.query.all()
        disease_map = {d.model_class_name: d for d in all_diseases if d.model_class_name}
        now = utcnow()
        created_detections: list[DetectionHistory] = []

        # 3. Create 24 sample detection records + leaf PNGs
        for idx, (email, cls_name, conf, days_ago, leaf_score, low_conf, unknown, note) in enumerate(
            DEMO_DETECTIONS, start=1
        ):
            user = user_map.get(email) or user_map.get("farmer@agroai.com")
            disease = disease_map.get(cls_name)
            if not user or not disease:
                continue

            filename = f"demo_{idx:02d}_{cls_name.lower()}.png"
            out_path = uploads_dir / filename
            _draw_stylized_leaf(out_path, cls_name, seed=1000 + idx, is_unknown=unknown)

            detected_at = now - timedelta(days=days_ago, hours=(idx * 3) % 18)
            img_rec = UploadedImage(
                user_id=user.id,
                original_filename=f"sample_{cls_name.lower()}.png",
                stored_filename=filename,
                file_path=f"uploads/{filename}",
                mime_type="image/png",
                file_size_bytes=out_path.stat().st_size,
                width=320,
                height=320,
                created_at=detected_at,
            )
            db.session.add(img_rec)
            db.session.flush()

            det = DetectionHistory(
                user_id=user.id,
                image_id=img_rec.id,
                crop_id=None if unknown else disease.crop_id,
                disease_id=None if unknown else disease.id,
                predicted_class="UNKNOWN_SAMPLE" if unknown else disease.model_class_name,
                predicted_label="Unknown / Non-Leaf Sample" if unknown else disease.name,
                confidence_score=conf,
                is_healthy=False if unknown else disease.is_healthy,
                is_low_confidence=low_conf,
                is_unknown_image=unknown,
                leaf_score=leaf_score,
                model_version=DEMO_MODEL_TAG,
                notes=f"[DEMO SAMPLE — not a live CNN inference] {note}",
                detected_at=detected_at,
            )
            det.set_top_predictions(_top_preds_for(disease, all_diseases, conf, seed=2000 + idx))
            db.session.add(det)
            db.session.flush()
            created_detections.append(det)

        # 4. Seed farmer feedback entries
        feedback_samples = [
            (0, 5, True, "", "Early late-blight warning helped us remove affected plants promptly."),
            (1, 5, True, "", "Tamil treatment instructions were very easy to follow."),
            (4, 4, True, "", "Matches the concentric ring spots described by our local officer."),
            (5, 4, True, "", "Switching to drip irrigation reduced further leaf wetness."),
            (6, 3, False, "Potato Early blight", "Evening photo was dim; guidance correctly asked for a retake."),
            (8, 5, True, "", "PDF report was useful to share with our extension office."),
            (11, 4, True, "", "Improving greenhouse ventilation slowed the leaf mold spread."),
            (13, 5, True, "", "Clear warning that viral infections cannot be cured with fungicides."),
        ]
        for det_idx, rating, helpful, note_text, comment in feedback_samples:
            if det_idx < len(created_detections):
                det = created_detections[det_idx]
                db.session.add(
                    Feedback(
                        user_id=det.user_id,
                        detection_id=det.id,
                        rating=rating,
                        was_helpful=helpful,
                        actual_disease_note=note_text or None,
                        comment=comment,
                        created_at=det.detected_at + timedelta(hours=2),
                    )
                )

        # 5. Seed admin activity logs
        admin = User.query.filter_by(role="admin").first()
        if admin:
            log_entries = [
                ("knowledge_base_verified", "disease", 1, "[DEMO] Verified 15 PlantVillage-aligned bilingual disease classes", 18),
                ("treatment_reviewed", "disease_treatment", 4, "[DEMO] Reviewed Late Blight non-dosage IPM guidance", 14),
                ("user_checked", "user", user_map["priya.demo@agroai.com"].id, "[DEMO] Confirmed farmer account active for Salem district", 9),
                ("crop_metadata_updated", "crop", 1, "[DEMO] Updated Tamil crop descriptions for Tomato", 6),
                ("detections_exported", "detection_history", None, "[DEMO] Exported regional disease trend CSV for review", 3),
                ("outbreak_reviewed", "detection_history", None, "[DEMO] Reviewed recent Tomato Late Blight cluster (3 scans)", 1),
            ]
            for action, target_type, target_id, details, d_ago in log_entries:
                db.session.add(
                    AdminActivityLog(
                        admin_id=admin.id,
                        action=action,
                        target_type=target_type,
                        target_id=target_id,
                        details=details,
                        ip_address="127.0.0.1",
                        created_at=now - timedelta(days=d_ago),
                    )
                )

        db.session.commit()
        print(
            f"Seeded demo data: {len(DEMO_FARMERS)} extra farmers, {len(created_detections)} detections "
            f"(with leaf PNGs), {len(feedback_samples)} feedback items, and admin activity logs."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or clear clearly labeled AgroAI demo data")
    parser.add_argument("--clear", action="store_true", help="Remove only demo sample data")
    args = parser.parse_args()

    if args.clear:
        clear_demo_data(flask_app)
    else:
        seed_demo_data(flask_app)


if __name__ == "__main__":
    main()
