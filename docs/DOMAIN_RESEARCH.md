# Domain Research (`docs/DOMAIN_RESEARCH.md`)

## 1. Construction Procurement & Engineering Change Workflows

Mission-critical construction (especially hyperscale and colocation data centers) relies on long-lead electrical and mechanical equipment whose procurement begins months before design completion:

- **Typical Lead Times:** Low-voltage and medium-voltage switchgear commonly require **26–58+ weeks** from submittal approval to delivery. Transformers, UPS units, generators, and chillers similarly sit on or near the project critical path.
- **Submittal-Gated Manufacturing:** Manufacturing lead time clocks typically begin **only after engineering submittal approval** (architect/engineer of record and commissioning agent sign-off), not on purchase order signature alone.
- **Procurement Document Chain:**
  1. **Master / Project Specifications** (CSI MasterFormat Division 26 — Electrical, Division 23 — HVAC). Divided into Part 1 (General / Submittals / Standards), Part 2 (Products / Ratings), Part 3 (Execution / Field Testing).
  2. **Addenda & Revision Bulletins** — Post-bid or post-award revisions modifying specific clauses, ratings, or approved manufacturers.
  3. **Order of Precedence Clauses** — Contract rules establishing authority hierarchy (e.g., signed Addenda > Project Spec > Vendor Proposal / Boilerplate Exclusions; more specific requirements override general clauses only when explicitly scoped).
  4. **Technical Submittals & Product Datasheets** — Manufacturer-specific ratings, dimensional footprints, test certifications, and shop drawings submitted for approval.
  5. **Purchase Orders (POs) & Quotations** — Commercial commitments specifying model numbers, quantities, unit prices, delivery windows, and contractual attachments.
  6. **Inventory & Warehouse Allocations** — Owner-Furnished Contractor-Installed (OFCI) or contractor-held spares that may satisfy a subset of requirements if unallocated elsewhere.
  7. **Critical-Path Schedule Network** — Activity dependencies linking equipment factory release → delivery → rigging/setting → energization/commissioning → project substantial completion. Activities off the critical path possess **total float**; delays absorbed within float do not extend the project completion date.

## 2. Electrical Equipment Technical Semantics

SpecRipple models real distinctions in Division 26 electrical specifications (informed by UFGS 26 23 00, UFGS 26 13 13, UFGS 26 24 16, IEEE C37.20.1, UL 1558, and NEC 110.10):

### Short-Circuit vs. Interrupting vs. Withstand Ratings
Although all three are commonly expressed in **kA** (kiloamperes RMS symmetrical), they are **not interchangeable**:

1. **Interrupting Rating (AIC / IR):** Maximum fault current an *active protective device* (e.g., low-voltage power circuit breaker, molded-case breaker, fuse) can safely clear/interrupt without catastrophic failure.
2. **Short-Time Withstand Rating:** Maximum fault current a *passive busbar system, bracing structure, or closed breaker* can endure for a defined duration (e.g., **30 cycles / 0.5 seconds** under IEEE C37.20.1 / UL 1558) to support selective coordination without mechanical or thermal destruction.
3. **Assembly Short-Circuit Current Rating (SCCR):** Overall rating of the complete switchgear or panelboard lineup, bounded by its weakest internal link (bus bracing, wiring, and protective devices).

**Compliance Implication:** A switchgear assembly with a 100 kAIC main breaker does *not* automatically possess a 100 kA bus withstand or assembly SCCR. SpecRipple enforces rating-semantic compatibility and test-condition qualifiers before declaring compliance.

### Other Modeled Technical Parameters
- **Nominal System Voltage:** Equivalent expressions (e.g., `480 V` = `0.48 kV`, `13.8 kV` = `13800 V`) must normalize cleanly, while distinguishing line-to-line vs. line-to-neutral or maximum design voltage (`600 V` class vs `480 V` nominal).
- **Continuous Current / Bus Ampacity:** `A` / `kA` continuous rating (`>=`).
- **Enclosure NEMA Type:** Categorical/hierarchical environmental protection (`NEMA 1`, `NEMA 3R`, `NEMA 12`, `NEMA 4X`) — cannot be treated as simple scalar inequality without explicit compatibility rules.
- **Monitoring / Metering Obligations:** Categorical/boolean requirement shifts (e.g., *optional* power quality metering → *mandatory* ANSI C12.20 Class 0.2 metering + Modbus TCP telemetry).
- **Compound Revisions:** E.g., raising switchgear SCCR from `50 kA` to `65 kA` together with tightening feeder breaker interrupting rating or selective coordination trip unit requirements.

## 3. Additional Generalization Domains (Test B)

To evaluate domain generalization outside primary electrical switchgear/breakers/transformers:
- **UPS Systems:** Continuous kVA/kW capacity, harmonic distortion (THDi %), battery backup runtime (minutes), efficiency (%).
- **Standby Generators:** Prime/standby kW rating, step-load acceptance (%), acoustic attenuation (dBA at 7 m), fuel tank autonomy (hours).
- **Chillers & CRAH Units:** Cooling capacity (tons / kWth), IPLV/COP efficiency, entering/leaving fluid temperature (°C / °F), static pressure (Pa / in. w.g.).
