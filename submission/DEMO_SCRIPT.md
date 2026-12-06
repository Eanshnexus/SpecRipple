# SpecRipple — Narrated Demonstration Script & Recording Manifest

- **Target & Limit:** Strictly `<= 5:00` (`< 300s`).
- **Automated Generator:** `scripts/record_demo_video.py` (synthesizes Windows SAPI TTS audio, runs live synchronized Playwright walkthrough at `1280x720`, exports `submission/VOICEOVER_NARRATION.txt` & `submission/SpecRipple_Demo_Walkthrough.srt`, and muxes H.264 + AAC + SRT into `submission/SpecRipple_Demo_Walkthrough.mp4`).
- **Primary Demo Project:** Project Meridian — Data Centre Expansion *(Synthetic Dataset, Seed 20261206)*

## Walked Scenes

1. **Opening (`Project Overview`):** Spec revision raises switchgear SCCR from `50 kA` to `65 kA`; overview cards summarize 3 material changes, 2 preserved POs, 1 violation, 2 open RFIs, and conditional recovery.
2. **Revision Intelligence (`Equiv. Rewrites` -> `Material`):** Pint normalizes `480 V` -> `0.48 kV` and `3,000 A` -> `3.0 kA` as non-breaking equivalent rewrites; filters down to 3 material revisions including Addendum 01 precedence.
3. **Ripple Graph (`Focused Path` -> `Full Graph`):** Defaults cleanly to Focused Path view showing `PO-102` `VIOLATED` path, then expands to show `PO-101` (`80 kA`) preserved `SATISFIED` and `PO-104` `REVALIDATE (ADMIN)` absorbed in `29d` float.
4. **Evidence Verification (`Evidence Drawer`):** Clicking `Verify` opens the independent SHA-256 byte-hashed `DocumentSnapshot` inspector verifying page location and verbatim quote on disk.
5. **Human Review & RFIs (`UNRESOLVED`):** Shows `PO-103` missing SCCR and `PO-105` AIC-vs-SCCR trap generating targeted supplier RFIs rather than guessing.
6. **Recovery Intelligence (`Cost vs. Delay Pareto`):** OR-Tools CP-SAT rejects `$12k` unapproved safety waiver and `$420k` over-budget charter, surfaces 4 exact non-dominated plans (`$145k–$250k`, `+4d to +18d`), and flags `CONDITIONAL_PARTIAL_RECOVERY`.
7. **Schedule Intelligence & Counterfactual Simulator:** Compares baseline vs. recovery Gantt critical path and runs a live what-if re-optimization without altering live POs.
8. **Decision Certificate Export:** Shows one-click PDF and JSON export (`submission/project-meridian_decision_certificate.{pdf,json}`).
9. **Agent & MCP Console + Benchmark Lab:** Demonstrates 9 official MCP tools (`amber_simulator.py`), `97.9%` Test A F1, `100%` Test B & Test B v2, `100%` verbatim evidence, `0%` opt challenge gap across 25 cases, and `5.25s` cold / `0.83s` warm 520-PO scaling.
