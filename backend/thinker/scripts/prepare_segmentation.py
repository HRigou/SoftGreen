"""Export an annotation subset grouped by presumed source filename."""

import argparse
import csv
import random
import shutil
from collections import defaultdict
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path('data/dataset'))
    parser.add_argument('--output', type=Path, default=Path('data/segmentation_annotation'))
    parser.add_argument('--images-per-group', type=int, default=2)
    args = parser.parse_args()
    if args.images_per_group < 1:
        parser.error('--images-per-group must be positive')

    manifest = args.output / 'manifest.csv'
    if args.output.exists():
        if manifest.is_file():
            with manifest.open(newline='', encoding='utf-8') as stream:
                images = [row['annotation_image'] for row in csv.DictReader(stream)]
            if images and all((args.output / image).is_file() for image in images):
                print(f'Existing export kept: {len(images)} images in {args.output}. Use --output for a new export.')
                return
        parser.error(f'Output already exists but the export is incomplete: {args.output}. Use --output with a new directory.')

    groups = defaultdict(list)
    for path in sorted(args.dataset.glob('images/*/*')):
        if path.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'}:
            groups[path.stem.rsplit('_', 1)[0]].append(path)
    if len(groups) < 3:
        parser.error('At least three source groups are required')

    rng = random.Random(42)
    keys = sorted(groups)
    rng.shuffle(keys)
    holdout = max(1, len(keys) // 10)
    args.output.mkdir(parents=True, exist_ok=False)
    with manifest.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['split', 'source_group', 'original_image', 'annotation_image'])
        for index, key in enumerate(keys):
            split = 'test' if index < holdout else 'val' if index < 2 * holdout else 'train'
            target = args.output / split
            target.mkdir(exist_ok=True)
            for source in rng.sample(groups[key], min(args.images_per_group, len(groups[key]))):
                name = f'{source.parent.name}_{source.name}'
                shutil.copyfile(source, target / name)
                writer.writerow([split, key, source.as_posix(), f'{split}/{name}'])


if __name__ == '__main__':
    main()
