"""Dataset generation pipeline across flagship, dev, val, Test A, Test B, and 500+ scale."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world


def build_all_datasets(
    root_dir: Path,
    dev_count: int = 120,
    val_count: int = 40,
    test_a_count: int = 40,
    test_b_count: int = 20,
    include_scale: bool = True,
) -> dict[str, Any]:
    """Generate all synthetic dataset splits and isolated ground truth."""
    datasets_root = root_dir / "datasets"
    gt_root = root_dir / "benchmarks" / "ground_truth"
    manifest: dict[str, Any] = {
        "synthetic_disclosure": "All projects, vendors, equipment, and financials in datasets/ are synthetic.",
        "splits": {},
    }

    # 1. Flagship demonstration project (generated via standard pipeline!)
    meridian_world = generate_truth_world(
        project_id="project-meridian",
        seed=20261206,
        split="samples",
        template_family="family_ufgs_tabular",
        domain_group="electrical",
        preset="flagship_dc",
        num_commitments=5,
    )
    m_info = render_world_to_disk(meridian_world, datasets_root, gt_root)
    manifest["splits"]["samples"] = [m_info]

    # 2. Development split (120)
    dev_items = []
    for i in range(dev_count):
        seed = 10_000 + i
        w = generate_truth_world(
            project_id=f"dev-elec-{i + 1:03d}",
            seed=seed,
            split="dev",
            domain_group="electrical",
            num_commitments=4,
        )
        dev_items.append(render_world_to_disk(w, datasets_root, gt_root))
    manifest["splits"]["dev"] = dev_items

    # 3. Validation split (40)
    val_items = []
    for i in range(val_count):
        seed = 20_000 + i
        w = generate_truth_world(
            project_id=f"val-elec-{i + 1:03d}",
            seed=seed,
            split="val",
            domain_group="electrical",
            num_commitments=4,
        )
        val_items.append(render_world_to_disk(w, datasets_root, gt_root))
    manifest["splits"]["val"] = val_items

    # 4. Held-out Test A (40) — unseen held-out template family!
    test_a_items = []
    for i in range(test_a_count):
        seed = 30_000 + i
        w = generate_truth_world(
            project_id=f"testa-elec-{i + 1:03d}",
            seed=seed,
            split="test_a",
            domain_group="electrical",
            num_commitments=4,
        )
        test_a_items.append(render_world_to_disk(w, datasets_root, gt_root))
    manifest["splits"]["test_a"] = test_a_items

    # 5. Held-out Test B (20) — equipment domain generalization (UPS, Generators, Chillers, CRAH)
    test_b_items = []
    for i in range(test_b_count):
        seed = 40_000 + i
        w = generate_truth_world(
            project_id=f"testb-mep-{i + 1:03d}",
            seed=seed,
            split="test_b",
            domain_group="mep",
            num_commitments=4,
        )
        test_b_items.append(render_world_to_disk(w, datasets_root, gt_root))
    manifest["splits"]["test_b"] = test_b_items

    # 6. Scalability scenario (520 commitments)
    if include_scale:
        scale_w = generate_truth_world(
            project_id="scale-520-dc",
            seed=90_001,
            split="scale",
            template_family="family_ufgs_tabular",
            domain_group="electrical",
            num_commitments=520,
        )
        s_info = render_world_to_disk(scale_w, datasets_root, gt_root)
        manifest["splits"]["scale"] = [s_info]

    datasets_root.mkdir(parents=True, exist_ok=True)
    (datasets_root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
