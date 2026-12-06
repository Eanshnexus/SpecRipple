import React, { useState } from "react";
import { ArrowRight, CheckCircle2, AlertTriangle, HelpCircle, Layers, ShieldCheck, Target } from "lucide-react";

interface LandingPageProps {
  onLaunchWorkspace: (tab?: "overview" | "ripple" | "recovery" | "benchmarks") => void;
}

export function SpecRippleMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <path d="M14 3.5L24.5 9L14 14.5L3.5 9L14 3.5Z" stroke="#D39262" strokeWidth="1.65" strokeLinejoin="round" />
      <path d="M24.5 14L14 19.5L3.5 14" stroke="#B87543" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M24.5 19L14 24.5L3.5 19" stroke="#8C552C" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="14" cy="9" r="1.5" fill="#B87543" />
    </svg>
  );
}

export const LandingPage: React.FC<LandingPageProps> = ({ onLaunchWorkspace }) => {
  const [activeNav, setActiveNav] = useState<"methodology" | "evaluation" | null>(null);

  const scrollToSection = (id: string, key: "methodology" | "evaluation" | null = null) => {
    setActiveNav(key);
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  return (
    <div className="landing-page" id="landing-top">
      {/* Horizontal Navigation Bar */}
      <header className="landing-nav">
        <div className="landing-nav-inner">
          <button
            type="button"
            className="landing-brand landing-brand-btn"
            onClick={() => {
              setActiveNav(null);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
            title="Scroll to top"
          >
            <SpecRippleMark size={28} />
            <span className="landing-wordmark">SpecRipple</span>
            <span className="landing-brand-divider" aria-hidden="true" />
            <span className="landing-brand-tag">PROCUREMENT CHANGE INTELLIGENCE</span>
          </button>
          <nav className="landing-links" aria-label="Landing Navigation">
            <button
              type="button"
              className={`landing-link-btn ${activeNav === "methodology" ? "active" : ""}`}
              onClick={() => scrollToSection("landing-methodology", "methodology")}
            >
              Methodology
            </button>
            <button
              type="button"
              className={`landing-link-btn ${activeNav === "evaluation" ? "active" : ""}`}
              onClick={() => scrollToSection("landing-evaluation", "evaluation")}
            >
              Evaluation
            </button>
            <button
              type="button"
              className="btn btn-copper"
              onClick={() => onLaunchWorkspace("overview")}
            >
              Launch Workspace
              <ArrowRight size={14} />
            </button>
          </nav>
        </div>
      </header>

      {/* Hero Section */}
      <section className="landing-hero">
        {/* Restrained architectural wireframe skyline background */}
        <svg
          className="landing-hero-wireframe"
          viewBox="0 0 640 240"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <circle cx="330" cy="110" r="78" stroke="#29443C" strokeWidth="0.9" strokeDasharray="3 4" />
          <circle cx="330" cy="110" r="130" stroke="#29443C" strokeWidth="0.8" strokeDasharray="2 5" />
          <circle cx="330" cy="110" r="185" stroke="#29443C" strokeWidth="0.7" strokeDasharray="2 6" />
          <path d="M290 240V142L375 112V240" stroke="#29443C" strokeWidth="1" />
          <path d="M375 112L445 138V240" stroke="#29443C" strokeWidth="1" />
          <path d="M445 240V92L535 66V240" stroke="#315248" strokeWidth="1" />
          <path d="M535 66L610 96V240" stroke="#29443C" strokeWidth="1" />
          <path d="M445 132L535 106L610 132" stroke="#29443C" strokeWidth="0.8" />
          <path d="M445 172L535 148L610 172" stroke="#29443C" strokeWidth="0.8" />
          <path d="M290 176L375 148L445 172" stroke="#29443C" strokeWidth="0.8" />
        </svg>

        <div className="landing-hero-inner">
          <div className="landing-hero-copy">
            <div className="landing-eyebrow">EVIDENCE-GROUNDED PROCUREMENT INTELLIGENCE</div>
            <h1 className="landing-h1">
              One specification changes.
              <br />
              Know <em>everything</em> it breaks.
            </h1>
            <p className="landing-lead">
              Evidence-grounded procurement change intelligence for complex engineering and construction projects.
              Preserve compliant commitments, identify genuine risks and optimise corrective decisions.
            </p>
            <div className="landing-hero-actions">
              <button
                type="button"
                className="btn btn-copper landing-cta-lg"
                onClick={() => onLaunchWorkspace("overview")}
              >
                Launch Live Demo
                <ArrowRight size={15} />
              </button>
              <button
                type="button"
                className="btn landing-btn-ghost landing-cta-lg"
                onClick={() => scrollToSection("landing-methodology", "methodology")}
              >
                Explore Methodology
              </button>
            </div>
          </div>

          {/* Architectural Dependency Propagation Visual */}
          <div className="landing-diagram" aria-label="Specification change propagation schematic">
            <div className="landing-spec-card">
              <div className="landing-spec-badge">SPEC REVISION</div>
              <div className="landing-spec-param">Short-Circuit Rating</div>
              <div className="landing-spec-delta">50 → 65 kA</div>
              <div className="landing-spec-sub">IEEE / UL Clause 2.1.3</div>
            </div>

            <svg
              className="landing-branch-svg"
              viewBox="0 0 110 216"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
            >
              <circle cx="8" cy="108" r="4.5" fill="#B87543" />
              <path d="M12 108C48 108 46 34 98 34" stroke="#34765C" strokeWidth="1.6" />
              <path d="M12 108H98" stroke="#B4473E" strokeWidth="1.8" />
              <path d="M12 108C48 108 46 182 98 182" stroke="#B68A32" strokeWidth="1.6" />
              <circle cx="101" cy="34" r="3.5" fill="#34765C" />
              <circle cx="101" cy="108" r="3.5" fill="#B4473E" />
              <circle cx="101" cy="182" r="3.5" fill="#B68A32" />
            </svg>

            <div className="landing-outcome-stack">
              <div className="landing-outcome-card outcome-satisfied">
                <div>
                  <div className="landing-outcome-title">Preserve</div>
                  <div className="landing-outcome-sub">2 purchase orders · Verified compliant</div>
                </div>
                <CheckCircle2 size={18} color="#6AC09B" />
              </div>
              <div className="landing-outcome-card outcome-violated">
                <div>
                  <div className="landing-outcome-title">Repair</div>
                  <div className="landing-outcome-sub">1 purchase order · Amendment required</div>
                </div>
                <AlertTriangle size={18} color="#E07D74" />
              </div>
              <div className="landing-outcome-card outcome-unresolved">
                <div>
                  <div className="landing-outcome-title">Request evidence</div>
                  <div className="landing-outcome-sub">2 purchase orders · Missing SCCR test</div>
                </div>
                <HelpCircle size={18} color="#DDB45B" />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Credibility Metrics Band */}
      <section className="landing-metrics-band">
        <div className="landing-metrics-inner">
          <div className="landing-metric-item">
            <Target size={19} color="#B87543" />
            <div>
              <div className="landing-metric-num">98.75%</div>
              <div className="landing-metric-label">Three-state compliance accuracy</div>
            </div>
          </div>
          <div className="landing-metric-item">
            <Layers size={19} color="#B87543" />
            <div>
              <div className="landing-metric-num">99.04%</div>
              <div className="landing-metric-label">Material-change F1</div>
            </div>
          </div>
          <div className="landing-metric-item">
            <ShieldCheck size={19} color="#B87543" />
            <div>
              <div className="landing-metric-num">0%</div>
              <div className="landing-metric-label">Observed false compliance</div>
            </div>
          </div>
          <div className="landing-metric-meta">
            <div className="landing-metric-meta-kicker">SYNTHETIC EVALUATION &amp; INFRASTRUCTURE</div>
            <div className="landing-metric-meta-val">
              40 scenarios · 160 procurement commitments · 9 MCP tools · $0 external API inference cost (offline)
            </div>
          </div>
        </div>
      </section>

      {/* Problem & Commercial Value Band (Project Meridian) */}
      <section className="landing-scenario-band" id="landing-product">
        <div className="landing-scenario-inner">
          <div>
            <div className="editorial-eyebrow">PROJECT MERIDIAN</div>
            <h2 className="landing-h2">Data Centre Expansion</h2>
            <div className="landing-scenario-tag">SYNTHETIC SCENARIO</div>
          </div>

          <div className="landing-scenario-middle">
            <div className="landing-scenario-desc">
              Five active purchase orders evaluated after a <strong>50 kA → 65 kA</strong> electrical switchgear revision:
            </div>
            <div className="landing-pill-row">
              <span className="badge badge-green">2 satisfied (preserved)</span>
              <span className="badge badge-red">1 violated (repair)</span>
              <span className="badge badge-amber">2 unresolved (RFI escalated)</span>
            </div>
            <div style={{ fontSize: 12.5, color: "var(--graphite)", marginTop: 8 }}>
              Compliant orders avoid unnecessary cancellations; genuine breaches trigger CP-SAT recovery; missing ratings
              escalate targeted RFIs instead of guessing compliance.
            </div>
          </div>

          <div className="landing-scenario-value">
            <div className="landing-savings-num">$385,000</div>
            <div className="landing-savings-title">lower modelled project impact</div>
            <div className="landing-savings-note">
              vs. cheapest direct-plus-disruption option · <strong>Synthetic scenario, not realised savings</strong>
            </div>
          </div>
        </div>
      </section>

      {/* ECMR Methodology Band */}
      <section className="landing-method-band" id="landing-methodology">
        <div className="landing-method-inner">
          <div className="landing-method-header">
            <div>
              <div className="editorial-eyebrow">EVIDENCE-CONSTRAINED MINIMAL REPAIR (ECMR)</div>
              <h2 className="landing-h2">Three Specialist Agents. End-to-End Provenance.</h2>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => onLaunchWorkspace("overview")}>
              Open Interactive Workspace
              <ArrowRight size={14} />
            </button>
          </div>

          <div className="landing-pipeline-grid">
            <div className="landing-stage-card">
              <div className="landing-stage-num">01 · DELTA INTELLIGENCE</div>
              <div className="landing-stage-title">Detect meaningful changes</div>
              <p className="landing-stage-copy">
                Distinguishes material numerical, unit-converted, and obligation changes from equivalent rewrites and
                editorial edits under deterministic precedence rules.
              </p>
            </div>
            <div className="landing-stage-card">
              <div className="landing-stage-num">02 · IMPACT INTELLIGENCE</div>
              <div className="landing-stage-title">Verify evidence &amp; preserve or escalate</div>
              <p className="landing-stage-copy">
                Cross-checks SHA-256 verbatim datasheet quotes across dependency graphs—preserving compliant orders,
                flagging breaches, and escalating missing ratings via targeted RFIs.
              </p>
            </div>
            <div className="landing-stage-card">
              <div className="landing-stage-num">03 · RECOVERY INTELLIGENCE</div>
              <div className="landing-stage-title">Repair genuine failures optimally</div>
              <p className="landing-stage-copy">
                Solves constrained Pareto trade-offs with OR-Tools CP-SAT and CPM scheduling to minimise total project
                expenditure plus delay penalty under hard safety and budget bounds.
              </p>
            </div>
          </div>

          <div className="landing-method-strip">
            <span>
              <strong>Core ECMR Protocol:</strong> Detect meaningful changes · Verify evidence · Preserve compliant
              commitments · Repair genuine failures · Escalate uncertainty
            </span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" className="btn" onClick={() => onLaunchWorkspace("ripple")}>
                Inspect Ripple Graph
              </button>
              <button type="button" className="btn" onClick={() => onLaunchWorkspace("recovery")}>
                View Pareto Recovery
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Dedicated Empirical Evaluation & Benchmark Band */}
      <section className="landing-eval-band" id="landing-evaluation">
        <div className="landing-eval-inner">
          <div className="landing-method-header">
            <div>
              <div className="editorial-eyebrow">VERIFIED OFFLINE PERFORMANCE · SYNTHETIC BENCHMARKS</div>
              <h2 className="landing-h2">Empirical Reliability, Optimization &amp; Scale</h2>
              <p style={{ margin: "6px 0 0", fontSize: 13.5, color: "var(--graphite)", maxWidth: 680 }}>
                Measured offline at <strong>$0.00 external API inference cost</strong> across 40 untouched synthetic
                scenarios (160 purchase orders), cross-domain MEP evaluations, 30 mixed optimization cases, and 8
                adversarial traps.
              </p>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => onLaunchWorkspace("benchmarks")}>
              Audit Benchmark Lab
              <ArrowRight size={14} />
            </button>
          </div>

          <div className="landing-eval-grid">
            <div className="landing-eval-card">
              <div className="landing-eval-kicker">UNTOUCHED FINAL SUITE (N=40)</div>
              <div className="landing-eval-value">98.75% Accuracy</div>
              <div className="landing-eval-detail">
                99.04% Material-Change F1 · 0.00% False Compliance · 100.0% Verbatim SHA-256 Evidence
              </div>
            </div>
            <div className="landing-eval-card">
              <div className="landing-eval-kicker">CP-SAT PARETO OPTIMIZER (N=30 + N=25)</div>
              <div className="landing-eval-value">100% Feasible · 0% Gap</div>
              <div className="landing-eval-detail">
                vs. 25.0% greedy heuristic feasibility on Mixed Portfolio and 0.0% on Contention Stress
              </div>
            </div>
            <div className="landing-eval-card">
              <div className="landing-eval-kicker">ADVERSARIAL &amp; CROSS-DOMAIN (TEST B V2)</div>
              <div className="landing-eval-value">8/8 Traps · 100% Acc</div>
              <div className="landing-eval-detail">
                Blocks NEC 110.10 AIC-vs-SCCR conflation, 1-byte document tampering &amp; unapproved safety waivers
              </div>
            </div>
            <div className="landing-eval-card">
              <div className="landing-eval-kicker">THROUGHPUT &amp; INTEROPERABILITY</div>
              <div className="landing-eval-value">2.54s Cold · 0.36s Warm</div>
              <div className="landing-eval-detail">
                520 commitments at 100% accuracy · 9 typed MCP tools verified via local Amber simulator
              </div>
            </div>
          </div>
        </div>
      </section>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <span>
            <strong>SpecRipple</strong> · Evidence-Grounded Procurement Change Intelligence · Track 03: Vertical Agents
          </span>
          <span>Team Hack_Nexus · Vellore Institute of Technology, Vellore</span>
        </div>
      </footer>
    </div>
  );
};
