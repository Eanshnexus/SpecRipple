# Dataset Card (`docs/DATA.md`)

## Overview

SpecRipple uses a **truth-first synthetic dataset** generated programmatically by `src/specripple/datagen/`. No proprietary construction documents, real vendor quotes, or client specifications are used.

## Generation Methodology

1. **World-First Construction (`src/specripple/datagen/world.py`):** Each scenario starts by synthesizing a deterministic `TruthWorld` parameterized by a unique integer seed:
   - Base and revised technical requirements across electrical and MEP domains.
   - Equivalent unit rewrites (`480 V` ↔ `0.48 kV`, `3000 A` ↔ `3.0 kA`, `2000 kW` ↔ `2.0 MW`), clause reorderings, editorial rewrites, compound revisions, and optional conflicting addenda without precedence rules.
   - Underlying equipment attributes vs. *documented* attributes (deliberately withholding selected parameters or introducing AIC-vs-SCCR traps to test `UNRESOLVED` behavior).
   - Purchase orders, submittal approval statuses, inventory records, Finish-to-Start schedule DAGs (critical and non-critical paths with float), and documented recovery catalogs (including unapproved safety-critical waivers and over-budget options).
2. **Independent Ground Truth (`benchmarks/ground_truth/`):** Expected change categories, 3-state compliance labels, and brute-force recovery optima are written strictly outside runtime `datasets/` directories.
3. **Document Rendering (`src/specripple/datagen/renderers.py`):** Worlds are rendered into multi-page PDFs (ReportLab), CSV registers, and JSON rule files across 5 distinct template families.

## Splits, Seeds, and Template Separation

| Split | Count | Seed Range | Domains | Template Families | Purpose |
|---|---|---|---|---|---|
| `samples` (`project-meridian`) | 1 | `20261206` | Switchgear, Circuit Breakers | `family_ufgs_tabular` | Flagship demo scenario |
| `dev` | 120 | `10000–10119` | Switchgear, Breakers, Distribution | `ufgs_tabular`, `csi_narrative`, `engineer_memo` | Engineering & unit testing |
| `val` | 40 | `20000–20039` | Switchgear, Breakers, Distribution | `ufgs_tabular`, `csi_narrative`, `engineer_memo` | Confidence calibrator fitting & threshold selection |
| `test_a` (Regression) | 40 | `30000–30039` | Switchgear, Breakers, Distribution | `family_heldout_modular` (unseen in dev/val) | Unseen template regression suite (post-inspection) |
| `test_b` (Cross-Domain) | 20 | `40000–40019` | UPS, Generators, Chillers, CRAH | `family_mep_generalization` | Cross-domain equipment generalization |
| `test_b_v2` (Untouched) | 20 | `70000–70019` | UPS, CRAH, Generators (`thd_input`, `efficiency`, `static_pressure`, `acoustic_level`) | `family_mep_generalization` | Untouched Phase 2 cross-domain evaluation |
| `final_frozen` (Untouched) | 40 | `95000–95039` | 25 Electrical + 15 MEP | `family_heldout_modular` / `family_mep_generalization` | Post-freeze final evaluation with word-wrapped PDF clauses |
| `opt_challenge` + `mixed_opt` | 25 + 30 | `60000+` / `75000+` | Switchgear, Breakers, Multi-PO | Programmatic instances | Contention stress (`n=25`) & Mixed portfolio (`n=30`) |
| `adversarial_suite` | 8 | Hand-authored | Switchgear, Transformers, General | Independent edge fixtures | Qualifier mismatch, tamper, wrapped clauses, missing precedence |
| `scale` | 5 sizes (`50..1000` POs) | `90001` / `91000+` | Switchgear, Breakers, Distribution | `family_ufgs_tabular` | Cold vs. Warm `DocumentSnapshot` scalability benchmark |

## Source Inspiration & Limitations

- Terminology and clause structure are inspired by public US DoD/WBDG guide specifications (UFGS 26 23 00, UFGS 26 13 13, UFGS 26 24 16) and IEEE C37.20.1 / UL 1558 / NEC 110.10 definitions (see `SOURCES.md`).
- **Known Limitations:** Synthetic PDFs follow clean programmatic layouts and do not include scanned raster OCR noise, handwritten markups, or arbitrary multi-column CAD title blocks. Real-world Bring-Your-Own-Document PDFs with unusual formatting will conservatively produce `UNRESOLVED` findings and RFIs rather than silent guesses.
- **LLM Assistance During Generation:** Zero external LLM APIs were used to generate the synthetic datasets; all scenarios and documents are 100% deterministic and reproducible from seeds.
