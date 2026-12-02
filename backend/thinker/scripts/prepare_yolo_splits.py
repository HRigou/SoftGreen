"""Rebuild YOLO splits by source group with cotton-negative examples in every split."""

import argparse
import csv
import json
import random
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('data/dataset'))
    parser.add_argument('--output', type=Path, default=Path('data/yolo_grouped'))
    args = parser.parse_args()
    groups = defaultdict(list)
    seen = set()
    for split in ('train', 'val'):
        for image in sorted((args.source / 'images' / split).iterdir()):
            if image.suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
                continue
            label = args.source / 'labels' / split / f'{image.stem}.txt'
            if not label.is_file() or image.stem in seen:
                parser.error(f'Missing label or duplicate image ID: {image}')
            seen.add(image.stem)
            classes = {row.split()[0] for row in label.read_text().splitlines() if row.strip()}
            if classes - {'0', '1'}:
                parser.error(f'Unexpected class in {label}')
            group = re.sub(r'_\d+$', '', image.stem)
            category = 'cotton_present' if '1' in classes else 'weed_only' if classes else 'no_objects_annotated'
            groups[group].append((image, label, category))

    strata = defaultdict(list)
    for group, items in groups.items():
        strata[tuple(sorted({category for _, _, category in items}))].append(group)

    rng = random.Random(42)
    assignments = {}
    counts = defaultdict(Counter)
    for keys in strata.values():
        rng.shuffle(keys)
        holdout = max(1, round(len(keys) * 0.15)) if len(keys) >= 3 else 0
        for index, key in enumerate(keys):
            split = 'test' if index < holdout else 'val' if index < 2 * holdout else 'train'
            assignments[key] = split
            counts[split].update(category for _, _, category in groups[key])

    for split in ('train', 'val', 'test'):
        if any(not counts[split][category] for category in ('cotton_present', 'weed_only', 'no_objects_annotated')):
            parser.error(f'{split} lacks a positive or negative annotation category')

    if args.output.exists():
        parser.error(f'Output already exists: {args.output}. Choose a new --output.')
    args.output.mkdir(parents=True)
    with (args.output / 'manifest.csv').open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['split', 'source_group', 'original_image', 'category'])
        for group, items in groups.items():
            split = assignments[group]
            image_dir = args.output / 'images' / split
            label_dir = args.output / 'labels' / split
            image_dir.mkdir(parents=True, exist_ok=True)
            label_dir.mkdir(parents=True, exist_ok=True)
            for image, label, category in items:
                target = image_dir / image.name
                try:
                    target.hardlink_to(image)
                except OSError:
                    shutil.copyfile(image, target)
                shutil.copyfile(label, label_dir / label.name)
                writer.writerow([split, group, image.as_posix(), category])

    (args.output / 'data.yaml').write_text(
        'train: images/train\nval: images/val\ntest: images/test\nnames:\n  0: weed\n  1: cotton\n',
        encoding='utf-8',
    )
    print(json.dumps(counts, indent=2))


if __name__ == '__main__':
    main()
