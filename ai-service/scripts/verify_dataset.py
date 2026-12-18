
from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parents[1]

CLASS_NAMES = [
    "crazing",
    "inclusion",
    "patches",
    "pitted_surface",
    "rolled-in_scale",
    "scratches",
]

SPLITS = ["train", "val", "test"]

def verify_split(split):
    images_dir = BASE_DIR / "dataset" / "images" / split
    labels_dir = BASE_DIR / "dataset" / "labels" / split

    image_extensions = {".jpg", ".jpeg", ".png", ".bmp"}

    images = [
        p for p in images_dir.iterdir()
        if p.is_file() and p.suffix.lower() in image_extensions
    ]

    label_counts = Counter()
    missing_labels = []
    invalid_labels = []

    for image_path in images:
        label_path = labels_dir / f"{image_path.stem}.txt"

        if not label_path.exists():
            missing_labels.append(image_path.name)
            continue

        for line_number, line in enumerate(
            label_path.read_text(encoding="utf-8").splitlines(),
            start=1
        ):
            values = line.split()

            if len(values) != 5:
                invalid_labels.append(
                    f"{label_path.name}:{line_number} - expected 5 values"
                )
                continue

            try:
                class_id = int(values[0])
                x_center, y_center, width, height = map(
                    float, values[1:]
                )
            except ValueError:
                invalid_labels.append(
                    f"{label_path.name}:{line_number} - non-numeric value"
                )
                continue

            if not 0 <= class_id < len(CLASS_NAMES):
                invalid_labels.append(
                    f"{label_path.name}:{line_number} - invalid class ID"
                )
                continue

            if not (
                0 <= x_center <= 1
                and 0 <= y_center <= 1
                and 0 < width <= 1
                and 0 < height <= 1
            ):
                invalid_labels.append(
                    f"{label_path.name}:{line_number} - invalid coordinates"
                )
                continue

            label_counts[class_id] += 1

    print(f"\n--- {split.upper()} ---")
    print("Images:", len(images))
    print("Missing labels:", len(missing_labels))
    print("Invalid annotations:", len(invalid_labels))

    for class_id, name in enumerate(CLASS_NAMES):
        print(f"{name}: {label_counts[class_id]} boxes")

    if missing_labels:
        print("Examples of missing labels:", missing_labels[:5])

    if invalid_labels:
        print("Examples of invalid labels:", invalid_labels[:5])

def main():
    for split in SPLITS:
        verify_split(split)

if __name__ == "__main__":
    main()