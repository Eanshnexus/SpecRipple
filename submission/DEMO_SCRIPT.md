# SpecRipple — Final Demonstration Script & Recording Manifest

- **Deliverable:** `submission/SpecRipple_Final_Demo.mp4` (subtitles: `submission/SpecRipple_Final_Demo.srt`, script: `submission/VOICEOVER_NARRATION.txt`)
- **Generator:** `scripts/record_demo_video.py` (Windows SAPI voiceover + synchronized Playwright walkthrough at `1280x720` + H.264/AAC/SRT muxing)
- **Constraint:** Strictly `< 300s` (`<= 5:00`), target `4:00–4:50`.

## Walked Walkthrough Sequence

1. **Project Overview:** Operational Assessment Summary for Project Meridian (`50 kA -> 65 kA`, 1 PO requires corrective action, 2 require supplier evidence, 2 verified compliant, conditional recovery readiness).
2. **Revision Intelligence:** Pint unit normalization filters `480 V -> 0.48 kV` and `3,000 A -> 3.0 kA`; filtering to `MATERIAL` isolates SCCR, coupled breaker interrupting rating, and Addendum 01 metering under documented precedence.
3. **Ripple Graph (Focused vs. Full):** Defaults cleanly to a **10-of-27-node Focused Causal Trace** around `PO-2026-1002` (`VIOLATED`), then expands to the 27-node `Full Graph` to prove `PO-101` (`80 kA`) stays preserved `SATISFIED` cleanly.
4. **Evidence Drawer (`DocumentSnapshot`):** Clicking `Verify` re-checks byte-level SHA-256 digest, page locator, and verbatim quote on disk.
5. **Human Review & RFIs:** Demonstrates safe abstention on `PO-103` (missing SCCR) and `PO-105` (`65 kA` breaker AIC without assembly SCCR — NEC 110.10 trap) with targeted RFI drafting.
6. **Recovery Intelligence (`OR-Tools CP-SAT`):** Explains Direct+Disruption Cost vs. Delay Penalty financial breakdown, rejects the `$12k` unapproved safety waiver & `$420k` over-budget charter, and displays `CONDITIONAL_PARTIAL_RECOVERY`.
7. **Schedule Intelligence & Counterfactual Simulator:** Compares baseline vs. recovery CPM critical path (`+4d`) and runs a live counterfactual re-optimization without touching POs.
8. **Decision Certificate & MCP Console:** Shows PDF/JSON Decision Certificate export and live introspection of all 9 registered MCP tools (`specripple.mcp_server` + local Amber stdio simulation).
9. **Benchmark Lab:** Highlights final frozen results (`98.8%` Final Frozen Acc, `100%` Test B v2, `8/8` adversarial, `100%` feasible CP-SAT across Mixed & Contention suites, `2.5s` cold / `0.36s` warm 520-PO scaling, `$0.00` offline cost).
