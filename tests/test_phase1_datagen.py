"""Phase 1 acceptance tests for truth-first synthetic datasets, leakage, and isolation."""

import json
from pathlib import Path

import pymupdf

from specripple.datagen.pipeline import build_all_datasets
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world


def test_truth_world_leakage_and_pdf_integrity(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "benchmarks" / "ground_truth"

    world = generate_truth_world(
        project_id="unit-test-proj",
        seed=4242,
        split="test_a",
        domain_group="electrical",
    )
    render_world_to_disk(world, ds_root, gt_root)

    proj_dir = ds_root / "test_a" / "unit-test-proj"
    docs_dir = proj_dir / "documents"
    assert (proj_dir / "project_meta.json").is_file()
    meta = json.loads((proj_dir / "project_meta.json").read_text(encoding="utf-8"))
    # Ground truth keys must never appear inside runtime project metadata
    assert "expected_changes" not in meta
    assert "expected_evaluations" not in meta
    assert "expected_recovery" not in meta
    assert meta["synthetic"] is True

    # PDFs must be readable via PyMuPDF and contain real clause text
    with pymupdf.open(docs_dir / "spec_rev1.pdf") as doc1:
        text1 = "\n".join(p.get_text("text") for p in doc1)
    assert "480 V" in text1
    assert "SYNTHETIC" in text1

    with pymupdf.open(docs_dir / "datasheets.pdf") as ds_pdf:
        ds_text = "\n".join(p.get_text("text") for p in ds_pdf)
    assert "DATA OMITTED" in ds_text

    # Ground truth stored strictly outside runtime directory
    gt_file = gt_root / "test_a" / "unit-test-proj.json"
    assert gt_file.is_file()
    gt = json.loads(gt_file.read_text(encoding="utf-8"))
    assert gt["template_family"] == "family_heldout_modular"
    assert gt["expected_recovery"]["status"] == "OPTIMAL"


def test_split_isolation_and_template_separation(tmp_path: Path) -> None:
    manifest = build_all_datasets(
        root_dir=tmp_path,
        dev_count=6,
        val_count=4,
        test_a_count=4,
        test_b_count=2,
        include_scale=False,
    )
    dev_fams = {x["template_family"] for x in manifest["splits"]["dev"]}
    val_fams = {x["template_family"] for x in manifest["splits"]["val"]}
    testa_fams = {x["template_family"] for x in manifest["splits"]["test_a"]}
    testb_fams = {x["template_family"] for x in manifest["splits"]["test_b"]}

    assert "family_heldout_modular" not in dev_fams
    assert "family_heldout_modular" not in val_fams
    assert testa_fams == {"family_heldout_modular"}
    assert testb_fams == {"family_mep_generalization"}

    # Project IDs disjoint across splits
    all_ids = [x["project_id"] for split_items in manifest["splits"].values() for x in split_items]
    assert len(all_ids) == len(set(all_ids))


def test_flagship_meridian_world_requirements() -> None:
    w = generate_truth_world(
        project_id="project-meridian",
        seed=20261206,
        split="samples",
        template_family="family_ufgs_tabular",
        domain_group="electrical",
        preset="flagship_dc",
        num_commitments=5,
    )
    change_cats = {(c["parameter"], c["change_category"], c["material_subtype"]) for c in w.expected_changes}
    assert ("nominal_voltage", "EQUIVALENT_REWRITE", "NONE") in change_cats
    assert ("short_circuit_current_rating", "MATERIAL", "TIGHTENED") in change_cats
    assert ("power_quality_metering", "MATERIAL", "INTRODUCED") in change_cats
    assert len(w.compound_constraints) >= 1

    states = {e["po_id"]: e["expected_overall_state"] for e in w.expected_evaluations}
    assert states["PO-101"] == "SATISFIED"
    assert states["PO-102"] == "VIOLATED"
    assert states["PO-103"] == "UNRESOLVED"
    assert states["PO-104"] == "SATISFIED"
    assert states["PO-105"] == "UNRESOLVED"

    # Brute-force frontier has multiple non-dominated alternatives and excludes unapproved waiver
    frontier = w.expected_recovery["frontier"]
    assert len(frontier) >= 2
    for plan in frontier:
        assert "OPT-WAIVER-CHEAP" not in plan["action_ids"]
        assert "OPT-BUDGET-OVER" not in plan["action_ids"]
