from __future__ import annotations

import argparse
import math
import random
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
CLASS_NAMES = (
    "crazing",
    "inclusion",
    "patches",
    "pitted_surface",
    "rolled-in_scale",
    "scratches",
)
CLASS_TO_ID = {name: index for index, name in enumerate(CLASS_NAMES)}
IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}
SPLITS = ("train", "val", "test")


def discover_pairs(raw_dir: Path) -> list[tuple[Path, Path]]:
    if not raw_dir.is_dir():
        raise FileNotFoundError(
            f"Raw dataset directory does not exist: {raw_dir}. "
            "Extract the images and Pascal VOC XML annotations there first."
        )

    image_paths = sorted(
        (
            path
            for path in raw_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        ),
        key=lambda path: str(path).casefold(),
    )
    xml_paths = sorted(
        (path for path in raw_dir.rglob("*") if path.is_file() and path.suffix.lower() == ".xml"),
        key=lambda path: str(path).casefold(),
    )

    if not image_paths or not xml_paths:
        raise ValueError(
            f"Expected image files and Pascal VOC XML files under {raw_dir}; "
            f"found {len(image_paths)} images and {len(xml_paths)} XML files."
        )

    images_by_stem: dict[str, Path] = {}
    xml_by_stem: dict[str, Path] = {}
    for paths, index, kind in (
        (image_paths, images_by_stem, "image"),
        (xml_paths, xml_by_stem, "XML annotation"),
    ):
        for path in paths:
            key = path.stem.casefold()
            if key in index:
                raise ValueError(
                    f"Duplicate {kind} filename stem '{path.stem}': "
                    f"{index[key]} and {path}"
                )
            index[key] = path

    missing_xml = sorted(set(images_by_stem) - set(xml_by_stem))
    missing_image = sorted(set(xml_by_stem) - set(images_by_stem))
    if missing_xml or missing_image:
        details = []
        if missing_xml:
            details.append(f"images without XML: {', '.join(missing_xml[:10])}")
        if missing_image:
            details.append(f"XML without images: {', '.join(missing_image[:10])}")
        raise ValueError("Dataset files do not pair by filename stem (" + "; ".join(details) + ").")

    return [
        (images_by_stem[key], xml_by_stem[key])
        for key in sorted(images_by_stem)
    ]


def convert_xml_to_yolo(xml_path: Path) -> tuple[list[str], list[int]]:
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as error:
        raise ValueError(f"Invalid XML annotation {xml_path}: {error}") from error

    size = root.find("size")
    if size is None:
        raise ValueError(f"Missing <size> element in {xml_path}")
    try:
        image_width = float(size.findtext("width", ""))
        image_height = float(size.findtext("height", ""))
    except ValueError as error:
        raise ValueError(f"Invalid image dimensions in {xml_path}") from error
    if (
        not math.isfinite(image_width)
        or not math.isfinite(image_height)
        or image_width <= 0
        or image_height <= 0
    ):
        raise ValueError(f"Image dimensions must be positive in {xml_path}")

    lines = []
    class_ids = []
    for obj in root.findall("object"):
        name = (obj.findtext("name") or "").strip().casefold()
        if name not in CLASS_TO_ID:
            raise ValueError(
                f"Unknown class '{name}' in {xml_path}; expected one of "
                f"{', '.join(CLASS_NAMES)}"
            )
        box = obj.find("bndbox")
        if box is None:
            raise ValueError(f"Missing <bndbox> for class '{name}' in {xml_path}")
        try:
            xmin, ymin, xmax, ymax = (
                float(box.findtext(tag, ""))
                for tag in ("xmin", "ymin", "xmax", "ymax")
            )
        except ValueError as error:
            raise ValueError(f"Invalid bounding box for class '{name}' in {xml_path}") from error

        coordinates = (xmin, ymin, xmax, ymax)
        if not all(math.isfinite(value) for value in coordinates):
            raise ValueError(f"Non-finite bounding box for class '{name}' in {xml_path}")
        if not (0 <= xmin < xmax <= image_width and 0 <= ymin < ymax <= image_height):
            raise ValueError(
                f"Bounding box {coordinates} is outside the "
                f"{image_width:g}x{image_height:g} image in {xml_path}"
            )

        class_id = CLASS_TO_ID[name]
        x_center = (xmin + xmax) / (2 * image_width)
        y_center = (ymin + ymax) / (2 * image_height)
        width = (xmax - xmin) / image_width
        height = (ymax - ymin) / image_height
        lines.append(
            f"{class_id} {x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}"
        )
        class_ids.append(class_id)

    return lines, class_ids


def split_dataset(
    pairs: list[tuple[Path, Path]],
    train_ratio: float,
    val_ratio: float,
    seed: int,
) -> dict[str, list[tuple[Path, Path]]]:
    if not (0 < train_ratio < 1 and 0 < val_ratio < 1 and train_ratio + val_ratio < 1):
        raise ValueError("Train and validation ratios must be positive and sum to less than 1.")
    if len(pairs) < len(SPLITS):
        raise ValueError("At least three paired images are required to populate all splits.")

    ratios = (train_ratio, val_ratio, 1 - train_ratio - val_ratio)
    counts = [int(len(pairs) * ratio) for ratio in ratios]
    remainders = [len(pairs) * ratio - count for ratio, count in zip(ratios, counts)]
    for index in sorted(range(len(SPLITS)), key=remainders.__getitem__, reverse=True)[
        : len(pairs) - sum(counts)
    ]:
        counts[index] += 1
    for index, count in enumerate(counts):
        if count == 0:
            donor = max(range(len(counts)), key=counts.__getitem__)
            counts[donor] -= 1
            counts[index] += 1

    shuffled = list(pairs)
    random.Random(seed).shuffle(shuffled)
    train_end = counts[0]
    val_end = train_end + counts[1]
    return {
        "train": shuffled[:train_end],
        "val": shuffled[train_end:val_end],
        "test": shuffled[val_end:],
    }


def prepare_dataset(
    raw_dir: Path,
    output_dir: Path,
    train_ratio: float = 0.7,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> dict[str, int]:
    pairs = discover_pairs(raw_dir)
    annotations = {
        image_path: convert_xml_to_yolo(xml_path)
        for image_path, xml_path in pairs
    }
    splits = split_dataset(pairs, train_ratio, val_ratio, seed)

    for split in SPLITS:
        for kind in ("images", "labels"):
            directory = output_dir / kind / split
            if directory.exists() and any(directory.iterdir()):
                raise FileExistsError(
                    f"Output directory is not empty: {directory}. "
                    "Remove old generated files before rerunning."
                )

    class_counts_by_split = {split: Counter() for split in SPLITS}
    for split, split_pairs in splits.items():
        image_dir = output_dir / "images" / split
        label_dir = output_dir / "labels" / split
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        for image_path, _ in split_pairs:
            lines, class_ids = annotations[image_path]
            shutil.copy2(image_path, image_dir / image_path.name)
            label_path = label_dir / f"{image_path.stem}.txt"
            label_path.write_text(
                "\n".join(lines) + ("\n" if lines else ""),
                encoding="utf-8",
            )
            class_counts_by_split[split].update(class_ids)

    (output_dir.parent / "runs").mkdir(exist_ok=True)
    print("Images per split: " + ", ".join(f"{name}={len(splits[name])}" for name in SPLITS))
    for split in SPLITS:
        counts = class_counts_by_split[split]
        print(
            f"Objects in {split}: "
            + ", ".join(f"{name}={counts[CLASS_TO_ID[name]]}" for name in CLASS_NAMES)
        )
    return {name: len(splits[name]) for name in SPLITS}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert Pascal VOC NEU-DET annotations into YOLO format."
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=BASE_DIR / "dataset" / "raw",
        help="Directory containing extracted images and XML files (searched recursively).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=BASE_DIR / "dataset",
        help="Dataset output directory.",
    )
    parser.add_argument("--train-ratio", type=float, default=0.7)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    prepare_dataset(
        args.raw_dir,
        args.output_dir,
        train_ratio=args.train_ratio,
        val_ratio=args.val_ratio,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
