# Competitive Positioning & Analysis (`docs/COMPETITIVE_ANALYSIS.md`)

## 1. Existing Landscape

| Platform / Category | Primary Capabilities | Where It Stops Short of SpecRipple |
|---|---|---|
| **Procore (Procore AI / Digital Coworkers)** | System of record for construction PM, submittal logs, RFIs, drawing searches, AI-assisted drafting. | Focuses on workflow tracking and document search; does not run formal cross-revision unit/qualifier compliance proofs against existing POs or compute constrained Pareto recovery schedules. |
| **Autodesk Forma Build / AutoSpecs (Pype)** | Extracts submittal logs from spec books, flags missing submittals, compares spec versions side-by-side. | Identifies *textual* spec differences and submittal checklists, but does not propagate revised technical ratings selectively through equipment commitments, inventory, and MILP schedule recovery. |
| **Document Crunch** | AI contract and specification risk review; highlights compliance clauses and liability hotspots. | Pre-construction / legal risk lens; does not evaluate active POs/submittals for 3-state compliance (`SATISFIED` / `VIOLATED` / `UNRESOLVED`) or optimize corrective procurement plans. |
| **BuildSync / Part3** | Submittal spec compliance checking with side-by-side source citations and architect/engineer review workflows. | Evaluates individual submittals against static specs; does not perform revision-triggered selective ripple propagation across POs, inventory, critical-path float, and multi-objective recovery. |
| **Buildots** | Computer vision progress tracking comparing 360° site capture against BIM/schedules. | Physical field execution monitoring rather than pre-delivery specification change impact and procurement recovery. |

## 2. SpecRipple's Differentiation (ECMR Workflow)

SpecRipple does **not** claim that semantic comparison, dependency graphs, or MILP optimization are individually novel inventions. Rather, SpecRipple contributes a tightly integrated **Evidence-Constrained Minimal Repair (ECMR)** decision architecture tailored to construction procurement:

1. **Reverse Specification-to-Commitment Compliance:** Starts from a spec revision and verifies *already-committed* equipment, POs, and approvals — proving which commitments remain **safely compliant** to prevent unnecessary rework and change-order panic.
2. **Selective, Evidence-Gated Propagation:** Propagates confirmed violations and uncertainty separately, never flagging a compliant 80 kA switchgear unit just because the minimum rose from 50 kA to 65 kA.
3. **Construction-Aware Interpretation:** Enforces electrical/engineering rating semantics (AIC vs. short-time withstand vs. SCCR), document precedence (addenda vs. base spec vs. vendor exclusions), approval invalidation, and compound revisions.
4. **Explicit Unresolved State & Targeted RFIs:** Refuses to guess when evidence is missing or contradictory; escalates with structured RFIs identifying exact missing parameters and operational consequences.
5. **Independent Citation Verification:** Re-reads original source files (`sha256`, byte/page/row spans) to verify verbatim and normalized evidence quotes before trusting any finding.
6. **Constraint-Verified Recovery & Cost-vs-Delay Pareto Frontier:** Computes non-dominated corrective plans over real documented options (upgrades, PO amendments, expediting, alternative suppliers, exclusive inventory reallocation, package splitting, float-aware rescheduling) using mathematical optimization.
7. **MCP-Native Specialist Interoperability:** Exposes Delta, Impact, and Recovery as independently callable, composable MCP specialists ready for orchestration by Kaya's Amber agent.
