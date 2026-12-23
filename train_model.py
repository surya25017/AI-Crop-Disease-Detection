"""Train and evaluate the AgroAI Crop Disease Detection CNN model.

Workflow:
1. Scans organized PlantVillage-style directory: data/raw/<class_name>/*.jpg
2. Performs stratified train (70%), validation (15%), and test (15%) split
3. Resizes images to 224x224 RGB and applies on-the-fly data augmentation
4. Builds either:
   - MobileNetV2 transfer-learning CNN (`--arch mobilenetv2`, default, fast & accurate)
   - Custom from-scratch CNN (`--arch custom_cnn`)
5. Trains with class weights, EarlyStopping, ReduceLROnPlateau, ModelCheckpoint
6. Evaluates on held-out test set: accuracy, precision, recall, F1-score, confusion matrix
7. Saves:
   - model/crop_disease_model.keras
   - model/class_names.json
   - model/metrics.json
   - static/images/confusion_matrix.png
   - static/images/training_curves.png

Usage:
    python train_model.py --data_dir data/raw --arch mobilenetv2 --epochs 15 --batch_size 32
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_class_weight

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
IMG_SIZE = (224, 224)


def collect_dataset(data_dir: Path, max_per_class: int | None = None) -> tuple[list[str], list[int], list[str]]:
    """Collect image paths and integer labels from class subdirectories."""
    if not data_dir.exists():
        raise FileNotFoundError(
            f"Dataset directory not found: {data_dir}\n"
            "Download PlantVillage (e.g. from Kaggle: 'emmarex/plantdisease' or 'abdallahalidev/plantvillage-dataset') "
            "and place the class folders inside data/raw/."
        )

    class_dirs = sorted([p for p in data_dir.iterdir() if p.is_dir()])
    if len(class_dirs) < 2:
        raise ValueError(f"Expected at least 2 class folders in {data_dir}, found {len(class_dirs)}.")

    paths: list[str] = []
    labels: list[int] = []
    class_names: list[str] = []

    for idx, cdir in enumerate(class_dirs):
        files = sorted([p for p in cdir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS])
        if not files:
            print(f"[WARN] Skipping empty class folder: {cdir.name}")
            continue
        if max_per_class and len(files) > max_per_class:
            rng = np.random.default_rng(42)
            sel = rng.choice(len(files), size=max_per_class, replace=False)
            files = [files[i] for i in sorted(sel)]
        label_idx = len(class_names)
        class_names.append(cdir.name)
        for f in files:
            paths.append(str(f))
            labels.append(label_idx)

    print(f"Found {len(paths)} images across {len(class_names)} classes.")
    return paths, labels, class_names


def build_tf_dataset(
    paths: list[str],
    labels: list[int],
    batch_size: int,
    training: bool = False,
):
    import tensorflow as tf

    def _load(path, label):
        raw = tf.io.read_file(path)
        img = tf.image.decode_image(raw, channels=3, expand_animations=False)
        img.set_shape([None, None, 3])
        img = tf.image.resize(img, IMG_SIZE)
        img = tf.cast(img, tf.float32)  # [0, 255]; preprocessing lives inside model graph
        return img, label

    ds = tf.data.Dataset.from_tensor_slices((paths, labels))
    if training:
        ds = ds.shuffle(buffer_size=min(len(paths), 4096), seed=42, reshuffle_each_iteration=True)
    ds = ds.map(_load, num_parallel_calls=tf.data.AUTOTUNE)
    ds = ds.batch(batch_size).prefetch(tf.data.AUTOTUNE)
    return ds


def build_augmentation_layer():
    import tensorflow as tf

    return tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal_and_vertical"),
            tf.keras.layers.RandomRotation(0.15),
            tf.keras.layers.RandomZoom(0.15),
            tf.keras.layers.RandomContrast(0.12),
            tf.keras.layers.RandomBrightness(0.10),
        ],
        name="data_augmentation",
    )


def build_model(arch: str, num_classes: int, fine_tune_layers: int = 30):
    import tensorflow as tf

    inputs = tf.keras.Input(shape=(IMG_SIZE[0], IMG_SIZE[1], 3), name="leaf_image")
    aug = build_augmentation_layer()(inputs)

    if arch == "mobilenetv2":
        # MobileNetV2 expects [-1, 1] scaled input
        x = tf.keras.layers.Rescaling(scale=1.0 / 127.5, offset=-1.0, name="mobilenet_rescale")(aug)
        base = tf.keras.applications.MobileNetV2(
            input_shape=(IMG_SIZE[0], IMG_SIZE[1], 3),
            include_top=False,
            weights="imagenet",
        )
        base.trainable = True
        for layer in base.layers[:-fine_tune_layers]:
            layer.trainable = False
        x = base(x, training=False)
        x = tf.keras.layers.GlobalAveragePooling2D()(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.Dropout(0.35)(x)
        x = tf.keras.layers.Dense(256, activation="relu")(x)
        x = tf.keras.layers.Dropout(0.25)(x)
        outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="predictions")(x)
        model = tf.keras.Model(inputs, outputs, name="agroai_mobilenetv2_cnn")
        lr = 3e-4
    elif arch == "custom_cnn":
        x = tf.keras.layers.Rescaling(scale=1.0 / 255.0, name="rescale_0_1")(aug)
        for filters in (32, 64, 128, 256):
            x = tf.keras.layers.Conv2D(filters, 3, padding="same", use_bias=False)(x)
            x = tf.keras.layers.BatchNormalization()(x)
            x = tf.keras.layers.Activation("relu")(x)
            x = tf.keras.layers.Conv2D(filters, 3, padding="same", use_bias=False)(x)
            x = tf.keras.layers.BatchNormalization()(x)
            x = tf.keras.layers.Activation("relu")(x)
            x = tf.keras.layers.MaxPooling2D()(x)
            x = tf.keras.layers.Dropout(0.2)(x)
        x = tf.keras.layers.GlobalAveragePooling2D()(x)
        x = tf.keras.layers.Dense(256, activation="relu")(x)
        x = tf.keras.layers.Dropout(0.4)(x)
        outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="predictions")(x)
        model = tf.keras.Model(inputs, outputs, name="agroai_custom_cnn")
        lr = 1e-3
    else:
        raise ValueError(f"Unsupported architecture: {arch}")

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def save_training_curves(history_dict: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    epochs = range(1, len(history_dict["loss"]) + 1)

    axes[0].plot(epochs, history_dict["accuracy"], color="#166534", lw=2.2, label="Train Accuracy")
    axes[0].plot(epochs, history_dict["val_accuracy"], color="#22C55E", lw=2.2, ls="--", label="Val Accuracy")
    axes[0].set_title("Model Accuracy")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Accuracy")
    axes[0].grid(alpha=0.25)
    axes[0].legend()

    axes[1].plot(epochs, history_dict["loss"], color="#166534", lw=2.2, label="Train Loss")
    axes[1].plot(epochs, history_dict["val_loss"], color="#CA8A04", lw=2.2, ls="--", label="Val Loss")
    axes[1].set_title("Model Loss")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Loss")
    axes[1].grid(alpha=0.25)
    axes[1].legend()

    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def save_confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray, class_names: list[str], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cm = confusion_matrix(y_true, y_pred)
    short_names = [c.replace("___", " - ").replace("__", " ").replace("_", " ")[:28] for c in class_names]
    size = max(8, len(class_names) * 0.72)
    fig, ax = plt.subplots(figsize=(size, size * 0.85))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Greens",
        xticklabels=short_names,
        yticklabels=short_names,
        ax=ax,
        cbar=True,
    )
    ax.set_xlabel("Predicted Label")
    ax.set_ylabel("True Label")
    ax.set_title("Test Set Confusion Matrix")
    plt.xticks(rotation=45, ha="right", fontsize=8)
    plt.yticks(rotation=0, fontsize=8)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train AgroAI Crop Disease CNN")
    parser.add_argument("--data_dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--model_dir", type=Path, default=Path("model"))
    parser.add_argument("--plots_dir", type=Path, default=Path("static/images"))
    parser.add_argument("--arch", choices=["mobilenetv2", "custom_cnn"], default="mobilenetv2")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch_size", type=int, default=32)
    parser.add_argument("--max_per_class", type=int, default=None, help="Optional cap per class for faster trials")
    args = parser.parse_args()

    import tensorflow as tf

    # Allow GPU memory growth on RTX 3050 4GB
    for gpu in tf.config.list_physical_devices("GPU"):
        try:
            tf.config.experimental.set_memory_growth(gpu, True)
        except Exception:
            pass

    paths, labels, class_names = collect_dataset(args.data_dir, max_per_class=args.max_per_class)
    num_classes = len(class_names)

    # Stratified 70 / 15 / 15 split
    x_train, x_temp, y_train, y_temp = train_test_split(
        paths, labels, test_size=0.30, stratify=labels, random_state=42
    )
    x_val, x_test, y_val, y_test = train_test_split(
        x_temp, y_temp, test_size=0.50, stratify=y_temp, random_state=42
    )
    print(f"Split -> Train: {len(x_train)}, Val: {len(x_val)}, Test: {len(x_test)}")

    train_ds = build_tf_dataset(x_train, y_train, args.batch_size, training=True)
    val_ds = build_tf_dataset(x_val, y_val, args.batch_size, training=False)
    test_ds = build_tf_dataset(x_test, y_test, args.batch_size, training=False)

    # Class weights for imbalanced classes
    classes_arr = np.unique(y_train)
    weights = compute_class_weight(class_weight="balanced", classes=classes_arr, y=np.array(y_train))
    class_weight_map = {int(c): float(w) for c, w in zip(classes_arr, weights)}

    args.model_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.model_dir / "crop_disease_model.keras"
    class_names_path = args.model_dir / "class_names.json"
    metrics_path = args.model_dir / "metrics.json"

    model = build_model(args.arch, num_classes=num_classes)
    model.summary()

    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(model_path),
            monitor="val_accuracy",
            save_best_only=True,
            verbose=1,
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=5,
            restore_best_weights=True,
            verbose=1,
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.3,
            patience=2,
            min_lr=1e-6,
            verbose=1,
        ),
    ]

    history = model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=args.epochs,
        class_weight=class_weight_map,
        callbacks=callbacks,
    )

    # Evaluate best saved model on held-out test set
    best_model = tf.keras.models.load_model(str(model_path))
    y_probs = best_model.predict(test_ds, verbose=1)
    y_pred = np.argmax(y_probs, axis=1)
    y_true = np.array(y_test)

    acc = float(accuracy_score(y_true, y_pred))
    prec_w, rec_w, f1_w, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
    prec_m, rec_m, f1_m, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    report_dict = classification_report(y_true, y_pred, target_names=class_names, output_dict=True, zero_division=0)

    print("\n=== Held-Out Test Set Evaluation ===")
    print(f"Accuracy           : {acc * 100:.2f}%")
    print(f"Precision (weighted): {prec_w * 100:.2f}%")
    print(f"Recall (weighted)  : {rec_w * 100:.2f}%")
    print(f"F1-score (weighted): {f1_w * 100:.2f}%")
    print(classification_report(y_true, y_pred, target_names=class_names, zero_division=0))

    # Save class index mapping, plots, and honest metrics JSON
    class_names_path.write_text(json.dumps(class_names, indent=2), encoding="utf-8")

    save_training_curves(history.history, args.plots_dir / "training_curves.png")
    save_confusion_matrix(y_true, y_pred, class_names, args.plots_dir / "confusion_matrix.png")

    metrics_payload = {
        "model_version": f"agroai-{args.arch}-v1",
        "architecture": args.arch,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "image_size": list(IMG_SIZE),
        "external_rescale": False,
        "num_classes": num_classes,
        "class_names": class_names,
        "dataset_splits": {
            "train": len(x_train),
            "validation": len(x_val),
            "test": len(x_test),
            "total": len(paths),
        },
        "epochs_completed": len(history.history["loss"]),
        "test_accuracy": round(acc * 100, 2),
        "test_precision_weighted": round(float(prec_w) * 100, 2),
        "test_recall_weighted": round(float(rec_w) * 100, 2),
        "test_f1_weighted": round(float(f1_w) * 100, 2),
        "test_precision_macro": round(float(prec_m) * 100, 2),
        "test_recall_macro": round(float(rec_m) * 100, 2),
        "test_f1_macro": round(float(f1_m) * 100, 2),
        "per_class_report": report_dict,
    }
    metrics_path.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    pd.DataFrame(report_dict).T.to_csv(args.model_dir / "classification_report.csv")

    print(f"\nSaved model   -> {model_path}")
    print(f"Saved classes -> {class_names_path}")
    print(f"Saved metrics -> {metrics_path}")


if __name__ == "__main__":
    main()
