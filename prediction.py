"""Real TensorFlow/Keras CNN inference engine for crop disease classification.

Important:
- Never fabricates or hardcodes predictions when the trained model file is absent.
- Validates uploaded image integrity, format, and size before preprocessing.
- Estimates whether an uploaded image resembles plant foliage and flags uncertain or
  potentially unsupported/non-leaf inputs using both confidence and entropy checks.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class ModelNotReadyError(RuntimeError):
    """Raised when the trained .keras model or class map is not available."""


class InvalidImageError(ValueError):
    """Raised when an uploaded file is not a valid supported leaf image."""


def format_class_label(raw_name: str) -> str:
    """Turn a PlantVillage folder name into a human-readable label."""
    cleaned = raw_name.replace("___", " — ").replace("__", " ").replace("_", " ")
    return " ".join(cleaned.split())


def assess_leaf_likeness(image_rgb: np.ndarray) -> float:
    """Heuristic foliage score in [0.0, 1.0] using HSV vegetation + lesion colors.

    Measures the proportion of pixels that fall within healthy green, yellow/chlorotic,
    or necrotic brown leaf hue/saturation bands. Used strictly as an auxiliary warning
    for obviously non-leaf images (screenshots, blank sheets, dark frames, etc.).
    """
    try:
        import cv2
    except ImportError:
        # Lightweight NumPy fallback if OpenCV is unavailable
        r, g, b = image_rgb[..., 0].astype(float), image_rgb[..., 1].astype(float), image_rgb[..., 2].astype(float)
        green_dom = (g > r * 0.92) & (g > b * 1.05) & (g > 35)
        yellow_dom = (r > 90) & (g > 85) & (b < np.minimum(r, g) * 0.78)
        brown_dom = (r > 55) & (g > 35) & (r > b * 1.25) & (r < 210)
        return float(np.clip(np.mean(green_dom | yellow_dom | brown_dom), 0.0, 1.0))

    resized = cv2.resize(image_rgb, (224, 224), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(resized, cv2.COLOR_RGB2HSV)

    # OpenCV Hue range: [0, 179], Sat/Val: [0, 255]
    # Green healthy foliage
    green_mask = cv2.inRange(hsv, np.array([25, 32, 30]), np.array([95, 255, 255]))
    # Yellow/chlorotic stressed foliage
    yellow_mask = cv2.inRange(hsv, np.array([15, 45, 50]), np.array([34, 255, 255]))
    # Brown/necrotic diseased spots (keep saturation moderate to avoid skin/gray bias)
    brown_mask = cv2.inRange(hsv, np.array([5, 45, 30]), np.array([20, 220, 185]))

    foliage_mask = cv2.bitwise_or(green_mask, cv2.bitwise_or(yellow_mask, brown_mask))
    ratio = float(np.count_nonzero(foliage_mask)) / float(foliage_mask.size)

    # Penalize completely flat solid-color images
    std_lum = float(np.std(cv2.cvtColor(resized, cv2.COLOR_RGB2GRAY)))
    if std_lum < 10.0:
        return 0.0
    return float(np.clip(ratio, 0.0, 1.0))


def validate_and_load_image(file_path: Path, allowed_extensions: set[str] | None = None) -> tuple[Any, int, int, str]:
    """Validate file integrity using Pillow and return (RGB PIL Image, width, height, mime)."""
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise RuntimeError("Pillow is required to validate uploaded images.") from exc

    if allowed_extensions and file_path.suffix.lower().lstrip(".") not in allowed_extensions:
        raise InvalidImageError("Unsupported file extension. Please upload a JPG, JPEG, or PNG image.")

    try:
        with Image.open(file_path) as probe:
            probe.verify()
        with Image.open(file_path) as img:
            fmt = (img.format or "").upper()
            if fmt not in {"JPEG", "PNG"}:
                raise InvalidImageError(f"Unsupported image format: {fmt or 'unknown'}. Allowed: JPG, JPEG, PNG.")
            rgb = img.convert("RGB")
            width, height = rgb.size
            if width < 32 or height < 32:
                raise InvalidImageError("Image resolution is too small (minimum 32x32 pixels).")
            mime = "image/jpeg" if fmt == "JPEG" else "image/png"
            return rgb, width, height, mime
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImageError("The uploaded file is corrupted or not a valid image.") from exc


class CropDiseasePredictor:
    """Lazy-loading wrapper around a trained Keras CNN model."""

    def __init__(
        self,
        model_path: Path,
        class_names_path: Path,
        metrics_path: Path | None = None,
        image_size: tuple[int, int] = (224, 224),
        low_confidence_threshold: float = 60.0,
        unknown_leaf_score_threshold: float = 0.18,
        high_entropy_threshold: float = 0.68,
    ) -> None:
        self.model_path = Path(model_path)
        self.class_names_path = Path(class_names_path)
        self.metrics_path = Path(metrics_path) if metrics_path else None
        self.image_size = image_size
        self.low_confidence_threshold = low_confidence_threshold
        self.unknown_leaf_score_threshold = unknown_leaf_score_threshold
        self.high_entropy_threshold = high_entropy_threshold

        self._model = None
        self._class_names: list[str] = []
        self._model_meta: dict[str, Any] = {}
        self._load_error: str | None = None

    def get_metrics(self) -> dict[str, Any] | None:
        if not self.metrics_path or not self.metrics_path.exists():
            return None
        try:
            return json.loads(self.metrics_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def get_status(self) -> dict[str, Any]:
        """Return honest readiness status of the trained CNN artifacts."""
        model_exists = self.model_path.exists()
        classes_exist = self.class_names_path.exists()
        metrics = self.get_metrics()
        tf_available = True
        try:
            import tensorflow  # noqa: F401
        except ImportError:
            tf_available = False

        ready = model_exists and classes_exist and tf_available and self._load_error is None
        reason = None
        if not model_exists:
            reason = f"Trained model not found at {self.model_path.name}. Run train_model.py first."
        elif not classes_exist:
            reason = f"Class map not found at {self.class_names_path.name}."
        elif not tf_available:
            reason = "TensorFlow/Keras is not installed in the active Python environment."
        elif self._load_error:
            reason = self._load_error

        return {
            "ready": ready,
            "loaded": self._model is not None,
            "model_exists": model_exists,
            "classes_exist": classes_exist,
            "tensorflow_available": tf_available,
            "model_path": str(self.model_path),
            "num_classes": len(self._class_names) if self._class_names else (metrics.get("num_classes") if metrics else 0),
            "architecture": metrics.get("architecture") if metrics else None,
            "metrics": metrics,
            "reason": reason,
        }

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        if not self.model_path.exists():
            raise ModelNotReadyError(
                f"Trained CNN model file not found at '{self.model_path}'. "
                "Please train the model using train_model.py before running predictions."
            )
        if not self.class_names_path.exists():
            raise ModelNotReadyError(
                f"Class index file not found at '{self.class_names_path}'. "
                "Re-run train_model.py to generate class_names.json."
            )
        try:
            import tensorflow as tf
        except ImportError as exc:
            self._load_error = "TensorFlow is not installed in this Python environment."
            raise ModelNotReadyError(self._load_error) from exc

        try:
            raw_classes = json.loads(self.class_names_path.read_text(encoding="utf-8"))
            if isinstance(raw_classes, dict):
                self._class_names = [raw_classes[str(i)] for i in range(len(raw_classes))]
            else:
                self._class_names = list(raw_classes)

            metrics = self.get_metrics()
            self._model_meta = metrics or {}
            self._model = tf.keras.models.load_model(str(self.model_path), compile=False)
            self._load_error = None
            logger.info("Loaded Keras model from %s (%d classes)", self.model_path, len(self._class_names))
        except Exception as exc:
            self._load_error = f"Failed to load CNN model: {exc}"
            logger.exception("Failed to load model")
            raise ModelNotReadyError(self._load_error) from exc

    def _preprocess(self, pil_rgb: Any) -> np.ndarray:
        """Resize to 224x224 and normalize according to the saved model metadata."""
        resized = pil_rgb.resize(self.image_size)
        arr = np.asarray(resized, dtype=np.float32)

        # Models built by train_model.py embed rescaling/normalization layers inside the graph.
        # Only scale externally if model metadata explicitly sets external_rescale=true.
        if self._model_meta.get("external_rescale", False):
            arr = arr / 255.0
        return np.expand_dims(arr, axis=0)

    def predict(self, image_path: Path, allowed_extensions: set[str] | None = None, top_k: int = 5) -> dict[str, Any]:
        """Validate, preprocess, run CNN inference, and flag uncertain/unknown inputs."""
        pil_rgb, width, height, mime_type = validate_and_load_image(image_path, allowed_extensions)
        leaf_score = assess_leaf_likeness(np.asarray(pil_rgb, dtype=np.uint8))

        self._ensure_loaded()

        batch = self._preprocess(pil_rgb)
        raw_preds = np.asarray(self._model.predict(batch, verbose=0)[0], dtype=np.float64)

        # Apply softmax only if outputs are not already valid probabilities
        if np.any(raw_preds < 0) or abs(float(np.sum(raw_preds)) - 1.0) > 1e-2:
            shifted = raw_preds - np.max(raw_preds)
            exp_vals = np.exp(shifted)
            probs = exp_vals / np.sum(exp_vals)
        else:
            probs = raw_preds / np.maximum(np.sum(raw_preds), 1e-12)

        num_classes = len(self._class_names)
        if probs.shape[0] != num_classes:
            raise ModelNotReadyError(
                f"Model output size ({probs.shape[0]}) does not match class_names.json ({num_classes})."
            )

        sorted_idx = np.argsort(probs)[::-1]
        best_idx = int(sorted_idx[0])
        best_class = self._class_names[best_idx]
        best_conf = round(float(probs[best_idx]) * 100.0, 2)

        # Normalized Shannon entropy in [0, 1]
        eps = 1e-12
        entropy = -float(np.sum(probs * np.log(np.clip(probs, eps, 1.0))))
        max_entropy = math.log(max(num_classes, 2))
        norm_entropy = entropy / max_entropy if max_entropy > 0 else 0.0

        top_predictions = [
            {
                "class_name": self._class_names[int(i)],
                "label": format_class_label(self._class_names[int(i)]),
                "confidence": round(float(probs[int(i)]) * 100.0, 2),
            }
            for i in sorted_idx[: min(top_k, num_classes)]
        ]

        is_unknown = leaf_score < self.unknown_leaf_score_threshold
        is_low_conf = (best_conf < self.low_confidence_threshold) or (norm_entropy > self.high_entropy_threshold)
        is_healthy = "healthy" in best_class.lower()

        warnings: list[str] = []
        if is_unknown:
            warnings.append(
                "This image has very low plant-foliage characteristics and may not be a supported "
                "crop leaf. Please upload a clear, close-up photograph of a Tomato, Potato, or Bell Pepper leaf."
            )
        if is_low_conf:
            warnings.append(
                f"Low prediction confidence ({best_conf:.1f}%). Treat this result as uncertain and "
                "retake the photo in bright natural daylight or consult an agricultural expert."
            )

        return {
            "predicted_class": best_class,
            "predicted_label": format_class_label(best_class),
            "confidence": best_conf,
            "is_healthy": is_healthy,
            "is_low_confidence": is_low_conf,
            "is_unknown_image": is_unknown,
            "leaf_score": round(leaf_score, 3),
            "normalized_entropy": round(norm_entropy, 3),
            "top_predictions": top_predictions,
            "model_version": self._model_meta.get("model_version", self.model_path.name),
            "image_width": width,
            "image_height": height,
            "mime_type": mime_type,
            "warnings": warnings,
        }
