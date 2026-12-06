# Sources and Attribution

All synthetic datasets, fictional projects, vendor names, equipment catalog identifiers, and financial figures in SpecRipple are self-generated for demonstration and evaluation. Public engineering specifications and industry articles were consulted only for terminology, document structure, and realistic parameter ranges. No proprietary or copyrighted specification text is reproduced verbatim in bulk.

## Public Engineering & Hackathon References

| Source Title | URL | Access Date | Usage Purpose | Limitations & Licence Notes |
|---|---|---|---|---|
| Kaya AI Grand Challenge — Devpost | https://kaya-ai-grand-challenge.devpost.com/ | 2026-12-06 | Hackathon track, judging criteria, and submission requirements | Public competition page |
| Kaya AI Grand Challenge — Rules | https://kaya-ai-grand-challenge.devpost.com/rules | 2026-12-06 | Eligibility, division rules, and compliance constraints | Public competition rules |
| UFGS 26 23 00 — Low-Voltage Switchgear (WBDG) | https://legacy.wbdg.org/FFC/DOD/UFGS/UFGS%2026%2023%2000.pdf | 2026-12-06 | Structural inspiration for Division 26 Part 1/2/3 clauses, SCCR, ANSI withstand, IEEE C37.20.1 / UL 1558 terminology (accessed via WBDG search summaries) | Public US DoD/WBDG guide spec; structural template only, original synthetic text generated |
| UFGS 26 13 13 — Metal-Clad Switchgear (WBDG) | https://www.wbdg.org/FFC/DOD/UFGS/UFGS%2026%2013%2013.pdf | 2026-12-06 | Medium-voltage (>1000 V) switchgear taxonomy and compartmentalization terminology (via WBDG search summary) | Public US DoD/WBDG guide spec; structural reference only |
| UFGS 26 24 16 — Panelboards (WBDG) | https://www.wbdg.org/FFC/DOD/UFGS/UFGS%2026%2024%2016.pdf | 2026-12-06 | Low-voltage panelboard sub-distribution terminology, NEMA enclosures, busbar ratings (via WBDG search summary) | Public US federal guide spec; structural reference only |
| Interrupting Rating vs Withstand Rating vs SCCR | https://www.csemag.com/ (and IEEE C37.20.1 / UL 1558 industry summaries) | 2026-12-06 | Distinguishing device-level AIC/IR vs passive busbar short-time withstand (e.g., 30-cycle) vs assembly SCCR under NEC 110.10 | Technical reference only; standards text not copied |
| Data Center Electrical Procurement & Submittals | Industry summaries (Terrapin CG, DataCenterScope, Archdesk) | 2026-12-06 | Realistic lead times (26–58+ weeks), submittal approval gating, addenda, and contract order-of-precedence modeling | General industry ranges; not project-specific data |
| Competitive Landscape (Procore, Autodesk AutoSpecs/Forma, Document Crunch, Buildots) | Vendor documentation via web search | 2026-12-06 | Competitive positioning in `docs/COMPETITIVE_ANALYSIS.md` | Public vendor descriptions as of 2026-12-06 |

## Synthetic Data Disclosure

- Every project (including **Project Meridian — Data Centre Expansion**), supplier, manufacturer model code, purchase order, quotation, inventory record, and dollar figure in `datasets/` and `samples/` is **synthetic** and tagged with provenance metadata (`synthetic: true`, generator seed).
- When a user uploads external documents via the Bring-Your-Own-Documents workflow, SpecRipple preserves user document provenance and never labels user uploads as synthetic.
