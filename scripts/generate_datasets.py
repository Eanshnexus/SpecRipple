"""Generate synthetic datasets across flagship, dev, val, Test A, Test B, and 500+ scale."""

from __future__ import annotations

import time
from pathlib import Path

from specripple.datagen.pipeline import build_all_datasets


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    t0 = time.perf_counter()
    manifest = build_all_datasets(
        root_dir=root,
        dev_count=120,
        val_count=40,
        test_a_count=40,
        test_b_count=20,
        include_scale=True,
    )
    dt = time.perf_counter() - t0
    counts = {k: len(v) for k, v in manifest["splits"].items()}
    print(f"Generated datasets in {dt:.2f}s: {counts}")


if __name__ == "__main__":
    main()
